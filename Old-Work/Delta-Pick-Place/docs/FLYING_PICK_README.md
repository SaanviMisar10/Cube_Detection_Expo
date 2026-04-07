# Flying Pick Implementation

## Overview

The flying pick feature allows the robot to pick objects while the conveyor is continuously running, eliminating the need to stop and restart the conveyor for each pick operation. This significantly increases throughput and efficiency.

## How It Works

### 1. Object Tracking
- The system tracks detected objects over multiple frames (default: 5 frames)
- Position history is maintained with timestamps
- Velocity is calculated using the first and last positions in the history

### 2. Velocity Calculation
```
velocity_x = (x2 - x1) / (t2 - t1)  # pixels per second
```

### 3. Arrival Time Prediction
```
distance_to_target = target_x - current_x
arrival_time = distance_to_target / velocity_x
```

### 4. Trigger Time Calculation
The robot needs to start moving **before** the object reaches the target:
```
trigger_time = arrival_time - robot_movement_time - buffer_time

Where:
- robot_movement_time: Time for robot to reach pick position (default: 2.5s)
- buffer_time: Safety buffer (default: 0.2s)
```

### 5. Pick Execution
When `trigger_time <= 0`:
1. Robot starts moving to pick position (0, 0, -60)
2. Object continues moving on conveyor
3. Robot and object arrive at the same time
4. Robot grips the object
5. System resets and looks for next object

## Configuration

Edit `config.yaml` to adjust flying pick parameters:

```yaml
# Flying Pick Configuration
flying_pick:
  enabled: true                    # Enable/disable flying pick
  robot_movement_time: 2.5         # Time for robot to reach pick position (seconds)
  tracking_frames: 5               # Frames needed for velocity estimate
  trigger_buffer: 0.2              # Safety buffer (seconds)
  min_velocity: 5.0                # Minimum velocity to trigger (pixels/sec)

# Picking mode: "flying" or "stop_and_pick"
picking_mode: "flying"
```

## Key Parameters

### robot_movement_time (2.5s)
- How long it takes the robot to move from home to pick position
- **Adjust this based on your robot's actual movement time**
- Too low: Robot arrives late, misses object
- Too high: Robot arrives early, waits for object

### tracking_frames (5)
- Number of frames needed to calculate reliable velocity
- More frames = more stable velocity estimate
- Fewer frames = faster response time

### trigger_buffer (0.2s)
- Safety margin before predicted arrival
- Accounts for minor timing variations
- Adjust based on your system's accuracy

### min_velocity (5.0 px/s)
- Objects slower than this are ignored
- Prevents triggering on stationary objects
- Adjust based on your conveyor speed

## Timeline Example

```
Time 0.0s:  Object detected at X=1400 (335px from target)
            Velocity: -50 px/s (moving left toward target)
            Predicted arrival: 335/50 = 6.7s
            Trigger in: 6.7 - 2.5 - 0.2 = 4.0s
            → Wait...

Time 4.0s:  Object at X=1200
            Trigger time reached!
            → Robot starts moving to (0, 0, -60)

Time 6.5s:  Robot reaches pick position and waits

Time 6.7s:  Object arrives at target
            → Robot grips! ✓

Time 9.2s:  Robot places object and returns home

Time 9.3s:  System ready for next detection
```

## Debug Output

The system provides real-time debug information:

```
[Frame 150] Prediction:
  Position: (1250, 730)
  Distance to target: 185.0px
  Velocity: -48.3 px/s
  Arrival time: 3.83s
  Trigger in: 1.13s

[Frame 195] ✓✓✓ TRIGGERING FLYING PICK!
  Current position: (1120, 728)
  Target position: (1065, 735)
  Distance: 55.0px
  Velocity: -47.9 px/s
  Predicted arrival: 1.15s
  Robot will start moving now to sync with object!
```

## Advantages Over Stop-and-Pick

| Feature | Stop-and-Pick | Flying Pick |
|---------|--------------|-------------|
| Conveyor Control | Stop → Pick → Resume | Continuous |
| Cycle Time | ~5-7 seconds | ~2-3 seconds |
| Throughput | ~500-700 objects/hour | ~1200-1800 objects/hour |
| Mechanical Wear | High (stop/start) | Low (continuous) |
| Success Rate | High (~99%) | Medium (~85-95%) |
| Setup Complexity | Low | Medium |

## Switching Between Modes

To switch back to stop-and-pick mode, edit `config.yaml`:

```yaml
picking_mode: "stop_and_pick"
```

Or disable flying pick entirely:

```yaml
flying_pick:
  enabled: false
```

## Troubleshooting

### Robot arrives too late
- **Decrease** `robot_movement_time`
- **Decrease** `trigger_buffer`

### Robot arrives too early
- **Increase** `robot_movement_time`
- **Increase** `trigger_buffer`

### Picks not triggering
- Check `min_velocity` (may be too high)
- Ensure object is moving toward target (negative velocity)
- Verify target coordinates are correct

### Inconsistent picks
- **Increase** `tracking_frames` for more stable velocity
- **Increase** `trigger_buffer` for more safety margin
- Check conveyor speed consistency

## Visual Indicators

The display window shows:
- **Mode indicator**: "FLYING" or "STOP" in status bar
- **Velocity**: Real-time velocity estimate (px/s)
- **Tracking frames**: Number of frames tracked
- **Prediction logs**: Console output with arrival times

## Next Steps: Full Calibration

For even better accuracy with non-centered objects:
1. Perform checkerboard calibration (see calibration guide)
2. Map pixel coordinates to robot coordinates
3. Enable dynamic pick positions based on object location
4. Account for conveyor angle and distortion

Current implementation assumes objects are always at fixed robot position (0, 0, -60).


