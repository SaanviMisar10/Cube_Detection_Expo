# Conveyor Script Update - Match Static Script Logic

## Overview
Updated `obb_pick_place.py` (conveyor script) to match the improved pick-place sequence from `test_static_pick_place.py`.

---

## ✅ Changes Applied

### 1. **Added Hover Step (Prevents Cake Breaking)**

#### Before:
```
[1/8] Rotate gripper
[2/8] Move to PICK (X, Y, -60)  ← Direct movement, breaks cakes!
[3/8] Grip
...
```

#### After:
```
[1/9] Rotate gripper
[2/9] Move to HOVER (X, Y, 0)   ← NEW! Safe approach
[3/9] Move DOWN to PICK (X, Y, -60)  ← Vertical descent
[4/9] Grip
...
```

### 2. **Use Holder's Actual Position for Placement**

#### Before:
```python
# Always used fallback position from config
place_position = robot_config['place_position']
```

#### After:
```python
# Uses detected holder's actual position
if holder_detection:
    holder_robot_coords = self.calibration.pixel_to_robot(holder_pixel)
    place_position = [holder_robot_coords[0], holder_robot_coords[1], place_z]
else:
    place_position = robot_config['place_position']  # Fallback
```

### 3. **Applied Y-Offsets for Pick and Place**

Already implemented:
- ✅ `pick_y_offset` applied in `calculate_pick_position_with_lead()`
- ✅ `place_y_offset` applied when calculating place position

---

## 📊 Sequence Comparison

| Step | Static Script | Conveyor Script (OLD) | Conveyor Script (NEW) |
|------|---------------|----------------------|---------------------|
| 1 | Rotate gripper | Rotate gripper | Rotate gripper |
| 2 | **Hover (Z=0)** | ❌ **Direct to pick** | ✅ **Hover (Z=0)** |
| 3 | **Down to pick** | Grip | ✅ **Down to pick** |
| 4 | Grip | Lift | Grip |
| 5 | Lift | Move to place | Lift |
| 6 | Move to place | Rotate | Move to place |
| 7 | Rotate | Release | Rotate |
| 8 | Release | Home | Release |
| 9 | Home | - | Home |

---

## 🎯 Key Improvements

### 1. **No More Broken Cakes** ✅
- Robot hovers at Z=0 before descending
- Vertical descent only (no lateral movement at low Z)

### 2. **Accurate Placement** ✅
- Places cakes at detected holder positions
- Not at fixed fallback position
- Better alignment with holders

### 3. **Y-Offset Compensation** ✅
- Applies `pick_y_offset` to compensate for systematic error
- Applies `place_y_offset` for placement accuracy

### 4. **Lead Compensation** ✅
- Still includes velocity estimation for moving conveyor
- Predicts object position for flying pick
- Compensates for conveyor movement

---

## 🔧 Configuration

Both scripts now use the same config:

```yaml
robot:
  pick_z_height: -60.0
  place_z_height: -40.0
  post_pick_lift: 30.0
  pick_y_offset: 25.0    # Adjust based on testing
  place_y_offset: 5.0    # Adjust based on testing

timing:
  home_to_pick_delay: 0.5
  hover_to_pick_delay: 0.3  # NEW: vertical descent time
  pick_to_lift_delay: 0.4
  lift_to_place_delay: 1.5
  place_to_home_delay: 0.8
```

---

## 🚀 Testing

### Test Static (No Conveyor):
```bash
# Visual mode
python3 test_static_pick_place.py --mode visual

# Robot mode
python3 test_static_pick_place.py --mode robot --config config.yaml
```

### Test Conveyor (With Movement):
```bash
# Make sure conveyor is running
python3 obb_pick_place.py --config config.yaml
```

---

## 📋 Complete Sequence (Conveyor Script)

```
[1/9] Rotate gripper to match cake orientation
      - Matches gripper to cake's angle
      - Robot command: orin <angle>

[2/9] Move to HOVER above cake (X, Y, Z=0)
      - Lateral movement at safe Z height
      - Lead compensation applied for moving object
      - pick_y_offset applied

[3/9] Move DOWN to PICK (X, Y, Z=-60)
      - Vertical descent only
      - No lateral movement at low Z
      - Prevents cake damage

[4/9] Grip cake
      - Close gripper
      - Brief settling time

[5/9] Lift to safe height
      - Lift by post_pick_lift (30mm)
      - Clear workspace

[6/9] Move to PLACE position
      - Uses holder's detected position (if available)
      - Otherwise uses fallback position
      - place_y_offset applied
      - Configurable place_z_height (-40mm)

[7/9] Rotate to match holder orientation
      - Aligns cake with holder
      - Only if holder detected

[8/9] Release cake
      - Open gripper
      - Settling delay

[9/9] Return to HOME (0, 0, 0)
      - Ready for next cycle
```

---

## 🎉 Benefits of Unified Logic

### 1. **Consistency**
- Same sequence for static and conveyor modes
- Predictable behavior
- Easier debugging

### 2. **Reliability**
- Proven hover approach from static testing
- No cake breaking
- Higher success rate

### 3. **Accuracy**
- Uses detected positions (not hardcoded)
- Y-offset compensation
- Better placement alignment

### 4. **Maintainability**
- Single logic to maintain
- Changes propagate to both scripts
- Easier to update

---

## 🔍 What's Different Between Scripts?

| Feature | Static Script | Conveyor Script |
|---------|---------------|-----------------|
| **Pick Sequence** | ✅ Same (9 steps) | ✅ Same (9 steps) |
| **Hover Step** | ✅ Yes | ✅ Yes |
| **Holder Position** | ✅ Detected | ✅ Detected |
| **Y-Offsets** | ✅ Yes | ✅ Yes |
| **Lead Compensation** | ❌ No (static) | ✅ Yes (moving) |
| **Velocity Tracking** | ❌ No | ✅ Yes |
| **Object Tracking** | ❌ Manual select | ✅ Automatic |
| **Conveyor Support** | ❌ No | ✅ Yes |

---

## ⚙️ Next Steps

### 1. Test Static Mode First
```bash
python3 test_static_pick_place.py --mode robot --config config.yaml
```
- Verify hover step works
- Check cake isn't broken
- Confirm placement accuracy

### 2. Test Conveyor Mode
```bash
python3 obb_pick_place.py --config config.yaml
```
- Start conveyor
- Observe hover behavior
- Verify lead compensation
- Check placement at holder positions

### 3. Fine-Tune Parameters
```yaml
# If too fast/slow:
hover_to_pick_delay: 0.3  # Adjust vertical descent speed

# If picking/placing off-center:
pick_y_offset: 25.0   # Adjust pick compensation
place_y_offset: 5.0   # Adjust place compensation
```

### 4. Monitor Success Rate
- Track pick success (should be much higher now)
- Check cake condition (no breaking)
- Verify placement accuracy

---

## ✅ Ready to Test!

Both scripts now use the same proven sequence:
- ✅ Hover approach (no cake breaking)
- ✅ Detected holder positions (accurate placement)
- ✅ Y-offset compensation (systematic error correction)
- ✅ Configurable Z-heights (pick and place)

**Test order:**
1. Static mode (easier to debug)
2. Conveyor mode (full system)

Good luck! 🚀
