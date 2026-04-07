#!/usr/bin/env python3
"""
Manual Calibration Script A2 - Advanced & Robust
==================================================
Enhanced version with improved error handling, user experience, and robustness.

WORKFLOW:
1. Camera shows LIVE FEED immediately
2. You see the conveyor in real-time
3. Instructions overlay on video
4. Move robot → Mark position → Click on video → Confirm
5. Repeat for 4-6 points
6. Automatic backup of existing calibration
7. Enhanced validation and error reporting
"""

import cv2
import numpy as np
import yaml
import depthai as dai
from pathlib import Path
from datetime import datetime
import time
import sys
import shutil


class ManualCalibratorA2:
    """Advanced manual calibration with live video preview and robust error handling"""
    
    def __init__(self, config: dict):
        self.config = config
        self.camera_config = config.get('camera', {})
        self.calib_config = config.get('calibration', {})
        self.robot_config = config.get('robot', {})
        
        # Calibration state
        self.calibration_points = []
        self.clicked_point = None
        self.current_step = 0
        
        # Get Z height from config (default -60)
        self.pick_z_height = self.robot_config.get('pick_z_height', -60.0)
        
        # Predefined calibration points
        self.points_to_calibrate = [
            (0.0, 0.0, "Center/Origin"),
            (-50.0, 0.0, "Left"),
            (50.0, 0.0, "Right"),
            (0.0, -50.0, "Forward"),
            (0.0, 50.0, "Backward [Optional]"),
            (30.0, -30.0, "Diagonal [Optional]"),
        ]
        
        # Camera
        self.device = None
        self.pipeline = None
        self.camera = None
        self.video_queue = None
        
        # UI state
        self.mode = "PREVIEW"  # PREVIEW, MARKING, CALCULATING
        self.status_msg = "Starting..."
        self.last_error = None
        self.frame_count = 0
        self.fps = 0
        self.last_fps_time = time.time()
        
        # Validation settings
        self.min_points_required = 4
        self.max_reprojection_error = self.calib_config.get('validation', {}).get('max_reprojection_error', 5.0)
        
        print("\n" + "="*70)
        print("MANUAL CALIBRATION A2 - Advanced & Robust")
        print("="*70)
        print("\nEnhanced features:")
        print("  • Better error handling and recovery")
        print("  • Automatic backup of existing calibration")
        print("  • Undo functionality")
        print("  • FPS display and performance monitoring")
        print(f"  • Z height: {self.pick_z_height} mm (constant - this is correct!)")
        print()
    
    def validate_config(self):
        """Validate configuration before starting"""
        errors = []
        warnings = []
        
        if not self.camera_config:
            errors.append("Missing 'camera' section in config")
        else:
            if 'socket' not in self.camera_config:
                warnings.append("Camera socket not specified, using default CAM_A")
        
        if not self.calib_config:
            errors.append("Missing 'calibration' section in config")
        else:
            calibration_file = self.calib_config.get('calibration_file', 'calibration.yaml')
            calib_path = Path(calibration_file)
            if calib_path.parent and not calib_path.parent.exists():
                try:
                    calib_path.parent.mkdir(parents=True, exist_ok=True)
                except Exception as e:
                    errors.append(f"Cannot create calibration directory: {e}")
        
        if warnings:
            print("⚠ Configuration warnings:")
            for warning in warnings:
                print(f"  - {warning}")
            print()
        
        if errors:
            print("✗ Configuration errors:")
            for error in errors:
                print(f"  - {error}")
            return False
        
        return True
    
    def initialize_camera(self):
        """Initialize OAK-D Lite camera with enhanced error handling"""
        print("Initializing camera...")
        
        try:
            # Check if device is available
            try:
                devices = dai.Device.getAllAvailableDevices()
                if not devices:
                    print("✗ No OAK-D devices found. Please check:")
                    print("  1. Camera is connected via USB")
                    print("  2. USB cable supports data transfer (not just power)")
                    print("  3. Camera drivers are installed")
                    return False
                print(f"✓ Found {len(devices)} OAK-D device(s)")
            except AttributeError:
                # Older depthai versions might not have this method
                pass
            
            # Create device and pipeline (modern API)
            self.device = dai.Device()
            self.pipeline = dai.Pipeline(self.device)
            
            # Get camera socket
            socket_name = self.camera_config.get('socket', 'CAM_A')
            try:
                camera_socket = getattr(dai.CameraBoardSocket, socket_name)
            except AttributeError:
                print(f"✗ Invalid camera socket: {socket_name}")
                print(f"  Valid options: CAM_A, CAM_B, CAM_C, CAM_D")
                return False
            
            # Create camera node
            self.camera = self.pipeline.create(dai.node.Camera).build(camera_socket)
            
            # Configure camera for better reliability
            try:
                self.camera.setResolution(dai.ColorCameraProperties.SensorResolution.THE_12_MP)
                self.camera.setColorOrder(dai.ColorCameraProperties.ColorOrder.BGR)
                self.camera.setFps(30)
            except:
                # Some settings might not be available in all versions
                pass
            
            # Create output queue with non-blocking option
            try:
                self.video_queue = self.camera.requestFullResolutionOutput().createOutputQueue(
                    maxSize=4, blocking=False
                )
            except:
                # Fallback to blocking queue
                self.video_queue = self.camera.requestFullResolutionOutput().createOutputQueue()
            
            # Start pipeline
            self.pipeline.start()
            
            # Wait for camera to stabilize
            print("  Waiting for camera to stabilize...")
            time.sleep(1.0)
            
            # Test frame capture
            test_frame = self.get_frame(timeout_ms=3000)
            if test_frame is None or test_frame.size == 0:
                print("✗ Camera initialized but cannot capture frames")
                return False
            
            print(f"✓ Camera ready! Frame size: {test_frame.shape[1]}x{test_frame.shape[0]}")
            print()
            return True
            
        except dai.DeviceException as e:
            print(f"✗ Camera device error: {e}")
            print("  This usually means:")
            print("  - Camera is already in use by another program")
            print("  - USB connection issue")
            print("  - Camera firmware needs update")
            return False
        except Exception as e:
            print(f"✗ Camera initialization failed: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def get_frame(self, timeout_ms=5000):
        """Get frame from camera with timeout handling"""
        try:
            if self.video_queue is None:
                return None
            
            # Try non-blocking get first
            if hasattr(self.video_queue, 'tryGet'):
                video_in = self.video_queue.tryGet(timeout=dai.Millis(timeout_ms))
                if video_in is None:
                    return None
            else:
                # Fallback to blocking get
                video_in = self.video_queue.get()
            
            frame = video_in.getCvFrame()
            return frame
        except Exception as e:
            self.last_error = f"Frame capture error: {e}"
            return None
    
    def mouse_callback(self, event, x, y, flags, param):
        """Handle mouse clicks with validation"""
        if event == cv2.EVENT_LBUTTONDOWN:
            if self.mode == "MARKING":
                # Validate click is within frame bounds
                if hasattr(self, '_last_frame'):
                    h, w = self._last_frame.shape[:2]
                    if 0 <= x < w and 0 <= y < h:
                        self.clicked_point = (x, y)
                        print(f"  ✓ Clicked: ({x}, {y})")
                    else:
                        print(f"  ⚠ Click out of bounds: ({x}, {y})")
                else:
                    self.clicked_point = (x, y)
                    print(f"  ✓ Clicked: ({x}, {y})")
    
    def draw_ui(self, frame):
        """Draw UI overlay on frame with enhanced visuals"""
        if frame is None or frame.size == 0:
            # Create placeholder frame if camera fails
            frame = np.zeros((480, 640, 3), dtype=np.uint8)
            cv2.putText(frame, "Camera Error - Check Connection", (50, 240),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
            if self.last_error:
                cv2.putText(frame, self.last_error[:50], (50, 280),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 1)
            return frame
        
        self._last_frame = frame  # Store for mouse callback validation
        display = frame.copy()
        h, w = display.shape[:2]
        
        # Draw existing calibration points with enhanced visualization
        for i, (px, py, rx, ry, desc) in enumerate(self.calibration_points):
            # Color code: green for required points, cyan for optional
            color = (0, 255, 0) if i < self.min_points_required else (0, 255, 255)
            cv2.circle(display, (int(px), int(py)), 10, color, -1)
            cv2.circle(display, (int(px), int(py)), 15, color, 2)
            cv2.putText(display, f"P{i+1}", (int(px)+18, int(py)-18),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
            # Show robot coordinates
            cv2.putText(display, f"({rx:.0f},{ry:.0f})", (int(px)+18, int(py)+8),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
        
        # Draw current clicked point
        if self.clicked_point and self.mode == "MARKING":
            px, py = self.clicked_point
            cv2.circle(display, (px, py), 18, (0, 165, 255), 3)
            cv2.circle(display, (px, py), 6, (0, 165, 255), -1)
            cv2.putText(display, f"({px}, {py})", (px+25, py-25),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 165, 255), 2)
        
        # Draw semi-transparent overlay for instructions
        overlay = display.copy()
        
        if self.mode == "PREVIEW":
            cv2.rectangle(overlay, (0, 0), (w, 130), (40, 40, 40), -1)
            cv2.rectangle(overlay, (0, h-110), (w, h), (40, 40, 40), -1)
        elif self.mode == "MARKING":
            cv2.rectangle(overlay, (0, 0), (w, 190), (40, 40, 40), -1)
            cv2.rectangle(overlay, (0, h-130), (w, h), (40, 40, 40), -1)
        
        cv2.addWeighted(overlay, 0.7, display, 0.3, 0, display)
        
        # Draw text based on mode
        if self.mode == "PREVIEW":
            self._draw_preview_ui(display, w, h)
        elif self.mode == "MARKING":
            self._draw_marking_ui(display, w, h)
        elif self.mode == "CALCULATING":
            self._draw_calculating_ui(display, w, h)
        
        # Show FPS
        cv2.putText(display, f"FPS: {self.fps}", (w-120, 30),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        
        # Show error message if any
        if self.last_error:
            cv2.putText(display, f"ERROR: {self.last_error[:40]}", (20, h-20),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
        
        return display
    
    def _draw_preview_ui(self, display, w, h):
        """Draw preview mode UI"""
        cv2.putText(display, "MANUAL CALIBRATION A2 - Live Preview",
                   (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 3)
        
        # Status with color coding
        num_points = len(self.calibration_points)
        if num_points < self.min_points_required:
            color = (0, 165, 255)  # Orange
            status = f"Points: {num_points}/{self.min_points_required} minimum ({len(self.points_to_calibrate)} total)"
        else:
            color = (0, 255, 0)  # Green
            status = f"Points: {num_points}/{len(self.points_to_calibrate)} (Ready to calculate!)"
        
        cv2.putText(display, status,
                   (20, 85), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
        
        # Instructions at bottom
        if num_points < len(self.points_to_calibrate):
            rx, ry, desc = self.points_to_calibrate[num_points]
            cv2.putText(display, f"Next: {desc} at ({rx:.0f}, {ry:.0f}) mm",
                       (20, h-70), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 0), 2)
            cv2.putText(display, "Press 'n' when robot positioned | 'u' to undo | 'q' to quit | 'h' for help",
                       (20, h-30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        else:
            cv2.putText(display, "All points collected! Press 'c' to calculate calibration",
                       (20, h-50), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0), 2)
            cv2.putText(display, "Press 'u' to undo last point | 'q' to quit",
                       (20, h-20), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    
    def _draw_marking_ui(self, display, w, h):
        """Draw marking mode UI"""
        rx, ry, desc = self.points_to_calibrate[self.current_step]
        
        cv2.putText(display, f"MARK POINT: {desc}",
                   (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 0), 3)
        
        cv2.putText(display, f"Robot Position: IK [{rx:.0f}, {ry:.0f}, {self.pick_z_height:.0f}]",
                   (20, 85), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
        
        cv2.putText(display, "1. Move robot to position above",
                   (20, 125), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (200, 200, 200), 2)
        cv2.putText(display, "2. Mark gripper position (tape/pen)",
                   (20, 155), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (200, 200, 200), 2)
        cv2.putText(display, "3. Move robot to home, then click on mark",
                   (20, 180), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (200, 200, 200), 2)
        
        # Bottom instructions
        if self.clicked_point:
            cv2.putText(display, "Press 'c' to CONFIRM | 'r' to re-mark | 'q' to cancel",
                       (20, h-80), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
        else:
            cv2.putText(display, "Click on the marked point in video",
                       (20, h-80), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
        
        is_optional = "Optional" in desc
        skip_text = "'s' to SKIP (optional) | " if is_optional else ""
        cv2.putText(display, f"{skip_text}'q' to quit | 'h' for help",
                   (20, h-30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (150, 150, 150), 2)
    
    def _draw_calculating_ui(self, display, w, h):
        """Draw calculation mode UI"""
        cv2.putText(display, "Calculating homography...",
                   (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 255, 255), 3)
        cv2.putText(display, "Please wait...",
                   (20, 80), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    
    def run_preview_mode(self):
        """Run preview mode - shows live feed, waits for 'n' to start marking"""
        self.mode = "PREVIEW"
        self.last_error = None
        
        window_name = "Manual Calibration A2 - Live Preview"
        cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
        cv2.setMouseCallback(window_name, self.mouse_callback)
        
        print("\n" + "="*70)
        print("LIVE CAMERA PREVIEW")
        print("="*70)
        print("\nYou should see the camera feed now!")
        print()
        
        if len(self.calibration_points) < len(self.points_to_calibrate):
            rx, ry, desc = self.points_to_calibrate[len(self.calibration_points)]
            print(f"Next point: {desc}")
            print(f"  1. Move robot: IK [{rx:.0f}, {ry:.0f}, {self.pick_z_height:.0f}]")
            print(f"  2. Mark gripper position with tape/pen")
            print(f"  3. Move robot to home")
            print(f"  4. Press 'n' when mark is visible")
            print()
        
        while True:
            frame = self.get_frame()
            if frame is None:
                # Show error but keep trying
                if self.frame_count % 30 == 0:  # Print every ~1 second
                    print("⚠ Waiting for camera frame...")
                time.sleep(0.1)
                continue
            
            display = self.draw_ui(frame)
            
            # Calculate FPS
            self.frame_count += 1
            if time.time() - self.last_fps_time >= 1.0:
                self.fps = self.frame_count
                self.frame_count = 0
                self.last_fps_time = time.time()
            
            cv2.imshow(window_name, display)
            
            key = cv2.waitKey(1) & 0xFF
            
            if key == ord('n'):
                if len(self.calibration_points) < len(self.points_to_calibrate):
                    return "MARK"
                else:
                    print("  All points already collected!")
            
            elif key == ord('c'):
                if len(self.calibration_points) >= self.min_points_required:
                    return "CALCULATE"
                else:
                    print(f"  Need at least {self.min_points_required} points! (have {len(self.calibration_points)})")
            
            elif key == ord('u'):
                # Undo last point
                if self.calibration_points:
                    removed = self.calibration_points.pop()
                    print(f"  ✓ Undone: {removed[4]}")
                else:
                    print("  No points to undo")
            
            elif key == ord('q'):
                return "QUIT"
            
            elif key == ord('h'):
                self.print_help()
            
            elif key == 27:  # ESC key
                return "QUIT"
    
    def run_marking_mode(self):
        """Run marking mode - click to mark point"""
        self.mode = "MARKING"
        self.clicked_point = None
        self.current_step = len(self.calibration_points)
        self.last_error = None
        
        if self.current_step >= len(self.points_to_calibrate):
            return "PREVIEW"
        
        rx, ry, desc = self.points_to_calibrate[self.current_step]
        is_optional = "Optional" in desc
        
        print("\n" + "-"*70)
        print(f"MARKING POINT {self.current_step + 1}: {desc}")
        print("-"*70)
        print(f"Robot position: IK [{rx:.0f}, {ry:.0f}, {self.pick_z_height:.0f}]")
        print("\nClick on the marked point in the video window")
        print("  'c' = confirm point")
        print("  'r' = reset (re-click)")
        if is_optional:
            print("  's' = skip this point")
        print("  'q' = cancel calibration")
        print()
        
        window_name = "Manual Calibration A2 - Live Preview"
        
        while True:
            frame = self.get_frame()
            if frame is None:
                time.sleep(0.1)
                continue
            
            display = self.draw_ui(frame)
            
            # Calculate FPS
            self.frame_count += 1
            if time.time() - self.last_fps_time >= 1.0:
                self.fps = self.frame_count
                self.frame_count = 0
                self.last_fps_time = time.time()
            
            cv2.imshow(window_name, display)
            
            key = cv2.waitKey(1) & 0xFF
            
            if key == ord('c') and self.clicked_point:
                px, py = self.clicked_point
                self.calibration_points.append((px, py, rx, ry, desc))
                print(f"  ✓ Point saved: Pixel({px}, {py}) → Robot({rx:.0f}, {ry:.0f})")
                print(f"  Total points: {len(self.calibration_points)}")
                return "PREVIEW"
            
            elif key == ord('r'):
                self.clicked_point = None
                print("  Point reset, click again...")
            
            elif key == ord('s') and is_optional:
                print(f"  Skipped: {desc}")
                return "PREVIEW"
            
            elif key == ord('q'):
                return "QUIT"
            
            elif key == 27:  # ESC
                return "QUIT"
    
    def calculate_homography(self):
        """Calculate and save homography with enhanced validation"""
        self.mode = "CALCULATING"
        
        print("\n" + "="*70)
        print("CALCULATING HOMOGRAPHY")
        print("="*70)
        
        if len(self.calibration_points) < self.min_points_required:
            print(f"✗ Need at least {self.min_points_required} points!")
            return False
        
        # Prepare point arrays
        pixel_points = []
        robot_points = []
        
        for px, py, rx, ry, desc in self.calibration_points:
            pixel_points.append([px, py])
            robot_points.append([rx, ry])
        
        pixel_points = np.array(pixel_points, dtype=np.float32)
        robot_points = np.array(robot_points, dtype=np.float32)
        
        print(f"\nUsing {len(self.calibration_points)} calibration points")
        
        # Calculate homography with RANSAC
        try:
            H, mask = cv2.findHomography(pixel_points, robot_points, 
                                        cv2.RANSAC, 
                                        ransacReprojThreshold=5.0)
            
            if H is None:
                print("✗ Failed to calculate homography matrix!")
                return False
            
            # Check for outliers
            if mask is not None:
                inliers = np.sum(mask)
                outliers = len(mask) - inliers
                if outliers > 0:
                    print(f"⚠ Warning: {outliers} outlier point(s) detected and excluded")
                    print(f"  Using {inliers} inlier points for calibration")
        except Exception as e:
            print(f"✗ Error calculating homography: {e}")
            import traceback
            traceback.print_exc()
            return False
        
        print("\n✓ Homography matrix calculated:")
        print(H)
        
        # Calculate reprojection error
        total_error = 0.0
        max_error = 0.0
        errors = []
        
        print("\n" + "-"*70)
        print("Reprojection Error Analysis:")
        print("-"*70)
        
        for i, (px, py, rx, ry, desc) in enumerate(self.calibration_points):
            point = np.array([[px], [py], [1.0]], dtype=np.float32)
            transformed = H @ point
            calc_rx = float(transformed[0, 0] / transformed[2, 0])
            calc_ry = float(transformed[1, 0] / transformed[2, 0])
            
            error = np.sqrt((calc_rx - rx)**2 + (calc_ry - ry)**2)
            total_error += error
            max_error = max(max_error, error)
            errors.append((desc, error))
            
            status = "✓" if error < 2.0 else "⚠" if error < 5.0 else "✗"
            print(f"{status} {i+1}. {desc:<20} Expected: ({rx:6.1f}, {ry:6.1f}) | "
                  f"Got: ({calc_rx:6.2f}, {calc_ry:6.2f}) | Error: {error:.3f} mm")
        
        avg_error = total_error / len(self.calibration_points)
        print("-"*70)
        print(f"Average Reprojection Error: {avg_error:.3f} mm")
        print(f"Maximum Reprojection Error: {max_error:.3f} mm")
        
        # Validation
        if avg_error < 2.0:
            print("✓✓✓ EXCELLENT calibration accuracy (<2mm)")
        elif avg_error < 5.0:
            print("✓ GOOD calibration accuracy (<5mm)")
        else:
            print("⚠ WARNING: High error (>5mm) - consider recalibrating")
        
        if avg_error > self.max_reprojection_error:
            print(f"\n⚠ Average error ({avg_error:.3f} mm) exceeds threshold ({self.max_reprojection_error} mm)")
            response = input("  Save anyway? (y/n): ").strip().lower()
            if response != 'y':
                print("  Calibration not saved. Please recalibrate.")
                return False
        
        # Save
        if self.save_calibration(H, avg_error):
            return True
        else:
            return False
    
    def save_calibration(self, H: np.ndarray, avg_error: float):
        """Save calibration to YAML with automatic backup"""
        print("\n" + "="*70)
        print("SAVING CALIBRATION")
        print("="*70)
        
        calibration_file = self.calib_config.get('calibration_file', 'calibration.yaml')
        calib_path = Path(calibration_file)
        
        # Create backup if file exists
        if calib_path.exists():
            backup_file = str(calib_path) + f".backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            try:
                shutil.copy2(calibration_file, backup_file)
                print(f"✓ Created backup: {backup_file}")
            except Exception as e:
                print(f"⚠ Could not create backup: {e}")
        
        calib_data = {
            'homography_matrix': H.tolist(),
            'metadata': {
                'calibration_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'method': 'manual_4_point_A2',
                'camera_type': self.camera_config.get('type', 'OAK-D Lite'),
                'num_points': len(self.calibration_points),
                'origin_pixel': self.calib_config.get('origin_pixel', [1005, 676]),
                'pick_z_height': self.pick_z_height,
                'avg_reprojection_error': float(avg_error),
            },
            'calibration_points': [
                {
                    'pixel': [float(px), float(py)],
                    'robot': [float(rx), float(ry)],
                    'description': desc
                }
                for px, py, rx, ry, desc in self.calibration_points
            ]
        }
        
        try:
            with open(calibration_file, 'w') as f:
                yaml.dump(calib_data, f, default_flow_style=False, sort_keys=False)
            
            print(f"\n✓ Calibration saved to: {calibration_file}")
            print(f"  Points used: {len(self.calibration_points)}")
            print(f"  Average error: {avg_error:.3f} mm")
            print("="*70)
            return True
        except Exception as e:
            print(f"\n✗ Failed to save calibration: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def print_help(self):
        """Print comprehensive help"""
        print("\n" + "="*70)
        print("KEYBOARD CONTROLS - Manual Calibration A2")
        print("="*70)
        print("\nPreview Mode:")
        print("  'n' = Start marking next point")
        print("  'c' = Calculate calibration (when ≥4 points collected)")
        print("  'u' = Undo last point")
        print("  'h' = Show this help")
        print("  'q' or ESC = Quit")
        print("\nMarking Mode:")
        print("  Click mouse = Mark point position")
        print("  'c' = Confirm marked point")
        print("  'r' = Reset (re-click)")
        print("  's' = Skip optional point")
        print("  'q' or ESC = Cancel")
        print("\nTips:")
        print("  - All calibration points use the same Z height (this is correct!)")
        print("  - Mark points clearly with tape or pen")
        print("  - Ensure good lighting for accurate clicking")
        print("  - At least 4 points required, more points = better accuracy")
        print("  - Automatic backup is created before overwriting existing calibration")
        print("="*70 + "\n")
    
    def run(self):
        """Main workflow with enhanced error handling"""
        try:
            # Validate config first
            if not self.validate_config():
                return False
            
            # Initialize
            if not self.initialize_camera():
                print("\n✗ Cannot proceed without camera. Exiting.")
                return False
            
            # Print initial help
            self.print_help()
            
            # Main state machine
            state = "PREVIEW"
            
            while True:
                try:
                    if state == "PREVIEW":
                        state = self.run_preview_mode()
                    
                    elif state == "MARK":
                        state = self.run_marking_mode()
                    
                    elif state == "CALCULATE":
                        if len(self.calibration_points) >= self.min_points_required:
                            success = self.calculate_homography()
                            
                            if success:
                                print("\n" + "="*70)
                                print("✓✓✓ CALIBRATION COMPLETE ✓✓✓")
                                print("="*70)
                                print("\nNext steps:")
                                print("  1. Test: python3 test_calibration.py")
                                print("  2. Run: python3 integrated_pick_place.py")
                                print("="*70 + "\n")
                                
                                return True
                            else:
                                print("\n⚠ Calibration calculation failed. You can:")
                                print("  - Press 'u' to undo points and try again")
                                print("  - Press 'n' to add more points")
                                print("  - Press 'q' to quit and recalibrate later")
                                state = "PREVIEW"
                        else:
                            print(f"  Need at least {self.min_points_required} points! (have {len(self.calibration_points)})")
                            state = "PREVIEW"
                    
                    elif state == "QUIT":
                        print("\n✗ Calibration cancelled")
                        return False
                
                except Exception as e:
                    print(f"\n⚠ Error in state '{state}': {e}")
                    import traceback
                    traceback.print_exc()
                    self.last_error = str(e)
                    # Try to recover
                    if state == "MARK":
                        state = "PREVIEW"
                    time.sleep(1)
        
        except KeyboardInterrupt:
            print("\n\n✗ Calibration cancelled by user")
            return False
        
        except Exception as e:
            print(f"\n✗ Calibration error: {e}")
            import traceback
            traceback.print_exc()
            return False
        
        finally:
            # Cleanup
            self.cleanup()
    
    def cleanup(self):
        """Clean up resources"""
        print("\nCleaning up...")
        if self.pipeline and hasattr(self.pipeline, 'stop'):
            try:
                self.pipeline.stop()
            except:
                pass
        if self.device:
            try:
                self.device.close()
            except:
                pass
        cv2.destroyAllWindows()
        print("✓ Cleanup complete")


def main():
    """Main entry point with enhanced error handling"""
    print("\n" + "="*70)
    print("MANUAL CALIBRATION A2 - Advanced & Robust")
    print("="*70)
    
    # Load config
    config_file = "config.yaml"
    if not Path(config_file).exists():
        print(f"✗ Config file not found: {config_file}")
        print(f"  Please ensure config.yaml exists in the current directory")
        return 1
    
    try:
        with open(config_file, 'r') as f:
            config = yaml.safe_load(f)
    except Exception as e:
        print(f"✗ Failed to load config file: {e}")
        return 1
    
    if not config:
        print(f"✗ Config file is empty or invalid")
        return 1
    
    # Create calibrator
    try:
        calibrator = ManualCalibratorA2(config)
    except Exception as e:
        print(f"✗ Failed to initialize calibrator: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    # Run
    success = calibrator.run()
    
    if success:
        print("\n✓ Calibration successful!")
        return 0
    else:
        print("\n✗ Calibration failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())











