
import os
import csv
import json
import glob
import re
from bs4 import BeautifulSoup
import os
from google import genai
from google.genai import types
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity
from dotenv import load_dotenv
from tenacity import retry, wait_exponential, stop_after_attempt, retry_if_exception_type
import uuid
import time
import math

import math
# Ensure project root is in path for imports if needed
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mapping_context.lookup_manager import WorkupLookup

load_dotenv()

def load_keys_from_context(directory):
    """
    Wrapper to initialize WorkupLookup and return it along with reference keys for embeddings.
    Returns:
       lookup: WorkupLookup instance
       ref_keys: List of unique Canonical Keys (for embedding)
    """
    lookup = WorkupLookup(directory)
    # Get all unique 'TÊN KỸ THUẬT' from the workup dataframe for embeddings
    ref_keys = lookup.workup_df['TÊN KỸ THUẬT'].dropna().unique().tolist()
    # Add 'TÊN CHỈ ĐỊNH' as well? Maybe too broad. Let's stick to technical names for matching.
    
    return lookup, ref_keys

class TableClassifier:
    def __init__(self, lookup, ref_keys):
        self.id = uuid.uuid4().hex[:6]
        self.api_key = os.getenv("GEMINI_API_KEY")
        self.client = None
        self.lookup = lookup
        self.ref_keys = ref_keys # List of canonical keys
        self.ref_embeddings = None
        
        if self.api_key:
            try:
                self.client = genai.Client(api_key=self.api_key)
                self._init_embeddings()
            except Exception as e:
                print(f"[WARN] Gemini Client Init Failed: {e}")

    def _init_embeddings(self):
        import pickle
        
        # Cache file path
        # Assuming lookup has mapping_dir, or we deduce it. 
        # But classifier only has lookup instance. lookup.mapping_dir is available.
        cache_dir = getattr(self.lookup, 'mapping_dir', 'mapping_context')
        cache_path = os.path.join(cache_dir, "embeddings_store.pkl")
        
        # 1. Load Cache
        key_to_vec = {}
        if os.path.exists(cache_path):
            try:
                with open(cache_path, 'rb') as f:
                    key_to_vec = pickle.load(f)
                print(f"[INFO] Loaded embeddings cache: {len(key_to_vec)} keys.")
            except Exception as e:
                print(f"[WARN] Failed to load embedding cache: {e}")
        
        # 2. Identify Missing Keys
        missing_keys = [k for k in self.ref_keys if k not in key_to_vec]
        
        if missing_keys:
            print(f"[INFO] Computing embeddings for {len(missing_keys)} new keys...")
            
            # Batch process embeddings
            batch_size = 20
            embedding_dim = 768
            
            for i in range(0, len(missing_keys), batch_size):
                batch = missing_keys[i:i+batch_size]
                try:
                    emb_matrix = self._get_batch_embeddings(batch)
                    
                    if emb_matrix is not None:
                        # Inspect dim
                        if i == 0 and len(key_to_vec) == 0:
                            embedding_dim = emb_matrix.shape[1]
                        
                        for j, key in enumerate(batch):
                            key_to_vec[key] = emb_matrix[j]
                    else:
                        # Failed batch? Use zeros or skip?
                        # Using zeros might poison the cache. Better to not add.
                        # But then we loop forever?
                        # Let's add zeros but warn.
                        print(f"[WARN] Batch {i} returned None. Filling zeros.")
                        for key in batch:
                            key_to_vec[key] = np.zeros(embedding_dim)

                except Exception as e:
                     print(f"[ERR] Batch embedding failed: {e}")
            
            # Save updated cache
            try:
                with open(cache_path, 'wb') as f:
                    pickle.dump(key_to_vec, f)
                print(f"[INFO] Updated listing cache saved to {cache_path}")
            except Exception as e:
                print(f"[WARN] Could not save cache: {e}")
        
        # 3. Build Reference Matrix in Order
        # We must align rows of ref_embeddings exactly with self.ref_keys list
        valid_embeddings = []
        valid_indices = []
        
        for idx, key in enumerate(self.ref_keys):
            if key in key_to_vec:
                valid_embeddings.append(key_to_vec[key])
                valid_indices.append(idx)
            else:
                # Should not happen if we just processed missing, unless error
                # If missing, we can't match this key semantically.
                pass
                
        if valid_embeddings:
            self.ref_embeddings = np.vstack(valid_embeddings)
            # IMPORTANT: The find_best_match returns an index.
            # That index must correspond to self.ref_keys.
            # But if we skipped some keys (failed embedding), the index shifts!
            # Solution: We should only keep the keys that have embeddings in self.ref_keys for the CLASSIFIER's usage.
            # But self.ref_keys might be used outside? 
            # Safest: Update self.ref_keys to only include those we successfully embedded 
            # OR include zeros for failed ones to maintain index alignment.
            # Let's include zeros for failures to handle alignment rigidly.
            
            full_matrix = []
            sample_dim = valid_embeddings[0].shape[0]
            
            for key in self.ref_keys:
                if key in key_to_vec:
                    full_matrix.append(key_to_vec[key])
                else:
                    full_matrix.append(np.zeros(sample_dim))
            
            self.ref_embeddings = np.vstack(full_matrix)
        else:
            self.ref_embeddings = None

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    def _get_batch_embeddings(self, texts):
        if not self.client: return None
        try:
            resp = self.client.models.embed_content(
                model="models/text-embedding-004",
                contents=texts,
                config=types.EmbedContentConfig(task_type="SEMANTIC_SIMILARITY")
            )
            return np.array([e.values for e in resp.embeddings])
        except Exception as e:
            print(f"[DEBUG] Embed Error: {e}")
            raise e

    def find_best_match(self, query, threshold=0.85):
        if self.ref_embeddings is None or not self.client:
            return None
            
        try:
            # Embed query
            q_resp = self.client.models.embed_content(
                model="models/text-embedding-004",
                contents=query,
                config=types.EmbedContentConfig(task_type="SEMANTIC_SIMILARITY")
            )
            q_embed = np.array(q_resp.embeddings[0].values).reshape(1, -1)
            
            # Ensure query dim matches ref dim
            if q_embed.shape[1] != self.ref_embeddings.shape[1]:
                return None # Dimension mismatch (model changed?)
                
            # Cosine Sim
            sims = cosine_similarity(q_embed, self.ref_embeddings)[0]
            best_idx = np.argmax(sims)
            best_score = sims[best_idx]
            
            if best_score >= threshold:
                return self.ref_keys[best_idx]
            
            return None
        except Exception as e:
            print(f"[WARN] Match failed: {e}")
            return None

def process_table(table_element, classifier):
    measurements = []
    rows = table_element.find_all('tr')
    
    # Header/Admin Table Check
    # Scan first 5 rows to see if this is an Order List or Patient Info table
    admin_keywords = ['khoa', 'bác sĩ', 'tg yêu cầu', 'tg thực hiện', 'trạng thái', 'người thực hiện', 'ngày chỉ định', 'số phiếu']
    
    for r in rows[:5]:
        r_text = " ".join([c.get_text().strip().lower() for c in r.find_all(['td', 'th'])])
        matched_admin = [k for k in admin_keywords if k in r_text]
        if matched_admin:
             print(f"[INFO] Skipped administrative table (Matched: {matched_admin}).")
             return []

    col_map = {}
    current_group = "General" # Default group context
    
    for row in rows:
        cols = row.find_all(['td', 'th'])
        if not cols:
            continue
            
        col_texts = [c.get_text(separator=' -- ').strip() for c in cols]
        
        # Section Header Detection
        # If row has few columns (merged) or text indicates a group
        full_text = " ".join(col_texts).lower()
        
        # Heuristic for section header:
        # 1. Single meaningful column?
        # 2. Keywords like "Huyết học", "Sinh hóa", "Nước tiểu", "Miễn dịch", "Vi sinh"
        if len(col_texts) < 3 or (len(col_texts) > 0 and not any(char.isdigit() for char in full_text)):
             # Check for known group keywords
             groups = {
                 'huyet hoc': 'Huyết học',
                 'sinh hoa': 'Sinh hóa',
                 'nuoc tieu': 'Nước tiểu',
                 'mien dich': 'Miễn dịch',
                 'vi sinh': 'Vi sinh',
                 'dong mau': 'Đông máu'
             }
             found_group = False
             for k, v in groups.items():
                 # unidecode check would be better, but simple substring matches often work
                 # simplistic normalization
                 norm_text = full_text.replace('ê', 'e').replace('ố', 'o').replace('á', 'a').replace('ấ', 'a')
                 if k in norm_text:
                     current_group = v
                     found_group = True
                     print(f"[INFO] Table Section Detected: {current_group}")
                     break
             
             if found_group:
                 continue

        row_lower = [t.lower() for t in col_texts]
        
        # Header Detection (more robust with Vietnamese diacritic variations)
        # Check if any column contains "kết quả" or similar result indicators
        row_str = " ".join(row_lower)
        if 'kết quả' in row_str or 'result' in row_str or 'ket qua' in row_str:
            for idx, txt in enumerate(row_lower):
                # Result column
                if any(x in txt for x in ['kết quả', 'result', 'giá trị', 'ket qua', 'gia tri']):
                    col_map['result'] = idx
                # Unit column
                elif any(x in txt for x in ['đơn vị', 'unit', 'don vi']):
                    col_map['unit'] = idx
                # Normal range column (handle "chi số" vs "chỉ số")
                elif any(x in txt for x in ['chỉ số', 'chi số', 'chi so', 'csbt', 'normal', 'tham chiếu', 'tham chieu', 'reference', 'range']):
                    col_map['range'] = idx
                # Explicitly detect "SL" (Quantity) to ignore
                elif any(x == txt or x in ['sl', 'số lượng', 'so luong'] for x in ['sl', 'số lượng', 'so luong']):
                    col_map.setdefault('ignore', []).append(idx)
                    
            # If we found a header, skip this row and continue
            if 'result' in col_map:
                print(f"[DEBUG] Header detected. col_map: {col_map}")
                continue

        # Data Extraction
        param_idx = 1 if len(col_texts) > 2 else 0
        
        # Skip header rows if we didn't catch them above
        if col_texts[param_idx].lower() in ['tên chỉ định', 'parameter', 'kết quả', 'unit', 'csbt', 'số phiếu', 'diễn giải', 'tên xét nghiệm']: 
             continue
        
        raw_param = col_texts[param_idx]
        if not raw_param: continue

        # Cleaning
        clean_param = re.sub(r'\[.*?\]', '', raw_param).strip()
        
        matched_key = None
        
        # 1. Look up using WorkupLookup logic (Exact / Synonym / Substring)
        lookup_res = classifier.lookup.search(clean_param)
        if lookup_res:
            matched_key = lookup_res.get('TÊN KỸ THUẬT')
        
        if not matched_key:
             # 2. Semantic Match (Fallback)
             # threshold decreased to 0.60 to capture more rows
            matched_key = classifier.find_best_match(clean_param, threshold=0.60)

        # Extraction using Map or Defaults
        result = ""
        unit = ""
        normal_range = ""
        
        count = len(col_texts)
        
        # Content-based column identification (Dynamic per row)
        result_candidate = ""
        result_idx = -1
        
        # If we have a map, try it first
        if col_map and 'result' in col_map and col_map['result'] < count:
            result_candidate = col_texts[col_map['result']]
            result_idx = col_map['result']
        
        # Verify result candidate is numeric-ish. If not, scan for a better one.
        is_numeric = lambda x: bool(re.search(r'\d', x)) and len(x) < 15
        
        # Use fallback if:
        # 1. No map
        # 2. Mapped column is empty
        # 3. Mapped column is likely the SL (Quantity) column incorrectly mapped
        # Note: We TRUST the map even if non-numeric (e.g. "Negative", "Dương tính") if it has content.
        # Only fallback if empty.
        
        ignored_indices = col_map.get('ignore', [])
        
        if not result_candidate.strip():
            # scan for nearest numeric column (skip col 0 - STT?)
            start_search = 1 if count > 1 else 0
            for i in range(start_search, count):
                if col_texts[i] == raw_param: continue
                if i in ignored_indices: continue # Skip known ignored columns
                
                # Prioritize columns that look REALLY numeric (digits and dots only)
                if is_numeric(col_texts[i]):
                    result_candidate = col_texts[i]
                    result_idx = i
                    break
        
        result = result_candidate
        
        # Detect Unit
        unit_candidate = ""
        if col_map and 'unit' in col_map and col_map['unit'] < count:
            unit_candidate = col_texts[col_map['unit']]
        
        common_units = ['g/l', '%', 'mmol/l', 'u/l', 'u/ml', 'mg/dl', 'fl', 't/l', 'pg', 'umol/l', 'giây', 'giay', 'unit', 'copies/ml']
        if not unit_candidate or len(unit_candidate) > 15:
            for i in range(1, count):
                if i == result_idx: continue
                val_lower = col_texts[i].lower()
                if val_lower in common_units or any(u in val_lower for u in common_units):
                    unit_candidate = col_texts[i]
                    break
        unit = unit_candidate
        
        # Detect Range
        range_candidate = ""
        if col_map and 'range' in col_map and col_map['range'] < count:
             range_candidate = col_texts[col_map['range']]
        
        if not range_candidate:
            for i in range(1, count):
                if i == result_idx or col_texts[i] == unit_candidate: continue
                if ('-' in col_texts[i] or '<' in col_texts[i] or '>' in col_texts[i]) and re.search(r'\d', col_texts[i]):
                    range_candidate = col_texts[i]
                    break
        normal_range = range_candidate
            
        # Refined Guard based on user request:
        # "result can be null in unit or normal range but cannot null in both"
        # Interpreted as: Row is valid if Result is present OR (Unit OR Range is present).
        # Equivalently: Skip if Result is empty AND Unit is empty AND Range is empty.
        
        has_result = bool(result.strip())
        has_unit = bool(unit.strip())
        has_range = bool(normal_range.strip())
        
        # Core data check: Need at least matched key OR some data
        if not matched_key:
             if not has_result and not has_unit and not has_range:
                 continue

        measurements.append({
            "parameter": raw_param, 
            "result": result,
            "normal_range": normal_range,
            "unit": unit
        })
            
    if not measurements:
        print(f"[INFO] Table skipped: No mapped parameters found.")
        return []
        
    print(f"[INFO] Table processed: {len(measurements)} valid rows mapped.")
    return measurements

def extract_data(html_path, lookup, ref_keys, classifier=None):
    with open(html_path, 'r', encoding='utf-8') as f:
        soup = BeautifulSoup(f, 'html.parser')

    if classifier is None:
        classifier = TableClassifier(lookup, ref_keys)

    all_measurements = []
    
    tables = soup.find_all('table')
    print(f"[DEBUG] Found {len(tables)} tables in HTML.")
    
    for idx, table in enumerate(tables):
        print(f"[DEBUG] Processing table {idx + 1}/{len(tables)}...")
        data = process_table(table, classifier)
        if data:
            all_measurements.extend(data)
        else:
            print(f"[DEBUG] Table {idx + 1} returned no valid data.")
            
    if not all_measurements:
        print("[WARN] No data extracted from any table. Check OCR quality or admin filters.")
    else:
        print(f"[INFO] Total extracted: {len(all_measurements)} measurements.")
    
    return {
        "lab-test": all_measurements
    }

def save_outputs(result_obj, output_dir, base_filename):
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    # Save JSON
    json_path = os.path.join(output_dir, f"{base_filename}_extracted.json")
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(result_obj, f, indent=4, ensure_ascii=False)
    print(f"Saved JSON to: {json_path}")

    # Save Markdown
    md_path = os.path.join(output_dir, f"{base_filename}_extracted.md")
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write(f"# Extracted Lab Tests: {base_filename}\n\n")
        f.write("| Parameter | Result | Unit | Normal Range |\n")
        f.write("| --- | --- | --- | --- |\n")
        
        for m in result_obj.get("lab-test", []):
            f.write(f"| {m.get('parameter','')} | {m.get('result','')} | {m.get('unit','')} | {m.get('normal_range','')} |\n")
            
    print(f"Saved Markdown to: {md_path}")

# Load synonyms wrapper for external call compatibility
def load_synonyms(directory):
    return load_keys_from_context(directory)

if __name__ == "__main__":
    # Test Block
    pass

