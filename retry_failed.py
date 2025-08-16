#!/usr/bin/env python3
"""
Retry failed downloads by checking which files are missing from the expected set.
"""

import json
import os
import requests
from urllib.parse import urlparse
import time
from pathlib import Path
import sys
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

# Thread-safe counter for progress tracking
class ThreadSafeCounter:
    def __init__(self):
        self._value = 0
        self._lock = threading.Lock()
    
    def increment(self):
        with self._lock:
            self._value += 1
            return self._value
    
    @property
    def value(self):
        return self._value

def log_with_timestamp(message):
    """Print message with timestamp."""
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp}] {message}")

def download_image(url, filename, max_retries=5):
    """Download a single image with retry logic."""
    for attempt in range(max_retries):
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
            }
            response = requests.get(url, timeout=15, headers=headers)
            response.raise_for_status()
            
            with open(filename, 'wb') as f:
                f.write(response.content)
            return True
        except KeyboardInterrupt:
            log_with_timestamp("Download interrupted by user")
            raise
        except Exception as e:
            if attempt < max_retries - 1:
                time.sleep(min(2 ** attempt, 10))  # Exponential backoff, max 10 seconds
            else:
                log_with_timestamp(f"Failed to download {filename} after {max_retries} attempts: {str(e)[:100]}")
                return False
    return False

def get_filename_from_url(url, surah, ayah, word):
    """Generate filepath in format: surah{X}/ayah{Y}/word{Z}.png"""
    return f"surah{surah}/ayah{ayah}/word{word}.png"

def download_worker(item):
    """Worker function for parallel downloading."""
    key, data = item
    surah = data['surah']
    ayah = data['ayah']
    word = data['word']
    url = data['text']
    
    # Generate filename and create directory structure
    filename = get_filename_from_url(url, surah, ayah, word)
    filepath = Path("images") / filename
    
    # Create the surah and ayah directories if they don't exist
    filepath.parent.mkdir(parents=True, exist_ok=True)
    
    if download_image(url, filepath):
        return True, filename
    else:
        return False, filename

def main():
    """Main function to retry failed downloads."""
    # Load the JSON file
    json_file = "black-images-word-by-word.json"
    
    if not os.path.exists(json_file):
        log_with_timestamp(f"Error: {json_file} not found!")
        sys.exit(1)
    
    log_with_timestamp("Loading JSON file...")
    with open(json_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    # Create images directory
    images_dir = Path("images")
    images_dir.mkdir(exist_ok=True)
    
    log_with_timestamp("Checking for missing files...")
    
    # Find missing files
    missing_items = []
    for key, item in data.items():
        surah = item['surah']
        ayah = item['ayah']
        word = item['word']
        
        filename = get_filename_from_url(item['text'], surah, ayah, word)
        filepath = images_dir / filename
        
        if not filepath.exists():
            missing_items.append((key, item))
    
    if not missing_items:
        log_with_timestamp("All files are present! No retries needed.")
        return
    
    total_missing = len(missing_items)
    log_with_timestamp(f"Found {total_missing} missing files to retry")
    
    # Retry missing downloads with parallel processing
    downloaded_counter = ThreadSafeCounter()
    failed_counter = ThreadSafeCounter()
    
    max_workers = 8
    log_with_timestamp(f"Starting retry with {max_workers} parallel downloads...")
    
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit all download tasks
        future_to_item = {executor.submit(download_worker, item): item for item in missing_items}
        
        for future in as_completed(future_to_item):
            item = future_to_item[future]
            try:
                success, filename = future.result()
                if success:
                    count = downloaded_counter.increment()
                    if count % 10 == 0:  # Log every 10 downloads
                        log_with_timestamp(f"Retry progress: {count}/{total_missing} downloaded")
                else:
                    failed_counter.increment()
                    log_with_timestamp(f"RETRY FAILED: {filename}")
            except Exception as e:
                failed_counter.increment()
                log_with_timestamp(f"Exception during retry: {str(e)[:100]}")
    
    log_with_timestamp("\n" + "="*60)
    log_with_timestamp("RETRY COMPLETE!")
    log_with_timestamp(f"Total missing files found: {total_missing}")
    log_with_timestamp(f"Successfully downloaded: {downloaded_counter.value}")
    log_with_timestamp(f"Still failed: {failed_counter.value}")
    log_with_timestamp(f"Images directory: {images_dir.absolute()}")
    log_with_timestamp("="*60)

if __name__ == "__main__":
    main()
