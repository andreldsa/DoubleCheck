# DoubleCheck Files Organizer

**A powerful Python tool for detecting and removing duplicate files across multiple folders using SHA-256 hashing.**

## Problem

Duplicate files often accumulate across backups or merged datasets from multiple sources. These duplicates waste storage, cause confusion, and complicate file management. Traditional name-based approaches fail to reliably identify duplicates since files can have different names but identical content.

## Solution

Dedup Index uses SHA-256 content hashing to reliably identify duplicates regardless of file name or location. It keeps the largest (best quality) file from each duplicate group and moves other copies to a separate folder. The tool flattens folder structures safely by renaming files on name conflicts with timestamps.

## Key Guarantees

- Accurate content-based duplicate detection
- Preservation of best quality file in each group
- Intelligent flattening with safe renaming to prevent name collisions
- Real-time progress reporting throughout
- Safe resumable operations with clear dry-run plans
- Fully generic: works on any folder structure provided as input

## Prerequisites

- Python 3.7 or higher is required to run this tool.

- You can download the latest Python version from the official site: [https://www.python.org/downloads/](https://www.python.org/downloads/)

- Verify Python installation by running:

  ```
  python3 --version
  ```

  or on Windows:

  ```
  python --version
  ```

- The tool uses only Python standard libraries; no additional packages are required.

- Ensure you have read/write permissions for the base directory containing your files.

## Usage

```
python doublecheck_files_organizer.py /path/to/base/folder
```

The script will:

1. Index all media files recursively under the base folder
2. Generate stats and duplicate groups
3. Show a detailed dry-run deduplication plan
4. Ask for confirmation to proceed
5. Move duplicates to `TRASH/` and keep files in `ORGANIZED/`
6. Move remaining unique files safely
7. Validate that source folders are cleaned up

Advanced options:

- `--index-only`: Run only indexing, skip deduplication
- `--skip-index`: Skip indexing and run deduplication using existing index data

## Output Files and Folders

- `index-data.json`: File to hash mapping
- `conflicts.json`: Duplicate file groups
- `stats.json`: Summary statistics
- `dedup_plan.json`: Dry-run movement plan
- `dedup_execution.json`: Actual movement log
- `name_conflicts.json`: Renamed files due to collisions
- `ORGANIZED/`: Directory containing kept files
- `TRASH/`: Directory for duplicates removed
- `indexer_dedup.log`: Detailed process log

## Summary

This tool is designed to be safe, transparent, and efficient for large datasets. It provides guarantees of correctness, integrity, and usability, making it suitable for production use.