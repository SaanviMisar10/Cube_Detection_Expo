#!/usr/bin/env python3
"""
Camera: Arducam AR0234, IMX296, OV9782 (UVC/USB3 global shutter)
"""

import argparse
import cv2
import json
import logging
import os
import subprocess
import sys
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, List, Tuple

import numpy as np
import serial
import yaml
from dotenv import load_dotenv
from tqdm import tqdm

# Load environment variables
load_dotenv()

# Global state for robot pose and annotation
robot_pose = {"x": 0.0, "y": 0.0, "z": 0.0, "ts": 0}
robot_pose_lock = threading.Lock()
annotation_bbox = None  # [x, y, w, h] for current frame
annotation_start = None  # Mouse drag start point
annotation_mode = False
calibration_points = []  # List of (pixel_x, pixel_y, robot_x, robot_y, robot_z)


class FPSMonitor:
    """Track FPS with moving average."""
    
    def __init__(self, window_size=30):
        self.times = deque(maxlen=window_size)
        self.last_time = time.time()
    
    def update(self):
        """Update FPS calculation."""
        current = time.time()
        if self.last_time > 0:
            self.times.append(current - self.last_time)
        self.last_time = current
    
    def get_fps(self) -> float:
        """Get current FPS."""
        if len(self.times) == 0:
            return 0.0
        return 1.0 / np.mean(self.times)


class RobotSerialReader:
    """Non-blocking serial reader for robot pose data."""
    
    def __init__(self, port: Optional[str], baudrate: int = 115200):
        self.port = port
        self.baudrate = baudrate
        self.serial_conn = None
        self.running = False
        self.thread = None
        
        if port:
            try:
                self.serial_conn = serial.Serial(port, baudrate, timeout=0.1)
                self.running = True
                self.thread = threading.Thread(target=self._read_loop, daemon=True)
                self.thread.start()
                logging.info(f"Robot serial connection established on {port}")
            except Exception as e:
                logging.warning(f"Failed to open serial port {port}: {e}")
    
    def _read_loop(self):
        """Background thread to read serial messages."""
        global robot_pose, robot_pose_lock
        
        while self.running and self.serial_conn:
            try:
                if self.serial_conn.in_waiting > 0:
                    line = self.serial_conn.readline().decode('utf-8', errors='ignore').strip()
                    if line:
                        self._parse_message(line)
            except Exception as e:
                logging.error(f"Serial read error: {e}")
                time.sleep(0.1)
    
    def _parse_message(self, message: str):
        """Parse robot pose message (POSE x y z or JSON)."""
        global robot_pose, robot_pose_lock
        
        try:
            # Try JSON format first
            if message.startswith('{'):
                data = json.loads(message)
                with robot_pose_lock:
                    robot_pose = {
                        "x": float(data.get("x", 0.0)),
                        "y": float(data.get("y", 0.0)),
                        "z": float(data.get("z", 0.0)),
                        "ts": int(time.time() * 1000)
                    }
            # Try POSE x y z format
            elif message.startswith("POSE"):
                parts = message.split()
                if len(parts) >= 4:
                    with robot_pose_lock:
                        robot_pose = {
                            "x": float(parts[1]),
                            "y": float(parts[2]),
                            "z": float(parts[3]),
                            "ts": int(time.time() * 1000)
                        }
        except Exception as e:
            logging.debug(f"Failed to parse robot message: {message}, error: {e}")
    
    def get_pose(self) -> Dict:
        """Get current robot pose (thread-safe)."""
        with robot_pose_lock:
            return robot_pose.copy()
    
    def close(self):
        """Close serial connection."""
        self.running = False
        if self.serial_conn:
            self.serial_conn.close()


def setup_camera(device: int, fps: int, exposure: Optional[int], gain: Optional[float]) -> cv2.VideoCapture:
    """
    Initialize camera with V4L2 backend and configure exposure/gain.
    
    Args:
        device: Camera device index (e.g., 0 for /dev/video0)
        fps: Target FPS
        exposure: Exposure value (optional)
        gain: Gain value (optional)
    
    Returns:
        Configured VideoCapture object
    """
    cap = cv2.VideoCapture(device, cv2.CAP_V4L2)
    
    if not cap.isOpened():
        raise RuntimeError(f"Failed to open camera device {device}")
    
    # Set resolution and FPS
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
    cap.set(cv2.CAP_PROP_FPS, fps)
    
    # Try to set exposure/gain via v4l2-ctl first (more reliable)
    device_path = f"/dev/video{device}"
    if exposure is not None:
        try:
            subprocess.run(
                ["v4l2-ctl", "-d", device_path, "-c", f"exposure={exposure}"],
                check=True, capture_output=True
            )
            logging.info(f"Set exposure to {exposure} via v4l2-ctl")
        except (subprocess.CalledProcessError, FileNotFoundError):
            # Fallback to OpenCV property
            cap.set(cv2.CAP_PROP_EXPOSURE, exposure)
            logging.info(f"Set exposure to {exposure} via OpenCV")
    
    if gain is not None:
        try:
            subprocess.run(
                ["v4l2-ctl", "-d", device_path, "-c", f"gain={int(gain * 100)}"],
                check=True, capture_output=True
            )
            logging.info(f"Set gain to {gain} via v4l2-ctl")
        except (subprocess.CalledProcessError, FileNotFoundError):
            cap.set(cv2.CAP_PROP_GAIN, gain)
            logging.info(f"Set gain to {gain} via OpenCV")
    
    # Warm up camera
    for _ in range(5):
        cap.read()
    
    return cap


def mouse_callback(event, x, y, flags, param):
    """Handle mouse events for annotation and calibration."""
    global annotation_bbox, annotation_start, annotation_mode, calibration_points
    
    if event == cv2.EVENT_LBUTTONDOWN:
        if annotation_mode:
            annotation_start = (x, y)
        else:
            # Calibration mode: record click point
            calibration_points.append((x, y))
            logging.info(f"Calibration point recorded: pixel=({x}, {y})")
    
    elif event == cv2.EVENT_MOUSEMOVE and flags == cv2.EVENT_FLAG_LBUTTON:
        if annotation_mode and annotation_start:
            x1, y1 = annotation_start
            annotation_bbox = [min(x1, x), min(y1, y), abs(x - x1), abs(y - y1)]
    
    elif event == cv2.EVENT_LBUTTONUP:
        if annotation_mode and annotation_start:
            x1, y1 = annotation_start
            annotation_bbox = [min(x1, x), min(y1, y), abs(x - x1), abs(y - y1)]
            annotation_start = None


def save_metadata(
    out_dir: Path,
    filename: str,
    frame_idx: int,
    timestamp_ms: int,
    device: str,
    exposure: Optional[int],
    gain: Optional[float],
    robot_pose: Dict,
    mode: str,
    bbox: Optional[List] = None,
    format_type: str = "json-per-image"
):
    """
    Save metadata for a captured frame.
    
    Args:
        out_dir: Output directory
        filename: Image filename
        frame_idx: Frame index
        timestamp_ms: Timestamp in milliseconds
        device: Camera device path
        exposure: Exposure value
        gain: Gain value
        robot_pose: Robot pose dictionary
        mode: Collection mode
        bbox: Optional bounding box [x, y, w, h]
        format_type: Metadata format ("json-per-image" or "csv")
    """
    metadata = {
        "filename": filename,
        "timestamp_ms": timestamp_ms,
        "frame_idx": frame_idx,
        "device": device,
        "exposure": exposure,
        "gain": gain,
        "robot_pose": robot_pose,
        "mode": mode,
    }
    
    if bbox:
        metadata["bbox_user"] = bbox
    
    if format_type == "json-per-image":
        # Save individual JSON file
        json_path = out_dir / "metadata" / f"{Path(filename).stem}.json"
        json_path.parent.mkdir(parents=True, exist_ok=True)
        with open(json_path, 'w') as f:
            json.dump(metadata, f, indent=2)
    else:
        # Append to CSV (create if doesn't exist)
        csv_path = out_dir / "metadata" / "metadata.csv"
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        
        file_exists = csv_path.exists()
        with open(csv_path, 'a') as f:
            if not file_exists:
                # Write header
                f.write("filename,timestamp_ms,frame_idx,device,exposure,gain,robot_x,robot_y,robot_z,robot_ts,mode,bbox_x,bbox_y,bbox_w,bbox_h\n")
            
            bbox_str = f"{bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]}" if bbox else ",,,"
            f.write(
                f"{filename},{timestamp_ms},{frame_idx},{device},{exposure},{gain},"
                f"{robot_pose['x']},{robot_pose['y']},{robot_pose['z']},{robot_pose['ts']},"
                f"{mode},{bbox_str}\n"
            )


def save_calibration_point(out_dir: Path, pixel_x: int, pixel_y: int, robot_pose: Dict):
    """Save a calibration point to CSV."""
    csv_path = out_dir / "calibration" / "calibration_points.csv"
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    
    file_exists = csv_path.exists()
    with open(csv_path, 'a') as f:
        if not file_exists:
            f.write("pixel_x,pixel_y,robot_x,robot_y,robot_z,timestamp\n")
        
        f.write(
            f"{pixel_x},{pixel_y},{robot_pose['x']},{robot_pose['y']},{robot_pose['z']},"
            f"{robot_pose['ts']}\n"
        )
    
    logging.info(f"Calibration point saved: pixel=({pixel_x}, {pixel_y}), robot=({robot_pose['x']}, {robot_pose['y']}, {robot_pose['z']})")


def upload_to_huggingface(local_dir: Path, repo_name: str):
    """
    Upload dataset to HuggingFace Hub.
    
    Args:
        local_dir: Local directory containing dataset
        repo_name: HuggingFace repository name (username/dataset)
    """
    try:
        from huggingface_hub import HfApi, Repository
        
        token = os.getenv("HF_TOKEN")
        if not token:
            logging.error("HF_TOKEN not found in environment. Set it in .env file or export it.")
            return False
        
        api = HfApi()
        
        # Create repo if it doesn't exist
        try:
            api.create_repo(repo_name, token=token, exist_ok=True, repo_type="dataset")
            logging.info(f"Repository {repo_name} ready")
        except Exception as e:
            logging.warning(f"Repository creation check: {e}")
        
        # Stage files in hf_upload directory
        hf_upload_dir = local_dir / "hf_upload"
        hf_upload_dir.mkdir(exist_ok=True)
        
        # Copy images, metadata, and calibration to staging area
        import shutil
        
        for subdir in ["images", "metadata", "calibration"]:
            src = local_dir / subdir
            if src.exists():
                dst = hf_upload_dir / subdir
                if dst.exists():
                    shutil.rmtree(dst)
                shutil.copytree(src, dst)
                logging.info(f"Staged {subdir} for upload")
        
        # Upload using Repository
        repo = Repository(
            local_dir=str(hf_upload_dir),
            clone_from=repo_name,
            token=token,
            repo_type="dataset"
        )
        
        repo.push_to_hub(
            commit_message=f"Dataset upload from Jetson at {datetime.now().isoformat()}"
        )
        
        logging.info(f"Successfully uploaded dataset to {repo_name}")
        return True
        
    except ImportError:
        logging.error("huggingface_hub not installed. Install with: pip install huggingface-hub")
        return False
    except Exception as e:
        logging.error(f"HuggingFace upload failed: {e}")
        return False


def main():
    """Main collection loop."""
    parser = argparse.ArgumentParser(
        description="Arducam dataset collection for NVIDIA Jetson",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter
    )
    
    parser.add_argument("--device", type=int, default=0, help="Camera device index")
    parser.add_argument("--out-dir", type=str, required=True, help="Output directory")
    parser.add_argument("--fps", type=int, default=30, help="Target FPS")
    parser.add_argument("--exposure", type=int, default=None, help="Exposure value")
    parser.add_argument("--gain", type=float, default=None, help="Gain value")
    parser.add_argument("--duration", type=float, default=None, help="Recording duration in seconds")
    parser.add_argument("--frames", type=int, default=None, help="Number of frames to capture")
    parser.add_argument("--mode", type=str, default="dataset", choices=["dataset", "calibration", "label-live"],
                       help="Collection mode")
    parser.add_argument("--serial-port", type=str, default=None, help="Robot serial port (e.g., /dev/ttyUSB0)")
    parser.add_argument("--crop", type=int, nargs=4, metavar=("X", "Y", "W", "H"), default=None,
                       help="Crop region: x y w h")
    parser.add_argument("--max-size", type=int, default=None, help="Max image dimension (resize if larger)")
    parser.add_argument("--format", type=str, default="jpg", choices=["jpg", "png"], help="Image format")
    parser.add_argument("--metadata-format", type=str, default="json-per-image",
                       choices=["json-per-image", "csv"], help="Metadata format")
    parser.add_argument("--show", action="store_true", help="Show preview window (default: True)")
    parser.add_argument("--no-show", dest="show", action="store_false", help="Hide preview window")
    parser.set_defaults(show=True)
    parser.add_argument("--annotate", action="store_true", help="Enable annotation mode")
    parser.add_argument("--hf-upload", action="store_true", help="Upload to HuggingFace after capture")
    parser.add_argument("--hf-repo", type=str, default=None, help="HuggingFace repo name (username/dataset)")
    
    args = parser.parse_args()
    
    # Setup logging
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "logs").mkdir(exist_ok=True)
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(out_dir / "logs" / "app.log"),
            logging.StreamHandler(sys.stdout)
        ]
    )
    
    logging.info("Starting Arducam dataset collection")
    logging.info(f"Arguments: {args}")
    
    # Validate arguments
    if args.duration is None and args.frames is None:
        logging.error("Must specify either --duration or --frames")
        return 1
    
    if args.hf_upload and not args.hf_repo:
        logging.error("--hf-repo required when --hf-upload is True")
        return 1
    
    # Setup robot serial connection
    robot_serial = RobotSerialReader(args.serial_port)
    
    # Setup camera
    try:
        cap = setup_camera(args.device, args.fps, args.exposure, args.gain)
        device_path = f"/dev/video{args.device}"
    except Exception as e:
        logging.error(f"Camera setup failed: {e}")
        return 1
    
    # Setup preview window
    if args.show:
        cv2.namedWindow("Arducam Capture", cv2.WINDOW_NORMAL)
        cv2.setMouseCallback("Arducam Capture", mouse_callback)
    
    # Initialize state
    global annotation_mode, calibration_points
    annotation_mode = args.annotate
    fps_monitor = FPSMonitor()
    frame_idx = 0
    start_time = time.time()
    stats = {"captured": 0, "dropped": 0, "errors": 0}
    
    # Create output directories
    (out_dir / "images").mkdir(exist_ok=True)
    (out_dir / "metadata").mkdir(exist_ok=True)
    (out_dir / "calibration").mkdir(exist_ok=True)
    
    logging.info("Starting capture loop...")
    
    try:
        while True:
            # Check termination conditions
            if args.duration and (time.time() - start_time) >= args.duration:
                break
            if args.frames and frame_idx >= args.frames:
                break
            
            # Read frame
            ret, frame = cap.read()
            if not ret:
                stats["errors"] += 1
                logging.warning(f"Failed to read frame {frame_idx}")
                time.sleep(0.01)
                continue
            
            fps_monitor.update()
            frame_idx += 1
            
            # Apply crop if specified
            if args.crop:
                x, y, w, h = args.crop
                frame = frame[y:y+h, x:x+w]
            
            # Resize if max-size specified
            if args.max_size:
                h, w = frame.shape[:2]
                if max(h, w) > args.max_size:
                    scale = args.max_size / max(h, w)
                    new_w, new_h = int(w * scale), int(h * scale)
                    frame = cv2.resize(frame, (new_w, new_h))
            
            # Handle calibration mode
            if args.mode == "calibration":
                # Wait for SPACE key to capture
                if args.show:
                    display_frame = frame.copy()
                    # Draw calibration points
                    for px, py in calibration_points:
                        cv2.circle(display_frame, (px, py), 5, (0, 255, 0), -1)
                    
                    cv2.putText(display_frame, "Press SPACE to capture calibration point",
                               (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                    cv2.imshow("Arducam Capture", display_frame)
                    
                    key = cv2.waitKey(1) & 0xFF
                    if key == ord(' '):
                        if calibration_points:
                            px, py = calibration_points[-1]
                            pose = robot_serial.get_pose()
                            save_calibration_point(out_dir, px, py, pose)
                            calibration_points = []  # Clear after saving
                        else:
                            logging.warning("No calibration point clicked yet")
                    elif key == ord('q'):
                        break
                continue
            
            # Save frame
            timestamp_ms = int(time.time() * 1000)
            filename = f"{timestamp_ms}_{frame_idx:06d}.{args.format}"
            filepath = out_dir / "images" / filename
            
            # Get current settings
            current_exposure = args.exposure or int(cap.get(cv2.CAP_PROP_EXPOSURE))
            current_gain = args.gain or cap.get(cv2.CAP_PROP_GAIN)
            
            # Save image
            if args.format == "jpg":
                cv2.imwrite(str(filepath), frame, [cv2.IMWRITE_JPEG_QUALITY, 95])
            else:
                cv2.imwrite(str(filepath), frame)
            
            # Get robot pose
            pose = robot_serial.get_pose()
            
            # Get annotation bbox if available
            global annotation_bbox
            bbox = annotation_bbox.copy() if annotation_bbox else None
            
            # Save metadata
            save_metadata(
                out_dir, f"images/{filename}", frame_idx, timestamp_ms,
                device_path, current_exposure, current_gain, pose, args.mode,
                bbox, args.metadata_format
            )
            
            stats["captured"] += 1
            annotation_bbox = None  # Clear after saving
            
            # Display preview
            if args.show:
                display_frame = frame.copy()
                
                # Draw overlay
                fps = fps_monitor.get_fps()
                overlay_text = [
                    f"FPS: {fps:.1f}",
                    f"Frame: {frame_idx}",
                    f"Exposure: {current_exposure}",
                    f"Gain: {current_gain:.2f}",
                    f"Robot: ({pose['x']:.2f}, {pose['y']:.2f}, {pose['z']:.2f})",
                    f"Captured: {stats['captured']}"
                ]
                
                y_offset = 25
                for i, text in enumerate(overlay_text):
                    cv2.putText(display_frame, text, (10, y_offset + i * 25),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
                
                # Draw bounding box if annotation mode
                if bbox:
                    x, y, w, h = bbox
                    cv2.rectangle(display_frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
                
                cv2.imshow("Arducam Capture", display_frame)
                
                key = cv2.waitKey(1) & 0xFF
                if key == ord('q'):
                    break
            
            # Maintain target FPS
            target_delay = 1.0 / args.fps
            elapsed = time.time() - start_time
            expected_frames = int(elapsed * args.fps)
            if frame_idx < expected_frames - 1:
                stats["dropped"] += 1
    
    except KeyboardInterrupt:
        logging.info("Interrupted by user")
    except Exception as e:
        logging.error(f"Unexpected error: {e}", exc_info=True)
    finally:
        # Cleanup
        cap.release()
        robot_serial.close()
        if args.show:
            cv2.destroyAllWindows()
        
        # Print statistics
        elapsed = time.time() - start_time
        actual_fps = stats["captured"] / elapsed if elapsed > 0 else 0
        logging.info("=" * 50)
        logging.info("Capture Statistics:")
        logging.info(f"  Frames captured: {stats['captured']}")
        logging.info(f"  Frames dropped: {stats['dropped']}")
        logging.info(f"  Errors: {stats['errors']}")
        logging.info(f"  Duration: {elapsed:.2f}s")
        logging.info(f"  Actual FPS: {actual_fps:.2f}")
        logging.info(f"  Target FPS: {args.fps}")
        logging.info(f"  Output directory: {out_dir}")
        logging.info("=" * 50)
        
        # Upload to HuggingFace if requested
        if args.hf_upload:
            logging.info("Uploading to HuggingFace...")
            upload_to_huggingface(out_dir, args.hf_repo)
    
    return 0


if __name__ == "__main__":
    sys.exit(main())















