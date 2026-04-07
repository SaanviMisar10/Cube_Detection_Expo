#!/usr/bin/env python3
"""
Delta Robot Pick and Place - Immediate Pick Mode
Integrates OAK-D Lite camera, YOLO detection, and Delta robot control
Simplified 4-step pick-place sequence with lead compensation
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
import threading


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
    """Delta robot control via serial communication"""
    
    def __init__(self, port, baud_rate=115200):
        self.port = port
        self.baud_rate = baud_rate
        self.serial = None
        self.current_pos = [0.0, 0.0, 0.0]
        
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
                self.serial.write((command + "\n").encode('utf-8'))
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
        """Close gripper"""
        self.send_command("grip")
    
    def release(self):
        """Open gripper"""
        self.send_command("release")
    
    def home(self):
        """Return to home position"""
        self.send_command("home")
        self.current_pos = [0.0, 0.0, 0.0]
    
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
    
    def disconnect(self):
        """Disconnect from robot"""
        if self.serial and self.serial.is_open:
            self.serial.close()
            print("Robot disconnected")


class ImmediatePickPlaceSystem:
    """Main system integrating vision and robot control"""
    
    def __init__(self, config_file='config.yaml'):
        self.config = self.load_config(config_file)
        self.camera = None
        self.model = None
        self.robot = None
        self.calibration = None
        
        # State management
        self.robot_busy = False
        self.robot_thread = None
        self.cycle_count = 0
        
        # Detection tracking
        self.position_history = deque(maxlen=self.config['immediate_pick']['position_smoothing_frames'])
        self.frame_count = 0
        
        # Velocity tracking for frame-based prediction
        self.last_position = None
        self.last_frame_time = None
        self.velocity_history = deque(maxlen=5)  # Track last 5 velocity measurements
        
    def load_config(self, config_file):
        """Load configuration from YAML"""
        try:
            with open(config_file, 'r') as f:
                config = yaml.safe_load(f)
            print(f"✓ Config loaded: {config_file}")
            return config
        except Exception as e:
            print(f"✗ Config load failed: {e}")
            sys.exit(1)
    
    def initialize(self):
        """Initialize all system components"""
        print("\n" + "="*60)
        print("DELTA ROBOT PICK-PLACE - IMMEDIATE MODE")
        print("="*60 + "\n")
        
        # Initialize camera
        print("[1/4] Initializing camera...")
        self.camera = OAKCamera(socket_name=self.config['camera']['socket'])
        if not self.camera.initialize():
            return False
        
        # Load YOLO model
        print("\n[2/4] Loading YOLO model...")
        try:
            model_path = self.config['camera']['model_path']
            self.model = YOLO(model_path)
            print(f"✓ Model loaded: {model_path}")
        except Exception as e:
            print(f"✗ Model load failed: {e}")
            return False
        
        # Connect to robot
        print("\n[3/4] Connecting to robot...")
        self.robot = RobotController(
            port=self.config['serial']['port'],
            baud_rate=self.config['serial']['baud_rate']
        )
        if not self.robot.connect():
            return False
        
        # Load calibration
        print("\n[4/4] Loading calibration...")
        if self.config['calibration']['enabled']:
            self.calibration = CalibrationTransform(
                self.config['calibration']['calibration_file']
            )
        else:
            print("Warning: Calibration disabled")
            self.calibration = None
        
        print("\n" + "="*60)
        print("✓ SYSTEM READY")
        print("="*60 + "\n")
        
        # Move to home position
        print("Moving to home position...")
        self.robot.home()
        time.sleep(1)
        
        # Initialize conveyor
        print("\nInitializing conveyor...")
        conveyor_config = self.config['conveyor']
        self.robot.set_conveyor_speed(conveyor_config['speed'])
        self.robot.set_conveyor_acceleration(conveyor_config['acceleration'])
        time.sleep(0.5)
        
        print("Starting conveyor...")
        self.robot.start_conveyor()
        print("✓ Conveyor started")
        time.sleep(1)
        
        return True
    
    def calculate_pick_position_with_lead(self, pixel_coords):
        """Calculate pick position with FRAME-BASED velocity prediction for flying pick"""
        config_immediate = self.config['immediate_pick']
        
        # Apply lead compensation if enabled
        if config_immediate['use_lead_compensation']:
            # Get velocity estimate - even if it's the first measurement
            velocity = self.calculate_velocity_from_frames(pixel_coords)
            
            # Use average velocity from history, or estimate if not enough data
            if velocity is not None and len(self.velocity_history) >= 2:
                # We have good velocity data
                avg_vx = velocity[0]
                avg_vy = velocity[1]
                has_velocity = True
            elif len(self.position_history) >= 2:
                # Not enough velocity history, but estimate from position history
                positions = list(self.position_history)
                dx = positions[-1][0] - positions[0][0]
                dy = positions[-1][1] - positions[0][1]
                # Assume ~30 fps, estimate velocity
                dt = len(positions) * 0.033  # Approximate frame time
                avg_vx = dx / dt if dt > 0 else 0
                avg_vy = dy / dt if dt > 0 else 0
                has_velocity = True
                print(f"  📊 Estimating velocity from position history: ({avg_vx:.1f}, {avg_vy:.1f}) px/s")
            else:
                # No data at all - use current position
                print(f"  ⏳ Not enough data yet - using current position")
                target_pixel = pixel_coords
                has_velocity = False
            
            if has_velocity:
                # Predict future position based on measured/estimated velocity
                robot_time = config_immediate['robot_movement_time']
                arrival_buffer = config_immediate.get('arrival_buffer', 0.0)
                compensation_factor = config_immediate['compensation_factor']
                
                # Total time = robot movement time + buffer
                total_time = robot_time + arrival_buffer
                
                # Predict position using velocity * time * compensation_factor
                predicted_x = pixel_coords[0] + (avg_vx * total_time * compensation_factor)
                predicted_y = pixel_coords[1] + (avg_vy * total_time * compensation_factor)
                
                print(f"  🎯 Frame-Based Flying Pick Prediction:")
                print(f"     Current position: ({pixel_coords[0]:.0f}, {pixel_coords[1]:.0f})")
                print(f"     Measured velocity: ({avg_vx:.1f}, {avg_vy:.1f}) px/s")
                print(f"     Prediction time: {total_time:.2f}s (robot {robot_time:.2f}s + buffer {arrival_buffer:.2f}s)")
                print(f"     Compensation factor: {compensation_factor:.2f}x")
                print(f"     Raw prediction distance: {avg_vx * total_time:.1f}px, {avg_vy * total_time:.1f}px")
                print(f"     With compensation: {avg_vx * total_time * compensation_factor:.1f}px, {avg_vy * total_time * compensation_factor:.1f}px")
                print(f"     Predicted position: ({predicted_x:.0f}, {predicted_y:.0f})")
                print(f"     Movement: Δx={predicted_x - pixel_coords[0]:.0f}px, Δy={predicted_y - pixel_coords[1]:.0f}px")
                
                # Calculate actual time including gripper delay
                import time as time_module
                self._prediction_start_time = time_module.time()
                
                target_pixel = [predicted_x, predicted_y]
        else:
            target_pixel = pixel_coords
        
        # Transform to robot coordinates
        if self.calibration:
            robot_xy = self.calibration.pixel_to_robot(target_pixel)
        else:
            # Fallback: use fixed position
            robot_xy = [0.0, 0.0]
        
        # ========================================================================
        # CRITICAL VALIDATION: Check if predicted position is ACTUALLY reachable
        # This is the final gate - if robot can't reach it, REJECT the pick
        # ========================================================================
        workspace = self.config['calibration']['workspace_limits']
        in_x_workspace = workspace['x_min'] <= robot_xy[0] <= workspace['x_max']
        in_y_workspace = workspace['y_min'] <= robot_xy[1] <= workspace['y_max']
        
        if not (in_x_workspace and in_y_workspace):
            print(f"\n  ❌ REJECTED: Predicted position [{robot_xy[0]:.1f}, {robot_xy[1]:.1f}] is OUTSIDE robot workspace!")
            print(f"     Robot workspace: X[{workspace['x_min']:.1f}, {workspace['x_max']:.1f}] Y[{workspace['y_min']:.1f}, {workspace['y_max']:.1f}]")
            print(f"     X in range: {in_x_workspace} | Y in range: {in_y_workspace}")
            print(f"     → Skipping this pick (robot cannot reach)")
            return None  # Return None to signal skip this pick
        
        # Position is valid and reachable!
        print(f"  ✅ VALIDATED: Position [{robot_xy[0]:.1f}, {robot_xy[1]:.1f}] is within robot workspace")
        
        # Add Z coordinate
        pick_z = self.config['robot']['pick_z_height']
        pick_position = [robot_xy[0], robot_xy[1], pick_z]
        
        return pick_position
    
    def execute_pick_place_4_steps(self, pick_position):
        """Execute simplified 4-step pick-place sequence"""
        print("\n" + "="*60)
        print("EXECUTING PICK-PLACE (4 STEPS)")
        print("="*60)
        
        config_robot = self.config['robot']
        config_timing = self.config['timing']
        config_immediate = self.config['immediate_pick']
        
        # Check if we should stop conveyor (for stop-and-pick mode)
        stop_conveyor = config_immediate.get('stop_conveyor_for_pick', False)
        
        if stop_conveyor:
            print("\n[PREP] Stopping conveyor for accurate pick...")
            self.robot.stop_conveyor()
            time.sleep(0.3)  # Brief settling
        else:
            print("\n[MODE] FLYING PICK - Conveyor continues running!")
        
        pick_x, pick_y, pick_z = pick_position
        
        # STEP 1: PICK (move directly to object)
        print(f"\n[1/4] Moving to PICK position: [{pick_x:.1f}, {pick_y:.1f}, {pick_z:.1f}]")
        import time as time_module
        move_start = time_module.time()
        self.robot.move_ik(pick_x, pick_y, pick_z)
        
        # Wait for robot to actually reach the pick position
        # Use robot_movement_time ONLY for display (prediction time)
        # Use proper movement delay for actual timing!
        prediction_time = config_immediate['robot_movement_time']
        actual_movement_delay = config_timing.get('home_to_pick_delay', 0.8)  # Home→Pick distance ~55mm @ 75mm/s = 0.73s
        
        time.sleep(actual_movement_delay)
        
        move_end = time_module.time()
        actual_time_taken = move_end - move_start
        
        print("  ✓ Gripping object NOW...")
        print(f"  ⏱️  ACTUAL TIME TAKEN: {actual_time_taken:.2f}s (movement delay: {actual_movement_delay:.2f}s, prediction: {prediction_time:.2f}s)")
        
        # Calculate if we have prediction timing data
        if hasattr(self, '_prediction_start_time'):
            total_elapsed = move_end - self._prediction_start_time
            print(f"  ⏱️  TOTAL TIME from detection to grip: {total_elapsed:.2f}s")
        
        self.robot.grip()
        time.sleep(config_timing['gripper_delay'])  # Wait for gripper to close
        
        # STEP 2: LIFT (raise straight up for clearance)
        lift_z = pick_z + config_robot['post_pick_lift']
        print(f"\n[2/4] Lifting to safe height: [{pick_x:.1f}, {pick_y:.1f}, {lift_z:.1f}]")
        self.robot.move_ik(pick_x, pick_y, lift_z)
        lift_delay = config_timing.get('pick_to_lift_delay', config_timing['short_movement_delay'])
        time.sleep(lift_delay)
        
        # STEP 3: PLACE (move to drop location)
        place_x, place_y, place_z = config_robot['place_position']
        print(f"\n[3/4] Moving to PLACE position: [{place_x:.1f}, {place_y:.1f}, {place_z:.1f}]")
        
        # Track timing for place movement
        place_move_start = time.time()
        self.robot.move_ik(place_x, place_y, place_z)
        
        # Use specific delay for lift→place movement
        movement_delay = config_timing.get('lift_to_place_delay', config_timing['long_movement_delay'])
        place_settling = config_timing.get('place_settling_delay', 0.2)
        total_delay = movement_delay + place_settling
        
        print(f"  ⏱️  Waiting {total_delay:.2f}s (movement: {movement_delay:.1f}s + settling: {place_settling:.1f}s)")
        time.sleep(total_delay)
        
        place_actual_time = time.time() - place_move_start
        print(f"  ✓ Robot settled at place position (actual time: {place_actual_time:.2f}s)")
        print("  ✓ Releasing object NOW...")
        self.robot.release()
        time.sleep(config_timing['gripper_delay'])
        
        # STEP 4: HOME (return to start)
        home_x, home_y, home_z = config_robot['home_position']
        print(f"\n[4/4] Returning to HOME: [{home_x:.1f}, {home_y:.1f}, {home_z:.1f}]")
        self.robot.move_ik(home_x, home_y, home_z)
        home_delay = config_timing.get('place_to_home_delay', config_timing['long_movement_delay'])
        time.sleep(home_delay)
        
        # Restart conveyor if it was stopped
        if stop_conveyor:
            print("\n[FINISH] Restarting conveyor...")
            self.robot.start_conveyor()
            time.sleep(0.2)
        
        print("\n" + "="*60)
        print("✓ PICK-PLACE COMPLETE!")
        print("="*60 + "\n")
    
    def start_pick_place_thread(self, pick_position):
        """Start pick-place in background thread (non-blocking)"""
        def worker():
            self.robot_busy = True
            try:
                self.execute_pick_place_4_steps(pick_position)
                self.cycle_count += 1
            except Exception as e:
                print(f"✗ Pick-place error: {e}")
            finally:
                self.robot_busy = False
        
        self.robot_thread = threading.Thread(target=worker)
        self.robot_thread.start()
    
    def smooth_detection(self, current_detection):
        """Smooth detection position over multiple frames"""
        self.position_history.append(current_detection)
        
        if len(self.position_history) < 2:
            return current_detection
        
        # Average positions
        avg_x = sum(p[0] for p in self.position_history) / len(self.position_history)
        avg_y = sum(p[1] for p in self.position_history) / len(self.position_history)
        
        return [avg_x, avg_y]
    
    def calculate_velocity_from_frames(self, current_position):
        """
        Calculate object velocity by tracking position changes across frames.
        Returns velocity in pixels per second.
        """
        import time
        
        current_time = time.time()
        
        if self.last_position is None or self.last_frame_time is None:
            # First detection - no velocity yet
            self.last_position = current_position
            self.last_frame_time = current_time
            return None
        
        # Calculate time delta
        dt = current_time - self.last_frame_time
        
        if dt < 0.01:  # Avoid division by zero or too small dt
            return None
        
        # Calculate velocity in pixels/second
        dx = current_position[0] - self.last_position[0]
        dy = current_position[1] - self.last_position[1]
        
        velocity_x = dx / dt
        velocity_y = dy / dt
        
        # Store velocity measurement
        self.velocity_history.append([velocity_x, velocity_y])
        
        # Update last position and time
        self.last_position = current_position
        self.last_frame_time = current_time
        
        # Return average velocity from history (smoothing)
        if len(self.velocity_history) > 0:
            avg_vx = sum(v[0] for v in self.velocity_history) / len(self.velocity_history)
            avg_vy = sum(v[1] for v in self.velocity_history) / len(self.velocity_history)
            return [avg_vx, avg_vy]
        
        return [velocity_x, velocity_y]
    
    def is_in_workspace(self, pixel_coords):
        """
        LOOSE pixel check - just filter obvious outliers/background objects.
        Final validation happens AFTER prediction in calculate_pick_position_with_lead()
        which checks if predicted robot position is actually reachable.
        """
        config_immediate = self.config['immediate_pick']
        
        px, py = pixel_coords[0], pixel_coords[1]
        
        # Get LOOSE trigger zone from config - intentionally wide
        trigger = config_immediate['trigger_zone']
        
        # Check if BOTH X and Y are within LOOSE trigger zone
        in_x_range = trigger['x_min'] <= px <= trigger['x_max']
        in_y_range = trigger['y_min'] <= py <= trigger['y_max']
        
        in_workspace = in_x_range and in_y_range
        
        # Note: This is NOT strict validation - we accept anything in this wide area
        # and rely on robot workspace validation after lead compensation
        
        if self.frame_count % 30 == 0 and len(self.position_history) > 0:
            # Debug output every 30 frames
            status = "✓ IN WORKSPACE" if in_workspace else "✗ Outside"
            print(f"[Frame {self.frame_count}] Pos: ({px:.0f}, {py:.0f}) | X: {in_x_range} | Y: {in_y_range} | {status}")
        
        return in_workspace
    
    def draw_annotations(self, frame, detections):
        """Draw bounding boxes and info on frame"""
        if not self.config['display']['show_annotations']:
            return frame
        
        for detection in detections:
            x1, y1, x2, y2 = detection['bbox']
            cx, cy = detection['center']
            conf = detection['confidence']
            cls = detection['class']
            
            # Draw bounding box
            cv2.rectangle(frame, (int(x1), int(y1)), (int(x2), int(y2)), (0, 255, 0), 2)
            
            # Draw center point
            cv2.circle(frame, (int(cx), int(cy)), 5, (0, 0, 255), -1)
            
            # Draw label
            label = f"{cls} {conf:.2f}"
            coord_text = f"({int(cx)}, {int(cy)})"
            
            cv2.putText(frame, label, (int(x1), int(y1) - 25), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            cv2.putText(frame, coord_text, (int(x1), int(y1) - 10), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        
        # Draw status bar
        status_text = f"Mode: IMMEDIATE | Cycles: {self.cycle_count} | Robot: {'BUSY' if self.robot_busy else 'READY'}"
        cv2.putText(frame, status_text, (10, 30), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2)
        
        # Draw workspace trigger zone (rectangle)
        trigger = self.config['immediate_pick']['trigger_zone']
        x_min, x_max = int(trigger['x_min']), int(trigger['x_max'])
        y_min, y_max = int(trigger['y_min']), int(trigger['y_max'])
        
        # Draw rectangle showing trigger zone
        cv2.rectangle(frame, (x_min, y_min), (x_max, y_max), (255, 0, 255), 2)
        
        # Label the workspace
        cv2.putText(frame, "WORKSPACE", (x_min + 10, y_min - 10), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 0, 255), 2)
        
        # Draw center crosshair
        origin = self.config['calibration']['origin_pixel']
        cv2.drawMarker(frame, (origin[0], origin[1]), (0, 255, 255), 
                      cv2.MARKER_CROSS, 20, 2)
        
        return frame
    
    def run(self):
        """Main detection and pick-place loop"""
        print("\n" + "="*60)
        print("STARTING IMMEDIATE PICK MODE")
        print("Press 'q' to quit, 'p' to pause/resume, 's' to toggle conveyor")
        print("="*60 + "\n")
        
        paused = False
        conveyor_running = True
        
        try:
            while True:
                # Get frame
                frame = self.camera.get_frame()
                if frame is None:
                    continue
                
                self.frame_count += 1
                
                # Run YOLO detection
                results = self.model.predict(
                    frame,
                    conf=self.config['immediate_pick']['min_detection_confidence'],
                    imgsz=self.config['detection']['inference_size'],
                    verbose=False
                )
                
                # Process detections
                detections = []
                if len(results[0].boxes) > 0:
                    for box in results[0].boxes:
                        x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                        cx = (x1 + x2) / 2
                        cy = (y1 + y2) / 2
                        conf = float(box.conf[0])
                        cls = self.model.names[int(box.cls[0])]
                        
                        detections.append({
                            'bbox': (x1, y1, x2, y2),
                            'center': (cx, cy),
                            'confidence': conf,
                            'class': cls
                        })
                
                # Check for pick trigger (if not paused and robot ready)
                if not paused and not self.robot_busy and len(detections) > 0:
                    # Use first detection
                    detection = detections[0]
                    pixel_coords = list(detection['center'])
                    
                    # ALWAYS update velocity tracking (even if not in workspace)
                    # This builds up velocity history for when object enters workspace
                    current_velocity = self.calculate_velocity_from_frames(pixel_coords)
                    
                    # Smooth detection
                    smoothed_coords = self.smooth_detection(pixel_coords)
                    
                    # STAGE 1: Loose pixel check (filter obvious outliers)
                    if self.is_in_workspace(smoothed_coords):
                        print(f"\n{'='*60}")
                        print(f"🎯 OBJECT DETECTED IN TRIGGER ZONE")
                        print(f"{'='*60}")
                        print(f"Frame: {self.frame_count}")
                        print(f"Detection: ({smoothed_coords[0]:.0f}, {smoothed_coords[1]:.0f})")
                        print(f"Velocity history: {len(self.velocity_history)} measurements")
                        
                        # STAGE 2: Calculate pick position with lead compensation
                        # This also validates if predicted position is reachable (returns None if not)
                        pick_position = self.calculate_pick_position_with_lead(smoothed_coords)
                        
                        # STAGE 3: Final check - only proceed if position is valid
                        if pick_position is not None:
                            print(f"\n✅ PICK APPROVED!")
                            print(f"Robot pick position: [{pick_position[0]:.1f}, {pick_position[1]:.1f}, {pick_position[2]:.1f}]")
                            
                            # Start pick-place in background
                            self.start_pick_place_thread(pick_position)
                            
                            # Clear history after trigger
                            self.position_history.clear()
                            self.velocity_history.clear()
                            self.last_position = None
                            self.last_frame_time = None
                        else:
                            print(f"\n⏭️  PICK SKIPPED - Predicted position outside robot workspace")
                            # Don't clear history - maybe next frame will be better
                
                # Draw annotations
                if self.config['display']['show_video']:
                    display_frame = self.draw_annotations(frame.copy(), detections)
                    # cv2.imshow('Delta Pick-Place - Immediate Mode', display_frame)
                                        # Create resizable window if it doesn't exist
                    window_name = 'Delta Pick-Place - Immediate Mode'
                    if not hasattr(self, '_window_created'):
                        cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
                        self._window_created = True
                    
                    cv2.imshow(window_name, display_frame)
                
                # Handle keyboard input
                key = cv2.waitKey(1) & 0xFF
                if key == ord('q'):
                    print("\nQuitting...")
                    break
                elif key == ord('p'):
                    paused = not paused
                    print(f"{'PAUSED' if paused else 'RESUMED'}")
                elif key == ord('s'):
                    # Toggle conveyor
                    if conveyor_running:
                        print("Stopping conveyor...")
                        self.robot.stop_conveyor()
                        conveyor_running = False
                    else:
                        print("Starting conveyor...")
                        self.robot.start_conveyor()
                        conveyor_running = True
        
        except KeyboardInterrupt:
            print("\nInterrupted by user")
        except Exception as e:
            print(f"\n✗ Error: {e}")
            import traceback
            traceback.print_exc()
        finally:
            self.cleanup()
    
    def cleanup(self):
        """Clean up resources"""
        print("\n" + "="*60)
        print("SHUTTING DOWN...")
        print("="*60)
        
        # Stop conveyor
        if self.robot and self.robot.serial and self.robot.serial.is_open:
            print("Stopping conveyor...")
            self.robot.stop_conveyor()
            time.sleep(0.5)
        
        # Wait for robot thread
        if self.robot_thread and self.robot_thread.is_alive():
            print("Waiting for robot to finish...")
            self.robot_thread.join(timeout=10)
        
        # Release resources
        if self.camera:
            self.camera.release()
        if self.robot:
            self.robot.disconnect()
        
        cv2.destroyAllWindows()
        
        print(f"\n✓ System stopped. Completed cycles: {self.cycle_count}")
        print("="*60 + "\n")


def main():
    parser = argparse.ArgumentParser(description='Delta Robot Immediate Pick-Place System')
    parser.add_argument('--config', default='config.yaml', help='Config file path')
    parser.add_argument('--no-display', action='store_true', help='Run without video display')
    args = parser.parse_args()
    
    # Override display setting if --no-display
    system = ImmediatePickPlaceSystem(config_file=args.config)
    if args.no_display:
        system.config['display']['show_video'] = False
    
    # Initialize and run
    if system.initialize():
        system.run()
    else:
        print("\n✗ Initialization failed. Exiting.")
        sys.exit(1)


if __name__ == "__main__":
    main()

