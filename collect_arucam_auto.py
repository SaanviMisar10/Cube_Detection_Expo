#!/usr/bin/env python3
"""
collect_arucam_auto.py
Automatic image collector for a UVC Arducam / USB camera on Jetson.
Modes: fixed interval (--interval) and fixed number of frames (--frames).
No calibration, no robot, no manual interaction. Optional Hugging Face upload.
"""

import cv2, os, time, argparse, json, threading
from queue import Queue, Full
import numpy as np
from pathlib import Path

try:
    from huggingface_hub import HfApi
    HF_AVAILABLE = True
except Exception:
    HF_AVAILABLE = False

def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument('--device', '-d', default=0, help='cv2 device index or path (default 0)')
    p.add_argument('--out_dir', '-o', required=True, help='output directory')
    p.add_argument('--interval', type=float, default=None, help='seconds between captures (e.g. 0.2). If omitted, capture as fast as possible until --frames.')
    p.add_argument('--frames', type=int, default=None, help='number of frames to capture (stop after). If omitted and --duration omitted, runs until CTRL-C.')
    p.add_argument('--duration', type=float, default=None, help='seconds to run capture (alternative stop condition).')
    p.add_argument('--fps_target', type=int, default=None, help='try to set camera FPS (best-effort)')
    p.add_argument('--exposure', type=float, default=None, help='manual exposure (camera dependent)')
    p.add_argument('--format', choices=['jpg','png'], default='jpg')
    p.add_argument('--quality', type=int, default=95, help='jpeg quality (1-100)')
    p.add_argument('--hf-upload', action='store_true', help='upload to HuggingFace after capture (requires HF_TOKEN and huggingface_hub)')
    p.add_argument('--hf-repo', type=str, default=None, help='huggingface repo name username/repo')
    p.add_argument('--max_queue', type=int, default=500, help='writer queue max size')
    return p.parse_args()

def ensure_dirs(out_dir):
    p = Path(out_dir)
    imgs = p/'images'
    meta = p/'metadata'
    logs = p/'logs'
    hf = p/'hf_upload'
    for d in (imgs, meta, logs, hf):
        d.mkdir(parents=True, exist_ok=True)
    return imgs, meta, logs, hf

def try_set_camera_props(cap, fps=None, exposure=None):
    # Best-effort property setting; depends on v4l2 driver
    if fps is not None:
        try:
            cap.set(cv2.CAP_PROP_FPS, float(fps))
        except Exception:
            pass
    if exposure is not None:
        try:
            # some cameras expect negative values / different scales; this is best-effort
            cap.set(cv2.CAP_PROP_EXPOSURE, float(exposure))
        except Exception:
            pass

def writer_thread_fn(q, imgs_dir, meta_dir, fmt='jpg', quality=95, stop_event=None):
    saved = 0
    while not (stop_event.is_set() and q.empty()):
        try:
            item = q.get(timeout=0.5)
        except Exception:
            continue
        if item is None:
            break
        img, meta = item
        fn = f"{meta['timestamp_ms']}_{meta['frame_idx']}.{fmt}"
        img_path = imgs_dir / fn
        meta_path = meta_dir / (fn + '.json')
        # write image
        if fmt == 'jpg':
            cv2.imwrite(str(img_path), img, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
        else:
            cv2.imwrite(str(img_path), img)
        # write metadata
        with open(meta_path, 'w') as f:
            json.dump(meta, f)
        saved += 1
    # finished
    return saved

def simple_hf_upload(local_dir, repo_name):
    if not HF_AVAILABLE:
        print('huggingface_hub not available. Install huggingface-hub to use --hf-upload')
        return False
    token = os.environ.get('HF_TOKEN')
    if token is None:
        print('HF_TOKEN not set in environment; cannot upload.')
        return False
    api = HfApi()
    # create repo if not exists (ignore errors)
    try:
        api.create_repo(repo_id=repo_name, repo_type='dataset', private=True, token=token)
    except Exception as e:
        # maybe exists
        pass
    # upload files in folder (small demo: we upload metadata + images in hf_upload folder)
    hf_dir = Path(local_dir)/'hf_upload'
    count = 0
    for f in (Path(local_dir)/'images').iterdir():
        if f.is_file():
            try:
                api.upload_file(path_or_fileobj=str(f), path_in_repo=f.name, repo_id=repo_name, token=token)
                count += 1
            except Exception as e:
                print('upload error', e)
    print(f'Uploaded {count} files to HF repo {repo_name} (note: simple uploader used).')
    return True


def main():
    args = parse_args()
    imgs_dir, meta_dir, logs_dir, hf_dir = ensure_dirs(args.out_dir)

    cap = cv2.VideoCapture(int(args.device) if str(args.device).isdigit() else args.device, cv2.CAP_V4L2)
    if not cap.isOpened():
        print('ERROR: cannot open camera', args.device)
        return
    try_set_camera_props(cap, fps=args.fps_target, exposure=args.exposure)
    # warm-up
    for _ in range(5):
        cap.read()

    writer_q = Queue(maxsize=args.max_queue)
    stop_event = threading.Event()
    writer_thread = threading.Thread(target=writer_thread_fn, args=(writer_q, imgs_dir, meta_dir, args.format, args.quality, stop_event), daemon=True)
    writer_thread.start()

    frame_idx = 0
    start_time = time.time()
    last_capture = 0.0
    interval = args.interval
    duration = args.duration
    target_frames = args.frames

    print('Starting automatic capture. interval=%s frames=%s duration=%s' % (str(interval), str(target_frames), str(duration)))
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                print('Frame read failed, retrying...')
                time.sleep(0.01)
                continue
            now = time.time()
            timestamp_ms = int(time.time() * 1000)
            do_capture = False
            # mode logic: if interval specified, capture on interval; else capture as fast as possible
            if interval is not None:
                if (now - last_capture) >= interval:
                    do_capture = True
                    last_capture = now
            else:
                do_capture = True  # capture every frame

            if do_capture:
                meta = {
                    'filename': None,
                    'timestamp_ms': timestamp_ms,
                    'frame_idx': frame_idx,
                    'camera': 'Arducam/UVC',
                    'resolution': f"{frame.shape[1]}x{frame.shape[0]}",
                    'exposure': args.exposure,
                }
                # enqueue copy for writer thread
                try:
                    writer_q.put_nowait((frame.copy(), meta))
                except Full:
                    print('Writer queue full; dropping frame', frame_idx)
                frame_idx += 1

            # stop conditions
            if target_frames is not None and frame_idx >= target_frames:
                print('Captured target frames:', frame_idx)
                break
            if duration is not None and (now - start_time) >= duration:
                print('Captured for duration:', duration)
                break
            # small sleep to avoid busy looping if interval provided is large
            if interval is not None and interval > 0.01:
                time.sleep(0.001)
    except KeyboardInterrupt:
        print('User interrupted capture.')
    finally:
        # shutdown
        stop_event.set()
        # flush queue
        while not writer_q.empty():
            time.sleep(0.1)
            if writer_q.qsize() == 0:
                break
        writer_q.put(None)
        writer_thread.join(timeout=5)
        cap.release()
        print('Capture finished. Frames captured:', frame_idx)
        if args.hf_upload and args.hf_repo is not None:
            print('Starting HF upload (simple mode) -- this may take time.')
            simple_hf_upload(args.out_dir, args.hf_repo)

if __name__ == '__main__':
    main()