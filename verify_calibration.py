#!/usr/bin/env python3
"""
Verify and Test Calibration Accuracy
Shows transformation errors and helps identify calibration issues.

Usage:
    python3 verify_calibration.py --config config.yaml
"""

import sys
import argparse
import yaml
import numpy as np
import cv2
from obb_pick_place import OAKCamera, CalibrationTransform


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


class CalibrationVerifier:
    """Verify calibration accuracy"""
    
    def __init__(self, config_file='config.yaml'):
        self.config = self.load_config(config_file)
        self.camera = None
        self.calibration = None
        
        # Test points from calibration
        self.test_points = []
        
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
        print("CALIBRATION VERIFICATION")
        print("="*60 + "\n")
        
        # Load calibration
        print("[1/3] Loading calibration...")
        self.calibration = CalibrationTransform(
            self.config['calibration']['calibration_file']
        )
        if self.calibration.homography_matrix is None:
            print("✗ Calibration failed to load")
            return False
        
        print("✓ Calibration loaded")
        print("\nHomography Matrix:")
        print(self.calibration.homography_matrix)
        
        # Load calibration points
        print("\n[2/3] Loading calibration points...")
        try:
            with open(self.config['calibration']['calibration_file'], 'r') as f:
                calib_data = yaml.safe_load(f)
            
            if 'calibration_points' in calib_data:
                self.test_points = calib_data['calibration_points']
                print(f"✓ Loaded {len(self.test_points)} calibration points")
            else:
                print("⚠️  No calibration points found in file")
        except Exception as e:
            print(f"✗ Failed to load calibration points: {e}")
        
        # Initialize camera
        print("\n[3/3] Initializing camera...")
        self.camera = OAKCamera(socket_name=self.config['camera']['socket'])
        if not self.camera.initialize():
            return False
        
        print("\n" + "="*60)
        print("✓ SYSTEM READY")
        print("="*60 + "\n")
        
        return True
    
    def verify_calibration_points(self):
        """Verify transformation accuracy at calibration points"""
        print("\n" + "="*60)
        print("VERIFYING CALIBRATION POINTS")
        print("="*60 + "\n")
        
        if not self.test_points:
            print("⚠️  No calibration points available")
            return
        
        print(f"{'Point':<15} {'Pixel':<20} {'Expected (mm)':<20} {'Actual (mm)':<20} {'Error (mm)':<15}")
        print("-" * 90)
        
        total_error = 0.0
        max_error = 0.0
        
        for point in self.test_points:
            pixel = point['pixel']
            expected_robot = point['robot']
            description = point.get('description', 'Unknown')
            
            # Transform
            actual_robot = self.calibration.pixel_to_robot(pixel)
            
            # Calculate error
            error = np.sqrt(
                (actual_robot[0] - expected_robot[0])**2 +
                (actual_robot[1] - expected_robot[1])**2
            )
            
            total_error += error
            max_error = max(max_error, error)
            
            # Format output
            pixel_str = f"({pixel[0]:.0f}, {pixel[1]:.0f})"
            expected_str = f"({expected_robot[0]:.1f}, {expected_robot[1]:.1f})"
            actual_str = f"({actual_robot[0]:.1f}, {actual_robot[1]:.1f})"
            error_str = f"{error:.2f}"
            
            # Color code error
            if error < 5.0:
                status = "✓"
            elif error < 10.0:
                status = "⚠️"
            else:
                status = "✗"
            
            print(f"{description:<15} {pixel_str:<20} {expected_str:<20} {actual_str:<20} {error_str:<10} {status}")
        
        avg_error = total_error / len(self.test_points)
        
        print("\n" + "-" * 90)
        print(f"Average Error: {avg_error:.2f} mm")
        print(f"Maximum Error: {max_error:.2f} mm")
        
        if avg_error < 5.0:
            print("✓ Calibration is GOOD (avg error < 5mm)")
        elif avg_error < 10.0:
            print("⚠️  Calibration is OK but could be improved (avg error 5-10mm)")
        else:
            print("✗ Calibration is POOR - recalibration recommended (avg error > 10mm)")
    
    def interactive_test(self):
        """Interactive calibration testing"""
        print("\n" + "="*60)
        print("INTERACTIVE CALIBRATION TEST")
        print("="*60)
        print("\nClick anywhere on the image to test transformation")
        print("Controls:")
        print("  Left Click - Test transformation at point")
        print("  'r' - Show calibration point references")
        print("  'q' - Quit")
        print("")
        
        show_references = False
        clicked_points = []
        
        def mouse_callback(event, x, y, flags, param):
            if event == cv2.EVENT_LBUTTONDOWN:
                # Get actual pixel coordinates (scale back if resized)
                frame_shape = param['frame_shape']
                display_shape = param['display_shape']
                
                scale_x = frame_shape[1] / display_shape[1]
                scale_y = frame_shape[0] / display_shape[0]
                
                actual_x = int(x * scale_x)
                actual_y = int(y * scale_y)
                
                # Transform
                robot_coords = self.calibration.pixel_to_robot([actual_x, actual_y])
                
                print(f"\n📍 Clicked: Pixel ({actual_x}, {actual_y}) → Robot ({robot_coords[0]:.2f}, {robot_coords[1]:.2f}) mm")
                
                # Check workspace
                workspace_limits = self.config['calibration']['workspace_limits']
                in_workspace = self.calibration.is_in_workspace(robot_coords, workspace_limits)
                
                if in_workspace:
                    print("   ✓ Within workspace")
                else:
                    print("   ✗ Outside workspace")
                
                clicked_points.append({
                    'pixel': [actual_x, actual_y],
                    'robot': robot_coords,
                    'in_workspace': in_workspace
                })
        
        cv2.namedWindow('Calibration Test')
        
        try:
            while True:
                frame = self.camera.get_frame()
                if frame is None:
                    continue
                
                display_frame = frame.copy()
                
                # Draw calibration reference points if enabled
                if show_references and self.test_points:
                    for point in self.test_points:
                        pixel = point['pixel']
                        desc = point.get('description', '')
                        robot = point['robot']
                        
                        # Draw point
                        cv2.circle(display_frame, (int(pixel[0]), int(pixel[1])), 8, (0, 255, 0), 2)
                        cv2.circle(display_frame, (int(pixel[0]), int(pixel[1])), 3, (0, 255, 0), -1)
                        
                        # Draw label
                        label = f"{desc}\n({robot[0]:.0f},{robot[1]:.0f})"
                        cv2.putText(display_frame, desc, (int(pixel[0]) + 10, int(pixel[1]) - 10),
                                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)
                        cv2.putText(display_frame, f"({robot[0]:.0f},{robot[1]:.0f})", 
                                   (int(pixel[0]) + 10, int(pixel[1]) + 10),
                                   cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 0), 1)
                
                # Draw clicked points
                for i, point in enumerate(clicked_points[-10:]):  # Last 10 points
                    pixel = point['pixel']
                    robot = point['robot']
                    color = (0, 255, 0) if point['in_workspace'] else (0, 0, 255)
                    
                    cv2.circle(display_frame, (int(pixel[0]), int(pixel[1])), 5, color, -1)
                    cv2.putText(display_frame, f"({robot[0]:.1f},{robot[1]:.1f})",
                               (int(pixel[0]) + 5, int(pixel[1]) - 5),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.4, color, 1)
                
                # Add instructions
                instructions = [
                    "Click to test transformation",
                    "r: Toggle reference points",
                    "q: Quit"
                ]
                
                y_pos = 30
                for instruction in instructions:
                    cv2.putText(display_frame, instruction, (10, y_pos),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
                    cv2.putText(display_frame, instruction, (10, y_pos),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 1)
                    y_pos += 30
                
                # Resize for display
                display_resized = resize_for_display(display_frame)
                
                # Set mouse callback with frame info
                cv2.setMouseCallback('Calibration Test', mouse_callback, {
                    'frame_shape': frame.shape,
                    'display_shape': display_resized.shape
                })
                
                cv2.imshow('Calibration Test', display_resized)
                
                key = cv2.waitKey(1) & 0xFF
                if key == ord('q'):
                    break
                elif key == ord('r'):
                    show_references = not show_references
                    print(f"\n{'✓' if show_references else '✗'} Reference points: {'ON' if show_references else 'OFF'}")
        
        except KeyboardInterrupt:
            print("\n\nInterrupted by user")
        
        finally:
            cv2.destroyAllWindows()
    
    def run(self):
        """Run calibration verification"""
        # Verify calibration points
        self.verify_calibration_points()
        
        # Interactive test
        self.interactive_test()
    
    def cleanup(self):
        """Cleanup resources"""
        if self.camera:
            self.camera.release()
        cv2.destroyAllWindows()


def main():
    parser = argparse.ArgumentParser(description='Verify Calibration Accuracy')
    parser.add_argument('--config', default='config.yaml',
                       help='Configuration file')
    args = parser.parse_args()
    
    verifier = CalibrationVerifier(config_file=args.config)
    
    if not verifier.initialize():
        print("✗ Initialization failed")
        return 1
    
    try:
        verifier.run()
    finally:
        verifier.cleanup()
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
