# Immediate Pick Mode - User Guide

## 🎯 What's New

The system has been updated with **Immediate Pick Mode** - a simplified approach that:
- ✅ **No prediction delays** - Picks when object enters workspace
- ✅ **4-step sequence** - Simplified from 8 steps to just 4 movements
- ✅ **Lead compensation** - Accounts for object movement during robot travel
- ✅ **Continuous conveyor** - No need to stop the belt

---

## 🔧 Configuration Changes

### Updated `config.yaml`:

#### 1. **Simplified Robot Positions**
```yaml
robot:
  pick_z_height: -50.0         # Fixed Z for all picks
  post_pick_lift: 30.0          # Lift height after gripping
  place_position: [-100.0, 0.0, -50.0]  # Drop location
  home_position: [0.0, 0.0, 0.0]         # Home position
  movement_speed_mm_s: 150.0    # Robot speed
```

**Removed:**
- `approach_height` (no longer needed)
- `lift_height` (replaced by `post_pick_lift`)
- `skip_approach` (not applicable)

#### 2. **New Immediate Pick Settings**
```yaml
immediate_pick:
  enabled: true
  workspace_entry_x: 1100       # Pixel X where to trigger
  workspace_center_x: 1020      # Center of workspace
  workspace_tolerance: 50       # Tolerance in pixels
  
  robot_movement_time: 3.0      # Robot travel time (seconds)
  
  # IMPORTANT: Measure your conveyor speed!
  conveyor_speed_mm_per_sec: 50.0  # ADJUST THIS!
  
  compensation_factor: 1.0      # Fine-tune (0.8-1.2)
  use_lead_compensation: true   # Enable lead calculation
  
  position_smoothing_frames: 3  # Smooth detection
  min_detection_confidence: 0.25
```

#### 3. **Simplified Timing**
```yaml
timing:
  long_movement_delay: 3.0      # For home→pick, pick→place
  short_movement_delay: 0.5     # For vertical lifts
  gripper_delay: 0.1
  settling_time: 0.1
```

---

## 📐 The 4-Step Sequence

### Old System (8 steps):
```
Home → Approach → Pick → Lift → Place Approach → Place → Place Lift → Home
```

### New System (4 steps):
```
Home → Pick → Lift (with object) → Place → Home
```

**Detailed Flow:**

1. **PICK** - Robot moves directly to object location (dynamic from detection + lead compensation)
   - Position: `[detected_x + lead, detected_y, -50]`
   - Action: Grip object

2. **LIFT** - Raise straight up while holding object
   - Position: `[same_x, same_y, -50 + 30]`
   - Action: None (just lift for clearance)

3. **PLACE** - Move to drop location
   - Position: `[-100, 0, -50]` (from config)
   - Action: Release object

4. **HOME** - Return to start
   - Position: `[0, 0, 0]`
   - Action: None

---

## 🎮 How It Works

### Lead Compensation Formula:
```python
# Object will move during robot travel time
lead_distance = conveyor_speed_mm/s × robot_movement_time_s × compensation_factor

# Example:
# If conveyor = 50 mm/s, robot takes 3.0s, factor = 1.0
# Lead = 50 × 3.0 × 1.0 = 150mm ahead

# Convert to pixels and add to detection position
pick_target = detected_position + lead_in_pixels
```

### Workspace Trigger:
```python
# Object enters workspace when X coordinate crosses threshold
if workspace_center - tolerance ≤ object_x ≤ workspace_entry:
    trigger_pick()
```

---

## 🚀 Usage

### 1. Basic Run:
```bash
cd /home/dev/Delta-Pick-Place
python3 integrated_pick_place.py
```

### 2. Custom Config:
```bash
python3 integrated_pick_place.py --config my_config.yaml
```

### 3. Headless Mode (no display):
```bash
python3 integrated_pick_place.py --no-display
```

### 4. Keyboard Controls:
- **q** - Quit
- **p** - Pause/Resume

---

## 📊 Calibration Steps

### Step 1: Measure Conveyor Speed

**Method:**
1. Place object on conveyor
2. Mark 100mm distance on belt
3. Time how long it takes to cross
4. Calculate: `speed = 100mm / time_seconds`

**Example:**
- If takes 2 seconds → `50 mm/s`
- If takes 1.5 seconds → `66.7 mm/s`

**Update config:**
```yaml
immediate_pick:
  conveyor_speed_mm_per_sec: 50.0  # Your measured value
```

### Step 2: Verify Robot Movement Time

**Method:**
1. Send command: `IK [0, 0, 0]` (home)
2. Then send: `IK [0, 0, -50]` (pick height)
3. Time with stopwatch
4. Should be ~3.0 seconds

**If different, update config:**
```yaml
immediate_pick:
  robot_movement_time: 2.8  # Your measured value
```

### Step 3: Test and Tune

**Run the system and observe:**

**If robot arrives late (misses object):**
- Increase `compensation_factor` to 1.1 or 1.2
- OR decrease `robot_movement_time` slightly

**If robot arrives early (waits for object):**
- Decrease `compensation_factor` to 0.9 or 0.8
- OR increase `robot_movement_time` slightly

**Fine-tuning:**
```yaml
immediate_pick:
  compensation_factor: 1.05  # Small adjustments (0.05 increments)
```

---

## 🔍 Console Output

You'll see detailed logging:

```
============================================================
🎯 OBJECT IN WORKSPACE - TRIGGERING PICK!
============================================================
Frame: 245
Detection: (1085, 720)
  Lead compensation: 150.0mm = 187.5px
  Original pixel: (1085, 720)
  Compensated pixel: (1273, 720)
Robot pick position: [12.3, -5.8, -50.0]

============================================================
EXECUTING PICK-PLACE (4 STEPS)
============================================================

[1/4] Moving to PICK position: [12.3, -5.8, -50.0]
  → IK [12.30,-5.80,-50.00]
  ✓ Gripping object...
  → grip

[2/4] Lifting to safe height: [12.3, -5.8, -20.0]
  → IK [12.30,-5.80,-20.00]

[3/4] Moving to PLACE position: [-100.0, 0.0, -50.0]
  → IK [-100.00,0.00,-50.00]
  ✓ Releasing object...
  → release

[4/4] Returning to HOME: [0.0, 0.0, 0.0]
  → IK [0.00,0.00,0.00]

============================================================
✓ PICK-PLACE COMPLETE!
============================================================
```

---

## ⚙️ Workspace Configuration

### Adjust Trigger Zone:

**Current default:**
```yaml
immediate_pick:
  workspace_entry_x: 1100   # Left edge of workspace
  workspace_center_x: 1020  # Center (from calibration)
  workspace_tolerance: 50   # ±50 pixels
```

**This creates a trigger zone from pixel X = 970 to 1100**

**To change trigger point:**
- Move it earlier (larger X): `workspace_entry_x: 1200`
- Move it later (smaller X): `workspace_entry_x: 1000`

**Visual in display window:**
- Pink vertical line shows `workspace_entry_x`
- Objects trigger pick when passing this line

---

## 🎯 Expected Performance

### Timing:
| Operation | Time |
|-----------|------|
| Detection to trigger | <0.1s |
| Robot movement | 3.0s |
| Grip/Release | 0.1s each |
| **Total cycle** | **~8-9 seconds** |

### Accuracy:
- **With calibration + tuning**: ±5mm
- **Success rate**: 90-95% (after tuning)

---

## 🐛 Troubleshooting

### Object Detection Issues:
```
✗ No detections
→ Check camera connection
→ Verify YOLO model path
→ Lower confidence threshold in config
```

### Robot Misses Object:
```
✗ Robot arrives late
→ Increase compensation_factor
→ Decrease robot_movement_time
→ Verify conveyor speed measurement

✗ Robot arrives early
→ Decrease compensation_factor
→ Increase robot_movement_time
```

### Position Accuracy:
```
✗ Picks off-center
→ Re-run calibration
→ Check workspace limits
→ Verify homography matrix
```

### System Errors:
```
✗ Camera initialization failed
→ Check USB connection
→ Verify OAK-D Lite is powered

✗ Serial connection failed
→ Check port in config (/dev/ttyUSB0)
→ Verify robot is powered
→ Check USB cable
```

---

## 📈 Performance Tuning

### For Faster Cycles:
```yaml
robot:
  post_pick_lift: 20.0        # Reduce lift (was 30)

timing:
  long_movement_delay: 2.8    # Slightly reduce (was 3.0)
  settling_time: 0.05         # Minimize (was 0.1)
```

### For Higher Accuracy:
```yaml
immediate_pick:
  position_smoothing_frames: 5  # More smoothing (was 3)

timing:
  settling_time: 0.2            # More settling (was 0.1)
```

---

## 📝 Key Differences from Old System

| Feature | Old (Flying Pick) | New (Immediate) |
|---------|------------------|-----------------|
| **Trigger Logic** | Predict arrival 3s early | When enters workspace |
| **Tracking Frames** | 8 frames for velocity | 3 frames for smoothing |
| **Lead Calculation** | Complex velocity-based | Simple speed × time |
| **Position Commands** | 8 IK commands | 4 IK commands |
| **Tuning Parameters** | 5+ parameters | 2 main parameters |
| **Setup Complexity** | High | Medium |
| **Code Complexity** | Complex | Simple |

---

## ✅ Checklist Before Running

- [ ] Conveyor speed measured and updated in config
- [ ] Robot movement time verified (~3.0s)
- [ ] Calibration file exists and loaded
- [ ] YOLO model path correct
- [ ] Serial port correct in config
- [ ] Workspace trigger zone configured
- [ ] Place position set correctly
- [ ] Camera connected (OAK-D Lite)
- [ ] Robot powered and homed

---

## 🎓 Understanding Lead Compensation

**The Problem:**
- Robot takes 3 seconds to move
- Object keeps moving on conveyor
- If we pick at detected position, object will be gone!

**The Solution:**
- Calculate how far object moves in 3 seconds
- Pick at position AHEAD of current detection
- Robot and object arrive at same time

**Visual:**
```
Time 0s:  [Object●]--------→ [Robot at Home]
          Detected here
          
Time 3s:  [  ]--[Object●]--→ [Robot arrives HERE]
                Pick here!
```

**That's why we add lead distance!**

---

## 📞 Support

For issues or questions:
1. Check troubleshooting section above
2. Verify all calibration values
3. Review console output for errors
4. Test with single object first

---

**Good luck with your pick-and-place system! 🚀**


