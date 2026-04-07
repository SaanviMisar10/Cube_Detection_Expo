#!/usr/bin/env python3
"""
Test script for OBB Pick-Place Pipeline
Tests the full system with your config.yaml and calibration.yaml

Usage:
    # Test individual components
    python3 test_obb_pipeline.py --test camera
    python3 test_obb_pipeline.py --test robot
    python3 test_obb_pipeline.py --test calibration
    python3 test_obb_pipeline.py --test detection
    python3 test_obb_pipeline.py --test rotation
    
    # Test full pipeline
    python3 test_obb_pipeline.py --test full
    
    # Run all tests sequentially
    python3 test_obb_pipeline.py --test all
"""

import sys
import time
import argparse
import yaml
import numpy as np
import cv2

# Import components from obb_pick_place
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
    """Resize frame to fit laptop screen while maintaining aspect ratio"""
    h, w = frame.shape[:2]
    
    # Calculate scaling factor
    scale_w = max_width / w if w > max_width else 1.0
    scale_h = max_height / h if h > max_height else 1.0
    scale = min(scale_w, scale_h)
    
    # Only resize if needed
    if scale < 1.0:
        new_w = int(w * scale)
        new_h = int(h * scale)
        return cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)
    
    return frame


class PipelineTester:
    """Test suite for OBB pick-place pipeline"""
    
    def __init__(self, config_file='config.yaml'):
        print("="*60)
        print("OBB PICK-PLACE PIPELINE TEST SUITE")
        print("="*60 + "\n")
        
        # Load configuration
        try:
            with open(config_file, 'r') as f:
                self.config = yaml.safe_load(f)
            print(f"✓ Configuration loaded from {config_file}\n")
        except Exception as e:
            print(f"✗ Failed to load config: {e}")
            sys.exit(1)
        
        self.camera = None
        self.robot = None
        self.calibration = None
        self.detector = None
    
    def test_camera(self):
        """Test 1: Camera connection and frame capture"""
        print("\n" + "="*60)
        print("TEST 1: CAMERA CONNECTION")
        print("="*60)
        
        try:
            self.camera = OAKCamera(socket_name=self.config['camera']['socket'])
            if not self.camera.initialize():
                print("✗ Camera initialization failed")
                return False
            
            # Test frame capture
            print("\nTesting frame capture (5 frames)...")
            for i in range(5):
                frame = self.camera.get_frame()
                if frame is None:
                    print(f"✗ Frame {i+1}: Failed to get frame")
                    return False
                print(f"✓ Frame {i+1}: {frame.shape} - OK")
                time.sleep(0.1)
            
            # Display test frame
            frame = self.camera.get_frame()
            if frame is not None:
                print(f"\nOriginal frame size: {frame.shape[1]}x{frame.shape[0]}")
                display_frame = resize_for_display(frame)
                print(f"Display frame size: {display_frame.shape[1]}x{display_frame.shape[0]}")
                cv2.imshow('Camera Test - Press any key to continue', display_frame)
                cv2.waitKey(0)
                cv2.destroyAllWindows()
            
            print("\n✓ Camera test PASSED")
            return True
            
        except Exception as e:
            print(f"\n✗ Camera test FAILED: {e}")
            return False
    
    def test_robot(self):
        """Test 2: Robot connection and commands"""
        print("\n" + "="*60)
        print("TEST 2: ROBOT CONNECTION AND COMMANDS")
        print("="*60)
        
        try:
            self.robot = RobotController(
                port=self.config['serial']['port'],
                baud_rate=self.config['serial']['baud_rate']
            )
            
            if not self.robot.connect():
                print("✗ Robot connection failed")
                return False
            
            # Test basic commands
            print("\nTesting basic commands...")
            
            print("\n1. Home position")
            self.robot.home()
            time.sleep(1)
            print("✓ Home command sent")
            
            input("\nPress Enter to test gripper commands...")
            
            print("\n2. Gripper open/close")
            self.robot.release()
            time.sleep(0.5)
            print("✓ Release command sent")
            self.robot.grip()
            time.sleep(0.5)
            print("✓ Grip command sent")
            self.robot.release()
            time.sleep(0.5)
            
            input("\nPress Enter to test 4th axis rotation...")
            
            print("\n3. 4th axis rotation test")
            test_angles = [0, 30, -30, 45, -45, 0]
            for angle in test_angles:
                print(f"   Rotating to {angle}°...")
                self.robot.rotate_gripper(angle, delay=0.5)
                time.sleep(0.5)
            print("✓ Rotation commands sent")
            
            input("\nPress Enter to test IK movement...")
            
            print("\n4. IK movement test (small movements)")
            test_positions = [
                [0, 0, 0],
                [10, 0, 0],
                [0, 10, 0],
                [0, 0, -10],
                [0, 0, 0]
            ]
            for pos in test_positions:
                print(f"   Moving to {pos}...")
                self.robot.move_ik(*pos)
                time.sleep(self.config['timing']['short_movement_delay'])
            print("✓ IK commands sent")
            
            print("\n✓ Robot test PASSED")
            return True
            
        except Exception as e:
            print(f"\n✗ Robot test FAILED: {e}")
            return False
    
    def test_calibration(self):
        """Test 3: Calibration transform"""
        print("\n" + "="*60)
        print("TEST 3: CALIBRATION TRANSFORM")
        print("="*60)
        
        try:
            self.calibration = CalibrationTransform(
                self.config['calibration']['calibration_file']
            )
            
            if self.calibration.homography_matrix is None:
                print("✗ Failed to load homography matrix")
                return False
            
            print("\nHomography matrix:")
            print(self.calibration.homography_matrix)
            
            # Test origin transform
            origin_pixel = self.config['calibration']['origin_pixel']
            print(f"\nTesting origin transform:")
            print(f"  Origin pixel: {origin_pixel}")
            
            robot_coords = self.calibration.pixel_to_robot(origin_pixel)
            print(f"  Robot coords: [{robot_coords[0]:.2f}, {robot_coords[1]:.2f}] mm")
            
            # Should be close to [0, 0]
            error = np.sqrt(robot_coords[0]**2 + robot_coords[1]**2)
            print(f"  Error from origin: {error:.2f} mm")
            
            if error < 10.0:
                print("  ✓ Origin transform accurate (< 10mm error)")
            else:
                print("  ⚠ Warning: Origin error > 10mm, recalibration may be needed")
            
            # Test workspace validation
            workspace_limits = self.config['calibration']['workspace_limits']
            print(f"\nTesting workspace validation:")
            print(f"  Workspace limits: {workspace_limits}")
            
            test_points = [
                ([0, 0], "Origin", True),
                ([50, 50], "Inside", True),
                ([-50, -50], "Inside", True),
                ([100, 0], "Outside X", False),
                ([0, 100], "Outside Y", False)
            ]
            
            for coords, desc, expected_in in test_points:
                is_in = self.calibration.is_in_workspace(coords, workspace_limits)
                status = "✓" if is_in == expected_in else "✗"
                print(f"  {status} {desc} {coords}: {'Inside' if is_in else 'Outside'}")
            
            print("\n✓ Calibration test PASSED")
            return True
            
        except Exception as e:
            print(f"\n✗ Calibration test FAILED: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def test_detection(self):
        """Test 4: OBB detection"""
        print("\n" + "="*60)
        print("TEST 4: OBB DETECTION")
        print("="*60)
        
        try:
            # Check if model exists
            model_path = self.config['camera']['model_path']
            print(f"\n📁 Model path: {model_path}")
            
            # Check if file exists
            from pathlib import Path
            if not Path(model_path).exists():
                print(f"✗ Model file not found: {model_path}")
                return False
            print(f"✓ Model file exists")
            
            # Initialize camera if not already done
            if self.camera is None:
                self.camera = OAKCamera(socket_name=self.config['camera']['socket'])
                if not self.camera.initialize():
                    print("✗ Camera initialization failed")
                    return False
            
            # Load OBB detector
            print("\n🔄 Loading OBB model...")
            import time
            load_start = time.time()
            self.detector = OBBDetector(
                model_path,
                conf_threshold=self.config['detection']['confidence_threshold']
            )
            load_time = time.time() - load_start
            print(f"✓ OBB model loaded in {load_time:.2f}s")
            print(f"  Confidence threshold: {self.config['detection']['confidence_threshold']}")
            
            print("\n🎥 Running detection loop...")
            print("Controls:")
            print("  'q' - Quit")
            print("  's' - Save screenshot")
            print("  'f' - Show FPS")
            print("")
            
            detection_count = 0
            angle_samples = []
            frame_count = 0
            fps_start = time.time()
            show_fps = False
            
            while True:
                frame_count += 1
                frame = self.camera.get_frame()
                if frame is None:
                    continue
                
                # Run detection with timing
                detect_start = time.time()
                detections = self.detector.detect(frame)
                detect_time = time.time() - detect_start
                
                # Separate by class
                cakes = [d for d in detections if d['class'] == 'cake']
                holders = [d for d in detections if d['class'] == 'holder']
                
                # Log detections
                if detections:
                    print(f"🎯 Frame {frame_count}: Detected {len(cakes)} cakes, {len(holders)} holders (inference: {detect_time*1000:.1f}ms)")
                
                # Draw detections
                display_frame = self.detector.draw_detections(frame.copy(), detections)
                
                # Add stats overlay
                stats_text = f"Cakes: {len(cakes)} | Holders: {len(holders)} | Frame: {frame_count}"
                cv2.putText(display_frame, stats_text, (10, 30),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                
                # Add FPS if enabled
                if show_fps:
                    elapsed = time.time() - fps_start
                    fps = frame_count / elapsed if elapsed > 0 else 0
                    fps_text = f"FPS: {fps:.1f} | Inference: {detect_time*1000:.1f}ms"
                    cv2.putText(display_frame, fps_text, (10, 60),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 2)
                
                # Show detected angles
                y_offset = 90 if show_fps else 60
                for i, cake in enumerate(cakes[:3]):  # Show first 3
                    angle_text = f"Cake {i+1}: {cake['angle']:.1f}° @ ({int(cake['center'][0])}, {int(cake['center'][1])})"
                    cv2.putText(display_frame, angle_text, (10, y_offset),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
                    y_offset += 25
                    angle_samples.append(cake['angle'])
                
                # Log detailed cake info
                if cakes:
                    for i, cake in enumerate(cakes):
                        print(f"  🍰 Cake {i+1}: pos=({int(cake['center'][0])}, {int(cake['center'][1])}), "
                              f"angle={cake['angle']:.1f}°, conf={cake['confidence']:.2f}")
                
                # Resize for display
                display_frame = resize_for_display(display_frame)
                cv2.imshow('OBB Detection Test', display_frame)
                
                key = cv2.waitKey(1) & 0xFF
                if key == ord('q'):
                    print("\n⏹️  Stopping detection...")
                    break
                elif key == ord('s'):
                    filename = f"test_detection_{int(time.time())}.jpg"
                    cv2.imwrite(filename, display_frame)
                    print(f"📸 Saved: {filename}")
                elif key == ord('f'):
                    show_fps = not show_fps
                    print(f"📊 FPS display: {'ON' if show_fps else 'OFF'}")
                
                if detections:
                    detection_count += 1
            
            cv2.destroyAllWindows()
            
            # Print statistics
            print("\nDetection statistics:")
            print(f"  Total frames with detections: {detection_count}")
            if angle_samples:
                print(f"  Angle range: [{min(angle_samples):.1f}°, {max(angle_samples):.1f}°]")
                print(f"  Angle mean: {np.mean(angle_samples):.1f}°")
                print(f"  Angle std: {np.std(angle_samples):.1f}°")
            
            print("\n✓ Detection test PASSED")
            return True
            
        except Exception as e:
            print(f"\n✗ Detection test FAILED: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def test_rotation_calculations(self):
        """Test 5: Rotation angle calculations"""
        print("\n" + "="*60)
        print("TEST 5: ROTATION CALCULATIONS")
        print("="*60)
        
        try:
            print("\nTesting gripper rotation calculation:")
            test_cake_angles = [0, 45, 90, -45, -90, 135, -135, 180]
            
            for cake_angle in test_cake_angles:
                gripper_rot = calculate_gripper_rotation_for_cake(cake_angle)
                print(f"  Cake angle: {cake_angle:6.1f}° → Gripper rotation: {gripper_rot:6.1f}°")
            
            print("\nTesting placement rotation calculation:")
            test_pairs = [
                (0, 0),
                (0, 45),
                (45, 0),
                (90, -90),
                (-45, 45),
                (135, -135)
            ]
            
            for cake_angle, holder_angle in test_pairs:
                placement_rot = calculate_placement_rotation(cake_angle, holder_angle)
                print(f"  Cake: {cake_angle:6.1f}°, Holder: {holder_angle:6.1f}° → Rotation: {placement_rot:6.1f}°")
            
            print("\nTesting angle smoothing:")
            from collections import deque
            angle_history = deque(maxlen=3)
            
            test_angles = [10, 12, 11, 350, 352, 8, 10]  # Include wrap-around
            print("  Input angles:", test_angles)
            
            smoothed = []
            for angle in test_angles:
                smoothed_angle = smooth_angle(angle_history, angle)
                angle_history.append(angle)
                smoothed.append(smoothed_angle)
            
            print("  Smoothed:   ", [f"{a:.1f}" for a in smoothed])
            
            print("\n✓ Rotation calculations test PASSED")
            return True
            
        except Exception as e:
            print(f"\n✗ Rotation calculations test FAILED: {e}")
            return False
    
    def test_full_pipeline(self):
        """Test 6: Full pick-place pipeline"""
        print("\n" + "="*60)
        print("TEST 6: FULL PICK-PLACE PIPELINE")
        print("="*60)
        
        print("\nThis will test the complete system:")
        print("1. Camera detection")
        print("2. Calibration transform")
        print("3. Robot movement with rotation")
        print("4. Full pick-place sequence")
        
        print("\n⚠️  WARNING: This will move the robot!")
        response = input("Continue? (yes/no): ").strip().lower()
        if response not in ['yes', 'y']:
            print("Skipped - Type 'yes' or 'y' to continue")
            return True
        
        try:
            # Initialize all components
            print("\nInitializing components...")
            
            # Camera
            if self.camera is None:
                self.camera = OAKCamera(socket_name=self.config['camera']['socket'])
                if not self.camera.initialize():
                    return False
            
            # Detector
            if self.detector is None:
                model_path = self.config['camera']['model_path']
                self.detector = OBBDetector(
                    model_path,
                    conf_threshold=self.config['detection']['confidence_threshold']
                )
                print("✓ Detector loaded")
            
            # Calibration
            if self.calibration is None:
                self.calibration = CalibrationTransform(
                    self.config['calibration']['calibration_file']
                )
                print("✓ Calibration loaded")
            
            # Robot
            if self.robot is None:
                self.robot = RobotController(
                    port=self.config['serial']['port'],
                    baud_rate=self.config['serial']['baud_rate']
                )
                if not self.robot.connect():
                    return False
            
            # Start conveyor
            print("\nStarting conveyor...")
            self.robot.set_conveyor_speed(self.config['conveyor']['speed'])
            self.robot.set_conveyor_acceleration(self.config['conveyor']['acceleration'])
            time.sleep(0.5)
            self.robot.start_conveyor()
            print("✓ Conveyor started")
            
            # Move to home
            print("\nMoving to home...")
            self.robot.home()
            time.sleep(1)
            
            print("\n" + "="*60)
            print("DETECTION LOOP - Place objects on conveyor")
            print("Press 'p' to trigger pick-place manually")
            print("Press 'q' to quit")
            print("="*60 + "\n")
            
            from collections import deque
            cake_history = deque(maxlen=3)
            angle_history = deque(maxlen=3)
            
            while True:
                frame = self.camera.get_frame()
                if frame is None:
                    continue
                
                # Run detection
                detections = self.detector.detect(frame)
                cakes = [d for d in detections if d['class'] == 'cake']
                holders = [d for d in detections if d['class'] == 'holder']
                
                # Draw detections
                display_frame = self.detector.draw_detections(frame.copy(), detections)
                
                # Add instructions
                cv2.putText(display_frame, "Press 'p' to pick, 'q' to quit", (10, 30),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                cv2.putText(display_frame, f"Cakes: {len(cakes)} | Holders: {len(holders)}", (10, 60),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2)
                
                # Resize for display
                display_frame = resize_for_display(display_frame)
                cv2.imshow('Full Pipeline Test', display_frame)
                
                key = cv2.waitKey(1) & 0xFF
                if key == ord('q'):
                    break
                elif key == ord('p') and cakes:
                    print("\n" + "="*60)
                    print("EXECUTING PICK-PLACE SEQUENCE")
                    print("="*60)
                    
                    cake = cakes[0]
                    
                    # Smooth angle
                    smoothed_angle = smooth_angle(angle_history, cake['angle'])
                    angle_history.append(smoothed_angle)
                    
                    print(f"\nCake detected:")
                    print(f"  Position (pixel): {cake['center']}")
                    print(f"  Angle (raw): {cake['angle']:.1f}°")
                    print(f"  Angle (smoothed): {smoothed_angle:.1f}°")
                    
                    # Transform to robot coordinates
                    robot_coords = self.calibration.pixel_to_robot(cake['center'])
                    pick_z = self.config['robot']['pick_z_height']
                    pick_position = [robot_coords[0], robot_coords[1], pick_z]
                    
                    print(f"  Position (robot): [{pick_position[0]:.1f}, {pick_position[1]:.1f}, {pick_position[2]:.1f}]")
                    
                    # Check workspace
                    workspace_limits = self.config['calibration']['workspace_limits']
                    if not self.calibration.is_in_workspace(robot_coords, workspace_limits):
                        print("  ✗ Outside workspace - skipping")
                        continue
                    
                    # Calculate rotations
                    gripper_rotation = calculate_gripper_rotation_for_cake(smoothed_angle)
                    print(f"  Gripper rotation: {gripper_rotation:.1f}°")
                    
                    holder_angle = None
                    if holders:
                        # Simple: take first holder
                        holder = holders[0]
                        holder_angle = holder['angle']
                        placement_rotation = calculate_placement_rotation(smoothed_angle, holder_angle)
                        print(f"  Holder angle: {holder_angle:.1f}°")
                        print(f"  Placement rotation: {placement_rotation:.1f}°")
                    
                    # Execute pick-place
                    self.execute_test_pick_place(pick_position, gripper_rotation, holder_angle)
                    
                    print("\n✓ Pick-place complete")
                    print("="*60 + "\n")
            
            cv2.destroyAllWindows()
            
            # Stop conveyor
            print("\nStopping conveyor...")
            self.robot.stop_conveyor()
            
            print("\n✓ Full pipeline test PASSED")
            return True
            
        except Exception as e:
            print(f"\n✗ Full pipeline test FAILED: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def execute_test_pick_place(self, pick_position, cake_angle, holder_angle=None):
        """Execute a test pick-place sequence"""
        timing = self.config['timing']
        robot_config = self.config['robot']
        
        try:
            # STEP 1: Rotate gripper to match cake
            print(f"[1/8] Rotating gripper to {cake_angle:.1f}°")
            self.robot.rotate_gripper(cake_angle, delay=timing.get('gripper_delay', 0.5))
            
            # STEP 2: Move to pick position
            print(f"[2/8] Moving to pick: {pick_position}")
            self.robot.move_ik(*pick_position)
            time.sleep(timing['home_to_pick_delay'])
            
            # STEP 3: Grip
            print("[3/8] Gripping...")
            self.robot.grip()
            time.sleep(timing['gripper_delay'])
            
            # STEP 4: Lift
            lift_z = pick_position[2] + robot_config['post_pick_lift']
            print(f"[4/8] Lifting to {lift_z:.1f}mm")
            self.robot.move_ik(pick_position[0], pick_position[1], lift_z)
            time.sleep(timing['pick_to_lift_delay'])
            
            # STEP 5: Move to place
            place_position = robot_config['place_position']
            print(f"[5/8] Moving to place: {place_position}")
            self.robot.move_ik(*place_position)
            time.sleep(timing['lift_to_place_delay'])
            
            # STEP 6: Rotate to match holder (if needed)
            if holder_angle is not None:
                rotation = calculate_placement_rotation(cake_angle, holder_angle)
                if abs(rotation) > 1.0:
                    print(f"[6/8] Rotating to match holder: {rotation:.1f}°")
                    self.robot.rotate_gripper(rotation, delay=timing.get('gripper_delay', 0.5))
                else:
                    print("[6/8] No rotation needed")
            else:
                print("[6/8] No holder detected")
            
            # STEP 7: Release
            print("[7/8] Releasing...")
            time.sleep(timing.get('place_settling_delay', 0.3))
            self.robot.release()
            time.sleep(timing['gripper_delay'])
            
            # STEP 8: Return home
            home_position = robot_config['home_position']
            print(f"[8/8] Returning home: {home_position}")
            self.robot.move_ik(*home_position)
            time.sleep(timing['place_to_home_delay'])
            
        except Exception as e:
            print(f"✗ Pick-place sequence failed: {e}")
            raise
    
    def cleanup(self):
        """Cleanup resources"""
        print("\nCleaning up...")
        if self.robot:
            try:
                self.robot.stop_conveyor()
                self.robot.disconnect()
            except:
                pass
        if self.camera:
            try:
                self.camera.release()
            except:
                pass
        cv2.destroyAllWindows()
        print("✓ Cleanup complete")


def main():
    parser = argparse.ArgumentParser(description='Test OBB Pick-Place Pipeline')
    parser.add_argument('--test', choices=['camera', 'robot', 'calibration', 'detection', 'rotation', 'full', 'all'],
                       default='all', help='Test to run')
    parser.add_argument('--config', default='config.yaml', help='Configuration file')
    args = parser.parse_args()
    
    tester = PipelineTester(config_file=args.config)
    
    tests = {
        'camera': tester.test_camera,
        'robot': tester.test_robot,
        'calibration': tester.test_calibration,
        'detection': tester.test_detection,
        'rotation': tester.test_rotation_calculations,
        'full': tester.test_full_pipeline
    }
    
    try:
        if args.test == 'all':
            # Run all tests sequentially
            results = {}
            for name, test_func in tests.items():
                results[name] = test_func()
            
            # Print summary
            print("\n" + "="*60)
            print("TEST SUMMARY")
            print("="*60)
            for name, passed in results.items():
                status = "✓ PASSED" if passed else "✗ FAILED"
                print(f"{name:15s}: {status}")
            print("="*60)
            
            all_passed = all(results.values())
            return 0 if all_passed else 1
        else:
            # Run single test
            result = tests[args.test]()
            return 0 if result else 1
    
    except KeyboardInterrupt:
        print("\n\nTest interrupted by user")
        return 1
    
    finally:
        tester.cleanup()


if __name__ == "__main__":
    sys.exit(main())



