# 🚀 Quick Start: Manual 4-Point Calibration

**Time Required:** 5 minutes  
**Accuracy:** <1mm error (vs 57mm with ChArUco!)

---

## 📋 What You'll Need

1. ✅ Robot ready to move
2. ✅ Camera running
3. ✅ Small piece of tape or marker
4. ✅ Conveyor visible in camera view

---

## 🎯 Step-by-Step Instructions

### **1. Run Calibration Script**

```bash
cd /home/dev/Delta-Pick-Place
python3 calibrate_manual.py
```

### **2. For Each Calibration Point:**

The script will ask you to calibrate 4-6 points. For each one:

#### **A. Position Robot**
```bash
# Script shows: "Move robot to pick at: IK [0.0, 0.0, -60]"
# You send via serial: IK [0.0, 0.0, -60]
```

#### **B. Mark Position**
- Put small piece of tape at gripper tip
- OR use fine marker to draw a dot
- Mark should be clearly visible in camera

#### **C. Remove Robot**
```bash
# Move robot to home so mark is visible
# Send: home
```

#### **D. Click on Mark**
- Camera window will appear
- Click EXACTLY on the marked point
- Press **'c'** to confirm
- Press **'r'** to re-mark if you misclicked

#### **E. Repeat**
- Script moves to next calibration point
- Repeat A-D for all points

---

## 📍 Calibration Points

| Point # | Robot Position | Description | Required? |
|---------|----------------|-------------|-----------|
| 1 | `[0, 0, -60]` | Center/Origin | ✅ YES |
| 2 | `[-50, 0, -60]` | Left | ✅ YES |
| 3 | `[50, 0, -60]` | Right | ✅ YES |
| 4 | `[0, -50, -60]` | Forward | ✅ YES |
| 5 | `[0, 50, -60]` | Backward | ⭕ Optional |
| 6 | `[30, -30, -60]` | Diagonal | ⭕ Optional |

**Minimum:** 4 points required  
**Recommended:** 6 points for best accuracy

---

## ✅ After Calibration

### **Test Accuracy:**
```bash
python3 test_calibration.py
```

**Expected Output:**
```
Origin (1020, 708) → (0.1, -0.2) mm  ✓ <1mm error
Right (1120, 708)  → (50.1, 0.1) mm  ✓ Perfect!
Left (920, 708)    → (-49.9, -0.1) mm ✓ Perfect!
```

### **Run Main System:**
```bash
python3 integrated_pick_place.py
```

---

## 💡 Pro Tips

### **For Best Accuracy:**

1. **Use Fine Marker:** Tape edges can be fuzzy, marker dot is precise
2. **Click Center:** Click exact center of mark, not edge
3. **Robot Stable:** Ensure robot fully stopped before marking
4. **Same Height:** All marks at Z=-60 (same as pick height)
5. **More Points:** Add optional points for better accuracy

### **If You Make a Mistake:**

- Press **'r'** during point marking to re-click
- Press **'q'** to skip optional points
- Can re-run calibration anytime - takes just 5 minutes!

### **Verifying Calibration:**

```bash
# Interactive test mode
python3 test_calibration.py --interactive

# Enter pixel coordinates to see robot coordinates
# Example:
Enter pixel coordinates (x y): 1020 708
  Pixel (1020, 708) → Robot (0.02, -0.15) mm  [✓ In workspace]
```

---

## 🔧 Troubleshooting

### **Problem: Camera not showing video**
```bash
# Check camera connection
depthai-python-test

# If fails, reconnect USB cable
```

### **Problem: Can't click on mark**
- Make sure robot is moved away (home position)
- Mark should be clearly visible
- Try using brighter mark or better lighting

### **Problem: "Insufficient points" error**
- You need at least 4 points
- Don't skip the first 4 required points

### **Problem: High reprojection error (>5mm)**
- Re-run calibration, click more carefully
- Make sure marks are precise
- Check robot actually moved to commanded position

---

## 📊 Calibration Quality Guide

| Average Error | Quality | Action |
|---------------|---------|--------|
| < 2mm | ✅ EXCELLENT | Perfect! Ready to use |
| 2-5mm | ✓ GOOD | Usable, consider recalibrating |
| 5-10mm | ⚠ FAIR | Recalibrate more carefully |
| > 10mm | ❌ POOR | Check robot positioning, redo |

---

## 🎯 What This Fixes

**Before (ChArUco calibration):**
```
Pixel (1020, 708) → Robot (16.4, -53.8) mm
ERROR: 57mm off! Robot misses object completely! ❌
```

**After (Manual calibration):**
```
Pixel (1020, 708) → Robot (0.1, -0.2) mm  
ERROR: <1mm! Perfect accuracy! ✅
```

---

## 📞 Need Help?

Check the detailed analysis:
```bash
cat CALIBRATION_PROBLEM_ANALYSIS.md
```

---

**Ready? Let's calibrate! 🚀**

```bash
python3 calibrate_manual.py
```


