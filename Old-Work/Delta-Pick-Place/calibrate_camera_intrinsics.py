#!/usr/bin/env python3
"""
Camera Intrinsic Calibration Script
Calibrates camera's internal parameters (focal length, distortion coefficients)
"""

import cv2
import numpy as np
import yaml
import sys
import time
from pathlib import Path
import depthai as dai

class IntrinsicCalibrator:
    """Handles intrinsic camera calibration using ChArUco board"""
    
    def __init__(self, config: dict):
        self.config = config
        self.device = None
        self.pipeline = None
        self.q_rgb = None
        
        # Calibration parameters
        self.checkerboard_size = tuple(config['calibration']['checkerboard_size'])
        self.square_size_mm = config['calibration']['square_size_mm']
        
        # ChArUco board setup
        self.aruco_dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
        self.charuco_board = cv2.aruco.CharucoBoard(
            (self.checkerboard_size[0] + 1, self.checkerboard_size[1] + 1),
            self.square_size_mm / 1000.0,  # Convert to meters
            (self.square_size_mm * 0.75) / 1000.0,
            self.aruco_dict
        )
        self.detector_params = cv2.aruco.DetectorParameters()
        
        # Calibration data storage
        self.all_charuco_corners = []
        self.all_charuco_ids = []
        self.image_size = None
        self.min_captures = 10  # Minimum number of good captures needed
        self.capture_count = 0
        
    def initialize_camera(self) -> bool:
        """Initialize OAK-D Lite camera"""
        try:
            print("Initializing OAK-D Lite camera...")
            self.device = dai.Device()
            print("✓ Device connected")
            
            self.pipeline = dai.Pipeline(self.device)
            sockets = self.device.getConnectedCameras()
            
            # Find RGB camera
            cam_socket = None
            for socket in sockets:
                if str(socket) == "CAM_A" or socket == dai.CameraBoardSocket.CAM_A:
                    cam_socket = socket
                    break
            
            if cam_socket is None:
                for socket in sockets:
                    if "RGB" in str(socket):
                        cam_socket = socket
                        break
            
            if cam_socket is None and len(sockets) > 0:
                cam_socket = sockets[0]
            
            if cam_socket is None:
                raise Exception("No camera found")
            
            print(f"Using camera: {cam_socket}")
            
            cam_rgb = self.pipeline.create(dai.node.Camera).build(cam_socket)
            self.q_rgb = cam_rgb.requestFullResolutionOutput().createOutputQueue(maxSize=4, blocking=False)
            
            self.pipeline.start()
            print("✓ Camera initialized\n")
            return True
            
        except Exception as e:
            print(f"✗ Failed to initialize camera: {e}")
            return False
    
    def get_frame(self) -> np.ndarray:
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
    
    def detect_charuco(self, frame: np.ndarray) -> tuple:
        """Detect ChArUco board in frame"""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # Detect ArUco markers
        try:
            detector = cv2.aruco.ArucoDetector(self.aruco_dict, self.detector_params)
            marker_corners, marker_ids, _ = detector.detectMarkers(gray)
        except AttributeError:
            marker_corners, marker_ids, _ = cv2.aruco.detectMarkers(
                gray, self.aruco_dict, parameters=self.detector_params
            )
        
        vis_frame = frame.copy()
        
        if marker_ids is not None and len(marker_ids) > 3:
            cv2.aruco.drawDetectedMarkers(vis_frame, marker_corners, marker_ids)
            
            # Interpolate ChArUco corners
            try:
                retval, charuco_corners, charuco_ids = cv2.aruco.interpolateCornersCharuco(
                    marker_corners, marker_ids, gray, self.charuco_board
                )
            except AttributeError:
                try:
                    retval, charuco_corners, charuco_ids = cv2.aruco.interpolateCornersCharuco(
                        marker_corners, marker_ids, gray, self.charuco_board,
                        cameraMatrix=None, distCoeffs=None
                    )
                except:
                    return False, None, None, vis_frame
            
            if retval and retval > 10:  # Need at least 10 corners
                try:
                    cv2.aruco.drawDetectedCornersCharuco(vis_frame, charuco_corners, charuco_ids)
                except:
                    pass
                return True, charuco_corners, charuco_ids, vis_frame
        
        return False, None, None, vis_frame
    
    def capture_calibration_image(self, charuco_corners, charuco_ids):
        """Store calibration data from current frame"""
        self.all_charuco_corners.append(charuco_corners)
        self.all_charuco_ids.append(charuco_ids)
        self.capture_count += 1
        print(f"✓ Captured image {self.capture_count}/{self.min_captures}")
    
    def calculate_calibration(self):
        """Calculate camera matrix and distortion coefficients"""
        print("\n" + "="*60)
        print("Calculating Camera Calibration...")
        print("="*60)
        
        if len(self.all_charuco_corners) < self.min_captures:
            print(f"✗ Not enough captures! Need {self.min_captures}, have {len(self.all_charuco_corners)}")
            return None
        
        print(f"Processing {len(self.all_charuco_corners)} images...")
        
        # Calibrate camera
        try:
            ret, camera_matrix, dist_coeffs, rvecs, tvecs = cv2.aruco.calibrateCameraCharuco(
                self.all_charuco_corners,
                self.all_charuco_ids,
                self.charuco_board,
                self.image_size,
                None, None
            )
        except AttributeError:
            # Fallback for older OpenCV
            ret, camera_matrix, dist_coeffs, rvecs, tvecs = cv2.aruco.calibrateCameraCharuco(
                self.all_charuco_corners,
                self.all_charuco_ids,
                self.charuco_board,
                self.image_size,
                None, None,
                flags=cv2.CALIB_RATIONAL_MODEL
            )
        
        if not ret:
            print("✗ Calibration failed!")
            return None
        
        # Calculate reprojection error
        total_error = 0
        total_points = 0
        
        for i in range(len(self.all_charuco_corners)):
            # Project points
            imgpoints2, _ = cv2.projectPoints(
                self.charuco_board.getChessboardCorners()[self.all_charuco_ids[i].flatten()],
                rvecs[i], tvecs[i], camera_matrix, dist_coeffs
            )
            error = cv2.norm(self.all_charuco_corners[i], imgpoints2, cv2.NORM_L2)
            total_error += error
            total_points += len(self.all_charuco_corners[i])
        
        mean_error = total_error / total_points
        
        print(f"\n✓ Calibration successful!")
        print(f"  Mean reprojection error: {mean_error:.3f} pixels")
        print(f"\nCamera Matrix:")
        print(camera_matrix)
        print(f"\nDistortion Coefficients:")
        print(dist_coeffs.flatten())
        
        return {
            'camera_matrix': camera_matrix,
            'dist_coeffs': dist_coeffs,
            'reprojection_error': mean_error,
            'image_size': self.image_size,
            'num_images': len(self.all_charuco_corners)
        }
    
    def save_calibration(self, calib_data, filename="camera_intrinsics.yaml"):
        """Save calibration to file"""
        data = {
            'camera_matrix': calib_data['camera_matrix'].tolist(),
            'distortion_coefficients': calib_data['dist_coeffs'].tolist(),
            'image_size': list(calib_data['image_size']),
            'reprojection_error': float(calib_data['reprojection_error']),
            'num_calibration_images': int(calib_data['num_images']),
            'calibration_date': time.strftime("%Y-%m-%d %H:%M:%S"),
            'camera_type': 'OAK-D Lite',
            'notes': 'Intrinsic camera calibration (lens distortion and focal length)'
        }
        
        try:
            with open(filename, 'w') as f:
                yaml.dump(data, f, default_flow_style=False)
            print(f"\n✓ Calibration saved to {filename}")
            return True
        except Exception as e:
            print(f"\n✗ Failed to save: {e}")
            return False
    
    def run_calibration(self):
        """Main calibration loop"""
        print("\n" + "="*60)
        print("Camera Intrinsic Calibration")
        print("="*60)
        print("\nInstructions:")
        print("1. Move the ChArUco board to different positions and angles")
        print("2. Cover different parts of the image (center, edges, corners)")
        print("3. Tilt the board at various angles (not just flat)")
        print(f"4. Press SPACE to capture ({self.min_captures} captures needed)")
        print("5. Press 'c' to calculate calibration when done")
        print("6. Press 'q' to quit")
        print("="*60 + "\n")
        
        if not self.initialize_camera():
            return False
        
        calibration_done = False
        
        try:
            while not calibration_done:
                frame = self.get_frame()
                if frame is None:
                    time.sleep(0.01)
                    continue
                
                if self.image_size is None:
                    self.image_size = (frame.shape[1], frame.shape[0])
                
                # Detect ChArUco board
                success, charuco_corners, charuco_ids, vis_frame = self.detect_charuco(frame)
                
                # Draw status
                if success:
                    status = f"Board detected! Press SPACE to capture ({self.capture_count}/{self.min_captures})"
                    color = (0, 255, 0)
                else:
                    status = f"Searching for board... ({self.capture_count}/{self.min_captures})"
                    color = (0, 0, 255)
                
                cv2.putText(vis_frame, status, (10, 30),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
                
                if self.capture_count >= self.min_captures:
                    cv2.putText(vis_frame, "Press 'c' to calculate calibration", (10, 60),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
                
                cv2.imshow('Intrinsic Calibration - Move Board Around', vis_frame)
                
                key = cv2.waitKey(1) & 0xFF
                
                if key == ord('q'):
                    print("\nCalibration cancelled")
                    break
                
                elif key == ord(' '):  # Spacebar
                    if success:
                        self.capture_calibration_image(charuco_corners, charuco_ids)
                        time.sleep(0.3)  # Brief pause to prevent double-capture
                    else:
                        print("✗ No board detected!")
                
                elif key == ord('c'):
                    if self.capture_count < self.min_captures:
                        print(f"✗ Need at least {self.min_captures} captures, have {self.capture_count}")
                        continue
                    
                    calib_data = self.calculate_calibration()
                    if calib_data:
                        if self.save_calibration(calib_data):
                            print("\n" + "="*60)
                            print("✓✓✓ CALIBRATION COMPLETE ✓✓✓")
                            print("="*60)
                            calibration_done = True
        
        except KeyboardInterrupt:
            print("\n\nCalibration interrupted")
        
        finally:
            cv2.destroyAllWindows()
            if self.device:
                self.device.close()
        
        return calibration_done


def load_config(config_path: str = "config.yaml") -> dict:
    """Load configuration"""
    try:
        with open(config_path, 'r') as f:
            return yaml.safe_load(f)
    except Exception as e:
        print(f"✗ Failed to load config: {e}")
        sys.exit(1)


def main():
    print("\n" + "="*60)
    print("Camera Intrinsic Calibration Tool")
    print("Calibrates lens distortion and focal length")
    print("="*60)
    
    config = load_config()
    
    if 'calibration' not in config:
        print("\n✗ Error: 'calibration' section not found in config.yaml")
        sys.exit(1)
    
    calibrator = IntrinsicCalibrator(config)
    success = calibrator.run_calibration()
    
    if success:
        print("\nIntrinsic calibration saved to camera_intrinsics.yaml")
        print("\nYou can now:")
        print("1. Use this calibration to undistort images")
        print("2. Run extrinsic calibration for robot positioning")
        return 0
    else:
        print("\n✗ Calibration incomplete")
        return 1


if __name__ == "__main__":
    sys.exit(main())




