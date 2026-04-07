# Full Project Context — Delta Robot Cake Picking System

This file provides the complete domain knowledge for Cursor so the agent understands
the entire project, not just individual tasks.

It includes: data collection, YOLO training, Jetson deployment, robot control,
orientation motor, vision pipeline, conveyor logic, and POC requirements.

---

# 1. System Overview

The project is a **real-time, high-speed industrial pick-and-place system** where:

- A **delta robot** picks **cakes** from Conveyor A  
- The cakes arrive in **random orientations**  
- Robot must rotate the cake using a **4th motor**  
- Then place the cake inside **plastic holders** on Conveyor B  
- **Conveyor never stops** — continuous “flying pick” mode  
- Entire pipeline must run in real-time on **Jetson Orin Nano**

This project involves:
- Computer vision (YOLO OBB + YOLO detect)
- Motion prediction
- Real-time robot control
- Hardware integration (ESP32 + stepper/encoder)
- Calibration via homography
- Multi-threaded pipelines
- TensorRT deployment
- High-speed conveyors
- Precision placement

---

# 2. Hardware Summary

### 2.1 Robot
- **Delta robot** with 3 primary motors (XYZ motion)
- **4th rotational axis** (gripper rotation)
- Controlled through **ESP32** (Serial1-based protocol)

### 2.2 Cameras
1. **Arducam AR0234 / IMX296 Global Shutter**
   - USB 3.0  
   - 1.6–2.3 MP  
   - High FPS (60–120)  
   - **Final deployment camera**

2. **OAK-D Lite**
   - For debugging and dataset capture  
   - Depth not required

### 2.3 Jetson Orin Nano Dev Kit
- Runs all vision inference  
- Controls pick/rotate/place pipeline  
- Communicates with ESP32 via serial  
- Runs TensorRT engine (for speed)

### 2.4 ESP32
- Reads serial commands
- Controls stepper motors (XYZ handled separately)
- Handles the 4th motor rotation
- Optional encoder for closed-loop control

---

# 3. Software Components

### 3.1 Python (Jetson)
Runs:
- YOLO OBB inference (cakes)
- YOLO detect inference (holders)
- Velocity estimation via EMA
- Lead prediction for flying pick
- Pixel → robot mapping (via homography)
- Motion planning
- Orientation command sending
- Multi-threading (vision + robot)

### 3.2 ESP32 Firmware
- Parses commands like:

ROTATE <angle>

- Sends:

ACK
DONE <angle>

- Steps motor with PID or controlled profile
- (Optional) reads encoder for closed-loop accuracy

### 3.3 Data Collection Scripts
Two automated pipelines:
- `collect_arucam_auto.py`
- `collect_oakd_auto.py`

Support:
- `--interval` timed capture  
- `--frames` limited capture  
- Metadata saving  
- No calibration  
- No robot interaction  
- Optional HuggingFace upload  

---

# 4. Vision Models

There are **two separate YOLO models**:

### 4.1 YOLOv8-OBB (Oriented Bounding Box)
Detects cakes and outputs:
- Center `cx, cy`
- Dimensions `w, h`
- **Orientation angle θ**

This angle defines how the cake is rotated on the conveyor.

### 4.2 YOLOv8-Detect (Standard Detection)
Detects plastic holders with standard bounding boxes.

These two models run together.

### 4.3 Training Scripts
- `train_cakes_obb.py`
- `train_holders_det.py`

Models will be exported to:
- ONNX  
- TensorRT  

For high-speed inference on Jetson.

---

# 5. Calibration & Coordinate Mapping

For runtime operation:
- Pixel coordinates → Robot coordinates via **3×3 homography**
- RANSAC used for robust computation
- Calibration stored in `calibration.yaml`
- Typical reprojection error: **2–3 mm**

Calibration *is not used* during data collection — only in runtime.

---

# 6. Conveyor & Motion Dynamics

### 6.1 Conveyor is **always ON**
Requires:
- Velocity estimation via EMA
- Lead tracking
- Predictive pick point:

P_pred = P_now + v * t_robot_delay


### 6.2 Holder Tracking
Track multiple holders simultaneously:
- Record their velocity  
- Predict future holder positions  
- Reserve holder for a cake  

---

# 7. Full Pick-and-Place Pipeline

### 7.1 Detection
- Run cake OBB model
- Run holder model
- Smooth detections with moving average

### 7.2 Match Cake → Holder
- Identify nearest viable holder for future placement
- Predict future positions of holders

### 7.3 Predict Pick Point
- Use conveyor velocity
- Use robot latency (approx 0.3–0.6s)
- Compute intercept point

### 7.4 Rotate Gripper (4th Axis)
This is **CRITICAL** to the system.

- YOLO gives `theta_vis`
- Jetson computes `theta_target`
- Sends:

ROTATE <angle>


ESP32 → Jetson:
ACK
DONE <angle_actual>
ERR <msg>


### 8.4 Control Methods
Closed-loop recommended:
- Rotary encoder
- PID control
- Smooth motion profile

Open-loop possible:
- Pure step counting
- Less reliable

### 8.5 Conversion

counts_per_rev = steps_per_rev * microsteps * gear_ratio
counts_per_deg = counts_per_rev / 360


---

# 9. Data Collection Process

Data is collected via automated scripts:
- Interval or fixed-frame capture
- Stores images + metadata
- Works with both Arducam and OAK-D Lite
- Uploadable to HuggingFace

NO calibration  
NO robot involvement  
NO manual clicking  
NO serial communication  

---

# 10. POC Requirements

The proof-of-concept must satisfy:

- **Conveyor always running**
- **Real-time angle detection**
- **Accurate 4th-axis rotation**
- **Accurate placement into moving holders**
- **15 successful runs / 50 attempts**

This is the benchmark for success.

---

# 11. Development Roadmap (Global)

### Phase 1 — Data Collection ✔  
### Phase 2 — Model Training ✔  
### Phase 3 — TensorRT Conversion (next)  
### Phase 4 — Jetson Inference Pipeline  
### Phase 5 — 4th Axis Rotation System (current focus)  
### Phase 6 — Cake→Holder Matching  
### Phase 7 — Pre-place Recheck  
### Phase 8 — Full Pick & Place Integration  
### Phase 9 — 50-run POC Test  
### Phase 10 — Performance improvement and refinement  

---

# 12. What Cursor Should Help With (Full-Scope)

Cursor should be able to:

### Vision & Inference
- Implement and optimize YOLO inference on Jetson  
- Build unified inference pipeline  
- Manage TensorRT engine creation and deployment  

### Robotics
- Implement 4th-axis rotation firmware (ESP32)  
- Tune PID loops  
- Build Jetson-side motion planning logic  
- Integrate 4th axis into pick sequence  
- Optimize timing, reduce latency  

### Data Processing
- Clean dataset  
- Augmentation improvements  
- Improve OBB accuracy  

### System Behavior
- Multi-threaded architecture  
- Matching logic (cake → holder)  
- Pre-place correction  
- Logging & metrics  
- Debugging tools  

### POC Automation
- Scripts to run 50-trial tests  
- Auto-measure success rate  
- Create heatmaps/visual logs  

---

# 13. Final Goal

A robust, real-time system that:

- Detects cakes + orientation  
- Predicts intercept points  
- Rotates gripper precisely  
- Places cake into moving holder  
- Works continuously  
- Achieves POC benchmark  
- Runs on Jetson + ESP32  
- Fully automated  

**End of Complete Project Context.**


