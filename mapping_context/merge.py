import pandas as pd
import glob
import os

def merge_workup_files():
    # Define the directory where the script is located
    current_dir = os.path.dirname(os.path.abspath(__file__))
    
    # Define the file pattern
    file_pattern = os.path.join(current_dir, "MEDMATE_WORK UP LIST_17122025*.csv")
    
    # Get all matching files
    files = glob.glob(file_pattern)
    
    if not files:
        print("No workup files found matching the pattern.")
        return

    # Define the required columns
    required_columns = ['Mẫu', 'NHÓM CHỈ ĐỊNH', 'TÊN CHỈ ĐỊNH', 'TÊN KỸ THUẬT', 'DẠNG']
    
    merged_data = []
    
    for file in files:
        print(f"Processing workup file: {os.path.basename(file)}")
        try:
            # Read the CSV file. using utf-8-sig covering both utf-8 and utf-8 with BOM
            df = pd.read_csv(file, encoding='utf-8-sig') 
            
            # Clean column names just in case (strip whitespace)
            df.columns = df.columns.str.strip()

            # Normalize 'MẪU' to 'Mẫu' to match requested schema
            if 'MẪU' in df.columns:
                df.rename(columns={'MẪU': 'Mẫu'}, inplace=True)
            
            # Check for missing 'DẠNG' column and auto-fill with 'FREE'
            if 'DẠNG' not in df.columns:
                print(f"File {os.path.basename(file)} missing 'DẠNG' column. Auto-filling with 'FREE'.")
                df['DẠNG'] = 'FREE'
            
            if all(col in df.columns for col in required_columns):
                # Select only the required columns
                df_subset = df[required_columns]
                merged_data.append(df_subset)
            else:
                missing_cols = [col for col in required_columns if col not in df.columns]
                print(f"Skipping {os.path.basename(file)}: Missing columns {missing_cols}")
                
        except Exception as e:
            # Try plain utf-8 if utf-8-sig fails
            try:
                df = pd.read_csv(file, encoding='utf-8')
                df.columns = df.columns.str.strip()
                
                 # Normalize 'MẪU' to 'Mẫu' 
                if 'MẪU' in df.columns:
                    df.rename(columns={'MẪU': 'Mẫu'}, inplace=True)

                if 'DẠNG' not in df.columns:
                     df['DẠNG'] = 'FREE'

                if all(col in df.columns for col in required_columns):
                    df_subset = df[required_columns]
                    merged_data.append(df_subset)
                else:
                    missing_cols = [col for col in required_columns if col not in df.columns]
                    print(f"Skipping {os.path.basename(file)}: Missing columns {missing_cols}")
            except Exception as e2:
                print(f"Error processing {os.path.basename(file)}: {e}")
    
    if merged_data:
        # Concatenate all dataframes
        result_df = pd.concat(merged_data, ignore_index=True)
        
        # Define output path
        output_file = os.path.join(current_dir, "workup_list.csv")
        
        # Write to CSV
        result_df.to_csv(output_file, index=False, encoding='utf-8-sig')
        print(f"Successfully merged {len(merged_data)} workup files into {output_file}")
        print(f"Total rows: {len(result_df)}")
    else:
        print("No valid workup data found to merge.")

def merge_synonym_files():
    current_dir = os.path.dirname(os.path.abspath(__file__))
    file_pattern = os.path.join(current_dir, "MEDMATE WORK UP SYNONYM - *.csv")
    files = glob.glob(file_pattern, recursive=False)
    
    if not files:
        print("No synonym files found matching the pattern.")
        return

    # Based on inspected file: KEY,SYNONYM 1,SYNONYM 2,VN SYNONYM 1,VN SYNONYM 2
    # We will aim to keep all columns, as header structure seems consistent across synonym files (implied)
    
    merged_data = []
    
    for file in files:
        print(f"Processing synonym file: {os.path.basename(file)}")
        try:
             df = pd.read_csv(file, encoding='utf-8-sig')
             df.columns = df.columns.str.strip()
             merged_data.append(df)
        except Exception as e:
            try:
                df = pd.read_csv(file, encoding='utf-8')
                df.columns = df.columns.str.strip()
                merged_data.append(df)
            except Exception as e2:
                print(f"Error processing {os.path.basename(file)}: {e}")

    if merged_data:
        # For synonyms, we just concat everything. We assume headers are consistent.
        # If headers mismatch slightly, concat will introduce NaNs which is acceptable for synonyms.
        result_df = pd.concat(merged_data, ignore_index=True)
        
        output_file = os.path.join(current_dir, "synonym_list.csv")
        result_df.to_csv(output_file, index=False, encoding='utf-8-sig')
        print(f"Successfully merged {len(merged_data)} synonym files into {output_file}")
        print(f"Total rows: {len(result_df)}")
    else:
        print("No valid synonym data found to merge.")

if __name__ == "__main__":
    print("--- Merging Workup Lists ---")
    merge_workup_files()
    print("\n--- Merging Synonym Lists ---")
    merge_synonym_files()
