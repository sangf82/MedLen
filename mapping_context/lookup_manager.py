import pandas as pd
import os
import re
import pickle
import time

class WorkupLookup:
    def __init__(self, mapping_dir=None):
        if mapping_dir is None:
            self.mapping_dir = os.path.dirname(os.path.abspath(__file__))
        else:
            self.mapping_dir = mapping_dir
            
        self.workup_file = os.path.join(self.mapping_dir, "workup_list.csv")
        self.synonym_file = os.path.join(self.mapping_dir, "synonym_list.csv")
        self.cache_file = os.path.join(self.mapping_dir, "lookup_index_cache.pkl")
        
        # Try loading from cache first
        if self._load_from_cache():
            return
            
        # No valid cache, build from scratch
        self.workup_df = self.load_csv(self.workup_file)
        self.synonym_df = self.load_csv(self.synonym_file)
        self.lookup_index = {} 
        self.build_index()
        
        # Save to cache for next time
        self._save_to_cache()

    def _get_csv_mtime(self):
        """Get the max modification time of source CSV files."""
        mtime = 0
        for f in [self.workup_file, self.synonym_file]:
            if os.path.exists(f):
                mtime = max(mtime, os.path.getmtime(f))
        return mtime

    def _load_from_cache(self):
        """Load index from cache if valid. Returns True if loaded successfully."""
        if not os.path.exists(self.cache_file):
            return False
            
        try:
            cache_mtime = os.path.getmtime(self.cache_file)
            csv_mtime = self._get_csv_mtime()
            
            # Cache is stale if CSVs are newer
            if csv_mtime > cache_mtime:
                print("[INFO] Cache is stale, rebuilding index...")
                return False
                
            with open(self.cache_file, 'rb') as f:
                cached = pickle.load(f)
                
            self.lookup_index = cached['lookup_index']
            self.workup_df = cached['workup_df']
            self.synonym_df = cached.get('synonym_df', pd.DataFrame())
            
            print(f"[INFO] Loaded lookup index from cache ({len(self.lookup_index)} keys).")
            return True
            
        except Exception as e:
            print(f"[WARN] Cache load failed: {e}")
            return False

    def _save_to_cache(self):
        """Save index to cache file."""
        try:
            cached = {
                'lookup_index': self.lookup_index,
                'workup_df': self.workup_df,
                'synonym_df': self.synonym_df
            }
            with open(self.cache_file, 'wb') as f:
                pickle.dump(cached, f)
            print(f"[INFO] Saved lookup index to cache.")
        except Exception as e:
            print(f"[WARN] Cache save failed: {e}")

    def load_csv(self, filepath):
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"File not found: {filepath}")
        try:
            return pd.read_csv(filepath, encoding='utf-8-sig')
        except:
             return pd.read_csv(filepath, encoding='utf-8')

    def normalize_str(self, s):
        if pd.isna(s) or s == "":
            return ""
        return str(s).lower().strip()

    def build_index(self):
        """
        Constructs a mapping from various possible input names (synonyms, keys, official names)
        to the canonical Workup Item.
        """
        print("Building Workup Lookup Index...")
        
        # 1. Index Official Names from Workup List
        # Columns: Mẫu, NHÓM CHỈ ĐỊNH, TÊN CHỈ ĐỊNH, TÊN KỸ THUẬT, DẠNG
        for idx, row in self.workup_df.iterrows():
            item_data = row.to_dict()
            
            # Use 'TÊN KỸ THUẬT' (Technical Name) as a primary key if available
            tech_name = self.normalize_str(row.get('TÊN KỸ THUẬT'))
            if tech_name:
                self.add_to_index(tech_name, item_data)
            
            # Use 'TÊN CHỈ ĐỊNH' (Indication Name)
            ind_name = self.normalize_str(row.get('TÊN CHỈ ĐỊNH'))
            if ind_name:
                 self.add_to_index(ind_name, item_data)

        # 2. Index Synonyms
        # We need to link Synonym Row -> Workup Row.
        # Strategy:
        #   Iterate Synonym Rows.
        #   Find which Workup Row they correspond to.
        #   Add all Synonyms from that row to the index pointing to the Workup Row.
        
        mapped_count = 0
        unmapped_count = 0

        for idx, row in self.synonym_df.iterrows():
            # Find the matching Official Workup Item using all available columns
            matched_item = self.find_matching_workup_item_from_row(row)
            
            if matched_item:
                mapped_count += 1
                # add all columns in this synonym row as potential lookups for this matched item
                for col in row.index:
                    val = self.normalize_str(row[col])
                    if val and val not in ['nan']:
                        self.add_to_index(val, matched_item)
            else:
                unmapped_count += 1
                # If we verify that the synonym doesn't exist in the workup list, 
                # we might just want to store the synonym row itself or log it.
                # For now, we only index things we can link to the official list.
                pass
        
        print(f"Index built. Mapped {mapped_count} synonym rows. Unmapped {unmapped_count} synonym rows.")
        print(f"Total unique lookup keys: {len(self.lookup_index)}")

    def find_matching_workup_item(self, key, vn_syn1):
        """
        Heuristic to find which Workup Item corresponds to a Synonym Row.
        Updated to search ALL synonym columns against the Workup list.
        """
        # We need the full row, but this method signature only takes key/vn_syn1.
        # Ideally, we should pass the whole row or extraction logic should happen in build_index.
        # But to keep changes local, we will accept that we need to change how this is called or 
        # accept that we iterate strictly on the arguments provided? 
        # No, let's fix the call site in build_index to pass the whole row or specific list of terms.
        pass # Placeholder, see full replacement below which replaces the callsite AND the method.

    def find_matching_workup_item_from_row(self, synonym_row):
        """
        Heuristic to find which Workup Item corresponds to a Synonym Row.
        Searches all terms in the synonym row against the Workup List.
        """
        # Collect all potential search terms from the synonym row
        search_terms = set()
        for col in synonym_row.index:
            val = str(synonym_row[col]).strip()
            if val and val.lower() != 'nan':
                 search_terms.add(val)
                 # Add cleaned version (remove parenthesized content)
                 val_clean = re.sub(r'\s*\(.*?\)', '', val).strip()
                 if val_clean:
                     search_terms.add(val_clean)
        
        # Sort terms by length (descending) to match specific/long terms first? 
        # Or just try all.
        # Matching "PT" (length 2) is dangerous if it matches inside "APT". 
        # So we stick to boundary checks for short terms.

        for term in sorted(list(search_terms), key=len, reverse=True):
            term_norm = self.normalize_str(term)
            if not term_norm: continue
            
            # Escape for regex
            term_esc = re.escape(term)
            
            for idx, row in self.workup_df.iterrows():
                tech_name = str(row.get('TÊN KỸ THUẬT', ''))
                tech_name_norm = self.normalize_str(tech_name)
                
                # Check 1: Exact containment of the normalized string
                # This works for "bạch cầu" in "số lượng bạch cầu"
                if term_norm in tech_name_norm:
                    # Safety check for short terms
                    if len(term_norm) < 4:
                        # Regex boundary check on the original case-insensitive text
                        # or just check if it is surrounded by non-alphanumeric chars
                        # e.g. "PT" in "PT: Prothrombin Time" -> OK
                        # e.g. "PT" in "APTT" -> BAD
                        # Note: we use tech_name (original case) for regex
                        if re.search(rf'\b{term_esc}\b', tech_name, re.IGNORECASE):
                             return row.to_dict()
                    else:
                        return row.to_dict()
                        
        return None

    def add_to_index(self, key, item_data):
        self.lookup_index[key] = item_data

    def search(self, query):
        """
        Search for an item. Returns the official Workup Item dict or None.
        """
        q = self.normalize_str(query)
        return self.lookup_index.get(q)

# Example Usage Block (for testing)
if __name__ == "__main__":
    lookup = WorkupLookup()
    
    # Test cases
    test_queries = [
        "WBC",
        "White Blood Cell", 
        "Bạch cầu",
        "Số lượng bạch cầu (WBC)",
        "Glucose",
        "Đường huyết",
        "PT",
        "INR",
        "Non-existent-test"
    ]
    
    print("\n--- Testing Lookups ---")
    for q in test_queries:
        res = lookup.search(q)
        if res:
            print(f"Query: '{q}' -> Found: {res.get('TÊN KỸ THUẬT')} | Group: {res.get('NHÓM CHỈ ĐỊNH')}")
        else:
            print(f"Query: '{q}' -> Not Found")
