"""
ETHOCENE FORENSIC HARVESTER (EFTA-Audit-v1)
-------------------------------------------
Project: Public Interest Archival & Anomaly Mapping
Entity: ethocene.org
License: GNU GPLv3
Purpose: Distributed retrieval of public legal records with 
         forensic mapping of accessibility gaps and decoys.
"""
import asyncio
import os
import sys
import csv
import subprocess
import urllib.request
import datetime
import shutil
from contextlib import suppress
from playwright.async_api import async_playwright

# --- DATASET REGISTRY ---
DATASETS = {
    1:  {"path": "DataSet%201",  "start": 1,        "end": 3158,    "type": "FBI 302s / PBPD Early Files"},
    2:  {"path": "DataSet%202",  "start": 3159,     "end": 3857,    "type": "Foundational Documents"},
    3:  {"path": "DataSet%203",  "start": 3858,     "end": 5586,    "type": "Legal Correspondence"},
    4:  {"path": "DataSet%204",  "start": 5705,     "end": 8320,    "type": "FBI Evidence Logs"},
    5:  {"path": "DataSet%205",  "start": 8409,     "end": 8528,    "type": "Administrative Records"},
    6:  {"path": "DataSet%206",  "start": 8529,     "end": 8998,    "type": "Procedural Filings"},
    7:  {"path": "DataSet%207",  "start": 9016,     "end": 9664,    "type": "Victim Impact Summaries"},
    8:  {"path": "DataSet%208",  "start": 9676,     "end": 39023,   "type": "SDNY Investigative Records"},
    9:  {"path": "DataSet%209",  "start": 39025,    "end": 1262781, "type": "High-Value Emails / Musk / Tisch"},
    10: {"path": "DataSet%2010", "start": 1262782,  "end": 2205654, "type": "Media Metadata (Photos/Video)"},
    11: {"path": "DataSet%2011", "start": 2205655,  "end": 2730264, "type": "Financial & Flight Records"},
    12: {"path": "DataSet%2012", "start": 2730265,  "end": 2731783, "type": "Late Production Supplemental"}
}

# --- CONFIGURATION ---
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
STATE_FILE = "/app/state.json"
DATA_DIR = "/app/data"
MIS_LOG = os.path.join(DATA_DIR, "miscategorized.csv")
REPO_STATUS_URL = "https://raw.githubusercontent.com/ethocene/efta-hoarder/main/status"
MIN_PDF_SIZE = 5120  # 5KB - Smaller is likely a gate or 404 page
MAX_STREAK = 5        # Consecutive TEMP_FAILs before sleeping
COOL_DOWN = 300       # 5 minutes in seconds
MAX_CONCURRENT_WORKERS = 5  # Start with 5, scale to 10 if your CPU/RAM stays low

# Arguments: [Target Dataset] [Total Segments] [My Segment Index]
TARGET_DS = int(sys.argv[1]) if len(sys.argv) > 1 else 11
TOTAL_SEGS = int(sys.argv[2]) if len(sys.argv) > 2 else 100 
MY_SEG_IDX = int(sys.argv[3]) if len(sys.argv) > 3 else 0


async def worker(worker_id, queue, browser, ds_id):
    """A persistent worker that pulls serials from the queue."""
    # Create a dedicated page (tab) for this worker
    page = await browser.new_page()
    
    while True:
        serial = await queue.get()
        if serial is None: # Exit signal
            break
            
        # Use our existing high-integrity download function
        result = await attempt_download(page, serial, ds_id)
        
        # Update your global stats/dashboard here based on result
        # (e.g., stats['secured'] += 1 if result == "SUCCESS")
        
        queue.task_done()
    
    await page.close()

async def harvest_concurrent(ds_id, start_serial, end_serial):
    queue = asyncio.Queue()
    
    # 1. Fill the queue with the range
    for s in range(start_serial, end_serial + 1):
        queue.put_nowait(s)
        
    # 2. Launch the browser
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        
        # 3. Start the workers
        tasks = []
        for i in range(MAX_CONCURRENT_WORKERS):
            task = asyncio.create_task(worker(i, queue, browser, ds_id))
            tasks.append(task)
            
        # 4. Wait for the queue to be empty
        await queue.join()
        
        # 5. Shut down workers
        for _ in range(MAX_CONCURRENT_WORKERS):
            queue.put_nowait(None)
        await asyncio.gather(*tasks)
        await browser.close()
        
def ensure_environment():
    """Ensure the data directory exists and is writable."""
    if not os.path.exists(DATA_DIR):
        print(f"[*] Creating missing directory: {DATA_DIR}")
        os.makedirs(DATA_DIR, exist_ok=True)
    
    # Test writability
    test_file = os.path.join(DATA_DIR, ".write_test")
    try:
        with open(test_file, "w") as f:
            f.write("test")
        os.remove(test_file)
    except Exception as e:
        print(f"[!] PERMISSION ERROR: Cannot write to {DATA_DIR}. Check Docker volume permissions.")
        exit(1)

def get_timestamp():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def log_misc(serial, error_type, reason):
    """Logs anomalies to a CSV for the 'Canyon' mapping."""
    misc_file = os.path.join(DATA_DIR, "miscategorized.csv")
    file_exists = os.path.isfile(misc_file)
    
    try:
        with open(misc_file, "a") as f:
            # Add header if it's a new file
            if not file_exists:
                f.write("timestamp,serial,error_type,reason\n")
            f.write(f"{get_timestamp()},{serial},{error_type},{reason}\n")
    except Exception as e:
        print(f"[!] Critical Error: Could not write to miscategorized.csv: {e}")

def log(msg):
    print(msg, flush=True)
    with open(os.path.join(DATA_DIR, "harvester.log"), "a") as f:
        f.write(msg + "\n")

def load_skip_list():
    skip_set = set()
    misc_file = os.path.join(DATA_DIR, "miscategorized.csv")
    if os.path.exists(misc_file):
        try:
            with open(misc_file, "r") as f:
                # Assuming format: serial,type,reason
                for line in f:
                    parts = line.split(',')
                    if parts[0].isdigit():
                        skip_set.add(int(parts[0]))
            log(f"[*] Loaded {len(skip_set)} known anomalies into skip-list.")
        except Exception as e:
            log(f"[!] Could not read skip-list: {e}")
    return skip_set

# --- COORDINATION LOGIC ---
async def is_segment_complete(ds_id, seg_idx):
    try:
        url = f"{REPO_STATUS_URL}/DS{ds_id}_SEG{seg_idx:03d}.done"
        req = urllib.request.Request(url, method='HEAD')
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status == 200
    except:
        return False

def log_miscategorized(serial, error_type, reason):
    misc_file = os.path.join(DATA_DIR, "miscategorized.csv")
    with open(misc_file, "a") as f:
        f.write(f"{serial},{error_type},{reason}\n")

# --- DOWNLOAD & FORENSICS ---
import asyncio
import shutil
import os

async def attempt_download(page, serial, ds_id=None, override_url=None):
    url = override_url if override_url else f"https://www.justice.gov/epstein/files/{DATASETS[ds_id]['path']}/EFTA{serial:08d}.pdf"
    filename = url.split('/')[-1]
    save_path = os.path.join(DATA_DIR, filename)
    temp_path = os.path.join("/tmp", filename)

    # 1. Start the managed Task
    download_task = asyncio.create_task(page.wait_for_event("download", timeout=30000))

    try:
        async with page.expect_response(url, timeout=15000) as resp_info:
            try:
                await page.goto(url, wait_until="commit")
            except Exception as e:
                if "Download is starting" not in str(e): 
                    raise e
        
        resp = await resp_info.value
        
        if resp.status != 200:
            # Cleanly cancel without raising an exception
            download_task.cancel()
            with suppress(asyncio.CancelledError):
                await download_task
            
            if resp.status == 404:
                log_misc(serial, "404", "Missing")
                return "PERM_FAIL"
            return "TEMP_FAIL"

        # 2. Await the download (Handle cancellation and network errors)
        try:
            download = await download_task
        except asyncio.CancelledError:
            return "TEMP_FAIL"
        
        # 3. Filesystem Operations (The "Special Handling" Zone)
        try:
            await download.save_as(temp_path)
            shutil.move(temp_path, save_path)
        except (FileNotFoundError, PermissionError) as e:
            log(f"[!] FILESYSTEM ERROR: Cannot write to {save_path}. Check Docker volume permissions.")
            return "TEMP_FAIL"

        # 4. Decoy Check
        size = os.path.getsize(save_path)
        if size < 5120:
            log_misc(serial, "DECOY", f"Size: {size}")
            if os.path.exists(save_path): os.remove(save_path)
            return "PERM_FAIL"

        return "SUCCESS"

    except Exception as e:
        # Final cleanup for any unexpected crash
        if not download_task.done():
            download_task.cancel()
            with suppress(asyncio.CancelledError):
                await download_task

        err_type = type(e).__name__
        # If the outer exception is a cancellation, just exit quietly
        if err_type == "CancelledError": return "TEMP_FAIL"

        log(f"[?] UNEXPECTED: {err_type} - {str(e).splitlines()[0]}")
        with open("forensic_errors.log", "a") as f:
            f.write(f"[{get_timestamp()}] {serial} | {err_type} | {e}\n")
            
        return "TEMP_FAIL"

# --- SENTINEL (Cloud Sync) ---
async def sentinel_sync():
    target = os.getenv("REMOTE_TARGET")
    if not target: return
    while True:
        try:
            subprocess.run(["rclone", "copy", DATA_DIR, target, "-q"], check=True)
            log("[*] Sentinel Sync Heartbeat: Successful.")
        except: pass
        await asyncio.sleep(600) # Sync every 10 mins

# --- MAIN ENGINE ---
async def harvest():
    if await is_segment_complete(TARGET_DS, MY_SEG_IDX):
        log(f"[!] Segment {MY_SEG_IDX} marked as COMPLETE on GitHub. Standing down.")
        return
    
    skip_list = load_skip_list()

    ds = DATASETS[TARGET_DS]
    RANGE_TOTAL = (ds["end"] - ds["start"])
    SEG_SIZE = RANGE_TOTAL // TOTAL_SEGS
    start = ds["start"] + (MY_SEG_IDX * SEG_SIZE)
    end = ds["start"] + ((MY_SEG_IDX + 1) * SEG_SIZE) if MY_SEG_IDX < TOTAL_SEGS - 1 else ds["end"]
    
    stats = {
        "secured": 0,
        "missing_404": 0,
        "decoys": 0,
        "retries": 0,
        "sleeps": 0
    }

    total_range = end - start + 1

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(storage_state=STATE_FILE, user_agent=UA)
        page = await context.new_page()

        log(f"[*] MISSION START | DS{TARGET_DS} | SEG {MY_SEG_IDX} | RANGE {start}-{end}")
        error_streak = 0
    
        for i in range(start, end + 1):
            # Skip logic
            if i in skip_list:
                continue
            if os.path.exists(os.path.join(DATA_DIR, f"EFTA{i:08d}.pdf")):
                stats["secured"] += 1 # Count existing as secured for progress
                continue

            # 2. Execution
            result = await attempt_download(page, i, TARGET_DS)

            # 3. Dashboard Logic
            if result == "SUCCESS":
                stats["secured"] += 1
                error_streak = 0
            elif result == "PERM_FAIL":
                # Distinguished between 404 and Decoy in attempt_download
                # We'll assume attempt_download handles the CSV logging
                stats["missing_404"] += 1 
                skip_list.add(i)
                error_streak = 0
            elif result == "TEMP_FAIL":
                stats["retries"] += 1
                error_streak += 1
                
                if error_streak >= MAX_STREAK:
                    stats["sleeps"] += 1
                    log(f"[!] CIRCUIT BREAKER: {error_streak} fails. Sleeping {COOL_DOWN}s...")
                    await asyncio.sleep(COOL_DOWN)
                    error_streak = 0

            # 4. Real-time Dashboard Update (Every 5 files)
            if (i - start) % 5 == 0 or i == end:
                progress = ((i - start + 1) / total_range) * 100
                print(f"\r" + " " * 80, end="\r") # Clear line
                print(f"📊 [{progress:6.1f}%] | Secured: {stats['secured']} | 404s: {stats['missing_404']} | Sleeps: {stats['sleeps']}", end="", flush=True)
            
        await browser.close()
    
    # Final Mission Summary
    print("\n" + "="*40)
    print(f" SEGMENT {MY_SEG_IDX} AUDIT COMPLETE")
    print(f" Secured:  {stats['secured']}")
    print(f" Missing:  {stats['missing_404']}")
    print(f" Retries:  {stats['retries']}")
    print(f" Sleeps:   {stats['sleeps']}")
    print("="*40)

    # Final Cloud Flush
    target = os.getenv("REMOTE_TARGET")
    if target:
        log("[*] Performing final cloud sync before exit...")
        subprocess.run(["rclone", "copy", DATA_DIR, target, "-q"])

async def fetch_single_url(url):
    """Wrapper for the manual URL override test."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(storage_state=STATE_FILE, user_agent=UA)
        page = await context.new_page()

        log(f"[*] MANUAL OVERRIDE TEST: {url}")
        success = await attempt_download(page, serial=0, override_url=url)
        
        if success:
            log("[#] VERDICT: Authentication and Download Logic are GREEN.")
        else:
            log("[#] VERDICT: Probe failed. Check state.json or site accessibility.")

        await browser.close()

async def main():
    ensure_environment()

    if not os.path.exists(MIS_LOG):
        with open(MIS_LOG, "w") as f:
            csv.writer(f).writerow(["serial", "dataset", "url", "type", "size"])
    
    # Run harvest and sentinel in parallel
    await asyncio.gather(harvest(), sentinel_sync())

if __name__ == "__main__":
    # Check if the user passed a direct URL instead of a Dataset ID
    if len(sys.argv) > 1 and sys.argv[1].startswith("http"):
        asyncio.run(fetch_single_url(sys.argv[1]))
    else:
        asyncio.run(main())