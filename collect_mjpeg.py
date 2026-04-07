#!/usr/bin/env python3
"""
collect_mjpeg.py
Interactive MJPEG stream data collector with keyboard controls.
Collects images from MJPEG stream at configurable intervals.

Controls:
  - Enter: Start capture (captures every 5 seconds)
  - Space: Pause/Resume capture
  - Esc: Stop capture and exit
"""

import cv2
import os
import time
import json
import argparse
import threading
from pathlib import Path
from datetime import datetime
from queue import Queue
import sys


def parse_args():
    parser = argparse.ArgumentParser(description='MJPEG Stream Data Collector')
    parser.add_argument('--url', '-u', default='http://192.168.31.174:8080/stream.mjpg',
                        help='MJPEG stream URL (default: http://192.168.31.174:8080/stream.mjpg)')
    parser.add_argument('--out_dir', '-o', required=True,
                        help='Output directory for images and metadata')
    parser.add_argument('--interval', '-i', type=float, default=5.0,
                        help='Capture interval in seconds (default: 5.0)')
    parser.add_argument('--format', choices=['jpg', 'png'], default='jpg',
                        help='Image format (default: jpg)')
    parser.add_argument('--quality', type=int, default=95,
                        help='JPEG quality 1-100 (default: 95)')
    parser.add_argument('--preview', action='store_true',
                        help='Show preview window with stream')
    return parser.parse_args()


def ensure_dirs(out_dir):
    """Create output directory structure"""
    p = Path(out_dir)
    imgs = p / 'images'
    meta = p / 'metadata'
    logs = p / 'logs'
    
    for d in (imgs, meta, logs):
        d.mkdir(parents=True, exist_ok=True)
    
    return imgs, meta, logs


def save_image_and_metadata(img, imgs_dir, meta_dir, frame_idx, timestamp_ms, 
                            stream_url, interval, fmt='jpg', quality=95):
    """Save image and metadata"""
    filename = f"{timestamp_ms}_{frame_idx:06d}.{fmt}"
    img_path = imgs_dir / filename
    meta_path = meta_dir / (filename + '.json')
    
    # Save image
    if fmt == 'jpg':
        cv2.imwrite(str(img_path), img, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    else:
        cv2.imwrite(str(img_path), img)
    
    # Save metadata
    metadata = {
        'filename': filename,
        'timestamp_ms': timestamp_ms,
        'frame_idx': frame_idx,
        'stream_url': stream_url,
        'capture_interval': interval,
        'image_format': fmt,
        'image_size': {
            'width': int(img.shape[1]),
            'height': int(img.shape[0])
        },
        'datetime': datetime.fromtimestamp(timestamp_ms / 1000.0).isoformat()
    }
    
    with open(meta_path, 'w') as f:
        json.dump(metadata, f, indent=2)
    
    return filename


def keyboard_listener(key_queue):
    """Background thread to listen for keyboard input"""
    import select
    import termios
    import tty
    
    if not sys.stdin.isatty():
        return
    
    old_settings = termios.tcgetattr(sys.stdin)
    try:
        tty.setcbreak(sys.stdin.fileno())
        while True:
            if select.select([sys.stdin], [], [], 0.1) == ([sys.stdin], [], []):
                key_char = sys.stdin.read(1)
                if key_char == '\n' or key_char == '\r':
                    key_queue.put(13)  # Enter
                elif key_char == ' ':
                    key_queue.put(32)  # Space
                elif key_char == '\x1b':  # ESC
                    key_queue.put(27)
                    break
    except:
        pass
    finally:
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)


def main():
    args = parse_args()
    
    print("="*60)
    print("MJPEG Stream Data Collector")
    print("="*60)
    print(f"Stream URL: {args.url}")
    print(f"Output Directory: {args.out_dir}")
    print(f"Capture Interval: {args.interval} seconds")
    print(f"Image Format: {args.format}")
    print("\nControls:")
    print("  [Enter] - Start capture")
    print("  [Space] - Pause/Resume capture")
    print("  [Esc]   - Stop and exit")
    print("="*60)
    
    # Create output directories
    imgs_dir, meta_dir, logs_dir = ensure_dirs(args.out_dir)
    print(f"\nOutput directories created:")
    print(f"  Images: {imgs_dir}")
    print(f"  Metadata: {meta_dir}")
    print(f"  Logs: {logs_dir}")
    
    # Connect to MJPEG stream
    print(f"\nConnecting to stream: {args.url}")
    cap = cv2.VideoCapture(args.url)
    
    if not cap.isOpened():
        print(f"✗ Failed to open stream: {args.url}")
        print("  Check if the stream URL is correct and accessible")
        return 1
    
    print("✓ Stream connected")
    
    # State variables
    capturing = False
    paused = False
    frame_idx = 0
    last_capture_time = 0
    start_time = time.time()
    
    # Keyboard input queue for non-preview mode
    key_queue = Queue()
    keyboard_thread = None
    
    if not args.preview:
        # Start keyboard listener thread
        keyboard_thread = threading.Thread(target=keyboard_listener, args=(key_queue,), daemon=True)
        keyboard_thread.start()
    
    print("\n" + "="*60)
    print("Waiting for [Enter] to start capture...")
    print("="*60)
    
    try:
        while True:
            # Read frame from stream
            ret, frame = cap.read()
            
            if not ret:
                print("⚠ Warning: Failed to read frame from stream")
                time.sleep(0.1)
                continue
            
            # Display preview if enabled
            if args.preview:
                display_frame = frame.copy()
                
                # Add status overlay
                status_text = "STOPPED"
                status_color = (0, 0, 255)  # Red
                
                if capturing:
                    if paused:
                        status_text = "PAUSED"
                        status_color = (0, 165, 255)  # Orange
                    else:
                        status_text = "CAPTURING"
                        status_color = (0, 255, 0)  # Green
                
                # Draw status
                cv2.putText(display_frame, status_text, (10, 30),
                           cv2.FONT_HERSHEY_SIMPLEX, 1, status_color, 2)
                
                # Draw frame count and info
                info_text = f"Frames: {frame_idx} | Interval: {args.interval}s"
                cv2.putText(display_frame, info_text, (10, 70),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
                
                # Draw next capture countdown if capturing
                if capturing and not paused:
                    elapsed = time.time() - last_capture_time
                    remaining = max(0, args.interval - elapsed)
                    countdown_text = f"Next capture in: {remaining:.1f}s"
                    cv2.putText(display_frame, countdown_text, (10, 110),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2)
                
                cv2.imshow('MJPEG Stream Collector', display_frame)
            
            # Check for keyboard input
            key = None
            if args.preview:
                # Use OpenCV's waitKey for preview window
                key = cv2.waitKey(1) & 0xFF
            else:
                # Get key from queue (non-blocking)
                try:
                    key = key_queue.get_nowait()
                except:
                    pass
            
            # Handle keyboard input
            if key == 13 or key == 10:  # Enter
                if not capturing:
                    capturing = True
                    paused = False
                    last_capture_time = time.time()
                    frame_idx = 0
                    print("\n✓ Capture STARTED")
                    print(f"  Capturing every {args.interval} seconds")
                    print("  Press [Space] to pause, [Esc] to stop")
                else:
                    print("  (Already capturing. Press [Space] to pause or [Esc] to stop)")
            
            elif key == 32:  # Space
                if capturing:
                    paused = not paused
                    if paused:
                        print("\n⏸ Capture PAUSED")
                        print("  Press [Space] to resume, [Esc] to stop")
                    else:
                        print("\n▶ Capture RESUMED")
                        # Reset timer when resuming
                        last_capture_time = time.time()
                else:
                    print("  (Capture not started. Press [Enter] to start)")
            
            elif key == 27:  # Esc
                print("\n\n" + "="*60)
                print("Stopping capture...")
                print("="*60)
                break
            
            # Capture frame if conditions are met
            if capturing and not paused:
                current_time = time.time()
                elapsed = current_time - last_capture_time
                
                if elapsed >= args.interval:
                    # Capture this frame
                    timestamp_ms = int(time.time() * 1000)
                    
                    filename = save_image_and_metadata(
                        frame, imgs_dir, meta_dir, frame_idx, timestamp_ms,
                        args.url, args.interval, args.format, args.quality
                    )
                    
                    frame_idx += 1
                    last_capture_time = current_time
                    
                    print(f"  [{frame_idx}] Captured: {filename}")
            
            # Small delay to prevent excessive CPU usage
            time.sleep(0.01)
    
    except KeyboardInterrupt:
        print("\n\nInterrupted by user (Ctrl+C)")
    
    finally:
        # Cleanup
        cap.release()
        if args.preview:
            cv2.destroyAllWindows()
        
        # Print summary
        elapsed_time = time.time() - start_time
        print(f"\n" + "="*60)
        print("Capture Summary")
        print("="*60)
        print(f"Total frames captured: {frame_idx}")
        print(f"Total time: {elapsed_time:.1f} seconds")
        print(f"Average interval: {elapsed_time / max(1, frame_idx):.2f} seconds" if frame_idx > 0 else "N/A")
        print(f"Images saved to: {imgs_dir}")
        print(f"Metadata saved to: {meta_dir}")
        print("="*60)
        
        return 0


if __name__ == "__main__":
    exit(main())
