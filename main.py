import os
import uuid
import asyncio
import json
import math
import time
import traceback
from datetime import datetime
from typing import Optional, List, Dict, Any
import sqlite3
from fastapi import FastAPI, HTTPException, Depends, UploadFile, File, WebSocket, WebSocketDisconnect, BackgroundTasks, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi import Form, File, UploadFile, BackgroundTasks

# Import all logic from backend
from backend import (
    DatabaseManager, DatabaseTrademarkAnalyzer, AnalysisStatus, AnalysisResult,
    SimilarityRequest, convert_path_to_url, run_device_analysis_task_async, run_word_analysis_task_async,
    db_manager, websocket_connections, analysis_sessions, process_trademarks
)

# Create FastAPI app
app = FastAPI(
    title="Trademark Similarity Analysis API",
    description="Advanced trademark analysis using visual and text similarity",
    version="1.0.0"
)

# Mount static file directories for image serving
if os.path.exists("downloaded_images"):
    app.mount("/downloaded_images", StaticFiles(directory="downloaded_images"), name="downloaded_images")
if os.path.exists("extracted_logos"):
    app.mount("/extracted_logos", StaticFiles(directory="extracted_logos"), name="extracted_logos")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ================================
# COMBINED ANALYSIS TASK - UPDATED TO FILTER "No Risk"
# ================================

async def run_combined_analysis_task_async(session_id: str, journal_pdf_path: str, config: dict):
    """Run both device and word mark analysis with journal metadata updates"""
    try:
        print(f"🚀 Starting combined analysis for session: {session_id}")
        db_manager.update_analysis_session(session_id, status='running')
        
        analyzer = DatabaseTrademarkAnalyzer()
        analyzer.session_id = session_id
        analyzer.start_time = time.time()

        def progress_callback(step: str, progress: float, **kwargs):
            try:
                update_data = {key: value for key, value in kwargs.items()}
                success = db_manager.update_analysis_session(session_id, **update_data)
                print(f"📈 Progress update: {step} ({progress}%) - DB Update: {success}")
            except Exception as e:
                print(f"❌ Progress callback error: {e}")

        analyzer.set_progress_callback(progress_callback)
        loop = asyncio.get_event_loop()
        
        # Process journal PDF first
        print("📄 Processing journal PDF...")
        result = process_trademarks(journal_pdf_path)
        print(f"📄 Journal processing result: {result}")
        
        # Test database access
        print("🔍 Testing database access...")
        client_device_marks = analyzer.get_client_device_marks(config.get('client_device_limit', 20000000000000000))
        journal_device_marks = analyzer.get_journal_device_marks()
        client_word_marks = analyzer.get_client_word_marks(config.get('client_word_limit', 100000000000))
        journal_word_marks = analyzer.get_journal_word_marks()
        
        print(f"📊 Data availability check:")
        print(f"   📱 Client device marks: {len(client_device_marks)}")
        print(f"   📰 Journal device marks: {len(journal_device_marks)}")
        print(f"   📝 Client word marks: {len(client_word_marks)}")
        print(f"   📰 Journal word marks: {len(journal_word_marks)}")
        
        # Run device mark analysis
        device_results = {'results': [], 'summary': {'total_comparisons': 0}}
        print(f"🔍 Starting device mark analysis...")
        try:
            device_results = await asyncio.wait_for(
                loop.run_in_executor(None, analyzer.analyze_device_marks_only, journal_pdf_path, config),
                timeout=1800
            )
            print(f"✅ Device analysis completed: {len(device_results['results'])} results (No Risk filtered out)")
        except Exception as e:
            print(f"❌ Device mark analysis failed: {str(e)}")
            import traceback
            print(f"❌ Device analysis traceback: {traceback.format_exc()}")

        # Run word mark analysis
        word_results = {'results': [], 'summary': {'total_comparisons': 0}}
        if client_word_marks and journal_word_marks:
            try:
                print("🔍 Starting word mark analysis...")
                word_results = await asyncio.wait_for(
                    loop.run_in_executor(None, analyzer.analyze_word_marks_only, journal_pdf_path, config),
                    timeout=1800
                )
                print(f"✅ Word analysis completed: {len(word_results['results'])} results (No Risk filtered out)")
            except Exception as e:
                print(f"❌ Word mark analysis failed: {str(e)}")
                import traceback
                print(f"❌ Word analysis traceback: {traceback.format_exc()}")
        else:
            print(f"⚠️ Skipping word analysis - missing data (client: {len(client_word_marks)}, journal: {len(journal_word_marks)})")

        # Combine results - "No Risk" already filtered out in analysis functions
        combined_results = device_results['results'] + word_results['results']
        print(f"📊 Combined results: {len(combined_results)} total ({len(device_results['results'])} device + {len(word_results['results'])} word)")

        # **ADDITIONAL SAFETY CHECK: Filter out any remaining "No Risk" results**
        print(f"🔍 Safety filter: Removing any remaining 'No Risk' results...")
        before_safety_filter = len(combined_results)
        combined_results = [result for result in combined_results if result.get('risk_level') != 'No Risk']
        after_safety_filter = len(combined_results)
        
        if before_safety_filter != after_safety_filter:
            print(f"⚠️ Safety filter removed {before_safety_filter - after_safety_filter} 'No Risk' results")
        else:
            print(f"✅ No additional 'No Risk' results found - filter working correctly")

        if not combined_results:
            print("❌ No meaningful results generated from analysis")
            db_manager.update_analysis_session(
                session_id,
                status='completed',
                completed_at=True,
                error_message="No significant trademark similarities found (all results were below risk threshold)",
                processed_comparisons=0,
                total_comparisons=device_results['summary']['total_comparisons'] + word_results['summary']['total_comparisons'],
                high_risk_found=0,
                medium_risk_found=0,
                low_risk_found=0,
                no_risk_found=0  # Always 0 since we filter them out
            )
            return

        # Sort by risk level priority first, then by score descending
        def risk_priority(risk_level):
            priority_map = {'High': 1, 'Medium': 2, 'Low': 3, 'No Risk': 4}
            return priority_map.get(risk_level, 5)

        combined_results.sort(key=lambda x: (
            risk_priority(x.get('risk_level', 'No Risk')),
            -(x.get('final_score', 0))
        ))

        # **UPDATED: Calculate statistics only from meaningful results (No Risk excluded)**
        risk_stats = {'High': 0, 'Medium': 0, 'Low': 0, 'No Risk': 0}  # No Risk will always be 0
        for result in combined_results:
            risk_level = result.get('risk_level', 'No Risk')
            if risk_level != 'No Risk':  # Double-check filter
                risk_stats[risk_level] = risk_stats.get(risk_level, 0) + 1

        processing_time = time.time() - analyzer.start_time
        total_comparisons = device_results['summary']['total_comparisons'] + word_results['summary']['total_comparisons']

        print(f"📊 Final statistics (No Risk filtered out): {risk_stats}")
        print(f"📊 Results to store: {len(combined_results)} total")

        # Clean numpy types from results before storing
        print(f"💾 Cleaning numpy types from {len(combined_results)} results...")
        cleaned_results = analyzer._clean_results_for_json(combined_results)

        # **UPDATED: Store only meaningful results and update statistics**
        update_success = db_manager.update_analysis_session(
            session_id,
            results=cleaned_results,
            status='completed',
            completed_at=True,
            processing_time=processing_time,
            processed_comparisons=len(combined_results),
            total_comparisons=total_comparisons,
            high_risk_found=risk_stats['High'],
            medium_risk_found=risk_stats['Medium'],
            low_risk_found=risk_stats['Low'],
            no_risk_found=0  # Always 0 since we filter them out
        )
        
        print(f"💾 Session update success: {update_success}")
        
        if update_success:
            print(f"✅ Combined analysis completed successfully! Stored {len(combined_results)} meaningful results")
        else:
            print(f"❌ Failed to update session status!")

        # **NEW: Update journal metadata after processing**
        journal_id = config.get('journal_id')
        if journal_id:
            try:
                # Extract actual data from the processed PDF
                device_count = len(device_results.get('results', []))
                word_count = len(word_results.get('results', []))
                
                conn = db_manager.get_connection()
                cursor = conn.cursor()
                
                cursor.execute('''
                    UPDATE journal_metadata 
                    SET total_device_entries = ?, 
                        total_word_entries = ?, 
                        status = 'completed'
                    WHERE id = ?
                ''', (device_count, word_count, journal_id))
                
                conn.commit()
                conn.close()
                print(f"✅ Updated journal metadata: {device_count} device, {word_count} word entries")
                
            except Exception as e:
                print(f"⚠️ Failed to update journal metadata: {e}")

    except asyncio.TimeoutError:
        print(f"⏰ Analysis timed out for session {session_id}")
        db_manager.update_analysis_session(
            session_id,
            status='failed',
            error_message="Analysis timed out after 30 minutes",
            completed_at=True
        )
    except Exception as e:
        print(f"❌ Combined analysis failed for session {session_id}: {str(e)}")
        import traceback
        print(f"❌ Traceback: {traceback.format_exc()}")
        
        db_manager.update_analysis_session(
            session_id,
            status='failed',
            error_message=str(e),
            completed_at=True
        )


# ================================
# API ENDPOINTS
# ================================

@app.get("/")
async def root():
    return {"message": "Trademark Similarity Analysis API", "version": "1.0.0"}

@app.post("/api/analysis/start")
async def start_analysis(
    background_tasks: BackgroundTasks,
    journal_pdf: UploadFile = File(...),
    analysis_type: str = Form(...),
    client_device_limit: int = Form(2000000000000),
    client_word_limit: int = Form(2000000000000),
    visual_weight: float = Form(0.5),
    text_weight: float = Form(0.5)
):
    """Single endpoint to start any type of analysis"""
    # Enhanced logging
    print(f"🔍 Analysis Request Received:")
    print(f" 📄 PDF: {journal_pdf.filename} ({getattr(journal_pdf, 'size', 'unknown')} bytes)")
    print(f" 🔧 Analysis Type: '{analysis_type}'")
    print(f" 📊 Device Limit: {client_device_limit}")
    print(f" 📝 Word Limit: {client_word_limit}")
    print(f" 👁️ Visual Weight: {visual_weight}")
    print(f" 📝 Text Weight: {text_weight}")

    # Validate required fields
    if not journal_pdf or not journal_pdf.filename:
        print("❌ No file uploaded")
        raise HTTPException(status_code=400, detail="No file uploaded")
        
    if not journal_pdf.filename.lower().endswith('.pdf'):
        print(f"❌ Invalid file type: {journal_pdf.filename}")
        raise HTTPException(status_code=400, detail="Only PDF files are allowed")

    # Validate analysis_type
    valid_types = ["device_marks", "word_marks", "both"]
    if not analysis_type:
        print("❌ No analysis_type provided")
        raise HTTPException(status_code=400, detail="analysis_type is required")
        
    if analysis_type not in valid_types:
        print(f"❌ Invalid analysis_type: '{analysis_type}'")
        raise HTTPException(
            status_code=400,
            detail=f"Invalid analysis_type '{analysis_type}'. Must be one of: {', '.join(valid_types)}"
        )

    try:
        # Generate session ID
        session_id = str(uuid.uuid4())
        print(f"📝 Generated session ID: {session_id}")

        # Save file
        upload_dir = "uploads"
        os.makedirs(upload_dir, exist_ok=True)
        pdf_path = os.path.join(upload_dir, f"{session_id}_{journal_pdf.filename}")
        
        with open(pdf_path, "wb") as buffer:
            content = await journal_pdf.read()
            if len(content) == 0:
                raise HTTPException(status_code=400, detail="Uploaded file is empty")
            buffer.write(content)
        
        print(f"💾 PDF saved: {pdf_path} ({len(content)} bytes)")

        # **NEW: Save journal metadata to database**
        try:
            journal_id = str(uuid.uuid4())
            conn = db_manager.get_connection()
            cursor = conn.cursor()
            
            # Extract basic info from filename or set defaults
            journal_filename = journal_pdf.filename
            journal_no = "TBD"  # Will be extracted during processing
            journal_date = "TBD"  # Will be extracted during processing
            
            cursor.execute('''
                INSERT INTO journal_metadata (
                    id, journal_no, journal_date, pdf_filename, pdf_path,
                    total_device_entries, total_word_entries, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                journal_id,
                journal_no,
                journal_date, 
                journal_filename,
                pdf_path,
                0,  # Will be updated after processing
                0,  # Will be updated after processing
                'processing'
            ))
            
            conn.commit()
            conn.close()
            print(f"✅ Journal metadata saved with ID: {journal_id}")
            
        except Exception as e:
            print(f"⚠️ Failed to save journal metadata: {e}")
            # Continue anyway - this is not critical for analysis

        # Create config
        config_dict = {
            'analysis_type': analysis_type,
            'client_device_limit': min(client_device_limit, 200000000000),
            'client_word_limit': min(client_word_limit, 200000000000),
            'visual_weight': visual_weight,
            'text_weight': text_weight,
            'journal_pdf_path': pdf_path,
            'journal_id': journal_id if 'journal_id' in locals() else None  # Include journal ID
        }

        # Create session in database
        db_manager.create_analysis_session(session_id, config_dict)
        print(f"✅ Session created in database: {session_id}")

        # Start appropriate analysis task
        if analysis_type == "device_marks":
            background_tasks.add_task(run_device_analysis_task_async, session_id, pdf_path, config_dict)
            estimated_time = "2-5 minutes"
        elif analysis_type == "word_marks":
            background_tasks.add_task(run_word_analysis_task_async, session_id, pdf_path, config_dict)
            estimated_time = "1-3 minutes"
        elif analysis_type == "both":
            background_tasks.add_task(run_combined_analysis_task_async, session_id, pdf_path, config_dict)
            estimated_time = "3-8 minutes"

        print(f"🚀 Background task started for {analysis_type} analysis")

        response = {
            "session_id": session_id,
            "status": "started",
            "analysis_type": analysis_type,
            "estimated_time": estimated_time
        }

        print(f"📤 Returning response: {response}")
        return response

    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Unexpected error: {str(e)}")
        import traceback
        print(f"❌ Traceback: {traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")

@app.get("/api/analysis/{session_id}/status")
async def get_analysis_status(session_id: str):
    """Get analysis status with progress information"""
    session = db_manager.get_analysis_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Analysis session not found")

    progress_percent = 0
    if session.get('total_comparisons', 0) > 0:
        progress_percent = (session.get('processed_comparisons', 0) / session['total_comparisons']) * 100

    # Add explicit completion flags
    is_complete = session['status'] in ['completed', 'failed']
    
    return {
        "session_id": session_id,
        "status": session['status'],
        "is_complete": is_complete,
        "should_stop_polling": is_complete,
        "progress_percent": progress_percent,
        "current_step": f"Processed {session.get('processed_comparisons', 0)} of {session.get('total_comparisons', 0)} comparisons",
        "total_comparisons": session.get('total_comparisons', 0),
        "processed_comparisons": session.get('processed_comparisons', 0),
        "high_risk_found": session.get('high_risk_found', 0),
        "medium_risk_found": session.get('medium_risk_found', 0),
        "low_risk_found": session.get('low_risk_found', 0),
        "no_risk_found": 0,  # Always 0 since we filter them out
        "processing_time": session.get('processing_time', 0)
    }


# ================================
# UPDATED RESULTS ENDPOINT - ALWAYS FILTERS "No Risk"
# ================================

@app.middleware("http")
async def catch_exceptions_middleware(request: Request, call_next):
    try:
        response = await call_next(request)
        return response
    except Exception as exc:
        print(f"🔴 Unhandled exception in {request.url}: {exc}")
        import traceback
        traceback.print_exc()
        return JSONResponse(
            status_code=500,
            content={"detail": f"Internal server error: {str(exc)}"}
        )

@app.get("/api/analysis/{session_id}/results")
async def get_analysis_results(
    session_id: str,
    page: int = Query(1, ge=1, description="Page number"),
    per_page: int = Query(50, ge=1, le=100, description="Results per page"),
    exclude_no_risk: str = Query("true", description="Exclude no risk results (always true now)"),
    comparison_type: Optional[str] = Query(None, description="Filter by 'device', 'word', or leave empty for all"),
    # NEW FILTER PARAMETERS
    risk_level: Optional[str] = Query(None, description="Filter by risk level: High, Medium, Low"),
    search_text: Optional[str] = Query(None, description="Search in text content"),
    class_filter: Optional[str] = Query(None, description="Filter by class: 'same', 'all', or specific class number"),
    reference_classes: Optional[str] = Query(None, description="Comma-separated reference class numbers"),
    match_classes: Optional[str] = Query(None, description="Comma-separated match class numbers")
):
    """Get analysis results with comprehensive server-side filtering BEFORE pagination"""
    try:
        print(f"📊 Results request with filters: session={session_id}, page={page}, risk_level={risk_level}, search_text={search_text}, class_filter={class_filter}")

        # Check if session exists
        session = db_manager.get_analysis_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Analysis session not found")

        # Check session status
        if session.get('status') != 'completed':
            raise HTTPException(
                status_code=400, 
                detail=f"Analysis not completed yet. Current status: {session.get('status')}"
            )

        # Check if results exist
        results_json = session.get('results_json')
        if not results_json:
            raise HTTPException(status_code=404, detail="No results found for this session")

        # Parse results
        all_results = json.loads(results_json)
        print(f"📊 Total results loaded: {len(all_results)}")

        # STEP 1: Always exclude No Risk results
        filtered_results = [r for r in all_results if r.get('risk_level') != 'No Risk']
        print(f"📊 After excluding No Risk: {len(filtered_results)} results")

        # STEP 2: Apply comparison type filter
        if comparison_type:
            if comparison_type.lower() == 'device':
                filtered_results = [r for r in filtered_results if r.get('comparison_type') == 'device_mark']
            elif comparison_type.lower() == 'word':
                filtered_results = [r for r in filtered_results if r.get('comparison_type') == 'word_mark']
            print(f"📊 After comparison type filter ({comparison_type}): {len(filtered_results)} results")

        # STEP 3: Apply risk level filter
        if risk_level and risk_level.lower() != 'all':
            # Map frontend risk filter values to backend risk levels
            risk_mapping = {
                'high': 'High',
                'medium': 'Medium',
                'low': 'Low',
                'none': 'No Risk'
            }
            expected_risk = risk_mapping.get(risk_level.lower(), risk_level)
            filtered_results = [r for r in filtered_results if r.get('risk_level') == expected_risk]
            print(f"📊 After risk level filter ({risk_level}): {len(filtered_results)} results")

        # STEP 4: Apply class filter
        if class_filter:
            if class_filter.lower() == 'same':
                # Filter for results where reference and match have same class
                filtered_results = [r for r in filtered_results 
                                  if (r.get('client_mark', {}).get('class') == 
                                      r.get('journal_mark', {}).get('class'))]
            elif class_filter.lower() != 'all':
                # Filter for specific class
                filtered_results = [r for r in filtered_results 
                                  if (str(r.get('client_mark', {}).get('class', '')) == str(class_filter) or
                                      str(r.get('journal_mark', {}).get('class', '')) == str(class_filter))]
            print(f"📊 After class filter ({class_filter}): {len(filtered_results)} results")

        # STEP 5: Apply custom reference classes filter
        # STEP 5: Apply custom reference classes filter
        if reference_classes:
            ref_class_list = [cls.strip() for cls in reference_classes.split(',') if cls.strip()]
            if ref_class_list:
                filtered_results = [r for r in filtered_results
                                    if str(r.get('client_mark', {}).get('class', '')) in ref_class_list]

        # STEP 6: Apply custom match classes filter  
        if match_classes:
            match_class_list = [cls.strip() for cls in match_classes.split(',') if cls.strip()]
            if match_class_list:
                filtered_results = [r for r in filtered_results
                                    if str(r.get('journal_mark', {}).get('class', '')) in match_class_list]


        # STEP 7: Apply search text filter
        if search_text and search_text.strip():
            search_lower = search_text.lower().strip()
            def matches_search(result):
                search_fields = [
                    result.get('client_text_display', ''),
                    result.get('journal_text_display', ''),
                    result.get('text1', ''),
                    result.get('text2', ''),
                    result.get('client_mark', {}).get('business_name', ''),
                    result.get('client_mark', {}).get('application_number', ''),
                    result.get('journal_mark', {}).get('company_name', ''),
                    result.get('journal_mark', {}).get('application_number', ''),
                    result.get('logo_name', '')
                ]
                combined_text = ' '.join(str(field) for field in search_fields if field).lower()
                return search_lower in combined_text

            filtered_results = [r for r in filtered_results if matches_search(r)]
            print(f"📊 After search text filter ('{search_text}'): {len(filtered_results)} results")

        # STEP 8: Sort results by risk priority and score
        def risk_priority(risk_level):
            priority_map = {'High': 1, 'Medium': 2, 'Low': 3, 'No Risk': 4}
            return priority_map.get(risk_level, 5)

        filtered_results.sort(key=lambda x: (
            risk_priority(x.get('risk_level', 'No Risk')),
            -(x.get('final_score', 0))
        ))

        # STEP 9: Apply pagination AFTER all filters
        total_filtered = len(filtered_results)
        start = (page - 1) * per_page
        end = start + per_page
        paginated_results = filtered_results[start:end]

        print(f"📊 Final pagination: showing {len(paginated_results)} of {total_filtered} filtered results")

        # Calculate statistics on filtered results
        high_risk_count = sum(1 for r in filtered_results if r.get('risk_level') == 'High')
        medium_risk_count = sum(1 for r in filtered_results if r.get('risk_level') == 'Medium')
        low_risk_count = sum(1 for r in filtered_results if r.get('risk_level') == 'Low')
        device_count = sum(1 for r in filtered_results if r.get('comparison_type') == 'device_mark')
        word_count = sum(1 for r in filtered_results if r.get('comparison_type') == 'word_mark')

        # Format paginated results for frontend
        batch_results = []
        for i, result in enumerate(paginated_results):
            try:
                client_mark = result.get('client_mark', {})
                journal_mark = result.get('journal_mark', {})

                formatted_result = {
                    "id": result.get('id', str(uuid.uuid4())),
                    "risk_level": result.get('risk_level', 'No Risk'),
                    "comparison_type": result.get('comparison_type', 'device_mark'),
                    "final_score": round(float(result.get('final_score', 0)), 2),
                    "visual_score": round(float(result.get('visual_score', 0)), 2),
                    "text_score": round(float(result.get('text_score', 0)), 2),
                    "logo_name": journal_mark.get('company_name', f"Result {i+1}"),
                    "logo_path": convert_path_to_url(journal_mark.get('image_path')),
                    "text1": result.get('text1', ''),
                    "text2": result.get('text2', ''),
                    "infringement_detected": result.get('infringement_detected', False),
                    "client_mark": {
                        "application_number": client_mark.get('application_number', client_mark.get('app_no', 'N/A')),
                        "business_name": client_mark.get('business_name', client_mark.get('prop_name', 'N/A')),
                        "class": str(client_mark.get('class', 'N/A')),
                        "date_of_app": client_mark.get('date_of_app', 'N/A'),
                        "status": client_mark.get('status', 'N/A'),
                        "class_description": client_mark.get('goods_services', client_mark.get('class_description', 'N/A')),
                        "image_path": convert_path_to_url(client_mark.get('image_path'))
                    },
                    "journal_mark": {
                        "application_number": journal_mark.get('application_number', 'N/A'),
                        "company_name": journal_mark.get('company_name', 'N/A'),
                        "class": str(journal_mark.get('class', 'N/A')),
                        "application_date": journal_mark.get('application_date', 'N/A'),
                        "journal_date": journal_mark.get('journal_date', 'N/A'),
                        "class_description": journal_mark.get('goods_services', journal_mark.get('class_description', 'N/A'))
                    },
                    "client_text_display": result.get('client_text_display', ''),
                    "journal_text_display": result.get('journal_text_display', ''),
                    "text_details": result.get('text_details', ''),
                    "visual_details": result.get('visual_details', '')
                }
                batch_results.append(formatted_result)
                
            except Exception as e:
                print(f"❌ Error formatting result {i}: {e}")
                continue

        # Build response with filter information
        response_data = {
            "session_id": session_id,
            "total_reference_images": session.get('total_comparisons', 0),
            "processed_reference_images": session.get('processed_comparisons', 0),
            "total_processing_time": session.get('processing_time', 0),
            "summary": {
                "total_comparisons": session.get('total_comparisons', 0),
                "high_risk_found": high_risk_count,
                "medium_risk_found": medium_risk_count,
                "low_risk_found": low_risk_count,
                "no_risk_found": 0,
                "device_mark_count": device_count,
                "word_mark_count": word_count,
                "filtered_total": total_filtered,  # Total after all filters
                "total_infringements": high_risk_count  # Only high risk as infringements
            },
            "batch_results": batch_results,
            "pagination": {
                "page": page,
                "per_page": per_page,
                "total_pages": math.ceil(total_filtered / per_page) if total_filtered > 0 else 1,
                "total": total_filtered  # This is now the filtered total
            },
            "applied_filters": {
                "risk_level": risk_level,
                "search_text": search_text,
                "class_filter": class_filter,
                "comparison_type": comparison_type,
                "reference_classes": reference_classes,
                "match_classes": match_classes
            }
        }
        
        print(f"✅ Response built successfully with {len(batch_results)} batch results")
        return response_data

    except HTTPException as he:
        raise he
    except Exception as e:
        print(f"❌ Unexpected error in results endpoint: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")



# ================================
# DEBUG ENDPOINTS (UNCHANGED)
# ================================

@app.get("/api/debug/device-marks-status")
async def debug_device_marks_status():
    """Debug device marks specifically"""
    try:
        analyzer = DatabaseTrademarkAnalyzer()
        
        # Test both client and journal device marks
        client_device_marks = analyzer.get_client_device_marks(20)
        journal_device_marks = analyzer.get_journal_device_marks(100)
        
        return {
            "client_device_marks": {
                "count": len(client_device_marks),
                "sample": client_device_marks[:3] if client_device_marks else [],
                "database_checked": True
            },
            "journal_device_marks": {
                "count": len(journal_device_marks),
                "sample": journal_device_marks[:3] if journal_device_marks else [],
                "database_checked": True
            },
            "issues": {
                "no_client_device_data": len(client_device_marks) == 0,
                "no_journal_device_data": len(journal_device_marks) == 0,
                "analysis_will_fail": len(client_device_marks) == 0 or len(journal_device_marks) == 0
            }
        }
    except Exception as e:
        return {"error": str(e)}

@app.post("/api/analysis/{session_id}/force-complete")
async def force_complete_session(session_id: str):
    """Emergency fix for stuck sessions"""
    try:
        success = db_manager.update_analysis_session(
            session_id,
            status='completed',
            completed_at=True,
            error_message="Manually completed due to large dataset"
        )
        return {"success": success, "message": "Session force completed"}
    except Exception as e:
        return {"error": str(e)}

@app.get("/api/debug/database-status")
async def check_database_status():
    """Check if required databases exist and are accessible"""
    db_status = {}
    
    # Check client database
    client_db_path = 'client_device_mark.db'
    db_status['client_db'] = {
        'path': client_db_path,
        'exists': os.path.exists(client_db_path),
        'readable': False,
        'record_count': 0
    }
    
    if os.path.exists(client_db_path):
        try:
            conn = sqlite3.connect(client_db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM trademark_data WHERE API_imagepath IS NOT NULL")
            db_status['client_db']['record_count'] = cursor.fetchone()[0]
            db_status['client_db']['readable'] = True
            conn.close()
        except Exception as e:
            db_status['client_db']['error'] = str(e)
    
    # Check journal database
    journal_db_path = 'journal_devicemark.db'
    db_status['journal_db'] = {
        'path': journal_db_path,
        'exists': os.path.exists(journal_db_path),
        'readable': False,
        'record_count': 0
    }
    
    if os.path.exists(journal_db_path):
        try:
            conn = sqlite3.connect(journal_db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM trademarks WHERE logo_path IS NOT NULL")
            db_status['journal_db']['record_count'] = cursor.fetchone()[0]
            db_status['journal_db']['readable'] = True
            conn.close()
        except Exception as e:
            db_status['journal_db']['error'] = str(e)
    
    return db_status

@app.get("/api/analysis/{session_id}/results-simple")
async def get_analysis_results_simple(session_id: str):
    """Simplified results endpoint for debugging"""
    try:
        print(f"🔍 Simple results test for session: {session_id}")
        
        session = db_manager.get_analysis_session(session_id)
        if not session:
            return {"error": "Session not found"}
        
        return {
            "session_id": session_id,
            "status": session.get('status'),
            "has_results": bool(session.get('results_json')),
            "results_length": len(session.get('results_json', '')),
            "message": "Simple endpoint working"
        }
    except Exception as e:
        print(f"❌ Error in simple endpoint: {e}")
        return {"error": str(e)}

@app.get("/api/analysis/{session_id}/debug")
async def debug_session(session_id: str):
    """Debug endpoint to check session state"""
    try:
        session = db_manager.get_analysis_session(session_id)
        if not session:
            return {"error": "Session not found", "session_id": session_id}

        debug_info = {
            "session_id": session_id,
            "status": session.get('status'),
            "has_results": bool(session.get('results_json')),
            "results_length": len(session.get('results_json', '')) if session.get('results_json') else 0,
            "total_comparisons": session.get('total_comparisons'),
            "processed_comparisons": session.get('processed_comparisons'),
            "completed_at": session.get('completed_at'),
            "error_message": session.get('error_message')
        }

        # Try to parse results
        if session.get('results_json'):
            try:
                results = json.loads(session['results_json'])
                debug_info["parsed_results_count"] = len(results)
                debug_info["sample_result"] = results[0] if results else None
            except Exception as e:
                debug_info["parse_error"] = str(e)

        return debug_info

    except Exception as e:
        return {"error": str(e), "session_id": session_id}

@app.get("/api/analysis/{session_id}/debug-results")
async def debug_results_composition(session_id: str):
    """Debug the composition of results to see why device marks are missing"""
    try:
        session = db_manager.get_analysis_session(session_id)
        if not session or not session.get('results_json'):
            return {"error": "No results found"}
        
        results = json.loads(session['results_json'])
        
        # Analyze result composition
        composition = {
            "total_results": len(results),
            "by_comparison_type": {},
            "by_risk_level": {},
            "by_type_and_risk": {},
            "sample_device_results": [],
            "sample_word_results": []
        }
        
        for result in results:
            comp_type = result.get('comparison_type', 'unknown')
            risk_level = result.get('risk_level', 'unknown')
            
            # Count by type
            composition["by_comparison_type"][comp_type] = composition["by_comparison_type"].get(comp_type, 0) + 1
            
            # Count by risk level
            composition["by_risk_level"][risk_level] = composition["by_risk_level"].get(risk_level, 0) + 1
            
            # Count by type and risk combination
            key = f"{comp_type}_{risk_level}"
            composition["by_type_and_risk"][key] = composition["by_type_and_risk"].get(key, 0) + 1
            
            # Collect samples
            if comp_type == 'device_mark' and len(composition["sample_device_results"]) < 3:
                composition["sample_device_results"].append({
                    "risk_level": risk_level,
                    "final_score": result.get('final_score', 0),
                    "visual_score": result.get('visual_score', 0),
                    "text_score": result.get('text_score', 0),
                    "has_client_mark": bool(result.get('client_mark')),
                    "has_journal_mark": bool(result.get('journal_mark'))
                })
            elif comp_type == 'word_mark' and len(composition["sample_word_results"]) < 3:
                composition["sample_word_results"].append({
                    "risk_level": risk_level,
                    "final_score": result.get('final_score', 0),
                    "text_score": result.get('text_score', 0),
                    "has_client_mark": bool(result.get('client_mark')),
                    "has_journal_mark": bool(result.get('journal_mark'))
                })
        
        return composition
        
    except Exception as e:
        return {"error": str(e)}

@app.get("/api/debug/database-schema")
async def debug_database_schema():
    """Debug database schema to find correct column names"""
    try:
        conn = sqlite3.connect('trademark_api.db')
        cursor = conn.cursor()
        
        # Get table schema
        cursor.execute("PRAGMA table_info(analysis_sessions)")
        columns = cursor.fetchall()
        
        schema_info = {
            "table": "analysis_sessions",
            "columns": [{"name": col[1], "type": col[2], "primary_key": bool(col[5])} for col in columns],
            "sample_records": []
        };
        
        # Get sample records to see which column contains session IDs
        cursor.execute("SELECT * FROM analysis_sessions ORDER BY created_at DESC LIMIT 3")
        sample_rows = cursor.fetchall();
        
        for row in sample_rows:
            record = {};
            for i, col_info in enumerate(columns) :
                col_name = col_info[1];
                value = row[i] if i < len(row) else None;
                record[col_name] = str(value)[:50] if value else None  # Truncate long values
            schema_info["sample_records"].append(record);
        
        conn.close();
        return schema_info;
        
    except Exception as e:
        return {"error": str(e)}

@app.get("/api/analysis/{session_id}/risk-breakdown")
async def get_risk_breakdown(session_id: str):
    """Get detailed risk level breakdown"""
    session = db_manager.get_analysis_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Analysis session not found")

    if session['status'] != 'completed':
        raise HTTPException(status_code=400, detail="Analysis not completed yet")

    try:
        all_results = json.loads(session['results_json'])
    except Exception as e:
        raise HTTPException(status_code=500, detail="Failed to parse results")

    # Categorize by risk level
    risk_breakdown = {
        'High': [],
        'Medium': [],
        'Low': [],
        'No Risk': []  # Will be empty since we filter them out
    }

    for result in all_results:
        risk_level = result.get('risk_level', 'No Risk')
        if risk_level in risk_breakdown:
            risk_breakdown[risk_level].append({
                'final_score': result.get('final_score', 0),
                'comparison_type': result.get('comparison_type', 'unknown')
            })

    # Calculate statistics for each risk level
    stats = {}
    for risk_level, results in risk_breakdown.items():
        if results:
            scores = [r['final_score'] for r in results]
            stats[risk_level] = {
                'count': len(results),
                'max_score': max(scores),
                'min_score': min(scores),
                'avg_score': sum(scores) / len(scores),
                'device_count': sum(1 for r in results if r['comparison_type'] == 'device_mark'),
                'word_count': sum(1 for r in results if r['comparison_type'] == 'word_mark')
            }
        else:
            stats[risk_level] = {
                'count': 0,
                'max_score': 0,
                'min_score': 0,
                'avg_score': 0,
                'device_count': 0,
                'word_count': 0
            }

    return {
        'session_id': session_id,
        'risk_breakdown': stats,
        'total_results': len(all_results)
    }

@app.get("/api/analysis/{session_id}/debug-full")
async def debug_full_results(session_id: str):
    """Debug endpoint to see complete result breakdown"""
    try:
        session = db_manager.get_analysis_session(session_id)
        if not session or not session.get('results_json'):
            return {"error": "No results found"}
        
        results = json.loads(session['results_json'])
        
        # Complete analysis
        analysis = {
            "total_stored_results": len(results),
            "by_comparison_type": {},
            "by_risk_level": {},
            "by_score_ranges": {
                "0-10": 0, "10-20": 0, "20-30": 0, "30-40": 0, 
                "40-50": 0, "50-60": 0, "60-70": 0, "70-80": 0, 
                "80-90": 0, "90-100": 0
            },
            "sample_high_scores": [],
            "sample_low_scores": [],
            "storage_vs_generated": {
                "total_comparisons_expected": session.get('total_comparisons', 0),
                "results_actually_stored": len(results),
                "data_loss_percentage": 0
            }
        }
        
        # Analyze each result
        for result in results:
            # Count by type
            comp_type = result.get('comparison_type', 'unknown')
            analysis["by_comparison_type"][comp_type] = analysis["by_comparison_type"].get(comp_type, 0) + 1
            
            # Count by risk level
            risk_level = result.get('risk_level', 'unknown')
            analysis["by_risk_level"][risk_level] = analysis["by_risk_level"].get(risk_level, 0) + 1
            
            # Count by score ranges
            final_score = result.get('final_score', 0)
            score_range = f"{int(final_score//10)*10}-{int(final_score//10)*10+10}"
            if score_range in analysis["by_score_ranges"]:
                analysis["by_score_ranges"][score_range] += 1
            
            # Collect samples
            if final_score >= 70 and len(analysis["sample_high_scores"]) < 5:
                analysis["sample_high_scores"].append({
                    "score": final_score,
                    "risk": risk_level,
                    "type": comp_type
                })
            elif final_score <= 30 and len(analysis["sample_low_scores"]) < 5:
                analysis["sample_low_scores"].append({
                    "score": final_score,
                    "risk": risk_level,
                    "type": comp_type
                })
        
        # Calculate data loss
        expected = session.get('total_comparisons', 0)
        actual = len(results)
        if expected > 0:
            loss_pct = ((expected - actual) / expected) * 100
            analysis["storage_vs_generated"]["data_loss_percentage"] = round(loss_pct, 2)
        
        return analysis
        
    except Exception as e:
        return {"error": str(e)}

@app.get("/api/analysis/{session_id}/summary")
async def get_analysis_summary(session_id: str):
    """Get overall analysis summary for dashboard"""
    session = db_manager.get_analysis_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    if session['status'] != 'completed':
        progress = 0
        if session.get('total_comparisons', 0) > 0:
            progress = (session.get('processed_comparisons', 0) / session['total_comparisons']) * 100

        return {
            "session_id": session_id,
            "status": session['status'],
            "progress": progress,
            "current_step": f"Processed {session.get('processed_comparisons', 0)} of {session.get('total_comparisons', 0)} comparisons"
        }

    all_results = json.loads(session['results_json'])
    device_results = [r for r in all_results if r.get('comparison_type') == 'device_mark']
    word_results = [r for r in all_results if r.get('comparison_type') == 'word_mark']

    return {
        "session_id": session_id,
        "status": "completed",
        "total_comparisons": session.get('total_comparisons', 0),
        "processing_time": session.get('processing_time', 0),
        "device_marks": {
            "total": len(device_results),
            "high_risk": sum(1 for r in device_results if r.get('risk_level') == 'High'),
            "medium_risk": sum(1 for r in device_results if r.get('risk_level') == 'Medium'),
            "low_risk": sum(1 for r in device_results if r.get('risk_level') == 'Low')
        },
        "word_marks": {
            "total": len(word_results),
            "high_risk": sum(1 for r in word_results if r.get('risk_level') == 'High'),
            "medium_risk": sum(1 for r in word_results if r.get('risk_level') == 'Medium'),
            "low_risk": sum(1 for r in word_results if r.get('risk_level') == 'Low')
        }
    }

# ================================
# OTHER ENDPOINTS (UNCHANGED)
# ================================

@app.get("/api/analysis/history")
async def get_analysis_history():
    """Get analysis history"""
    try:
        history = db_manager.get_analysis_history()
        return history if history else []
    except Exception as e:
        return []

@app.get("/api/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "version": "1.0.0"
    }

@app.get("/api/clients")
async def get_client_data():
    """Get client trademark data summary"""
    device_count = 0
    word_count = 0

    if os.path.exists('client_device_mark.db'):
        try:
            conn = sqlite3.connect('client_device_mark.db')
            cursor = conn.cursor()
            cursor.execute('SELECT COUNT(*) FROM trademark_data WHERE API_imagepath IS NOT NULL AND API_imagepath != ""')
            device_count = cursor.fetchone()[0]
            conn.close()
        except Exception as e:
            device_count = 0

    if os.path.exists('client_word_mark.db'):
        try:
            conn = sqlite3.connect('client_word_mark.db')
            cursor = conn.cursor()
            cursor.execute('SELECT COUNT(*) FROM trademark_data WHERE API_tmAppliedFor IS NOT NULL AND API_tmAppliedFor != ""')
            word_count = cursor.fetchone()[0]
            conn.close()
        except Exception as e:
            word_count = 0

    return {
        "device_marks": device_count,
        "word_marks": word_count,
        "total": device_count + word_count
    }

@app.get("/api/reports")
async def get_reports():
    """Get all exported reports"""
    try:
        reports = db_manager.get_reports()
        return {"reports": reports} if reports else {"reports": []}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch reports: {str(e)}")

@app.get("/api/journals")
async def get_journals():
    """Get all uploaded journals"""
    try:
        journals = db_manager.get_journal_history()
        return journals if journals else []
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch journals: {str(e)}")

@app.get("/api/journals/{journal_id}")
async def get_journal_details(journal_id: str):
    """Get individual journal details"""
    try:
        journal = db_manager.get_journal_by_id(journal_id)
        if not journal:
            raise HTTPException(status_code=404, detail="Journal not found")
        return journal
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch journal details: {str(e)}")

@app.post("/api/reports/export")
async def export_report(
    session_id: str = Form(...),
    title: str = Form(...),
    report_type: str = Form("analysis"),
    format: str = Form("pdf")
):
    """Export analysis results as report"""
    try:
        session = db_manager.get_analysis_session(session_id)
        if not session:
            raise HTTPException(status_code=404, detail="Analysis session not found")

        if session['status'] != 'completed':
            raise HTTPException(status_code=400, detail="Analysis not completed yet")

        # Generate report ID
        report_id = str(uuid.uuid4())

        # Store export request
        export_data = {
            "session_id": session_id,
            "title": title,
            "type": report_type,
            "format": format,
            "results_count": session.get('total_comparisons', 0)
        }

        # Insert into exported_reports table
        conn = db_manager.get_connection()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO exported_reports (id, session_id, title, type, format, data_json, file_path)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            report_id,
            session_id,
            title,
            report_type,
            format,
            json.dumps(export_data),
            f"reports/{report_id}.{format}"
        ))
        conn.commit()
        conn.close()

        return {
            "report_id": report_id,
            "message": "Report export request created successfully",
            "title": title,
            "format": format
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to export report: {str(e)}")

@app.get("/api/clients/device-marks")
async def get_client_device_marks(
    page: int = Query(1, ge=1, description="Page number"),
    per_page: int = Query(200, ge=1, le=500, description="Results per page")
):
    """Get all client device marks from database with pagination"""
    if not os.path.exists('client_device_mark.db'):
        return {"device_marks": [], "pagination": {"page": 1, "per_page": per_page, "total": 0, "pages": 0}}

    try:
        conn = sqlite3.connect('client_device_mark.db')
        cursor = conn.cursor()
        
        # Get total count first
        cursor.execute('''
            SELECT COUNT(*) FROM trademark_data
            WHERE API_imagepath IS NOT NULL AND API_imagepath != ''
        ''')
        total_count = cursor.fetchone()[0]
        
        # Get paginated results - INCLUDE API_validUpto
        offset = (page - 1) * per_page
        cursor.execute('''
            SELECT API_appno, API_dateOfApp, API_class, API_status, API_tmAppliedFor,
                   API_userDetail, API_validUpto, API_propName, API_buisnessName,
                   API_imagepath, API_goodsAndSerice
            FROM trademark_data
            WHERE API_imagepath IS NOT NULL AND API_imagepath != ''
            ORDER BY API_appno DESC
            LIMIT ? OFFSET ?
        ''', (per_page, offset))
        
        results = cursor.fetchall()
        conn.close()

        device_marks = []
        for row in results:
            local_path = row[9]
            web_url = convert_path_to_url(local_path)
            device_marks.append({
                'API_appno': row[0],
                'API_dateOfApp': row[1],
                'API_class': row[2],
                'API_status': row[3],
                'API_tmAppliedFor': row[4],
                'API_userDetail': row[5],
                'API_validUpto': row[6],  # Valid Upto data
                'API_propName': row[7],
                'API_buisnessName': row[8],
                'API_imagepath': web_url,
                'API_goodsAndserice': row[10]
            })
            
        return {
            "device_marks": device_marks,
            "pagination": {
                "page": page,
                "per_page": per_page,
                "total": total_count,
                "pages": math.ceil(total_count / per_page) if total_count > 0 else 1
            }
        }
    except Exception as e:
        print(f"❌ Error loading client device marks: {e}")
        return {"device_marks": [], "pagination": {"page": 1, "per_page": per_page, "total": 0, "pages": 0}}

@app.get("/api/clients/word-marks")
async def get_client_word_marks(
    page: int = Query(1, ge=1, description="Page number"),
    per_page: int = Query(200, ge=1, le=500, description="Results per page")
):
    """Get all client word marks from database with pagination"""
    if not os.path.exists('client_word_mark.db'):
        return {"word_marks": [], "pagination": {"page": 1, "per_page": per_page, "total": 0, "pages": 0}}

    try:
        conn = sqlite3.connect('client_word_mark.db')
        cursor = conn.cursor()
        
        # Get total count first
        cursor.execute('''
            SELECT COUNT(*) FROM trademark_data
            WHERE API_tmAppliedFor IS NOT NULL AND API_tmAppliedFor != ''
        ''')
        total_count = cursor.fetchone()[0]
        
        # Get paginated results - INCLUDE API_validUpto
        offset = (page - 1) * per_page
        cursor.execute('''
            SELECT API_appno, API_dateOfApp, API_class, API_status, API_tmAppliedFor,
                   API_userDetail, API_validUpto, API_propName, API_buisnessName,
                   API_goodsAndserice
            FROM trademark_data
            WHERE API_tmAppliedFor IS NOT NULL AND API_tmAppliedFor != ''
            ORDER BY API_appno DESC
            LIMIT ? OFFSET ?
        ''', (per_page, offset))
        
        results = cursor.fetchall()
        conn.close()

        word_marks = []
        for row in results:
            word_marks.append({
                'API_appno': row[0],
                'API_dateOfApp': row[1],
                'API_class': row[2],
                'API_status': row[3],
                'API_tmAppliedFor': row[4],
                'API_userDetail': row[5],
                'API_validUpto': row[6],  # Valid Upto data
                'API_propName': row[7],
                'API_buisnessName': row[8],
                'API_goodsAndserice': row[9]
            })
            
        return {
            "word_marks": word_marks,
            "pagination": {
                "page": page,
                "per_page": per_page,
                "total": total_count,
                "pages": math.ceil(total_count / per_page) if total_count > 0 else 1
            }
        }
    except Exception as e:
        print(f"❌ Error loading client word marks: {e}")
        return {"word_marks": [], "pagination": {"page": 1, "per_page": per_page, "total": 0, "pages": 0}}
    
    
@app.get("/api/analysis/{session_id}/results-unfiltered")
async def get_unfiltered_results(session_id: str):
    """Get all results including No Risk for debugging"""
    try:
        session = db_manager.get_analysis_session(session_id)
        if not session:
            return {"error": "Session not found"}
        
        if not session.get('results_json'):
            return {"error": "No results found"}
        
        results = json.loads(session['results_json'])
        
        # Analyze composition
        analysis = {
            "total_results": len(results),
            "device_marks": len([r for r in results if r.get('comparison_type') == 'device_mark']),
            "word_marks": len([r for r in results if r.get('comparison_type') == 'word_mark']),
            "risk_distribution": {},
            "device_risk_distribution": {},
            "word_risk_distribution": {}
        }
        
        for result in results:
            risk = result.get('risk_level', 'Unknown')
            comp_type = result.get('comparison_type', 'unknown')
            
            analysis["risk_distribution"][risk] = analysis["risk_distribution"].get(risk, 0) + 1
            
            if comp_type == 'device_mark':
                analysis["device_risk_distribution"][risk] = analysis["device_risk_distribution"].get(risk, 0) + 1
            elif comp_type == 'word_mark':
                analysis["word_risk_distribution"][risk] = analysis["word_risk_distribution"].get(risk, 0) + 1
        
        return analysis
        
    except Exception as e:
        return {"error": str(e)}

# WebSocket endpoint for real-time progress updates
@app.websocket("/api/analysis/{session_id}/progress")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    await websocket.accept()
    websocket_connections[session_id] = websocket
    
    try:
        while True:
            # Keep connection alive and send progress updates
            session = db_manager.get_analysis_session(session_id)
            if session:
                progress_data = {
                    "session_id": session_id,
                    "status": session.get('status', 'unknown'),
                    "progress_percent": 0,
                    "processed_comparisons": session.get('processed_comparisons', 0),
                    "total_comparisons": session.get('total_comparisons', 0)
                }

                if session.get('total_comparisons', 0) > 0:
                    progress_data["progress_percent"] = (session.get('processed_comparisons', 0) / session['total_comparisons']) * 100

                await websocket.send_json(progress_data)
                
                # Break if analysis is completed or failed
                if session.get('status') in ['completed', 'failed']:
                    break
                    
            await asyncio.sleep(2)
            
    except WebSocketDisconnect:
        pass
    except Exception as e:
        print(f"WebSocket error: {e}")
    finally:
        # Clean up connection
        if session_id in websocket_connections:
            del websocket_connections[session_id]

@app.get("/api/journals/{journal_id}/data")
async def get_journal_data(
    journal_id: str,
    page: int = Query(1, ge=1, description="Page number"),
    per_page: int = Query(100, ge=1, le=200, description="Results per page"),  # CHANGED: Default to 100
    entry_type: str = Query("all", description="Filter by entry type: all, device, word")
):
    """Get journal trademark entries data"""
    try:
        print(f"🔍 Getting journal data for ID: {journal_id}")
        
        # Get journal info first
        journal = db_manager.get_journal_by_id(journal_id)
        if not journal:
            raise HTTPException(status_code=404, detail="Journal not found")
        
        print(f"📋 Journal found: {journal['journal_no']}")
        
        # Get entries from both device and word databases
        entries = []
        
        # Get device marks from journal database - REMOVED LIMIT
        if os.path.exists('journal_devicemark.db'):
            try:
                conn = sqlite3.connect('journal_devicemark.db')
                cursor = conn.cursor()
                
                # CHANGED: Removed LIMIT 1000 to get ALL records
                cursor.execute('''
                    SELECT application_number, application_date, proprietor_name,
                           address, goods_services, logo_path, class,
                           entity_type, address_for_service, usage_details, location_of_use
                    FROM trademarks
                    WHERE logo_path IS NOT NULL AND logo_path != ''
                    ORDER BY application_number DESC
                ''')
                
                device_results = cursor.fetchall()
                conn.close()
                
                print(f"📱 Found {len(device_results)} device marks (ALL RECORDS)")
                
                for i, row in enumerate(device_results):
                    # CHANGED: Don't check if file exists, just include all records
                    entries.append({
                        'id': f'device_{i}',
                        'serial_number': i + 1,
                        'application_number': row[0] or f'DEV-{i+1}',
                        'application_date': row[1] or 'N/A',
                        'company_name': row[2] or 'Unknown Company',
                        'proprietor_name': row[2] or 'Unknown',
                        'address': row[3] or 'N/A',
                        'goods_services': row[4] or 'N/A',
                        'device_image': convert_path_to_url(row[5]) if row[5] else '/placeholder.svg',
                        'class': row[6] or 'N/A',
                        'entity_type': row[7] or 'Individual',
                        'address_for_service': row[8] or 'N/A',
                        'trademark_name': '',
                        'legal_status': 'Published',
                        'entry_type': 'Device Mark'
                    })
                        
            except Exception as e:
                print(f"❌ Error loading device marks: {e}")
        
        # Get word marks from journal database - REMOVED LIMIT
        if os.path.exists('journal_wordmark.db'):
            try:
                conn = sqlite3.connect('journal_wordmark.db')
                cursor = conn.cursor()
                
                # CHANGED: Removed LIMIT 1000 to get ALL records
                cursor.execute('''
                    SELECT application_number, application_date, proprietor_name,
                           address, goods_services, word_mark, class,
                           entity_type, address_for_service, usage_details, location_of_use
                    FROM trademarks
                    WHERE word_mark IS NOT NULL AND word_mark != ''
                    ORDER BY application_number DESC
                ''')
                
                word_results = cursor.fetchall()
                conn.close()
                
                print(f"📝 Found {len(word_results)} word marks (ALL RECORDS)")
                
                for i, row in enumerate(word_results):
                    entries.append({
                        'id': f'word_{i}',
                        'serial_number': len([e for e in entries if e['entry_type'] == 'Device Mark']) + i + 1,
                        'application_number': row[0] or f'WRD-{i+1}',
                        'application_date': row[1] or 'N/A',
                        'company_name': row[2] or 'Unknown Company',
                        'proprietor_name': row[2] or 'Unknown',
                        'address': row[3] or 'N/A',
                        'goods_services': row[4] or 'N/A',
                        'device_image': None,
                        'class': row[6] or 'N/A',
                        'entity_type': row[7] or 'Individual',
                        'address_for_service': row[8] or 'N/A',
                        'trademark_name': row[5] or '',
                        'legal_status': 'Published',
                        'entry_type': 'Word Mark'
                    })
                        
            except Exception as e:
                print(f"❌ Error loading word marks: {e}")
        
        # Filter by entry type if specified
        if entry_type == "device":
            entries = [e for e in entries if e['entry_type'] == 'Device Mark']
        elif entry_type == "word":
            entries = [e for e in entries if e['entry_type'] == 'Word Mark']
        
        # Apply pagination with 100 per page
        total_entries = len(entries)
        start = (page - 1) * per_page
        end = start + per_page
        paginated_entries = entries[start:end]
        
        print(f"📊 Returning {len(paginated_entries)} entries out of {total_entries} total (page {page} of {math.ceil(total_entries / per_page) if total_entries > 0 else 1})")
        
        return {
            'journal_info': {
                'id': journal['id'],
                'journal_no': journal['journal_no'],
                'journal_date': journal['journal_date'],
                'upload_date': journal['upload_date'],
                'total_device_entries': len([e for e in entries if e['entry_type'] == 'Device Mark']),
                'total_word_entries': len([e for e in entries if e['entry_type'] == 'Word Mark']),
                'status': journal['status'],
                'pdf_filename': journal['pdf_filename']
            },
            'entries': paginated_entries,
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': total_entries,
                'pages': math.ceil(total_entries / per_page) if total_entries > 0 else 1
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Error in get_journal_data: {e}")
        print(f"❌ Traceback: {traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch journal data: {str(e)}")
