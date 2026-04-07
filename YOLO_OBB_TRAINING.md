# YOLO OBB Training Scripts

The training scripts are located in the **`yolo-obb/`** folder.

## Quick Access

All training files are in: `yolo-obb/`

### Files:
- `train_obb.py` - Main training script
- `verify_dataset.py` - Dataset verification
- `test_model.py` - Model testing
- `dataset_template.yaml` - Dataset config template
- `requirements.txt` - Dependencies
- `README.md` - Full documentation

## Quick Start

```bash
cd yolo-obb
python3 verify_dataset.py --data dataset.yaml
python3 train_obb.py --data dataset.yaml --epochs 100 --batch 8
```

See `yolo-obb/README.md` for complete instructions.

