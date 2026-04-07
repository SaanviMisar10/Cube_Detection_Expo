#!/usr/bin/env python3
"""
OAK-D Lite Camera with YOLO Detection
Displays real-time object detection with x, y coordinates
"""

import depthai as dai
import cv2
import numpy as np
from ultralytics import YOLO
import os
from pathlib import Path

class OAKCamera:
    def __init__(self, resolution=(640, 480)):
        """
        Initialize OAK-D Lite camera
        
        Args:
            resolution: Tuple of (width, height) for camera resolution
        """
        self.pipeline = None
        self.device = None
        self.q_rgb = None
        self.resolution = resolution
        
    def initialize(self):
        """Initialize OAK-D Lite camera (DepthAI v3 compatible)"""
        try:
            print("Connecting to OAK-D Lite device...")
            print("(This may take a few seconds. Make sure the camera is connected via USB)")
            
            # Create device first
            self.device = dai.Device()
            print("Device connected.")
            
            # Create pipeline with device (DepthAI v3 API)
            self.pipeline = dai.Pipeline(self.device)
            
            # Get connected cameras and find CAM_A (RGB camera)
            sockets = self.device.getConnectedCameras()
            print(f"Connected cameras: {[str(s) for s in sockets]}")
            
            # Find CAM_A socket
            cam_a_socket = None
            for socket in sockets:
                if str(socket) == "CAM_A" or socket == dai.CameraBoardSocket.CAM_A:
                    cam_a_socket = socket
                    break
            
            if cam_a_socket is None:
                # Try to find RGB camera (might be named differently)
                for socket in sockets:
                    if "RGB" in str(socket) or "COLOR" in str(socket):
                        cam_a_socket = socket
                        break
                
                if cam_a_socket is None and len(sockets) > 0:
                    # Use first available camera if CAM_A not found
                    cam_a_socket = sockets[0]
                    print(f"Warning: CAM_A not found, using {cam_a_socket}")
            
            if cam_a_socket is None:
                raise Exception("No camera found. Please check camera connection.")
            
            print(f"Using camera: {cam_a_socket}")
            
            # Create camera node and build it with the socket
            cam_rgb = self.pipeline.create(dai.node.Camera).build(cam_a_socket)
            
            # Request full resolution output and create output queue
            self.q_rgb = cam_rgb.requestFullResolutionOutput().createOutputQueue(maxSize=4, blocking=False)
            
            # Start the pipeline
            self.pipeline.start()
            print("Pipeline started.")
            
            print(f"✓ OAK-D Lite camera initialized (CAM_A) at {self.resolution[0]}x{self.resolution[1]}")
            return True
        except Exception as e:
            print(f"✗ Failed to initialize OAK-D Lite camera: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def get_frame(self):
        """
        Get a frame from OAK-D Lite
        
        Returns:
            frame: OpenCV frame (BGR format) or None if no frame available
        """
        if self.q_rgb is None:
            return None
            
        try:
            # Get frame from queue (non-blocking)
            video_in = self.q_rgb.tryGet()
            if video_in is not None:
                # Convert to OpenCV frame
                frame = video_in.getCvFrame()
                return frame
        except Exception as e:
            # Silently handle errors (queue might be empty)
            pass
        return None
    
    def release(self):
        """Release camera resources"""
        if self.device:
            self.device.close()
            print("Camera released")


def draw_coordinates(frame, x, y, x1, y1, x2, y2, conf, class_name):
    """
    Draw bounding box and coordinates on frame
    
    Args:
        frame: OpenCV frame
        x, y: Center coordinates of bounding box
        x1, y1, x2, y2: Bounding box corners
        conf: Confidence score
        class_name: Detected class name
    """
    # Draw bounding box
    cv2.rectangle(frame, (int(x1), int(y1)), (int(x2), int(y2)), (0, 255, 0), 2)
    
    # Draw center point
    cv2.circle(frame, (int(x), int(y)), 5, (0, 0, 255), -1)
    
    # Prepare text information
    label = f"{class_name} {conf:.2f}"
    coord_text = f"Center: ({int(x)}, {int(y)})"
    bbox_text = f"Box: [{int(x1)}, {int(y1)}, {int(x2)}, {int(y2)}]"
    
    # Get text size for background
    (label_w, label_h), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
    (coord_w, coord_h), _ = cv2.getTextSize(coord_text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
    (bbox_w, bbox_h), _ = cv2.getTextSize(bbox_text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
    
    # Draw background for labels
    cv2.rectangle(frame, (int(x1), int(y1) - 60), 
                  (int(x1) + max(label_w, coord_w, bbox_w) + 10, int(y1)), 
                  (0, 0, 0), -1)
    
    # Draw text labels
    cv2.putText(frame, label, (int(x1) + 5, int(y1) - 40), 
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
    cv2.putText(frame, coord_text, (int(x1) + 5, int(y1) - 25), 
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
    cv2.putText(frame, bbox_text, (int(x1) + 5, int(y1) - 10), 
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
    
    # Draw center coordinates at center point
    cv2.putText(frame, f"({int(x)}, {int(y)})", (int(x) + 10, int(y)), 
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)


def main():
    # Configuration
    MODEL_PATH = "Yolo-Conveyor/runs/detect/cube_detection/weights/best.pt"
    CONF_THRESHOLD = 0.25
    RESOLUTION = (640, 480)  # Width, Height
    
    print("="*60)
    print("OAK-D Lite Camera with YOLO Detection")
    print("="*60)
    
    # Check if model exists
    if not os.path.exists(MODEL_PATH):
        print(f"✗ Model not found at: {MODEL_PATH}")
        print("Please check the model path.")
        return
    
    # Load YOLO model
    print(f"\nLoading YOLO model from: {MODEL_PATH}")
    try:
        model = YOLO(MODEL_PATH)
        print(f"✓ Model loaded successfully!")
        print(f"Classes: {list(model.names.values())}")
    except Exception as e:
        print(f"✗ Failed to load model: {e}")
        return
    
    # Initialize OAK-D Lite camera
    print("\nInitializing OAK-D Lite camera...")
    oak_cam = OAKCamera(resolution=RESOLUTION)
    if not oak_cam.initialize():
        print("Failed to initialize camera. Exiting.")
        return
    
    print("\n" + "="*60)
    print("Detection started!")
    print("Controls:")
    print("  'q' - Quit")
    print("  's' - Save current frame")
    print("="*60 + "\n")
    
    frame_count = 0
    save_counter = 0
    
    try:
        while True:
            frame = oak_cam.get_frame()
            
            if frame is None:
                continue
            
            frame_count += 1
            
            # Run YOLO inference
            results = model.predict(
                frame,
                conf=CONF_THRESHOLD,
                verbose=False
            )
            
            # Process detections
            detections = results[0].boxes
            
            # Create a copy for display
            display_frame = frame.copy()
            
            # Draw frame info
            info_text = f"Frame: {frame_count} | Detections: {len(detections)}"
            cv2.putText(display_frame, info_text, (10, 30), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            
            # Process each detection
            if len(detections) > 0:
                for i, box in enumerate(detections):
                    # Get bounding box coordinates
                    x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                    
                    # Calculate center coordinates
                    center_x = (x1 + x2) / 2
                    center_y = (y1 + y2) / 2
                    
                    # Get class and confidence
                    cls = int(box.cls[0])
                    conf = float(box.conf[0])
                    class_name = model.names[cls]
                    
                    # Draw on frame
                    draw_coordinates(display_frame, center_x, center_y, 
                                   x1, y1, x2, y2, conf, class_name)
                    
                    # Print to console
                    print(f"[Frame {frame_count}] Detection {i+1}:")
                    print(f"  Class: {class_name}")
                    print(f"  Confidence: {conf:.3f}")
                    print(f"  Center: ({int(center_x)}, {int(center_y)})")
                    print(f"  Bounding Box: [{int(x1)}, {int(y1)}, {int(x2)}, {int(y2)}]")
                    print(f"  Frame Size: {display_frame.shape[1]}x{display_frame.shape[0]}")
                    print()
            
            # Display frame
            cv2.imshow('OAK-D Lite YOLO Detection', display_frame)
            
            # Handle keyboard input
            key = cv2.waitKey(1) & 0xFF
            if key == ord('q'):
                print("\nQuitting...")
                break
            elif key == ord('s'):
                # Save current frame
                save_counter += 1
                filename = f"detection_frame_{save_counter:04d}.jpg"
                cv2.imwrite(filename, display_frame)
                print(f"Frame saved as: {filename}")
    
    except KeyboardInterrupt:
        print("\nInterrupted by user")
    except Exception as e:
        print(f"\n✗ Error during detection: {e}")
        import traceback
        traceback.print_exc()
    finally:
        # Cleanup
        oak_cam.release()
        cv2.destroyAllWindows()
        print("\n" + "="*60)
        print("Detection stopped. Camera released.")
        print("="*60)


if __name__ == "__main__":
    main()

