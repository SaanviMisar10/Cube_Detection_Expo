# Flying Pick - Quick Test Guide

## What's Been Implemented

✅ **ObjectTracker class** - Tracks object position and calculates velocity  
✅ **Velocity prediction** - Predicts when object will reach target position  
✅ **Smart triggering** - Starts robot movement at the right time  
✅ **Flying pick mode** - Picks while conveyor runs continuously  
✅ **Dual mode support** - Can switch between flying and stop-and-pick  
✅ **Real-time display** - Shows velocity, tracking info, and predictions  

## Quick Start

### 1. Run the system (Flying Pick Mode)
```bash
cd /home/dev/Delta-Pick-Place
python3 integrated_pick_place.py
```

The system will:
- Start in **FLYING PICK** mode (conveyor keeps running)
- Track objects as they move on the conveyor
- Calculate velocity from 5 consecutive frames
- Predict when object will reach target position (X=1065)
- Trigger robot movement 2.5 seconds before arrival
- Pick object while conveyor continues running

### 2. Watch the Console Output

You'll see messages like:

```
[Frame 150] Prediction:
  Position: (1250, 730)
  Distance to target: 185.0px
  Velocity: -48.3 px/s        ← Object moving left at 48.3 px/s
  Arrival time: 3.83s          ← Will reach target in 3.83 seconds
  Trigger in: 1.13s            ← Will trigger robot in 1.13 seconds

[Frame 195] ✓✓✓ TRIGGERING FLYING PICK!
  Current position: (1120, 728)
  Target position: (1065, 735)
  Distance: 55.0px
  Velocity: -47.9 px/s
  Predicted arrival: 1.15s
  Robot will start moving now to sync with object!

============================================================
EXECUTING FLYING PICK-PLACE CYCLE
============================================================
  [FLYING PICK MODE - Conveyor continues running]

[1/2] Executing flying pick and place...
  ✓ Flying pick-place completed (Cycle 1)

[2/2] Resetting system state...

============================================================
✓✓✓ FLYING PICK COMPLETE - READY FOR NEXT DETECTION
    State: DETECTING
    Completed Cycles: 1
============================================================
```

### 3. Check the Display Window

The video display shows:
- **Status bar** (top): `Mode: FLYING | State: DETECTING | Cycles: 1`
- **Velocity info**: `Velocity: -48.3 px/s | Tracking: 12 frames`
- **Target zone**: Yellow crosshair at (1065, 735)
- **Object position**: Coordinates displayed on bounding box
- **Distance**: Distance from target shown below coordinates

## Expected Behavior

### Timeline for a typical pick:

1. **Object enters frame** (X=1400, ~335px from target)
   - System starts tracking position
   - Needs 5 frames to calculate velocity

2. **Velocity calculated** (after 5 frames)
   - Shows prediction info every 10 frames
   - Calculates arrival time and trigger time

3. **Trigger point reached** (X≈1120, ~55px from target)
   - Robot starts moving to pick position
   - Object continues on conveyor

4. **Pick executed** (X=1065, at target)
   - Robot grips object while conveyor runs
   - No conveyor stop/start!

5. **Place and reset** (2-3 seconds later)
   - Robot places object and returns home
   - System ready for next object

## Tuning Parameters

If picks are inconsistent, adjust these in `config.yaml`:

### Robot arrives too late?
```yaml
flying_pick:
  robot_movement_time: 2.3  # Decrease from 2.5
  trigger_buffer: 0.1       # Decrease from 0.2
```

### Robot arrives too early?
```yaml
flying_pick:
  robot_movement_time: 2.7  # Increase from 2.5
  trigger_buffer: 0.3       # Increase from 0.2
```

### Velocity too unstable?
```yaml
flying_pick:
  tracking_frames: 8        # Increase from 5
```

### Objects too slow/fast?
```yaml
flying_pick:
  min_velocity: 3.0         # Adjust minimum velocity threshold
```

## Switch to Stop-and-Pick Mode

To test the old behavior (stop conveyor first):

Edit `config.yaml`:
```yaml
picking_mode: "stop_and_pick"
```

Or disable flying pick:
```yaml
flying_pick:
  enabled: false
```

Then run again:
```bash
python3 integrated_pick_place.py
```

## Keyboard Controls

- `q` or `ESC` - Quit
- `p` - Pause/Resume (stops conveyor in both modes)
- `s` - Show status
- `h` - Show help

## Common Issues

### "Object moving away or past target"
- Object already passed the target or moving in wrong direction
- This is normal - system will catch it on next object

### "Object too slow"
- Object velocity below `min_velocity` threshold (default 5.0 px/s)
- Either object is stationary or conveyor speed is too slow
- Adjust `min_velocity` in config if needed

### No predictions showing
- Need at least 5 frames of continuous tracking
- Check if YOLO is detecting objects reliably
- Look for: `Tracking: X frames` in display

### Robot timing off
- The critical parameter is `robot_movement_time`
- **Measure your robot's actual movement time:**
  1. Send: `home` command
  2. Send: `IK [0,0,-60]` command
  3. Time how long it takes
  4. Set `robot_movement_time` to this value

## Testing Strategy

### Test 1: Verify Velocity Tracking
1. Place object on conveyor
2. Start system
3. Watch console for prediction messages
4. Verify velocity is consistent (~40-60 px/s typical)

### Test 2: Verify Timing
1. Watch for "TRIGGERING FLYING PICK" message
2. Note the "Distance: Xpx" value
3. Ideal trigger distance: 50-100 pixels from target
4. Adjust `robot_movement_time` if needed

### Test 3: Verify Pick Success
1. Run full cycle
2. Check if robot grips object successfully
3. If misses: robot timing needs adjustment
4. If consistent misses: recalibrate target position

### Test 4: Multiple Objects
1. Place multiple objects on conveyor
2. System should pick each one in sequence
3. Check cycle count increases
4. Verify no state machine issues

## Success Metrics

✅ **Good flying pick system:**
- Velocity estimates stable (±5 px/s)
- Triggers at 50-100px from target
- Pick success rate >85%
- Cycle time <3 seconds
- No conveyor stops/starts

⚠️ **Needs tuning:**
- Velocity fluctuates wildly
- Triggers too early/late
- Pick success rate <70%
- Robot moves before object visible

## Next Steps After Testing

1. **Measure actual success rate** (picks vs attempts)
2. **Fine-tune timing parameters** based on results
3. **Test at different conveyor speeds**
4. **Consider calibration** for non-centered objects (future)

## Debug Commands

Check current config:
```bash
cat config.yaml | grep -A 10 "flying_pick"
```

Monitor system in real-time:
```bash
python3 integrated_pick_place.py 2>&1 | tee flying_pick_test.log
```

Check for errors:
```bash
tail -f flying_pick_test.log | grep -i error
```

---

## Ready to Test!

Start the system and watch the magic happen! 🚀

The conveyor will run continuously while the robot picks objects with precise timing.


