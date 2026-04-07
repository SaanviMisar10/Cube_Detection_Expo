#!/usr/bin/env python3
"""
OBB Pick-Place System
Delta Robot Pick-Place with YOLO OBB (Oriented Bounding Box) detection and 4th axis rotation.

Features:
- OBB detection for cakes and holders (with orientation angles)
- 4th axis gripper rotation to match object orientation
- Lead compensation for flying pick mode
- Homography-based pixel-to-robot coordinate transformation
"""

import depthai as dai
import cv2
import numpy as np
from ultralytics import YOLO
import serial
import time
import yaml
import sys
import argparse
from pathlib import Path
from collections import deque
from typing import Optional, Tuple, List, Dict


# ============================================================================
# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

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


# REUSABLE COMPONENTS (from existing system)
# ============================================================================

class OAKCamera:
    """OAK-D Lite camera interface (DepthAI v3 API)"""
    
    def __init__(self, socket_name="CAM_A"):
        self.pipeline = None
        self.device = None
        self.q_rgb = None
        self.socket_name = socket_name
        
    def initialize(self):
        """Initialize OAK-D Lite camera"""
        try:
            print("Connecting to OAK-D Lite...")
            self.device = dai.Device()
            self.pipeline = dai.Pipeline(self.device)
            
            # Find camera socket
            sockets = self.device.getConnectedCameras()
            print(f"Connected cameras: {[str(s) for s in sockets]}")
            
            cam_socket = None
            for socket in sockets:
                if str(socket) == self.socket_name or socket == getattr(dai.CameraBoardSocket, self.socket_name, None):
                    cam_socket = socket
                    break
            
            if cam_socket is None and len(sockets) > 0:
                cam_socket = sockets[0]
                print(f"Warning: {self.socket_name} not found, using {cam_socket}")
            
            if cam_socket is None:
                raise Exception("No camera found")
            
            # Create camera node
            cam_rgb = self.pipeline.create(dai.node.Camera).build(cam_socket)
            self.q_rgb = cam_rgb.requestFullResolutionOutput().createOutputQueue(maxSize=4, blocking=False)
            
            # Start pipeline
            self.pipeline.start()
            print(f"✓ Camera initialized: {cam_socket}")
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
    
    def release(self):
        """Release camera resources"""
        if self.device:
            self.device.close()
            print("Camera released")


class CalibrationTransform:
    """Handles pixel-to-robot coordinate transformation using homography"""
    
    def __init__(self, calibration_file):
        self.calibration_file = calibration_file
        self.homography_matrix = None
        self.workspace_limits = None
        self.load_calibration()
    
    def load_calibration(self):
        """Load calibration data"""
        try:
            with open(self.calibration_file, 'r') as f:
                calib_data = yaml.safe_load(f)
            
            # Load homography matrix
            if 'homography_matrix' in calib_data:
                self.homography_matrix = np.array(calib_data['homography_matrix'], dtype=np.float32)
                print(f"✓ Calibration loaded from {self.calibration_file}")
            else:
                print(f"✗ No homography matrix in calibration file")
                self.homography_matrix = None
                
        except Exception as e:
            print(f"✗ Failed to load calibration: {e}")
            self.homography_matrix = None
    
    def pixel_to_robot(self, pixel_coords):
        """Transform pixel coordinates to robot coordinates"""
        if self.homography_matrix is None:
            print("Warning: No calibration, using fallback")
            return [0.0, 0.0]
        
        try:
            # Convert pixel coords to homogeneous coordinates
            px, py = pixel_coords
            pixel_point = np.array([[px, py]], dtype=np.float32)
            
            # Apply homography transformation
            robot_point = cv2.perspectiveTransform(
                pixel_point.reshape(-1, 1, 2), 
                self.homography_matrix
            )
            
            robot_x = float(robot_point[0][0][0])
            robot_y = float(robot_point[0][0][1])
            
            return [robot_x, robot_y]
            
        except Exception as e:
            print(f"Transform error: {e}")
            return [0.0, 0.0]
    
    def is_in_workspace(self, robot_coords, workspace_limits):
        """Check if robot coordinates are within workspace"""
        x, y = robot_coords
        return (workspace_limits['x_min'] <= x <= workspace_limits['x_max'] and
                workspace_limits['y_min'] <= y <= workspace_limits['y_max'])


class RobotController:
    """Delta robot control via serial communication with 4th axis rotation"""
    
    def __init__(self, port, baud_rate=115200):
        self.port = port
        self.baud_rate = baud_rate
        self.serial = None
        self.current_pos = [0.0, 0.0, 0.0]
        self.current_angle = 0.0  # Current 4th axis angle
        
    def connect(self):
        """Connect to robot via serial"""
        try:
            self.serial = serial.Serial(self.port, self.baud_rate, timeout=1)
            time.sleep(2)  # Wait for connection
            self.serial.flush()
            print(f"✓ Robot connected: {self.port}")
            return True
        except Exception as e:
            print(f"✗ Robot connection failed: {e}")
            return False
    
    def send_command(self, command):
        """Send command to robot"""
        if self.serial and self.serial.is_open:
            try:
                # Write command to serial buffer
                self.serial.write((command + "\n").encode('utf-8'))
                
                # ← FIX 1: Force immediate send (prevents command queuing)
                self.serial.flush()
                
                print(f"  → {command}")
            except Exception as e:
                print(f"Command error: {e}")
        else:
            print("✗ Serial not connected")
    
    def move_ik(self, x, y, z):
        """Send IK movement command"""
        command = f"IK [{x:.2f},{y:.2f},{z:.2f}]"
        self.send_command(command)
        self.current_pos = [x, y, z]
    
    def grip(self):
        """Close gripper - send command in loop to force execution"""
        # Send grip command multiple times with 0.1ms intervals to force execution
        for _ in range(20):  # Send 20 times to ensure it gets through
            self.send_command("grip")
            time.sleep(0.0001)  # 0.1ms interval
    
    def release(self):
        """Open gripper - send command in loop to force execution"""
        # Flush any pending movement commands first
        if self.serial and self.serial.is_open:
            self.serial.flush()  # Clear any queued commands
        
        # Send release command multiple times with 0.1ms intervals to force execution
        for _ in range(20):  # Send 20 times to ensure it gets through
            self.send_command("release")
            time.sleep(0.0001)  # 0.1ms interval
        
        # Force immediate send and wait for command to be processed
        if self.serial and self.serial.is_open:
            self.serial.flush()  # Force send
        
        # Wait longer to ensure release command is processed by firmware
        time.sleep(0.3)  # Increased from 0.1 to 0.3
    
    def home(self):
        """Return to home position"""
        self.send_command("home")
        self.current_pos = [0.0, 0.0, 0.0]
        self.current_angle = 0.0
    
    def rotate_gripper(self, angle_deg, delay=0.5):
        """
        Rotate 4th axis motor to specified angle.
        
        Args:
            angle_deg: Target rotation angle in degrees (clamped to [-90, 90])
            delay: Fixed delay after command (firmware doesn't send feedback)
        
        Returns:
            actual_angle: The angle that was sent (clamped)
        """
        # Clamp angle to firmware limits
        clamped_angle = max(-90.0, min(90.0, angle_deg))
        
        # Send rotation command (firmware format: "orin <angle>")
        command = f"orin {clamped_angle:.2f}"
        self.send_command(command)
        
        # Wait for rotation to complete (firmware doesn't send feedback)
        time.sleep(delay)
        
        self.current_angle = clamped_angle
        return clamped_angle
    
    def start_conveyor(self):
        """Start conveyor belt"""
        self.send_command("StartStepper")
    
    def stop_conveyor(self):
        """Stop conveyor belt"""
        self.send_command("StopStepper")
    
    def set_conveyor_speed(self, speed):
        """Set conveyor speed in steps/s"""
        self.send_command(f"SetSpeed {speed}")
    
    def set_conveyor_acceleration(self, accel):
        """Set conveyor acceleration in steps/s²"""
        self.send_command(f"SetAcceleration {accel}")
    
    def change_conveyor_direction(self):
        """Reverse conveyor direction (firmware command: ChangeDirection)"""
        self.send_command("ChangeDirection")
        print("  -> Conveyor direction reversed")
    
    def disconnect(self):
        """Disconnect from robot"""
        if self.serial and self.serial.is_open:
            self.serial.close()
            print("Robot disconnected")


# ============================================================================
# OBB DETECTION AND ANGLE PROCESSING
# ============================================================================

class OBBDetector:
    """YOLO OBB detection with angle extraction for cube sorting."""
    
    def __init__(self, model_path, conf_threshold=0.25, cube_conf=None):
        self.model = YOLO(model_path)
        self.conf_threshold = conf_threshold  # Default threshold
        # Load class names from model (uses model's trained classes)
        # If model doesn't have names, fallback to: 0=cube.
        self.class_names = self.model.names if hasattr(self.model, 'names') else {0: 'cube'}
        
        # Cube confidence threshold
        self.cube_conf = cube_conf if cube_conf is not None else conf_threshold
        
        print(f"  Cube confidence: {self.cube_conf}")
        
    def detect(self, frame):
        """
        Run OBB detection on frame.
        
        Returns:
            List of detections: [{'class': 'cube', 'center': [cx, cy],
                                 'angle': deg, 'confidence': float, 'corners': array}]
        """
        results = self.model.predict(frame, conf=self.conf_threshold, verbose=False)
        detections = []
        
        if len(results) > 0 and results[0].obb is not None:
            obb = results[0].obb
            
            for i in range(len(obb)):
                # Get OBB data
                corners = obb.xyxyxyxy[i].cpu().numpy()  # Shape: (4, 2)
                conf = float(obb.conf[i])
                cls = int(obb.cls[i])
                
                # Normalize model classes to cube semantics.
                class_name = self.class_names.get(cls, f'class_{cls}')
                normalized_class = str(class_name).lower()
                if normalized_class in {'block', 'cake'}:
                    logical_class = 'cube'
                else:
                    logical_class = normalized_class

                # Cube-only filtering for active sorting pipeline.
                if logical_class == 'cube':
                    threshold = self.cube_conf
                else:
                    continue
                
                if conf < threshold:
                    continue
                
                # Calculate center
                center = corners.mean(axis=0)  # [cx, cy]
                
                # Calculate orientation angle from corners
                # Use first two corners to determine angle
                dx = corners[1][0] - corners[0][0]
                dy = corners[1][1] - corners[0][1]
                angle_rad = np.arctan2(dy, dx)
                angle_deg = np.degrees(angle_rad)
                
                # Normalize to [-180, 180]
                while angle_deg > 180:
                    angle_deg -= 360
                while angle_deg < -180:
                    angle_deg += 360
                
                detections.append({
                    'class': logical_class,
                    'raw_class': class_name,
                    'center': center,
                    'angle': angle_deg,
                    'confidence': conf,
                    'corners': corners
                })
        
        return detections
    
    def draw_detections(self, frame, detections):
        """Draw OBB detections on frame"""
        for det in detections:
            corners = det['corners'].astype(np.int32)
            cls = det['class']
            conf = det['confidence']
            angle = det['angle']
            
            # Draw OBB polygon
            color = (0, 255, 0) if cls == 'cube' else (255, 0, 0)
            cv2.polylines(frame, [corners], isClosed=True, color=color, thickness=2)
            
            # Draw center point
            center = tuple(det['center'].astype(int))
            cv2.circle(frame, center, 5, color, -1)
            
            # Draw label with angle
            label = f"{cls} {conf:.2f} {angle:.1f}°"
            top_left = tuple(corners[0])
            cv2.putText(frame, label, (top_left[0], top_left[1] - 10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)
        
        return frame


def smooth_angle(angle_history: deque, new_angle: float) -> float:
    """
    Smooth angle using circular mean (handles wrap-around at ±180°).
    
    Args:
        angle_history: Deque of recent angles
        new_angle: New angle measurement
    
    Returns:
        Smoothed angle
    """
    if len(angle_history) == 0:
        return new_angle
    
    # Convert to complex numbers for circular mean
    angles_rad = np.deg2rad(list(angle_history) + [new_angle])
    complex_angles = np.exp(1j * angles_rad)
    mean_complex = np.mean(complex_angles)
    mean_angle_rad = np.angle(mean_complex)
    mean_angle_deg = np.rad2deg(mean_angle_rad)
    
    return mean_angle_deg


def calculate_gripper_rotation_for_cake(cake_angle_deg: float, angle_offset: float = 0.0, angle_scale: float = 1.0) -> float:
    """
    Calculate required gripper rotation to align with cake.
    
    This applies calibrated transformation to convert camera-detected angle
    to the correct gripper rotation angle.
    
    Args:
        cake_angle_deg: Cake orientation angle from OBB (degrees)
        angle_offset: Calibration offset from gripper_calibration.yaml
        angle_scale: Calibration scale factor from gripper_calibration.yaml
    
    Returns:
        gripper_rotation_deg: Required rotation for 4th axis motor (clamped to [-90, 90])
    """
    # Apply calibrated transformation: scale then offset
    rotation_needed = (cake_angle_deg * angle_scale) + angle_offset
    
    # Normalize to [-180, 180]
    while rotation_needed > 180:
        rotation_needed -= 360
    while rotation_needed < -180:
        rotation_needed += 360
    
    # Clamp to firmware limits
    rotation_needed = max(-90.0, min(90.0, rotation_needed))
    
    return rotation_needed


def calculate_placement_rotation(cake_angle_deg: float, holder_angle_deg: float) -> float:
    """
    Calculate additional rotation needed to align cake with holder.
    
    Args:
        cake_angle_deg: Current cake orientation
        holder_angle_deg: Target holder orientation
    
    Returns:
        Additional rotation needed (clamped to [-90, 90])
    """
    angle_diff = holder_angle_deg - cake_angle_deg
    
    # Normalize to [-180, 180]
    while angle_diff > 180:
        angle_diff -= 360
    while angle_diff < -180:
        angle_diff += 360
    
    # Clamp to firmware limits
    angle_diff = max(-90.0, min(90.0, angle_diff))
    
    return angle_diff


# ============================================================================
# MAIN SYSTEM
# ============================================================================

class OBBPickPlaceSystem:
    """Main system integrating OBB detection, rotation, and robot control"""
    
    def __init__(self, config_file='config.yaml'):
        self.config = self.load_config(config_file)
        self.camera = None
        self.detector = None
        self.robot = None
        self.calibration = None
        
        # State management
        self.robot_busy = False
        self.frame_count = 0
        
        # Detection tracking
        self.cube_history = deque(maxlen=5)  # Position + angle history
        self.angle_history = deque(maxlen=3)  # Angle smoothing
        
        # Velocity tracking
        self.last_position = None
        self.last_frame_time = None
        self.velocity_history = deque(maxlen=5)
        
        # Load gripper angle calibration
        self.angle_offset = 0.0
        self.angle_scale = 1.0
        self.load_gripper_calibration()

        # Hardcoded bin positions for cube color sorting [x, y, z] in robot IK space.
        self.cube_bin_positions = {
            'red_magenta': [100.0, -60.0, 0.0],
            'yellow': [100.0, 0.0, 0.0],
            'green': [100.0, 60.0, 0.0],
        }
        
    def load_config(self, config_file):
        """Load configuration from YAML"""
        try:
            with open(config_file, 'r') as f:
                config = yaml.safe_load(f)
            return config
        except Exception as e:
            print(f"ERROR: Failed to load config: {e}")
            raise

    def load_gripper_calibration(self):
        """Load gripper angle calibration from file"""
        calib_file = self.config['robot'].get('gripper_calibration_file', 'gripper_calibration.yaml')
        
        if not Path(calib_file).exists():
            print(f"⚠ Gripper calibration file not found: {calib_file}")
            print("  Using default values (offset=0.0°, scale=1.0)")
            print("  Run 'python3 calibrate_gripper_angle.py' to calibrate")
            return
        
        try:
            with open(calib_file, 'r') as f:
                calib_data = yaml.safe_load(f)
            
            self.angle_offset = calib_data.get('angle_offset', 0.0)
            self.angle_scale = calib_data.get('angle_scale', 1.0)
            
            print(f"✓ Gripper calibration loaded from {calib_file}")
            print(f"  Angle offset: {self.angle_offset:.1f}°")
            print(f"  Angle scale:  {self.angle_scale:.2f}")
        except Exception as e:
            print(f"⚠ Error loading gripper calibration: {e}")
            print("  Using default values (offset=0.0°, scale=1.0)")
        except Exception as e:
            print(f"✗ Failed to load config: {e}")
            sys.exit(1)
    
    def initialize(self):
        """Initialize all system components"""
        print("\n" + "="*60)
        print("CUBE COLOR SORTING SYSTEM")
        print("="*60 + "\n")
        
        # Initialize camera
        print("[1/5] Initializing camera...")
        self.camera = OAKCamera(socket_name=self.config['camera']['socket'])
        if not self.camera.initialize():
            return False
        
        # Load OBB model
        print("\n[2/5] Loading OBB model...")
        try:
            model_path = self.config['camera']['model_path']
            self.detector = OBBDetector(
                model_path,
                conf_threshold=self.config['detection']['confidence_threshold'],
                cube_conf=self.config['detection'].get(
                    'cube_confidence',
                    self.config['detection'].get('cake_confidence')
                )
            )
            print(f"✓ OBB model loaded: {model_path}")
        except Exception as e:
            print(f"✗ Model load failed: {e}")
            return False
        
        # Connect to robot
        print("\n[3/5] Connecting to robot...")
        self.robot = RobotController(
            port=self.config['serial']['port'],
            baud_rate=self.config['serial']['baud_rate']
        )
        if not self.robot.connect():
            return False
        
        # Load calibration
        print("\n[4/5] Loading calibration...")
        if self.config['calibration']['enabled']:
            self.calibration = CalibrationTransform(
                self.config['calibration']['calibration_file']
            )
        else:
            print("Warning: Calibration disabled")
            self.calibration = None
        
        # Initialize conveyor
        print("\n[5/5] Initializing conveyor...")
        conveyor_config = self.config['conveyor']
        self.robot.set_conveyor_speed(conveyor_config['speed'])
        self.robot.set_conveyor_acceleration(conveyor_config['acceleration'])
        time.sleep(0.2)
        
        
        # Set conveyor direction if specified
        direction = conveyor_config.get('direction', 1)
        if direction == -1:
            print("Setting conveyor to reverse direction...")
            self.robot.change_conveyor_direction()
            time.sleep(0.2)  # Allow direction change to complete
        
        print("\nStarting conveyor...")
        self.robot.start_conveyor()
        print("✓ Conveyor started")
        time.sleep(0.5)
        
        # Move to home
        print("\nMoving to home position...")
        self.robot.home()
        time.sleep(0.5)
        
        print("\nRealseing gripper...")
        self.robot.release()
        time.sleep(0.5)

        print("\n" + "="*60)
        print("✓ SYSTEM READY")
        print("="*60 + "\n")
        
        return True
    
    def calculate_velocity_from_frames(self, current_pos):
        """Calculate velocity from frame-to-frame position changes"""
        current_time = time.time()
        
        if self.last_position is None or self.last_frame_time is None:
            self.last_position = current_pos
            self.last_frame_time = current_time
            return None
        
        dt = current_time - self.last_frame_time
        if dt < 0.01:  # Too fast, skip
            return None
        
        dx = current_pos[0] - self.last_position[0]
        dy = current_pos[1] - self.last_position[1]
        
        vx = dx / dt
        vy = dy / dt
        
        self.last_position = current_pos
        self.last_frame_time = current_time
        
        velocity = np.array([vx, vy])
        self.velocity_history.append(velocity)
        
        return velocity
    
    def calculate_pick_position_with_lead(self, pixel_coords, angle_deg):
        """Calculate pick position with lead compensation"""
        config_immediate = self.config['immediate_pick']
        
        # Apply lead compensation if enabled
        if config_immediate['use_lead_compensation']:
            velocity = self.calculate_velocity_from_frames(pixel_coords)
            
            if velocity is not None and len(self.velocity_history) >= 2:
                # Use EMA of velocity
                avg_velocity = np.mean(list(self.velocity_history), axis=0)
                robot_time = config_immediate['robot_movement_time']
                compensation = config_immediate['compensation_factor']
                
                # Calculate lead distance in pixels
                lead_px = avg_velocity[0] * robot_time * compensation
                lead_py = avg_velocity[1] * robot_time * compensation
                
                # Predict future position
                predicted_px = pixel_coords[0] + lead_px
                predicted_py = pixel_coords[1] + lead_py
                
                pixel_coords = [predicted_px, predicted_py]
        
        # Transform to robot coordinates
        robot_coords = self.calibration.pixel_to_robot(pixel_coords)
        
        # Add Z height and Y offset compensation
        pick_z = self.config['robot']['pick_z_height']
        pick_y_offset = self.config['robot'].get('pick_y_offset', 0.0)
        
        pick_position = [
            robot_coords[0], 
            robot_coords[1] + pick_y_offset,  # Apply Y offset
            pick_z
        ]
        
        return pick_position, angle_deg
    
    def match_cake_to_holder(self, cake_detection, holder_detections):
        """Match cake to best holder based on distance and angle"""
        if not holder_detections:
            return None
        
        best_holder = None
        best_score = float('inf')
        
        for holder in holder_detections:
            # Calculate distance
            distance = np.sqrt(
                (cake_detection['center'][0] - holder['center'][0])**2 +
                (cake_detection['center'][1] - holder['center'][1])**2
            )
            
            # Calculate angle difference
            angle_diff = abs(cake_detection['angle'] - holder['angle'])
            if angle_diff > 180:
                angle_diff = 360 - angle_diff
            
            # Combined score (lower is better)
            score = distance * 0.7 + angle_diff * 0.3
            
            if score < best_score:
                best_score = score
                best_holder = holder
        
        return best_holder
    

    def track_holder_position(self, holder_detection):
        """Track holder position and calculate velocity for lead compensation
        
        Improved version with:
        - Median-based outlier rejection
        - EMA (Exponential Moving Average) for smoother tracking
        - Better noise reduction
        """
        current_time = time.time()
        holder_pixel = holder_detection['center']
        
        self.holder_history.append({
            'position': holder_pixel,
            'time': current_time
        })
        
        # Calculate holder velocity if we have enough history
        if len(self.holder_history) >= 2:
            recent = list(self.holder_history)[-5:]  # Use last 5 frames
            
            if len(recent) >= 2:
                # Calculate velocity between consecutive frames
                velocities = []
                for i in range(1, len(recent)):
                    dt = recent[i]['time'] - recent[i-1]['time']
                    if dt > 0:
                        dx = recent[i]['position'][0] - recent[i-1]['position'][0]
                        dy = recent[i]['position'][1] - recent[i-1]['position'][1]
                        velocities.append([dx/dt, dy/dt])
                
                if velocities:
                    velocities_array = np.array(velocities)
                    
                    # Step 1: Calculate median velocity (robust to outliers)
                    median_velocity = np.median(velocities_array, axis=0)
                    
                    # Step 2: Reject outliers (velocities > 3x median deviation)
                    valid_velocities = []
                    for v in velocities:
                        deviation = np.abs(v - median_velocity)
                        median_deviation = np.median(np.abs(velocities_array - median_velocity), axis=0)
                        # Keep velocity if within 3x median deviation
                        if np.all(deviation <= 3 * median_deviation + 1e-6):  # +1e-6 to avoid division by zero
                            valid_velocities.append(v)
                    
                    if valid_velocities:
                        # Step 3: Use EMA for smoother tracking (adapts to speed changes)
                        new_velocity = np.mean(valid_velocities, axis=0)
                        
                        if self.holder_velocity is None:
                            # Initialize with first valid velocity
                            self.holder_velocity = new_velocity
                        else:
                            # EMA: alpha controls adaptation rate (0.3 = 30% new, 70% old)
                            alpha = 0.3
                            self.holder_velocity = alpha * new_velocity + (1 - alpha) * self.holder_velocity
        
        return self.holder_velocity
    
    def predict_holder_position(self, holder_detection, time_delay):
        """
        Predict where the holder will be after time_delay seconds.
        
        This compensates for the holder moving on the conveyor during robot movement.
        
        Args:
            holder_detection: Current holder detection
            time_delay: Time until robot reaches placement position (seconds)
        
        Returns:
            Predicted holder position in pixels [x, y]
        """
        current_pixel = holder_detection['center'].copy()
        
        # If we don't have velocity yet, return current position
        if self.holder_velocity is None:
            return current_pixel
        
        # Predict future position
        # holder_velocity is in pixels/second
        predicted_pixel = current_pixel + (self.holder_velocity * time_delay)
        
        return predicted_pixel

    def estimate_total_time_to_release(self):
        """
        Estimate total time from sequence start to release moment.
        
        Returns:
            Total time in seconds from start to release
        """
        t = self.config['timing']
        total_time = (
            t['gripper_delay'] +          # Step 1: initial rotation
            t['home_to_pick_delay'] +      # Step 2: move to hover (pick)
            t['hover_to_pick_delay'] +     # Step 3: move to pick
            t['gripper_delay'] +           # Step 4: grip
            t['pick_to_lift_delay'] +      # Step 5: lift
            t['lift_to_place_delay'] +     # Step 6: move to hover above place
            t['hover_to_pick_delay'] +     # Step 7: move down to place (descent)
            t['gripper_delay'] +           # Step 8: rotation to holder
            t.get('place_settling_delay', 0.3)  # Step 9: settling before release
        )
        return total_time

    def classify_cube_color(self, frame, detection):
        """
        Classify cube color around detection center using HSV thresholds.

        Returns one of: 'red', 'magenta', 'yellow', 'green', 'unknown'
        """
        cx, cy = detection['center'].astype(int)
        h, w = frame.shape[:2]
        cx = max(0, min(cx, w - 1))
        cy = max(0, min(cy, h - 1))

        # Sample a small ROI around center for more stable color estimate.
        half = 8
        x0, x1 = max(0, cx - half), min(w, cx + half + 1)
        y0, y1 = max(0, cy - half), min(h, cy + half + 1)
        roi = frame[y0:y1, x0:x1]
        if roi.size == 0:
            return 'unknown'

        mean_bgr = roi.reshape(-1, 3).mean(axis=0).astype(np.uint8)
        hsv = cv2.cvtColor(np.uint8([[mean_bgr]]), cv2.COLOR_BGR2HSV)[0, 0]
        hue, sat, val = int(hsv[0]), int(hsv[1]), int(hsv[2])

        # Ignore low-saturation / very dark areas.
        if sat < 50 or val < 40:
            return 'unknown'

        if hue <= 10 or hue >= 170:
            return 'red'
        if 140 <= hue <= 169:
            return 'magenta'
        if 20 <= hue <= 38:
            return 'yellow'
        if 40 <= hue <= 90:
            return 'green'
        return 'unknown'

    def get_bin_for_cube_color(self, color_name):
        """Map cube color to target hardcoded bin position."""
        if color_name in ('red', 'magenta'):
            return 'red_magenta', self.cube_bin_positions['red_magenta']
        if color_name == 'yellow':
            return 'yellow', self.cube_bin_positions['yellow']
        if color_name == 'green':
            return 'green', self.cube_bin_positions['green']
        return None, None

    def execute_pick_place_with_rotation(
        self,
        pick_position,
        cake_angle,
        holder_angle=None,
        holder_detection=None,
        target_bin_position=None,
        target_bin_name=None,
        target_color=None
    ):
        """
        Execute pick-place sequence with rotation.
        
        Sequence:
        1. Rotate gripper to match cake orientation
        2. Move to hover above cake (Z=0)
        3. Move down to pick position
        4. Grip cake
        5. Lift
        6. Move to hover above place (Z=0)
        7. Move down to place position (30mm below hover)
        8. Rotate to match holder (if provided)
        9. Release
        10. Return home
        """
        timing = self.config['timing']
        robot_config = self.config['robot']
        
        print("\n" + "="*60)
        print("EXECUTING PICK-PLACE WITH ROTATION")
        print("="*60)
        
        # Use hardcoded cube color bin if provided.
        if target_bin_position is not None:
            place_position = list(target_bin_position)
            print(f"[PRE] CUBE SORT MODE: color={target_color}, bin={target_bin_name}, place={place_position}")
        # PREDICT HOLDER POSITION AT START (legacy holder flow)
        elif holder_detection:
            total_delay = self.estimate_total_time_to_release()
            compensation = self.config['immediate_pick'].get('compensation_factor', 1.0)
            
            predicted_holder_pixel = self.predict_holder_position(
                holder_detection,
                total_delay * compensation
            )
            
            holder_robot_coords = self.calibration.pixel_to_robot(predicted_holder_pixel)
            
            place_z = robot_config.get('place_z_height', robot_config['place_position'][2])
            place_y_offset = robot_config.get('place_y_offset', 0.0)
            
            place_position = [
                holder_robot_coords[0],
                holder_robot_coords[1] + place_y_offset,
                place_z
            ]
            
            # Show prediction info
            original_pixel = holder_detection['center']
            pixel_shift = predicted_holder_pixel - original_pixel
            print(f"[PRE] HOLDER PREDICTION (for release moment):")
            print(f"      Total time to release: {total_delay:.2f}s")
            print(f"      Compensation factor: {compensation:.2f}")
            print(f"      Original holder position: {original_pixel}")
            print(f"      Predicted position at release: {predicted_holder_pixel}")
            print(f"      Pixel shift: [{pixel_shift[0]:.1f}, {pixel_shift[1]:.1f}]")
            print(f"      Place position: {place_position}")
        else:
            # Use fallback position with configurable offsets
            place_position = robot_config['place_position'].copy()
            if 'place_z_height' in robot_config:
                place_position[2] = robot_config['place_z_height']
            if 'place_y_offset' in robot_config:
                place_position[1] += robot_config['place_y_offset']
            print(f"[PRE] Using fallback place position: {place_position}")
        
        # STEP 1: Rotate gripper to match cake orientation (with calibration)
        gripper_rotation = calculate_gripper_rotation_for_cake(
            cake_angle, 
            angle_offset=self.angle_offset,
            angle_scale=self.angle_scale
        )
        print(f"[1/9] Rotating gripper to {gripper_rotation:.1f}° to match cake (camera angle: {cake_angle:.1f}°)")
        self.robot.rotate_gripper(gripper_rotation, delay=timing.get('gripper_delay', 0.2))
        print(f"  ✓ Gripper rotated")
        
        # STEP 2: Move to hover position above cake (Z=0 to avoid breaking cake)
        hover_position = [pick_position[0], pick_position[1], 0.0]
        print(f"[2/9] Moving to HOVER above cake: {hover_position}")
        self.robot.move_ik(*hover_position)
        time.sleep(timing['home_to_pick_delay'])
        print(f"  ✓ At hover position")
        
        # STEP 3: Move straight down to pick position
        print(f"[3/9] Moving DOWN to PICK: {pick_position}")
        self.robot.move_ik(*pick_position)
        time.sleep(timing.get('hover_to_pick_delay', 0.3))
        print(f"  ✓ At pick position")
        
        # STEP 4: Grip
        print("[4/9] Gripping cake...")
        self.robot.grip()
        time.sleep(timing['gripper_delay'])
        
        # STEP 4: Lift
        lift_z = pick_position[2] + robot_config['post_pick_lift']
        print(f"[5/9] Lifting to {lift_z:.1f}mm")
        self.robot.move_ik(pick_position[0], pick_position[1], lift_z)
        time.sleep(timing['pick_to_lift_delay'])
        
        # STEP 6: Move to hover position above place (Z=0 to avoid breaking cake)
        hover_place_position = [place_position[0], place_position[1], -10.0]
        print(f"[6/10] Moving to HOVER above place: {hover_place_position}")
        self.robot.move_ik(*hover_place_position)
        time.sleep(timing['lift_to_place_delay'])
        print(f"  ✓ At hover position above place")
        
        # STEP 7: Move straight down to place position (30mm below hover)
        actual_place_z = place_position[2] - 10.0  # 30mm below hover (Z=0)
        actual_place_position = [place_position[0], place_position[1], actual_place_z]
        print(f"[7/10] Moving DOWN to PLACE: {actual_place_position}")
        self.robot.move_ik(*actual_place_position)
        time.sleep(timing.get('hover_to_pick_delay', 0.3))  # Use same descent timing as pick
        print(f"  ✓ At place position")
        
        # STEP 8: Rotate to match holder (legacy holder flow)
        if target_bin_position is not None:
            print("[8/10] Cube sort mode: skipping holder alignment rotation")
        elif holder_angle is not None:
            holder_rotation = calculate_placement_rotation(cake_angle, holder_angle)
            if abs(holder_rotation) > 1.0:  # Only rotate if significant
                print(f"[8/10] Rotating to match holder: {holder_rotation:.1f}°")
                self.robot.rotate_gripper(holder_rotation, delay=timing.get('gripper_delay', 0.35))
            else:
                print("[8/10] No rotation needed (already aligned)")
        else:
            print("[8/10] No holder angle provided, skipping rotation")
        
        # Flush any pending commands to ensure release happens at this position
        if self.robot.serial and self.robot.serial.is_open:
            self.robot.serial.flush()
        time.sleep(0.1)
        
        # STEP 9: Release
        print("[9/10] Releasing cake...")
        time.sleep(timing.get('place_settling_delay', 0.4))
        self.robot.release()
        time.sleep(timing['gripper_delay'])
        
        # STEP 10: Return home
        home_position = robot_config['home_position']
        print(f"[10/10] Returning to HOME: {home_position}")
        self.robot.move_ik(*home_position)
        time.sleep(timing['place_to_home_delay'])
        
        print("\n✓ Pick-place cycle complete!")
        print("="*60 + "\n")
    
    def run(self):
        """Main detection and pick-place loop"""
        print("Starting detection loop...")
        print("Press Ctrl+C to stop\n")
        
        try:
            while True:
                # Get frame
                frame = self.camera.get_frame()
                if frame is None:
                    time.sleep(0.01)
                    continue
                
                self.frame_count += 1
                
                # Run OBB detection
                detections = self.detector.detect(frame)
                
                # Cube sorting mode: only process cubes.
                cubes = [d for d in detections if d['class'] == 'cube']

                # Process first cube if available and robot not busy
                if cubes and not self.robot_busy:
                    cube = cubes[0]
                    cube_color = self.classify_cube_color(frame, cube)
                    bin_name, bin_position = self.get_bin_for_cube_color(cube_color)

                    if bin_position is None:
                        print(f"[SKIP] Cube detected but color is unknown/unmapped: {cube_color}")
                        time.sleep(0.01)
                        continue
                    
                    # Smooth angle
                    smoothed_angle = smooth_angle(self.angle_history, cube['angle'])
                    self.angle_history.append(smoothed_angle)
                    
                    # Update history
                    self.cube_history.append({
                        'center': cube['center'],
                        'angle': smoothed_angle,
                        'time': time.time()
                    })
                    
                    # Check if we have enough history for stable detection
                    if len(self.cube_history) >= self.config['immediate_pick']['position_smoothing_frames']:
                        # Calculate pick position with lead compensation
                        pick_pos, pick_angle = self.calculate_pick_position_with_lead(
                            cube['center'], smoothed_angle
                        )
                        
                        # Validate workspace
                        workspace_limits = self.config['calibration']['workspace_limits']
                        if self.calibration.is_in_workspace(
                            [pick_pos[0], pick_pos[1]], workspace_limits
                        ):
                            # Execute pick-place to color bin
                            self.robot_busy = True
                            self.execute_pick_place_with_rotation(
                                pick_pos,
                                pick_angle,
                                target_bin_position=bin_position,
                                target_bin_name=bin_name,
                                target_color=cube_color
                            )
                            self.robot_busy = False
                            
                            # Reset tracking
                            self.cube_history.clear()
                            self.angle_history.clear()
                            self.velocity_history.clear()
                            self.last_position = None
                
                # Draw detections
                if self.config['display']['show_video']:
                    display_frame = self.detector.draw_detections(frame.copy(), detections)
                    display_resized = resize_for_display(display_frame)
                    cv2.imshow('OBB Pick-Place', display_resized)
                    if cv2.waitKey(1) & 0xFF == ord('q'):
                        break
                
                time.sleep(0.01)
        
        except KeyboardInterrupt:
            print("\n\nStopping system...")
        
        finally:
            self.cleanup()
    
    def cleanup(self):
        """Cleanup resources"""
        print("\nCleaning up...")
        if self.robot:
            self.robot.stop_conveyor()
            self.robot.disconnect()
        if self.camera:
            self.camera.release()
        cv2.destroyAllWindows()
        print("✓ Cleanup complete")


# ============================================================================
# MAIN ENTRY POINT
# ============================================================================

def main():
    parser = argparse.ArgumentParser(description='OBB Pick-Place System')
    parser.add_argument('--config', '-c', default='config.yaml',
                       help='Configuration file (default: config.yaml)')
    args = parser.parse_args()
    
    system = OBBPickPlaceSystem(config_file=args.config)
    
    if not system.initialize():
        print("✗ Initialization failed")
        return 1
    
    system.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())




