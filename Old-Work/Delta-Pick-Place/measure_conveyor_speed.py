#!/usr/bin/env python3
"""
Conveyor Speed Measurement Tool
Helps measure the actual conveyor speed for lead compensation
"""

import cv2
import numpy as np
import time
import depthai as dai
import yaml


class ConveyorSpeedMeasurement:
    """Interactive tool to measure conveyor speed"""
    
    def __init__(self):
        self.camera = None
        self.device = None
        self.pipeline = None
        self.q_rgb = None
        self.measurements = []
        
    def initialize_camera(self):
        """Initialize OAK-D Lite camera"""
        try:
            print("Connecting to camera...")
            self.device = dai.Device()
            self.pipeline = dai.Pipeline(self.device)
            
            sockets = self.device.getConnectedCameras()
            cam_socket = sockets[0] if len(sockets) > 0 else None
            
            if cam_socket is None:
                raise Exception("No camera found")
            
            cam_rgb = self.pipeline.create(dai.node.Camera).build(cam_socket)
            self.q_rgb = cam_rgb.requestFullResolutionOutput().createOutputQueue(maxSize=4, blocking=False)
            self.pipeline.start()
            
            print("✓ Camera initialized")
            return True
            
        except Exception as e:
            print(f"✗ Camera initialization failed: {e}")
            return False
    
    def get_frame(self):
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
    
    def measure_speed(self):
        """Interactive speed measurement"""
        print("\n" + "="*70)
        print("CONVEYOR SPEED MEASUREMENT TOOL")
        print("="*70)
        print("\nInstructions:")
        print("1. Place an object on the conveyor")
        print("2. Mark a 100mm distance on the conveyor (use ruler/tape)")
        print("3. Click START position when object reaches first mark")
        print("4. Click END position when object reaches second mark")
        print("5. Speed will be calculated automatically")
        print("\nPress 'r' to start new measurement, 'q' to quit")
        print("="*70 + "\n")
        
        measuring = False
        start_time = None
        start_point = None
        end_point = None
        distance_mm = 100.0  # Default measurement distance
        
        def mouse_callback(event, x, y, flags, param):
            nonlocal measuring, start_time, start_point, end_point
            
            if event == cv2.EVENT_LBUTTONDOWN:
                if not measuring:
                    # Start measurement
                    measuring = True
                    start_time = time.time()
                    start_point = (x, y)
                    print(f"\n✓ START marked at pixel ({x}, {y})")
                    print("  Click END position when object reaches 100mm mark...")
                else:
                    # End measurement
                    end_time = time.time()
                    end_point = (x, y)
                    elapsed_time = end_time - start_time
                    
                    # Calculate speed
                    speed_mm_per_sec = distance_mm / elapsed_time
                    
                    print(f"✓ END marked at pixel ({x}, {y})")
                    print(f"\n{'='*70}")
                    print(f"MEASUREMENT RESULT:")
                    print(f"  Distance: {distance_mm}mm")
                    print(f"  Time: {elapsed_time:.2f} seconds")
                    print(f"  Speed: {speed_mm_per_sec:.2f} mm/s")
                    print(f"{'='*70}\n")
                    
                    self.measurements.append({
                        'distance': distance_mm,
                        'time': elapsed_time,
                        'speed': speed_mm_per_sec
                    })
                    
                    # Reset for next measurement
                    measuring = False
                    start_time = None
                    start_point = None
                    end_point = None
        
        cv2.namedWindow('Conveyor Speed Measurement')
        cv2.setMouseCallback('Conveyor Speed Measurement', mouse_callback)
        
        try:
            while True:
                frame = self.get_frame()
                if frame is None:
                    continue
                
                display_frame = frame.copy()
                
                # Draw instructions
                status = "MEASURING..." if measuring else "Click to START measurement"
                color = (0, 255, 255) if measuring else (255, 255, 255)
                cv2.putText(display_frame, status, (10, 30), 
                           cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
                
                # Draw measurement points
                if start_point:
                    cv2.circle(display_frame, start_point, 10, (0, 255, 0), -1)
                    cv2.putText(display_frame, "START", 
                               (start_point[0] + 15, start_point[1]), 
                               cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
                
                if end_point:
                    cv2.circle(display_frame, end_point, 10, (0, 0, 255), -1)
                    cv2.putText(display_frame, "END", 
                               (end_point[0] + 15, end_point[1]), 
                               cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
                
                if start_point and end_point:
                    cv2.line(display_frame, start_point, end_point, (255, 0, 255), 2)
                
                # Draw elapsed time if measuring
                if measuring and start_time:
                    elapsed = time.time() - start_time
                    cv2.putText(display_frame, f"Time: {elapsed:.2f}s", (10, 60), 
                               cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
                
                # Show previous measurements
                if len(self.measurements) > 0:
                    y_pos = 90
                    cv2.putText(display_frame, "Previous measurements:", (10, y_pos), 
                               cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
                    for i, m in enumerate(self.measurements[-3:]):  # Show last 3
                        y_pos += 20
                        text = f"{i+1}. {m['speed']:.1f} mm/s ({m['time']:.2f}s)"
                        cv2.putText(display_frame, text, (10, y_pos), 
                                   cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 200, 200), 1)
                
                cv2.imshow('Conveyor Speed Measurement', display_frame)
                
                key = cv2.waitKey(1) & 0xFF
                if key == ord('q'):
                    break
                elif key == ord('r'):
                    # Reset current measurement
                    measuring = False
                    start_time = None
                    start_point = None
                    end_point = None
                    print("\nMeasurement reset. Click to start new measurement.")
        
        except KeyboardInterrupt:
            print("\nInterrupted")
        finally:
            self.cleanup()
    
    def show_summary(self):
        """Show summary and save to config"""
        if len(self.measurements) == 0:
            print("\nNo measurements taken.")
            return
        
        print("\n" + "="*70)
        print("MEASUREMENT SUMMARY")
        print("="*70)
        
        speeds = [m['speed'] for m in self.measurements]
        avg_speed = sum(speeds) / len(speeds)
        min_speed = min(speeds)
        max_speed = max(speeds)
        
        print(f"\nTotal measurements: {len(self.measurements)}")
        print(f"Average speed: {avg_speed:.2f} mm/s")
        print(f"Min speed: {min_speed:.2f} mm/s")
        print(f"Max speed: {max_speed:.2f} mm/s")
        print(f"Range: {max_speed - min_speed:.2f} mm/s")
        
        print("\n" + "="*70)
        print("RECOMMENDED CONFIG VALUE:")
        print("="*70)
        print(f"\nimmediate_pick:")
        print(f"  conveyor_speed_mm_per_sec: {avg_speed:.1f}")
        print("\nCopy this value to your config.yaml file!")
        print("="*70 + "\n")
        
        # Offer to update config
        try:
            response = input("Update config.yaml automatically? (y/n): ")
            if response.lower() == 'y':
                self.update_config(avg_speed)
        except:
            pass
    
    def update_config(self, speed):
        """Update config.yaml with measured speed"""
        try:
            config_file = 'config.yaml'
            with open(config_file, 'r') as f:
                config = yaml.safe_load(f)
            
            if 'immediate_pick' in config:
                config['immediate_pick']['conveyor_speed_mm_per_sec'] = round(speed, 1)
                
                with open(config_file, 'w') as f:
                    yaml.dump(config, f, default_flow_style=False, sort_keys=False)
                
                print(f"\n✓ Config updated: conveyor_speed_mm_per_sec = {speed:.1f}")
            else:
                print("\n✗ 'immediate_pick' section not found in config")
                
        except Exception as e:
            print(f"\n✗ Failed to update config: {e}")
    
    def cleanup(self):
        """Clean up resources"""
        if self.device:
            self.device.close()
        cv2.destroyAllWindows()
        print("\nCamera released")


def main():
    tool = ConveyorSpeedMeasurement()
    
    if tool.initialize_camera():
        tool.measure_speed()
        tool.show_summary()
    else:
        print("Failed to initialize camera. Exiting.")


if __name__ == "__main__":
    main()

