#!/usr/bin/env python3
"""
collect_oakd_auto.py
Automatic OAK-D Lite camera data collector.
Collects images at fixed intervals automatically.

Similar structure to collect_mjpeg.py but uses OAK-D Lite camera and automatic capture.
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

try:
    import depthai as dai
    DEPTHAI = True
except ImportError:
    DEPTHAI = False
    print("Warning: depthai not installed. Install with: pip install depthai")


def parse_args():
    parser = argparse.ArgumentParser(description='OAK-D Lite Automatic Data Collector')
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
    parser.add_argument('--socket', type=str, default='CAM_A',
                        help='Camera socket (default: CAM_A)')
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
                            camera_type, interval, fmt='jpg', quality=95):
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
        'camera': camera_type,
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
                if key_char == ' ':
                    key_queue.put(32)  # Space
                elif key_char == '\x1b':  # ESC
                    key_queue.put(27)
                    break
    except:
        pass
    finally:
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, old_settings)


class OAKCamera:
    """OAK-D Lite camera interface (DepthAI v3 API)"""
    
    def __init__(self, socket_name="CAM_A"):
        self.pipeline = None
        self.device = None
        self.q_rgb = None
        self.socket_name = socket_name
        
    def initialize(self):
        """Initialize OAK-D Lite camera"""
        try:
            print("Connecting to OAK-D Lite...")
            self.device = dai.Device()
            self.pipeline = dai.Pipeline(self.device)
            
            # Find camera socket
            sockets = self.device.getConnectedCameras()
            print(f"Connected cameras: {[str(s) for s in sockets]}")
            
            cam_socket = None
            for socket in sockets:
                if str(socket) == self.socket_name or socket == getattr(dai.CameraBoardSocket, self.socket_name, None):
                    cam_socket = socket
                    break
            
            if cam_socket is None and len(sockets) > 0:
                cam_socket = sockets[0]
                print(f"Warning: {self.socket_name} not found, using {cam_socket}")
            
            if cam_socket is None:
                raise Exception("No camera found")
            
            # Create camera node
            cam_rgb = self.pipeline.create(dai.node.Camera).build(cam_socket)
            self.q_rgb = cam_rgb.requestFullResolutionOutput().createOutputQueue(maxSize=4, blocking=False)
            
            # Start pipeline
            self.pipeline.start()
            print(f"✓ Camera initialized: {cam_socket}")
            return True
            
        except Exception as e:
            print(f"✗ Camera initialization failed: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def get_frame(self):
        """Get frame from camera"""
        if self.q_rgb is None:
            return None
        try:
            video_in = self.q_rgb.tryGet()
            if video_in is not None:
                return video_in.getCvFrame()
        except:
            pass
        return None
    
    def release(self):
        """Release camera resources"""
        if self.device:
            self.device.close()
            print("Camera released")


def main():
    args = parse_args()
    
    if not DEPTHAI:
        print("✗ depthai not available. Please install depthai to use OAK-D capture.")
        print("  Install with: pip install depthai")
        return 1
    
    print("="*60)
    print("OAK-D Lite Automatic Data Collector")
    print("="*60)
    print(f"Output Directory: {args.out_dir}")
    print(f"Capture Interval: {args.interval} seconds")
    print(f"Image Format: {args.format}")
    print(f"Camera Socket: {args.socket}")
    print("\nControls:")
    print("  [Space] - Pause/Resume capture")
    print("  [Esc]   - Stop and exit")
    print("  [Ctrl+C] - Stop and exit")
    print("="*60)
    
    # Create output directories
    imgs_dir, meta_dir, logs_dir = ensure_dirs(args.out_dir)
    print(f"\nOutput directories created:")
    print(f"  Images: {imgs_dir}")
    print(f"  Metadata: {meta_dir}")
    print(f"  Logs: {logs_dir}")
    
    # Initialize OAK-D camera
    camera = OAKCamera(socket_name=args.socket)
    if not camera.initialize():
        print("Failed to initialize camera. Exiting.")
        return 1
    
    # State variables
    paused = False
    frame_idx = 0
    last_capture_time = time.time()
    start_time = time.time()
    
    # Keyboard input queue for non-preview mode
    key_queue = Queue()
    keyboard_thread = None
    
    if not args.preview:
        # Start keyboard listener thread
        keyboard_thread = threading.Thread(target=keyboard_listener, args=(key_queue,), daemon=True)
        keyboard_thread.start()
    
    print("\n" + "="*60)
    print("Starting automatic capture...")
    print(f"Capturing every {args.interval} seconds")
    print("Press [Space] to pause/resume, [Esc] to stop")
    print("="*60 + "\n")
    
    try:
        while True:
            # Get frame from camera
            frame = camera.get_frame()
            
            if frame is None:
                time.sleep(0.01)
                continue
            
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
            if key == 32:  # Space
                paused = not paused
                if paused:
                    print("\n⏸ Capture PAUSED")
                    print("  Press [Space] to resume, [Esc] to stop")
                else:
                    print("\n▶ Capture RESUMED")
                    # Reset timer when resuming
                    last_capture_time = time.time()
            
            elif key == 27:  # Esc
                print("\n\n" + "="*60)
                print("Stopping capture...")
                print("="*60)
                break
            
            # Display preview if enabled
            if args.preview:
                display_frame = frame.copy()
                
                # Add status overlay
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
                
                # Draw next capture countdown if not paused
                if not paused:
                    current_time = time.time()
                    elapsed = current_time - last_capture_time
                    remaining = max(0, args.interval - elapsed)
                    countdown_text = f"Next capture in: {remaining:.1f}s"
                    cv2.putText(display_frame, countdown_text, (10, 110),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2)
                else:
                    pause_text = "PAUSED - Press Space to resume"
                    cv2.putText(display_frame, pause_text, (10, 110),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 165, 255), 2)
                
                cv2.imshow('OAK-D Lite Collector', display_frame)
            
            # Automatic capture at intervals (only if not paused)
            if not paused:
                current_time = time.time()
                elapsed = current_time - last_capture_time
                
                if elapsed >= args.interval:
                    # Capture this frame
                    timestamp_ms = int(time.time() * 1000)
                    
                    filename = save_image_and_metadata(
                        frame, imgs_dir, meta_dir, frame_idx, timestamp_ms,
                        'OAK-D Lite', args.interval, args.format, args.quality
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
        camera.release()
        if args.preview:
            cv2.destroyAllWindows()
        
        # Print summary
        elapsed_time = time.time() - start_time
        print(f"\n" + "="*60)
        print("Capture Summary")
        print("="*60)
        print(f"Total frames captured: {frame_idx}")
        print(f"Total time: {elapsed_time:.1f} seconds")
        if frame_idx > 0:
            print(f"Average interval: {elapsed_time / frame_idx:.2f} seconds")
        print(f"Images saved to: {imgs_dir}")
        print(f"Metadata saved to: {meta_dir}")
        print("="*60)
        
        return 0


if __name__ == "__main__":
    exit(main())
