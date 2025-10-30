import os
import uuid
import asyncio
import json
import math
import time
import signal
from datetime import datetime
from typing import Optional, List, Dict, Any
from pathlib import Path
from contextlib import asynccontextmanager
import torch
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pydantic import BaseModel, Field

# Import your existing modules
from text_similarity import EnhancedTrademarkAnalyzer
from text_extraction_groq import TextExtractor
from test_visual_similarity import VisualSimilarityAnalyzer
from journal_processor import process_trademarks, extract_data_from_pdf

# ================================
# UTILITY FUNCTIONS
# ================================

def convert_path_to_url(file_path):
    """Convert file system path to web-accessible URL"""
    if not file_path:
        return "/placeholder.png"
    
    file_path = str(file_path).replace("\\", "/")
    
    if os.path.isabs(file_path):
        filename = os.path.basename(file_path)
        if os.path.exists(os.path.join("downloaded_images", filename)):
            return f"http://localhost:8000/downloaded_images/{filename}"
        elif os.path.exists(os.path.join("extracted_logos", filename)):
            return f"http://localhost:8000/extracted_logos/journal/{filename}"
        elif os.path.exists(file_path):
            import shutil
            os.makedirs("downloaded_images", exist_ok=True)
            dest_path = os.path.join("downloaded_images", filename)
            try:
                shutil.copy2(file_path, dest_path)
                return f"http://localhost:8000/downloaded_images/{filename}"
            except:
                pass
    
    filename = os.path.basename(file_path)
    if "downloaded_images" in file_path or filename.startswith("image_"):
        return f"http://localhost:8000/downloaded_images/{filename}"
    elif "extracted_logos" in file_path:
        return f"http://localhost:8000/extracted_logos/journal/{filename}"
    else:
        return f"http://localhost:8000/downloaded_images/{filename}"

# ================================
# DATABASE MODELS & SETUP
# ================================

class DatabaseManager:
    def __init__(self, db_path="trademark_api.db"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.init_database()
        self.migrate_database()

    def get_connection(self):
        return sqlite3.connect(self.db_path)

    def init_database(self):
        """Initialize database tables with ALL required columns"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS analysis_sessions (
                    id TEXT PRIMARY KEY,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    completed_at TIMESTAMP,
                    status TEXT DEFAULT 'pending',
                    config_json TEXT,
                    results_json TEXT,
                    total_comparisons INTEGER DEFAULT 0,
                    processed_comparisons INTEGER DEFAULT 0,
                    high_risk_found INTEGER DEFAULT 0,
                    medium_risk_found INTEGER DEFAULT 0,
                    low_risk_found INTEGER DEFAULT 0,
                    no_risk_found INTEGER DEFAULT 0,
                    processing_time REAL DEFAULT 0,
                    error_message TEXT,
                    journal_name TEXT
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS journal_metadata (
                    id TEXT PRIMARY KEY,
                    journal_no TEXT,
                    journal_date TEXT,
                    upload_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    total_device_entries INTEGER DEFAULT 0,
                    total_word_entries INTEGER DEFAULT 0,
                    status TEXT DEFAULT 'active',
                    pdf_filename TEXT,
                    pdf_path TEXT
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS exported_reports (
                    id TEXT PRIMARY KEY,
                    session_id TEXT,
                    title TEXT,
                    type TEXT,
                    format TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    file_path TEXT,
                    data_json TEXT,
                    FOREIGN KEY (session_id) REFERENCES analysis_sessions (id)
                )
            ''')

            conn.commit()
            conn.close()
            print("✅ Database initialized successfully")
        except Exception as e:
            print(f"❌ Database initialization error: {e}")

    def migrate_database(self):
        """Migrate database schema to add missing columns"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()

            missing_columns = [
                ('journal_name', 'TEXT'),
                ('low_risk_found', 'INTEGER DEFAULT 0')
            ]

            for column_name, column_type in missing_columns:
                try:
                    cursor.execute(f'ALTER TABLE analysis_sessions ADD COLUMN {column_name} {column_type}')
                except sqlite3.OperationalError as e:
                    if "duplicate column name" not in str(e):
                        print(f"⚠️ Could not add {column_name}: {e}")

            conn.commit()
            conn.close()
            print("✅ Database migration completed")
        except Exception as e:
            print(f"❌ Database migration error: {e}")

    def create_analysis_session(self, session_id: str, config: dict):
        """Create new analysis session"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            journal_name = os.path.basename(config.get('journal_pdf_path', 'unknown.pdf'))
            cursor.execute('''
                INSERT INTO analysis_sessions (id, config_json, journal_name, status)
                VALUES (?, ?, ?, ?)
            ''', (session_id, json.dumps(config), journal_name, 'pending'))
            conn.commit()
            conn.close()
            return True
        except Exception as e:
            return False

    def update_analysis_session(self, session_id: str, **kwargs):
        """Update analysis session with dynamic column checking"""
        try:
            if 'results' in kwargs:
                results = kwargs.pop('results')
                try:
                    import json
                    import numpy as np

                    class NumpyBoolEncoder(json.JSONEncoder):
                        def default(self, obj):
                            if isinstance(obj, np.bool_):
                                return bool(obj)
                            elif isinstance(obj, np.integer):
                                return int(obj)
                            elif isinstance(obj, np.floating):
                                return float(obj)
                            elif isinstance(obj, np.ndarray):
                                return obj.tolist()
                            return super().default(obj)

                    kwargs['results_json'] = json.dumps(results, cls=NumpyBoolEncoder, ensure_ascii=False)
                except Exception as json_error:
                    print(f"❌ JSON serialization failed: {json_error}")
                    return False

            conn = self.get_connection()
            cursor = conn.execute("PRAGMA table_info(analysis_sessions)")
            available_columns = [col[1] for col in cursor.fetchall()]

            filtered_kwargs = {}
            for key, value in kwargs.items():
                if key in available_columns or key == 'completed_at':
                    filtered_kwargs[key] = value

            set_clauses = []
            values = []
            for key, value in filtered_kwargs.items():
                if key == 'completed_at' and value is True:
                    set_clauses.append(f"{key} = datetime('now')")
                else:
                    set_clauses.append(f"{key} = ?")
                    values.append(value)

            if not set_clauses:
                return True

            values.append(session_id)

            where_column = 'id' if 'id' in available_columns else 'session_id'
            query = f"UPDATE analysis_sessions SET {', '.join(set_clauses)} WHERE {where_column} = ?"

            cursor = conn.execute(query, values)
            rows_affected = cursor.rowcount
            conn.commit()
            conn.close()
            
            return rows_affected > 0
        except Exception as e:
            print(f"❌ Database update error: {str(e)}")
            return False

    def get_analysis_session(self, session_id: str):
        """Get analysis session by ID"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM analysis_sessions WHERE id = ?', (session_id,))
            row = cursor.fetchone()
            conn.close()

            if row:
                columns = [description[0] for description in cursor.description]
                return dict(zip(columns, row))
            return None
        except Exception as e:
            return None

    def get_analysis_history(self):
        """Get analysis history"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id, created_at as date, journal_name as journalName,
                       total_comparisons as totalComparisons,
                       high_risk_found as highRiskFound,
                       medium_risk_found as mediumRiskFound,
                       no_risk_found as noRiskFound,
                       (high_risk_found + medium_risk_found) as infringements,
                       CASE
                           WHEN total_comparisons > 0
                           THEN ROUND((high_risk_found + medium_risk_found) * 100.0 / total_comparisons, 2)
                           ELSE 0
                       END as infringementRate,
                       processing_time as processingTime,
                       status
                FROM analysis_sessions
                WHERE status = 'completed'
                ORDER BY created_at DESC
                LIMIT 50
            ''')
            results = cursor.fetchall()
            conn.close()

            history = []
            for row in results:
                history.append({
                    'id': row[0],
                    'date': row[1],
                    'journalName': row[2] or 'Unknown Journal',
                    'totalComparisons': row[3] or 0,
                    'highRiskFound': row[4] or 0,
                    'mediumRiskFound': row[5] or 0,
                    'noRiskFound': row[6] or 0,
                    'infringements': row[7] or 0,
                    'infringementRate': row[8] or 0,
                    'processingTime': row[9] or 0,
                    'status': row[10] or 'unknown'
                })
            return history
        except Exception as e:
            return []

    def get_journal_history(self):
        """Get journal upload history"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id, journal_no, journal_date, upload_date,
                       total_device_entries, total_word_entries, status, pdf_filename
                FROM journal_metadata
                ORDER BY upload_date DESC
                LIMIT 50
            ''')
            results = cursor.fetchall()
            conn.close()

            journals = []
            for row in results:
                journals.append({
                    'id': row[0],
                    'journal_no': row[1] or 'N/A',
                    'journal_date': row[2] or 'N/A',
                    'upload_date': row[3],
                    'total_device_entries': row[4] or 0,
                    'total_word_entries': row[5] or 0,
                    'status': row[6] or 'unknown',
                    'pdf_filename': row[7] or 'N/A'
                })
            return journals
        except Exception as e:
            return []

    def get_journal_by_id(self, journal_id: str):
        """Get journal by ID"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id, journal_no, journal_date, upload_date,
                       total_device_entries, total_word_entries, status, pdf_filename, pdf_path
                FROM journal_metadata
                WHERE id = ?
            ''', (journal_id,))
            row = cursor.fetchone()
            conn.close()

            if row:
                return {
                    'id': row[0],
                    'journal_no': row[1] or 'N/A',
                    'journal_date': row[2] or 'N/A',
                    'upload_date': row[3],
                    'total_device_entries': row[4] or 0,
                    'total_word_entries': row[5] or 0,
                    'status': row[6] or 'unknown',
                    'pdf_filename': row[7] or 'N/A',
                    'pdf_path': row[8] or None
                }
            return None
        except Exception as e:
            return None

    def get_reports(self):
        """Get all exported reports"""
        try:
            conn = self.get_connection()
            cursor = conn.cursor()
            cursor.execute('''
                SELECT r.id, r.session_id, r.title, r.type, r.format, r.created_at,
                       COALESCE(json_extract(r.data_json, '$.results_count'), 0) as total_results
                FROM exported_reports r
                ORDER BY r.created_at DESC
                LIMIT 50
            ''')
            results = cursor.fetchall()
            conn.close()

            reports = []
            for row in results:
                reports.append({
                    'id': row[0],
                    'session_id': row[1],
                    'title': row[2],
                    'type': row[3],
                    'format': row[4],
                    'created_at': row[5],
                    'total_results': row[6]
                })
            return reports
        except Exception as e:
            return []

# ================================
# ENHANCED ANALYSIS CLASS - OPTIMIZED WITH CONCURRENT EXECUTION
# ================================

class DatabaseTrademarkAnalyzer:
    def __init__(self, cache_dir="cache"):
        self.cache_dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)

        # Initialize analyzers
        visual_cache = os.path.join(cache_dir, "combined_cache", "visual_cache")
        text_cache = os.path.join(cache_dir, "combined_cache", "text_cache")
        os.makedirs(visual_cache, exist_ok=True)
        os.makedirs(text_cache, exist_ok=True)

        self.visual_analyzer = VisualSimilarityAnalyzer(visual_cache)
        self.text_extractor = TextExtractor(text_cache)
        self.text_analyzer = EnhancedTrademarkAnalyzer()
        
        self.results = []
        self.session_id = None
        self.progress_callback = None
        self.start_time = None
        self.progress_lock = threading.Lock()
        self.total_progress = 0
        self.completed_comparisons = 0

        # Performance limits
        self.max_journal_device_limit = 500000000000
        self.max_journal_word_limit = 5000000000000
        self.max_client_device_limit = 2000000000000
        self.max_client_word_limit = 2000000000000

    def set_progress_callback(self, callback):
        self.progress_callback = callback

    def emit_progress(self, step: str, progress: float, **kwargs):
        if self.progress_callback:
            try:
                self.progress_callback(step, progress, **kwargs)
            except Exception as e:
                pass

    def update_progress(self, increment):
        """Thread-safe progress update"""
        with self.progress_lock:
            self.completed_comparisons += increment
            if self.total_progress > 0:
                progress_percent = min((self.completed_comparisons / self.total_progress) * 100, 100)
                self.emit_progress(
                    f"Processing comparisons: {self.completed_comparisons}/{self.total_progress}",
                    progress_percent,
                    processed_comparisons=self.completed_comparisons
                )

    def _parse_cache_entry(self, cache_entry):
        """Parse existing cache entry format"""
        import re
        if not cache_entry:
            return "", ""

        match = re.match(r'\{([^}]*)\},\s*(.*)', cache_entry)
        if match:
            comparison_text = match.group(1).strip()
            display_text = match.group(2).strip()
            return comparison_text, display_text
        else:
            return cache_entry, cache_entry

    def _get_comparison_text(self, comparison_text, display_text):
        """Apply special comparison rules"""
        if not comparison_text.strip() and display_text.strip():
            return display_text
        return comparison_text if comparison_text.strip() else display_text

    def _get_risk_level(self, score: float) -> str:
        """Get risk level based on score"""
        if score >= 70:
            return "High"
        elif score >= 50:
            return "Medium"
        elif score >= 40:
            return "Low"
        else:
            return "No Risk"

    def _clean_results_for_json(self, results):
        """Convert numpy types to Python native types for JSON serialization"""
        import numpy as np

        def convert_numpy_types(obj):
            if isinstance(obj, np.bool_):
                return bool(obj)
            elif isinstance(obj, np.integer):
                return int(obj)
            elif isinstance(obj, np.floating):
                return float(obj)
            elif isinstance(obj, np.ndarray):
                return obj.tolist()
            elif isinstance(obj, dict):
                return {key: convert_numpy_types(value) for key, value in obj.items()}
            elif isinstance(obj, list):
                return [convert_numpy_types(item) for item in obj]
            elif isinstance(obj, tuple):
                return tuple(convert_numpy_types(item) for item in obj)
            else:
                return obj

        return convert_numpy_types(results)

    def get_journal_device_marks_from_pdf(self, journal_pdf_path: str, limit: int = 5000000000):
        """Get journal device marks only from the specific PDF processed"""
        try:
            db_path = 'journal_devicemark.db'
            if not os.path.exists(db_path):
                return []

            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()

            pdf_filename = os.path.basename(journal_pdf_path)
            pdf_name_without_ext = os.path.splitext(pdf_filename)[0]

            cursor.execute('''
                SELECT application_number, application_date, proprietor_name,
                       address, goods_services, logo_path, class,
                       entity_type, address_for_service, usage_details, location_of_use
                FROM trademarks
                WHERE logo_path IS NOT NULL AND logo_path != ''
                AND source_file = ?
                LIMIT ?
            ''', (journal_pdf_path, limit))
            results = cursor.fetchall()

            if not results:
                cursor.execute('''
                    SELECT application_number, application_date, proprietor_name,
                           address, goods_services, logo_path, class,
                           entity_type, address_for_service, usage_details, location_of_use
                    FROM trademarks
                    WHERE logo_path IS NOT NULL AND logo_path != ''
                    AND (source_file LIKE ? OR source_file LIKE ?)
                    LIMIT ?
                ''', (f'%{pdf_filename}', f'%{pdf_name_without_ext}%', limit))
                results = cursor.fetchall()

            if not results:
                cursor.execute('''
                    SELECT application_number, application_date, proprietor_name,
                           address, goods_services, logo_path, class,
                           entity_type, address_for_service, usage_details, location_of_use
                    FROM trademarks
                    WHERE logo_path IS NOT NULL AND logo_path != ''
                    ORDER BY rowid DESC
                    LIMIT ?
                ''', (min(limit, 500000000000),))
                results = cursor.fetchall()

            conn.close()

            device_marks = []
            for row in results:
                logo_path = row[5]
                if logo_path and os.path.exists(logo_path):
                    device_marks.append({
                        'application_number': row[0],
                        'application_date': row[1],
                        'company_name': row[2],
                        'proprietor_name': row[2],
                        'address': row[3],
                        'goods_services': row[4],
                        'image_path': row[5],
                        'class': str(row[6]).strip() if row[6] else "",
                        'entity_type': row[7],
                        'address_for_service': row[8],
                        'usage_details': row[9],
                        'location_of_use': row[10],
                        'source': 'journal'
                    })

            return device_marks
        except Exception as e:
            print(f"❌ Error getting journal device marks: {str(e)}")
            return []

    def get_journal_word_marks_from_pdf(self, journal_pdf_path: str, limit: int = 50000000000):
        """Get journal word marks only from the specific PDF processed"""
        try:
            db_path = 'journal_wordmark.db'
            if not os.path.exists(db_path):
                return []

            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()

            pdf_filename = os.path.basename(journal_pdf_path)
            pdf_name_without_ext = os.path.splitext(pdf_filename)[0]

            cursor.execute('''
                SELECT application_number, application_date, proprietor_name,
                       address, goods_services, word_mark, class,
                       entity_type, address_for_service, usage_details, location_of_use
                FROM trademarks
                WHERE word_mark IS NOT NULL AND word_mark != ''
                AND source_file = ?
                LIMIT ?
            ''', (journal_pdf_path, limit))
            results = cursor.fetchall()

            if not results:
                cursor.execute('''
                    SELECT application_number, application_date, proprietor_name,
                           address, goods_services, word_mark, class,
                           entity_type, address_for_service, usage_details, location_of_use
                    FROM trademarks
                    WHERE word_mark IS NOT NULL AND word_mark != ''
                    AND (source_file LIKE ? OR source_file LIKE ?)
                    LIMIT ?
                ''', (f'%{pdf_filename}', f'%{pdf_name_without_ext}%', limit))
                results = cursor.fetchall()

            if not results:
                cursor.execute('''
                    SELECT application_number, application_date, proprietor_name,
                           address, goods_services, word_mark, class,
                           entity_type, address_for_service, usage_details, location_of_use
                    FROM trademarks
                    WHERE word_mark IS NOT NULL AND word_mark != ''
                    ORDER BY rowid DESC
                    LIMIT ?
                ''', (min(limit, 1000000),))
                results = cursor.fetchall()

            conn.close()

            word_marks = []
            for row in results:
                word_mark = row[5]
                if word_mark and word_mark.strip():
                    word_marks.append({
                        'application_number': row[0],
                        'application_date': row[1],
                        'company_name': row[2],
                        'proprietor_name': row[2],
                        'address': row[3],
                        'goods_services': row[4],
                        'word_mark': word_mark.strip(),
                        'class': str(row[6]).strip() if row[6] else "",
                        'entity_type': row[7],
                        'address_for_service': row[8],
                        'usage_details': row[9],
                        'location_of_use': row[10],
                        'source': 'journal'
                    })

            return word_marks
        except Exception as e:
            print(f"❌ Error getting journal word marks: {str(e)}")
            return []

    def get_client_device_marks(self, limit: int = 200000000000000):
        """Get client device marks"""
        try:
            potential_db_paths = ['client_device_mark.db']
            db_path = None
            
            for path in potential_db_paths:
                if os.path.exists(path):
                    db_path = path
                    break

            if not db_path:
                return []

            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()

            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trademark_data'")
            if not cursor.fetchone():
                conn.close()
                return []

            cursor.execute('''
                SELECT API_appno, API_dateOfApp, API_class, API_status, API_tmAppliedFor,
                       API_userDetail, API_validUpto, API_propName, API_buisnessName,
                       API_imagepath, API_goodsAndSerice
                FROM trademark_data
                WHERE API_imagepath IS NOT NULL AND API_imagepath != ''
                ORDER BY API_appno DESC
                LIMIT ?
            ''', (limit,))
            results = cursor.fetchall()
            conn.close()

            device_marks = []
            for row in results:
                image_path = row[9]
                if image_path and os.path.exists(image_path):
                    device_marks.append({
                        'app_no': row[0],
                        'date_of_app': row[1],
                        'class': row[2],
                        'status': row[3],
                        'tm_applied_for': row[4],
                        'user_detail': row[5],
                        'valid_upto': row[6],
                        'prop_name': row[7],
                        'business_name': row[8],
                        'image_path': row[9],
                        'goods_services': row[10]
                    })

            return device_marks
        except Exception as e:
            print(f"❌ Error getting client device marks: {str(e)}")
            return []

    def get_client_word_marks(self, limit: int = 10000000):
        """Get client word marks"""
        try:
            potential_db_paths = ['client_word_mark.db', 'client_device_mark.db']
            db_path = None
            
            for path in potential_db_paths:
                if os.path.exists(path):
                    db_path = path
                    break

            if not db_path:
                return []

            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()

            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trademark_data'")
            if not cursor.fetchone():
                conn.close()
                return []

            cursor.execute('''
                SELECT API_appno, API_dateOfApp, API_class, API_status, API_tmAppliedFor,
                       API_userDetail, API_validUpto, API_propName, API_buisnessName,
                       API_goodsAndSerice
                FROM trademark_data
                WHERE API_tmAppliedFor IS NOT NULL AND API_tmAppliedFor != ''
                ORDER BY API_appno DESC
                LIMIT ?
            ''', (limit,))
            results = cursor.fetchall()
            conn.close()

            word_marks = []
            for row in results:
                word_mark = row[4]
                if word_mark and word_mark.strip():
                    word_marks.append({
                        'app_no': row[0],
                        'application_number': row[0],
                        'date_of_app': row[1],
                        'application_date': row[1],
                        'class': row[2],
                        'status': row[3],
                        'tm_applied_for': word_mark.strip(),
                        'word_mark': word_mark.strip(),
                        'user_detail': row[5],
                        'valid_upto': row[6],
                        'prop_name': row[7],
                        'business_name': row[8],
                        'company_name': row[8],
                        'goods_services': row[9],
                        'source': 'client'
                    })

            return word_marks
        except Exception as e:
            print(f"❌ Error getting client word marks: {str(e)}")
            return []

    def get_journal_device_marks(self, limit: int = 50000000000):
        """Get journal device marks"""
        try:
            db_path = 'journal_devicemark.db'
            if not os.path.exists(db_path):
                return []

            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()

            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trademarks'")
            if not cursor.fetchone():
                conn.close()
                return []

            cursor.execute('''
                SELECT application_number, application_date, proprietor_name,
                       address, goods_services, logo_path, class,
                       entity_type, address_for_service, usage_details, location_of_use
                FROM trademarks
                WHERE logo_path IS NOT NULL AND logo_path != ''
                LIMIT ?
            ''', (limit,))
            results = cursor.fetchall()
            conn.close()

            device_marks = []
            for row in results:
                logo_path = row[5]
                if logo_path and os.path.exists(logo_path):
                    device_marks.append({
                        'application_number': row[0],
                        'application_date': row[1],
                        'company_name': row[2],
                        'address': row[3],
                        'goods_services': row[4],
                        'image_path': row[5],
                        'class': str(row[6]).strip() if row[6] else "",
                        'entity_type': row[7],
                        'address_for_service': row[8],
                        'usage_details': row[9],
                        'location_of_use': row[10],
                        'source': 'journal'
                    })

            return device_marks
        except Exception as e:
            print(f"❌ Error getting journal device marks: {str(e)}")
            return []

    def get_journal_word_marks(self, limit: int = 50000000000):
        """Get word marks from journal database"""
        try:
            db_path = 'journal_wordmark.db'
            if not os.path.exists(db_path):
                return []

            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()

            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trademarks'")
            if not cursor.fetchone():
                conn.close()
                return []

            cursor.execute('''
                SELECT application_number, application_date, proprietor_name,
                       address, goods_services, word_mark, class,
                       entity_type, address_for_service, usage_details, location_of_use
                FROM trademarks
                WHERE word_mark IS NOT NULL AND word_mark != ''
                LIMIT ?
            ''', (limit,))
            results = cursor.fetchall()
            conn.close()

            word_marks = []
            for row in results:
                word_mark = row[5]
                if word_mark and word_mark.strip():
                    word_marks.append({
                        'application_number': row[0],
                        'application_date': row[1],
                        'company_name': row[2],
                        'address': row[3],
                        'goods_services': row[4],
                        'word_mark': word_mark.strip(),
                        'class': str(row[6]).strip() if row[6] else "",
                        'entity_type': row[7],
                        'address_for_service': row[8],
                        'usage_details': row[9],
                        'location_of_use': row[10],
                        'source': 'journal'
                    })

            return word_marks
        except Exception as e:
            print(f"❌ Error getting journal word marks: {str(e)}")
            return []

    def check_property_same(self, client_property, journal_property):
        """Check if properties belong to same entity"""
        if (client_property and journal_property and
            client_property == journal_property and
            len(client_property) > 10 and
            client_property not in ['company', 'ltd', 'private limited', 'pvt ltd']):
            return True
        return False

    def process_device_comparison(self, client_mark, journal_mark):
        """Process single device mark comparison"""
        try:
            client_property = (client_mark.get('prop_name', '') or
                             client_mark.get('business_name', '') or
                             client_mark.get('company_name', '')).strip().lower()
            journal_property = (journal_mark.get('proprietor_name', '') or
                              journal_mark.get('company_name', '')).strip().lower()

            if self.check_property_same(client_property, journal_property):
                return None

            client_img_path = client_mark.get('image_path')
            journal_img_path = journal_mark.get('image_path')

            if not client_img_path or not journal_img_path:
                return None
            if not os.path.exists(client_img_path) or not os.path.exists(journal_img_path):
                return None

            # Calculate visual similarity
            visual_result = self.visual_analyzer.calculate_visual_similarity(
                client_img_path, journal_img_path
            )
            if isinstance(visual_result, tuple):
                visual_score, visual_details = visual_result
            else:
                visual_score = visual_result
                visual_details = "No details available"

            # Extract and parse text
            img1_text = self.text_extractor.extract_text_from_image(client_img_path)
            img2_text = self.text_extractor.extract_text_from_image(journal_img_path)

            img1_comparison, img1_display = self._parse_cache_entry(img1_text)
            img2_comparison, img2_display = self._parse_cache_entry(img2_text)

            text1_for_comparison = self._get_comparison_text(img1_comparison, img1_display)
            text2_for_comparison = self._get_comparison_text(img2_comparison, img2_display)

            # Calculate text similarity
            text_result = self.text_analyzer.calculate_text_similarity(
                text1_for_comparison, text2_for_comparison
            )
            if isinstance(text_result, tuple):
                text_score, text_details = text_result
            else:
                text_score = text_result
                text_details = "No details available"

            # Calculate final score (20% visual + 80% text)
            final_score = 0.2 * visual_score + 0.8 * text_score
            risk_level = self._get_risk_level(final_score)

            # Filter out "No Risk" results
            if risk_level == "No Risk":
                self.update_progress(1)
                return None

            result = {
                'id': str(uuid.uuid4()),
                'client_mark': client_mark,
                'journal_mark': journal_mark,
                'risk_level': risk_level,
                'comparison_type': 'device_mark',
                'visual_score': visual_score,
                'text_score': text_score,
                'final_score': final_score,
                'visual_details': visual_details,
                'text_details': text_details,
                'client_text_display': img1_display,
                'journal_text_display': img2_display,
                'text1': text1_for_comparison,
                'text2': text2_for_comparison,
                'infringement_detected': bool(final_score >= 0.5)
            }

            self.update_progress(1)
            return result

        except Exception as e:
            self.update_progress(1)
            return None

    def process_word_comparison(self, client_mark, journal_mark):
        """Process single word mark comparison"""
        try:
            client_property = (client_mark.get('prop_name', '') or
                             client_mark.get('business_name', '') or
                             client_mark.get('company_name', '')).strip().lower()
            journal_property = (journal_mark.get('proprietor_name', '') or
                              journal_mark.get('company_name', '')).strip().lower()

            if self.check_property_same(client_property, journal_property):
                self.update_progress(1)
                return None

            client_text = client_mark.get('tm_applied_for', client_mark.get('word_mark', ''))
            journal_text = journal_mark.get('word_mark', '')

            if not client_text or not journal_text:
                self.update_progress(1)
                return None

            text_result = self.text_analyzer.calculate_text_similarity(
                client_text, journal_text
            )
            if isinstance(text_result, tuple):
                text_score, text_details = text_result
            else:
                text_score = text_result
                text_details = "No details available"

            risk_level = self._get_risk_level(text_score)

            if risk_level == "No Risk" or text_score <= 0.1:
                self.update_progress(1)
                return None

            result = {
                'id': str(uuid.uuid4()),
                'client_mark': client_mark,
                'journal_mark': journal_mark,
                'risk_level': risk_level,
                'comparison_type': 'word_mark',
                'text_score': text_score,
                'final_score': text_score,
                'visual_score': 0,
                'text_details': text_details,
                'visual_details': "Word mark comparison",
                'client_text_display': client_text,
                'journal_text_display': journal_text,
                'text1': client_text,
                'text2': journal_text,
                'infringement_detected': bool(text_score >= 50)
            }

            self.update_progress(1)
            return result

        except Exception as e:
            self.update_progress(1)
            return None

    def process_cross_comparison(self, mark1, mark2, comparison_type):
        """Process cross comparison between device and word marks"""
        try:
            if comparison_type == 'client_device_text_vs_journal_word':
                client_mark = mark1
                journal_mark = mark2
                
                client_property = (client_mark.get('prop_name', '') or
                                 client_mark.get('business_name', '') or
                                 client_mark.get('company_name', '')).strip().lower()
                journal_property = (journal_mark.get('proprietor_name', '') or
                                  journal_mark.get('company_name', '')).strip().lower()

                if self.check_property_same(client_property, journal_property):
                    self.update_progress(1)
                    return None

                client_img_path = client_mark.get('image_path')
                if not client_img_path or not os.path.exists(client_img_path):
                    self.update_progress(1)
                    return None

                device_extracted_text = self.text_extractor.extract_text_from_image(client_img_path)
                device_comparison, device_display = self._parse_cache_entry(device_extracted_text)
                device_text_for_comparison = self._get_comparison_text(device_comparison, device_display)

                journal_word_text = journal_mark.get('word_mark', '')

                if not device_text_for_comparison or not journal_word_text:
                    self.update_progress(1)
                    return None

            else:  # journal_device_text_vs_client_word
                journal_mark = mark1
                client_mark = mark2
                
                journal_property = (journal_mark.get('proprietor_name', '') or
                                  journal_mark.get('company_name', '')).strip().lower()
                client_property = (client_mark.get('prop_name', '') or
                                 client_mark.get('business_name', '') or
                                 client_mark.get('company_name', '')).strip().lower()

                if self.check_property_same(client_property, journal_property):
                    self.update_progress(1)
                    return None

                journal_img_path = journal_mark.get('image_path')
                if not journal_img_path or not os.path.exists(journal_img_path):
                    self.update_progress(1)
                    return None

                device_extracted_text = self.text_extractor.extract_text_from_image(journal_img_path)
                device_comparison, device_display = self._parse_cache_entry(device_extracted_text)
                device_text_for_comparison = self._get_comparison_text(device_comparison, device_display)

                client_word_text = client_mark.get('tm_applied_for', client_mark.get('word_mark', ''))

                if not device_text_for_comparison or not client_word_text:
                    self.update_progress(1)
                    return None

                journal_word_text = client_word_text
                device_display = client_word_text

            # Compare texts
            text_result = self.text_analyzer.calculate_text_similarity(
                device_text_for_comparison, journal_word_text
            )
            if isinstance(text_result, tuple):
                text_score, text_details = text_result
            else:
                text_score = text_result
                text_details = "No details available"

            final_score = text_score
            risk_level = self._get_risk_level(final_score)

            # Filter: Only keep Medium and High risk results
            if risk_level not in ["Medium", "High"]:
                self.update_progress(1)
                return None

            result = {
                'id': str(uuid.uuid4()),
                'client_mark': client_mark,
                'journal_mark': journal_mark,
                'risk_level': risk_level,
                'comparison_type': 'device_mark',  # Send as device_mark
                'visual_score': 0,
                'text_score': text_score,
                'final_score': final_score,
                'visual_details': "Device text vs Word mark cross-comparison",
                'text_details': text_details,
                'client_text_display': device_display if comparison_type == 'client_device_text_vs_journal_word' else client_word_text,
                'journal_text_display': journal_word_text if comparison_type == 'client_device_text_vs_journal_word' else device_display,
                'text1': device_text_for_comparison if comparison_type == 'client_device_text_vs_journal_word' else client_word_text,
                'text2': journal_word_text if comparison_type == 'client_device_text_vs_journal_word' else device_text_for_comparison,
                'infringement_detected': bool(final_score >= 50),
                'cross_comparison_type': comparison_type
            }

            self.update_progress(1)
            return result

        except Exception as e:
            self.update_progress(1)
            return None

    def analyze_device_marks_only(self, journal_pdf_path: str, config: dict):
        """OPTIMIZED: Concurrent analysis of all comparison types"""
        try:
            self.start_time = time.time()
            print("🚀 Starting CONCURRENT trademark analysis...")
            print(" ✅ Device-to-device comparison")
            print(" ✅ Word-to-word comparison") 
            print(" ✅ Cross-comparison (device text vs word)")

            # Process journal PDF
            self.emit_progress("Processing journal PDF...", 5)
            extracted_image_paths = process_trademarks(journal_pdf_path)
            print(f"📄 Journal processed successfully")

            # Load data
            self.emit_progress("Loading trademark data...", 15)
            client_device_marks = self.get_client_device_marks(config.get('client_device_limit', 20000000000000))
            journal_device_marks = self.get_journal_device_marks_from_pdf(journal_pdf_path)
            client_word_marks = self.get_client_word_marks(config.get('client_word_limit', 10000000))
            journal_word_marks = self.get_journal_word_marks_from_pdf(journal_pdf_path)

            print(f"📊 Data loaded:")
            print(f" 📱 Client device: {len(client_device_marks)}")
            print(f" 📰 Journal device: {len(journal_device_marks)}")
            print(f" 📝 Client word: {len(client_word_marks)}")
            print(f" 📰 Journal word: {len(journal_word_marks)}")

            # Calculate total comparisons
            device_device_comparisons = len(client_device_marks) * len(journal_device_marks)
            word_word_comparisons = len(client_word_marks) * len(journal_word_marks)
            cross_comparisons = (len(client_device_marks) * len(journal_word_marks) +
                               len(journal_device_marks) * len(client_word_marks))
            
            total_comparisons = device_device_comparisons + word_word_comparisons + cross_comparisons
            self.total_progress = total_comparisons

            print(f"🔢 Total comparisons: {total_comparisons:,}")

            # Update session
            if self.session_id:
                db_manager.update_analysis_session(
                    self.session_id,
                    total_comparisons=total_comparisons,
                    status='processing'
                )

            # Prepare image processing for all device marks
            all_image_paths = []
            for mark in client_device_marks + journal_device_marks:
                if mark.get('image_path') and os.path.exists(mark['image_path']):
                    all_image_paths.append(mark['image_path'])

            if all_image_paths:
                print("📁 Preparing image features...")
                unique_dirs = list(set([os.path.dirname(path) for path in all_image_paths]))
                self.visual_analyzer.prepare_folders(unique_dirs)
                
                print("📝 Extracting text from images...")
                self.text_extractor.extract_text_from_folders(unique_dirs)

            # CONCURRENT EXECUTION - Create all comparison tasks
            comparison_tasks = []
            
            # Device-to-device comparisons
            for client_mark in client_device_marks:
                for journal_mark in journal_device_marks:
                    comparison_tasks.append(('device', client_mark, journal_mark, None))

            # Word-to-word comparisons  
            for client_mark in client_word_marks:
                for journal_mark in journal_word_marks:
                    comparison_tasks.append(('word', client_mark, journal_mark, None))

            # Cross-comparisons
            for client_mark in client_device_marks:
                for journal_mark in journal_word_marks:
                    comparison_tasks.append(('cross', client_mark, journal_mark, 'client_device_text_vs_journal_word'))

            for journal_mark in journal_device_marks:
                for client_mark in client_word_marks:
                    comparison_tasks.append(('cross', journal_mark, client_mark, 'journal_device_text_vs_client_word'))

            print(f"🚀 Running {len(comparison_tasks):,} comparisons concurrently...")

            # Execute all comparisons concurrently
            all_results = []
            
            with ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as executor:
                future_to_task = {}
                
                for task_type, mark1, mark2, comparison_type in comparison_tasks:
                    if task_type == 'device':
                        future = executor.submit(self.process_device_comparison, mark1, mark2)
                    elif task_type == 'word':
                        future = executor.submit(self.process_word_comparison, mark1, mark2)
                    else:  # cross
                        future = executor.submit(self.process_cross_comparison, mark1, mark2, comparison_type)
                    
                    future_to_task[future] = task_type

                # Collect results as they complete
                for future in as_completed(future_to_task):
                    try:
                        result = future.result()
                        if result:
                            all_results.append(result)
                    except Exception as e:
                        continue

            # Mark cross-comparison results as device_mark
            for result in all_results:
                if result.get('cross_comparison_type'):
                    result['comparison_type'] = 'device_mark'

            print(f"✅ Concurrent analysis complete! Generated {len(all_results)} results")

            # Sort and calculate stats
            all_results.sort(key=lambda x: -(x.get('final_score', 0)))

            risk_stats = {'High': 0, 'Medium': 0, 'Low': 0, 'No Risk': 0}
            for result in all_results:
                risk_level = result.get('risk_level', 'No Risk')
                risk_stats[risk_level] = risk_stats.get(risk_level, 0) + 1

            processing_time = time.time() - self.start_time

            # Store results in database
            if self.session_id:
                cleaned_results = self._clean_results_for_json(all_results)
                db_manager.update_analysis_session(
                    self.session_id,
                    results=cleaned_results,
                    status='completed',
                    completed_at=True,
                    processing_time=processing_time,
                    processed_comparisons=len(all_results),
                    high_risk_found=risk_stats['High'],
                    medium_risk_found=risk_stats['Medium'],
                    low_risk_found=risk_stats['Low'],
                    no_risk_found=risk_stats['No Risk']
                )

            return {
                'results': all_results,
                'summary': {
                    'total_comparisons': total_comparisons,
                    'processed_comparisons': len(all_results),
                    'high_risk': risk_stats['High'],
                    'medium_risk': risk_stats['Medium'],
                    'low_risk': risk_stats['Low'],
                    'no_risk': risk_stats['No Risk'],
                    'processing_time': processing_time
                }
            }

        except Exception as e:
            print(f"❌ Analysis error: {str(e)}")
            if self.session_id:
                db_manager.update_analysis_session(
                    self.session_id,
                    status='failed',
                    error_message=str(e),
                    completed_at=True
                )
            raise

    def analyze_word_marks_only(self, journal_pdf_path: str, config: dict):
        """Analyze only word marks - MODIFIED to use PDF-specific data"""
        try:
            self.start_time = time.time()
            
            # Process journal PDF
            self.emit_progress("Processing journal PDF for word marks...", 5)
            print("🔍 Starting word mark analysis...")
            extracted_data = process_trademarks(journal_pdf_path)

            # Get data
            self.emit_progress("Loading word mark data...", 15)
            client_word_marks = self.get_client_word_marks(config.get('client_word_limit', 100000000000))
            journal_word_marks = self.get_journal_word_marks_from_pdf(journal_pdf_path)

            print(f"📝 Client word marks: {len(client_word_marks)}")
            print(f"📰 Journal word marks: {len(journal_word_marks)}")

            if not client_word_marks or not journal_word_marks:
                return {
                    'results': [],
                    'summary': {
                        'total_comparisons': 0,
                        'processed_comparisons': 0,
                        'high_risk': 0,
                        'medium_risk': 0,
                        'low_risk': 0,
                        'no_risk': 0,
                        'processing_time': 0
                    }
                }

            total_comparisons = len(client_word_marks) * len(journal_word_marks)
            self.total_progress = total_comparisons

            # Update session with total
            if self.session_id:
                db_manager.update_analysis_session(
                    self.session_id,
                    total_comparisons=total_comparisons,
                    status='processing'
                )

            # Create comparison tasks
            comparison_tasks = []
            for client_mark in client_word_marks:
                for journal_mark in journal_word_marks:
                    comparison_tasks.append((client_mark, journal_mark))

            print(f"🚀 Processing {len(comparison_tasks):,} word mark comparisons concurrently...")

            # Execute comparisons concurrently
            results = []
            
            with ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as executor:
                futures = [executor.submit(self.process_word_comparison, client_mark, journal_mark) 
                          for client_mark, journal_mark in comparison_tasks]
                
                for future in as_completed(futures):
                    try:
                        result = future.result()
                        if result:
                            results.append(result)
                    except Exception as e:
                        continue

            print(f"✅ Word mark analysis completed. Found {len(results)} results")

            # Sort by highest score first
            results.sort(key=lambda x: -(x.get('final_score', 0)))

            # Calculate statistics
            risk_stats = {'High': 0, 'Medium': 0, 'Low': 0, 'No Risk': 0}
            for result in results:
                risk_level = result.get('risk_level', 'No Risk')
                risk_stats[risk_level] = risk_stats.get(risk_level, 0) + 1

            processing_time = time.time() - self.start_time

            # Update session with results
            if self.session_id:
                db_manager.update_analysis_session(
                    self.session_id,
                    results=results,
                    status='completed',
                    completed_at=True,
                    processing_time=processing_time,
                    processed_comparisons=len(results),
                    high_risk_found=risk_stats['High'],
                    medium_risk_found=risk_stats['Medium'],
                    no_risk_found=risk_stats['No Risk']
                )

            self.emit_progress("Word mark analysis complete!", 100, processed_comparisons=len(results))

            return {
                'results': results,
                'summary': {
                    'total_comparisons': total_comparisons,
                    'processed_comparisons': len(results),
                    'high_risk': risk_stats['High'],
                    'medium_risk': risk_stats['Medium'],
                    'low_risk': risk_stats['Low'],
                    'no_risk': risk_stats['No Risk'],
                    'processing_time': processing_time
                }
            }

        except Exception as e:
            print(f"❌ Word mark analysis error: {str(e)}")
            if self.session_id:
                db_manager.update_analysis_session(
                    self.session_id,
                    status='failed',
                    error_message=str(e),
                    completed_at=True
                )
            raise

# ================================
# PYDANTIC MODELS
# ================================

class SimilarityRequest(BaseModel):
    client_device_limit: int = 2000000000000
    client_word_limit: Optional[int] = 200000000000
    visual_weight: float = Field(default=0.2, ge=0, le=1)
    text_weight: float = Field(default=0.8, ge=0, le=1)

class AnalysisStatus(BaseModel):
    session_id: str
    status: str
    progress_percent: float = 0
    current_step: str = ""
    total_comparisons: int = 0
    processed_comparisons: int = 0
    high_risk_found: int = 0
    medium_risk_found: int = 0
    no_risk_found: int = 0
    processing_time: float = 0
    estimated_remaining_time: Optional[float] = None

class AnalysisResult(BaseModel):
    session_id: str
    total_reference_images: int
    processed_reference_images: int
    total_processing_time: float
    summary: Dict[str, Any]
    batch_results: List[Dict[str, Any]]
    pagination: Dict[str, int]

# ================================
# ASYNC BACKGROUND TASKS
# ================================

# Global variables
analysis_sessions = {}
websocket_connections = {}
executor = ThreadPoolExecutor(max_workers=4)

# Initialize database manager
db_manager = DatabaseManager()

async def run_device_analysis_task_async(session_id: str, journal_pdf_path: str, config: dict):
    """Async background task for device mark analysis"""
    try:
        db_manager.update_analysis_session(session_id, status='running')
        analyzer = DatabaseTrademarkAnalyzer()
        analyzer.session_id = session_id
        analyzer.start_time = time.time()

        def progress_callback(step: str, progress: float, **kwargs):
            try:
                update_data = {key: value for key, value in kwargs.items()}
                db_manager.update_analysis_session(session_id, **update_data)
            except Exception as e:
                pass

        analyzer.set_progress_callback(progress_callback)

        loop = asyncio.get_event_loop()
        results = await asyncio.wait_for(
            loop.run_in_executor(
                executor,
                analyzer.analyze_device_marks_only,
                journal_pdf_path,
                config
            ),
            timeout=1800
        )

    except asyncio.TimeoutError:
        db_manager.update_analysis_session(
            session_id,
            status='failed',
            error_message="Analysis timed out after 30 minutes",
            completed_at=True
        )
    except Exception as e:
        db_manager.update_analysis_session(
            session_id,
            status='failed',
            error_message=str(e),
            completed_at=True
        )

async def run_word_analysis_task_async(session_id: str, journal_pdf_path: str, config: dict):
    """Async background task for word mark analysis"""
    try:
        db_manager.update_analysis_session(session_id, status='running')
        analyzer = DatabaseTrademarkAnalyzer()
        analyzer.session_id = session_id
        analyzer.start_time = time.time()

        def progress_callback(step: str, progress: float, **kwargs):
            try:
                update_data = {key: value for key, value in kwargs.items()}
                db_manager.update_analysis_session(session_id, **update_data)
            except Exception as e:
                pass

        analyzer.set_progress_callback(progress_callback)

        loop = asyncio.get_event_loop()
        results = await asyncio.wait_for(
            loop.run_in_executor(
                executor,
                analyzer.analyze_word_marks_only,
                journal_pdf_path,
                config
            ),
            timeout=1800
        )

    except asyncio.TimeoutError:
        db_manager.update_analysis_session(
            session_id,
            status='failed',
            error_message="Analysis timed out after 30 minutes",
            completed_at=True
        )
    except Exception as e:
        db_manager.update_analysis_session(
            session_id,
            status='failed',
            error_message=str(e),
            completed_at=True
        )

async def run_combined_analysis_task_async(session_id: str, journal_pdf_path: str, config: dict):
    """Run both device and word mark analysis with comprehensive logging"""
    try:
        print(f"🚀 Starting combined analysis for session: {session_id}")
        db_manager.update_analysis_session(session_id, status='running')

        analyzer = DatabaseTrademarkAnalyzer()
        analyzer.session_id = session_id
        analyzer.start_time = time.time()

        def progress_callback(step: str, progress: float, **kwargs):
            try:
                update_data = {key: value for key, value in kwargs.items()}
                db_manager.update_analysis_session(session_id, **update_data)
            except Exception as e:
                pass

        analyzer.set_progress_callback(progress_callback)

        loop = asyncio.get_event_loop()

        # Process journal PDF first
        print("📄 Processing journal PDF...")
        result = process_trademarks(journal_pdf_path)

        # Run comprehensive analysis
        print("🔍 Starting comprehensive analysis...")
        device_results = await asyncio.wait_for(
            loop.run_in_executor(None, analyzer.analyze_device_marks_only, journal_pdf_path, config),
            timeout=1800
        )

        print(f"✅ Analysis completed: {len(device_results['results'])} results")

        # Combined results are already handled in analyze_device_marks_only
        combined_results = device_results['results']

        if not combined_results:
            print("❌ No meaningful results generated")
            db_manager.update_analysis_session(
                session_id,
                status='completed',
                completed_at=True,
                error_message="No significant trademark similarities found",
                processed_comparisons=0,
                total_comparisons=device_results['summary']['total_comparisons'],
                high_risk_found=0,
                medium_risk_found=0,
                low_risk_found=0,
                no_risk_found=0
            )
            return

        # Calculate final statistics
        risk_stats = {'High': 0, 'Medium': 0, 'Low': 0, 'No Risk': 0}
        for result in combined_results:
            risk_level = result.get('risk_level', 'No Risk')
            if risk_level != 'No Risk':
                risk_stats[risk_level] = risk_stats.get(risk_level, 0) + 1

        processing_time = time.time() - analyzer.start_time

        # Update journal metadata
        journal_id = config.get('journal_id')
        if journal_id:
            try:
                device_count = len([r for r in combined_results if r.get('comparison_type') == 'device_mark'])
                word_count = len([r for r in combined_results if r.get('comparison_type') == 'word_mark'])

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
                print(f"✅ Updated journal metadata")
            except Exception as e:
                print(f"⚠️ Failed to update journal metadata: {e}")

        print(f"✅ Combined analysis completed successfully!")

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
        db_manager.update_analysis_session(
            session_id,
            status='failed',
            error_message=str(e),
            completed_at=True
        )

def signal_handler(sig, frame):
    """Handle shutdown signals gracefully"""
    if hasattr(db_manager, 'conn') and db_manager.conn:
        db_manager.conn.close()
    if executor:
        executor.shutdown(wait=True)
    exit(0)

signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)
