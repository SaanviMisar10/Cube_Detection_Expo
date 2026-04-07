#!/usr/bin/env python3
"""
Test Orientation Matching Logic
Tests the angle detection from camera and matches it with robot 4th axis rotation.

This script:
1. Detects cakes/holders with OBB (shows angles)
2. Calculates required gripper rotation
3. Shows visual representation of rotation
4. Optionally sends rotation commands to robot for verification

Usage:
    # Test with camera only (visual simulation)
    python3 test_orientation_matching.py --mode visual
    
    # Test with camera + robot (sends actual rotation commands)
    python3 test_orientation_matching.py --mode robot --config config.yaml
"""

import sys
import time
import argparse
import yaml
import numpy as np
import cv2
from collections import deque

# Import components
from obb_pick_place import (
    OAKCamera,
    RobotController,
    OBBDetector,
    smooth_angle,
    calculate_gripper_rotation_for_cake,
    calculate_placement_rotation
)


def resize_for_display(frame, max_width=1280, max_height=720):
    """Resize frame to fit laptop screen while maintaining aspect ratio"""
    h, w = frame.shape[:2]
    scale_w = max_width / w if w > max_width else 1.0
    scale_h = max_height / h if h > max_height else 1.0
    scale = min(scale_w, scale_h)
    
    if scale < 1.0:
        new_w = int(w * scale)
        new_h = int(h * scale)
        return cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)
    return frame


def draw_angle_visualization(frame, center, angle_deg, color, label, radius=60):
    """Draw angle visualization with arrow and text"""
    cx, cy = int(center[0]), int(center[1])
    
    # Draw circle
    cv2.circle(frame, (cx, cy), radius, color, 2)
    
    # Draw angle arrow
    angle_rad = np.deg2rad(angle_deg)
    end_x = int(cx + radius * np.cos(angle_rad))
    end_y = int(cy + radius * np.sin(angle_rad))
    cv2.arrowedLine(frame, (cx, cy), (end_x, end_y), color, 3, tipLength=0.3)
    
    # Draw angle text
    angle_text = f"{angle_deg:.1f}°"
    cv2.putText(frame, angle_text, (cx - 30, cy - radius - 10),
               cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
    
    # Draw label
    cv2.putText(frame, label, (cx - 30, cy + radius + 25),
               cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)


def draw_gripper_rotation_panel(frame, cake_angle, gripper_rotation, holder_angle=None):
    """Draw a panel showing rotation calculations"""
    panel_height = 200
    panel_width = frame.shape[1]
    panel = np.zeros((panel_height, panel_width, 3), dtype=np.uint8)
    
    # Title
    cv2.putText(panel, "ROTATION MATCHING", (10, 30),
               cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
    
    # Cake angle
    cv2.putText(panel, f"1. Cake Angle (detected):", (10, 60),
               cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
    cv2.putText(panel, f"{cake_angle:.1f}°", (250, 60),
               cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
    
    # Arrow
    cv2.arrowedLine(panel, (30, 75), (30, 95), (255, 255, 0), 2)
    
    # Gripper rotation
    cv2.putText(panel, f"2. Gripper Rotation (calculated):", (10, 110),
               cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
    cv2.putText(panel, f"{gripper_rotation:.1f}°", (280, 110),
               cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
    
    # Clamped warning
    if abs(gripper_rotation) >= 90:
        cv2.putText(panel, "⚠ CLAMPED TO [-90, 90]", (450, 110),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 165, 255), 1)
    
    # Holder angle if available
    if holder_angle is not None:
        cv2.arrowedLine(panel, (30, 125), (30, 145), (255, 255, 0), 2)
        
        cv2.putText(panel, f"3. Holder Angle (detected):", (10, 160),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        cv2.putText(panel, f"{holder_angle:.1f}°", (250, 160),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
        
        placement_rot = calculate_placement_rotation(cake_angle, holder_angle)
        cv2.putText(panel, f"4. Placement Rotation:", (350, 160),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        cv2.putText(panel, f"{placement_rot:.1f}°", (570, 160),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 0, 255), 2)
    
    return panel


def draw_robot_gripper_simulation(width=400, height=300, angle_deg=0, label="Current"):
    """Draw a simple gripper simulation at specified angle"""
    sim = np.zeros((height, width, 3), dtype=np.uint8)
    
    center_x, center_y = width // 2, height // 2
    
    # Draw title
    cv2.putText(sim, label, (10, 30),
               cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    
    # Draw angle text
    cv2.putText(sim, f"{angle_deg:.1f}°", (10, height - 20),
               cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
    
    # Draw gripper (simplified rectangle that rotates)
    gripper_length = 100
    gripper_width = 30
    
    # Rotate the gripper
    angle_rad = np.deg2rad(angle_deg)
    
    # Gripper points (before rotation)
    points = np.array([
        [-gripper_width/2, -gripper_length/2],
        [gripper_width/2, -gripper_length/2],
        [gripper_width/2, gripper_length/2],
        [-gripper_width/2, gripper_length/2]
    ])
    
    # Rotation matrix
    cos_a, sin_a = np.cos(angle_rad), np.sin(angle_rad)
    rotation_matrix = np.array([[cos_a, -sin_a], [sin_a, cos_a]])
    
    # Rotate and translate
    rotated_points = points @ rotation_matrix.T
    rotated_points[:, 0] += center_x
    rotated_points[:, 1] += center_y
    rotated_points = rotated_points.astype(np.int32)
    
    # Draw gripper body
    cv2.fillPoly(sim, [rotated_points], (100, 100, 100))
    cv2.polylines(sim, [rotated_points], True, (255, 255, 255), 2)
    
    # Draw gripper fingers (jaws)
    finger_length = 40
    end_x = int(center_x + finger_length * np.cos(angle_rad))
    end_y = int(center_y + finger_length * np.sin(angle_rad))
    cv2.arrowedLine(sim, (center_x, center_y), (end_x, end_y), 
                   (0, 255, 0), 3, tipLength=0.3)
    
    # Draw reference angle (0 degrees = horizontal right)
    cv2.line(sim, (center_x, center_y), (center_x + 60, center_y), 
            (0, 0, 255), 1, cv2.LINE_AA)
    cv2.putText(sim, "0°", (center_x + 65, center_y + 5),
               cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 255), 1)
    
    return sim


class OrientationTester:
    """Test orientation matching between camera detection and robot rotation"""
    
    def __init__(self, config_file='config.yaml', mode='visual'):
        self.mode = mode  # 'visual' or 'robot'
        self.config = self.load_config(config_file)
        
        self.camera = None
        self.detector = None
        self.robot = None
        
        # Tracking
        self.angle_history = deque(maxlen=3)
        self.last_robot_angle = 0.0
        
    def load_config(self, config_file):
        """Load configuration"""
        try:
            with open(config_file, 'r') as f:
                return yaml.safe_load(f)
        except Exception as e:
            print(f"✗ Failed to load config: {e}")
            return None
    
    def initialize(self):
        """Initialize components"""
        print("="*60)
        print("ORIENTATION MATCHING TEST")
        print("="*60)
        print(f"Mode: {self.mode.upper()}")
        print("")
        
        # Initialize camera
        print("[1/3] Initializing camera...")
        socket = self.config['camera']['socket'] if self.config else 'CAM_A'
        self.camera = OAKCamera(socket_name=socket)
        if not self.camera.initialize():
            return False
        
        # Load detector
        print("\n[2/3] Loading OBB model...")
        model_path = self.config['camera']['model_path'] if self.config else 'yolo-obb/runs/obb/train3/weights/best.pt'
        conf_threshold = self.config['detection']['confidence_threshold'] if self.config else 0.5
        
        self.detector = OBBDetector(model_path, conf_threshold=conf_threshold)
        print(f"✓ Model loaded: {model_path}")
        
        # Initialize robot if in robot mode
        if self.mode == 'robot':
            print("\n[3/3] Connecting to robot...")
            if not self.config:
                print("✗ Config required for robot mode")
                return False
            
            self.robot = RobotController(
                port=self.config['serial']['port'],
                baud_rate=self.config['serial']['baud_rate']
            )
            if not self.robot.connect():
                return False
            
            # Home the robot
            print("Moving to home position...")
            self.robot.home()
            time.sleep(1)
        else:
            print("\n[3/3] Robot simulation mode (no actual robot commands)")
        
        print("\n" + "="*60)
        print("✓ SYSTEM READY")
        print("="*60 + "\n")
        
        return True
    
    def run(self):
        """Run orientation matching test"""
        print("🎥 Starting orientation matching test...")
        print("\nControls:")
        print("  'r' - Rotate robot to match detected angle (robot mode only)")
        print("  's' - Save screenshot")
        print("  'f' - Toggle FPS display")
        print("  'h' - Home robot (robot mode only)")
        print("  'q' - Quit")
        print("")
        
        frame_count = 0
        show_fps = False
        fps_start = time.time()
        
        try:
            while True:
                frame_count += 1
                
                # Get frame
                frame = self.camera.get_frame()
                if frame is None:
                    time.sleep(0.01)
                    continue
                
                # Run detection
                detect_start = time.time()
                detections = self.detector.detect(frame)
                detect_time = time.time() - detect_start
                
                # Separate by class
                cakes = [d for d in detections if d['class'] in ('cake', 'cube')]
                holders = [d for d in detections if d['class'] == 'holder']
                
                # Draw detections
                display_frame = self.detector.draw_detections(frame.copy(), detections)
                
                # Process first cube/cake if available
                selected_cake = None
                selected_holder = None
                gripper_rotation = 0.0
                
                if cakes:
                    selected_cake = cakes[0]
                    
                    # Smooth angle
                    smoothed_angle = smooth_angle(self.angle_history, selected_cake['angle'])
                    self.angle_history.append(smoothed_angle)
                    
                    # Calculate gripper rotation
                    gripper_rotation = calculate_gripper_rotation_for_cake(smoothed_angle)
                    
                    # Draw angle visualization on detected cube/cake
                    draw_angle_visualization(
                        display_frame, 
                        selected_cake['center'], 
                        smoothed_angle, 
                        (0, 255, 255),  # Yellow
                        "Cube",
                        radius=80
                    )
                    
                    # Log
                    print(f"🧊 Cube detected: angle={smoothed_angle:.1f}° → gripper={gripper_rotation:.1f}°")
                    
                    # Match to holder
                    if holders:
                        selected_holder = holders[0]  # Take first holder
                        
                        # Draw angle visualization on holder
                        draw_angle_visualization(
                            display_frame,
                            selected_holder['center'],
                            selected_holder['angle'],
                            (255, 0, 255),  # Magenta
                            "Holder",
                            radius=80
                        )
                        
                        placement_rot = calculate_placement_rotation(smoothed_angle, selected_holder['angle'])
                        print(f"📦 Holder detected: angle={selected_holder['angle']:.1f}° → placement={placement_rot:.1f}°")
                
                # Create rotation panel
                if selected_cake:
                    holder_angle = selected_holder['angle'] if selected_holder else None
                    rotation_panel = draw_gripper_rotation_panel(
                        display_frame,
                        smoothed_angle,
                        gripper_rotation,
                        holder_angle
                    )
                    
                    # Stack panels vertically
                    display_frame = np.vstack([display_frame, rotation_panel])
                    
                    # Create gripper simulation panels
                    sim_current = draw_robot_gripper_simulation(
                        angle_deg=self.last_robot_angle,
                        label="Current Gripper"
                    )
                    sim_target = draw_robot_gripper_simulation(
                        angle_deg=gripper_rotation,
                        label="Target Rotation"
                    )
                    
                    # Stack gripper simulations horizontally
                    gripper_panel = np.hstack([sim_current, sim_target])
                    
                    # Add gripper panel
                    # Resize to match display width
                    panel_width = display_frame.shape[1]
                    scale = panel_width / gripper_panel.shape[1]
                    new_height = int(gripper_panel.shape[0] * scale)
                    gripper_panel_resized = cv2.resize(gripper_panel, (panel_width, new_height))
                    
                    display_frame = np.vstack([display_frame, gripper_panel_resized])
                
                # Add status overlay
                y_pos = 30
                cv2.putText(display_frame, f"Frame: {frame_count} | Cubes: {len(cakes)} | Holders: {len(holders)}", 
                           (10, y_pos), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
                y_pos += 30
                
                if self.mode == 'robot':
                    status = f"Robot Angle: {self.last_robot_angle:.1f}°"
                    cv2.putText(display_frame, status, (10, y_pos), 
                               cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
                    y_pos += 30
                
                if show_fps:
                    elapsed = time.time() - fps_start
                    fps = frame_count / elapsed if elapsed > 0 else 0
                    fps_text = f"FPS: {fps:.1f} | Inference: {detect_time*1000:.1f}ms"
                    cv2.putText(display_frame, fps_text, (10, y_pos),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 2)
                
                # Resize for display
                display_frame = resize_for_display(display_frame, max_height=900)
                cv2.imshow('Orientation Matching Test', display_frame)
                
                # Handle keyboard input
                key = cv2.waitKey(1) & 0xFF
                
                if key == ord('q'):
                    print("\n⏹️  Stopping...")
                    break
                
                elif key == ord('r') and selected_cake:
                    if self.mode == 'robot' and self.robot:
                        print(f"\n🔄 Rotating robot to {gripper_rotation:.1f}°...")
                        actual_angle = self.robot.rotate_gripper(gripper_rotation)
                        self.last_robot_angle = actual_angle
                        print(f"✓ Robot rotated to {actual_angle:.1f}°")
                    else:
                        print(f"\n💡 Visual mode: Would rotate to {gripper_rotation:.1f}°")
                        self.last_robot_angle = gripper_rotation
                
                elif key == ord('s'):
                    filename = f"orientation_test_{int(time.time())}.jpg"
                    cv2.imwrite(filename, display_frame)
                    print(f"📸 Saved: {filename}")
                
                elif key == ord('f'):
                    show_fps = not show_fps
                    print(f"📊 FPS display: {'ON' if show_fps else 'OFF'}")
                
                elif key == ord('h'):
                    if self.mode == 'robot' and self.robot:
                        print("\n🏠 Homing robot...")
                        self.robot.home()
                        self.last_robot_angle = 0.0
                        print("✓ Robot homed")
                    else:
                        print("\n💡 Visual mode: Would home robot")
                        self.last_robot_angle = 0.0
                
                time.sleep(0.01)
        
        except KeyboardInterrupt:
            print("\n\nInterrupted by user")
        
        finally:
            self.cleanup()
    
    def cleanup(self):
        """Cleanup resources"""
        print("\nCleaning up...")
        if self.robot:
            try:
                self.robot.home()
                self.robot.disconnect()
            except:
                pass
        if self.camera:
            self.camera.release()
        cv2.destroyAllWindows()
        print("✓ Cleanup complete")


def main():
    parser = argparse.ArgumentParser(description='Test Orientation Matching')
    parser.add_argument('--mode', choices=['visual', 'robot'], default='visual',
                       help='Test mode: visual (simulation) or robot (actual commands)')
    parser.add_argument('--config', default='config.yaml',
                       help='Configuration file')
    args = parser.parse_args()
    
    if args.mode == 'robot':
        print("⚠️  WARNING: This will send rotation commands to the robot!")
        response = input("Continue? (yes/no): ").strip().lower()
        if response not in ['yes', 'y']:
            print("Cancelled")
            return 0
    
    tester = OrientationTester(config_file=args.config, mode=args.mode)
    
    if not tester.initialize():
        print("✗ Initialization failed")
        return 1
    
    tester.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
