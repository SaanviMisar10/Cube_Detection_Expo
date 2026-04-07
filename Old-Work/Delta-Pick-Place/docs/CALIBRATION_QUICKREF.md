# 🎯 Manual Calibration Quick Reference

## ⚡ Quick Start (5 Minutes)

```bash
python3 calibrate_manual.py
```

---

## 📋 Workflow Checklist

### **Point 1: Origin (0, 0)**
- [ ] Send: `IK [0, 0, -60]`
- [ ] Mark gripper position with tape/pen
- [ ] Send: `home` (remove robot from view)
- [ ] Click marked point in camera window
- [ ] Press `c` to confirm

### **Point 2: Left (-50, 0)**
- [ ] Send: `IK [-50, 0, -60]`
- [ ] Mark gripper position
- [ ] Send: `home`
- [ ] Click marked point
- [ ] Press `c` to confirm

### **Point 3: Right (50, 0)**
- [ ] Send: `IK [50, 0, -60]`
- [ ] Mark gripper position
- [ ] Send: `home`
- [ ] Click marked point
- [ ] Press `c` to confirm

### **Point 4: Forward (0, -50)**
- [ ] Send: `IK [0, -50, -60]`
- [ ] Mark gripper position
- [ ] Send: `home`
- [ ] Click marked point
- [ ] Press `c` to confirm

### **[Optional] Point 5: Backward (0, 50)**
- [ ] Send: `IK [0, 50, -60]`
- [ ] Mark, home, click, confirm

### **[Optional] Point 6: Diagonal (30, -30)**
- [ ] Send: `IK [30, -30, -60]`
- [ ] Mark, home, click, confirm

---

## 🎮 Controls During Marking

| Key | Action |
|-----|--------|
| **Left Click** | Mark calibration point |
| **c** | Confirm marked point |
| **r** | Reset (re-mark point) |
| **q** | Skip optional point |

---

## ✅ After Calibration

### **1. Verify Accuracy**
```bash
python3 test_calibration.py
```

**Look for:**
```
Origin (1020, 708) → (0.0, 0.0) ± 1mm  ✓
```

### **2. Check Calibration File**
```bash
cat calibration.yaml
```

**Look for:**
- `homography_matrix` with small translation values
- `method: manual_4_point`
- `num_points: 4` (or more)

### **3. Test With Main System**
```bash
python3 integrated_pick_place.py
```

**Observe:**
- Does robot move toward detected objects?
- Does it pick accurately?

---

## 💡 Pro Tips

### **Marking:**
- ✅ Use fine-tip marker for precision
- ✅ Mark exact center of gripper tip
- ✅ Ensure mark is clearly visible
- ❌ Don't use tape edges (fuzzy boundaries)

### **Clicking:**
- ✅ Click exact center of mark
- ✅ Zoom in if mark is small
- ✅ Take your time (accuracy > speed)
- ❌ Don't rush

### **Robot Positioning:**
- ✅ Wait for robot to fully stop
- ✅ Verify position before marking
- ✅ Check all axes (X, Y, Z)
- ❌ Don't mark if robot is moving

### **Camera:**
- ✅ Ensure good lighting
- ✅ Clean camera lens
- ✅ Keep camera stable (don't move during calibration)
- ❌ Don't adjust camera position between points

---

## 🔧 Troubleshooting

### **"Camera not found"**
```bash
# Test camera
depthai-python-test

# Reconnect if needed
# Unplug USB, wait 5s, plug back in
```

### **"Can't see mark in camera"**
- Move robot to home position
- Check lighting
- Make mark bigger/darker
- Ensure camera can see conveyor area

### **"Robot didn't move to position"**
- Verify serial connection
- Check IK command syntax
- Ensure robot is powered on
- Test with simple command: `home`

### **"High reprojection error (>5mm)"**
- Re-run calibration
- Click more carefully on mark centers
- Add optional 5th and 6th points
- Verify robot actually moved to commanded positions

### **"Marks are getting erased"**
- Use permanent marker instead of dry-erase
- Use small pieces of tape with dot in center
- Take photo of each mark for reference

---

## 📊 Expected Results

### **Reprojection Error:**
- ✅ **<2mm:** Excellent (ready to use)
- ✅ **2-5mm:** Good (usable)
- ⚠️ **5-10mm:** Fair (consider recalibrating)
- ❌ **>10mm:** Poor (must recalibrate)

### **Origin Accuracy:**
```bash
# Before (ChArUco):
Origin (1020, 708) → (16.4, -53.8) mm
Error: 57mm ❌

# After (Manual):
Origin (1020, 708) → (0.1, -0.2) mm
Error: <1mm ✓
```

---

## 🎯 Success Checklist

After calibration, you should have:

- [x] `calibration.yaml` file created
- [x] Homography matrix with small translations (<5mm)
- [x] Test shows origin error <1mm
- [x] Robot moves toward detected objects
- [x] Picking accuracy improved dramatically

---

## 📞 Quick Commands Reference

```bash
# Run calibration
python3 calibrate_manual.py

# Test calibration
python3 test_calibration.py

# Interactive test
python3 test_calibration.py --interactive

# View calibration file
cat calibration.yaml

# Run main system
python3 integrated_pick_place.py
```

---

## 🚨 Important Notes

1. **Don't move camera** during or after calibration
2. **Keep lighting consistent** (calibration sensitive to lighting changes)
3. **Same Z height** for all calibration points (-60mm)
4. **At least 4 points** required (6 recommended)
5. **Recalibrate** if you move camera or change setup

---

## ⏱️ Timeline

| Step | Time | Total |
|------|------|-------|
| Start script | 5s | 5s |
| Point 1 (Origin) | 45s | 50s |
| Point 2 (Left) | 45s | 1m 35s |
| Point 3 (Right) | 45s | 2m 20s |
| Point 4 (Forward) | 45s | 3m 5s |
| Point 5 (Optional) | 45s | 3m 50s |
| Point 6 (Optional) | 45s | 4m 35s |
| Calculation | 5s | 4m 40s |
| Verification | 20s | **5 minutes** |

---

**Ready to calibrate? You've got this! 🚀**

```bash
python3 calibrate_manual.py
```



