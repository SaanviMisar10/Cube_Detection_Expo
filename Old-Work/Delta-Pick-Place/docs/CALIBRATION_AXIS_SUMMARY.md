# 🧭 Camera-Robot Coordinate System & Axis Orientation

**Your Question:** "For x and y axis of the robot, what have you taken x and y axis to be with respect to the conveyor?"

**Short Answer:** We haven't properly handled axis orientation yet because calibration accuracy was the first priority. Axis flipping is a separate issue we'll address AFTER accurate calibration.

---

## 📐 Current Coordinate Systems

### **Camera/Conveyor Coordinates:**

```
         Camera View (Top-Down)
         
              Y ↑
                |
                |
    X ← ────────+──────── → X
                |
                |
                ↓
                
    Object Movement on Conveyor:
    - Moves RIGHT → X increases (1000 → 1500 → 2000)
    - Moves DOWN → Y increases
```

### **Robot Coordinates:**

```
         Robot Perspective
         
         Y ↑ (forward)
           |
           |
    -X ────+──────── +X
    (left) |       (right)
           |
           ↓
           
    Your Observation:
    - IK [-100, 0, -60] → Robot moves LEFT
    - IK [+100, 0, -60] → Robot moves RIGHT
    - IK [0, -50, -60] → Robot moves FORWARD
    - IK [0, +50, -60] → Robot moves BACKWARD
```

---

## 🔄 The Axis Orientation Issue

### **The Problem:**

When camera sees object at pixel (1500, 700) moving RIGHT (X increasing):
- Homography transforms to robot coordinates: (25.3, -42.1) mm
- System sends: `IK [25.3, -42.1, -60]`
- **Question:** Is this the correct direction, or should it be `IK [-25.3, -42.1, -60]`?

### **Why We Don't Know Yet:**

The current 57mm calibration error is SO LARGE that we can't tell if there's also an axis flip issue!

```
Example: Object actually at (-10, -5) relative to robot

Current calibration gives: (16.4, -53.8) ← 57mm off!

Flipped axes would give: (-16.4, -53.8) ← Still 50+ mm off!

We can't diagnose axis orientation until calibration is accurate!
```

---

## ✅ TWO-STEP SOLUTION

### **Step 1: Fix Calibration Accuracy** ⬅️ **DO THIS FIRST**

Use manual 4-point calibration:
```bash
python3 calibrate_manual.py
```

This will give us pixel-to-robot transformation accurate to <1mm.

### **Step 2: Determine & Fix Axis Orientation** ⬅️ **DO THIS SECOND**

After accurate calibration, we'll test axis orientation:

```python
# Place object at known pixel location
test_pixel = (1200, 700)  # Object on conveyor

# Transform to robot coordinates
robot_x, robot_y = pixel_to_robot(1200, 700)
# Result: (30.5, -15.2) for example

# Test pick:
# 1. Try as-is: IK [30.5, -15.2, -60]
# 2. If robot moves wrong direction, flip axes
```

**Possible axis configurations:**
```python
# Configuration A: No flip
pick_pos = [robot_x, robot_y, -60]

# Configuration B: Flip X
pick_pos = [-robot_x, robot_y, -60]

# Configuration C: Flip Y  
pick_pos = [robot_x, -robot_y, -60]

# Configuration D: Flip both
pick_pos = [-robot_x, -robot_y, -60]
```

We'll test which one makes the robot move to the correct position.

---

## 🎯 How to Determine Correct Axis Orientation

### **After Manual Calibration:**

**Test 1: Origin Point**
```bash
# Place object at origin pixel (1020, 708)
# This should transform to (0, 0) ← robot origin
# Send: IK [0, 0, -60]
# Robot should pick exactly at that point ✓
```

**Test 2: Right of Origin**  
```bash
# Place object at (1120, 708) ← 100px right
# Transform gives: (50, 0) for example
# Send: IK [50, 0, -60]
# Check: Does robot move RIGHT from origin?
#   - YES → X axis correct ✓
#   - NO → Need to flip X: IK [-50, 0, -60]
```

**Test 3: Forward of Origin**
```bash
# Place object at (1020, 608) ← 100px up
# Transform gives: (0, -50) for example  
# Send: IK [0, -50, -60]
# Check: Does robot move FORWARD from origin?
#   - YES → Y axis correct ✓
#   - NO → Need to flip Y: IK [0, 50, -60]
```

---

## 🔧 Implementation: Axis Flip in Code

Once we know which axes to flip, we'll add to `integrated_pick_place.py`:

```python
# In pixel_to_robot or where we set pick_pos:

# Current code:
robot_x, robot_y = self.pixel_to_robot(center_x, center_y)
self.robot_ctrl.pick_pos = [robot_x, robot_y, -60]

# Add axis flip configuration:
# (determined from testing above)
FLIP_X = True   # ← Set based on Test 2
FLIP_Y = False  # ← Set based on Test 3

if FLIP_X:
    robot_x = -robot_x
if FLIP_Y:
    robot_y = -robot_y

self.robot_ctrl.pick_pos = [robot_x, robot_y, -60]
```

Or in config.yaml:
```yaml
calibration:
  enabled: true
  flip_x: true   # Flip X axis for robot
  flip_y: false  # Keep Y axis as-is
```

---

## 🧠 Why Axis Flipping Is Separate from Calibration

### **Calibration:**
- Maps pixel coordinates to physical millimeters
- Handles camera angle, perspective, scale
- Result: Accurate position in robot's coordinate frame

### **Axis Orientation:**
- Determines if robot's +X is camera's +X or -X
- Simple sign flip: `x → -x`
- Depends on how robot coordinate system is defined

### **Example:**

```
Camera sees object at:     (1200, 700) pixels
                              ↓
                        [Calibration]
                              ↓
Physical position:         (35.2, -12.5) mm

Now, which direction is that relative to robot?

Option A: Robot +X = Right → IK [35.2, -12.5, -60]
Option B: Robot +X = Left  → IK [-35.2, -12.5, -60] ← axis flip

Calibration gives accurate distance/position.
Axis orientation determines the sign.
```

---

## 📋 Action Plan Summary

### **NOW: Fix Calibration (57mm error → <1mm)**
```bash
python3 calibrate_manual.py
# Follow prompts to mark 4-6 points
# Test: python3 test_calibration.py
# Should see origin → (0, 0) ± 1mm
```

### **THEN: Determine Axis Orientation**
```bash
# Run system with accurate calibration
python3 integrated_pick_place.py

# Observe robot movement:
# - Does it move toward object or away?
# - Does it move left when should go right?
# - Note which axes need flipping
```

### **FINALLY: Add Axis Flip Config**
```python
# Update integrated_pick_place.py with correct flip flags
FLIP_X = True/False  # Based on testing
FLIP_Y = True/False  # Based on testing
```

---

## 🎓 Key Insights

1. **Calibration ≠ Axis Orientation**
   - Calibration: Pixel → Physical distance (magnitude)
   - Axis: Which direction is positive (sign)

2. **Why You Tried Axis Flipping But It Didn't Work:**
   - The 57mm calibration error was too large
   - Flipping axes: (16.4, -53.8) → (-16.4, -53.8)
   - Still 53mm off in Y! The problem was calibration, not axes.

3. **After Accurate Calibration:**
   - Pixel (1020, 708) → Robot (0.0, 0.0) ← accurate origin
   - Pixel (1120, 708) → Robot (50.0, 0.0) ← if no flip needed
   - OR Pixel (1120, 708) → Robot (-50.0, 0.0) ← if X flip needed
   - We'll know which is correct by testing!

---

## 🔍 Camera Placement Options

### **Current Setup: Angled Camera (Gripper Visible)**

```
                  Camera ●
                     ╲
                      ╲
                       ╲
    Conveyor ═══════════╲═══════
                         ╲
                          ● Robot
```

**Pros:**
- ✅ See gripper during pick
- ✅ Visual feedback
- ✅ Long tracking distance

**Cons:**
- ⚠ Requires calibration (but that's what we're fixing!)
- ⚠ Perspective distortion (homography handles this)

### **Alternative: Top-Down Camera**

```
                  Camera ●
                     │
                     │ (straight down)
    Conveyor ════════╧═══════
                     
                     ● Robot (not visible)
```

**Pros:**
- ✅ No perspective distortion
- ✅ Simple pixel-to-mm scaling

**Cons:**
- ❌ Can't see gripper
- ❌ Blind picking
- ❌ Objects appear suddenly

**Recommendation:** Keep angled camera, fix calibration! The angled view is BETTER once calibrated correctly.

---

## 🎯 Bottom Line

**Your Question:** What axis orientation are we using?

**Answer:** We haven't finalized it yet because:
1. Current calibration is 57mm off (catastrophic)
2. Can't diagnose axis issues until calibration is accurate
3. Need to test with accurate calibration first

**Next Steps:**
1. ✅ Run `calibrate_manual.py` → Get <1mm accuracy
2. ✅ Test robot picks → Observe direction
3. ✅ Add axis flips if needed → Perfect picking!

---

**The manual calibration will solve your accuracy problem. Then axis orientation will be obvious from testing!** 🎯


