#!/usr/bin/env python3
"""
Test Static Pick-Place Sequence
Tests the complete pick-place sequence with rotation on static objects (no conveyor).

This script:
1. Detects static cakes/holders with OBB
2. Allows manual selection of objects
3. Executes full 8-step pick-place sequence with rotation
4. No lead compensation (objects are stationary)
5. No conveyor movement

Usage:
    # Test with camera only (visual simulation)
    python3 test_static_pick_place.py --mode visual
    
    # Test with actual robot
    python3 test_static_pick_place.py --mode robot --config config.yaml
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
    CalibrationTransform,
    RobotController,
    OBBDetector,
    smooth_angle,
    calculate_gripper_rotation_for_cake,
    calculate_placement_rotation
)


def resize_for_display(frame, max_width=1280, max_height=720):
    """Resize frame to fit laptop screen"""
    h, w = frame.shape[:2]
    scale_w = max_width / w if w > max_width else 1.0
    scale_h = max_height / h if h > max_height else 1.0
    scale = min(scale_w, scale_h)
    
    if scale < 1.0:
        new_w = int(w * scale)
        new_h = int(h * scale)
        return cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)
    return frame


class StaticPickPlaceTester:
    """Test static pick-place sequence without conveyor"""
    
    def __init__(self, config_file='config.yaml', mode='visual'):
        self.mode = mode  # 'visual' or 'robot'
        self.config = self.load_config(config_file)
        
        self.camera = None
        self.detector = None
        self.calibration = None
        self.robot = None
        
        # Tracking
        self.selected_cake = None
        self.selected_holder = None
        self.angle_history = deque(maxlen=3)
        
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
        print("STATIC PICK-PLACE TEST (No Conveyor)")
        print("="*60)
        print(f"Mode: {self.mode.upper()}")
        print("")
        
        if not self.config:
            print("✗ Configuration required")
            return False
        
        # Initialize camera
        print("[1/4] Initializing camera...")
        self.camera = OAKCamera(socket_name=self.config['camera']['socket'])
        if not self.camera.initialize():
            return False
        
        # Load detector
        print("\n[2/4] Loading OBB model...")
        model_path = self.config['camera']['model_path']
        conf_threshold = self.config['detection']['confidence_threshold']
        
        self.detector = OBBDetector(model_path, conf_threshold=conf_threshold)
        print(f"✓ Model loaded: {model_path}")
        
        # Load calibration
        print("\n[3/4] Loading calibration...")
        self.calibration = CalibrationTransform(
            self.config['calibration']['calibration_file']
        )
        if self.calibration.homography_matrix is None:
            print("✗ Calibration failed to load")
            return False
        
        # Initialize robot if in robot mode
        if self.mode == 'robot':
            print("\n[4/4] Connecting to robot...")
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
            
            print("\n⚠️  NOTE: Conveyor will NOT be started (static test)")
        else:
            print("\n[4/4] Robot simulation mode (no actual robot commands)")
        
        print("\n" + "="*60)
        print("✓ SYSTEM READY")
        print("="*60 + "\n")
        
        return True
    
    def execute_pick_place_sequence(self, cake_detection, holder_detection=None):
        """Execute the full 8-step pick-place sequence"""
        
        # Get cake info
        cake_center = cake_detection['center']
        cake_angle = smooth_angle(self.angle_history, cake_detection['angle'])
        self.angle_history.append(cake_angle)
        
        print("\n" + "="*60)
        print("EXECUTING STATIC PICK-PLACE SEQUENCE")
        print("="*60)
        
        # Transform cake to robot coordinates
        print(f"\n📍 Cake position:")
        print(f"  Pixel: ({int(cake_center[0])}, {int(cake_center[1])})")
        
        cake_robot_coords = self.calibration.pixel_to_robot(cake_center)
        print(f"  Robot: ({cake_robot_coords[0]:.2f}, {cake_robot_coords[1]:.2f}) mm")
        print(f"  Angle: {cake_angle:.1f}°")
        
        # Check workspace
        workspace_limits = self.config['calibration']['workspace_limits']
        if not self.calibration.is_in_workspace(cake_robot_coords, workspace_limits):
            print("\n✗ Cake position outside workspace - aborting")
            return False
        
        # Calculate pick position with Y offset compensation
        pick_z = self.config['robot']['pick_z_height']
        pick_y_offset = self.config['robot'].get('pick_y_offset', 0.0)
        
        pick_position = [
            cake_robot_coords[0], 
            cake_robot_coords[1] + pick_y_offset,  # Apply Y offset
            pick_z
        ]
        
        if pick_y_offset != 0.0:
            print(f"  Y offset applied: {pick_y_offset:.2f} mm")
            print(f"  Adjusted position: ({pick_position[0]:.2f}, {pick_position[1]:.2f}, {pick_position[2]:.2f})")
        
        # Calculate place position (from holder or fallback to config)
        place_position = None
        holder_angle = None
        
        if holder_detection:
            # Use holder's position
            holder_center = holder_detection['center']
            holder_angle = holder_detection['angle']
            
            print(f"\n📦 Holder position:")
            print(f"  Pixel: ({int(holder_center[0])}, {int(holder_center[1])})")
            
            holder_robot_coords = self.calibration.pixel_to_robot(holder_center)
            print(f"  Robot: ({holder_robot_coords[0]:.2f}, {holder_robot_coords[1]:.2f}) mm")
            print(f"  Angle: {holder_angle:.1f}°")
            
            # Use holder position with configurable place Z height and Y offset
            place_z = self.config['robot'].get('place_z_height', self.config['robot']['place_position'][2])
            place_y_offset = self.config['robot'].get('place_y_offset', 0.0)
            
            place_position = [
                holder_robot_coords[0], 
                holder_robot_coords[1] + place_y_offset,  # Apply Y offset for placement
                place_z
            ]
            
            if place_y_offset != 0.0:
                print(f"  Placement Y offset applied: {place_y_offset:.2f} mm")
                print(f"  Adjusted holder position: ({place_position[0]:.2f}, {place_position[1]:.2f}, {place_position[2]:.2f})")
            
            # Warn if outside workspace (but still use it)
            if not self.calibration.is_in_workspace(holder_robot_coords, workspace_limits):
                print("  ⚠️  Warning: Holder position outside configured workspace")
                print(f"     Workspace: X[{workspace_limits['x_min']}, {workspace_limits['x_max']}], Y[{workspace_limits['y_min']}, {workspace_limits['y_max']}]")
                print(f"     Holder: X={holder_robot_coords[0]:.2f}, Y={holder_robot_coords[1]:.2f}")
                print("  ℹ️  Will attempt to use holder position anyway")
            
            placement_rotation = calculate_placement_rotation(cake_angle, holder_angle)
            print(f"\n🔄 Placement rotation: {placement_rotation:.1f}°")
        else:
            # No holder selected, use fallback position
            place_position = self.config['robot']['place_position']
            print(f"\n📦 No holder selected, using fallback position: {place_position}")
        
        # Calculate gripper rotation to match cake
        gripper_rotation = calculate_gripper_rotation_for_cake(cake_angle)
        print(f"\n🔄 Gripper rotation to match cake: {gripper_rotation:.1f}°")
        
        # Execute sequence
        if self.mode == 'robot':
            self._execute_robot_sequence(pick_position, place_position, gripper_rotation, cake_angle, holder_angle)
        else:
            self._simulate_sequence(pick_position, place_position, gripper_rotation, cake_angle, holder_angle)
        
        print("\n✓ Pick-place sequence complete!")
        print("="*60 + "\n")
        
        return True
    
    def _execute_robot_sequence(self, pick_position, place_position, gripper_rotation, cake_angle, holder_angle=None):
        """Execute actual robot commands"""
        timing = self.config['timing']
        robot_config = self.config['robot']
        
        print("\n🤖 EXECUTING ROBOT SEQUENCE")
        
        try:
            # STEP 1: Rotate gripper to match cake BEFORE moving
            print(f"\n[1/9] Rotating gripper to match cake: {gripper_rotation:.1f}°")
            self.robot.rotate_gripper(gripper_rotation, delay=timing.get('gripper_delay', 0.5))
            print(f"  ✓ Rotated to match cake orientation")
            
            # STEP 2: Move to hover position above cake (Z=0 to avoid breaking cake)
            hover_position = [pick_position[0], pick_position[1], 0.0]
            print(f"\n[2/9] Moving to HOVER above cake: {hover_position}")
            self.robot.move_ik(*hover_position)
            time.sleep(timing['home_to_pick_delay'])
            print(f"  ✓ At hover position")
            
            # STEP 3: Move straight down to pick position
            print(f"\n[3/9] Moving DOWN to PICK: {pick_position}")
            self.robot.move_ik(*pick_position)
            time.sleep(timing.get('hover_to_pick_delay', 0.3))
            print(f"  ✓ At pick position")
            
            # STEP 4: Grip
            print(f"\n[4/9] Gripping...")
            time.sleep(timing.get('settling_time', 0.05))
            self.robot.grip()
            time.sleep(timing['gripper_delay'])
            print(f"  ✓ Gripped")
            
            # STEP 4: Lift
            lift_z = pick_position[2] + robot_config['post_pick_lift']
            print(f"\n[5/9] Lifting to {lift_z:.1f}mm")
            self.robot.move_ik(pick_position[0], pick_position[1], lift_z)
            time.sleep(timing['pick_to_lift_delay'])
            print(f"  ✓ Lifted")
            
            # STEP 5: Move to place position (holder's position)
            print(f"\n[6/9] Moving to PLACE (holder position): {place_position}")
            self.robot.move_ik(*place_position)
            time.sleep(timing['lift_to_place_delay'])
            print(f"  ✓ At place position")
            
            # STEP 6: Rotate to match holder (if needed)
            if holder_angle is not None:
                rotation = calculate_placement_rotation(cake_angle, holder_angle)
                if abs(rotation) > 1.0:
                    print(f"\n[7/9] Rotating to match holder: {rotation:.1f}°")
                    self.robot.rotate_gripper(rotation, delay=timing.get('gripper_delay', 0.5))
                    print(f"  ✓ Rotated to match holder orientation")
                else:
                    print(f"\n[7/9] No rotation needed (already aligned)")
            else:
                print(f"\n[7/9] No holder detected - skipping rotation")
            
            # STEP 7: Release
            print(f"\n[8/9] Releasing...")
            time.sleep(timing.get('place_settling_delay', 0.3))
            self.robot.release()
            time.sleep(timing['gripper_delay'])
            print(f"  ✓ Released")
            
            # STEP 8: Return home
            home_position = robot_config['home_position']
            print(f"\n[9/9] Returning to HOME: {home_position}")
            self.robot.move_ik(*home_position)
            time.sleep(timing['place_to_home_delay'])
            print(f"  ✓ Home")
            
        except Exception as e:
            print(f"\n✗ Robot sequence failed: {e}")
            import traceback
            traceback.print_exc()
            raise
    
    def _simulate_sequence(self, pick_position, place_position, gripper_rotation, cake_angle, holder_angle=None):
        """Simulate sequence (visual mode)"""
        print("\n💡 SIMULATING SEQUENCE (Visual Mode)")
        
        timing = self.config['timing']
        robot_config = self.config['robot']
        
        steps = [
            (f"Rotate gripper to match cake: {gripper_rotation:.1f}°", timing.get('gripper_delay', 0.5)),
            (f"Move to HOVER above cake: [{pick_position[0]:.2f}, {pick_position[1]:.2f}, 0.0]", timing['home_to_pick_delay']),
            (f"Move DOWN to PICK: {pick_position}", timing.get('hover_to_pick_delay', 0.3)),
            (f"Grip", timing['gripper_delay']),
            (f"Lift to {pick_position[2] + robot_config['post_pick_lift']:.1f}mm", timing['pick_to_lift_delay']),
            (f"Move to PLACE (holder position): {place_position}", timing['lift_to_place_delay']),
            (f"Rotate to match holder" if holder_angle else "No holder rotation", timing.get('gripper_delay', 0.5)),
            (f"Release", timing['gripper_delay']),
            (f"Return HOME: {robot_config['home_position']}", timing['place_to_home_delay'])
        ]
        
        for i, (step_desc, delay) in enumerate(steps, 1):
            print(f"\n[{i}/9] {step_desc}")
            time.sleep(delay * 0.5)  # Faster simulation
            print(f"  ✓ Complete")
    
    def run(self):
        """Run static pick-place test"""
        print("🎥 Starting static pick-place test...")
        print("\nPlace objects in view and press:")
        print("  [1] - Select cake #1")
        print("  [2] - Select cake #2")
        print("  [3] - Select cake #3")
        print("  [h] - Select holder #1")
        print("  [Enter/Space] - Execute pick-place on selected cake")
        print("  [c] - Clear selection")
        print("  [q] - Quit")
        print("")
        
        frame_count = 0
        
        try:
            while True:
                frame_count += 1
                
                # Get frame
                frame = self.camera.get_frame()
                if frame is None:
                    time.sleep(0.01)
                    continue
                
                # Run detection
                detections = self.detector.detect(frame)
                cakes = [d for d in detections if d['class'] == 'cake']
                holders = [d for d in detections if d['class'] == 'holder']
                
                # Draw detections
                display_frame = self.detector.draw_detections(frame.copy(), detections)
                
                # Highlight selected objects
                if self.selected_cake:
                    center = tuple(self.selected_cake['center'].astype(int))
                    cv2.circle(display_frame, center, 100, (0, 255, 0), 4)
                    cv2.putText(display_frame, "SELECTED CAKE", (center[0] - 80, center[1] - 110),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                
                if self.selected_holder:
                    center = tuple(self.selected_holder['center'].astype(int))
                    cv2.circle(display_frame, center, 100, (255, 0, 255), 4)
                    cv2.putText(display_frame, "SELECTED HOLDER", (center[0] - 90, center[1] - 110),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 0, 255), 2)
                
                # Add status overlay
                status_y = 30
                cv2.putText(display_frame, f"Cakes: {len(cakes)} | Holders: {len(holders)}", 
                           (10, status_y), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
                status_y += 35
                
                # Show numbered cakes
                for i, cake in enumerate(cakes[:3], 1):
                    center = tuple(cake['center'].astype(int))
                    cv2.putText(display_frame, str(i), (center[0] - 10, center[1] + 10),
                               cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 255), 3)
                
                # Show numbered holders
                for i, holder in enumerate(holders[:3], 1):
                    center = tuple(holder['center'].astype(int))
                    cv2.putText(display_frame, f"H{i}", (center[0] - 15, center[1] + 10),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 0, 255), 2)
                
                # Selection status
                if self.selected_cake:
                    cv2.putText(display_frame, "✓ Cake selected", (10, status_y),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
                    status_y += 30
                
                if self.selected_holder:
                    cv2.putText(display_frame, "✓ Holder selected", (10, status_y),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 0, 255), 2)
                    status_y += 30
                
                if self.selected_cake:
                    cv2.putText(display_frame, "Press [Enter/Space] to execute", (10, status_y),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
                
                # Resize and display
                display_frame = resize_for_display(display_frame)
                cv2.imshow('Static Pick-Place Test', display_frame)
                
                # Handle keyboard input
                key = cv2.waitKey(1) & 0xFF
                
                if key == ord('q'):
                    print("\n⏹️  Stopping...")
                    break
                
                elif key == ord('1') and len(cakes) >= 1:
                    self.selected_cake = cakes[0]
                    print(f"\n✓ Selected cake #1 at ({int(cakes[0]['center'][0])}, {int(cakes[0]['center'][1])})")
                
                elif key == ord('2') and len(cakes) >= 2:
                    self.selected_cake = cakes[1]
                    print(f"\n✓ Selected cake #2 at ({int(cakes[1]['center'][0])}, {int(cakes[1]['center'][1])})")
                
                elif key == ord('3') and len(cakes) >= 3:
                    self.selected_cake = cakes[2]
                    print(f"\n✓ Selected cake #3 at ({int(cakes[2]['center'][0])}, {int(cakes[2]['center'][1])})")
                
                elif key == ord('h') and len(holders) >= 1:
                    self.selected_holder = holders[0]
                    print(f"\n✓ Selected holder #1 at ({int(holders[0]['center'][0])}, {int(holders[0]['center'][1])})")
                
                elif key == ord('c'):
                    self.selected_cake = None
                    self.selected_holder = None
                    self.angle_history.clear()
                    print("\n✓ Selection cleared")
                
                elif key in [13, 32]:  # Enter or Space
                    if self.selected_cake:
                        success = self.execute_pick_place_sequence(
                            self.selected_cake, 
                            self.selected_holder
                        )
                        if success:
                            # Clear selection after execution
                            self.selected_cake = None
                            self.selected_holder = None
                            self.angle_history.clear()
                    else:
                        print("\n⚠️  No cake selected. Press [1-3] to select a cake first.")
                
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
    parser = argparse.ArgumentParser(description='Test Static Pick-Place (No Conveyor)')
    parser.add_argument('--mode', choices=['visual', 'robot'], default='visual',
                       help='Test mode: visual (simulation) or robot (actual commands)')
    parser.add_argument('--config', default='config.yaml',
                       help='Configuration file')
    args = parser.parse_args()
    
    if args.mode == 'robot':
        print("⚠️  WARNING: This will execute actual pick-place movements!")
        print("⚠️  Make sure:")
        print("  - Robot is homed and ready")
        print("  - Objects are in workspace")
        print("  - Pick/place positions are safe")
        print("  - Conveyor will NOT be started (static test)")
        print("")
        response = input("Continue? (yes/no): ").strip().lower()
        if response not in ['yes', 'y']:
            print("Cancelled")
            return 0
    
    tester = StaticPickPlaceTester(config_file=args.config, mode=args.mode)
    
    if not tester.initialize():
        print("✗ Initialization failed")
        return 1
    
    tester.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())


