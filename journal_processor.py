import fitz  # PyMuPDF
import re
import sqlite3
import os
from datetime import datetime
import shutil
import sys
import cv2
import numpy as np
import torch
import torchvision.models as models
import torchvision.transforms as transforms
from PIL import Image
import warnings
import hashlib
import pickle
import faiss
from sklearn.cluster import MiniBatchKMeans
from tqdm import tqdm
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
from queue import Queue
import multiprocessing as mp

import publication_layout
from journal_sources import NoApplicationsFound, record_source_applications, source_applications

warnings.filterwarnings('ignore')

# Your Visual Similarity Analyzer Class (same as before)
class VisualSimilarityAnalyzer:
    def __init__(self, cache_dir="visual_cache"):
        self.cache_dir = cache_dir
        os.makedirs(self.cache_dir, exist_ok=True)
        
        # Setup device with MPS support
        if torch.cuda.is_available():
            self.device = "cuda"
        elif hasattr(torch.backends, 'mps') and torch.backends.mps.is_available():
            self.device = "mps"
        else:
            self.device = "cpu"
        
        print(f"Using device: {self.device}")
        
        # Load specified models: DenseNet121, GoogleNet, VGG16
        print("Loading visual models...")
        self.densenet121 = models.densenet121(weights=models.DenseNet121_Weights.IMAGENET1K_V1).to(self.device)
        self.googlenet = models.googlenet(weights=models.GoogLeNet_Weights.IMAGENET1K_V1).to(self.device)
        self.vgg16 = models.vgg16(weights=models.VGG16_Weights.IMAGENET1K_V1).to(self.device)
        
        # Set to eval mode
        self.densenet121.eval()
        self.googlenet.eval()
        self.vgg16.eval()
        
        # ✅ FIXED: More permissive SIFT parameters
        self.sift = cv2.SIFT_create(
            nfeatures=1000,
            nOctaveLayers=3,
            contrastThreshold=0.02,
            edgeThreshold=20,
            sigma=1.6
        )
        
        # Transforms for deep learning models
        self.transform = transforms.Compose([
            transforms.Resize(256),
            transforms.CenterCrop(224),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
        ])
        
        # Feature weights optimized for trademark comparison
        self.weights = {
            'sift': 0.35,        
            'vgg16': 0.25,       
            'densenet121': 0.25, 
            'googlenet': 0.15    
        }
        
        # Initialize BoVW for SIFT
        self.bovw_clusters = 256
        self.bovw_kmeans = None
        
        # ✅ NEW: Separate indexes and metadata for each folder
        self.folder_indexes = {}  # {folder_path: {feature_type: index}}
        self.folder_image_paths = {}  # {folder_path: [image_paths]}
        self.folder_features = {}  # {folder_path: {image_path: features}}
        self.features_cache = {}  # Global cache for compatibility
        
        # ✅ NEW: Multi-threading configuration
        self.max_workers = min(mp.cpu_count(), 8)
        self.batch_size = 64 if self.device in ['cuda', 'mps'] else 32
        
        print("✅ Visual similarity system ready with separate folder indexing")

    def _get_image_files(self, folder_path, min_file_size=100, show_diagnostics=False):
        """✅ MULTI-THREADED: Fast image file detection"""
        extensions = {'.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif', '.webp', '.gif'}
        system_files = {'.ds_store', 'thumbs.db', 'desktop.ini', '.directory', 
                       '._.ds_store', '._thumbs.db', '.fseventsd', '.spotlight-v100'}
        
        def validate_file(filename):
            """Multi-threaded file validation"""
            try:
                if filename.startswith('.') or filename.lower() in system_files:
                    return None
                
                if not any(filename.lower().endswith(ext) for ext in extensions):
                    return None
                
                full_path = os.path.join(folder_path, filename)
                
                # Quick size and validity check
                try:
                    file_size = os.path.getsize(full_path)
                    if file_size < min_file_size:
                        return None
                except:
                    return None
                
                # Fast image validation
                if self._validate_image_file_fast(full_path):
                    return full_path
                return None
                    
            except Exception:
                return None
        
        try:
            all_files = os.listdir(folder_path)
            if show_diagnostics:
                print(f"\n📂 Analyzing folder: {folder_path}")
                print(f"📊 Total files found: {len(all_files)}")
            
        except Exception as e:
            print(f"❌ Error reading folder {folder_path}: {e}")
            return []
        
        # ✅ MULTI-THREADED: Parallel file validation
        valid_files = []
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            future_to_file = {executor.submit(validate_file, filename): filename for filename in all_files}
            
            for future in as_completed(future_to_file):
                result = future.result()
                if result:
                    valid_files.append(result)
        
        valid_files = sorted(valid_files)
        
        if show_diagnostics:
            stats = {
                'total_files': len(all_files),
                'valid_files': len(valid_files),
                'filtered_out': len(all_files) - len(valid_files)
            }
            
            print(f"📈 File Analysis Results:")
            print(f"   📁 Total files in folder: {stats['total_files']}")
            print(f"   ✅ Valid image files: {stats['valid_files']}")
            print(f"   ❌ Filtered out: {stats['filtered_out']}")
            print(f"   📊 Processing efficiency: {(stats['valid_files']/stats['total_files']*100):.1f}%")
        
        return valid_files

    def _validate_image_file_fast(self, image_path):
        """✅ OPTIMIZED: Ultra-fast image validation"""
        try:
            with Image.open(image_path) as img:
                return img.size[0] > 0 and img.size[1] > 0
        except Exception:
            return False

    def _load_image(self, image_path):
        """✅ OPTIMIZED: Fast image loading"""
        try:
            image = cv2.imread(image_path)
            if image is None:
                try:
                    pil_image = Image.open(image_path)
                    image = cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2BGR)
                except Exception:
                    return None
            
            image_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            
            # Resize if too large
            h, w = image_rgb.shape[:2]
            if max(h, w) > 1024:
                scale = 1024 / max(h, w)
                new_w, new_h = int(w * scale), int(h * scale)
                image_rgb = cv2.resize(image_rgb, (new_w, new_h))
            
            return image_rgb
        except Exception:
            return None

    def _analyze_image_content_fast(self, image_rgb):
        """✅ OPTIMIZED: Fast content analysis"""
        try:
            gray = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2GRAY)
            
            mean_intensity = np.mean(gray)
            std_intensity = np.std(gray)
            
            extremely_dark = mean_intensity < 15
            very_low_contrast = std_intensity < 10
            
            edges = cv2.Canny(gray, 30, 100)
            edge_density = np.sum(edges > 0) / edges.size
            no_edges = edge_density < 0.005
            
            poor_quality = (extremely_dark and very_low_contrast and no_edges)
            
            return {
                'mean_intensity': mean_intensity,
                'std_intensity': std_intensity,
                'edge_density': edge_density,
                'extremely_dark': extremely_dark,
                'very_low_contrast': very_low_contrast,
                'content_quality': 'poor' if poor_quality else 'good'
            }
        except:
            return {'content_quality': 'poor'}

    def _extract_improved_sift_features(self, image_rgb):
        """✅ FIXED: SIFT extraction with multiple fallback strategies"""
        try:
            gray = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2GRAY)
            content_analysis = self._analyze_image_content_fast(image_rgb)
            
            # Progressive preprocessing strategies
            if content_analysis['extremely_dark'] or content_analysis['very_low_contrast']:
                clahe = cv2.createCLAHE(clipLimit=4.0, tileGridSize=(8,8))
                gray = clahe.apply(gray)
                
                if content_analysis['mean_intensity'] < 20:
                    gray = cv2.equalizeHist(gray)
                    
                if content_analysis['mean_intensity'] < 30:
                    gamma = 1.5
                    gray = np.power(gray / 255.0, 1/gamma) * 255
                    gray = gray.astype(np.uint8)
            else:
                clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8,8))
                gray = clahe.apply(gray)
            
            # Try multiple SIFT parameter sets
            keypoints, descriptors = self.sift.detectAndCompute(gray, None)
            
            # Fallback with more permissive parameters
            if descriptors is None or len(descriptors) == 0:
                temp_sift = cv2.SIFT_create(
                    nfeatures=1000,
                    nOctaveLayers=3,
                    contrastThreshold=0.01,
                    edgeThreshold=25,
                    sigma=1.6
                )
                keypoints, descriptors = temp_sift.detectAndCompute(gray, None)
            
            # Try different preprocessing
            if descriptors is None or len(descriptors) == 0:
                gray_eq = cv2.equalizeHist(gray)
                keypoints, descriptors = self.sift.detectAndCompute(gray_eq, None)
            
            # Try with blur
            if descriptors is None or len(descriptors) == 0:
                gray_blur = cv2.GaussianBlur(gray, (5, 5), 0)
                keypoints, descriptors = self.sift.detectAndCompute(gray_blur, None)
            
            # Final fallback - use image statistics
            if descriptors is None or len(descriptors) == 0:
                hist = cv2.calcHist([gray], [0], None, [256], [0, 256])
                hist = hist.flatten()
                if len(hist) < self.bovw_clusters:
                    hist = np.pad(hist, (0, self.bovw_clusters - len(hist)))
                else:
                    hist = hist[:self.bovw_clusters]
                
                if hist.sum() > 0:
                    hist = hist / hist.sum()
                else:
                    hist = np.ones(self.bovw_clusters) / self.bovw_clusters
                    
                return hist.astype(np.float32)
            
            # Limit descriptors for efficiency
            if len(descriptors) > 300:
                responses = [kp.response for kp in keypoints]
                indices = np.argsort(responses)[-300:]
                descriptors = descriptors[indices]
            
            # BoVW processing
            if self.bovw_kmeans is not None:
                try:
                    labels = self.bovw_kmeans.predict(descriptors)
                    hist, _ = np.histogram(labels, bins=range(self.bovw_clusters + 1))
                    hist = hist.astype(np.float32)
                    
                    if hist.sum() > 0:
                        hist = hist / hist.sum()
                        if content_analysis['content_quality'] == 'poor':
                            hist = hist * 0.9
                    else:
                        hist = np.ones(self.bovw_clusters) / self.bovw_clusters
                    
                    return hist
                except Exception:
                    pass
            
            # Fallback to descriptor mean
            feature_vector = np.mean(descriptors, axis=0)
            if len(feature_vector) < self.bovw_clusters:
                feature_vector = np.pad(feature_vector, (0, self.bovw_clusters - len(feature_vector)))
            else:
                feature_vector = feature_vector[:self.bovw_clusters]
            
            norm = np.linalg.norm(feature_vector)
            if norm > 0:
                feature_vector = feature_vector / norm
                if content_analysis['content_quality'] == 'poor':
                    feature_vector = feature_vector * 0.95
            else:
                feature_vector = np.ones(self.bovw_clusters) / np.sqrt(self.bovw_clusters)
            
            return feature_vector.astype(np.float32)
                
        except Exception as e:
            fallback = np.random.normal(0, 0.1, self.bovw_clusters)
            return (fallback / np.linalg.norm(fallback)).astype(np.float32)

    def calculate_visual_similarity_optimized(self, image_path1, image_path2):
        """✅ OPTIMIZED: Ultra-fast similarity calculation using cached features"""
        # Extract features directly if not cached
        def extract_single_image_features(image_path):
            image_rgb = self._load_image(image_path)
            if image_rgb is None:
                return None
            
            try:
                # SIFT features
                sift_features = self._extract_improved_sift_features(image_rgb)
                
                # Deep features
                pil_image = Image.fromarray(image_rgb)
                tensor = self.transform(pil_image).unsqueeze(0).to(self.device)
                
                with torch.no_grad():
                    if self.device == 'mps':
                        with torch.inference_mode():
                            vgg_features = self._extract_vgg_single(tensor)
                            densenet_features = self._extract_densenet_single(tensor)
                            googlenet_features = self._extract_googlenet_single(tensor)
                    else:
                        vgg_features = self._extract_vgg_single(tensor)
                        densenet_features = self._extract_densenet_single(tensor)
                        googlenet_features = self._extract_googlenet_single(tensor)
                
                return {
                    'sift': sift_features,
                    'vgg16': vgg_features.cpu().numpy().flatten(),
                    'densenet121': densenet_features.cpu().numpy().flatten(),
                    'googlenet': googlenet_features.cpu().numpy().flatten()
                }
            except Exception as e:
                print(f"Error extracting features for {image_path}: {e}")
                return None
        
        # Get or extract features
        features1 = self.features_cache.get(image_path1) or extract_single_image_features(image_path1)
        features2 = self.features_cache.get(image_path2) or extract_single_image_features(image_path2)
        
        if not features1 or not features2:
            return 0.0, {}
        
        similarities = {}
        
        # ✅ OPTIMIZED: Vectorized similarity calculation
        for feature_type in ['sift', 'vgg16', 'densenet121', 'googlenet']:
            f1 = features1[feature_type]
            f2 = features2[feature_type]
            
            # Fast cosine similarity
            f1_norm = f1 / (np.linalg.norm(f1) + 1e-8)
            f2_norm = f2 / (np.linalg.norm(f2) + 1e-8)
            
            similarity = np.dot(f1_norm, f2_norm)
            similarities[feature_type] = max(0, similarity * 100)
        
        # Weighted combination
        overall = sum(similarities[ft] * self.weights[ft] for ft in similarities.keys())
        
        return overall, similarities

    def _extract_vgg_single(self, tensor):
        """Extract VGG features for single tensor"""
        features = self.vgg16.features(tensor)
        features = self.vgg16.avgpool(features)
        features = torch.flatten(features, 1)
        features = self.vgg16.classifier[0](features)
        return torch.nn.functional.normalize(features, p=2, dim=1)

    def _extract_densenet_single(self, tensor):
        """Extract DenseNet features for single tensor"""
        features = self.densenet121.features(tensor)
        features = torch.nn.functional.relu(features, inplace=True)
        features = torch.nn.functional.adaptive_avg_pool2d(features, (1, 1))
        features = torch.flatten(features, 1)
        return torch.nn.functional.normalize(features, p=2, dim=1)

    def _extract_googlenet_single(self, tensor):
        """Extract GoogleNet features for single tensor"""
        features = self.googlenet(tensor)
        if isinstance(features, tuple):
            features = features[0]
        return torch.nn.functional.normalize(features, p=2, dim=1)

    def prepare_folders(self, folder_paths, use_cache=True):
        """Simplified prepare folders method"""
        print("Visual similarity analyzer initialized")

# Directory to save extracted logos
LOGO_DIR = "extracted_logos"
JOURNAL_LOGO_DIR = os.path.join(LOGO_DIR, "journal")
CLIENT_LOGO_DIR = os.path.join(LOGO_DIR, "client")

# Create the logo directories if they don't exist
if not os.path.exists(LOGO_DIR):
    os.makedirs(LOGO_DIR)
if not os.path.exists(JOURNAL_LOGO_DIR):
    os.makedirs(JOURNAL_LOGO_DIR)
if not os.path.exists(CLIENT_LOGO_DIR):
    os.makedirs(CLIENT_LOGO_DIR)

# Initialize visual similarity analyzer globally
visual_analyzer = None

def init_visual_analyzer():
    """Initialize the visual similarity analyzer"""
    global visual_analyzer
    if visual_analyzer is None:
        print("🔧 Initializing Visual Similarity Analyzer...")
        visual_analyzer = VisualSimilarityAnalyzer()
        # Prepare the folder for similarity analysis
        visual_analyzer.prepare_folders([JOURNAL_LOGO_DIR], use_cache=True)
        print("✅ Visual Similarity Analyzer ready")

# Initialize SQLite database based on type (word_mark or device_mark)
def init_db(db_type):
    if db_type == "word_mark":
        db_name = "journal_wordmark.db"
    elif db_type == "device_mark":
        db_name = "journal_devicemark.db"
    else:
        raise ValueError("Invalid db_type. Must be 'word_mark' or 'device_mark'.")

    conn = sqlite3.connect(db_name)
    cursor = conn.cursor()
    
    # Create table with updated schema (removed legal_status, added international_reg_no)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS trademarks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            journal_no TEXT,
            journal_date TEXT,
            class TEXT,
            application_number TEXT UNIQUE,
            application_date TEXT,
            company_name TEXT,
            address TEXT,
            entity_type TEXT,
            address_for_service TEXT,
            usage_details TEXT,
            location_of_use TEXT,
            goods_services TEXT,
            additional_notes TEXT,
            logo_path TEXT,
            logo_placeholder TEXT,
            word_mark TEXT,
            source_file TEXT,
            proprietor_name TEXT,
            international_reg_no TEXT
        )
    ''')
    
    # Check if columns exist, if not add them
    cursor.execute("PRAGMA table_info(trademarks)")
    columns = [column[1] for column in cursor.fetchall()]
    
    if 'word_mark' not in columns:
        print(f"DEBUG: Adding word_mark column to existing table in {db_name}...")
        cursor.execute("ALTER TABLE trademarks ADD COLUMN word_mark TEXT")
        print(f"DEBUG: word_mark column added successfully to {db_name}.")
    
    if 'international_reg_no' not in columns:
        print(f"DEBUG: Adding international_reg_no column to existing table in {db_name}...")
        cursor.execute("ALTER TABLE trademarks ADD COLUMN international_reg_no TEXT")
        print(f"DEBUG: international_reg_no column added successfully to {db_name}.")
    
    # Every insert looks for the same proprietor and for combined records, which
    # are full table scans without these once a whole corpus is loaded.
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_proprietor ON trademarks (proprietor_name)")
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_combined ON trademarks (application_number)
        WHERE instr(application_number, ',') > 0
    """)
    
    conn.commit()
    print(f"DEBUG: Initialized database {db_name} for {db_type} data.")
    return conn, cursor

# Function to check if application already exists in database
def application_exists_in_db(application_number, db_type):
    """
    Check if application number already exists in the specified database (including combined ones)
    """
    if db_type == "word_mark":
        db_name = "journal_wordmark.db"
    elif db_type == "device_mark":
        db_name = "journal_devicemark.db"
    else:
        return False
    
    # Check if database file exists
    if not os.path.exists(db_name):
        return False
    
    try:
        conn = sqlite3.connect(db_name)
        cursor = conn.cursor()
        
        # Check for exact match or if the application number is part of a combined entry
        # (combined numbers are comma separated)
        cursor.execute("""
            SELECT EXISTS (SELECT 1 FROM trademarks WHERE application_number = ?)
                OR EXISTS (
                    SELECT 1 FROM trademarks
                    WHERE instr(application_number, ',') > 0
                    AND instr(',' || application_number || ',', ',' || ? || ',') > 0
                )
        """, (application_number, application_number))
        
        count = cursor.fetchone()[0]
        conn.close()
        return count > 0
    except sqlite3.Error as e:
        print(f"DEBUG: Error checking for duplicate in {db_name}: {e}")
        return False

# Function to check if application exists in any database
def application_exists_anywhere(application_number):
    """
    Check if application number exists in either word_mark or device_mark database
    """
    return (application_exists_in_db(application_number, "word_mark") or 
            application_exists_in_db(application_number, "device_mark"))

def find_similar_proprietor_records(proprietor_name, db_type, current_app_number):
    """
    Find existing records with the same proprietor name in the database
    """
    if not proprietor_name:
        return []
    
    if db_type == "word_mark":
        db_name = "journal_wordmark.db"
    elif db_type == "device_mark":
        db_name = "journal_devicemark.db"
    else:
        return []
    
    if not os.path.exists(db_name):
        return []
    
    try:
        conn = sqlite3.connect(db_name)
        cursor = conn.cursor()
        
        # Find records with same proprietor name (excluding current application)
        cursor.execute("""
            SELECT application_number, class, logo_path, company_name, 
                   goods_services, additional_notes, journal_no, journal_date
            FROM trademarks 
            WHERE proprietor_name = ? AND application_number NOT LIKE ?
        """, (proprietor_name, f"%{current_app_number}%"))
        
        results = cursor.fetchall()
        conn.close()
        
        return [{
            'application_number': row[0],
            'class': row[1],
            'logo_path': row[2],
            'company_name': row[3],
            'goods_services': row[4],
            'additional_notes': row[5],
            'journal_no': row[6],
            'journal_date': row[7]
        } for row in results]
        
    except sqlite3.Error as e:
        print(f"DEBUG: Error searching for similar proprietors: {e}")
        return []

def check_visual_similarity(logo_path1, logo_path2, threshold=85.0):
    """
    Check visual similarity between two logo images
    """
    global visual_analyzer
    
    if not logo_path1 or not logo_path2:
        return False, 0.0
    
    if not os.path.exists(logo_path1) or not os.path.exists(logo_path2):
        return False, 0.0
    
    try:
        # Initialize analyzer if needed
        if visual_analyzer is None:
            init_visual_analyzer()
        
        # Calculate similarity
        similarity_score, breakdown = visual_analyzer.calculate_visual_similarity_optimized(
            logo_path1, logo_path2
        )
        
        print(f"DEBUG: Visual similarity between {os.path.basename(logo_path1)} and {os.path.basename(logo_path2)}: {similarity_score:.2f}%")
        
        return similarity_score >= threshold, similarity_score
        
    except Exception as e:
        print(f"DEBUG: Error calculating visual similarity: {e}")
        return False, 0.0

def combine_all_similar_applications(all_similar_records, new_data):
    """
    **NEW FUNCTION**: Combine ALL similar applications into one record
    """
    # Collect all application numbers
    all_apps = set()
    all_classes = set()
    all_goods = []
    all_notes = []
    all_journals = []
    
    # Add from existing records
    for record in all_similar_records:
        app_nums = record['application_number']
        if ',' in app_nums:
            for app in app_nums.split(','):
                all_apps.add(app.strip())
        else:
            all_apps.add(app_nums.strip())
        
        # Collect other data
        if record.get('class'):
            if ',' in str(record['class']):
                for cls in str(record['class']).split(','):
                    all_classes.add(cls.strip())
            else:
                all_classes.add(str(record['class']).strip())
        
        if record.get('goods_services'):
            all_goods.append(record['goods_services'])
        if record.get('additional_notes'):
            all_notes.append(record['additional_notes'])
        if record.get('journal_no') and record.get('journal_date'):
            all_journals.append(f"{record['journal_no']}/{record['journal_date']}")
    
    # Add from new data
    all_apps.add(new_data['application_number'].strip())
    all_classes.add(str(new_data['class']).strip())
    if new_data.get('goods_services'):
        all_goods.append(new_data['goods_services'])
    if new_data.get('additional_notes'):
        all_notes.append(new_data['additional_notes'])
    if new_data.get('journal_no') and new_data.get('journal_date'):
        all_journals.append(f"{new_data['journal_no']}/{new_data['journal_date']}")
    
    # Sort and combine
    combined_app = ','.join(sorted(all_apps))
    combined_class = ','.join(sorted(all_classes))
    combined_goods = ' | '.join(all_goods) if all_goods else ''
    combined_notes = ' | '.join(all_notes) if all_notes else ''
    combined_journal_info = f"Journals: {' + '.join(all_journals)}" if all_journals else ''
    
    combined_data = {
        'application_number': combined_app,
        'class': combined_class,
        'goods_services': combined_goods,
        'additional_notes': f"{combined_notes} | {combined_journal_info}".strip(' |'),
    }
    
    print(f"DEBUG: ✅ **COMBINED ALL** applications: {combined_app}")
    print(f"DEBUG: ✅ **COMBINED ALL** classes: {combined_class}")
    
    return combined_data

def delete_all_similar_records(similar_records, db_type):
    """
    **NEW FUNCTION**: Delete all similar records after combining
    """
    if db_type == "word_mark":
        db_name = "journal_wordmark.db"
    elif db_type == "device_mark":
        db_name = "journal_devicemark.db"
    else:
        return False
    
    try:
        conn = sqlite3.connect(db_name)
        cursor = conn.cursor()
        
        for record in similar_records:
            cursor.execute("DELETE FROM trademarks WHERE application_number = ?", 
                         (record['application_number'],))
            print(f"DEBUG: Deleted existing record {record['application_number']}")
        
        conn.commit()
        conn.close()
        return True
        
    except sqlite3.Error as e:
        print(f"DEBUG: Error deleting similar records: {e}")
        return False

def cleanup_all_individual_logo_files(combined_app_number, similar_records, logo_path):
    """
    **NEW FUNCTION**: Remove all individual logo files after combining
    """
    apps_in_combined = combined_app_number.split(',')
    
    # Remove individual files for all applications in the combined set
    for app in apps_in_combined:
        app = app.strip()
        # Look for individual logo files
        for filename in os.listdir(JOURNAL_LOGO_DIR):
            if filename.startswith(f"{app}_") and not filename.startswith(combined_app_number):
                file_path = os.path.join(JOURNAL_LOGO_DIR, filename)
                try:
                    if file_path != logo_path:  # Don't delete the main combined file
                        os.remove(file_path)
                        print(f"DEBUG: Removed individual logo file {filename}")
                except Exception as e:
                    print(f"DEBUG: Error removing {filename}: {e}")
    
    # Also remove individual files for similar records
    for record in similar_records:
        if record.get('logo_path') and os.path.exists(record['logo_path']):
            try:
                if record['logo_path'] != logo_path:  # Don't delete the main combined file
                    os.remove(record['logo_path'])
                    print(f"DEBUG: Removed similar record logo {record['logo_path']}")
            except Exception as e:
                print(f"DEBUG: Error removing similar record logo: {e}")

def rename_logo_file(old_logo_path, new_combined_app_number):
    """
    Rename logo file to use combined application number
    """
    if not old_logo_path or not os.path.exists(old_logo_path):
        return old_logo_path
    
    try:
        # Extract directory and extension
        logo_dir = os.path.dirname(old_logo_path)
        _, ext = os.path.splitext(old_logo_path)
        
        # Create new filename with combined application number
        new_filename = f"{new_combined_app_number}{ext}"
        new_logo_path = os.path.join(logo_dir, new_filename)
        
        # Rename the file
        if not os.path.exists(new_logo_path):
            shutil.move(old_logo_path, new_logo_path)
            print(f"DEBUG: Renamed logo {os.path.basename(old_logo_path)} -> {os.path.basename(new_logo_path)}")
            return new_logo_path
        else:
            print(f"DEBUG: Target logo file {new_logo_path} already exists")
            return old_logo_path
            
    except Exception as e:
        print(f"DEBUG: Error renaming logo file: {e}")
        return old_logo_path

def update_logo_path(application_number, logo_path, db_type):
    """
    Point a combined record at the logo that was kept for it
    """
    conn, cursor = init_db(db_type)
    try:
        cursor.execute("UPDATE trademarks SET logo_path = ? WHERE application_number = ?",
                       (logo_path, application_number))
        conn.commit()
    finally:
        conn.close()

# **FIXED: Enhanced insert function that combines ALL similar applications**
def insert_trademark_data(trademark_data):
    """
    **FIXED VERSION** - Process applications and combine ALL similar ones (3+ applications)
    """
    application_number = trademark_data['application_number']
    proprietor_name = trademark_data.get('proprietor_name')
    logo_path = trademark_data.get('logo_path')
    
    # Check if application already exists in any database
    if application_exists_anywhere(application_number):
        print(f"DEBUG: Application {application_number} already exists in database. Skipping insertion.")
        return
    
    # Determine which database to use
    if trademark_data['word_mark'] is None:
        db_type = "device_mark"
    else:
        db_type = "word_mark"
    
    # **ENHANCED: Check for ALL similar proprietor names with visual similarity**
    if proprietor_name and logo_path and os.path.exists(logo_path):
        print(f"DEBUG: 🔍 Checking for ALL similar proprietors to '{proprietor_name}'...")
        
        # Search in both databases for similar proprietors
        similar_records = []
        similar_records.extend(find_similar_proprietor_records(proprietor_name, "word_mark", application_number))
        similar_records.extend(find_similar_proprietor_records(proprietor_name, "device_mark", application_number))
        
        if similar_records:
            print(f"DEBUG: 📋 Found {len(similar_records)} records with same proprietor name")
            
            # **KEY FIX: Find ALL visually similar records, not just the first one**
            all_similar_matches = []
            for similar_record in similar_records:
                existing_logo_path = similar_record.get('logo_path')
                
                if existing_logo_path and os.path.exists(existing_logo_path):
                    is_similar, similarity_score = check_visual_similarity(
                        logo_path, existing_logo_path, threshold=85.0
                    )
                    
                    if is_similar:
                        all_similar_matches.append((similar_record, similarity_score))
                        print(f"🎯 SIMILARITY DETECTED! {similarity_score:.2f}% with {similar_record['application_number']}")
            
            if all_similar_matches:
                print(f"🔥 **FOUND {len(all_similar_matches)} VISUALLY SIMILAR RECORDS - COMBINING ALL!**")
                
                # Extract just the records (without scores)
                similar_records_only = [match[0] for match in all_similar_matches]
                
                # **CRITICAL: Combine ALL similar records with new data**
                combined_data = combine_all_similar_applications(similar_records_only, trademark_data)
                
                # Choose the best logo path from all similar records
                best_logo_path = all_similar_matches[0][0]['logo_path']  # Use first similar record's logo
                
                # **CRITICAL: Delete ALL existing similar records**
                if delete_all_similar_records(similar_records_only, db_type):
                    print(f"✅ Deleted {len(similar_records_only)} existing similar records")
                
                # Insert the new combined record
                combined_trademark_data = trademark_data.copy()
                combined_trademark_data.update(combined_data)
                
                # Insert combined record
                if perform_single_insertion(combined_trademark_data):
                    # Rename the logo file to combined name
                    new_logo_path = rename_logo_file(best_logo_path, combined_data['application_number'])
                    update_logo_path(combined_data['application_number'], new_logo_path, db_type)
                    
                    # **CRITICAL: Clean up ALL individual logo files**
                    cleanup_all_individual_logo_files(combined_data['application_number'], similar_records_only, new_logo_path)
                    
                    # Remove the new logo file if it's different from the renamed one
                    if logo_path != new_logo_path and os.path.exists(logo_path):
                        os.remove(logo_path)
                        print(f"DEBUG: Removed new duplicate logo {logo_path}")
                    
                    print(f"🎉 **SUCCESS! Combined {len(all_similar_matches) + 1} applications: {combined_data['application_number']}**")
                    return  # Exit without normal insertion
                else:
                    print(f"❌ Failed to insert combined record")
            else:
                print(f"DEBUG: No visual similarity found above threshold for any records")
    
    # **If no similar records found or similarity below threshold, proceed with normal insertion**
    print(f"DEBUG: Inserting application {application_number} into {db_type} database")
    perform_single_insertion(trademark_data)

def perform_single_insertion(trademark_data):
    """
    **NEW FUNCTION**: Perform actual database insertion
    """
    application_number = trademark_data['application_number']
    
    # Determine which database to use
    if trademark_data['word_mark'] is None:
        db_type = "device_mark"
    else:
        db_type = "word_mark"
    
    print(f"DEBUG: Inserting application {application_number} into {db_type} database")
    
    # Initialize the appropriate database
    conn, cursor = init_db(db_type)
    
    try:
        # Insert data into database
        cursor.execute('''
            INSERT INTO trademarks (
                journal_no, journal_date, class, application_number, application_date,
                company_name, address, entity_type, address_for_service,
                usage_details, location_of_use, goods_services, additional_notes,
                logo_path, logo_placeholder, word_mark, source_file, proprietor_name,
                international_reg_no
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            trademark_data['journal_no'], trademark_data['journal_date'], trademark_data['class'], 
            trademark_data['application_number'], trademark_data['application_date'],
            trademark_data['company_name'], trademark_data['address'], trademark_data['entity_type'], 
            trademark_data['address_for_service'], trademark_data['usage_details'], 
            trademark_data['location_of_use'], trademark_data['goods_services'], 
            trademark_data['additional_notes'], trademark_data['logo_path'], 
            trademark_data['logo_placeholder'], trademark_data['word_mark'], 
            trademark_data['source_file'], trademark_data['proprietor_name'],
            trademark_data['international_reg_no']
        ))
        
        conn.commit()
        print(f"DEBUG: ✅ Successfully inserted application {application_number} into {db_type} database.")
        return True
        
    except sqlite3.IntegrityError as e:
        print(f"DEBUG: Duplicate application {application_number} detected. Skipping insertion. Error: {e}")
        return False
    except sqlite3.Error as e:
        print(f"DEBUG: Database error inserting application {application_number}: {e}")
        return False
    finally:
        conn.close()

# Function to dynamically find the starting page of trademark data in journal PDF
def find_trademark_start_page(doc):
    for page_num in range(len(doc)):
        page = doc[page_num]
        text = page.get_text("text").upper()
        
        if "APPLICATIONS ADVERTISED BEFORE REGISTRATION" in text:
            print(f"DEBUG: Found transition header on page {page_num}. Starting extraction from page {page_num + 1}.")
            return page_num + 1
        
        # Issues split by class can open straight on an application
        if has_valid_journal_header(page.get_text("text")):
            return page_num
        
        if re.search(r"CLASS \d+", text):
            lines = text.split("\n")
            for i, line in enumerate(lines):
                if re.search(r"CLASS \d+", line) and i + 1 < len(lines):
                    next_line = lines[i + 1].strip()
                    if re.match(r"\d+\s+\d{2}/\d{2}/\d{4}", next_line):
                        print(f"DEBUG: Found Class pattern with structured entry on page {page_num}. Starting extraction from this page.")
                        return page_num
    
    print("DEBUG: No clear starting page found. Starting from page 0.")
    return 0

# Function to extract images (logos) from a page and save them
def extract_logo_from_page(page, application_number, page_num, is_journal):
    """
    Enhanced image extraction function
    """
    logo_subdir = JOURNAL_LOGO_DIR if is_journal else CLIENT_LOGO_DIR
    
    # Check if any logo already exists for this application
    existing_files = [f for f in os.listdir(logo_subdir) if f.startswith(f"{application_number}_")]
    if existing_files:
        existing_path = os.path.join(logo_subdir, existing_files[0])
        print(f"DEBUG: ✅ Logo already exists for application {application_number}: {existing_files[0]}")
        return existing_path
    
    try:
        images = page.get_images(full=True)
        print(f"DEBUG: 🔍 Found {len(images)} images on page {page_num} for application {application_number}")
        
        if not images:
            print(f"DEBUG: ❌ No images found for application {application_number} on page {page_num}")
            return None
        
        doc = page.parent
        
        for img_index, img in enumerate(images):
            try:
                xref = img[0]
                base_image = doc.extract_image(xref)
                image_bytes = base_image["image"]
                
                # Validate image data
                if len(image_bytes) < 100:  # Skip very small images
                    print(f"DEBUG: ⚠️ Skipping very small image {img_index} ({len(image_bytes)} bytes)")
                    continue
                
                # Create filename with img_index
                logo_filename = f"{application_number}_page_{page_num}_img_{img_index}.png"
                logo_path = os.path.join(logo_subdir, logo_filename)
                
                # Save the image
                with open(logo_path, "wb") as img_file:
                    img_file.write(image_bytes)
                
                # Verify the saved image
                if os.path.exists(logo_path) and os.path.getsize(logo_path) > 0:
                    print(f"DEBUG: ✅ Successfully extracted logo for application {application_number}: {logo_filename}")
                    return logo_path
                else:
                    print(f"DEBUG: ❌ Failed to save image properly: {logo_path}")
                    
            except Exception as e:
                print(f"DEBUG: ❌ Error extracting image {img_index}: {e}")
                continue
                
        print(f"DEBUG: ❌ No valid images could be extracted for application {application_number}")
        return None
        
    except Exception as e:
        print(f"DEBUG: ❌ Error in extract_logo_from_page for application {application_number}: {e}")
        return None

# Function to extract word mark from lines between journal header and application number
def extract_word_mark(lines, journal_line_idx):
    """
    Extract word mark that appears between journal header and application number
    """
    word_mark_lines = []
    
    # Start from the line after journal header
    for i in range(journal_line_idx + 1, len(lines)):
        line = lines[i].strip()
        
        # Skip empty lines
        if not line:
            continue
            
        # Stop when we hit application number pattern
        if re.match(r"^\d+\s+\d{2}/\d{2}/\d{4}", line):
            break
            
        # Stop when we hit another journal header
        if re.match(r"Trade Marks Journal No:", line):
            break
            
        # Skip priority claimed lines
        if re.match(r"Priority claimed from", line, re.I):
            continue
            
        # This line is likely part of the word mark
        word_mark_lines.append(line)
    
    if word_mark_lines:
        word_mark = " ".join(word_mark_lines).strip()
        # Clean up the word mark - remove excessive whitespace
        word_mark = re.sub(r'\s+', ' ', word_mark)
        print(f"DEBUG: Extracted word mark: '{word_mark}'")
        return word_mark
    
    return None

# Function to extract placeholder text where a logo might be absent
def extract_logo_placeholder(text, lines, start_idx):
    placeholder = ""
    for i in range(start_idx, min(start_idx + 5, len(lines))):
        if i >= len(lines):
            break
        line = lines[i].strip()
        line_upper = line.upper()
        
        if any(phrase in line_upper for phrase in ["NO LOGO", "DEVICE NOT PRESENT", "TEXT MARK", "NO DEVICE", "LOGO NOT PROVIDED"]):
            placeholder = line
            break
    print(f"DEBUG: Extracted logo placeholder: {placeholder if placeholder else 'None'}")
    return placeholder if placeholder else None

# Function to extract proprietor name from company name
def extract_proprietor_name(company_name):
    if not company_name:
        return None
        
    trading_as_match = re.match(r"(.+?)\s+TRADING AS\s+.+", company_name, re.I)
    if trading_as_match:
        proprietor = trading_as_match.group(1).strip()
        print(f"DEBUG: Extracted proprietor from 'TRADING AS': {proprietor}")
        return proprietor
    
    if " AND " in company_name.upper():
        proprietors = [name.strip() for name in company_name.split(" AND ")]
        proprietor_str = ", ".join(proprietors)
        print(f"DEBUG: Extracted multiple proprietors: {proprietor_str}")
        return proprietor_str
    
    print(f"DEBUG: Using company_name as proprietor: {company_name}")
    return company_name

# Function to extract international registration number
def extract_international_reg_no(line):
    """
    Extract international registration number from format [International Registration No. : 1834676]
    """
    match = re.search(r"\[International Registration No\.\s*:\s*(\d+)\]", line, re.I)
    if match:
        return match.group(1)
    return None

# Function to find entity type and extract address properly
def extract_entity_type_and_address(lines, start_idx, is_international=False):
    """
    Extract entity_type as the line right above 'Address for service in India/Attorney address:'
    and address as all lines from start_idx until entity_type (excluding entity_type)
    For international applications, extract only the next line after company_name as address
    """
    entity_type = None
    address_lines = []
    
    if is_international:
        # For international applications, only extract the next line as address
        if start_idx < len(lines):
            address = lines[start_idx].strip()
            print(f"DEBUG: Extracted address for international application: '{address}'")
            return None, address  # entity_type is None for international
    
    service_address_idx = None
    
    # Find the index of "Address for service in India/Attorney address:"
    for i in range(start_idx, len(lines)):
        line = lines[i].strip()
        if re.match(r"Address for service", line, re.I):
            service_address_idx = i
            break
    
    # If found, extract entity_type as the line right above it
    if service_address_idx and service_address_idx > 0:
        entity_type = lines[service_address_idx - 1].strip()
        print(f"DEBUG: Found entity_type: '{entity_type}' at line {service_address_idx - 1}")
        
        # Extract address lines from start_idx until entity_type line (excluding entity_type)
        for i in range(start_idx, service_address_idx - 1):
            line = lines[i].strip()
            if line:
                address_lines.append(line)
    else:
        # Fallback: extract address until we hit entity type indicators
        for i in range(start_idx, len(lines)):
            line = lines[i].strip()
            
            # Check for entity type indicators
            if re.search(r"Individual|Company|Private Limited|Public Company|Partnership|Body Incorporate|Natural Person|Artificial Person|Director|Proprietorship|LLP|LIMITED LIABILITY PARTNERSHIP|PROPRIETOR", line, re.I):
                entity_type = line
                print(f"DEBUG: Found entity_type (fallback): '{entity_type}'")
                break
            elif re.match(r"Address for service", line, re.I):
                break
            elif re.match(r"Trade Marks Journal No:", line):
                break
            elif line:
                address_lines.append(line)
    
    address = " ".join(address_lines).strip()
    print(f"DEBUG: Extracted address: '{address}'")
    
    return entity_type, address

# Function to extract goods and services that may span multiple pages
def extract_goods_services_multi_page(doc, start_page, start_line_idx, lines):
    """
    Extract goods and services that may continue to next pages
    """
    goods_services_lines = []
    
    # First, get content from current page starting from start_line_idx
    for i in range(start_line_idx, len(lines)):
        line = lines[i].strip()
        if re.match(r"Trade Marks Journal No:", line):
            break
        if line:
            goods_services_lines.append(line)
    
    # Continue to next pages if needed
    current_page = start_page + 1
    while current_page < len(doc):
        page = doc[current_page]
        text = page.get_text("text")
        page_lines = text.split("\n")
        
        # Check if this page starts with a new journal entry
        if any(re.match(r"Trade Marks Journal No:", line.strip()) for line in page_lines[:5]):
            break
            
        # Add lines from this page until we hit a new journal entry
        for line in page_lines:
            line = line.strip()
            if re.match(r"Trade Marks Journal No:", line):
                return " ".join(goods_services_lines).strip()
            if line:
                goods_services_lines.append(line)
        
        current_page += 1
    
    return " ".join(goods_services_lines).strip()

# Function to check if page has required journal header format
def join_wrapped_header(text):
    """
    A few pages print the class, or the application date, on a line of its own
    """
    text = re.sub(r"(Trade Marks Journal No:[^\n]*\d)\s*\n\s*(Class\s+\d+)", r"\1 \2", text)
    return re.sub(r"(?m)^(\d{5,8})[^\S\n]*\n(\d{2}/\d{2}/\d{4})[^\S\n]*$", r"\1 \2", text)

def has_valid_journal_header(text):
    """
    Check if page has Trade Marks Journal No: , date, and class at the beginning
    """
    lines = text.split("\n")[:10]  # Check first 10 lines
    for line in lines:
        if re.match(r"Trade Marks Journal No:\s*\d+\s*,\s*\d{2}/\d{2}/\d{4}\s+Class\s+\d+", line.strip()):
            return True
    return False

def save_mark_image(doc, xref, application_number, page_num):
    """Save an advertised mark's image as PNG and return its path."""
    pixmap = fitz.Pixmap(doc, xref)
    if pixmap.colorspace is None or pixmap.colorspace.n != 3:
        pixmap = fitz.Pixmap(fitz.csRGB, pixmap)
    logo_path = os.path.join(JOURNAL_LOGO_DIR, f"{application_number}_page_{page_num}_img_0.png")
    pixmap.save(logo_path)
    return logo_path

def extract_publication_layout(doc, pdf_path):
    """Extract applications from the layout used since late 2026"""
    image_paths = []
    seen = set()
    for record, page_num, mark_xref in publication_layout.iter_applications(doc):
        application_number = record['application_number']
        if application_number in seen:
            continue
        seen.add(application_number)
        if application_exists_anywhere(application_number):
            print(f"DEBUG: Application {application_number} already exists in database. Skipping.")
            continue
        
        mark_text = record.pop('mark_text')
        logo_path = None
        if mark_xref:
            logo_path = save_mark_image(doc, mark_xref, application_number, page_num)
            image_paths.append(logo_path)
        elif not mark_text:
            print(f"⚠️ No word or image found for application {application_number}")
        
        insert_trademark_data({
            **record,
            'company_name': record['proprietor_name'],
            'address_for_service': '',  # not printed in this layout
            'logo_path': logo_path,
            'logo_placeholder': None,
            # As in the older layout, a mark with an image is a device mark
            'word_mark': None if logo_path else mark_text,
            'source_file': pdf_path,
        })
    
    record_source_applications(pdf_path, seen)
    print(f"DEBUG: Processed {len(seen)} unique applications in this session.")
    return image_paths

# Function to extract data from a PDF (journal or client)
def extract_data_from_pdf(pdf_path, is_journal=True):
    print(f"DEBUG: Processing started at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    doc = fitz.open(pdf_path)
    if is_journal and publication_layout.uses_publication_layout(doc):
        try:
            return extract_publication_layout(doc, pdf_path)
        finally:
            doc.close()
    
    start_page = find_trademark_start_page(doc) if is_journal else 0
    print(f"DEBUG: Starting extraction from page {start_page} for {pdf_path}.")
    
    current_class = None
    journal_no = None
    journal_date = None
    processed_applications = set()  # Track processed applications in this session
    extracted_image_paths = []  # Track extracted image paths
    
    for page_num in range(start_page, len(doc)):
        page = doc[page_num]
        text = join_wrapped_header(page.get_text("text"))
        
        # Check if page has valid journal header format
        if not has_valid_journal_header(text):
            print(f"DEBUG: Skipping page {page_num} - no valid journal header format")
            continue
            
        print(f"DEBUG: Processing page {page_num}")
        lines = text.split("\n")
        
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            
            # Look for journal header with class
            journal_match = re.match(r"Trade Marks Journal No:\s*(\d+)\s*,\s*(\d{2}/\d{2}/\d{4})\s*Class\s*(\d+)", line)
            if journal_match:
                journal_no, journal_date, current_class = journal_match.groups()
                print(f"DEBUG: Extracted journal_no: {journal_no}, journal_date: {journal_date}, class: {current_class}")
                
                # Extract word mark after journal header (skip priority claimed lines)
                word_mark = extract_word_mark(lines, i)
                
                # Look for application number after word mark
                j = i + 1
                application_number = None
                application_date = None
                
                while j < len(lines):
                    next_line = lines[j].strip()
                    app_match = re.match(r"(\d+)\s+(\d{2}/\d{2}/\d{4})", next_line)
                    if app_match:
                        application_number, application_date = app_match.groups()
                        print(f"DEBUG: Found application {application_number}, date: {application_date}")
                        break
                    j += 1
                
                if not application_number:
                    print("DEBUG: No application number found for this journal entry")
                    i += 1
                    continue
                
                # Check if we've already processed this application in this session
                if application_number in processed_applications:
                    print(f"DEBUG: Application {application_number} already processed in this session. Skipping.")
                    i = j + 1
                    continue
                
                # Check if application already exists in database
                if application_exists_anywhere(application_number):
                    print(f"DEBUG: Application {application_number} already exists in database. Skipping.")
                    processed_applications.add(application_number)
                    i = j + 1
                    continue
                
                # Add to processed set
                processed_applications.add(application_number)
                
                # Extract proprietor name and international registration number
                k = j + 1
                proprietor_name = ""
                international_reg_no = None
                
                # Check for international registration number first
                if k < len(lines):
                    int_reg_line = lines[k].strip()
                    international_reg_no = extract_international_reg_no(int_reg_line)
                    if international_reg_no:
                        print(f"DEBUG: Found international registration: {international_reg_no}")
                        k += 1  # Move to next line for proprietor name
                
                # Get proprietor name (next line after application or international reg)
                if k < len(lines):
                    proprietor_name = lines[k].strip()
                    print(f"DEBUG: Extracted proprietor_name: {proprietor_name}")
                    k += 1
                
                # Extract entity_type and address using the improved function
                # Pass is_international flag to handle international applications differently
                entity_type, address = extract_entity_type_and_address(lines, k, is_international=bool(international_reg_no))
                
                # For international applications, set entity_type to None
                if international_reg_no:
                    entity_type = None
                    print(f"DEBUG: Set entity_type to None for international application")
                
                company_name = proprietor_name  # Use proprietor name as company name
                
                # Find where address extraction ended and continue from there
                service_address_start = None
                for idx in range(k, len(lines)):
                    if re.match(r"Address for service", lines[idx].strip(), re.I):
                        service_address_start = idx
                        break
                
                if service_address_start:
                    k = service_address_start
                elif international_reg_no:
                    # For international applications, move k to after the single address line
                    k += 1
                
                # Extract address for service
                address_for_service = ""
                while k < len(lines):
                    service_line = lines[k].strip()
                    if re.match(r"Address for service", service_line, re.I):
                        k += 1
                        service_lines = []
                        while k < len(lines):
                            sub_line = lines[k].strip()
                            if (re.match(r"Used Since|Proposed to be Used", sub_line, re.I) or 
                                re.match(r"Trade Marks Journal No:", sub_line) or
                                re.match(r"\d+\s+\d{2}/\d{2}/\d{4}", sub_line)):
                                break
                            if sub_line:
                                service_lines.append(sub_line)
                            k += 1
                        address_for_service = " ".join(service_lines).strip()
                        break
                    if (re.match(r"Used Since|Proposed to be Used", service_line, re.I) or 
                        re.match(r"Trade Marks Journal No:", service_line)):
                        break
                    k += 1
                
                print(f"DEBUG: Extracted address_for_service: {address_for_service}")
                
                # Extract usage details
                usage_details = ""
                while k < len(lines):
                    usage_line = lines[k].strip()
                    if re.match(r"Used Since|Proposed to be Used", usage_line, re.I):
                        usage_details = usage_line
                        k += 1
                        break
                    if re.match(r"Trade Marks Journal No:", usage_line):
                        break
                    k += 1
                
                print(f"DEBUG: Extracted usage_details: {usage_details}")
                
                # Extract location of use
                location_of_use = ""
                if k < len(lines):
                    location_line = lines[k].strip()
                    if (re.match(r"^[A-Z\s]+$", location_line) and 
                        len(location_line.split()) <= 3 and
                        not re.match(r"Trade Marks Journal No:", location_line)):
                        location_of_use = location_line
                        k += 1
                
                print(f"DEBUG: Extracted location_of_use: {location_of_use}")
                
                # Extract goods and services (may span multiple pages)
                goods_services = extract_goods_services_multi_page(doc, page_num, k, lines)
                print(f"DEBUG: Extracted goods_services: {goods_services[:100]}...")
                
                # Move k to end of goods_services section
                while k < len(lines):
                    goods_line = lines[k].strip()
                    if (re.match(r"Trade Marks Journal No:", goods_line) or
                        any(phrase in goods_line.upper() for phrase in ["REGISTRATION OF THIS TRADE MARK", "NO EXCLUSIVE RIGHT", "THIS IS CONDITION"])):
                        break
                    k += 1
                
                # Extract additional notes
                additional_notes_lines = []
                while k < len(lines):
                    notes_line = lines[k].strip()
                    if re.match(r"Trade Marks Journal No:", notes_line):
                        break
                    if notes_line:
                        additional_notes_lines.append(notes_line)
                    k += 1
                
                additional_notes = " ".join(additional_notes_lines).strip()
                print(f"DEBUG: Extracted additional_notes: {additional_notes[:100]}...")
                
                # Extract logo
                print(f"DEBUG: 🎯 Attempting to extract logo for application {application_number} on page {page_num}")
                logo_path = extract_logo_from_page(page, application_number, page_num, is_journal)
                
                # Add to extracted images list immediately
                if logo_path:
                    extracted_image_paths.append(logo_path)
                    print(f"DEBUG: ✅ Added {logo_path} to extracted images list (Total: {len(extracted_image_paths)})")
                else:
                    print(f"DEBUG: ❌ No logo extracted for application {application_number}")
                
                logo_placeholder = None
                if not logo_path and not word_mark:
                    logo_placeholder = extract_logo_placeholder(text, lines, 0)
                
                # If there's an image, set word_mark to None
                if logo_path:
                    word_mark = None
                
                # Extract final proprietor name
                final_proprietor_name = extract_proprietor_name(company_name)
                
                # Prepare trademark data dictionary
                trademark_data = {
                    'journal_no': journal_no,
                    'journal_date': journal_date,
                    'class': current_class,
                    'application_number': application_number,
                    'application_date': application_date,
                    'company_name': company_name,
                    'address': address,
                    'entity_type': entity_type,
                    'address_for_service': address_for_service,
                    'usage_details': usage_details,
                    'location_of_use': location_of_use,
                    'goods_services': goods_services,
                    'additional_notes': additional_notes,
                    'logo_path': logo_path,
                    'logo_placeholder': logo_placeholder,
                    'word_mark': word_mark,
                    'source_file': pdf_path,
                    'proprietor_name': final_proprietor_name,
                    'international_reg_no': international_reg_no
                }
                
                # **CRITICAL: Insert data with enhanced similarity checking**
                insert_trademark_data(trademark_data)
                
                # Move to next iteration
                i = k
                continue
            
            i += 1
    
    doc.close()
    if is_journal:
        record_source_applications(pdf_path, processed_applications)
    
    print(f"DEBUG: Processing completed at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"DEBUG: Processed {len(processed_applications)} unique applications in this session.")
    
    # Show extracted image count
    print(f"DEBUG: ✅ Total extracted images: {len(extracted_image_paths)}")
    if extracted_image_paths:
        print(f"DEBUG: First 10 extracted images:")
        for i, img_path in enumerate(extracted_image_paths[:10]):
            print(f"   {i+1}. {os.path.basename(img_path)}")
        if len(extracted_image_paths) > 10:
            print(f"   ... and {len(extracted_image_paths) - 10} more")
    
    return extracted_image_paths

# Main function to process PDFs
def process_trademarks(journal_pdf_path):
    print(f"Processing journal PDF: {journal_pdf_path}")
    
    # Initialize visual similarity analyzer
    init_visual_analyzer()
    
    extracted_images = extract_data_from_pdf(journal_pdf_path, is_journal=True)
    
    if not source_applications(journal_pdf_path):
        raise NoApplicationsFound(
            f"No trademark applications found in {os.path.basename(journal_pdf_path)}. "
            "It may hold only notices, or the journal layout may have changed."
        )
    
    print(f"✅ PDF processing complete. Extracted {len(extracted_images)} images.")
    print("🔍 Visual similarity checking was performed during processing.")
    return extracted_images

if __name__ == "__main__":
    journal_pdf = "/Users/sp-macpro/Downloads/2198.pdf"
    extracted_image_paths = process_trademarks(journal_pdf)
    
    print(f"\n📋 SUMMARY:")
    print(f"   📁 Total images extracted: {len(extracted_image_paths)}")
    print(f"   📍 Images saved in: {JOURNAL_LOGO_DIR}")
    print(f"   🔍 Similar trademarks were automatically combined based on proprietor name and visual similarity")
