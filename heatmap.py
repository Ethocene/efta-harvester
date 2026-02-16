import pandas as pd
import os
import glob

def generate_heatmap(input_folder, output_csv):
    # 1. Gather all CSVs from volunteers
    all_files = glob.glob(os.path.join(input_folder, "*.csv"))
    if not all_files:
        print("No CSV files found in input folder.")
        return

    # 2. Merge all data
    df_list = [pd.read_csv(f) for f in all_files]
    master_df = pd.concat(df_list).drop_duplicates()

    # 3. Group by serial range (e.g., bins of 100 files) to see clusters
    # This helps identify if the DOJ is blocking specific "folders" of data
    master_df['range_bin'] = (master_df['serial'] // 100) * 100
    
    heatmap = master_df.groupby('range_bin').agg({
        'serial': 'count',
        'type': lambda x: (x == '403_FORBIDDEN').sum()
    }).rename(columns={'serial': 'total_anomalies', 'type': 'forbidden_count'})

    # 4. Sort by the most "suppressed" areas
    heatmap = heatmap.sort_values(by='total_anomalies', ascending=False)

    # 5. Save the Heatmap
    heatmap.to_csv(output_csv)
    print(f"[*] Master Heatmap generated: {output_csv}")
    print("[*] Top 5 'Hot Zones' for investigation:")
    print(heatmap.head(5))

if __name__ == "__main__":
    # Create an 'incoming' folder for volunteer data
    if not os.path.exists("incoming"): os.makedirs("incoming")
    generate_heatmap("incoming", "EFTA_SUPPRESSION_MAP.csv")