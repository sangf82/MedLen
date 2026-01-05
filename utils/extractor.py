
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

load_dotenv()

def load_synonyms(directory):
    """
    Loads synonyms from all *SYNONYM*.csv files in the directory.
    Returns a dictionary mapping normalized synonym strings to the canonical Key.
    Also returns a list of (synonym, key) tuples for substring matching, sorted by length.
    """
    syn_map = {}
    syn_list = []
    
    # helper for normalization
    def normalize(s):
        return s.lower().strip()

    pattern = os.path.join(directory, "*SYNONYM*.csv")
    files = glob.glob(pattern)
    
    for fpath in files:
        try:
            with open(fpath, encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    key = row.get('KEY', '').strip()
                    if not key:
                        continue
                    
                    # Add key itself
                    norm_key = normalize(key)
                    syn_map[norm_key] = key
                    syn_list.append((norm_key, key))
                    
                    # Add synonyms
                    for col in row:
                        if 'SYNONYM' in col and row[col]:
                            syn = row[col].strip()
                            if syn:
                                norm_syn = normalize(syn)
                                syn_map[norm_syn] = key
                                syn_list.append((norm_syn, key))
        except Exception as e:
            print(f"Error reading {fpath}: {e}")

    # Sort syn_list by length descending to match longest synonyms first
    syn_list.sort(key=lambda x: len(x[0]), reverse=True)
    
    return syn_map, syn_list

class TableClassifier:
    class RefNotComputed(Exception):
        pass

    def __init__(self, syn_map):
        self.id = uuid.uuid4().hex[:6]
        print(f"[DEBUG] TableClassifier Init [{self.id}]")
        self.api_key = os.getenv("GEMINI_API_KEY")
        self.client = None
        if self.api_key:
            try:
                self.client = genai.Client(api_key=self.api_key)
            except Exception as e:
                print(f"[WARN] Failed to init Gemini Client: {e}")

        unique_keys = list(set(syn_map.values()))
        self.reference_texts = unique_keys[:50] if len(unique_keys) > 50 else unique_keys
        self.reference_embeddings = None
        
        if self.client and self.reference_texts:
            try:
                self._compute_ref_embeddings()
            except Exception as e:
                print(f"[WARN] Failed to compute reference embeddings [{self.id}]: {e}")

    @retry(
        wait=wait_exponential(multiplier=2, min=4, max=60),
        stop=stop_after_attempt(5),
        retry=retry_if_exception_type(Exception) # Catch all for simplicity, ideally just 429
    )
    def _compute_ref_embeddings(self):
        print(f"[INFO] Computing embeddings for {len(self.reference_texts)} reference parameters (Instance {self.id})...")
        try:
            resp = self.client.models.embed_content(
                model="gemini-embedding-001",
                contents=self.reference_texts,
                config=types.EmbedContentConfig(task_type="SEMANTIC_SIMILARITY")
            )
            self.reference_embeddings = np.array([e.values for e in resp.embeddings])
        except Exception as e:
            if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                print(f"[RATE LIMIT] Gemini quota exceeded. Retrying...")
                raise e
            raise e

    @retry(
        wait=wait_exponential(multiplier=2, min=4, max=60),
        stop=stop_after_attempt(3)
    )
    def get_embeddings(self, texts):
        if not self.client or not texts:
            return None
        try:
            resp = self.client.models.embed_content(
                model="gemini-embedding-001",
                contents=texts,
                config=types.EmbedContentConfig(task_type="SEMANTIC_SIMILARITY")
            )
            return np.array([e.values for e in resp.embeddings])
        except Exception as e:
            if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                 print(f"[RATE LIMIT] Embedding query throttled. Retrying...")
                 raise e
            print(f"[ERR] Embedding failed: {e}")
            return None

    def is_valid_table(self, candidate_params, exact_matches_count):
        # Hybrid Logic
        total = len(candidate_params)
        if total == 0:
            return False

        # 1. Exact Match Threshold
        # If > 30% are exact matches, it's likely a valid table
        if (exact_matches_count / total) > 0.3:
            return True
            
        # 2. Semantic Check (Only if exact match failed)
        if not self.client or self.reference_embeddings is None:
            # Fallback if no AI available: strict exact match required?
            # Or assume if > 1 match it is okay?
            return exact_matches_count > 0

        # Get embeddings for candidates
        cand_embeds = self.get_embeddings(candidate_params)
        if cand_embeds is None:
            return exact_matches_count > 0
            
        # Compute Similarity Matrix: [n_cand, n_ref]
        sim_matrix = cosine_similarity(cand_embeds, self.reference_embeddings)
        
        # For each candidate, find best match in reference
        max_sims = np.max(sim_matrix, axis=1)
        
        # Count how many candidates have a "Good" similarity (>0.75)
        semantic_matches = np.sum(max_sims > 0.75)
        
        # Combined Score
        # We consider a table valid if a significant portion looks medical
        score = semantic_matches / total
        
        return score > 0.3 # 30% valid medical terms

def process_table(table_element, syn_map, syn_list, classifier=None):
    measurements = []
    rows = table_element.find_all('tr')
    
    candidate_params = []
    exact_matches = 0
    
    # First Pass: Collect texts and check exact matches
    rows_data = [] # Store tuple (row, param_text, norm_param)
    
    for row in rows:
        cols = row.find_all(['td', 'th'])
        if not cols or len(cols) < 3:
            continue
            
        col_texts = [c.get_text().strip() for c in cols]
        
        # Skip Headers
        if col_texts[1].lower() in ['tên chỉ định', 'parameter', '#eos']: 
             continue
        
        raw_param = col_texts[1]
        if not raw_param:
            continue
            
        clean_param = re.sub(r'\[.*?\]', '', raw_param).strip()
        norm_param = clean_param.lower()
        
        candidate_params.append(clean_param) # Use clean casing for embedding
        
        is_exact = False
        if norm_param in syn_map:
            exact_matches += 1
            is_exact = True
        else:
             # Check substring list
            for syn, key in syn_list:
                pattern = r'(?:^|[\s\[\]\(\)\-\.,;:/])' + re.escape(syn) + r'(?:$|[\s\[\]\(\)\-\.,;:/])'
                if re.search(pattern, norm_param):
                    exact_matches += 1
                    is_exact = True
                    break
        
        rows_data.append({
            "cols": col_texts,
            "raw_param": raw_param,
            "norm_param": norm_param,
            "is_exact": is_exact
        })

    # Validate Table
    if classifier:
        if not classifier.is_valid_table(candidate_params, exact_matches):
            return [] # Rejected
    elif exact_matches == 0 and len(candidate_params) > 0:
         return [] # Default reject if no matches and no classifier
    
    # Second Pass: Extraction
    for data in rows_data:
        col_texts = data['cols']
        raw_param = data['raw_param']
        norm_param = data['norm_param']
        
        mapped_key = raw_param
        
        # Re-resolve key (optimization: could store in Pass 1)
        if norm_param in syn_map:
            mapped_key = syn_map[norm_param]
        else:
            for syn, key in syn_list:
                pattern = r'(?:^|[\s\[\]\(\)\-\.,;:/])' + re.escape(syn) + r'(?:$|[\s\[\]\(\)\-\.,;:/])'
                if re.search(pattern, norm_param):
                    mapped_key = key
                    break
                    
        # Extract Results
        count = len(col_texts)
        if count >= 6:
            result = col_texts[2]
            normal_range = col_texts[4]
            unit = col_texts[5]
        elif count >= 3:
            result = col_texts[2]
            normal_range = col_texts[4] if count > 4 else ""
            unit = col_texts[5] if count > 5 else ""

        if not result:
            continue
            
        measurements.append({
            "parameter": mapped_key,
            "result": result,
            "normal_range": normal_range,
            "unit": unit
        })
        
    return measurements

def extract_data(html_path, syn_map, syn_list, classifier=None):
    with open(html_path, 'r', encoding='utf-8') as f:
        soup = BeautifulSoup(f, 'html.parser')

    # Init Classifier if not provided
    if classifier is None:
        print("[DEBUG] extract_data: Creating NEW Classifier")
        classifier = TableClassifier(syn_map)
    else:
        pass
        # print(f"[DEBUG] extract_data: Using provided Classifier {getattr(classifier, 'id', 'unknown')}")

    results = []
    current_name = "General"
    
    elements = soup.find_all(['table', 'p'])
    
    for element in elements:
        if element.name == 'p':
            text = element.get_text().strip()
            if text.startswith('*'):
                match = re.search(r'\*\s*([^(:]+)', text)
                if match:
                    current_name = match.group(1).strip()
                else:
                    current_name = text.strip('* ').strip()
        elif element.name == 'table':
            measurements = process_table(element, syn_map, syn_list, classifier)
            if measurements:
                report = {
                    "test_info": {
                        "name": current_name,
                        "type": "Analysis"
                    },
                    "measurements": measurements
                }
                results.append(report)
                
    return results

def sanitize_filename(name):
    return re.sub(r'[\\/*?:"<>|]', '_', name)

def save_outputs(results, output_dir, base_filename):
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    for i, data in enumerate(results):
        # Create unique filename based on test name or index
        test_name = data['test_info']['name']
        safe_name = sanitize_filename(test_name)
        
        # If multiple tables have same name, maybe append index?
        # But 'i' helps uniqueness anyway if we include it or use it as fallback.
        # Let's use Base + SafeName. Check for collision is better but valid names usually differ.
        if not safe_name or safe_name == "Combined Report":
             suffix = f"_{i+1}"
        else:
             # Add index effectively to ensure uniqueness if headers are identical
             suffix = f"_{i+1}_{safe_name}"
             
        filename_base = f"{base_filename}{suffix}"

        # Save JSON
        json_path = os.path.join(output_dir, f"{filename_base}.json")
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
        print(f"Saved JSON to: {json_path}")

        # Save Markdown
        md_path = os.path.join(output_dir, f"{filename_base}.md")
        with open(md_path, 'w', encoding='utf-8') as f:
            f.write(f"# Test Report: {data['test_info']['name']}\n\n")
            f.write(f"Type: {data['test_info']['type']}\n\n")
            f.write("| Parameter | Result | Unit | Normal Range |\n")
            f.write("| --- | --- | --- | --- |\n")
            
            for m in data['measurements']:
                param = m.get('parameter', '')
                res = m.get('result', '')
                unit = m.get('unit', '')
                norm = m.get('normal_range', '')
                f.write(f"| {param} | {res} | {unit} | {norm} |\n")
                
        print(f"Saved Markdown to: {md_path}")

if __name__ == "__main__":
    import argparse
    import sys
    
    parser = argparse.ArgumentParser(description="Extract table data from HTML to JSON/Markdown.")
    parser.add_argument("html_file", nargs='?', help="Path to the HTML input file")
    parser.add_argument("--output_dir", help="Directory to save output files")
    
    args = parser.parse_args()

    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(base_dir)
    mapping_dir = os.path.join(project_root, 'mapping_context')
    
    # Default file from prompt if not provided
    if args.html_file:
        html_file = args.html_file
    else:
        html_file = os.path.join(project_root, 'database', 'mid_ocr', '20251018_212056.html')
    
    # Default output dir
    if args.output_dir:
        output_dir = args.output_dir
    else:
        output_dir = os.path.join(project_root, 'database', 'output')

    syn_map, syn_list = load_synonyms(mapping_dir)
    results = extract_data(html_file, syn_map, syn_list)
    
    # always print to stdout for piping if needed (print first result or summary?)
    if results:
         print(json.dumps(results, indent=4, ensure_ascii=False))
    else:
         print("[]")

    # Save to files
    base_name = os.path.splitext(os.path.basename(html_file))[0]
    save_outputs(results, output_dir, base_name)
