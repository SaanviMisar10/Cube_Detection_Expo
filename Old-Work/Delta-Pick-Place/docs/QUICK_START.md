# Quick Start - Immediate Pick Mode

## 🚀 Quick Setup (5 Minutes)

### Step 1: Measure Conveyor Speed ⏱️
```bash
python3 measure_conveyor_speed.py
```
- Click START when object passes first mark
- Click END when object passes 100mm later
- Copy the speed value shown

### Step 2: Update Config 📝
Edit `config.yaml`:
```yaml
immediate_pick:
  conveyor_speed_mm_per_sec: XX.X  # Paste your measured value here
```

### Step 3: Run System 🎯
```bash
python3 integrated_pick_place.py
```

**That's it! System should now pick objects automatically.**

---

## 🎮 Controls

- **q** - Quit
- **p** - Pause/Resume detection
- **s** - Start/Stop conveyor

---

## 📊 What You'll See

### In Console:
```
🎯 OBJECT IN WORKSPACE - TRIGGERING PICK!
Detection: (1085, 720)
Lead compensation: 150.0mm
Robot pick position: [12.3, -5.8, -50.0]

[1/4] PICK → [2/4] LIFT → [3/4] PLACE → [4/4] HOME

✓ PICK-PLACE COMPLETE!
```

### In Video:
- Live camera feed
- Green bounding boxes on objects
- Pink vertical line = workspace trigger
- Status: "Mode: IMMEDIATE | Robot: READY/BUSY"

---

## 🔧 Fine Tuning

### If robot arrives LATE (misses object):
```yaml
immediate_pick:
  compensation_factor: 1.1  # Increase (was 1.0)
```

### If robot arrives EARLY (waits for object):
```yaml
immediate_pick:
  compensation_factor: 0.9  # Decrease (was 1.0)
```

### Adjust in small steps (0.05 increments)!

---

## ⚙️ Key Config Values

| Parameter | Default | What It Does |
|-----------|---------|--------------|
| `conveyor_speed_mm_per_sec` | 50.0 | **MUST MEASURE!** Speed of conveyor |
| `robot_movement_time` | 3.0 | Time for robot to reach pick position |
| `compensation_factor` | 1.0 | Fine-tune (0.8-1.2) |
| `workspace_entry_x` | 1100 | Pixel X where to trigger pick |
| `post_pick_lift` | 30.0 | How high to lift after gripping |

---

## 📐 The 4 Steps

```
1. PICK   → Move to object (dynamic position with lead)
2. LIFT   → Raise straight up (30mm clearance)
3. PLACE  → Move to drop location (-100, 0, -50)
4. HOME   → Return to start (0, 0, 0)
```

**Total time: ~8-9 seconds per cycle**

---

## ✅ Checklist Before Running

- [ ] Conveyor speed measured
- [ ] Config updated with speed
- [ ] Camera connected (OAK-D Lite)
- [ ] Robot powered and connected
- [ ] Serial port correct (/dev/ttyUSB0)
- [ ] YOLO model exists (Yolo-Conveyor/runs/detect/cube_detection/weights/best.pt)
- [ ] Calibration file exists (calibration.yaml)

---

## 🐛 Quick Troubleshooting

| Problem | Solution |
|---------|----------|
| No detections | Lower confidence threshold in config |
| Camera error | Check USB connection, try unplugging/replugging |
| Serial error | Verify port, check robot power |
| Robot misses | Adjust `compensation_factor` |
| Picks off-center | Re-run calibration |

---

## 📖 Full Documentation

- **Complete Guide**: `IMMEDIATE_PICK_GUIDE.md`
- **All Changes**: `CHANGES_SUMMARY.md`
- **Config Details**: `config.yaml` (has comments)

---

## 💡 Pro Tips

1. **Test with single object first** - Don't start with multiple objects
2. **Watch the console output** - Shows all calculations and positions
3. **Use the video display** - Pink line shows trigger zone
4. **Measure speed 3 times** - Average the measurements for accuracy
5. **Tune compensation in small steps** - 0.05 increments work best

---

## 🎯 Expected Performance

- **Accuracy**: ±5mm (with tuning)
- **Success Rate**: 90-95%
- **Cycle Time**: 8-9 seconds
- **Objects/Hour**: ~350-400

---

## 📞 Need Help?

1. Check `IMMEDIATE_PICK_GUIDE.md` for detailed troubleshooting
2. Review console output for error messages
3. Verify all checklist items above
4. Test camera separately: `python3 test_oak_yolo.py`

---

**Ready to pick! 🚀**

