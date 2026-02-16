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
import random
import subprocess
import urllib.request
from playwright.async_api import async_playwright

# --- DATASET REGISTRY ---
DATASETS = {
    "10": {"start": 1262782, "end": 2205654, "path": "DataSet%2010"},
    "11": {"start": 2205655, "end": 2730264, "path": "DataSet%2011"},
}

# --- CONFIGURATION ---
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
STATE_FILE = "/app/state.json"
DATA_DIR = "/app/data"
MIS_LOG = os.path.join(DATA_DIR, "miscategorized.csv")
REPO_STATUS_URL = "https://raw.githubusercontent.com/your-username/efta-hoarder/main/status"
MIN_PDF_SIZE = 5120  # 5KB - Smaller is likely a gate or 404 page

# Arguments: [Target Dataset] [Total Segments] [My Segment Index]
TARGET_DS = sys.argv[1] if len(sys.argv) > 1 else "11"
TOTAL_SEGS = int(sys.argv[2]) if len(sys.argv) > 2 else 100 
MY_SEG_IDX = int(sys.argv[3]) if len(sys.argv) > 3 else 0

def log(msg):
    print(msg, flush=True)
    with open(os.path.join(DATA_DIR, "harvester.log"), "a") as f:
        f.write(msg + "\n")

# --- COORDINATION LOGIC ---
async def is_segment_complete(ds_id, seg_idx):
    try:
        url = f"{REPO_STATUS_URL}/DS{ds_id}_SEG{seg_idx:03d}.done"
        req = urllib.request.Request(url, method='HEAD')
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status == 200
    except:
        return False

# --- DOWNLOAD & FORENSICS ---
async def attempt_download(page, serial, ds_id=None, override_url=None):
    url = override_url if override_url else f"https://www.justice.gov/epstein/files/{DATASETS[ds_id]['path']}/EFTA{serial:08d}.pdf"
    filename = url.split('/')[-1]
    save_path = os.path.join(DATA_DIR, filename)

    # 1. Start the listener
    download_task = page.wait_for_event("download", timeout=60000)

    try:
        log(f"[*] Triggering stream for {filename}...")
        # 2. This will likely throw "Download is starting" immediately
        await page.goto(url, wait_until="commit") 
    except Exception as e:
        if "Download is starting" in str(e):
            log("[+] Server initiated stream...")
        else:
            log(f"[X] Navigation Error: {e}")
            # If it's a real error, we should cancel the download task to avoid the warning
            download_task.cancel()
            return False

    # 3. WE MUST AWAIT THIS NO MATTER WHAT
    try:
        download = await download_task
        await download.save_as(save_path)
        
        size = os.path.getsize(save_path)
        if size < MIN_PDF_SIZE:
            log(f"[!] DECOY: {filename} is only {size} bytes.")
            return False
            
        log(f"[+] SECURED: {filename} ({size // 1024} KB)")
        return True
    except Exception as e:
        log(f"[X] Download Task Failed: {e}")
        return False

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

    ds = DATASETS[TARGET_DS]
    RANGE_TOTAL = (ds["end"] - ds["start"])
    SEG_SIZE = RANGE_TOTAL // TOTAL_SEGS
    start = ds["start"] + (MY_SEG_IDX * SEG_SIZE)
    end = ds["start"] + ((MY_SEG_IDX + 1) * SEG_SIZE) if MY_SEG_IDX < TOTAL_SEGS - 1 else ds["end"]
    
    total_to_download = end - start + 1
    completed = 0

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(storage_state=STATE_FILE, user_agent=UA)
        page = await context.new_page()

        log(f"[*] MISSION START | DS{TARGET_DS} | SEG {MY_SEG_IDX} | RANGE {start}-{end}")
        
        for i in range(start, end + 1):
            if not os.path.exists(os.path.join(DATA_DIR, f"EFTA{i:08d}.pdf")):
                await attempt_download(page, i, TARGET_DS)
                # Human jitter: 1.2 to 2.8s
                await asyncio.sleep(random.uniform(1.2, 2.8))
            
            completed += 1
            if completed % 10 == 0 or completed == total_to_download:
                percent = (completed / total_to_download) * 100
                log(f"--- Progress: {percent:.1f}% ({completed}/{total_to_download}) ---")

        await browser.close()
        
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