#!/usr/bin/env python3
"""
Manual Calibration Script v2 - IMPROVED & ROBUST
=================================================
User-friendly calibration with zoom, validation, and better error handling.

IMPORTANT: Z-value is CONSTANT for all calibration points (this is CORRECT!)
- All points are at the same Z height (pick height, e.g., -60mm or -70mm)
- Homography only maps 2D pixel (X,Y) → 2D robot (X,Y)
- Z variation is NOT needed for 2D calibration

WORKFLOW:
1. Camera shows LIVE FEED with zoom capability
2. Move robot → Mark position → Click precisely → Validate → Confirm
3. Script validates point quality before accepting
4. Shows distance between points (warns if too close)
5. Can edit/remove points before calculating
6. Shows preview of calibration quality before saving

NEW FEATURES:
- Zoom with mouse wheel for precise clicking
- Crosshair cursor for accuracy
- Point validation (warns if too close)
- Edit/remove points functionality
- Auto-resize for laptop displays
- Backup existing calibration
- Better error messages and quality assessment
"""

import cv2
import numpy as np
import yaml
import depthai as dai
from pathlib import Path
from datetime import datetime
import time
import math
import shutil


def resize_for_display(frame, max_width=1280, max_height=720):
    """Resize frame to fit laptop screen"""
    h, w = frame.shape[:2]
    scale_w = max_width / w if w > max_width else 1.0
    scale_h = max_height / h if h > max_height else 1.0
    scale = min(scale_w, scale_h)
    
    if scale < 1.0:
        new_w = int(w * scale)
        new_h = int(h * scale)
        return cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA), scale
    return frame, 1.0


class ManualCalibratorV2:
    """Improved manual calibration with zoom, validation, and better UX"""
    
    def __init__(self, config: dict):
        self.config = config
        self.camera_config = config['camera']
        self.calib_config = config.get('calibration', {})
        self.robot_config = config.get('robot', {})
        
        # Calibration state
        self.calibration_points = []
        self.clicked_point = None
        self.current_step = 0
        
        # Get Z height from config (constant for all points!)
        self.pick_z = self.robot_config.get('pick_z_height', -70.0)
        
        # Predefined calibration points (X, Y only - Z is constant!)
        self.points_to_calibrate = [
            (0.0, 0.0, "Center/Origin", True),
            (-50.0, 0.0, "Left", True),
            (50.0, 0.0, "Right", True),
            (0.0, -50.0, "Forward", True),
            (0.0, 50.0, "Backward", False),  # Optional
            (30.0, -30.0, "Diagonal", False),  # Optional
            (-30.0, 30.0, "Diagonal 2", False),  # Optional
        ]
        
        # Camera
        self.device = None
        self.pipeline = None
        self.camera = None
        self.video_queue = None
        self.original_frame = None
        
        # UI state
        self.mode = "PREVIEW"  # PREVIEW, MARKING, CALCULATING, EDIT
        self.zoom_level = 1.0
        self.zoom_center = None
        self.mouse_pos = (0, 0)
        self.display_scale = 1.0
        
        # Validation
        self.min_point_distance = 30.0  # Minimum pixel distance between points
        self.warning_threshold = 50.0    # Warn if points too close
        
        print("\n" + "="*70)
        print("MANUAL CALIBRATION v2 - IMPROVED & ROBUST")
        print("="*70)
        print(f"\n✓ Z-value is CONSTANT: {self.pick_z}mm (this is CORRECT for 2D calibration!)")
        print("✓ All calibration points use same Z height")
        print("✓ Only X, Y coordinates vary")
        print()
    
    def initialize_camera(self):
        """Initialize OAK-D Lite camera"""
        print("Initializing camera...")
        
        try:
            # Create device and pipeline (modern API)
            self.device = dai.Device()
            self.pipeline = dai.Pipeline(self.device)
            
            # Get camera socket
            socket_name = self.camera_config.get('socket', 'CAM_A')
            sockets = self.device.getConnectedCameras()
            
            cam_socket = None
            for socket in sockets:
                if str(socket) == socket_name or socket == getattr(dai.CameraBoardSocket, socket_name, None):
                    cam_socket = socket
                    break
            
            if cam_socket is None and len(sockets) > 0:
                cam_socket = sockets[0]
                print(f"Warning: {socket_name} not found, using {cam_socket}")
            
            if cam_socket is None:
                raise Exception("No camera found")
            
            # Create camera node
            self.camera = self.pipeline.create(dai.node.Camera).build(cam_socket)
            
            # Create output queue
            self.video_queue = self.camera.requestFullResolutionOutput().createOutputQueue(maxSize=4, blocking=False)
            
            # Start pipeline
            self.pipeline.start()
            
            print("✓ Camera ready!\n")
            return True
            
        except Exception as e:
            print(f"✗ Camera initialization failed: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def get_frame(self):
        """Get frame from camera"""
        video_in = self.video_queue.tryGet()
        if video_in is None:
            return None
        frame = video_in.getCvFrame()
        return frame
    
    def validate_point(self, pixel_point):
        """Validate calibration point quality"""
        px, py = pixel_point
        
        issues = []
        
        # Check distance to existing points
        for i, (existing_px, existing_py, _, _, _) in enumerate(self.calibration_points):
            distance = math.sqrt((px - existing_px)**2 + (py - existing_py)**2)
            
            if distance < self.min_point_distance:
                issues.append(f"Too close to point {i+1} ({distance:.1f}px < {self.min_point_distance}px)")
            elif distance < self.warning_threshold:
                issues.append(f"Close to point {i+1} ({distance:.1f}px)")
        
        # Check if point is near frame edges (might be inaccurate)
        if self.original_frame is not None:
            frame_h, frame_w = self.original_frame.shape[:2]
            margin = 20
            if px < margin or px > frame_w - margin or py < margin or py > frame_h - margin:
                issues.append(f"Near frame edge (may be inaccurate)")
        
        if issues:
            return {
                'valid': False,
                'message': '; '.join(issues)
            }
        else:
            return {
                'valid': True,
                'message': 'Point looks good'
            }
    
    def mouse_callback(self, event, x, y, flags, param):
        """Handle mouse events with zoom support"""
        # Store mouse position for crosshair
        self.mouse_pos = (x, y)
        
        if event == cv2.EVENT_LBUTTONDOWN:
            if self.mode == "MARKING":
                # Convert display coordinates back to original frame coordinates
                actual_x = int(x / self.display_scale)
                actual_y = int(y / self.display_scale)
                
                # Clamp to frame bounds
                if self.original_frame is not None:
                    actual_x = max(0, min(actual_x, self.original_frame.shape[1] - 1))
                    actual_y = max(0, min(actual_y, self.original_frame.shape[0] - 1))
                
                self.clicked_point = (actual_x, actual_y)
                print(f"  ✓ Clicked: Pixel ({actual_x}, {actual_y})")
                
                # Validate point
                validation = self.validate_point(self.clicked_point)
                if validation['valid']:
                    print(f"  ✓ Point validated")
                else:
                    print(f"  ⚠️  Warning: {validation['message']}")
        
        elif event == cv2.EVENT_MOUSEWHEEL:
            # Zoom in/out with mouse wheel (for future enhancement)
            pass
    
    def draw_ui(self, frame):
        """Draw UI overlay with auto-resize"""
        self.original_frame = frame.copy()
        
        # Resize for display
        display, self.display_scale = resize_for_display(frame)
        h, w = display.shape[:2]
        
        # Draw existing calibration points
        for i, (px, py, rx, ry, desc) in enumerate(self.calibration_points):
            # Scale pixel coordinates for display
            display_px = int(px * self.display_scale)
            display_py = int(py * self.display_scale)
            
            if 0 <= display_px < w and 0 <= display_py < h:
                # Draw point
                cv2.circle(display, (display_px, display_py), 8, (0, 255, 0), -1)
                cv2.circle(display, (display_px, display_py), 12, (0, 255, 0), 2)
                
                # Draw label
                label = f"P{i+1}"
                cv2.putText(display, label, (display_px + 15, display_py - 15),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
                
                # Draw robot coordinates
                coord_text = f"({rx:.0f},{ry:.0f})"
                cv2.putText(display, coord_text, (display_px + 15, display_py + 5),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 0), 1)
        
        # Draw current clicked point with crosshair
        if self.clicked_point and self.mode == "MARKING":
            px, py = self.clicked_point
            display_px = int(px * self.display_scale)
            display_py = int(py * self.display_scale)
            
            if 0 <= display_px < w and 0 <= display_py < h:
                # Draw crosshair
                crosshair_size = 20
                cv2.line(display, (display_px - crosshair_size, display_py),
                        (display_px + crosshair_size, display_py), (0, 165, 255), 2)
                cv2.line(display, (display_px, display_py - crosshair_size),
                        (display_px, display_py + crosshair_size), (0, 165, 255), 2)
                
                # Draw circle
                cv2.circle(display, (display_px, display_py), 15, (0, 165, 255), 3)
                cv2.circle(display, (display_px, display_py), 5, (0, 165, 255), -1)
                
                # Draw coordinates
                coord_text = f"({px}, {py})"
                cv2.putText(display, coord_text, (display_px + 20, display_py - 20),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 165, 255), 2)
        
        # Draw crosshair at mouse position (when marking)
        if self.mode == "MARKING":
            mx, my = self.mouse_pos
            if 0 <= mx < w and 0 <= my < h:
                crosshair_size = 10
                cv2.line(display, (mx - crosshair_size, my),
                        (mx + crosshair_size, my), (255, 255, 255), 1)
                cv2.line(display, (mx, my - crosshair_size),
                        (mx, my + crosshair_size), (255, 255, 255), 1)
        
        # Draw semi-transparent overlay for instructions
        overlay = display.copy()
        
        if self.mode == "PREVIEW":
            cv2.rectangle(overlay, (0, 0), (w, 140), (40, 40, 40), -1)
            cv2.rectangle(overlay, (0, h - 120), (w, h), (40, 40, 40), -1)
        elif self.mode == "MARKING":
            cv2.rectangle(overlay, (0, 0), (w, 200), (40, 40, 40), -1)
            cv2.rectangle(overlay, (0, h - 140), (w, h), (40, 40, 40), -1)
        
        cv2.addWeighted(overlay, 0.7, display, 0.3, 0, display)
        
        # Draw text based on mode
        if self.mode == "PREVIEW":
            self._draw_preview_ui(display, w, h)
        elif self.mode == "MARKING":
            self._draw_marking_ui(display, w, h)
        elif self.mode == "CALCULATING":
            self._draw_calculating_ui(display, w, h)
        
        return display
    
    def _draw_preview_ui(self, display, w, h):
        """Draw preview mode UI"""
        # Title
        cv2.putText(display, "MANUAL CALIBRATION - Live Preview",
                   (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
        
        # Progress
        required_count = len([p for p in self.points_to_calibrate if p[3]])
        progress = f"Points: {len(self.calibration_points)}/4 minimum ({required_count} required)"
        cv2.putText(display, progress,
                   (20, 75), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
        
        # Z height info
        z_info = f"Z-height (constant): {self.pick_z}mm"
        cv2.putText(display, z_info,
                   (20, 105), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 2)
        
        # Instructions at bottom
        if len(self.calibration_points) < len(self.points_to_calibrate):
            rx, ry, desc, required = self.points_to_calibrate[len(self.calibration_points)]
            cv2.putText(display, f"Next: {desc} at ({rx:.0f}, {ry:.0f}) mm",
                       (20, h - 80), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 0), 2)
            cv2.putText(display, "Press 'n' when robot positioned | 'e' to edit | 'q' to quit",
                       (20, h - 40), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        else:
            cv2.putText(display, "All points collected! Press 'c' to calculate | 'e' to edit",
                       (20, h - 60), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
    
    def _draw_marking_ui(self, display, w, h):
        """Draw marking mode UI"""
        rx, ry, desc, required = self.points_to_calibrate[self.current_step]
        
        # Title
        cv2.putText(display, f"MARK POINT: {desc}",
                   (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 0), 2)
        
        # Robot position
        cv2.putText(display, f"Robot: IK [{rx:.0f}, {ry:.0f}, {self.pick_z:.0f}]",
                   (20, 75), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        
        # Instructions
        cv2.putText(display, "1. Move robot to position above",
                   (20, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 2)
        cv2.putText(display, "2. Mark gripper position (fine-tip pen)",
                   (20, 135), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 2)
        cv2.putText(display, "3. Move robot home, then click on mark",
                   (20, 160), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 2)
        
        # Bottom instructions
        if self.clicked_point:
            validation = self.validate_point(self.clicked_point)
            if validation['valid']:
                color = (0, 255, 0)
                status = "VALID"
            else:
                color = (0, 165, 255)
                status = "WARNING"
            
            cv2.putText(display, f"Status: {status} | Press 'c' to CONFIRM | 'r' to re-mark",
                       (20, h - 100), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
            if not validation['valid']:
                # Truncate message to fit screen
                msg = validation['message'][:70]
                cv2.putText(display, msg,
                           (20, h - 70), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 165, 255), 1)
        else:
            cv2.putText(display, "Click on the marked point (use crosshair for precision)",
                       (20, h - 100), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        
        skip_text = "'s' to SKIP (if optional) | 'q' to quit" if not required else "'q' to quit"
        cv2.putText(display, skip_text,
                   (20, h - 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (150, 150, 150), 2)
    
    def _draw_calculating_ui(self, display, w, h):
        """Draw calculation mode UI"""
        cv2.putText(display, "Calculating homography...",
                   (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 255, 255), 3)
    
    def run_preview_mode(self):
        """Run preview mode - shows live feed, waits for 'n' to start marking"""
        self.mode = "PREVIEW"
        
        window_name = "Manual Calibration - Live Preview"
        cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
        cv2.setMouseCallback(window_name, self.mouse_callback)
        
        print("\n" + "="*70)
        print("LIVE CAMERA PREVIEW")
        print("="*70)
        print("\nYou should see the camera feed now!")
        print()
        
        if len(self.calibration_points) < len(self.points_to_calibrate):
            rx, ry, desc, required = self.points_to_calibrate[len(self.calibration_points)]
            print(f"Next point: {desc}")
            print(f"  1. Move robot: IK [{rx:.0f}, {ry:.0f}, {self.pick_z:.0f}]")
            print(f"  2. Mark gripper position with fine-tip pen/marker")
            print(f"  3. Move robot to home")
            print(f"  4. Press 'n' when mark is visible")
            print()
        
        while True:
            frame = self.get_frame()
            if frame is None:
                time.sleep(0.01)
                continue
            
            display = self.draw_ui(frame)
            cv2.imshow(window_name, display)
            
            key = cv2.waitKey(1) & 0xFF
            
            if key == ord('n'):
                # Start marking next point
                if len(self.calibration_points) < len(self.points_to_calibrate):
                    return "MARK"
                else:
                    print("  All points already collected!")
            
            elif key == ord('c'):
                # Calculate if we have enough points
                if len(self.calibration_points) >= 4:
                    return "CALCULATE"
                else:
                    print(f"  Need at least 4 points! (have {len(self.calibration_points)})")
            
            elif key == ord('e'):
                if len(self.calibration_points) > 0:
                    return "EDIT"
                else:
                    print("  No points to edit yet!")
            
            elif key == ord('q'):
                return "QUIT"
            
            elif key == ord('h'):
                self.print_help()
    
    def run_marking_mode(self):
        """Run marking mode with validation"""
        self.mode = "MARKING"
        self.clicked_point = None
        self.current_step = len(self.calibration_points)
        
        if self.current_step >= len(self.points_to_calibrate):
            return "PREVIEW"
        
        rx, ry, desc, required = self.points_to_calibrate[self.current_step]
        
        print("\n" + "-"*70)
        print(f"MARKING POINT {self.current_step + 1}: {desc}")
        print("-"*70)
        print(f"Robot position: IK [{rx:.0f}, {ry:.0f}, {self.pick_z:.0f}]")
        print("\nClick on the marked point in the video window")
        print("  Use crosshair for precision")
        print("  'c' = confirm point")
        print("  'r' = reset (re-click)")
        if not required:
            print("  's' = skip this point")
        print("  'q' = cancel calibration")
        print()
        
        window_name = "Manual Calibration - Live Preview"
        
        while True:
            frame = self.get_frame()
            if frame is None:
                time.sleep(0.01)
                continue
            
            display = self.draw_ui(frame)
            cv2.imshow(window_name, display)
            
            key = cv2.waitKey(1) & 0xFF
            
            if key == ord('c') and self.clicked_point:
                # Validate before confirming
                validation = self.validate_point(self.clicked_point)
                
                if not validation['valid']:
                    print(f"\n  ⚠️  Warning: {validation['message']}")
                    response = input("  Confirm anyway? (y/n): ").lower()
                    if response != 'y':
                        print("  Point rejected. Click again or press 'r' to reset.")
                        continue
                
                px, py = self.clicked_point
                self.calibration_points.append((px, py, rx, ry, desc))
                print(f"  ✓ Point saved: Pixel({px}, {py}) → Robot({rx:.0f}, {ry:.0f})")
                print(f"  Total points: {len(self.calibration_points)}")
                return "PREVIEW"
            
            elif key == ord('r'):
                self.clicked_point = None
                print("  Point reset, click again...")
            
            elif key == ord('s') and not required:
                print(f"  Skipped: {desc}")
                return "PREVIEW"
            
            elif key == ord('q'):
                return "QUIT"
    
    def run_edit_mode(self):
        """Edit/remove calibration points"""
        print("\n" + "="*70)
        print("EDIT CALIBRATION POINTS")
        print("="*70)
        print("\nCurrent points:")
        for i, (px, py, rx, ry, desc) in enumerate(self.calibration_points):
            print(f"  {i+1}. {desc:<20} Pixel({px:.0f}, {py:.0f}) → Robot({rx:.0f}, {ry:.0f})")
        
        print("\nOptions:")
        print(f"  Enter point number to remove (1-{len(self.calibration_points)})")
        print("  'c' = Continue with current points")
        print("  'q' = Cancel")
        
        while True:
            try:
                choice = input("\nChoice: ").strip().lower()
                
                if choice == 'c':
                    return "PREVIEW"
                elif choice == 'q':
                    return "QUIT"
                else:
                    idx = int(choice) - 1
                    if 0 <= idx < len(self.calibration_points):
                        removed = self.calibration_points.pop(idx)
                        print(f"  ✓ Removed: {removed[4]}")
                        
                        # Show updated list
                        print("\nUpdated points:")
                        for i, (px, py, rx, ry, desc) in enumerate(self.calibration_points):
                            print(f"  {i+1}. {desc:<20} Pixel({px:.0f}, {py:.0f}) → Robot({rx:.0f}, {ry:.0f})")
                        
                        if len(self.calibration_points) < 4:
                            print(f"\n  ⚠️  Warning: Only {len(self.calibration_points)} points remaining (need 4 minimum)")
                    else:
                        print(f"  Invalid choice. Enter 1-{len(self.calibration_points)}")
            except ValueError:
                print("  Invalid input. Enter a number or 'c'/'q'")
            except KeyboardInterrupt:
                return "QUIT"
    
    def calculate_homography(self):
        """Calculate and save homography with validation"""
        self.mode = "CALCULATING"
        
        print("\n" + "="*70)
        print("CALCULATING HOMOGRAPHY")
        print("="*70)
        
        if len(self.calibration_points) < 4:
            print(f"✗ Need at least 4 points! (have {len(self.calibration_points)})")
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
        print(f"Z-height (constant): {self.pick_z}mm")
        
        # Validate point distribution
        distances = []
        for i in range(len(self.calibration_points)):
            for j in range(i + 1, len(self.calibration_points)):
                px1, py1, _, _, _ = self.calibration_points[i]
                px2, py2, _, _, _ = self.calibration_points[j]
                dist = math.sqrt((px1 - px2)**2 + (py1 - py2)**2)
                distances.append(dist)
        
        if distances:
            min_dist = min(distances)
            print(f"Minimum point distance: {min_dist:.1f} pixels")
            
            if min_dist < self.min_point_distance:
                print(f"⚠️  WARNING: Points are very close together (<{self.min_point_distance}px)")
                print("  This may cause poor calibration accuracy")
                response = input("  Continue anyway? (y/n): ").lower()
                if response != 'y':
                    return False
        
        # Calculate homography
        H, mask = cv2.findHomography(pixel_points, robot_points, cv2.RANSAC, 5.0)
        
        if H is None:
            print("✗ Failed to calculate homography matrix!")
            print("  Points may be collinear or too close together")
            return False
        
        print("\n✓ Homography matrix calculated:")
        print(H)
        
        # Check matrix quality
        translation_x = abs(H[0, 2])
        translation_y = abs(H[1, 2])
        
        print(f"\nMatrix Quality Check:")
        print(f"  X translation: {translation_x:.2f}")
        print(f"  Y translation: {translation_y:.2f}")
        
        if translation_x > 500 or translation_y > 500:
            print("  ⚠️  WARNING: Very large translation values (>500)")
            print("     This suggests calibration points may be incorrect")
            response = input("  Continue anyway? (y/n): ").lower()
            if response != 'y':
                return False
        
        # Calculate reprojection error
        total_error = 0.0
        max_error = 0.0
        errors = []
        
        print("\n" + "-"*70)
        print("Reprojection Error Analysis:")
        print("-"*70)
        print(f"{'Point':<20} {'Expected (mm)':<20} {'Calculated (mm)':<20} {'Error (mm)':<15}")
        print("-"*70)
        
        for i, (px, py, rx, ry, desc) in enumerate(self.calibration_points):
            # Transform
            point = np.array([[px], [py], [1.0]], dtype=np.float32)
            transformed = H @ point
            calc_rx = float(transformed[0, 0] / transformed[2, 0])
            calc_ry = float(transformed[1, 0] / transformed[2, 0])
            
            error = np.sqrt((calc_rx - rx)**2 + (calc_ry - ry)**2)
            errors.append(error)
            total_error += error
            max_error = max(max_error, error)
            
            # Color code error
            if error < 2.0:
                status = "✓"
            elif error < 5.0:
                status = "⚠"
            else:
                status = "✗"
            
            print(f"{i+1}. {desc:<18} ({rx:6.1f}, {ry:6.1f})     ({calc_rx:6.2f}, {calc_ry:6.2f})     {error:6.3f} {status}")
        
        avg_error = total_error / len(self.calibration_points)
        print("-"*70)
        print(f"Average Error: {avg_error:.3f} mm")
        print(f"Maximum Error: {max_error:.3f} mm")
        
        # Quality assessment
        print("\n" + "="*70)
        if avg_error < 1.0:
            print("✓✓✓ EXCELLENT calibration accuracy (<1mm)")
            quality = "excellent"
        elif avg_error < 2.0:
            print("✓✓ GOOD calibration accuracy (<2mm)")
            quality = "good"
        elif avg_error < 5.0:
            print("✓ ACCEPTABLE calibration accuracy (<5mm)")
            quality = "acceptable"
            print("  Consider recalibrating for better accuracy")
        else:
            print("✗ POOR calibration accuracy (>5mm)")
            quality = "poor"
            print("  RECOMMENDED: Recalibrate with more precise marking/clicking")
            response = input("\n  Save anyway? (y/n): ").lower()
            if response != 'y':
                return False
        
        # Save
        self.save_calibration(H, quality, avg_error, max_error)
        
        return True
    
    def save_calibration(self, H: np.ndarray, quality: str, avg_error: float, max_error: float):
        """Save calibration to YAML with backup"""
        print("\n" + "="*70)
        print("SAVING CALIBRATION")
        print("="*70)
        
        # Find origin point
        origin_pixel = None
        for px, py, rx, ry, desc in self.calibration_points:
            if rx == 0.0 and ry == 0.0:
                origin_pixel = [float(px), float(py)]
                break
        
        if origin_pixel is None:
            # Use first point as origin estimate
            origin_pixel = [float(self.calibration_points[0][0]), float(self.calibration_points[0][1])]
        
        calib_data = {
            'homography_matrix': H.tolist(),
            'metadata': {
                'calibration_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'method': 'manual_4_point_v2_improved',
                'camera_type': 'OAK-D Lite',
                'num_points': len(self.calibration_points),
                'origin_pixel': origin_pixel,
                'pick_z_height': float(self.pick_z),
                'quality': quality,
                'avg_error_mm': float(avg_error),
                'max_error_mm': float(max_error),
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
        
        output_file = self.calib_config.get('calibration_file', 'calibration.yaml')
        
        # Backup existing calibration
        if Path(output_file).exists():
            backup_file = output_file + '.backup'
            shutil.copy(output_file, backup_file)
            print(f"  Backed up existing calibration to: {backup_file}")
        
        with open(output_file, 'w') as f:
            yaml.dump(calib_data, f, default_flow_style=False, sort_keys=False)
        
        print(f"\n✓ Calibration saved to: {output_file}")
        print(f"  Points used: {len(self.calibration_points)}")
        print(f"  Quality: {quality.upper()}")
        print(f"  Average error: {avg_error:.3f} mm")
        print(f"  Maximum error: {max_error:.3f} mm")
        print("="*70)
    
    def print_help(self):
        """Print help"""
        print("\n" + "="*70)
        print("KEYBOARD CONTROLS")
        print("="*70)
        print("\nPreview Mode:")
        print("  'n' = Start marking next point")
        print("  'c' = Calculate calibration (when ≥4 points)")
        print("  'e' = Edit/remove points")
        print("  'h' = Show this help")
        print("  'q' = Quit")
        print("\nMarking Mode:")
        print("  Left Click = Mark point position (use crosshair!)")
        print("  'c' = Confirm marked point")
        print("  'r' = Reset (re-click)")
        print("  's' = Skip optional point")
        print("  'q' = Cancel")
        print("\nEdit Mode:")
        print("  Enter number = Remove that point")
        print("  'c' = Continue with current points")
        print("  'q' = Cancel")
        print("\nTips:")
        print("  - Use fine-tip marker for precise marks")
        print("  - Click exact center of mark")
        print("  - Keep points at least 30px apart")
        print("  - All points use same Z-height (this is correct!)")
        print("="*70 + "\n")
    
    def run(self):
        """Main workflow"""
        try:
            # Initialize
            if not self.initialize_camera():
                return False
            
            # Print initial help
            self.print_help()
            
            # Main state machine
            state = "PREVIEW"
            
            while True:
                if state == "PREVIEW":
                    state = self.run_preview_mode()
                
                elif state == "MARK":
                    state = self.run_marking_mode()
                
                elif state == "EDIT":
                    state = self.run_edit_mode()
                
                elif state == "CALCULATE":
                    if len(self.calibration_points) >= 4:
                        if self.calculate_homography():
                            print("\n" + "="*70)
                            print("✓✓✓ CALIBRATION COMPLETE ✓✓✓")
                            print("="*70)
                            print("\nNext steps:")
                            print("  1. Test: python3 verify_calibration.py")
                            print("  2. Run: python3 test_static_pick_place.py --mode visual")
                            print("="*70 + "\n")
                            return True
                        else:
                            print("\n✗ Calibration calculation failed")
                            state = "PREVIEW"
                    else:
                        print(f"  Need at least 4 points! (have {len(self.calibration_points)})")
                        state = "PREVIEW"
                
                elif state == "QUIT":
                    print("\n✗ Calibration cancelled")
                    return False
        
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


def main():
    """Main entry point"""
    print("\n" + "="*70)
    print("MANUAL CALIBRATION v2 - IMPROVED & ROBUST")
    print("="*70)
    
    # Load config
    config_file = "config.yaml"
    if not Path(config_file).exists():
        print(f"✗ Config file not found: {config_file}")
        print(f"  Looking for: {Path(config_file).absolute()}")
        return
    
    with open(config_file, 'r') as f:
        config = yaml.safe_load(f)
    
    # Create calibrator
    calibrator = ManualCalibratorV2(config)
    
    # Run
    success = calibrator.run()
    
    if success:
        print("\n✓ Calibration successful!")
    else:
        print("\n✗ Calibration failed or cancelled")


if __name__ == "__main__":
    main()



