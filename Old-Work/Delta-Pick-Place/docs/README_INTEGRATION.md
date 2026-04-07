# Delta Robot Pick and Place Integration

Automated pick and place system integrating YOLO object detection with Delta robot control for conveyor-based operations.

## Overview

This system automatically detects objects on a conveyor belt using an OAK-D Lite camera and YOLO object detection, stops the conveyor when objects reach a target zone, and executes pick-and-place operations using a Delta robot.

## Features

- **Real-time Object Detection**: YOLO-based detection using OAK-D Lite camera
- **Automated Conveyor Control**: Start/stop conveyor based on object position
- **Precise Target Zone Detection**: Configurable target coordinates with tolerance
- **Automated Pick and Place**: Complete robot sequence execution
- **CLI Interface**: Simple command-line interface with keyboard controls
- **State Management**: Robust state machine for system coordination

## Requirements

Install dependencies:
```bash
pip install -r requirements.txt
```

## Configuration

Edit `config.yaml` to configure:
- Serial port settings
- Conveyor speed and acceleration
- Robot positions (pick and place)
- Detection parameters (target zone, confidence threshold)
- Camera settings
- Timing parameters

### Key Configuration Parameters

- **Target Zone**: 
  - X: 1045 pixels (lateral position)
  - Y: 735 pixels (conveyor direction)
  - Tolerance: ±7 pixels
- **Pick Position**: (0, 0, -60) - Fixed center position
- **Conveyor Speed**: 15000 steps/s
- **Conveyor Acceleration**: 15000 steps/s²

## Usage

### Basic Usage

```bash
python integrated_pick_place.py
```

### Command-Line Options

```bash
python integrated_pick_place.py --help

Options:
  --config <path>     Specify config file (default: config.yaml)
  --port <port>       Override serial port from config
  --no-display        Run without video display (headless mode)
  --verbose           Enable verbose logging
```

### Examples

```bash
# Use custom config file
python integrated_pick_place.py --config my_config.yaml

# Override serial port
python integrated_pick_place.py --port /dev/ttyUSB1

# Run headless (no video display)
python integrated_pick_place.py --no-display

# Verbose logging
python integrated_pick_place.py --verbose
```

## Keyboard Controls

When the system is running:

- **q** or **Ctrl+C**: Quit application gracefully
- **p**: Pause/resume automation loop
- **s**: Show current status
- **h**: Show help menu

## System States

The system operates through the following states:

1. **IDLE**: Initial state, waiting for initialization
2. **DETECTING**: Actively detecting objects on conveyor
3. **IN_ZONE**: Object detected in target zone, counting time
4. **STOPPING**: Conveyor is stopping
5. **PICKING**: Executing pick sequence
6. **PLACING**: Executing place sequence
7. **RESUMING**: Restarting conveyor after pick-place
8. **PAUSED**: System paused (user control)
9. **ERROR**: Error state requiring attention

## Workflow

1. **Initialization**: System connects to Arduino, initializes camera, loads YOLO model
2. **Conveyor Start**: Conveyor begins moving at configured speed
3. **Detection Loop**: 
   - Continuously captures frames from OAK-D Lite
   - Runs YOLO inference
   - Monitors object position
4. **Target Zone Detection**:
   - When object center reaches target Y coordinate (735 ± 7)
   - Verifies X coordinate is within tolerance (1045 ± 7)
   - Starts timer for confirmation
5. **Pick and Place Sequence**:
   - Stops conveyor
   - Moves robot to pick position (0, 0, -60)
   - Grips object
   - Moves to place position
   - Releases object
   - Returns home
6. **Resume**: Restarts conveyor and returns to detection loop

## Troubleshooting

### Serial Connection Issues

- Verify Arduino is connected and powered
- Check serial port in config.yaml matches your system
- On Linux: Check `/dev/ttyUSB*` devices
- On Windows: Check `COM*` ports
- Ensure no other program is using the serial port

### Camera Issues

- Verify OAK-D Lite is connected via USB-C
- Check USB cable supports data transfer
- Ensure camera is powered (LED should be on)
- Try unplugging and replugging camera

### Detection Issues

- Verify model path in config.yaml is correct
- Check confidence threshold (lower for more detections)
- Ensure good lighting conditions
- Verify object is in camera view

### Robot Movement Issues

- Check robot is powered and homed
- Verify IK calculations are valid (check robot limits)
- Ensure gripper is functioning
- Check serial communication is working

## File Structure

```
Delta-Pick-Place/
├── integrated_pick_place.py  # Main integration script
├── config.yaml               # Configuration file
├── requirements.txt          # Python dependencies
├── Delta-Robot-Edu/          # Delta robot control code
├── Yolo-Conveyor/            # YOLO detection code
└── README_INTEGRATION.md     # This file
```

## Configuration File Example

See `config.yaml` for complete configuration options. Key sections:

- `serial`: Serial port and baud rate
- `conveyor`: Speed and acceleration settings
- `robot`: Pick/place positions and heights
- `camera`: Camera type and model path
- `detection`: Target zone coordinates and thresholds
- `timing`: Movement and gripper delays
- `display`: Video display settings
- `logging`: Logging configuration

## Notes

- The system uses fixed pick coordinates (0, 0, -60) since objects are always centered
- Target zone detection uses hybrid approach: coordinate threshold + time confirmation
- Frame size is 2104x1560 (OAK-D Lite full resolution)
- All robot movements use inverse kinematics (IK) calculations
- Conveyor uses smooth deceleration when stopping

## Support

For issues or questions:
1. Check troubleshooting section above
2. Review configuration file settings
3. Verify all hardware connections
4. Check serial communication with Arduino
5. Test camera and detection separately

## License

See individual project licenses for Delta-Robot-Edu and Yolo-Conveyor components.

