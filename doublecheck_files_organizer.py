#!/usr/bin/env python3
"""
Dedup Index - Detect, analyze and deduplicate files across multiple folders

A comprehensive tool to identify duplicate files using SHA-256 hashing,
analyze the duplication patterns, and optionally move duplicates to a TRASH folder.

Usage:
    python dedup_index.py <base_path> [--index-only] [--skip-index]
"""

import os
import sys
import json
import hashlib
import shutil
import argparse
from datetime import datetime
from pathlib import Path
from collections import defaultdict


def format_size(bytes_size):
    """Convert bytes to human-readable format"""
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if bytes_size < 1024:
            return f"{bytes_size:.2f} {unit}"
        bytes_size /= 1024
    return f"{bytes_size:.2f} PB"


def log_action(log_path, message):
    """Log an action to file"""
    try:
        with open(log_path, 'a', encoding='utf-8') as f:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            f.write(f"[{timestamp}] {message}\n")
    except Exception as e:
        print(f"Error writing to log: {e}")


# ============================================================================
# PART 1: INDEXER
# ============================================================================

def calculate_file_hash(filepath):
    """Calculate SHA-256 hash of a file"""
    hash_sha256 = hashlib.sha256()
    try:
        with open(filepath, 'rb') as f:
            for chunk in iter(lambda: f.read(8192), b''):
                hash_sha256.update(chunk)
        return hash_sha256.hexdigest()
    except Exception as e:
        return None, str(e)


def get_file_timestamp(filepath):
    """Get file creation/modification timestamp"""
    try:
        stat = os.stat(filepath)
        timestamp = stat.st_birthtime if hasattr(stat, 'st_birthtime') else stat.st_mtime
        dt = datetime.fromtimestamp(timestamp)
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def collect_files(base_path):
    """Collect all valid media files from base path"""
    files = []
    valid_extensions = {
        '.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.tiff',
        '.mp4', '.mov', '.avi', '.mkv', '.flv', '.wmv', '.m4v',
        '.heic', '.heif', '.raw', '.svg'
    }
    
    for dirpath, _, filenames in os.walk(base_path):
        for filename in filenames:
            if filename.endswith('.json'):
                continue
            
            ext = Path(filename).suffix.lower()
            if ext in valid_extensions:
                filepath = os.path.join(dirpath, filename)
                relative_path = os.path.relpath(filepath, base_path)
                files.append((filepath, relative_path))
    
    return files


def run_indexing(base_path, log_path, index_path, conflicts_path, stats_path):
    """Execute complete indexing"""
    
    print("\n" + "=" * 70)
    print("PHASE 1: INDEXING")
    print("=" * 70)
    
    # Collect files
    print("\n[Indexing - Phase 1] Collecting files...")
    files = collect_files(base_path)
    total_files = len(files)
    print(f"✓ {total_files} file(s) found\n")
    
    if total_files == 0:
        print("✗ No files found!")
        return None
    
    # Initialize
    index_data = {}
    conflicts_data = {}
    extensions_count = defaultdict(int)
    total_size = 0
    total_errors = 0
    errors_list = []
    
    print("[Indexing - Phase 2] Processing and indexing...")
    print("-" * 70)
    
    start_time = datetime.now()
    
    for idx, (filepath, relative_path) in enumerate(files, 1):
        try:
            # Calculate hash
            hash_result = calculate_file_hash(filepath)
            if isinstance(hash_result, tuple):
                hash_sha256, error = hash_result
                errors_list.append({'file': relative_path, 'error': error})
                total_errors += 1
                continue
            
            hash_sha256 = hash_result
            
            # Get timestamp and size
            try:
                timestamp = get_file_timestamp(filepath)
                file_size = os.path.getsize(filepath)
            except Exception as e:
                errors_list.append({'file': relative_path, 'error': str(e)})
                total_errors += 1
                continue
            
            # Update extension
            ext = Path(filepath).suffix.lower()
            extensions_count[ext] += 1
            total_size += file_size
            
            # Update index
            if hash_sha256 not in index_data:
                index_data[hash_sha256] = {
                    'timestamp': timestamp,
                    'size': file_size,
                    'paths': [relative_path]
                }
            else:
                if relative_path not in index_data[hash_sha256]['paths']:
                    index_data[hash_sha256]['paths'].append(relative_path)
                
                # Create conflict
                if hash_sha256 not in conflicts_data:
                    paths_list = index_data[hash_sha256]['paths']
                    conflicts_data[hash_sha256] = {
                        'files': paths_list,
                        'total_duplicates': len(paths_list),
                        'size': file_size,
                        'timestamp_first': index_data[hash_sha256]['timestamp']
                    }
                else:
                    conflicts_data[hash_sha256]['files'] = index_data[hash_sha256]['paths']
                    conflicts_data[hash_sha256]['total_duplicates'] = len(index_data[hash_sha256]['paths'])
            
            # Checkpoint
            if (idx % 100) == 0:
                log_action(log_path, f"✓ Checkpoint 100: {idx} files processed, {total_errors} errors")
            
            # Progress
            elapsed = (datetime.now() - start_time).total_seconds()
            speed = idx / elapsed if elapsed > 0 else 0
            
            progress = (idx / total_files) * 100
            error_status = f" | ⚠️  {total_errors} error(s)" if total_errors > 0 else ""
            print(f"\rProgress: {progress:.1f}% ({idx}/{total_files}){error_status} | {speed:.0f} files/s", end='', flush=True)
        
        except Exception as e:
            errors_list.append({'file': relative_path, 'error': str(e)})
            total_errors += 1
    
    print(f"\n✓ Phase 2 completed!\n")
    
    # Save data
    with open(index_path, 'w', encoding='utf-8') as f:
        json.dump(index_data, f, indent=2, ensure_ascii=False)
    
    with open(conflicts_path, 'w', encoding='utf-8') as f:
        json.dump(conflicts_data, f, indent=2, ensure_ascii=False)
    
    # Generate statistics
    print("[Indexing - Phase 3] Generating statistics...")
    
    total_hashes = len(index_data)
    hashes_with_collision = len(conflicts_data)
    total_duplicates = sum(len(paths) for paths in index_data.values() if len(paths) > 1)
    total_duplicate_size = sum(conflicts_data[h]['size'] * (conflicts_data[h]['total_duplicates'] - 1) 
                               for h in conflicts_data)
    
    stats = {
        'indexing_date': datetime.now().isoformat(),
        'summary': {
            'total_files': total_files,
            'files_processed': total_files - total_errors,
            'files_with_error': total_errors,
            'total_unique_hashes': total_hashes,
            'hashes_with_collision': hashes_with_collision,
            'total_duplicate_files': total_duplicates,
            'total_size': total_size,
            'total_size_formatted': format_size(total_size),
            'total_duplicate_size': total_duplicate_size,
            'total_duplicate_size_formatted': format_size(total_duplicate_size)
        },
        'by_extension': dict(extensions_count),
        'errors': {
            'total': total_errors,
            'details': errors_list[:100]
        }
    }
    
    with open(stats_path, 'w', encoding='utf-8') as f:
        json.dump(stats, f, indent=2, ensure_ascii=False)
    
    print(f"✓ Phase 3 completed!\n")
    
    # Summary
    print("=" * 70)
    print("INDEXING SUMMARY")
    print("=" * 70)
    print(f"Total files: {total_files}")
    print(f"Files processed: {total_files - total_errors}")
    print(f"Files with error: {total_errors}")
    print(f"Total unique hashes: {total_hashes}")
    print(f"Hashes with collision (duplicates): {hashes_with_collision}")
    print(f"Total duplicate files: {total_duplicates}")
    print(f"Total size: {format_size(total_size)}")
    print(f"Wasted space (duplicates): {format_size(total_duplicate_size)}")
    
    print(f"\nExtensions found:")
    for ext, count in sorted(extensions_count.items(), key=lambda x: x[1], reverse=True):
        print(f"  {ext}: {count}")
    
    print("=" * 70)
    
    return stats


# ============================================================================
# PART 2: DEDUP
# ============================================================================

def load_conflicts(conflicts_path):
    """Load conflicts.json"""
    if not os.path.exists(conflicts_path):
        return None
    try:
        with open(conflicts_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except:
        return None


def get_file_size(filepath):
    """Get file size"""
    try:
        if os.path.exists(filepath):
            return os.path.getsize(filepath)
    except:
        pass
    return 0


def get_file_timestamp_formatted(filepath):
    """Get file timestamp in YYYY-MM-DD_HH-MM-SS format"""
    try:
        stat = os.stat(filepath)
        timestamp = stat.st_birthtime if hasattr(stat, 'st_birthtime') else stat.st_mtime
        dt = datetime.fromtimestamp(timestamp)
        return dt.strftime("%Y-%m-%d_%H-%M-%S")
    except:
        return datetime.now().strftime("%Y-%m-%d_%H-%M-%S")


def add_timestamp_to_filename(filepath, timestamp):
    """Add timestamp to filename while preserving extension"""
    path = Path(filepath)
    name_without_ext = path.stem
    extension = path.suffix
    new_name = f"{name_without_ext}_{timestamp}{extension}"
    return new_name


def strategy_b_keep_larger(files, base_path):
    """Strategy B: Keep the larger file (better quality)"""
    files_info = []
    
    for file in files:
        filepath = os.path.join(base_path, file)
        size = get_file_size(filepath)
        files_info.append({'file': file, 'size': size})
    
    files_info.sort(key=lambda x: x['size'], reverse=True)
    
    if not files_info:
        return None, []
    
    keep_file = files_info[0]['file']
    move_files = [x['file'] for x in files_info[1:]]
    
    return keep_file, move_files


def create_dedup_plan(conflicts, base_path):
    """Create deduplication plan"""
    
    plan = {
        'date': datetime.now().isoformat(),
        'strategy': 'B - Keep Larger File',
        'conflicts': [],
        'summary': {
            'total_conflicts': len(conflicts),
            'files_to_move_trash': 0,
            'files_to_move_organized': 0,
            'size_trash': 0,
            'size_organized': 0
        }
    }
    
    print("\n[Dedup - Phase 1] Analyzing conflicts...")
    print("-" * 70)
    
    for idx, (hash_value, info) in enumerate(conflicts.items(), 1):
        files = info['files']
        keep_file, move_files = strategy_b_keep_larger(files, base_path)
        
        if not keep_file:
            continue
        
        keep_size = get_file_size(os.path.join(base_path, keep_file))
        
        conflict_info = {
            'hash': hash_value[:16] + '...',
            'keep_file': keep_file,
            'keep_size': keep_size,
            'move_files': [],
            'total_move_size': 0
        }
        
        for move_file in move_files:
            size = get_file_size(os.path.join(base_path, move_file))
            conflict_info['move_files'].append({'file': move_file, 'size': size})
            conflict_info['total_move_size'] += size
        
        plan['summary']['files_to_move_organized'] += 1
        plan['summary']['size_organized'] += keep_size
        plan['summary']['files_to_move_trash'] += len(move_files)
        plan['summary']['size_trash'] += conflict_info['total_move_size']
        
        plan['conflicts'].append(conflict_info)
        
        progress = (idx / len(conflicts)) * 100
        print(f"\rProgress: {progress:.1f}% ({idx}/{len(conflicts)})", end='', flush=True)
    
    print(f"\n✓ Phase 1 completed!\n")
    return plan


def display_plan(plan):
    """Display deduplication plan"""
    
    print("=" * 70)
    print("DEDUPLICATION PLAN (DRY-RUN)")
    print("=" * 70)
    print(f"\nStrategy: {plan['strategy']}")
    
    print(f"\n{'SUMMARY':^70}")
    print("-" * 70)
    print(f"Total conflicts: {plan['summary']['total_conflicts']}")
    print(f"Files to ORGANIZED: {plan['summary']['files_to_move_organized']}")
    print(f"  Size: {format_size(plan['summary']['size_organized'])}")
    print(f"Files to TRASH: {plan['summary']['files_to_move_trash']}")
    print(f"  Size: {format_size(plan['summary']['size_trash'])}")
    print("=" * 70)


def execute_movement(plan, base_path, log_path):
    """Execute file movement with flatten and rename if needed"""
    
    print("\n[Dedup - Phase 2] Executing movement...")
    print("-" * 70)
    
    organized_dir = os.path.join(base_path, "ORGANIZED")
    trash_dir = os.path.join(base_path, "TRASH")
    
    os.makedirs(organized_dir, exist_ok=True)
    os.makedirs(trash_dir, exist_ok=True)
    
    execution_data = {
        'movements': [],
        'name_conflicts': [],
        'summary': {'total_errors': 0, 'name_conflicts_detected': 0}
    }
    
    total_ops = plan['summary']['files_to_move_organized'] + plan['summary']['files_to_move_trash']
    ops_done = 0
    
    # Move files to keep
    for conflict in plan['conflicts']:
        file = conflict['keep_file']
        filepath = os.path.join(base_path, file)
        
        if os.path.exists(filepath):
            try:
                filename = os.path.basename(file)
                dest_path = os.path.join(organized_dir, filename)
                
                if os.path.exists(dest_path):
                    timestamp = get_file_timestamp_formatted(filepath)
                    new_name = add_timestamp_to_filename(filename, timestamp)
                    dest_path = os.path.join(organized_dir, new_name)
                    
                    conflict_info = {
                        'original_file': file,
                        'renamed_to': new_name,
                        'destination': 'ORGANIZED'
                    }
                    execution_data['name_conflicts'].append(conflict_info)
                    execution_data['summary']['name_conflicts_detected'] += 1
                
                shutil.move(filepath, dest_path)
                execution_data['movements'].append({'file': file, 'destination': 'ORGANIZED'})
                
            except Exception as e:
                execution_data['summary']['total_errors'] += 1
        
        ops_done += 1
        progress = (ops_done / total_ops) * 100
        print(f"\rProgress: {progress:.1f}%", end='', flush=True)
    
    # Move duplicate files to trash
    for conflict in plan['conflicts']:
        for move_file_info in conflict['move_files']:
            file = move_file_info['file']
            filepath = os.path.join(base_path, file)
            
            if os.path.exists(filepath):
                try:
                    filename = os.path.basename(file)
                    dest_path = os.path.join(trash_dir, filename)
                    
                    if os.path.exists(dest_path):
                        timestamp = get_file_timestamp_formatted(filepath)
                        new_name = add_timestamp_to_filename(filename, timestamp)
                        dest_path = os.path.join(trash_dir, new_name)
                        
                        conflict_info = {
                            'original_file': file,
                            'renamed_to': new_name,
                            'destination': 'TRASH'
                        }
                        execution_data['name_conflicts'].append(conflict_info)
                        execution_data['summary']['name_conflicts_detected'] += 1
                    
                    shutil.move(filepath, dest_path)
                    execution_data['movements'].append({'file': file, 'destination': 'TRASH'})
                    
                except Exception as e:
                    execution_data['summary']['total_errors'] += 1
            
            ops_done += 1
            progress = (ops_done / total_ops) * 100
            print(f"\rProgress: {progress:.1f}%", end='', flush=True)
    
    print(f"\n✓ Phase 2 completed!\n")
    return execution_data


def cleanup_remaining_files(base_path, execution_data, log_path):
    """Phase 3: Move any remaining unique files"""
    
    print("[Dedup - Phase 3] Cleanup - moving remaining unique files...")
    print("-" * 70)
    
    organized_dir = os.path.join(base_path, "ORGANIZED")
    
    # Identify already processed files
    processed_files = set()
    for mov in execution_data['movements']:
        processed_files.add(mov['file'])
    
    # Find remaining files
    remaining_files = []
    for dirpath, _, filenames in os.walk(base_path):
        for filename in filenames:
            if filename.endswith('.json'):
                continue
            
            filepath = os.path.join(dirpath, filename)
            relative_path = os.path.relpath(filepath, base_path)
            
            if relative_path not in processed_files:
                remaining_files.append((relative_path, filepath))
    
    print(f"✓ {len(remaining_files)} remaining file(s) found\n")
    
    if len(remaining_files) == 0:
        print("No remaining files to move\n")
        return
    
    # Move with progress
    for idx, (relative_path, filepath) in enumerate(remaining_files, 1):
        try:
            filename = os.path.basename(relative_path)
            dest_path = os.path.join(organized_dir, filename)
            
            if os.path.exists(dest_path):
                timestamp = get_file_timestamp_formatted(filepath)
                new_name = add_timestamp_to_filename(filename, timestamp)
                dest_path = os.path.join(organized_dir, new_name)
                
                conflict_info = {
                    'original_file': relative_path,
                    'renamed_to': new_name,
                    'type': 'unique_file'
                }
                execution_data['name_conflicts'].append(conflict_info)
            
            shutil.move(filepath, dest_path)
            execution_data['movements'].append({'file': relative_path, 'type': 'unique'})
            
        except Exception as e:
            execution_data['summary']['total_errors'] += 1
        
        # Progress
        progress = (idx / len(remaining_files)) * 100
        print(f"\rCleanup progress: {progress:.1f}% ({idx}/{len(remaining_files)})", end='', flush=True)
    
    print(f"\n✓ Phase 3 completed!\n")


def validate_directories_empty(base_path):
    """Verify source directories are empty"""
    
    print("[Dedup - Phase 4] Validating source directories...")
    print("-" * 70)
    
    results = {}
    
    for dirpath, _, filenames in os.walk(base_path):
        # Skip ORGANIZED and TRASH directories
        if 'ORGANIZED' in dirpath or 'TRASH' in dirpath:
            continue
        
        media_files = [f for f in filenames if not f.endswith('.json') and not f.endswith('.txt')]
        
        rel_path = os.path.relpath(dirpath, base_path)
        if media_files:
            results[rel_path] = len(media_files)
    
    if not results:
        print("✓ All source directories are empty (OK)\n")
    else:
        for dir_path, count in results.items():
            print(f"⚠️  {dir_path}: {count} file(s) remaining")
        print()
    
    print("✓ Phase 4 completed!\n")
    return results


def run_dedup(base_path, log_path, conflicts_path, plan_path, exec_path):
    """Execute complete deduplication"""
    
    print("\n" + "=" * 70)
    print("PHASE 2: DEDUPLICATION + FLATTEN")
    print("=" * 70)
    
    # Load conflicts
    print("\n[Dedup - Phase 0] Loading data...")
    conflicts = load_conflicts(os.path.join(base_path, conflicts_path))
    
    if not conflicts:
        print("✗ No conflicts found!")
        return
    
    print(f"✓ {len(conflicts)} conflict(s) loaded\n")
    
    # Create plan
    plan = create_dedup_plan(conflicts, base_path)
    
    # Save plan
    with open(os.path.join(base_path, plan_path), 'w', encoding='utf-8') as f:
        json.dump(plan, f, indent=2, ensure_ascii=False)
    
    # Display plan
    display_plan(plan)
    
    # Ask for confirmation
    print("\n" + "=" * 70)
    print("NEXT STEP: EXECUTE DEDUPLICATION")
    print("=" * 70)
    print("\nThis will:")
    print("  1. Move files to keep → ORGANIZED/")
    print("  2. Move duplicates → TRASH/")
    print("  3. Move unique files → ORGANIZED/")
    print("  4. Leave source directories empty\n")
    print("Press ENTER to EXECUTE (or Ctrl+C to cancel)...")
    
    try:
        input("\nPress ENTER to continue... ")
    except KeyboardInterrupt:
        print("\n✓ Operation cancelled!")
        return
    
    # Execute movement
    execution_data = execute_movement(plan, base_path, log_path)
    
    # Cleanup
    cleanup_remaining_files(base_path, execution_data, log_path)
    
    # Validate
    validation = validate_directories_empty(base_path)
    
    # Save execution
    with open(os.path.join(base_path, exec_path), 'w', encoding='utf-8') as f:
        json.dump(execution_data, f, indent=2, ensure_ascii=False)
    
    if execution_data['name_conflicts']:
        with open(os.path.join(base_path, "name_conflicts.json"), 'w', encoding='utf-8') as f:
            json.dump(execution_data['name_conflicts'], f, indent=2, ensure_ascii=False)
    
    # Summary
    print("=" * 70)
    print("FINAL SUMMARY")
    print("=" * 70)
    print(f"\nTotal movements: {len(execution_data['movements'])}")
    print(f"Errors: {execution_data['summary']['total_errors']}")
    print(f"Name conflicts detected: {execution_data['summary']['name_conflicts_detected']}")
    
    print(f"\nGenerated files:")
    print(f"  • dedup_plan.json")
    print(f"  • dedup_execution.json")
    print(f"  • indexer_dedup.log")
    if execution_data['name_conflicts']:
        print(f"  • name_conflicts.json")
    
    print("\nCreated directories:")
    print(f"  • ORGANIZED/ (files to keep)")
    print(f"  • TRASH/ (duplicate files)")
    
    print("=" * 70)


def verify_existing_index(base_path, index_path, stats_path):
    """Verify if indexing has already been done"""
    
    index_exists = os.path.exists(os.path.join(base_path, index_path))
    stats_exists = os.path.exists(os.path.join(base_path, stats_path))
    
    if index_exists and stats_exists:
        print("\n" + "=" * 70)
        print("PREVIOUS INDEXING DETECTED")
        print("=" * 70)
        
        try:
            with open(os.path.join(base_path, stats_path), 'r', encoding='utf-8') as f:
                stats = json.load(f)
            
            print(f"\n✓ Indexing data found:")
            print(f"  Date: {stats['indexing_date']}")
            print(f"  Total files: {stats['summary']['total_files']}")
            print(f"  Total unique hashes: {stats['summary']['total_unique_hashes']}")
            print(f"  Hashes with collision: {stats['summary']['hashes_with_collision']}")
            print(f"  Total size: {stats['summary']['total_size_formatted']}")
            print(f"  Duplicate size: {stats['summary']['total_duplicate_size_formatted']}")
        except:
            pass
        
        print("\nOptions:")
        print("  1 - Skip indexing and go directly to DEDUP")
        print("  2 - Redo indexing (overwrite previous data)")
        print("  3 - Cancel\n")
        
        while True:
            option = input("Choose an option (1-3): ").strip()
            if option in ['1', '2', '3']:
                return option
            print("Invalid option! Try again.")
    
    return None


# ============================================================================
# MAIN EXECUTION
# ============================================================================

def main():
    parser = argparse.ArgumentParser(
        description='Dedup Index - Detect and deduplicate files across multiple folders',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Examples:
  python dedup_index.py /path/to/media
  python dedup_index.py /path/to/media --index-only
  python dedup_index.py /path/to/media --skip-index
        '''
    )
    
    parser.add_argument('base_path', help='Base directory containing files to analyze')
    parser.add_argument('--index-only', action='store_true', 
                       help='Run indexing only, skip deduplication')
    parser.add_argument('--skip-index', action='store_true',
                       help='Skip indexing and go directly to deduplication (requires previous indexing)')
    
    args = parser.parse_args()
    
    # Validate base path
    if not os.path.isdir(args.base_path):
        print(f"✗ Error: {args.base_path} is not a valid directory")
        sys.exit(1)
    
    base_path = os.path.abspath(args.base_path)
    
    log_path = os.path.join(base_path, "indexer_dedup.log")
    index_path = os.path.join(base_path, "index-data.json")
    conflicts_path = os.path.join(base_path, "conflicts.json")
    stats_path = os.path.join(base_path, "stats.json")
    plan_path = os.path.join(base_path, "dedup_plan.json")
    exec_path = os.path.join(base_path, "dedup_execution.json")
    
    print("=" * 70)
    print("DEDUP INDEX - File Deduplication Tool")
    print("=" * 70)
    print(f"\nBase directory: {base_path}")
    
    log_action(log_path, "Starting indexer + dedup...")
    
    # Check existing indexing
    option = verify_existing_index(base_path, index_path, stats_path)
    
    if option == '1':
        # Skip indexing, go directly to dedup
        print("\n✓ Skipping indexing, loading existing data...")
        log_action(log_path, "Skipping indexing, loading existing data...")
        run_dedup(base_path, log_path, conflicts_path, plan_path, exec_path)
        
    elif option == '2':
        # Redo indexing
        print("\n⚠️  Redoing indexing (overwriting previous data)...")
        log_action(log_path, "Redoing indexing...")
        
        stats = run_indexing(base_path, log_path, index_path, conflicts_path, stats_path)
        
        if stats is None or args.index_only:
            if args.index_only:
                print("\n✓ Indexing only mode - exiting")
            exit(0 if stats else 1)
        
        # Ask to continue
        print("\n" + "=" * 70)
        print("NEXT STEP: DEDUPLICATION")
        print("=" * 70)
        print("\nAll data has been re-indexed.\nNow run deduplication.\n")
        print("Press ENTER to CONTINUE (or Ctrl+C to stop)...")
        
        try:
            input("\nPress ENTER to continue... ")
        except KeyboardInterrupt:
            print("\n✓ Operation stopped by user.")
            exit(0)
        
        run_dedup(base_path, log_path, conflicts_path, plan_path, exec_path)
        
    elif option == '3':
        print("\n✓ Operation cancelled.")
        exit(0)
    
    else:
        # First execution
        print("\n" + "=" * 70)
        print("FIRST EXECUTION DETECTED")
        print("=" * 70)
        
        stats = run_indexing(base_path, log_path, index_path, conflicts_path, stats_path)
        
        if stats is None or args.index_only:
            if args.index_only:
                print("\n✓ Indexing only mode - exiting")
            exit(0 if stats else 1)
        
        # Ask to continue
        print("\n" + "=" * 70)
        print("NEXT STEP: DEDUPLICATION")
        print("=" * 70)
        print("\nAll data has been indexed and analyzed.\nNow run deduplication.\n")
        print("Press ENTER to CONTINUE (or Ctrl+C to stop)...")
        
        try:
            input("\nPress ENTER to continue... ")
        except KeyboardInterrupt:
            print("\n✓ Operation stopped by user.")
            print("All data saved. You can continue later.")
            exit(0)
        
        run_dedup(base_path, log_path, conflicts_path, plan_path, exec_path)
    
    log_action(log_path, "Indexer + dedup completed!")
    
    print("\n" + "=" * 70)
    print("✅ PROCESS COMPLETED SUCCESSFULLY!")
    print("=" * 70)


if __name__ == "__main__":
    main()
