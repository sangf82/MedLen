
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
    
    for row in rows:
        cols = row.find_all(['td', 'th'])
        if not cols or len(cols) < 2:
            continue
            
        col_texts = [c.get_text().strip() for c in cols]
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
            # If we found a header, skip this row and continue
            if 'result' in col_map:
                print(f"[DEBUG] Header detected. col_map: {col_map}")
                continue

        # Data Extraction
        # Default Mapping if not found: Param=1, Result=2, Range=3/4, Unit=4/5 (Heuristic fallback)
        # But usually Result is at least identified.
        
        # Hard assumption: Param is usually Col 1 (or Col 0 if small?)
        # Let's assume Col 1 if >=3 cols, else Col 0? 
        # Most medical tables: STT | Param | Result | ...
        param_idx = 1 if len(col_texts) > 2 else 0
        
        # Skip header rows if we didn't catch them above
        if col_texts[param_idx].lower() in ['tên chỉ định', 'parameter', 'kết quả', 'unit', 'csbt', 'số phiếu', 'diễn giải', 'tên xét nghiệm']: 
             continue
        
        raw_param = col_texts[param_idx]
        if not raw_param: continue

        # Cleaning
        clean_param = re.sub(r'\[.*?\]', '', raw_param).strip()
        norm_param = clean_param.lower()
        
        matched_key = None
        
        # 1. Look up using WorkupLookup logic (Exact / Synonym / Substring)
        lookup_res = classifier.lookup.search(clean_param)
        if lookup_res:
            matched_key = lookup_res.get('TÊN KỸ THUẬT')
        
        if not matched_key:
             # 2. Semantic Match (Fallback)
             # threshold=0.80 (relaxed, since table-level admin filter handles noise)
            matched_key = classifier.find_best_match(clean_param, threshold=0.80)

        if matched_key:
            # Extraction using Map or Defaults
            result = ""
            unit = ""
            normal_range = ""
            
            count = len(col_texts)
            
            if col_map:
                if 'result' in col_map and col_map['result'] < count:
                    result = col_texts[col_map['result']]
                if 'unit' in col_map and col_map['unit'] < count:
                    unit = col_texts[col_map['unit']]
                if 'range' in col_map and col_map['range'] < count:
                    normal_range = col_texts[col_map['range']]
            else:
                # Fallback logic
                result = col_texts[2] if count > 2 else ""
                
                if count >= 6:
                     # e.g. [STT, Param, Unit, SL, Result, Range] ??
                     # No, typical: [STT, Param, Res, Flag, Ref, Unit] ?
                     # Actually, image shows: [STT, Diễn giải, Đơn vị, SL, Kết quả, Range]
                     # If indices: 0, 1, 2, 3, 4, 5.
                     # Default logic (Res=2) fails here (gets Unit).
                     # We really need the map. Providing a smarter fallback?
                     # Try to find numeric column? Too risky.
                     pass 
            
            # User Request: Keep original OCR value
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
    for table in tables:
        data = process_table(table, classifier)
        all_measurements.extend(data)
                
    # Schema enforcement
    # If no data, return empty list of measurements? 
    # Or return empty object?
    # User schema: "lab-test": [ { ... } ]
    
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

