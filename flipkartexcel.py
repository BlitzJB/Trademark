
import pandas as pd
import sqlite3
import os
from openpyxl import load_workbook
from openpyxl.drawing.image import Image
import zipfile
from PIL import Image as PILImage
from datetime import datetime
import re
import hashlib

def extract_images_from_excel(excel_file, output_folder="extracted_images"):
    """
    Extract embedded images from Excel file and save them with application numbers
    """
    if not os.path.exists(output_folder):
        os.makedirs(output_folder)
    
    # Load workbook to get image data
    wb = load_workbook(excel_file)
    ws = wb.active
    
    # Dictionary to store image paths mapped to row numbers
    image_paths = {}
    
    # Extract images from Excel
    if hasattr(ws, '_images'):
        for idx, img in enumerate(ws._images):
            # Get the anchor cell (where image is positioned)
            if hasattr(img, 'anchor'):
                if hasattr(img.anchor, '_from'):
                    row = img.anchor._from.row + 1  # openpyxl uses 0-based indexing
                    
                    # Save image
                    img_filename = f"temp_image_{idx}.png"
                    img_path = os.path.join(output_folder, img_filename)
                    
                    # Save the image
                    with open(img_path, 'wb') as f:
                        f.write(img._data())
                    
                    image_paths[row] = img_path
    
    return image_paths

def create_safe_filename(app_number, max_length=50):
    """
    Create a safe filename from application number with length limits
    """
    if pd.isna(app_number):
        return f"unknown_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    
    # Convert to string and clean
    clean_app_number = str(app_number).strip()
    
    # Remove or replace problematic characters
    clean_app_number = re.sub(r'[<>:"/\\|?*]', '_', clean_app_number)
    clean_app_number = re.sub(r'[^\w\-_\.]', '_', clean_app_number)
    clean_app_number = re.sub(r'_+', '_', clean_app_number)  # Replace multiple underscores with single
    
    # If filename is too long, truncate and add hash
    if len(clean_app_number) > max_length:
        # Create a hash of the original for uniqueness
        hash_suffix = hashlib.md5(clean_app_number.encode()).hexdigest()[:8]
        clean_app_number = clean_app_number[:max_length-9] + "_" + hash_suffix
    
    # Remove leading/trailing underscores
    clean_app_number = clean_app_number.strip('_')
    
    # Ensure it's not empty
    if not clean_app_number:
        clean_app_number = f"app_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    
    return clean_app_number

def rename_images_with_app_numbers(df, image_paths, output_folder="extracted_images"):
    """
    Rename extracted images using application numbers with safe filename handling
    """
    final_image_paths = {}
    
    for row_idx, temp_path in image_paths.items():
        if row_idx <= len(df):
            try:
                # Get application number for this row (adjust for 0-based indexing)
                app_number = df.iloc[row_idx - 2]['Application Number']  # -2 because header is row 1, data starts row 2
                
                # Create safe filename
                safe_filename = create_safe_filename(app_number)
                new_filename = f"{safe_filename}.png"
                new_path = os.path.join(output_folder, new_filename)
                
                # Check if file already exists, add counter if needed
                counter = 1
                while os.path.exists(new_path):
                    name_without_ext = safe_filename
                    new_filename = f"{name_without_ext}_{counter}.png"
                    new_path = os.path.join(output_folder, new_filename)
                    counter += 1
                
                # Rename the file
                if os.path.exists(temp_path):
                    os.rename(temp_path, new_path)
                    final_image_paths[row_idx - 2] = new_path  # Adjust for dataframe indexing
                    print(f"Renamed image for row {row_idx}: {new_filename}")
                
            except Exception as e:
                print(f"Error processing image for row {row_idx}: {e}")
                # Keep the temp file if renaming fails
                if os.path.exists(temp_path):
                    fallback_name = f"image_row_{row_idx}_{datetime.now().strftime('%H%M%S')}.png"
                    fallback_path = os.path.join(output_folder, fallback_name)
                    try:
                        os.rename(temp_path, fallback_path)
                        final_image_paths[row_idx - 2] = fallback_path
                        print(f"Used fallback name: {fallback_name}")
                    except:
                        print(f"Failed to rename image for row {row_idx}")
    
    return final_image_paths

def is_empty_row(row):
    """
    Check if a row contains only empty/null values in important fields
    """
    # Define essential fields that should not be empty for a valid record
    essential_fields = [
        'Trademark Name', 'Application Number', 'Status', 
        'Classes', 'Trademark Type', 'Proprietor Name'
    ]
    
    # Check if all essential fields are empty/null
    for field in essential_fields:
        if field in row and pd.notna(row[field]) and str(row[field]).strip() != '':
            return False
    
    return True

def create_device_mark_database(db_name="flipkart_devicemark.db"):
    """
    Create SQLite database for device marks with image path
    """
    local_db_path = os.path.join(os.getcwd(), db_name)
    
    conn = sqlite3.connect(local_db_path)
    cursor = conn.cursor()
    
    # Create table for device marks
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS trademark_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            API_appno TEXT,
            API_dateOfApp TEXT,
            API_class TEXT,
            API_status TEXT,
            API_tmAppliedFor TEXT,
            API_userDetail TEXT,
            API_validUpto TEXT,
            API_propName TEXT,
            API_buisnessName TEXT,
            API_imagepath TEXT,
            API_goodsAndSerice TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    conn.commit()
    print(f"Device mark database created locally at: {local_db_path}")
    return conn, local_db_path

def create_word_mark_database(db_name="flipkart_wordmark.db"):
    """
    Create SQLite database for word marks without image path
    """
    local_db_path = os.path.join(os.getcwd(), db_name)
    
    conn = sqlite3.connect(local_db_path)
    cursor = conn.cursor()
    
    # Create table for word marks (no image path column)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS trademark_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            API_appno TEXT,
            API_dateOfApp TEXT,
            API_class TEXT,
            API_status TEXT,
            API_tmAppliedFor TEXT,
            API_userDetail TEXT,
            API_validUpto TEXT,
            API_propName TEXT,
            API_buisnessName TEXT,
            API_goodsAndSerice TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    conn.commit()
    print(f"Word mark database created locally at: {local_db_path}")
    return conn, local_db_path

def format_date(date_value):
    """
    Format date to string if it's a datetime object
    """
    if pd.isna(date_value):
        return None
    if isinstance(date_value, datetime):
        return date_value.strftime('%Y-%m-%d')
    return str(date_value)

def clean_and_validate_data(value):
    """
    Clean and validate data, return None for empty/invalid values
    """
    if pd.isna(value):
        return None
    
    cleaned_value = str(value).strip()
    if cleaned_value == '' or cleaned_value.lower() in ['nan', 'null', 'none']:
        return None
    
    return cleaned_value

def process_excel_to_databases(excel_file, device_db_name="flipkart_devicemark.db", word_db_name="flipkart_wordmark.db"):
    """
    Main function to process Excel file and create separate databases for device and word marks
    """
    print("Reading Excel file...")
    df = pd.read_excel(excel_file)
    
    print(f"Total rows in Excel: {len(df)}")
    
    print("Extracting images...")
    image_paths = extract_images_from_excel(excel_file)
    print(f"Found {len(image_paths)} images in Excel")
    
    print("Renaming images with application numbers...")
    final_image_paths = rename_images_with_app_numbers(df, image_paths)
    print(f"Successfully processed {len(final_image_paths)} images")
    
    print("Creating databases locally...")
    device_conn, device_db_path = create_device_mark_database(device_db_name)
    device_cursor = device_conn.cursor()
    
    word_conn, word_db_path = create_word_mark_database(word_db_name)
    word_cursor = word_conn.cursor()
    
    print("Processing data...")
    device_count = 0
    word_count = 0
    skipped_count = 0
    
    for index, row in df.iterrows():
        # Skip empty rows (rows with only images, no data)
        if is_empty_row(row):
            print(f"Skipping empty row {index + 2}")  # +2 for Excel row number (header + 0-based index)
            skipped_count += 1
            continue
        
        # Map Excel columns to database fields with correct mappings
        original_app_number = clean_and_validate_data(row['Application Number'])
        api_appno = create_safe_filename(original_app_number) if original_app_number else None
        api_dateOfApp = format_date(row['Date Of Application'])
        api_class = clean_and_validate_data(row['Classes'])
        api_status = clean_and_validate_data(row['Status'])
        
        # tmAppliedFor refers to Trademark Name in Excel
        api_tmAppliedFor = clean_and_validate_data(row['Trademark Name'])
        
        # Combine proprietor details for user detail
        proprietor_address = clean_and_validate_data(row['Proprietor Address']) or ""
        proprietor_type = clean_and_validate_data(row['Proprietor Type Details']) or ""
        state = clean_and_validate_data(row['State']) or ""
        country = clean_and_validate_data(row['Country']) or ""
        
        api_userDetail_parts = [proprietor_address, proprietor_type, state, country]
        api_userDetail = " | ".join([part for part in api_userDetail_parts if part])
        if not api_userDetail:
            api_userDetail = None
        
        api_validUpto = format_date(row['Valid Upto'])
        
        # propName and businessName refer to Proprietor Name in Excel
        api_propName = clean_and_validate_data(row['Proprietor Name'])
        api_buisnessName = api_propName  # Same as proprietor name
        
        # goodsAndService refers to Description column in Excel
        api_goodsAndSerice = clean_and_validate_data(row['Description'])
        
        # Determine trademark type
        trademark_type_raw = clean_and_validate_data(row['Trademark Type'])
        trademark_type = trademark_type_raw.lower() if trademark_type_raw else ""
        
        # Skip if no essential data exists
        if not any([original_app_number, api_tmAppliedFor, api_propName]):
            print(f"Skipping row {index + 2} - insufficient essential data")
            skipped_count += 1
            continue
        
        # Insert data based on trademark type into respective databases
        try:
            if 'device' in trademark_type:
                # Device mark - include image path
                api_imagepath = final_image_paths.get(index, None)
                
                device_cursor.execute('''
                    INSERT INTO trademark_data 
                    (API_appno, API_dateOfApp, API_class, API_status, API_tmAppliedFor, 
                     API_userDetail, API_validUpto, API_propName, API_buisnessName, 
                     API_imagepath, API_goodsAndSerice) 
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (api_appno, api_dateOfApp, api_class, api_status, api_tmAppliedFor,
                      api_userDetail, api_validUpto, api_propName, api_buisnessName,
                      api_imagepath, api_goodsAndSerice))
                
                device_count += 1
                print(f"Inserted device mark: {api_tmAppliedFor}")
                
            else:
                # Word mark - no image path
                word_cursor.execute('''
                    INSERT INTO trademark_data 
                    (API_appno, API_dateOfApp, API_class, API_status, API_tmAppliedFor, 
                     API_userDetail, API_validUpto, API_propName, API_buisnessName, 
                     API_goodsAndSerice) 
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (api_appno, api_dateOfApp, api_class, api_status, api_tmAppliedFor,
                      api_userDetail, api_validUpto, api_propName, api_buisnessName,
                      api_goodsAndSerice))
                
                word_count += 1
                print(f"Inserted word mark: {api_tmAppliedFor}")
            
        except sqlite3.Error as e:
            print(f"Error inserting row {index + 2}: {e}")
            skipped_count += 1
    
    # Commit and close connections
    device_conn.commit()
    device_conn.close()
    word_conn.commit()
    word_conn.close()
    
    print(f"\n=== Processing Complete ===")
    print(f"Device mark database created at: {device_db_path}")
    print(f"Word mark database created at: {word_db_path}")
    print(f"Device marks processed: {device_count}")
    print(f"Word marks processed: {word_count}")
    print(f"Total rows skipped: {skipped_count}")
    print(f"Images extracted: {len(final_image_paths)}")
    
    return device_db_path, word_db_path

def query_device_marks(db_name="flipkart_devicemark.db"):
    """
    Query device marks from database
    """
    local_db_path = os.path.join(os.getcwd(), db_name)
    
    if not os.path.exists(local_db_path):
        print(f"Device mark database not found at: {local_db_path}")
        return []
    
    conn = sqlite3.connect(local_db_path)
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT API_appno, API_dateOfApp, API_class, API_status, API_tmAppliedFor, 
               API_userDetail, API_validUpto, API_propName, API_buisnessName, 
               API_imagepath, API_goodsAndSerice 
        FROM trademark_data
    ''')
    
    results = cursor.fetchall()
    conn.close()
    return results

def query_word_marks(db_name="flipkart_wordmark.db"):
    """
    Query word marks from database
    """
    local_db_path = os.path.join(os.getcwd(), db_name)
    
    if not os.path.exists(local_db_path):
        print(f"Word mark database not found at: {local_db_path}")
        return []
    
    conn = sqlite3.connect(local_db_path)
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT API_appno, API_dateOfApp, API_class, API_status, API_tmAppliedFor, 
               API_userDetail, API_validUpto, API_propName, API_buisnessName, 
               API_goodsAndSerice
        FROM trademark_data
    ''')
    
    results = cursor.fetchall()
    conn.close()
    return results

def get_database_stats(device_db_name="flipkart_devicemark.db", word_db_name="flipkart_wordmark.db"):
    """
    Get statistics about both databases
    """
    device_db_path = os.path.join(os.getcwd(), device_db_name)
    word_db_path = os.path.join(os.getcwd(), word_db_name)
    
    print(f"\n=== Database Statistics ===")
    
    # Device marks stats
    if os.path.exists(device_db_path):
        conn = sqlite3.connect(device_db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(*) FROM trademark_data")
        device_total = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM trademark_data WHERE API_imagepath IS NOT NULL")
        device_with_images = cursor.fetchone()[0]
        
        conn.close()
        
        print(f"Device Mark Database: {device_db_path}")
        print(f"  Total device marks: {device_total}")
        print(f"  Device marks with images: {device_with_images}")
    else:
        print(f"Device mark database not found at: {device_db_path}")
    
    # Word marks stats
    if os.path.exists(word_db_path):
        conn = sqlite3.connect(word_db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(*) FROM trademark_data")
        word_total = cursor.fetchone()[0]
        
        conn.close()
        
        print(f"Word Mark Database: {word_db_path}")
        print(f"  Total word marks: {word_total}")
    else:
        print(f"Word mark database not found at: {word_db_path}")

if __name__ == "__main__":
    # Usage
    excel_file = "flipkart.xlsx"  # Replace with your Excel file path
    device_db_name = "flipkart_devicemark.db"
    word_db_name = "flipkart_wordmark.db"
    
    # Process the Excel file
    try:
        device_db_path, word_db_path = process_excel_to_databases(excel_file, device_db_name, word_db_name)
        
        # Show database statistics
        get_database_stats(device_db_name, word_db_name)
        
        # Example queries
        print("\n=== Sample Device Marks ===")
        device_marks = query_device_marks(device_db_name)
        for i, mark in enumerate(device_marks[:3]):  # Show first 3 records
            print(f"Device Mark {i+1}:")
            print(f"  App No: {mark[0]}")
            print(f"  Trademark Name: {mark[4]}")
            print(f"  Status: {mark[3]}")
            print(f"  Image Path: {mark[9]}")
            print(f"  Proprietor: {mark[7]}")
            print("-" * 50)
        
        print("\n=== Sample Word Marks ===")
        word_marks = query_word_marks(word_db_name)
        for i, mark in enumerate(word_marks[:3]):  # Show first 3 records
            print(f"Word Mark {i+1}:")
            print(f"  App No: {mark[0]}")
            print(f"  Trademark Name: {mark[4]}")
            print(f"  Status: {mark[3]}")
            print(f"  Proprietor: {mark[7]}")
            print("-" * 50)
            
    except FileNotFoundError:
        print(f"Error: Excel file '{excel_file}' not found. Please check the file path.")
    except Exception as e:
        print(f"Error processing file: {e}")

