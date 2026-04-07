#!/usr/bin/env python3
"""
SIMPLE GRIPPER ANGLE CALIBRATION TOOL
Shows live camera feed with detected angles + manual gripper control.

Author: AI Assistant
Date: 2024
"""

import serial
import time
import yaml
import sys
import argparse
import cv2
import numpy as np
import depthai as dai
from ultralytics import YOLO
import threading


class GripperCalibrator:
    def __init__(self, config_file='config.yaml'):
        """Initialize calibrator"""
        print("\n" + "="*70)
        print("SIMPLE GRIPPER ANGLE CALIBRATION")
        print("="*70)
        
        # Load config
        with open(config_file, 'r') as f:
            self.config = yaml.safe_load(f)
        
        # Initialize camera
        print("\nInitializing camera...")
        self.init_camera()
        
        # Load YOLO model
        model_path = self.config['camera']['model_path']
        print(f"Loading YOLO model: {model_path}")
        self.model = YOLO(model_path)
        self.class_names = self.model.names if hasattr(self.model, 'names') else {0: 'holder', 1: 'cake'}
        
        # Connect to robot
        print("Connecting to robot...")
        self.init_robot()
        
        # Calibration data
        self.test_points = []
        self.last_detected_angle = None
        self.running = True
        
        print("\n✓ All systems ready!\n")
    
    def init_camera(self):
        """Initialize OAK-D Lite camera"""
        try:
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
            
            if cam_socket is None:
                raise Exception("No camera found")
            
            # Create camera node
            self.camera = self.pipeline.create(dai.node.Camera).build(cam_socket)
            self.queue = self.camera.requestFullResolutionOutput().createOutputQueue(maxSize=4, blocking=False)
            self.pipeline.start()
            
            print("✓ Camera initialized")
        except Exception as e:
            print(f"ERROR: Failed to initialize camera: {e}")
            sys.exit(1)
    
    def init_robot(self):
        """Connect to robot"""
        try:
            port = self.config['serial']['port']
            baud = self.config['serial']['baud_rate']
            
            self.serial = serial.Serial(port, baud, timeout=1)
            time.sleep(2)
            print(f"✓ Robot connected on {port}")
        except Exception as e:
            print(f"ERROR: Failed to connect to robot: {e}")
            sys.exit(1)
    
    def get_frame(self):
        """Get frame from camera"""
        video_in = self.queue.tryGet()
        if video_in is None:
            return None
        return video_in.getCvFrame()
    
    def detect_cakes(self, frame):
        """Detect cakes and return their angles"""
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
            cv2.polylines(display, [corners], True, (0, 255, 0), 3)
            
            # Draw center
            cv2.circle(display, tuple(center), 8, (0, 0, 255), -1)
            
            # Draw angle line
            length = 80
            end_x = int(center[0] + length * np.cos(np.radians(angle)))
            end_y = int(center[1] + length * np.sin(np.radians(angle)))
            cv2.arrowedLine(display, tuple(center), (end_x, end_y), (255, 0, 0), 4, tipLength=0.3)
            
            # Draw angle text (large and clear)
            text = f"{angle:.1f}"
            cv2.putText(display, text, (center[0] + 20, center[1] - 20),
                       cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 255, 255), 4)
        
        return display
    
    def rotate_gripper(self, angle):
        """Rotate gripper to specified angle"""
        angle = max(-90.0, min(90.0, angle))
        self.serial.write(f"orin {angle:.2f}\n".encode())
        self.serial.flush()
        time.sleep(0.3)
        print(f"  → Gripper rotated to {angle:.1f}°")
    
    def camera_thread(self):
        """Run camera feed in separate thread"""
        cv2.namedWindow('Gripper Calibration - Camera Feed', cv2.WINDOW_NORMAL)
        cv2.resizeWindow('Gripper Calibration - Camera Feed', 1280, 720)
        
        while self.running:
            frame = self.get_frame()
            if frame is None:
                time.sleep(0.01)
                continue
            
            # Detect cakes
            cakes = self.detect_cakes(frame)
            
            # Update last detected angle
            if cakes:
                self.last_detected_angle = cakes[0]['angle']
            
            # Draw detections
            display = self.draw_detections(frame, cakes)
            
            # Add instructions overlay
            h, w = display.shape[:2]
            overlay = display.copy()
            cv2.rectangle(overlay, (10, 10), (w-10, 150), (0, 0, 0), -1)
            cv2.addWeighted(overlay, 0.7, display, 0.3, 0, display)
            
            cv2.putText(display, "GRIPPER CALIBRATION", (20, 40),
                       cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 255), 2)
            
            if cakes:
                cv2.putText(display, f"Camera Angle: {self.last_detected_angle:.1f}", (20, 80),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
                cv2.putText(display, "Type gripper angle in terminal", (20, 120),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            else:
                cv2.putText(display, "No cake detected - place cake in view", (20, 80),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
            
            # Resize for display
            if w > 1920:
                scale = 1920 / w
                display = cv2.resize(display, (int(w*scale), int(h*scale)))
            
            cv2.imshow('Gripper Calibration - Camera Feed', display)
            
            if cv2.waitKey(1) & 0xFF == ord('q'):
                self.running = False
                break
        
        cv2.destroyAllWindows()
    
    def run(self):
        """Run calibration"""
        print("="*70)
        print("INSTRUCTIONS:")
        print("="*70)
        print("""
1. Camera feed window shows live detection with cake angles
2. In this terminal, type gripper angles to test
3. When gripper aligns with cake, type 'y' and confirm camera angle
4. Test 2-3 different cake orientations
5. Script will calculate offset and scale automatically
6. Type 'q' to finish and see results

CONTROLS:
- Type gripper angle (e.g., 45, -30, 0) and press ENTER
- Type 'q' to quit and see calibration results
        """)
        print("="*70)
        
        # Start camera thread
        cam_thread = threading.Thread(target=self.camera_thread, daemon=True)
        cam_thread.start()
        
        time.sleep(1)  # Let camera start
        
        print("\nReady! Camera feed should be visible.")
        print("Type gripper angles to test (or 'q' to quit)")
        print("-" * 70)
        
        try:
            while self.running:
                try:
                    user_input = input("\nGripper angle (-90 to 90): ").strip()
                except EOFError:
                    break
                
                if user_input.lower() in ['q', 'quit', 'exit']:
                    self.running = False
                    break
                
                if not user_input:
                    continue
                
                try:
                    angle = float(user_input)
                    
                    if angle < -90 or angle > 90:
                        print(f"⚠ Angle {angle}° out of range! Clamping to [-90, 90]")
                    
                    self.rotate_gripper(angle)
                    
                    # Ask if aligned
                    aligned = input("  Was gripper aligned with cake? (y/n): ").strip().lower()
                    if aligned == 'y':
                        if self.last_detected_angle is not None:
                            camera_angle = self.last_detected_angle
                            print(f"  Using detected camera angle: {camera_angle:.1f}°")
                            
                            # Confirm
                            confirm = input(f"  Confirm camera angle is {camera_angle:.1f}°? (y/n): ").strip().lower()
                            if confirm == 'y':
                                self.test_points.append({
                                    'camera': camera_angle,
                                    'gripper': angle
                                })
                                print(f"  ✓ Saved: Camera={camera_angle:.1f}° → Gripper={angle:.1f}°")
                        else:
                            print("  ⚠ No cake detected, cannot save point")
                
                except ValueError:
                    print("⚠ Invalid input. Please enter a number")
        
        except KeyboardInterrupt:
            print("\n\nInterrupted by user")
            self.running = False
        
        finally:
            self.cleanup()
    
    def cleanup(self):
        """Cleanup resources"""
        self.running = False
        time.sleep(0.5)
        
        if hasattr(self, 'serial') and self.serial.is_open:
            self.serial.close()
            print("\n✓ Robot disconnected")
        
        if hasattr(self, 'device'):
            self.device.close()
        
        cv2.destroyAllWindows()
        
        # Show calibration results
        self.show_results()
    
    def show_results(self):
        """Show calibration results"""
        if not self.test_points:
            print("\nNo calibration points collected.")
            return
        
        print("\n" + "="*70)
        print("CALIBRATION DATA COLLECTED")
        print("="*70)
        print("\nYour test points:")
        for i, pt in enumerate(self.test_points, 1):
            print(f"  {i}. Camera: {pt['camera']:6.1f}° → Gripper: {pt['gripper']:6.1f}°")
        
        # Calculate offset/scale
        if len(self.test_points) >= 2:
            print("\nCalculating calibration...")
            
            p1, p2 = self.test_points[0], self.test_points[1]
            
            if abs(p2['camera'] - p1['camera']) > 0.1:
                scale = (p2['gripper'] - p1['gripper']) / (p2['camera'] - p1['camera'])
                offset = p1['gripper'] - (scale * p1['camera'])
                
                print(f"\n✓ Suggested calibration:")
                print(f"  angle_scale: {scale:.3f}")
                print(f"  angle_offset: {offset:.3f}")
                
                print(f"\nVerification:")
                for pt in self.test_points:
                    predicted = pt['camera'] * scale + offset
                    error = predicted - pt['gripper']
                    print(f"  Camera {pt['camera']:6.1f}° → Predicted {predicted:6.1f}° (error: {error:+.1f}°)")
                
                print(f"\n" + "="*70)
                print("CREATE CALIBRATION FILE:")
                print("="*70)
                print(f"\ncat > gripper_calibration.yaml << 'YAML'")
                print(f"angle_offset: {offset:.3f}")
                print(f"angle_scale: {scale:.3f}")
                print(f"num_points: {len(self.test_points)}")
                print(f"timestamp: '{time.strftime('%Y-%m-%d %H:%M:%S')}'")
                print(f"YAML")
                print("\n✓ Copy and run the command above to create the calibration file!")


def main():
    parser = argparse.ArgumentParser(description='Simple Gripper Angle Calibration')
    parser.add_argument('--config', default='config.yaml', help='Config file path')
    args = parser.parse_args()
    
    try:
        calibrator = GripperCalibrator(args.config)
        calibrator.run()
    except KeyboardInterrupt:
        print("\n\nCalibration interrupted")
    except Exception as e:
        print(f"\nERROR: {e}")
        import traceback
        traceback.print_exc()


if __name__ == '__main__':
    main()
