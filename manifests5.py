import requests
from bs4 import BeautifulSoup
import re
import time
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# --- CONFIG ---
WAYBACK_LINKS = [
    20260130163023, 20260130184237, 20260130195240, 20260131024016,
    20260131030917, 20260131070002, 20260131163244, 20260131170043,
    20260201210500, 20260203063656, 20260204015228, 20260204023152,
    20260208182635, 20260208200220, 20260210033431, 20260210172318
]

MAX_WORKERS = 4 
SERIAL_PATTERN = re.compile(r'EFTA\d{8}')

def identify_blank_type(response, soup):
    html_raw = response.text
    text_clean = soup.get_text().lower()
    
    if "function reauth()" in html_raw:
        return "OBSTRUCT_JS_CHALLENGE"
    
    bot_markers = ["not a robot", "unusual traffic", "captcha", "enable cookies"]
    if any(m in text_clean for m in bot_markers):
        return "OBSTRUCT_BOT_WALL"
        
    if response.status_code == 401: return "GATE_401"
    if response.status_code == 403: return "GATE_403"
    
    if "justice.gov" in html_raw:
        content = soup.find(class_="view-content") or soup.find("table")
        if not content: return "HOLLOW_NO_TABLE"
        if not content.find("tr") and not content.find("a"): return "HOLLOW_EMPTY"
        
    if "Wayback Machine has not archived" in text_clean:
        return "ARCHIVE_MISSING"
        
    return "UNKNOWN_BLANK"

def create_safe_session():
    session = requests.Session()
    retries = Retry(total=5, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
    session.mount("https://", HTTPAdapter(max_retries=retries))
    session.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"})
    return session

def scrape_task(ts, ds_id):
    dir_path = os.path.join("manifests", str(ts))
    os.makedirs(dir_path, exist_ok=True)
    # Manifest is now effectively a CSV table of serial metadata
    manifest_file = os.path.join(dir_path, f"ds_{ds_id}.csv")

    session = create_safe_session()
    base_url = f"https://web.archive.org/web/{ts}/https://www.justice.gov/epstein/doj-disclosures/data-set-{ds_id}-files"
    
    # Write header if file is new
    if not os.path.exists(manifest_file):
        with open(manifest_file, "w") as f:
            f.write("serial_id,url,dataset_id,page_num\n")
    
    all_serials = set()
    page = 0
    consecutive_empty = 0
    
    while True:
        url = f"{base_url}?page={page}"
        try:
            time.sleep(random.uniform(1.5, 3.0))
            resp = session.get(url, timeout=30)
            
            if resp.status_code == 404: 
                print(f"{ts},{ds_id},{page},0,HTTP_404", flush=True)
                break
            
            soup = BeautifulSoup(resp.text, 'html.parser')
            text = soup.get_text()
            
            if "Wayback Machine has not archived" in text: 
                print(f"{ts},{ds_id},{page},0,ARCHIVE_MISSING", flush=True)
                break
            
            found = set(SERIAL_PATTERN.findall(text))
            
            if not found:
                sig = identify_blank_type(resp, soup)
                # Output to console for teed CSV
                print(f"{ts},{ds_id},{page},0,{sig}", flush=True)
                consecutive_empty += 1
            else:
                consecutive_empty = 0
                new_serials = found - all_serials
                all_serials.update(new_serials)
                
                # Append serial metadata to the manifest CSV
                with open(manifest_file, "a", buffering=1) as f:
                    for s in sorted(new_serials):
                        # Format: serial, source_url, ds_id, page
                        f.write(f"{s},{url},{ds_id},{page}\n")
                
                # Output status to console for teed CSV
                print(f"{ts},{ds_id},{page},{len(found)},OK", flush=True)

            page += 1
            if consecutive_empty > 20: break 
            
        except Exception as e:
            print(f"{ts},{ds_id},{page},0,ERROR_NET", flush=True)
            break
    return True

if __name__ == "__main__":
    # Header for the console-redirected CSV (The Audit Log)
    print("Timestamp,Dataset_ID,Page,Serial_Count,Status", flush=True)
    
    tasks = [(ts, ds_id) for ts in WAYBACK_LINKS for ds_id in range(1, 13)]

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {executor.submit(scrape_task, t[0], t[1]): t for t in tasks}
        for future in as_completed(futures):
            pass