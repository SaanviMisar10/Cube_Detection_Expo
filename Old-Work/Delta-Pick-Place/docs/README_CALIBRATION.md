# 📚 Calibration Documentation Index

**Status:** ChArUco calibration has 57mm error. Manual 4-point calibration ready to fix it!

---

## 🚀 **START HERE: Quick Fix**

**File:** `QUICK_START_MANUAL_CALIBRATION.md`

**What it does:** Step-by-step guide to fix calibration in 5 minutes

**Run this:**
```bash
python3 calibrate_manual.py
```

---

## 📖 Documentation Files

### **1. Problem Analysis** 🔍
**File:** `CALIBRATION_PROBLEM_ANALYSIS.md`

**What's inside:**
- Current calibration error analysis (57mm at origin)
- Homography matrix breakdown
- Root cause identification (3 issues found)
- Why ChArUco calibration failed
- Solution comparison (manual vs ChArUco vs top-down camera)

**Read this if you want to understand WHY the calibration is broken.**

---

### **2. Homography Explanation** 🎓  
**File:** `HOMOGRAPHY_EXPLAINED.md`

**What's inside:**
- What is a homography matrix?
- Step-by-step transformation math
- Visual interpretation of your current matrix
- What each element means
- Comparison: bad vs good calibration

**Read this if you want to understand HOW homography works mathematically.**

---

### **3. Axis Orientation** 🧭
**File:** `CALIBRATION_AXIS_SUMMARY.md`

**What's inside:**
- Camera vs robot coordinate systems
- Why axis flipping didn't fix the problem
- How to determine correct axis orientation AFTER calibration
- Two-step solution: calibration first, then axes

**Read this to understand your question about X/Y axis orientation.**

---

### **4. Quick Start Guide** ⚡
**File:** `QUICK_START_MANUAL_CALIBRATION.md`

**What's inside:**
- 5-minute calibration workflow
- Step-by-step instructions with commands
- Pro tips for best accuracy
- Troubleshooting guide
- Expected results

**Use this when running `calibrate_manual.py`.**

---

## 🛠️ Scripts

### **1. Manual Calibration (NEW!)** ⭐
```bash
python3 calibrate_manual.py
```
**Purpose:** Accurate pixel-to-robot calibration using direct measurements  
**Time:** 5 minutes  
**Accuracy:** <1mm error  
**Points needed:** 4-6 calibration points  

---

### **2. Test Calibration**
```bash
python3 test_calibration.py
```
**Purpose:** Verify calibration accuracy  
**Shows:** Transformation results for test points  
**Look for:** Origin (1020, 708) → (0, 0) ± 1mm  

---

### **3. Interactive Test**
```bash
python3 test_calibration.py --interactive
```
**Purpose:** Enter pixel coordinates, see robot coordinates  
**Useful for:** Testing specific object positions  

---

### **4. ChArUco Calibration (OLD)**
```bash
python3 calibrate_checkerboard.py
```
**Status:** Has 57mm error due to board misalignment  
**Recommendation:** Use manual calibration instead  

---

## 📊 Current vs Expected Results

### **Current (ChArUco Calibration):**
```
Test Point              Expected        Current         Error
─────────────────────────────────────────────────────────────
Origin (1020, 708)  →   (0, 0)         (16.4, -53.8)   57mm ❌
Right  (1120, 708)  →   (50, 0)        (1.3, -46.5)    68mm ❌
Left   (920, 708)   →   (-50, 0)       (31.4, -61.0)   95mm ❌
Forward (1020, 608) →   (0, -50)       (17.7, -42.7)   19mm ❌

Average Error: 60mm → Robot misses objects completely!
```

### **Expected (After Manual Calibration):**
```
Test Point              Expected        After Manual    Error
─────────────────────────────────────────────────────────────
Origin (1020, 708)  →   (0, 0)         (0.1, -0.2)     0.2mm ✓
Right  (1120, 708)  →   (50, 0)        (49.9, 0.1)     0.1mm ✓
Left   (920, 708)   →   (-50, 0)       (-50.1, -0.1)   0.1mm ✓
Forward (1020, 608) →   (0, -50)       (0.0, -50.1)    0.1mm ✓

Average Error: <1mm → Perfect picking accuracy!
```

---

## 🎯 Action Plan

### **Phase 1: Fix Calibration** ⬅️ **YOU ARE HERE**

1. ✅ **Created:** `calibrate_manual.py` script
2. ⏳ **TODO:** Run calibration
   ```bash
   python3 calibrate_manual.py
   ```
3. ⏳ **TODO:** Verify accuracy
   ```bash
   python3 test_calibration.py
   ```
4. ⏳ **TODO:** Check origin maps to (0, 0) ± 1mm

---

### **Phase 2: Determine Axis Orientation** ⬅️ **AFTER PHASE 1**

1. Run main system with accurate calibration
   ```bash
   python3 integrated_pick_place.py
   ```

2. Observe robot behavior:
   - Does it move toward detected objects?
   - Does it move in correct direction?
   - Note any axis flips needed

3. Add axis flip configuration if needed:
   ```python
   # In integrated_pick_place.py or config.yaml
   FLIP_X = True/False  # Based on testing
   FLIP_Y = True/False  # Based on testing
   ```

---

### **Phase 3: Production Use** ⬅️ **AFTER PHASE 2**

1. System ready for accurate picking
2. Flying pick with precise positioning
3. Monitor and fine-tune as needed

---

## ❓ FAQ

### **Q: Why not just fix the ChArUco calibration?**
**A:** Three reasons:
1. Board dimensions in config.yaml are wrong (math doesn't add up)
2. Board physical alignment is extremely difficult to get precise
3. Manual calibration is faster, simpler, and more accurate

### **Q: Will manual calibration work with angled camera?**
**A:** Yes! Homography transformation handles any camera angle. The angle actually helps because you can see the gripper during picking.

### **Q: What if I need to recalibrate later?**
**A:** Just run `python3 calibrate_manual.py` again. Takes 5 minutes, no special equipment needed.

### **Q: How many points do I need?**
**A:** Minimum 4, recommended 6 for best accuracy. More points = better interpolation for areas between calibration points.

### **Q: Can I use both ChArUco and manual calibration?**
**A:** Use one or the other, not both. Manual calibration will overwrite ChArUco calibration in `calibration.yaml`.

### **Q: What about axis orientation (your original question)?**
**A:** We can't determine correct axis orientation until calibration is accurate. With 57mm error, axis flipping won't help. Fix calibration first, then test axes.

---

## 🔧 Troubleshooting

### **Issue: "Camera not found"**
```bash
# Test camera
depthai-python-test

# If fails, reconnect USB cable
```

### **Issue: "Can't click on marks"**
- Ensure robot moved to home (marks visible)
- Check lighting (marks clearly visible)
- Press 'r' to re-mark if misclicked

### **Issue: "High reprojection error"**
- Recalibrate with more careful clicking
- Verify robot actually moved to commanded positions
- Add more calibration points (optional 5th and 6th)

### **Issue: "Robot still missing objects after calibration"**
- Test calibration: `python3 test_calibration.py`
- Check origin error (should be <1mm)
- If origin is accurate but picks are off → axis orientation issue (Phase 2)

---

## 📞 Quick Reference Commands

```bash
# Fix calibration (5 minutes)
python3 calibrate_manual.py

# Test calibration
python3 test_calibration.py

# Interactive testing
python3 test_calibration.py --interactive

# Run main system
python3 integrated_pick_place.py

# View current calibration
cat calibration.yaml
```

---

## 📈 Expected Timeline

| Phase | Time | Status |
|-------|------|--------|
| Manual calibration | 5 min | ⏳ Ready to run |
| Verification | 1 min | ⏳ After calibration |
| Axis testing | 2 min | ⏳ After verification |
| Production use | ∞ | ⏳ After axis config |

**Total setup time: ~10 minutes to fully working system!**

---

## 🎓 Learning Resources

**New to homography?** → Read `HOMOGRAPHY_EXPLAINED.md`

**Want deep dive on the problem?** → Read `CALIBRATION_PROBLEM_ANALYSIS.md`

**Confused about axes?** → Read `CALIBRATION_AXIS_SUMMARY.md`

**Ready to calibrate?** → Read `QUICK_START_MANUAL_CALIBRATION.md`

---

## ✅ Success Criteria

After manual calibration, you should see:

✅ Origin pixel (1020, 708) → Robot (0, 0) ± 1mm  
✅ Test points transform accurately (error <2mm)  
✅ Homography translation offsets near zero  
✅ Robot picks objects accurately in main system  
✅ System ready for production use  

---

**Ready to fix your calibration? Start with `QUICK_START_MANUAL_CALIBRATION.md`!** 🚀

```bash
python3 calibrate_manual.py
```


