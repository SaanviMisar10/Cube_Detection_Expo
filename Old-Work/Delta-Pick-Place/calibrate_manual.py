#!/usr/bin/env python3
"""
Manual 4-Point Calibration Script
==================================
This script performs camera-to-robot calibration using manual point correspondence.
Instead of using a ChArUco board, you manually measure pixel-to-robot mappings.

WORKFLOW:
1. Position robot at known coordinates (e.g., 0,0 / -50,0 / +50,0 / 0,-50)
2. Mark a physical point (tape/pen) that the gripper touches
3. Record the pixel coordinates of that point in the camera view
4. Script calculates homography matrix from these correspondences
5. Much more accurate than board-based calibration!

ADVANTAGE: Direct measurement, no board alignment issues, works with any camera angle
"""

import cv2
import numpy as np
import yaml
import depthai as dai
from pathlib import Path
from datetime import datetime
import time


class ManualCalibrator:
    """Manual calibration using point-click interface"""
    
    def __init__(self, config: dict):
        self.config = config
        self.camera_config = config['camera']
        self.calib_config = config.get('calibration', {})
        
        # Calibration points (pixel -> robot mapping)
        self.calibration_points = []
        self.current_frame = None
        self.clicked_points = []
        
        # Camera pipeline
        self.pipeline = None
        self.device = None
        self.camera = None
        self.video_queue = None
        
        print("\n" + "="*70)
        print("MANUAL 4-POINT CALIBRATION - Delta Robot Pick & Place")
        print("="*70)
        print("\nThis calibration method is MORE ACCURATE than board-based calibration")
        print("because you directly measure pixel-to-robot correspondence.\n")
    
    def initialize_camera(self):
        """Initialize OAK-D Lite camera"""
        print("Initializing OAK-D Lite camera...")
        
        # Create device and pipeline (modern API)
        self.device = dai.Device()
        self.pipeline = dai.Pipeline(self.device)
        
        # Get camera socket
        socket_name = self.camera_config.get('socket', 'CAM_A')
        camera_socket = getattr(dai.CameraBoardSocket, socket_name)
        
        # Create camera node (modern API)
        self.camera = self.pipeline.create(dai.node.Camera).build(camera_socket)
        
        # Create output queue
        self.video_queue = self.camera.requestFullResolutionOutput().createOutputQueue()
        
        # Start pipeline
        self.pipeline.start()
        
        print("✓ Camera initialized\n")
    
    def mouse_callback(self, event, x, y, flags, param):
        """Handle mouse clicks to mark calibration points"""
        if event == cv2.EVENT_LBUTTONDOWN:
            self.clicked_points.append((x, y))
            print(f"  ✓ Point marked at pixel: ({x}, {y})")
    
    def get_frame(self):
        """Capture frame from camera"""
        video_in = self.video_queue.get()
        frame = video_in.getCvFrame()
        return frame
    
    def mark_calibration_point(self, robot_x: float, robot_y: float, description: str) -> tuple:
        """
        Interactive point marking
        Returns: (pixel_x, pixel_y) or None if cancelled
        """
        print("\n" + "-"*70)
        print(f"CALIBRATION POINT: {description}")
        print(f"Robot Position: ({robot_x:.1f}, {robot_y:.1f}) mm")
        print("-"*70)
        print("\nINSTRUCTIONS:")
        print("1. Move robot to pick at this position: IK [{}, {}, -60]".format(robot_x, robot_y))
        print("2. Mark the gripper tip position with tape/pen on conveyor")
        print("3. REMOVE THE ROBOT (move to home position)")
        print("4. Click on the marked point in the video window")
        print("5. Press 'c' to confirm, 'r' to re-mark, 'q' to cancel")
        print()
        
        input("Press ENTER when robot is positioned and marked point is visible...")
        
        # Create window with mouse callback
        window_name = "Mark Calibration Point"
        cv2.namedWindow(window_name)
        cv2.setMouseCallback(window_name, self.mouse_callback)
        
        self.clicked_points = []
        
        while True:
            frame = self.get_frame()
            display = frame.copy()
            
            # Draw existing calibration points
            for i, (px, py, rx, ry, desc) in enumerate(self.calibration_points):
                cv2.circle(display, (int(px), int(py)), 8, (0, 255, 0), -1)
                cv2.putText(display, f"P{i+1}", (int(px)+10, int(py)-10),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            
            # Draw current clicked points
            for px, py in self.clicked_points:
                cv2.circle(display, (px, py), 10, (0, 165, 255), 2)
                cv2.circle(display, (px, py), 3, (0, 165, 255), -1)
                cv2.putText(display, f"({px}, {py})", (px+15, py-15),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 165, 255), 2)
            
            # Draw instructions
            cv2.putText(display, f"Robot: ({robot_x:.1f}, {robot_y:.1f}) mm - {description}",
                       (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            cv2.putText(display, "Click marked point | 'c'=confirm | 'r'=reset | 'q'=cancel",
                       (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 2)
            
            if self.clicked_points:
                px, py = self.clicked_points[-1]
                cv2.putText(display, f"Marked: ({px}, {py})",
                           (10, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            
            cv2.imshow(window_name, display)
            
            key = cv2.waitKey(1) & 0xFF
            
            if key == ord('c') and self.clicked_points:
                # Confirm
                px, py = self.clicked_points[-1]
                cv2.destroyWindow(window_name)
                return (px, py)
            
            elif key == ord('r'):
                # Reset
                self.clicked_points = []
                print("  Point reset, click again...")
            
            elif key == ord('q'):
                # Cancel
                cv2.destroyWindow(window_name)
                return None
        
        return None
    
    def collect_calibration_points(self):
        """Collect 4+ calibration points from user"""
        print("\n" + "="*70)
        print("STEP 1: COLLECT CALIBRATION POINTS")
        print("="*70)
        print("\nYou need at least 4 points for accurate calibration.")
        print("Recommended points:")
        print("  1. Center/Origin: (0, 0)")
        print("  2. Left:          (-50, 0)")
        print("  3. Right:         (+50, 0)")
        print("  4. Forward:       (0, -50)")
        print("  5. Backward:      (0, +50)  [OPTIONAL but recommended]")
        print("  6. Diagonal:      (+30, -30) [OPTIONAL but recommended]")
        print()
        
        # Define calibration points (robot coordinates)
        predefined_points = [
            (0.0, 0.0, "Center/Origin"),
            (-50.0, 0.0, "Left"),
            (50.0, 0.0, "Right"),
            (0.0, -50.0, "Forward"),
            (0.0, 50.0, "Backward (Optional)"),
            (30.0, -30.0, "Diagonal (Optional)"),
        ]
        
        for robot_x, robot_y, description in predefined_points:
            # Ask if user wants to calibrate this point
            if len(self.calibration_points) >= 4 and "Optional" in description:
                response = input(f"\nCalibrate {description} point ({robot_x}, {robot_y})? (y/n): ").strip().lower()
                if response != 'y':
                    print(f"  Skipping {description}")
                    continue
            
            # Get pixel coordinates for this point
            result = self.mark_calibration_point(robot_x, robot_y, description)
            
            if result is None:
                print("  ✗ Point cancelled")
                if len(self.calibration_points) < 4:
                    print("  ERROR: Need at least 4 points for calibration!")
                    return False
                else:
                    print(f"  Current points: {len(self.calibration_points)} (sufficient)")
                    break
            else:
                px, py = result
                self.calibration_points.append((px, py, robot_x, robot_y, description))
                print(f"  ✓ Point saved: Pixel({px}, {py}) → Robot({robot_x:.1f}, {robot_y:.1f})")
        
        print("\n" + "="*70)
        print(f"✓ Collected {len(self.calibration_points)} calibration points")
        print("="*70)
        
        return True
    
    def calculate_homography(self) -> np.ndarray:
        """Calculate homography matrix from calibration points"""
        print("\n" + "="*70)
        print("STEP 2: CALCULATE HOMOGRAPHY MATRIX")
        print("="*70)
        
        # Prepare point arrays
        pixel_points = []
        robot_points = []
        
        for px, py, rx, ry, desc in self.calibration_points:
            pixel_points.append([px, py])
            robot_points.append([rx, ry])
        
        pixel_points = np.array(pixel_points, dtype=np.float32)
        robot_points = np.array(robot_points, dtype=np.float32)
        
        print(f"\nPixel Points:\n{pixel_points}")
        print(f"\nRobot Points (mm):\n{robot_points}")
        
        # Calculate homography
        H, mask = cv2.findHomography(pixel_points, robot_points, cv2.RANSAC, 5.0)
        
        print(f"\n✓ Homography Matrix calculated:")
        print(H)
        
        # Calculate reprojection error
        total_error = 0.0
        print("\n" + "-"*70)
        print("Reprojection Error Analysis:")
        print("-"*70)
        
        for i, (px, py, rx, ry, desc) in enumerate(self.calibration_points):
            # Transform pixel to robot
            point = np.array([[px], [py], [1.0]], dtype=np.float32)
            transformed = H @ point
            calc_rx = float(transformed[0, 0] / transformed[2, 0])
            calc_ry = float(transformed[1, 0] / transformed[2, 0])
            
            # Calculate error
            error = np.sqrt((calc_rx - rx)**2 + (calc_ry - ry)**2)
            total_error += error
            
            print(f"{i+1}. {desc:<20} Expected: ({rx:6.1f}, {ry:6.1f}) | "
                  f"Got: ({calc_rx:6.2f}, {calc_ry:6.2f}) | Error: {error:.3f} mm")
        
        avg_error = total_error / len(self.calibration_points)
        print("-"*70)
        print(f"Average Reprojection Error: {avg_error:.3f} mm")
        
        if avg_error < 2.0:
            print("✓ EXCELLENT calibration accuracy (<2mm error)")
        elif avg_error < 5.0:
            print("✓ GOOD calibration accuracy (<5mm error)")
        else:
            print("⚠ WARNING: High calibration error (>5mm)")
            print("  Consider re-marking points more carefully")
        
        print("="*70)
        
        return H
    
    def save_calibration(self, H: np.ndarray):
        """Save calibration to YAML file"""
        print("\n" + "="*70)
        print("STEP 3: SAVE CALIBRATION")
        print("="*70)
        
        # Prepare calibration data
        calib_data = {
            'homography_matrix': H.tolist(),
            'metadata': {
                'calibration_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'method': 'manual_4_point',
                'camera_type': 'OAK-D Lite',
                'num_points': len(self.calibration_points),
                'origin_pixel': self.calib_config.get('origin_pixel', [1005, 676]),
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
        
        # Save to file
        output_file = self.calib_config.get('calibration_file', 'calibration.yaml')
        with open(output_file, 'w') as f:
            yaml.dump(calib_data, f, default_flow_style=False, sort_keys=False)
        
        print(f"\n✓ Calibration saved to: {output_file}")
        print(f"  Points used: {len(self.calibration_points)}")
        print(f"  Method: Manual 4-Point Correspondence")
        print("="*70)
    
    def run(self):
        """Main calibration workflow"""
        try:
            # Initialize camera
            self.initialize_camera()
            
            # Collect calibration points
            if not self.collect_calibration_points():
                print("\n✗ Calibration failed - insufficient points")
                return False
            
            # Calculate homography
            H = self.calculate_homography()
            
            # Save calibration
            self.save_calibration(H)
            
            print("\n" + "="*70)
            print("✓✓✓ CALIBRATION COMPLETE ✓✓✓")
            print("="*70)
            print("\nNext steps:")
            print("  1. Test calibration: python3 test_calibration.py")
            print("  2. Run main system: python3 integrated_pick_place.py")
            print("\nThe system will now use accurate pixel-to-robot transformation!")
            print("="*70 + "\n")
            
            return True
            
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
    print("MANUAL CALIBRATION SCRIPT")
    print("="*70)
    
    # Load config
    config_file = "config.yaml"
    if not Path(config_file).exists():
        print(f"✗ Config file not found: {config_file}")
        return
    
    with open(config_file, 'r') as f:
        config = yaml.safe_load(f)
    
    # Create calibrator
    calibrator = ManualCalibrator(config)
    
    # Run calibration
    success = calibrator.run()
    
    if success:
        print("\n✓ Calibration successful!")
    else:
        print("\n✗ Calibration failed")


if __name__ == "__main__":
    main()

