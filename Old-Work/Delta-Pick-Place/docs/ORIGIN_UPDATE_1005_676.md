# 📍 Origin Update to [1005, 676] - Camera Shift Fix

## 🔄 What Happened

The camera physically moved from its calibrated position, causing the robot to go to incorrect positions (too far right). The origin was manually adjusted from **[1065, 712]** to **[1005, 676]** to compensate.

---

## 📊 Camera Movement Analysis

### **Position Change:**
- **Old calibration origin:** [1065, 712]
- **New manual origin:** [1005, 676]
- **Shift:** **-60 pixels X** (left), **-36 pixels Y** (up)

### **Why This Matters:**
When the camera moves but calibration data isn't updated, every pixel-to-robot coordinate transformation is offset by the camera shift amount. This caused the robot to miss objects completely.

---

## ✅ Files Updated

### **1. config.yaml**

#### `detection.target_zone` (Lines 42-43)
```yaml
target_zone:
  x: 1005  # NEW origin X
  y: 676   # NEW origin Y
```

#### `calibration.origin_pixel` (Line 108)
```yaml
origin_pixel: [1005, 676]  # NEW origin for camera position
```

#### `workspace_pixel_bounds` (Lines 57-60) - User Adjusted
```yaml
workspace_pixel_bounds:
  x_min: 824   # Right edge - adjusted by user
  x_max: 1356  # Left edge - adjusted by user
  y_min: 528   # Forward edge - adjusted by user
  y_max: 1018  # Backward edge - adjusted by user
```

#### `trigger_zone` (Lines 67-70) - User Adjusted
```yaml
trigger_zone:
  x_min: 760   # Loose bounds - adjusted by user
  x_max: 1460
  y_min: 486
  y_max: 1086
```

---

### **2. calibrate_manual_v2.py** (Line 388)
```python
'origin_pixel': self.calib_config.get('origin_pixel', [1005, 676]),
```
**Changed from:** `[1020, 708]`
**Why:** Default fallback value when config doesn't specify origin

---

### **3. calibrate_manual.py** (Line 294)
```python
'origin_pixel': self.calib_config.get('origin_pixel', [1005, 676]),
```
**Changed from:** `[1020, 708]`
**Why:** Default fallback value for older calibration script

---

### **4. test_calibration.py** (Line 71)
```python
origin_pixel = metadata.get('origin_pixel', [1005, 676])
```
**Changed from:** `[1065, 735]`
**Why:** Default test origin should match current camera position

---

## 🎯 Critical Constants - All Updated!

| Constant | Location | Old Value | New Value | Status |
|----------|----------|-----------|-----------|--------|
| `origin_pixel` | config.yaml (detection) | [1065, 712] | [1005, 676] | ✅ Updated |
| `origin_pixel` | config.yaml (calibration) | [1065, 712] | [1005, 676] | ✅ Updated |
| `origin_pixel` default | calibrate_manual_v2.py | [1020, 708] | [1005, 676] | ✅ Fixed |
| `origin_pixel` default | calibrate_manual.py | [1020, 708] | [1005, 676] | ✅ Fixed |
| `origin_pixel` default | test_calibration.py | [1065, 735] | [1005, 676] | ✅ Fixed |
| `workspace_pixel_bounds` | config.yaml | 774-1316, 492-1018 | 824-1356, 528-1018 | ✅ User adjusted |
| `trigger_zone` | config.yaml | 700-1400, 450-1050 | 760-1460, 486-1086 | ✅ User adjusted |

---

## 🔍 Why Robot Was Going Too Far Right

### **The Problem:**
1. **Calibration data** said origin is at pixel [1065, 712]
2. **Camera moved** to a new position where origin is now at [1005, 676]
3. **Workspace bounds** were still calculated for [1065, 712]
4. **Result:** Every coordinate was offset by 60 pixels right!

### **Example:**
```
Object detected at pixel [1000, 700]
Old calculation (wrong):
  - Transform using homography based on [1065, 712]
  - Robot goes to ~[+70mm, 0mm] (TOO FAR RIGHT!)

New calculation (correct):
  - Transform using adjusted origin [1005, 676]
  - Robot goes to correct position
```

---

## 📐 Workspace Bounds Calculation

### **Original Method (for calibrated origin [1065, 712]):**
```
X: 774 to 1316  (542 pixels)
Y: 492 to 1018  (526 pixels)
```

### **Calculated Offset Correction (for [1005, 676]):**
```
Offset: -60 X, -36 Y
New bounds: 714 to 1256 (X), 456 to 982 (Y)
```

### **User's Manual Adjustment (current):**
```
X: 824 to 1356  (532 pixels) - adjusted +110px right
Y: 528 to 1018  (490 pixels) - adjusted +72px down
```

**Note:** User adjusted bounds beyond the calculated offset, likely based on actual testing/observation of where objects appear in the camera view.

---

## 🧪 Testing After Updates

### **1. Verify Origin Position**
Place a marked object at pixel [1005, 676] in the camera view:
```python
python3 integrated_pick_place.py
```
- Robot should move to [0, 0]
- If offset, fine-tune `origin_pixel` in config.yaml

### **2. Test Workspace Detection**
Place objects at various positions on conveyor:
- Objects should be detected when in adjusted workspace bounds
- Predictions should be accurate (not too far left/right)

### **3. Recalibrate (Recommended!)**
For best accuracy, run a fresh calibration:
```bash
python3 calibrate_manual_v2.py
```
This will:
- Use the new default origin [1005, 676]
- Calculate accurate homography matrix for current camera position
- Generate correct workspace bounds automatically

---

## 🎯 Next Steps

### **Option A: Keep Manual Adjustments (Quick Fix)**
✅ All constants updated to [1005, 676]
✅ Workspace bounds manually adjusted
✅ System should work now

**Pros:** Immediate fix, no recalibration needed
**Cons:** Not perfectly accurate, may need fine-tuning

### **Option B: Recalibrate (Recommended!)**
Run full recalibration with camera in new position:

```bash
python3 calibrate_manual_v2.py
```

**Workflow:**
1. Script will use [1005, 676] as default origin
2. Move robot to 6 positions (0,0), (-50,0), (+50,0), etc.
3. Mark gripper position with tape
4. Click on marked positions in video
5. System calculates accurate homography matrix
6. Workspace bounds calculated automatically

**Pros:** 
- Perfect accuracy for new camera position
- No guessing on workspace bounds
- Validated coordinate transformations

**Cons:** 
- Takes 5-10 minutes to complete
- Need to move robot to calibration positions

---

## 📝 Summary

### **What Changed:**
- Origin pixel: **[1065, 712] → [1005, 676]**
- Camera shifted: **-60 X, -36 Y**
- All hardcoded defaults updated across 4 files
- Workspace bounds manually adjusted by user

### **Why It Matters:**
- Fixes "robot going too far right" issue
- All pixel-to-robot transformations now use correct origin
- Calibration scripts will use correct default values

### **Files Affected:**
1. ✅ `config.yaml` - origin_pixel, target_zone, workspace, trigger_zone
2. ✅ `calibrate_manual_v2.py` - default origin
3. ✅ `calibrate_manual.py` - default origin
4. ✅ `test_calibration.py` - default origin

### **Recommendation:**
**Run fresh calibration** with `calibrate_manual_v2.py` for best results! All default values are now set to [1005, 676], so the calibration will work correctly for your camera's new position.

---

## 🔧 If Issues Persist

### **Problem: Robot still goes to wrong position**
**Solution:** Fine-tune origin_pixel in config.yaml
```yaml
origin_pixel: [1005, 676]  # Try ±10 pixels if needed
```

### **Problem: Objects not detected**
**Solution:** Adjust workspace bounds based on actual camera view
- Place object at different positions
- Note pixel coordinates from console
- Adjust workspace_pixel_bounds to include those coordinates

### **Problem: Lead compensation still off**
**Solution:** Already set to reasonable values, but can tune:
```yaml
robot_movement_time: 1.0      # Adjust based on actual robot speed
arrival_buffer: 1.5           # Adjust if robot arrives too early/late
compensation_factor: 1.0      # Adjust if prediction consistently off
```

---

## 📊 Comparison Table

| Parameter | Old (Calibrated) | New (Manual) | Change |
|-----------|------------------|--------------|--------|
| **Origin X** | 1065 | 1005 | -60 px (left) |
| **Origin Y** | 712 | 676 | -36 px (up) |
| **Workspace X_min** | 774 | 824 | +50 px |
| **Workspace X_max** | 1316 | 1356 | +40 px |
| **Workspace Y_min** | 492 | 528 | +36 px |
| **Workspace Y_max** | 1018 | 1018 | 0 px |
| **Trigger X_min** | 700 | 760 | +60 px |
| **Trigger X_max** | 1400 | 1460 | +60 px |
| **Trigger Y_min** | 450 | 486 | +36 px |
| **Trigger Y_max** | 1050 | 1086 | +36 px |

---

**Update Date:** November 18, 2025
**Reason:** Camera physical movement
**Action:** Manual origin adjustment + constants update
**Status:** ✅ All constants updated to [1005, 676]
**Recommendation:** Recalibrate for optimal accuracy

