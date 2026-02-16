# Ethocene: EFTA Forensic Archive

This tool is designed to ensure the permanent availability and integrity of public records related to **EFTA (Epstein Files Transparency Archive)**. Given the significant national security implications of these documents, Ethocene provides a decentralized method for citizens to verify that the public record remains complete and un-obfuscated.

**Forensic Audit**: This tool maps 403 Forbidden errors and HTML-decoy redirects to identify "Hot Zones" of restricted data.

### 🧩 How the Coordination Works

To avoid redundant traffic and IP bans, we use a **Deterministic Segmentation** strategy.

1. The total document range for a dataset is divided into `N` equal segments.
2. You choose a **Segment Index** (from `0` to `N-1`).
3. The script mathematically calculates your unique start and end serial numbers.

---

### 🚀 Quick Start Guide

#### 1. Generate Your Key (`state.json`)

The DOJ portal uses an age-gate. You must generate a local authentication state once and upload it to your harvester.

* Run `python3 setup_auth.py` on your local machine.
* Manually click "I am 18" in the browser window that appears.
* Copy the resulting `state.json` to your server's project folder.

#### 2. Configure Your Backup (Optional but Recommended)

Set up your own **Backblaze B2** or **S3** bucket via `rclone`.

* Edit the `docker-compose.yml` environment variables with your credentials.
* The script will automatically "Sentinel" (sync) your downloads to your cloud every 10 minutes.

#### 3. Launch Your Assigned Segment

Run the following command, replacing the variables with your assigned task:

```bash
# Usage: python3 app.py <dataset_id> <total_segments> <your_index>
# Example: Help harvest Dataset 11 by taking segment 2 of 10.
docker exec -it efta-harvester python3 /app/app.py 11 10 2

```

---

### 🔍 Forensic Mapping (The "Canyon" Hunt)

As you harvest, the script monitors for "Decoys"—files that the server claims are PDFs but actually return HTML pages or 403 errors.

Automatic Reporting: Every 20 files, the script automatically pushes your miscategorized.csv to the Ethocene Dropbox.

Collision Protection: Each report is tagged with your Alias and a unique Session ID. Multiple users can work on the same segment without data loss.

The Master Heatmap: We aggregate these "pings" to identify clusters of suppressed files. If five different volunteers all report a 403 error on the same serial number, that serial is officially flagged as a "Hot Zone."


---

### 🛠️ Configuration Registry

The following datasets are currently baked into the tool:
| ID | Dataset Name | Range | Focus |
|----|--------------|-------|-------|
| **10** | Dataset 10 | 1,262,782 - 2,205,654 | General Evidence |
| **11** | Dataset 11 | 2,205,655 - 2,730,264 | **The "Canyon" Range** (1999-2001) |

---

### ⚠️ Security Warning

**NEVER** commit your `state.json` or `rclone.conf` to this repository. These files contain active session tokens and private cloud credentials. They are included in the `.gitignore` by default.

---

### Final Project Note

By defining the `DATASETS` map in the script, we've created a "living tool." If a volunteer discovers a new range or a hidden directory (e.g., `DataSet 12`), we simply update the registry in `app.py`, and the entire community instantly has the coordinates for the next harvest.

**Would you like me to prepare a "Master Merge" script?** This would be a tiny 10-line Python utility you can run once volunteers start sending you their `miscategorized.csv` files to instantly generate a sorted list of the most suppressed serial numbers.

[Learn about Storage State in Playwright]()
This video is essential for understanding how `state.json` captures and reuses browser sessions, which is the core mechanism your volunteers will use to bypass the age gate.