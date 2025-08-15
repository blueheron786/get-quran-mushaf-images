#!/usr/bin/env python3
"""
Download script for Quranic word images from the JSON file.
Converts URLs like 'https://.../4/1/3.png' to filenames like 'surah4_ayah1_word3.png'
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
class ProgressCounter:
    def __init__(self):
        self._lock = threading.Lock()
        self.downloaded = 0
        self.failed = 0
        self.skipped = 0
        
    def increment_downloaded(self):
        with self._lock:
            self.downloaded += 1
            
    def increment_failed(self):
        with self._lock:
            self.failed += 1
            
    def increment_skipped(self):
        with self._lock:
            self.skipped += 1
            
    def get_counts(self):
        with self._lock:
            return self.downloaded, self.failed, self.skipped

def log_with_timestamp(message):
    """Print message with timestamp."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] {message}")

def download_image(url, filename, max_retries=3):
    """Download a single image with retry logic."""
    for attempt in range(max_retries):
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
            }
            response = requests.get(url, timeout=10, headers=headers)
            response.raise_for_status()
            
            with open(filename, 'wb') as f:
                f.write(response.content)
            return True
        except KeyboardInterrupt:
            log_with_timestamp("Download interrupted by user")
            raise
        except Exception as e:
            if attempt < max_retries - 1:
                time.sleep(min(2 ** attempt, 5))  # Exponential backoff, max 5 seconds
            else:
                log_with_timestamp(f"Failed to download {filename} after {max_retries} attempts: {str(e)[:100]}")
                return False
    return False

def download_single_item(item_data, images_dir, counter, index, total):
    """Download a single image item."""
    key, item = item_data
    surah = item['surah']
    ayah = item['ayah']
    word = item['word']
    url = item['text']
    
    # Generate filename and create directory structure
    filename = get_filename_from_url(url, surah, ayah, word)
    filepath = images_dir / filename
    
    # Create the surah and ayah directories if they don't exist
    filepath.parent.mkdir(parents=True, exist_ok=True)
    
    # Skip if file already exists
    if filepath.exists():
        counter.increment_skipped()
        return f"[{index:6d}/{total}] Skipped (exists): {filename}"
    
    # Download the image
    if download_image(url, filepath):
        counter.increment_downloaded()
        return f"[{index:6d}/{total}] Downloaded: {filename}"
    else:
        counter.increment_failed()
        return f"[{index:6d}/{total}] Failed: {filename}"

def get_filename_from_url(url, surah, ayah, word):
    """Generate filepath in format: surah{X}/ayah{Y}/word{Z}.png"""
    return f"surah{surah}/ayah{ayah}/word{word}.png"

def main():
    """Main function to download all images with parallel processing."""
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
    
    total_images = len(data)
    log_with_timestamp(f"Found {total_images} images to download")
    
    # Initialize progress counter
    counter = ProgressCounter()
    
    # Convert data to list for indexing
    data_items = list(data.items())
    
    # Use ThreadPoolExecutor for parallel downloads
    max_workers = 8
    log_with_timestamp(f"Starting download with {max_workers} parallel workers...")
    
    try:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all download tasks
            future_to_index = {
                executor.submit(download_single_item, item_data, images_dir, counter, i+1, total_images): i+1
                for i, item_data in enumerate(data_items)
            }
            
            # Process completed downloads
            completed = 0
            for future in as_completed(future_to_index):
                completed += 1
                index = future_to_index[future]
                
                try:
                    result = future.result()
                    if completed % 50 == 0:  # Log every 50 completions
                        log_with_timestamp(result)
                        downloaded, failed, skipped = counter.get_counts()
                        log_with_timestamp(f"Progress: {completed}/{total_images} processed, {downloaded} downloaded, {failed} failed, {skipped} skipped")
                        
                        # Save progress marker
                        with open('progress.txt', 'w') as f:
                            f.write(f"{completed},{downloaded},{failed},{skipped}")
                        
                except Exception as e:
                    log_with_timestamp(f"Error processing item {index}: {str(e)}")
                    counter.increment_failed()
                    
    except KeyboardInterrupt:
        log_with_timestamp("Download interrupted by user")
        
    # Final statistics
    downloaded, failed, skipped = counter.get_counts()
    log_with_timestamp("="*60)
    log_with_timestamp("DOWNLOAD COMPLETE!")
    log_with_timestamp(f"Total images processed: {total_images}")
    log_with_timestamp(f"Successfully downloaded: {downloaded}")
    log_with_timestamp(f"Failed downloads: {failed}")
    log_with_timestamp(f"Skipped (already existed): {skipped}")
    log_with_timestamp(f"Images saved to: {images_dir.absolute()}")
    log_with_timestamp("="*60)

if __name__ == "__main__":
    main()
