# Student kit

Everything you need to build a model for the challenge and check it before you push.

## What you hand in

A Gogs repo with, in its root:

| File | What it is |
|---|---|
| `miner.py` | your code; it must define `class Miner` (below) |
| `*.onnx` | your model (the template picks the first `.onnx` file next to `miner.py`) |

Keep the repo small (the teacher shows the size limit on the challenge page). **All your code must be in `miner.py`**
(other `.py` files are refused). `.onnx` files may sit in subfolders. Allowed extra files: `README.md`, `*.json`,
`*.yaml`, `*.txt`, `*.labels`, `*.csv`. Refused: `.pt`, `.pth`, `.bin`, `.safetensors`, other model formats,
symlinks, submodules and Git LFS files. Export your weights *inside* one `.onnx` file (no `.onnx.data`).

## The contract (same as the public Bittensor SN44 / TurboVision miner)

```python
class Miner:
    def __init__(self, path_hf_repo: Path) -> None: ...
    def predict_batch(self, batch_images: list[np.ndarray], offset: int, n_keypoints: int) -> list[TVFrameResult]: ...
```

* `path_hf_repo` is the folder with your files (read-only). Load the model here, once.
* `batch_images` holds **one** image per call: a NumPy `uint8` array of shape `(H, W, 3)` in **BGR** order (OpenCV style).
  Images can be any size up to 1920 px on the long side, so do not assume a fixed input size.
* `offset` is always `0` here, and `n_keypoints` is `0`: ignore it.
* Return a list with exactly one `TVFrameResult` whose `frame_id` is `0`.
  Boxes are `BoundingBox(x1, y1, x2, y2, cls_id, conf)`: pixel corners in the original image, class id from the
  challenge's class list, confidence 0..1. An empty list of boxes is allowed (but it scores badly on purpose).

## The sandbox your code runs in

* Python 3.12 with only `numpy`, `opencv-python-headless`, `onnxruntime` (CPU), `pillow`, `pydantic`.
  No `torch`, no `ultralytics`: **export your model to ONNX** (`yolo export format=onnx imgsz=640`).
* No network, read-only disk (only `/tmp`, 256 MB, is writable, and nothing there can be executed).
* 1-2 CPU cores, 4 GB of memory, at most 512 processes. The image is given to you only when it is its turn:
  you cannot read the next images or the labels, and `__init__` has a time limit (default 60 s).
* Anything you `print` goes to a log, not to the grader. If the code crashes you see the error category
  (and, on live runs, the traceback).
* Speed is measured on the real round trip of each image. Use the thread count from the `CHUB_THREADS`
  environment variable (the template does).

## The template

`miner.py` in this folder runs YOLO11 and YOLO26 ONNX exports:

1. letterbox to the model input size, BGR to RGB, scale to 0..1;
2. run onnxruntime;
3. decode **both** output layouts automatically
   * NMS-free end-to-end `(1, 300, 6)` (YOLO26 with `end2end=True`),
   * raw `(1, 84, 8400)` (YOLO11, or YOLO26 without end2end) + NMS with `cv2.dnn.NMSBoxesBatched`;
4. map boxes back to original pixels and return `TVFrameResult`.

Tune `CONF_THRESHOLD`, `NMS_IOU`, `MAX_DETECTIONS` at the top. Fine-tune on the challenge's images, export, drop
the `.onnx` next to `miner.py`, commit, push.

## Checking locally

1. On the challenge page, download **Student kit → Sample set** (`<challenge>-sample.zip`).
2. From your repo folder run (with the portable Python in this kit):

   ```
   python local_check.py --sample <challenge>-sample.zip
   python local_check.py --sample <challenge>-sample.zip --show 3      # also print boxes of 3 images
   ```

It loads your `Miner` the same way the sandbox does, feeds each sample image (BGR, one at a time), checks your
output format with the hub's rules, and scores it with **the hub's own scoring code** — so the number equals what
the board shows for these images. It also warns about missing confidences, class ids that look shifted (wrong
class order), and too many boxes. Latency on your PC is only a hint; the hub measures on its own cores.
Use the site's **Check repo** button for the real sandbox run before you commit.
