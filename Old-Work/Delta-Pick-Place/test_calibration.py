#!/usr/bin/env python3
"""
Test script to verify calibration accuracy
Loads calibration.yaml and tests transformation at various points
"""

import yaml
import numpy as np
import sys
from pathlib import Path


def load_calibration(filename: str = "calibration.yaml") -> dict:
    """Load calibration data"""
    try:
        if not Path(filename).exists():
            print(f"✗ Calibration file not found: {filename}")
            print("  Run 'python3 calibrate_checkerboard.py' first")
            return None
        
        with open(filename, 'r') as f:
            calib_data = yaml.safe_load(f)
        
        if 'homography_matrix' not in calib_data:
            print("✗ Invalid calibration file - missing homography_matrix")
            return None
        
        return calib_data
    except Exception as e:
        print(f"✗ Failed to load calibration: {e}")
        return None


def pixel_to_robot(H: np.ndarray, px: float, py: float) -> tuple:
    """Transform pixel coordinates to robot coordinates"""
    point = np.array([[px], [py], [1.0]], dtype=np.float32)
    transformed = H @ point
    
    robot_x = float(transformed[0, 0] / transformed[2, 0])
    robot_y = float(transformed[1, 0] / transformed[2, 0])
    
    return robot_x, robot_y


def test_calibration():
    """Test calibration transformation"""
    print("\n" + "="*60)
    print("Calibration Test - Pixel to Robot Coordinate Transform")
    print("="*60 + "\n")
    
    # Load calibration
    calib_data = load_calibration()
    if calib_data is None:
        return False
    
    H = np.array(calib_data['homography_matrix'], dtype=np.float32)
    metadata = calib_data.get('metadata', {})
    
    print("Calibration Info:")
    print(f"  Date: {metadata.get('calibration_date', 'unknown')}")
    print(f"  Origin Pixel: {metadata.get('origin_pixel', 'unknown')}")
    print(f"  Checkerboard: {metadata.get('checkerboard_size', 'unknown')} corners")
    print(f"  Square Size: {metadata.get('square_size_mm', 'unknown')} mm")
    print()
    
    print("Homography Matrix:")
    print(H)
    print()
    
    # Test points
    origin_pixel = metadata.get('origin_pixel', [1005, 676])
    
    test_points = [
        # (pixel_x, pixel_y, description)
        (origin_pixel[0], origin_pixel[1], "Origin (robot 0,0)"),
        (origin_pixel[0] + 100, origin_pixel[1], "+100px right"),
        (origin_pixel[0] - 100, origin_pixel[1], "-100px left"),
        (origin_pixel[0], origin_pixel[1] + 100, "+100px down"),
        (origin_pixel[0], origin_pixel[1] - 100, "-100px up"),
        (origin_pixel[0] + 50, origin_pixel[1] + 50, "+50px right, +50px down"),
        (1200, 750, "Example object position 1"),
        (950, 720, "Example object position 2"),
        (1100, 800, "Example object position 3"),
    ]
    
    print("="*60)
    print("Test Transformations")
    print("="*60)
    print(f"{'Pixel Coordinates':<25} {'Robot Coordinates (mm)':<25} {'Description':<20}")
    print("-"*60)
    
    for px, py, desc in test_points:
        rx, ry = pixel_to_robot(H, px, py)
        
        # Check if within typical workspace
        in_workspace = abs(rx) <= 100 and abs(ry) <= 100
        status = "✓" if in_workspace else "⚠"
        
        print(f"({int(px):4d}, {int(py):4d})          → "
              f"({rx:6.1f}, {ry:6.1f}) mm      "
              f"{desc:<20} {status}")
    
    print("="*60)
    
    # Validation test points from calibration
    if 'validation' in calib_data and 'test_points' in calib_data['validation']:
        print("\nValidation Test Points (from calibration):")
        print("-"*60)
        for tp in calib_data['validation']['test_points']:
            px, py = tp['pixel']
            expected_rx, expected_ry = tp['robot']
            
            # Calculate current transformation
            rx, ry = pixel_to_robot(H, px, py)
            
            # Calculate error
            error = np.sqrt((rx - expected_rx)**2 + (ry - expected_ry)**2)
            
            print(f"Pixel ({px:4d}, {py:4d}) → Expected: ({expected_rx:6.2f}, {expected_ry:6.2f}) mm, "
                  f"Got: ({rx:6.2f}, {ry:6.2f}) mm, Error: {error:.3f} mm")
        
        print("="*60)
    
    print("\n✓ Calibration test complete")
    print("\nNext steps:")
    print("  1. Verify test transformations look reasonable")
    print("  2. Check that origin maps close to (0, 0)")
    print("  3. Run main system: python3 integrated_pick_place.py")
    print()
    
    return True


def interactive_test():
    """Interactive mode - enter pixel coordinates to test"""
    print("\n" + "="*60)
    print("Interactive Calibration Test")
    print("="*60)
    print("\nEnter pixel coordinates to see robot coordinates")
    print("Format: x y  (e.g., 1200 750)")
    print("Type 'q' to quit\n")
    
    # Load calibration
    calib_data = load_calibration()
    if calib_data is None:
        return
    
    H = np.array(calib_data['homography_matrix'], dtype=np.float32)
    
    while True:
        try:
            user_input = input("Enter pixel coordinates (x y): ").strip()
            
            if user_input.lower() == 'q':
                break
            
            parts = user_input.split()
            if len(parts) != 2:
                print("  Error: Enter two numbers (x y)")
                continue
            
            px = float(parts[0])
            py = float(parts[1])
            
            rx, ry = pixel_to_robot(H, px, py)
            
            in_workspace = abs(rx) <= 100 and abs(ry) <= 100
            status = "✓ In workspace" if in_workspace else "⚠ Outside workspace"
            
            print(f"  Pixel ({px:.0f}, {py:.0f}) → Robot ({rx:.2f}, {ry:.2f}) mm  [{status}]")
            print()
            
        except ValueError:
            print("  Error: Invalid input. Enter two numbers.")
        except KeyboardInterrupt:
            print("\n\nExiting...")
            break
    
    print("\nGoodbye!")


def main():
    """Main entry point"""
    if len(sys.argv) > 1 and sys.argv[1] == "--interactive":
        interactive_test()
    else:
        test_calibration()


if __name__ == "__main__":
    main()



