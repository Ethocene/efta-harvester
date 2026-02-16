import pandas as pd
import glob
import os

def generate_heatmap(input_folder="dropbox_logs", output_file="MASTER_HEATMAP.csv"):
    # 1. Grab every CSV pushed by volunteers
    all_files = glob.glob(os.path.join(input_folder, "*.csv"))
    
    if not all_files:
        print("No forensic logs found in dropbox_logs/")
        return

    # 2. Combine and drop duplicates (if two people found the same 403)
    li = [pd.read_csv(f, index_col=None, header=0) for f in all_files]
    df = pd.concat(li, axis=0, ignore_index=True)
    
    # 3. Count occurrences (Strength of Evidence)
    # If 10 people saw a 403 at serial X, it's more 'certain' than 1 person.
    heatmap = df.groupby(['serial', 'type']).size().reset_index(name='reports')
    heatmap = heatmap.sort_values(by='serial')

    heatmap.to_csv(output_file, index=False)
    print(f"✅ Master Heatmap generated with {len(heatmap)} unique anomalies.")

if __name__ == "__main__":
    generate_heatmap()