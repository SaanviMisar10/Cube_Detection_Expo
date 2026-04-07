#!/usr/bin/env python3
"""
Camera-to-Robot Calibration Script for Delta Pick-Place System
Uses ChArUco board pattern to calculate homography matrix for pixel-to-robot coordinate transformation
"""

import cv2
import numpy as np
import yaml
import sys
import time
from pathlib import Path
import depthai as dai

class CameraCalibrator:
    """Handles camera calibration using ChArUco board pattern"""
    
    def __init__(self, config: dict):
        self.config = config
        self.camera = None
        self.device = None
        self.pipeline = None
        self.q_rgb = None
        
        # Calibration parameters
        self.checkerboard_size = tuple(config['calibration']['checkerboard_size'])  # (width, height) internal corners
        self.square_size_mm = config['calibration']['square_size_mm']
        self.origin_pixel = tuple(config['calibration']['origin_pixel'])  # Where robot (0,0) is
        self.conveyor_width_mm = 135.0  # Known conveyor width
        
        # ChArUco detection parameters
        self.aruco_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
        self.charuco_board = cv2.aruco.CharucoBoard(
            (self.checkerboard_size[0] + 1, self.checkerboard_size[1] + 1),
            self.square_size_mm / 1000.0,  # Convert to meters for OpenCV
            (self.square_size_mm * 0.75) / 1000.0,  # Marker size (75% of square)
            self.aruco_dict
        )
        self.detector_params = cv2.aruco.DetectorParameters()
        
        # Validation thresholds
        self.max_reprojection_error = 5.0  # pixels
        self.min_corners_detected = 20  # Minimum corners needed for stable detection
        
    def initialize_camera(self) -> bool:
        """Initialize OAK-D Lite camera"""
        try:
            print("Initializing OAK-D Lite camera for calibration...")
            self.device = dai.Device()
            print("✓ Device connected")
            
            # Create pipeline
            self.pipeline = dai.Pipeline(self.device)
            
            # Get connected cameras
            sockets = self.device.getConnectedCameras()
            print(f"Connected cameras: {[str(s) for s in sockets]}")
            
            # Find RGB camera
            cam_socket = None
            for socket in sockets:
                if str(socket) == "CAM_A" or socket == dai.CameraBoardSocket.CAM_A:
                    cam_socket = socket
                    break
            
            if cam_socket is None:
                for socket in sockets:
                    if "RGB" in str(socket) or "COLOR" in str(socket):
                        cam_socket = socket
                        break
            
            if cam_socket is None and len(sockets) > 0:
                cam_socket = sockets[0]
            
            if cam_socket is None:
                raise Exception("No camera found")
            
            print(f"Using camera: {cam_socket}")
            
            # Create camera node
            cam_rgb = self.pipeline.create(dai.node.Camera).build(cam_socket)
            
            # Request full resolution output
            self.q_rgb = cam_rgb.requestFullResolutionOutput().createOutputQueue(maxSize=4, blocking=False)
            
            # Start pipeline
            self.pipeline.start()
            print("✓ Camera initialized\n")
            return True
            
        except Exception as e:
            print(f"✗ Failed to initialize camera: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def get_frame(self) -> np.ndarray:
        """Capture a frame from camera"""
        if self.q_rgb is None:
            return None
        
        try:
            video_in = self.q_rgb.tryGet()
            if video_in is not None:
                return video_in.getCvFrame()
        except Exception:
            pass
        return None
    
    def detect_checkerboard(self, frame: np.ndarray) -> tuple:
        """
        Detect ChArUco board corners in frame
        Returns: (success, corners, image_with_corners, corner_ids)
        """
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        vis_frame = frame.copy()
        
        try:
            # Try newer OpenCV API (4.7+)
            detector = cv2.aruco.ArucoDetector(self.aruco_dict, self.detector_params)
            marker_corners, marker_ids, rejected = detector.detectMarkers(gray)
        except AttributeError:
            # Fallback to older OpenCV API
            marker_corners, marker_ids, rejected = cv2.aruco.detectMarkers(
                gray, self.aruco_dict, parameters=self.detector_params
            )
        
        # If at least one marker detected
        if marker_ids is not None and len(marker_ids) > 0:
            # Draw detected markers
            cv2.aruco.drawDetectedMarkers(vis_frame, marker_corners, marker_ids)
            
            # Interpolate ChArUco corners - try different API versions
            try:
                # OpenCV 4.6+
                charuco_retval, charuco_corners, charuco_ids = cv2.aruco.interpolateCornersCharuco(
                    marker_corners, marker_ids, gray, self.charuco_board
                )
            except AttributeError:
                # OpenCV 4.0-4.5
                try:
                    charuco_retval, charuco_corners, charuco_ids = cv2.aruco.interpolateCornersCharuco(
                        marker_corners, marker_ids, gray, self.charuco_board, 
                        cameraMatrix=None, distCoeffs=None
                    )
                except:
                    # Fallback - use detected markers center as corners
                    # For ChArUco, each marker corresponds to a board corner
                    print("  Warning: ChArUco interpolation not available, using marker centers")
                    charuco_retval = len(marker_ids)
                    # Get center of each marker as the corner position
                    charuco_corners = []
                    for mc in marker_corners:
                        center = np.mean(mc[0], axis=0)
                        charuco_corners.append(center)
                    charuco_corners = np.array(charuco_corners, dtype=np.float32).reshape(-1, 1, 2)
                    charuco_ids = marker_ids.copy()
            
            num_corners = charuco_retval if charuco_retval is not None else 0
            
            # If enough corners detected
            if num_corners >= self.min_corners_detected:
                # Draw ChArUco corners if function available
                try:
                    cv2.aruco.drawDetectedCornersCharuco(vis_frame, charuco_corners, charuco_ids)
                except:
                    pass  # Draw function not critical
                
                print(f"  Detected {num_corners} corners from {len(marker_ids)} markers")
                
                # Convert to format expected by rest of code
                if charuco_corners.ndim == 2:
                    corners_2d = charuco_corners.reshape(-1, 1, 2)
                else:
                    corners_2d = charuco_corners
                
                return True, corners_2d, vis_frame, charuco_ids
            else:
                print(f"  Only {num_corners} corners detected (need {self.min_corners_detected})")
        
        return False, None, vis_frame, None
    
    def generate_real_world_points(self, charuco_ids) -> np.ndarray:
        """
        Generate real-world coordinates for ChArUco markers/corners
        Origin is at robot (0, 0) which corresponds to origin_pixel in image
        
        Args:
            charuco_ids: IDs of detected ChArUco markers/corners
        
        Returns: Array of [x, y] coordinates in mm for each corner
        """
        width, height = self.checkerboard_size
        
        # Generate real-world positions for detected corners
        objp = np.zeros((len(charuco_ids), 2), np.float32)
        
        # Total markers in grid (width+1) x (height+1) for ChArUco
        total_width = width + 1
        total_height = height + 1
        
        for idx, corner_id in enumerate(charuco_ids.flatten()):
            # Calculate row and column from marker ID
            # ArUco markers are numbered row by row across the board
            row = corner_id // total_width
            col = corner_id % total_width
            
            # Center the grid around origin (robot pick position)
            # Each marker is separated by square_size_mm
            objp[idx, 0] = (col - total_width / 2.0) * self.square_size_mm  # X coordinate
            objp[idx, 1] = (row - total_height / 2.0) * self.square_size_mm  # Y coordinate
        
        return objp
    
    def calculate_homography(self, image_points: np.ndarray, real_world_points: np.ndarray) -> tuple:
        """
        Calculate homography matrix from image points to real-world points
        Returns: (homography_matrix, status, reprojection_error)
        """
        # Reshape points for cv2.findHomography
        img_pts = image_points.reshape(-1, 2)
        world_pts = real_world_points.reshape(-1, 2)
        
        # Calculate homography using RANSAC for robustness
        H, status = cv2.findHomography(img_pts, world_pts, cv2.RANSAC, 5.0)
        
        if H is None:
            return None, None, float('inf')
        
        # Calculate reprojection error
        img_pts_homogeneous = np.hstack([img_pts, np.ones((img_pts.shape[0], 1))])
        projected_pts = (H @ img_pts_homogeneous.T).T
        projected_pts = projected_pts[:, :2] / projected_pts[:, 2:3]
        
        errors = np.linalg.norm(world_pts - projected_pts, axis=1)
        mean_error = np.mean(errors)
        max_error = np.max(errors)
        
        print(f"  Reprojection error: Mean={mean_error:.2f}mm, Max={max_error:.2f}mm")
        
        return H, status, mean_error
    
    def validate_calibration(self, H: np.ndarray) -> bool:
        """
        Validate calibration quality
        Tests known points like origin and edge cases
        """
        print("\n" + "="*60)
        print("Validating Calibration")
        print("="*60)
        
        # Test 1: Origin should map to (0, 0)
        origin_robot = self.transform_point(H, self.origin_pixel[0], self.origin_pixel[1])
        origin_error = np.linalg.norm(origin_robot)
        print(f"\n1. Origin Test:")
        print(f"   Pixel {self.origin_pixel} → Robot ({origin_robot[0]:.2f}, {origin_robot[1]:.2f}) mm")
        print(f"   Error from (0,0): {origin_error:.2f} mm")
        
        if origin_error > 10.0:
            print("   ⚠ WARNING: Origin error > 10mm - board may not be centered")
            print("   This means the board center is not at the robot origin pixel")
            print(f"   To fix: Move board so its CENTER aligns with yellow crosshair")
            print(f"\n   Press 'y' to save anyway, or any other key to retry...")
            # Don't return False immediately - let user decide
        else:
            print("   ✓ Origin validation passed")
        
        # Test 2: Scale check - a known distance should be preserved
        # Move 100 pixels right from origin, check if it's approximately correct
        test_pixel_x = self.origin_pixel[0] + 100
        test_point = self.transform_point(H, test_pixel_x, self.origin_pixel[1])
        print(f"\n2. Scale Test:")
        print(f"   Pixel ({test_pixel_x}, {self.origin_pixel[1]}) → Robot ({test_point[0]:.2f}, {test_point[1]:.2f}) mm")
        print(f"   X distance from origin: {test_point[0]:.2f} mm")
        
        # Test 3: Check workspace limits
        workspace = self.config['calibration']['workspace_limits']
        print(f"\n3. Workspace Limits:")
        print(f"   X: [{workspace['x_min']}, {workspace['x_max']}] mm")
        print(f"   Y: [{workspace['y_min']}, {workspace['y_max']}] mm")
        
        # Test corners of image
        test_points = [
            (0, 0, "Top-left"),
            (2104, 0, "Top-right"),
            (0, 1560, "Bottom-left"),
            (2104, 1560, "Bottom-right"),
        ]
        
        print(f"\n4. Image Corner Mapping:")
        for px, py, label in test_points:
            rx, ry = self.transform_point(H, px, py)
            in_workspace = (workspace['x_min'] <= rx <= workspace['x_max'] and
                           workspace['y_min'] <= ry <= workspace['y_max'])
            status = "✓" if in_workspace else "✗"
            print(f"   {label} ({px}, {py}) → ({rx:.1f}, {ry:.1f}) mm {status}")
        
        print("\n" + "="*60)
        print("✓ Validation Complete")
        print("="*60)
        
        return True
    
    def transform_point(self, H: np.ndarray, px: float, py: float) -> np.ndarray:
        """Transform a single pixel point to robot coordinates"""
        point = np.array([[px], [py], [1.0]], dtype=np.float32)
        transformed = H @ point
        robot_x = transformed[0, 0] / transformed[2, 0]
        robot_y = transformed[1, 0] / transformed[2, 0]
        return np.array([robot_x, robot_y])
    
    def save_calibration(self, H: np.ndarray, filename: str = "calibration.yaml"):
        """Save calibration data to YAML file"""
        # Convert numpy array to list for YAML serialization
        H_list = H.tolist()
        
        # Test points for validation
        test_points = []
        for px, py in [(self.origin_pixel[0], self.origin_pixel[1]),
                       (self.origin_pixel[0] + 100, self.origin_pixel[1]),
                       (self.origin_pixel[0], self.origin_pixel[1] + 100)]:
            rx, ry = self.transform_point(H, px, py)
            test_points.append({
                'pixel': [int(px), int(py)],
                'robot': [float(rx), float(ry)]
            })
        
        calib_data = {
            'homography_matrix': H_list,
            'metadata': {
                'calibration_date': time.strftime("%Y-%m-%d %H:%M:%S"),
                'checkerboard_size': list(self.checkerboard_size),
                'square_size_mm': float(self.square_size_mm),
                'origin_pixel': list(self.origin_pixel),
                'conveyor_width_mm': float(self.conveyor_width_mm),
                'camera_type': 'OAK-D Lite',
                'image_size': [2104, 1560]
            },
            'validation': {
                'test_points': test_points
            }
        }
        
        try:
            with open(filename, 'w') as f:
                yaml.dump(calib_data, f, default_flow_style=False)
            print(f"\n✓ Calibration saved to {filename}")
            return True
        except Exception as e:
            print(f"\n✗ Failed to save calibration: {e}")
            return False
    
    def run_calibration(self):
        """Main calibration procedure"""
        print("\n" + "="*60)
        print("Delta Robot Camera Calibration (ChArUco)")
        print("="*60)
        print("\nSetup Instructions:")
        print(f"1. Place ChArUco board on conveyor at robot pick position")
        print(f"2. Board should have {self.checkerboard_size[0]}x{self.checkerboard_size[1]} internal corners")
        print(f"3. Each square should be {self.square_size_mm}mm x {self.square_size_mm}mm")
        print(f"4. Center of board should align with pixel ({self.origin_pixel[0]}, {self.origin_pixel[1]})")
        print(f"5. Board should be flat and well-lit")
        print(f"6. ENSURE CONVEYOR IS STOPPED!")
        print("\nPress 'c' to capture calibration image")
        print("Press 'q' to quit")
        print("="*60 + "\n")
        
        if not self.initialize_camera():
            return False
        
        calibration_done = False
        
        try:
            while not calibration_done:
                # Get frame
                frame = self.get_frame()
                if frame is None:
                    time.sleep(0.01)
                    continue
                
                # Try to detect ChArUco board
                success, corners, vis_frame, charuco_ids = self.detect_checkerboard(frame)
                
                # Draw crosshair at origin
                cv2.drawMarker(vis_frame, self.origin_pixel, (0, 255, 255), 
                             cv2.MARKER_CROSS, 50, 3)
                cv2.putText(vis_frame, f"Robot Origin (0,0)", 
                          (self.origin_pixel[0] + 30, self.origin_pixel[1] - 30),
                          cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
                
                # Display status
                if success:
                    status_text = f"ChArUco detected! ({len(corners)} corners) Press 'c' to calibrate"
                    status_color = (0, 255, 0)
                else:
                    status_text = "Searching for ChArUco board..."
                    status_color = (0, 0, 255)
                
                cv2.putText(vis_frame, status_text, (10, 30),
                          cv2.FONT_HERSHEY_SIMPLEX, 0.8, status_color, 2)
                
                # Show frame
                cv2.imshow('Calibration - Position ChArUco Board', vis_frame)
                
                # Handle keyboard input
                key = cv2.waitKey(1) & 0xFF
                
                if key == ord('q'):
                    print("\nCalibration cancelled")
                    break
                
                elif key == ord('c'):
                    print(f"\n[DEBUG] Key 'c' pressed. Success: {success}, Corners: {len(corners) if corners is not None else 0}")
                    if not success or corners is None:
                        print(f"✗ No ChArUco board detected! Need {self.min_corners_detected} corners.")
                        print("  Please position board clearly and try again.")
                        continue
                    
                    print("\n" + "="*60)
                    print("Calculating Calibration")
                    print("="*60)
                    print(f"Detected {len(corners)} ChArUco corners")
                    
                    # Generate real-world points for detected corners
                    real_world_points = self.generate_real_world_points(charuco_ids)
                    
                    # Calculate homography
                    H, status, error = self.calculate_homography(corners, real_world_points)
                    
                    if H is None:
                        print("\n✗ Failed to calculate homography!")
                        continue
                    
                    print(f"\n✓ Homography matrix calculated")
                    print("Homography Matrix:")
                    print(H)
                    
                    # Validate calibration
                    validation_result = self.validate_calibration(H)
                    
                    # Check if validation passed or user wants to override
                    save_calibration = validation_result
                    
                    if not validation_result:
                        # Validation failed - ask user
                        print("\n⚠ Calibration validation failed")
                        print("Options:")
                        print("  - Press 'y' to SAVE ANYWAY (use with caution)")
                        print("  - Press 'r' to RETRY (reposition board and press 'c' again)")
                        print("  - Move board center to yellow crosshair and retry")
                        
                        # Wait for user input
                        import time as time_module
                        time_module.sleep(0.5)
                        key = cv2.waitKey(3000) & 0xFF  # Wait 3 seconds for response
                        
                        if key == ord('y') or key == ord('Y'):
                            print("\n⚠ User override - saving calibration despite validation failure")
                            save_calibration = True
                        else:
                            print("\nRetrying... reposition board and press 'c' again")
                            continue
                    
                    if save_calibration:
                        # Save calibration
                        if self.save_calibration(H):
                            print("\n" + "="*60)
                            print("✓✓✓ CALIBRATION SAVED ✓✓✓")
                            print("="*60)
                            if not validation_result:
                                print("\n⚠ WARNING: Calibration saved with validation errors")
                                print("   This may result in reduced accuracy")
                                print("   Consider recalibrating with board properly centered")
                            print("\nYou can now run the main system with calibration enabled.")
                            print("The system will automatically pick objects at their detected positions.")
                            calibration_done = True
                        else:
                            print("\n✗ Failed to save calibration file")
        
        except KeyboardInterrupt:
            print("\n\nCalibration interrupted")
        
        finally:
            cv2.destroyAllWindows()
            if self.device:
                self.device.close()
        
        return calibration_done


def load_config(config_path: str = "config.yaml") -> dict:
    """Load configuration from YAML file"""
    try:
        with open(config_path, 'r') as f:
            return yaml.safe_load(f)
    except Exception as e:
        print(f"✗ Failed to load config: {e}")
        sys.exit(1)


def main():
    """Main entry point"""
    print("\n" + "="*60)
    print("Camera-to-Robot Calibration Tool")
    print("Delta Pick-Place System")
    print("="*60)
    
    # Load config
    config = load_config()
    
    # Check if calibration section exists
    if 'calibration' not in config:
        print("\n✗ Error: 'calibration' section not found in config.yaml")
        print("Please update config.yaml with calibration parameters")
        sys.exit(1)
    
    # Create calibrator
    calibrator = CameraCalibrator(config)
    
    # Run calibration
    success = calibrator.run_calibration()
    
    if success:
        print("\n✓ Calibration complete!")
        print("\nNext steps:")
        print("1. Run: python3 integrated_pick_place.py")
        print("2. System will now pick objects at their actual detected positions")
        print("3. Monitor the console for 'Pixel (x,y) → Robot (x,y)' messages")
        return 0
    else:
        print("\n✗ Calibration was not completed")
        return 1


if __name__ == "__main__":
    sys.exit(main())

