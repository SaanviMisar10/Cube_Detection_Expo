#!/usr/bin/env python3
"""
GRIPPER ANGLE CALIBRATION TOOL
Industrial-grade calibration for matching camera-detected angles to gripper rotation.

This tool helps you find the correct angle_offset and angle_scale to accurately
align the gripper with detected cake orientations.

Author: AI Assistant
Date: 2024
"""

import cv2
import numpy as np
import yaml
import time
import argparse
from pathlib import Path
import sys

# Add project root to path
sys.path.append(str(Path(__file__).parent))

try:
    from ultralytics import YOLO
except ImportError:
    print("ERROR: ultralytics not installed. Install with: pip install ultralytics")
    sys.exit(1)


class GripperAngleCalibrator:
    """Interactive tool for calibrating gripper angle transformation"""
    
    def __init__(self, config_file='config.yaml'):
        """Initialize calibrator"""
        print("\n" + "="*70)
        print("GRIPPER ANGLE CALIBRATION TOOL")
        print("="*70)
        
        # Load config
        with open(config_file, 'r') as f:
            self.config = yaml.safe_load(f)
        
        # Initialize camera
        self.init_camera()
        
        # Load YOLO OBB model
        model_path = self.config['camera']['model_path']
        print(f"\n✓ Loading YOLO OBB model: {model_path}")
        self.model = YOLO(model_path)
        self.class_names = self.model.names if hasattr(self.model, 'names') else {0: 'holder', 1: 'cake'}
        
        # Initialize robot connection
        self.init_robot()
        
        # Calibration data
        self.calibration_points = []
        self.current_angle_offset = 0.0
        self.current_angle_scale = 1.0
        
        print("\n✓ Calibrator initialized!")
    
    def init_camera(self):
        """Initialize camera based on config"""
        camera_type = self.config['camera']['type']
        
        if camera_type == 'oak_d_lite':
            try:
                import depthai as dai
                
                # Use DepthAI 3.0 API (from calibrate_manual_v2.py - ACTUALLY WORKING)
                self.device = dai.Device()
                self.pipeline = dai.Pipeline(self.device)
                
                # Get camera socket
                socket_name = self.config['camera'].get('socket', 'CAM_A')
                sockets = self.device.getConnectedCameras()
                
                cam_socket = None
                for socket in sockets:
                    if str(socket) == socket_name or socket == getattr(dai.CameraBoardSocket, socket_name, None):
                        cam_socket = socket
                        break
                
                if cam_socket is None and len(sockets) > 0:
                    cam_socket = sockets[0]
                    print(f"  Using camera socket: {cam_socket}")
                
                if cam_socket is None:
                    raise Exception("No camera found")
                
                # Create camera node (DepthAI 3.0 API)
                self.camera = self.pipeline.create(dai.node.Camera).build(cam_socket)
                
                # Create output queue
                self.queue = self.camera.requestFullResolutionOutput().createOutputQueue(maxSize=4, blocking=False)
                
                # Start pipeline
                self.pipeline.start()
                
                self.camera_type = 'oak_d_lite'
                print("✓ OAK-D Lite camera initialized")
            except Exception as e:
                print(f"ERROR: Failed to initialize OAK-D Lite: {e}")
                import traceback
                traceback.print_exc()
                sys.exit(1)
        else:
            print(f"ERROR: Unsupported camera type: {camera_type}")
            sys.exit(1)
    
    def init_robot(self):
        """Initialize robot connection"""
        try:
            import serial
            
            port = self.config['serial']['port']
            baud = self.config['serial']['baud_rate']
            
            self.serial = serial.Serial(port, baud, timeout=1)
            time.sleep(2)  # Wait for connection
            print(f"✓ Robot connected on {port}")
            
        except Exception as e:
            print(f"ERROR: Failed to connect to robot: {e}")
            sys.exit(1)
    
    def get_frame(self):
        """Get frame from camera"""
        if self.camera_type == 'oak_d_lite':
            video_in = self.queue.tryGet()
            if video_in is None:
                return None
            frame = video_in.getCvFrame()
            return frame
        return None
    
    def detect_cakes(self, frame):
        """Detect cakes in frame"""
        results = self.model.predict(frame, conf=0.3, verbose=False)
        cakes = []
        
        if len(results) > 0 and results[0].obb is not None:
            obb = results[0].obb
            
            for i in range(len(obb)):
                corners = obb.xyxyxyxy[i].cpu().numpy()
                conf = float(obb.conf[i])
                cls = int(obb.cls[i])
                class_name = self.class_names.get(cls, f'class_{cls}')
                
                if class_name == 'cake' and conf > 0.3:
                    center = corners.mean(axis=0)
                    
                    # Calculate angle
                    dx = corners[1][0] - corners[0][0]
                    dy = corners[1][1] - corners[0][1]
                    angle_rad = np.arctan2(dy, dx)
                    angle_deg = np.degrees(angle_rad)
                    
                    # Normalize to [-180, 180]
                    while angle_deg > 180:
                        angle_deg -= 360
                    while angle_deg < -180:
                        angle_deg += 360
                    
                    cakes.append({
                        'center': center,
                        'angle': angle_deg,
                        'confidence': conf,
                        'corners': corners
                    })
        
        return cakes
    
    def draw_detections(self, frame, cakes):
        """Draw cake detections with angles"""
        display = frame.copy()
        
        for cake in cakes:
            corners = cake['corners'].astype(int)
            center = cake['center'].astype(int)
            angle = cake['angle']
            
            # Draw OBB
            cv2.polylines(display, [corners], True, (0, 255, 0), 2)
            
            # Draw center
            cv2.circle(display, tuple(center), 5, (0, 0, 255), -1)
            
            # Draw angle line
            length = 50
            end_x = int(center[0] + length * np.cos(np.radians(angle)))
            end_y = int(center[1] + length * np.sin(np.radians(angle)))
            cv2.arrowedLine(display, tuple(center), (end_x, end_y), (255, 0, 0), 2, tipLength=0.3)
            
            # Draw angle text
            text = f"{angle:.1f}°"
            cv2.putText(display, text, (center[0] + 10, center[1] - 10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 2)
        
        return display
    
    def send_robot_command(self, command):
        """Send command to robot"""
        self.serial.write(f"{command}\n".encode())
        time.sleep(0.05)
    
    def rotate_gripper(self, angle_deg):
        """Rotate gripper to specified angle"""
        # Clamp to firmware limits
        angle_deg = max(-90.0, min(90.0, angle_deg))
        self.send_robot_command(f"orin {angle_deg:.2f}")
        print(f"  → Gripper rotated to {angle_deg:.1f}°")
    
    def calculate_transformed_angle(self, camera_angle):
        """Apply current calibration to camera angle"""
        # Apply scale and offset
        transformed = (camera_angle * self.current_angle_scale) + self.current_angle_offset
        
        # Normalize
        while transformed > 180:
            transformed -= 360
        while transformed < -180:
            transformed += 360
        
        # Clamp to gripper limits
        transformed = max(-90.0, min(90.0, transformed))
        
        return transformed
    
    def calibrate_interactive(self):
        """Interactive calibration process"""
        print("\n" + "="*70)
        print("CALIBRATION PROCEDURE")
        print("="*70)
        print("""
This tool will help you calibrate the gripper angle transformation.

PROCESS:
1. Place a cake in view of the camera
2. The camera will detect the cake and show its angle
3. Press SPACE to rotate the gripper to match the detected angle
4. Observe if the gripper aligns correctly with the cake
5. If misaligned, adjust offset/scale and try again
6. Press 'c' to capture a calibration point (when aligned)
7. Repeat with different cake orientations (at least 4 points)
8. Press 's' to save calibration

CONTROLS:
  SPACE    - Rotate gripper to match detected cake angle
  c        - Capture calibration point (gripper aligned with cake)
  +/-      - Adjust angle offset by ±5°
  [/]      - Adjust angle scale by ±0.1
  r        - Reset offset and scale to defaults
  s        - Save calibration and exit
  q        - Quit without saving
  
Current calibration:
  Offset: {:.1f}°
  Scale:  {:.2f}
        """.format(self.current_angle_offset, self.current_angle_scale))
        
        input("Press ENTER to start calibration...")
        
        cv2.namedWindow('Gripper Angle Calibration', cv2.WINDOW_NORMAL)
        cv2.resizeWindow('Gripper Angle Calibration', 1280, 720)
        
        last_detected_angle = None
        
        while True:
            frame = self.get_frame()
            if frame is None:
                continue
            
            # Detect cakes
            cakes = self.detect_cakes(frame)
            
            # Draw detections
            display = self.draw_detections(frame, cakes)
            
            # Show calibration info
            info_y = 30
            cv2.putText(display, f"Calibration Points: {len(self.calibration_points)}/4 minimum",
                       (10, info_y), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
            cv2.putText(display, f"Angle Offset: {self.current_angle_offset:.1f}° (Press +/- to adjust)",
                       (10, info_y + 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
            cv2.putText(display, f"Angle Scale: {self.current_angle_scale:.2f} (Press [/] to adjust)",
                       (10, info_y + 60), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
            
            if cakes:
                cake = cakes[0]  # Use first detected cake
                last_detected_angle = cake['angle']
                transformed_angle = self.calculate_transformed_angle(last_detected_angle)
                
                cv2.putText(display, f"Detected: {last_detected_angle:.1f}° → Gripper: {transformed_angle:.1f}°",
                           (10, info_y + 90), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                cv2.putText(display, "Press SPACE to rotate gripper",
                           (10, info_y + 120), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            else:
                cv2.putText(display, "No cake detected - place a cake in view",
                           (10, info_y + 90), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
            
            # Resize for display
            h, w = display.shape[:2]
            if w > 1920:
                scale = 1920 / w
                display = cv2.resize(display, (int(w*scale), int(h*scale)))
            
            cv2.imshow('Gripper Angle Calibration', display)
            
            # Handle keyboard input
            key = cv2.waitKey(1) & 0xFF
            
            if key == ord('q'):
                print("\nCalibration cancelled.")
                break
            
            elif key == ord(' ') and last_detected_angle is not None:
                # Rotate gripper to match detected angle
                transformed_angle = self.calculate_transformed_angle(last_detected_angle)
                print(f"\nRotating gripper: Camera={last_detected_angle:.1f}° → Gripper={transformed_angle:.1f}°")
                self.rotate_gripper(transformed_angle)
                time.sleep(0.5)
            
            elif key == ord('c') and last_detected_angle is not None:
                # Capture calibration point
                transformed_angle = self.calculate_transformed_angle(last_detected_angle)
                self.calibration_points.append({
                    'camera_angle': last_detected_angle,
                    'gripper_angle': transformed_angle,
                    'offset': self.current_angle_offset,
                    'scale': self.current_angle_scale
                })
                print(f"\n✓ Captured point {len(self.calibration_points)}: Camera={last_detected_angle:.1f}° → Gripper={transformed_angle:.1f}°")
            
            elif key == ord('+') or key == ord('='):
                self.current_angle_offset += 5.0
                print(f"\nAngle offset: {self.current_angle_offset:.1f}°")
            
            elif key == ord('-') or key == ord('_'):
                self.current_angle_offset -= 5.0
                print(f"\nAngle offset: {self.current_angle_offset:.1f}°")
            
            elif key == ord('['):
                self.current_angle_scale -= 0.1
                print(f"\nAngle scale: {self.current_angle_scale:.2f}")
            
            elif key == ord(']'):
                self.current_angle_scale += 0.1
                print(f"\nAngle scale: {self.current_angle_scale:.2f}")
            
            elif key == ord('r'):
                self.current_angle_offset = 0.0
                self.current_angle_scale = 1.0
                print("\nReset to defaults: offset=0.0°, scale=1.0")
            
            elif key == ord('s'):
                if len(self.calibration_points) >= 4:
                    self.save_calibration()
                    break
                else:
                    print(f"\n⚠ Need at least 4 calibration points (have {len(self.calibration_points)})")
        
        cv2.destroyAllWindows()
    
    def save_calibration(self):
        """Save calibration to file"""
        print("\n" + "="*70)
        print("SAVING CALIBRATION")
        print("="*70)
        
        calibration_data = {
            'angle_offset': float(self.current_angle_offset),
            'angle_scale': float(self.current_angle_scale),
            'calibration_points': self.calibration_points,
            'num_points': len(self.calibration_points),
            'timestamp': time.strftime('%Y-%m-%d %H:%M:%S')
        }
        
        # Save to gripper_calibration.yaml
        output_file = 'gripper_calibration.yaml'
        with open(output_file, 'w') as f:
            yaml.dump(calibration_data, f, default_flow_style=False)
        
        print(f"\n✓ Calibration saved to: {output_file}")
        print(f"\nCalibration Summary:")
        print(f"  Angle Offset: {self.current_angle_offset:.1f}°")
        print(f"  Angle Scale:  {self.current_angle_scale:.2f}")
        print(f"  Points:       {len(self.calibration_points)}")
        
        print("\n" + "="*70)
        print("NEXT STEPS:")
        print("="*70)
        print("""
1. The gripper calibration has been saved to gripper_calibration.yaml
2. The system will automatically load this file when running
3. Test the calibration by running: python3 obb_pick_place.py --config config.yaml
4. If alignment is still off, run this calibration again and adjust offset/scale
        """)
    
    def cleanup(self):
        """Cleanup resources"""
        if hasattr(self, 'device'):
            self.device.close()
        if hasattr(self, 'serial') and self.serial.is_open:
            self.serial.close()


def main():
    parser = argparse.ArgumentParser(description='Gripper Angle Calibration Tool')
    parser.add_argument('--config', default='config.yaml', help='Config file path')
    args = parser.parse_args()
    
    try:
        calibrator = GripperAngleCalibrator(args.config)
        calibrator.calibrate_interactive()
    except KeyboardInterrupt:
        print("\n\nCalibration interrupted by user")
    except Exception as e:
        print(f"\nERROR: {e}")
        import traceback
        traceback.print_exc()
    finally:
        if 'calibrator' in locals():
            calibrator.cleanup()


if __name__ == '__main__':
    main()
