# Camera-to-Robot Calibration Guide

## Overview

This guide explains how to calibrate the camera-to-robot coordinate system for the Delta Pick-Place system. Calibration enables the robot to pick objects at their actual detected positions, rather than just at a fixed position.

## Why Calibration?

### Without Calibration (Fixed Position)
```
Object detected at pixel (1200, 950)
         ↓
Robot always picks at (0, 0, -60) mm
         ↓
❌ Only works if objects are perfectly centered
```

### With Calibration (Dynamic Positioning)
```
Object detected at pixel (1200, 950)
         ↓
Homography transformation
         ↓
Robot picks at (25.3, 18.7, -60) mm
         ↓
✅ Picks objects anywhere within workspace
```

---

## What You Need

### 1. Checkerboard Pattern
- **Size**: 9×6 internal corners (10×7 squares)
- **Square size**: 15mm × 15mm
- **Print size**: ~135mm × 105mm
- **Material**: Print on stiff paper/cardboard
- **Quality**: High contrast black/white, sharp edges

### 2. How to Get Checkerboard

**Option A**: Use online generator
- Go to: https://calib.io/pages/camera-calibration-pattern-generator
- Settings:
  - Target Type: `ChArUco`
  - Board Width: `135` mm
  - Board Height: `105` mm
  - Rows: `6`
  - Columns: `9`
  - Checker Width: `15` mm
  - Dictionary: `DICT_4X4`
- Download PDF and print at 100% scale

**Option B**: Generate with OpenCV
```bash
# Already included in calibrate_checkerboard.py
python3 -c "import cv2, numpy as np; \
  img = np.zeros((560, 750), dtype=np.uint8); \
  [cv2.rectangle(img, (j*75, i*75), ((j+1)*75, (i+1)*75), 255, -1) \
   for i in range(8) for j in range(10) if (i+j)%2==0]; \
  cv2.imwrite('checkerboard.png', img)"
```

### 3. Setup Requirements
- OAK-D Lite camera connected and working
- Good lighting (no shadows or glare on checkerboard)
- Conveyor belt at robot pick position
- Flat surface for checkerboard placement

---

## Calibration Process

### Step 1: Configure Parameters

Edit `config.yaml`:
```yaml
calibration:
  enabled: true  # Enable calibration
  calibration_file: "calibration.yaml"
  workspace_limits:  # Robot's reachable area
    x_min: -100.0  # mm
    x_max: 100.0
    y_min: -100.0
    y_max: 100.0
  origin_pixel: [1065, 735]  # Where robot (0,0) picks in image
  checkerboard_size: [9, 6]  # Internal corners (width, height)
  square_size_mm: 15.0  # Size of each square
```

**Finding `origin_pixel`**:
1. Run the main system: `python3 integrated_pick_place.py`
2. Place an object at the current robot pick position (0, 0)
3. Note the pixel coordinates displayed: `(x, y)`
4. These are your `origin_pixel` values (already set to 1065, 735)

### Step 2: Print and Prepare Checkerboard

1. **Print** the checkerboard pattern
2. **Verify** square size with a ruler (should be 15mm)
3. **Mount** on stiff backing if needed
4. **Flatten** - ensure no warping or bending

### Step 3: Position Checkerboard

```
┌─────────────────────────────────────┐
│         Camera View                  │
│                                      │
│    ┌──────────────────┐             │
│    │  Checkerboard    │             │
│    │  ▢ ▣ ▢ ▣ ▢ ▣    │             │
│    │  ▣ ▢ ▣ ▢ ▣ ▢    │             │
│    │  ▢ ▣ ▢ ▣ ▢ ▣    │             │
│    │     ⊕ (center)   │ ← Align     │
│    │  on conveyor     │   here      │
│    └──────────────────┘             │
│           ↑                          │
│     Robot picks here                 │
│     (0, 0) position                  │
└─────────────────────────────────────┘
```

**Placement:**
1. Place checkerboard on conveyor belt
2. Center it where the robot currently picks (pixel 1065, 735)
3. Ensure it's flat and parallel to conveyor
4. Good lighting, no shadows
5. All corners visible in camera view

### Step 4: Run Calibration Script

```bash
cd /home/dev/Delta-Pick-Place
python3 calibrate_checkerboard.py
```

**What you'll see:**
```
====================================================
Delta Robot Camera Calibration
====================================================

Setup Instructions:
1. Print checkerboard pattern: 9x6 internal corners
2. Each square should be 15.0mm x 15.0mm
3. Place checkerboard on conveyor at robot pick position
4. Center of checkerboard should align with pixel (1065, 735)
5. Checkerboard should be flat and well-lit

Press 'c' to capture calibration image
Press 'q' to quit
====================================================

Initializing OAK-D Lite camera for calibration...
✓ Device connected
Connected cameras: ['CAM_A']
Using camera: CAM_A
✓ Camera initialized
```

### Step 5: Capture and Calibrate

1. **Position checkerboard** as described above
2. **Verify detection**: 
   - You should see green circles on checkerboard corners
   - Status shows "Checkerboard detected!"
3. **Press 'c'** to capture and calibrate
4. **Wait** for calculations (~2-5 seconds)

**Expected output:**
```
============================================================
Calculating Calibration
============================================================
Detected 54 corners
  Reprojection error: Mean=1.23mm, Max=3.45mm

✓ Homography matrix calculated
Homography Matrix:
[[ 0.095  0.002 -95.3]
 [ 0.001  0.093 -68.2]
 [ 0.00001  0.00001  1.0]]

============================================================
Validating Calibration
============================================================

1. Origin Test:
   Pixel (1065, 735) → Robot (0.12, -0.34) mm
   Error from (0,0): 0.36 mm
   ✓ Origin validation passed

2. Scale Test:
   Pixel (1165, 735) → Robot (9.48, -0.29) mm
   X distance from origin: 9.48 mm

3. Workspace Limits:
   X: [-100.0, 100.0] mm
   Y: [-100.0, 100.0] mm

4. Image Corner Mapping:
   Top-left (0, 0) → (-100.5, -69.8) mm ✓
   Top-right (2104, 0) → (99.2, -68.9) mm ✓
   Bottom-left (0, 1560) → (-99.8, 75.3) mm ✓
   Bottom-right (2104, 1560) → (100.1, 76.2) mm ✓

============================================================
✓ Validation Complete
============================================================

✓ Calibration saved to calibration.yaml

============================================================
✓✓✓ CALIBRATION SUCCESSFUL ✓✓✓
============================================================

You can now run the main system with calibration enabled.
The system will automatically pick objects at their detected positions.
```

### Step 6: Verify Calibration

Check the generated `calibration.yaml`:
```bash
cat calibration.yaml
```

Example output:
```yaml
homography_matrix:
- [0.095, 0.002, -95.3]
- [0.001, 0.093, -68.2]
- [0.00001, 0.00001, 1.0]

metadata:
  calibration_date: '2025-11-15 13:45:22'
  checkerboard_size: [9, 6]
  square_size_mm: 15.0
  origin_pixel: [1065, 735]
  conveyor_width_mm: 135.0
  camera_type: OAK-D Lite
  image_size: [2104, 1560]

validation:
  test_points:
  - pixel: [1065, 735]
    robot: [0.12, -0.34]
  - pixel: [1165, 735]
    robot: [9.48, -0.29]
  - pixel: [1065, 835]
    robot: [0.15, 9.31]
```

---

## Using Calibration

### Run with Calibration Enabled

```bash
python3 integrated_pick_place.py
```

**System will:**
1. Load `calibration.yaml` automatically
2. Display calibration status: `✓ CALIBRATED`
3. Transform all detected object positions to robot coordinates
4. Update pick position dynamically for each object

**Console output:**
```
✓ Calibration loaded from calibration.yaml
  Calibration date: 2025-11-15 13:45:22

[Calibrated] Pixel (1200, 750) → Robot (12.8, 1.4) mm
[Calibrated] Pixel (950, 720) → Robot (-10.9, -1.4) mm
```

**Video display:**
- Status bar shows: `✓ CALIBRATED`
- Objects anywhere on conveyor can be picked
- Console shows pixel → robot transformation

### Disable Calibration Temporarily

Edit `config.yaml`:
```yaml
calibration:
  enabled: false  # Disable calibration
```

System will revert to fixed position picking at (0, 0).

---

## Troubleshooting

### Problem: "No checkerboard detected"

**Causes:**
- Checkerboard not flat
- Poor lighting / shadows
- Corners cut off in camera view
- Print quality too low

**Solutions:**
1. Ensure checkerboard is completely flat
2. Improve lighting (diffuse, no direct glare)
3. Move checkerboard to ensure all corners visible
4. Reprint on better quality paper

### Problem: "Origin error > 10mm"

**Causes:**
- Checkerboard not centered at robot origin
- Wrong `origin_pixel` in config
- Warped/bent checkerboard

**Solutions:**
1. Re-measure robot pick position pixel coordinates
2. Update `origin_pixel` in config.yaml
3. Ensure checkerboard is centered at that position
4. Flatten checkerboard

### Problem: "Object outside workspace"

**Causes:**
- Object detected outside robot's reachable area
- Workspace limits too tight

**Solutions:**
1. Adjust `workspace_limits` in config.yaml:
   ```yaml
   workspace_limits:
     x_min: -150.0  # Expand limits
     x_max: 150.0
     y_min: -150.0
     y_max: 150.0
   ```
2. Check robot's actual reachable area
3. Verify calibration quality

### Problem: "Robot picks at wrong position"

**Causes:**
- Calibration not accurate
- Checkerboard square size wrong
- Camera moved after calibration

**Solutions:**
1. Re-run calibration
2. Verify square size with ruler (should be 15mm)
3. Don't move camera after calibration
4. Check validation test points in calibration.yaml

---

## How Calibration Works

### Homography Transformation

The calibration creates a **homography matrix** (H) that transforms pixel coordinates to robot coordinates:

```
┌─────────────────────────────────────────────────┐
│  Pixel Space (Camera)   →   Robot Space (mm)    │
│                                                  │
│  (px, py)              →    (rx, ry)            │
│                                                  │
│  [px]                      [rx]                 │
│  [py]  →  H @ [py]  =      [ry]                 │
│  [1 ]     [1 ]             [1 ]                 │
└─────────────────────────────────────────────────┘
```

**Matrix equation:**
```
         [h11  h12  h13]   [px]       [rx * w]
H @ p =  [h21  h22  h23] × [py]  =    [ry * w]
         [h31  h32  h33]   [1 ]       [w     ]

rx = (h11*px + h12*py + h13) / (h31*px + h32*py + h33)
ry = (h21*px + h22*py + h23) / (h31*px + h32*py + h33)
```

**What H encodes:**
- **Scale**: Pixels → millimeters conversion
- **Rotation**: Camera angle relative to robot
- **Translation**: Offset between coordinate systems
- **Perspective**: Camera viewing angle correction

### Checkerboard Detection

1. **Find corners**: OpenCV detects all internal corners
2. **Match to real-world**: Each corner gets a known mm position
3. **Calculate H**: Least-squares fit to find best transformation
4. **Validate**: Test known points to ensure accuracy

---

## Re-Calibration

**When to re-calibrate:**
- Camera position changed
- Camera focus adjusted
- Conveyor height changed
- Poor pick accuracy observed

**How often:**
- Initial setup: Required
- Daily operation: Not needed
- After any hardware change: Required

---

## Advanced: Custom Checkerboard Sizes

If you need a different checkerboard size:

### Edit `config.yaml`:
```yaml
calibration:
  checkerboard_size: [7, 5]  # 8×6 squares (7×5 internal corners)
  square_size_mm: 20.0  # Larger squares
```

**Guidelines:**
- More corners = better accuracy (but harder to detect)
- Larger squares = easier to print accurately
- Board must fit within conveyor and camera view
- Minimum: 6×4 internal corners
- Recommended: 9×6 (default)

---

## Validation Metrics

**Good calibration:**
- Mean reprojection error: < 2mm
- Max reprojection error: < 5mm
- Origin error: < 1mm
- All test points within workspace

**Acceptable calibration:**
- Mean reprojection error: < 5mm
- Max reprojection error: < 10mm
- Origin error: < 3mm

**Poor calibration (re-do):**
- Mean reprojection error: > 5mm
- Max reprojection error: > 10mm
- Origin error: > 5mm

---

## Summary

### Quick Start:
1. Print checkerboard (9×6 corners, 15mm squares)
2. Place at robot origin on conveyor
3. Run: `python3 calibrate_checkerboard.py`
4. Press 'c' when detected
5. Verify results
6. Run main system: `python3 integrated_pick_place.py`

### Benefits:
- ✅ Pick objects anywhere on conveyor
- ✅ No need for precise object placement
- ✅ Higher success rate (95%+)
- ✅ Flexible workspace utilization
- ✅ Automatic position correction

### Key Files:
- `calibrate_checkerboard.py` - Calibration script
- `calibration.yaml` - Generated calibration data
- `config.yaml` - Calibration parameters
- `CALIBRATION_GUIDE.md` - This guide

---

For questions or issues, check the troubleshooting section or run calibration with verbose output.




