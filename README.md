# Project Instant

Real-time, gesture-controlled VFX virtual camera for Windows 11. Make a peace sign on
a video call and your live image disintegrates into particles. Spec: [`docs/PRD.md`](docs/PRD.md).

> **Status:** scaffolding only (environment check, pinned dependencies, folder
> structure). No features are implemented yet. Phase 1 (webcam foundation) is next.

## Requirements

| | |
|---|---|
| OS | Windows 11 (64-bit) |
| Python | **CPython 3.11, 64-bit**, from [python.org](https://www.python.org/downloads/windows/) (not the Microsoft Store build) |
| GPU | Anything with OpenGL 3.3+ drivers. Integrated Intel/AMD is fine. Without it the app falls back to CPU rendering. |
| Webcam | Any 720p/1080p USB or built-in camera |
| Virtual camera | **[OBS Studio](https://obsproject.com/) 26.1 or newer, installed.** It registers the "OBS Virtual Camera" device we write into. OBS does not need to be running. |

Why 3.11: it's the version the dependency set is pinned and verified against.
numpy 2.5+ has already dropped 3.11, and mediapipe historically lags new Python releases.

## Setup (PowerShell)

```powershell
# 1. Get Python 3.11 (skip if `py -3.11 --version` already works)
winget install -e --id Python.Python.3.11

# 2. From the project folder: create and activate the venv
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
#    If activation is blocked by execution policy, run once:
#    Set-ExecutionPolicy -Scope CurrentUser RemoteSigned

# 3. Install pinned dependencies
python -m pip install --upgrade pip
pip install -r requirements.txt
#    Optional (ONNX Runtime acceleration; the app works without it):
pip install -r requirements-optional.txt

# 4. Install OBS Studio (for the virtual camera)
winget install -e --id OBSProject.OBSStudio

# 5. Check everything
python scripts\check_env.py
```

## Environment check

`scripts/check_env.py` reports OS/build, Python interpreters, CPU/RAM, GPUs and
drivers, the OpenGL version Python actually gets, connected webcams and the
resolutions and FPS they really deliver, OBS Virtual Camera registration plus a
live 1-second virtual-camera test, and installed vs. pinned package versions.

```powershell
python scripts\check_env.py               # full report (opens cameras + virtual camera briefly)
python scripts\check_env.py --no-camera   # skip opening webcams
python scripts\check_env.py --no-vcam     # skip the virtual camera test
```

It prints a summary of `[OK]` / `[WARN]` / `[FAIL]` lines and writes
`env_report.json` (git-ignored). Send that file back when reporting problems.
It uses only the standard library, so it also runs before the venv exists. Run it
inside the venv to get the OpenGL, camera and virtual-camera sections.

Close Zoom/Meet/Teams/OBS before running it. Most webcams can only be opened by one
app at a time.

## Project layout

```
main.py                  entry point
app/                     capture, gesture detection, segmentation, effect manager, virtual camera, settings
effects/                 one module per effect (instant_transmission first)
rendering/               particle engine, compositor, GLSL shaders (GPU + CPU fallback)
ui/                      PySide6 interface
assets/models/           MediaPipe .task model files
scripts/check_env.py     environment report
tests/                   headless tests (no camera / display needed)
docs/PRD.md              product spec
CLAUDE.md                development rules
```

## Troubleshooting

**`ImportError` / DLL errors importing `cv2`.** Two OpenCV wheels are installed on top
of each other. mediapipe requires `opencv-contrib-python`, so never install `opencv-python`
alongside it:
```powershell
pip uninstall -y opencv-python opencv-contrib-python opencv-python-headless
pip install -r requirements.txt
```

**`py -3.11` not found.** Install 3.11 (step 1), or check `py -0p` for installed versions.

**Camera not found / black frames.** Close any other app using the camera. Then check
*Settings → Privacy & security → Camera* and turn on *Let desktop apps access your camera*.

**720p is only 5–15 FPS.** Many webcams cut frame rate in dim light (longer exposure)
or when sending uncompressed frames. The check requests MJPG; try a brighter room.

**OpenGL renderer is "GDI Generic" / "Microsoft Basic Render Driver".** No real GPU driver
is installed. Install the latest driver from Intel/AMD/NVIDIA, not Windows Update's generic one.

**Laptop with NVIDIA + Intel graphics uses the Intel GPU.** *Settings → System → Display →
Graphics*, add `.venv\Scripts\python.exe`, set to *High performance*.

**"OBS Virtual Camera not registered".** Install OBS Studio 26.1 or newer. If it's
installed but still not detected, open OBS once and click *Start Virtual Camera*, then
*Stop*. Some installs register the device on that first start. If it still fails, reinstall OBS.
