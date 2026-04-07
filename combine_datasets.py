#!/usr/bin/env python3
"""
combine_datasets.py
Combine multiple image datasets into a single YOLO OBB dataset structure.

This script:
1. Combines images from multiple source datasets
2. Organizes them into train/val split
3. Creates proper YOLO OBB directory structure
4. Preserves metadata
5. Creates empty label files (ready for annotation)

Usage:
    python3 combine_datasets.py --sources dataset1 dataset2 --output combined_dataset --split 0.8
"""

import argparse
import shutil
import json
from pathlib import Path
import random
from collections import defaultdict


def parse_args():
    parser = argparse.ArgumentParser(description='Combine datasets for YOLO OBB training')
    parser.add_argument('--sources', '-s', nargs='+', required=True,
                        help='Source dataset directories to combine')
    parser.add_argument('--output', '-o', required=True,
                        help='Output directory for combined dataset')
    parser.add_argument('--split', type=float, default=0.8,
                        help='Train/val split ratio (default: 0.8 = 80%% train, 20%% val)')
    parser.add_argument('--seed', type=int, default=42,
                        help='Random seed for reproducible splits (default: 42)')
    parser.add_argument('--copy-metadata', action='store_true',
                        help='Copy metadata files to output directory')
    parser.add_argument('--create-labels', action='store_true',
                        help='Create empty label files for each image (ready for annotation)')
    parser.add_argument('--dry-run', action='store_true',
                        help='Show what would be done without actually copying files')
    parser.add_argument('--simple', action='store_true',
                        help='Simple mode: just copy all images to one directory (no train/val split, no labels)')
    return parser.parse_args()


def find_images(dataset_dir):
    """Find all images in a dataset directory"""
    dataset_path = Path(dataset_dir)
    
    # Check if images are in images/ subdirectory or root
    images_dir = dataset_path / 'images'
    if images_dir.exists():
        search_path = images_dir
    else:
        search_path = dataset_path
    
    # Find all image files
    images = []
    for ext in ['*.jpg', '*.jpeg', '*.png', '*.JPG', '*.JPEG', '*.PNG']:
        images.extend(search_path.glob(ext))
        images.extend(search_path.glob('**/' + ext))
    
    return sorted(images)


def find_metadata(image_path, source_dir):
    """Find corresponding metadata file for an image"""
    source_path = Path(source_dir)
    metadata_dir = source_path / 'metadata'
    
    if not metadata_dir.exists():
        return None
    
    # Try to find metadata with same stem
    image_stem = image_path.stem
    
    # Try .json extension
    meta_path = metadata_dir / f"{image_stem}.json"
    if meta_path.exists():
        return meta_path
    
    # Try with .jpg.json or .png.json
    for ext in ['.jpg', '.jpeg', '.png']:
        meta_path = metadata_dir / f"{image_stem}{ext}.json"
        if meta_path.exists():
            return meta_path
    
    return None


def create_yolo_structure(output_dir):
    """Create YOLO OBB directory structure"""
    output_path = Path(output_dir)
    
    dirs = {
        'images_train': output_path / 'images' / 'train',
        'images_val': output_path / 'images' / 'val',
        'labels_train': output_path / 'labels' / 'train',
        'labels_val': output_path / 'labels' / 'val',
        'metadata': output_path / 'metadata',
    }
    
    for dir_path in dirs.values():
        dir_path.mkdir(parents=True, exist_ok=True)
    
    return dirs


def combine_datasets_simple(sources, output_dir, copy_metadata=False, dry_run=False):
    """Simply combine all images into one directory (no structure, no labels)"""
    
    print("="*60)
    print("Simple Dataset Combination")
    print("="*60)
    
    # Collect all images from all sources
    all_images = []
    
    print(f"\nScanning {len(sources)} source dataset(s)...")
    for i, source_dir in enumerate(sources, 1):
        source_path = Path(source_dir)
        if not source_path.exists():
            print(f"⚠ Warning: Source directory not found: {source_dir}")
            continue
        
        images = find_images(source_dir)
        print(f"  [{i}] {source_path.name}: {len(images)} images found")
        
        for img_path in images:
            all_images.append((img_path, source_path))
    
    total_images = len(all_images)
    print(f"\nTotal images to combine: {total_images}")
    
    if total_images == 0:
        print("✗ No images found in source datasets!")
        return False
    
    # Create simple output directory (just images folder)
    output_path = Path(output_dir)
    if not dry_run:
        output_path.mkdir(parents=True, exist_ok=True)
        if copy_metadata:
            metadata_dir = output_path / 'metadata'
            metadata_dir.mkdir(parents=True, exist_ok=True)
        print(f"\n✓ Created output directory: {output_dir}")
    else:
        print(f"\n[DRY RUN] Would create directory: {output_dir}")
    
    # Copy images
    print(f"\nCopying images...")
    copied = 0
    metadata_copied = 0
    conflicts = 0
    
    for idx, (img_path, source_dir) in enumerate(all_images):
        # Use original filename
        new_name = img_path.name
        dest_img_path = output_path / new_name
        
        # Handle name conflicts by adding source prefix
        counter = 1
        original_stem = img_path.stem
        original_suffix = img_path.suffix
        
        while dest_img_path.exists() and not dry_run:
            # Add source directory name as prefix to avoid conflicts
            source_name = source_dir.name
            new_name = f"{source_name}_{original_stem}_{counter}{original_suffix}"
            dest_img_path = output_path / new_name
            counter += 1
            conflicts += 1
        
        if not dry_run:
            # Copy image
            shutil.copy2(img_path, dest_img_path)
            copied += 1
            
            # Copy metadata if requested
            if copy_metadata:
                meta_path = find_metadata(img_path, source_dir)
                if meta_path:
                    dest_meta_path = output_path / 'metadata' / f"{dest_img_path.stem}.json"
                    shutil.copy2(meta_path, dest_meta_path)
                    metadata_copied += 1
        
        # Progress indicator
        if (idx + 1) % 50 == 0 or (idx + 1) == total_images:
            print(f"  Progress: {idx + 1}/{total_images} images processed...")
    
    # Print summary
    print("\n" + "="*60)
    print("Combination Summary")
    print("="*60)
    print(f"Total images: {total_images}")
    print(f"Images copied: {copied}")
    
    if conflicts > 0:
        print(f"Name conflicts resolved: {conflicts}")
    
    if copy_metadata:
        print(f"Metadata files copied: {metadata_copied}")
    
    print(f"\nOutput directory: {Path(output_dir).absolute()}")
    print("="*60)
    
    if dry_run:
        print("\n[DRY RUN] No files were actually copied.")
        print("Run without --dry-run to perform the combination.")
    
    return True


def combine_datasets(sources, output_dir, train_split=0.8, seed=42, 
                    copy_metadata=False, create_labels=False, dry_run=False, simple=False):
    """Combine multiple datasets - simple mode or YOLO structure mode"""
    
    if simple:
        return combine_datasets_simple(sources, output_dir, copy_metadata, dry_run)
    
    # Original YOLO structure code...
    print("="*60)
    print("Dataset Combination Tool")
    print("="*60)
    
    # Set random seed for reproducibility
    random.seed(seed)
    
    # Collect all images from all sources
    all_images = []
    source_info = defaultdict(list)
    
    print(f"\nScanning {len(sources)} source dataset(s)...")
    for i, source_dir in enumerate(sources, 1):
        source_path = Path(source_dir)
        if not source_path.exists():
            print(f"⚠ Warning: Source directory not found: {source_dir}")
            continue
        
        images = find_images(source_dir)
        print(f"  [{i}] {source_path.name}: {len(images)} images found")
        
        for img_path in images:
            all_images.append((img_path, source_path))
            source_info[source_path.name].append(img_path)
    
    total_images = len(all_images)
    print(f"\nTotal images to combine: {total_images}")
    
    if total_images == 0:
        print("✗ No images found in source datasets!")
        return False
    
    # Shuffle images for random train/val split
    random.shuffle(all_images)
    
    # Calculate split
    train_count = int(total_images * train_split)
    val_count = total_images - train_count
    
    print(f"\nSplit configuration:")
    print(f"  Train: {train_count} images ({train_split*100:.1f}%)")
    print(f"  Val:   {val_count} images ({(1-train_split)*100:.1f}%)")
    
    # Create output structure
    if not dry_run:
        dirs = create_yolo_structure(output_dir)
        print(f"\n✓ Created output structure in: {output_dir}")
    else:
        print(f"\n[DRY RUN] Would create structure in: {output_dir}")
        dirs = {
            'images_train': Path(output_dir) / 'images' / 'train',
            'images_val': Path(output_dir) / 'images' / 'val',
            'labels_train': Path(output_dir) / 'labels' / 'train',
            'labels_val': Path(output_dir) / 'labels' / 'val',
            'metadata': Path(output_dir) / 'metadata',
        }
    
    # Copy images and create labels
    print(f"\nCopying images...")
    copied_train = 0
    copied_val = 0
    metadata_copied = 0
    labels_created = 0
    
    for idx, (img_path, source_dir) in enumerate(all_images):
        is_train = idx < train_count
        
        if is_train:
            dest_img_dir = dirs['images_train']
            dest_label_dir = dirs['labels_train']
            copied_train += 1
        else:
            dest_img_dir = dirs['images_val']
            dest_label_dir = dirs['labels_val']
            copied_val += 1
        
        # Generate new filename to avoid conflicts
        # Use original name or create unique name
        new_name = img_path.name
        dest_img_path = dest_img_dir / new_name
        
        # Handle name conflicts
        counter = 1
        while dest_img_path.exists() and not dry_run:
            stem = img_path.stem
            suffix = img_path.suffix
            new_name = f"{stem}_{counter}{suffix}"
            dest_img_path = dest_img_dir / new_name
            counter += 1
        
        if not dry_run:
            # Copy image
            shutil.copy2(img_path, dest_img_path)
            
            # Copy metadata if requested
            if copy_metadata:
                meta_path = find_metadata(img_path, source_dir)
                if meta_path:
                    dest_meta_path = dirs['metadata'] / f"{dest_img_path.stem}.json"
                    shutil.copy2(meta_path, dest_meta_path)
                    metadata_copied += 1
            
            # Create empty label file if requested
            if create_labels:
                label_path = dest_label_dir / f"{dest_img_path.stem}.txt"
                if not label_path.exists():
                    label_path.touch()
                    labels_created += 1
        
        # Progress indicator
        if (idx + 1) % 50 == 0 or (idx + 1) == total_images:
            print(f"  Progress: {idx + 1}/{total_images} images processed...")
    
    # Create dataset.yaml file
    yaml_content = f"""# YOLO OBB Dataset Configuration
# Auto-generated by combine_datasets.py

# Dataset root directory
path: {Path(output_dir).absolute()}

# Relative paths from 'path' directory
train: images/train
val: images/val

# Class names (update with your classes)
names:
  0: cake      # Cakes on Conveyor A - random orientation
  1: holder    # Holders on Conveyor B - random orientation

# Number of classes
nc: 2
"""
    
    if not dry_run:
        yaml_path = Path(output_dir) / 'dataset.yaml'
        with open(yaml_path, 'w') as f:
            f.write(yaml_content)
        print(f"\n✓ Created dataset.yaml: {yaml_path}")
    else:
        print(f"\n[DRY RUN] Would create dataset.yaml")
    
    # Print summary
    print("\n" + "="*60)
    print("Combination Summary")
    print("="*60)
    print(f"Total images: {total_images}")
    print(f"  Train: {copied_train}")
    print(f"  Val:   {copied_val}")
    
    if copy_metadata:
        print(f"\nMetadata files copied: {metadata_copied}")
    
    if create_labels:
        print(f"Empty label files created: {labels_created}")
        print("  → Ready for annotation!")
    
    print(f"\nOutput directory: {Path(output_dir).absolute()}")
    print("="*60)
    
    if dry_run:
        print("\n[DRY RUN] No files were actually copied.")
        print("Run without --dry-run to perform the combination.")
    
    return True


def main():
    args = parse_args()
    
    success = combine_datasets(
        sources=args.sources,
        output_dir=args.output,
        train_split=args.split,
        seed=args.seed,
        copy_metadata=args.copy_metadata,
        create_labels=args.create_labels,
        dry_run=args.dry_run,
        simple=args.simple
    )
    
    if success:
        print("\n✓ Dataset combination completed successfully!")
        print("\nNext steps:")
        print("1. Annotate images using a tool like LabelImg or Roboflow")
        print("2. Verify dataset: python3 yolo-obb/verify_dataset.py --data <output>/dataset.yaml")
        print("3. Train model: python3 yolo-obb/train_obb.py --data <output>/dataset.yaml")
        return 0
    else:
        print("\n✗ Dataset combination failed!")
        return 1


if __name__ == "__main__":
    exit(main())
