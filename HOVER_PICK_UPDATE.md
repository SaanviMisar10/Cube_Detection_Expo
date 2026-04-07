# Hover Pick Update - Prevent Cake Breaking

## Problem
Robot was breaking cakes by moving directly to pick position (Z=-60mm), causing lateral movement at low Z-height.

## Solution
Added **hover point** before picking:
1. Move to (pick_x, pick_y, **Z=0**) - Hover above cake
2. Move straight **DOWN** to (pick_x, pick_y, **Z=-60**) - Pick position

This ensures robot descends vertically, avoiding lateral movement at low height.

---

## Changes Made

### 1. Updated `test_static_pick_place.py`

#### Robot Sequence (now 9 steps instead of 8):
```
[1/9] Rotate gripper to match cake
[2/9] Move to HOVER above cake (X, Y, Z=0)      ← NEW!
[3/9] Move DOWN to PICK (X, Y, Z=-60)           ← NEW!
[4/9] Grip
[5/9] Lift
[6/9] Move to PLACE
[7/9] Rotate to match holder
[8/9] Release
[9/9] Return HOME
```

#### Code Changes:
- Added hover position calculation: `[pick_x, pick_y, 0.0]`
- Added Step 2: Move to hover position
- Added Step 3: Vertical descent to pick
- Renumbered all subsequent steps

### 2. Updated `config.yaml`

Added new timing parameter:
```yaml
timing:
  home_to_pick_delay: 0.5
  hover_to_pick_delay: 0.3  # NEW: Time for vertical descent
  pick_to_lift_delay: 0.4
  ...
```

---

## How It Works

### Before (Direct Pick):
```
HOME (0, 0, 0)
    ↓
    → PICK (8.5, -22.8, -60)  ← Lateral movement at low Z!
```
**Problem:** Robot moves laterally while at Z=-60, can hit/break cake

### After (Hover Pick):
```
HOME (0, 0, 0)
    ↓
    → HOVER (8.5, -22.8, 0)     ← Safe lateral movement at Z=0
    ↓
    ↓ DOWN to PICK (8.5, -22.8, -60)  ← Vertical descent only
```
**Solution:** Lateral movement at safe Z=0, then straight down

---

## Usage

### Test in Visual Mode (simulation):
```bash
python3 test_static_pick_place.py --mode visual
```

You'll see:
```
[1/9] Rotating gripper to match cake: 3.2°
[2/9] Moving to HOVER above cake: [8.52, -22.81, 0.0]
[3/9] Moving DOWN to PICK: [8.52, -22.81, -60.0]
[4/9] Gripping...
...
```

### Test with Real Robot:
```bash
python3 test_static_pick_place.py --mode robot --config config.yaml
```

---

## Benefits

1. ✅ **No Cake Breaking**: Vertical descent prevents lateral contact
2. ✅ **Safer Approach**: Robot approaches from above, not from side
3. ✅ **Better Reliability**: Reduces failed picks due to collisions
4. ✅ **Adjustable**: Can tune `hover_to_pick_delay` for speed

---

## Configuration

Adjust timing if needed:

```yaml
# config.yaml
timing:
  hover_to_pick_delay: 0.3  # Increase if robot moves too fast
                            # Decrease for faster operation
```

---

## Testing Checklist

- [x] Script compiles without errors
- [x] Hover position calculated correctly (Z=0)
- [x] Vertical descent to pick position
- [ ] Test in visual mode
- [ ] Test with real robot
- [ ] Verify no cake breaking
- [ ] Adjust timing if needed

---

## Next Steps

1. Run visual test: `python3 test_static_pick_place.py --mode visual`
2. Verify sequence shows hover step
3. Run robot test: `python3 test_static_pick_place.py --mode robot --config config.yaml`
4. Observe if cakes are picked cleanly without breaking
5. Adjust `hover_to_pick_delay` if descent is too fast/slow

---

**Status:** ✅ Ready to test!
