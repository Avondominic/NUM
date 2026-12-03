# Project Instant — rules for Claude Code

Real-time gesture-controlled VFX virtual camera for Windows 11.
The spec is `docs/PRD.md`. Read it before starting any phase.

## Process (PRD §12)

- Work incrementally. Never generate the whole project in one response.
- Implement **one phase at a time** (PRD §10), in order. Do not start the next phase
  until the user has confirmed the current one on their machine.
- Inspect the environment before building on assumptions: `python scripts/check_env.py`.
- Keep modules independent and maintainable.
- Do not sacrifice performance for unnecessary visual effects.
- Explain important installation requirements, and keep `README.md` current
  (setup + troubleshooting) as part of every phase.
- No placeholder implementations for core MVP features (PRD §13). A phase is either
  really implemented or not started; never stubbed and presented as done.

## Never claim a feature works

Development happens in a Linux cloud container with **no webcam, no GPU, no Windows
and no virtual camera**. The user runs everything on their Windows 11 machine.

- Never say a feature "works", "is done", or "is verified" based on reasoning or on
  tests that could not exercise the real hardware path.
- Say exactly what *was* tested here (unit tests, synthetic/recorded frames,
  headless GL) and what was *not*.
- End every phase with **exact test steps** for the user: commands to run, what to
  do in front of the camera, what they should see, and what to send back
  (console output, `env_report.json`, FPS/latency numbers, screenshots).
  Then wait for their report.

## Architecture rules

- **Modules are independent.** `app/` (capture, perception, orchestration, output),
  `effects/`, `rendering/` and `ui/` talk through small explicit interfaces (frames,
  masks, landmarks, events). No module reaches into another's internals. Effects
  never touch the camera or the UI; the UI never does frame processing.
- **CPU fallbacks for everything.** Every GPU path (ModernGL particles, compositing,
  shaders, onnxruntime) has a NumPy/OpenCV CPU equivalent, chosen at startup by
  capability detection, and switchable in settings. The app must start and run
  (degraded) with no usable OpenGL 3.3 context and without onnxruntime installed.
- **Latest-frame-wins.** Between threads, pass frames through single-slot
  "latest value" holders that overwrite. Drop stale frames; **never queue frames**.
  No unbounded `queue.Queue` of frames anywhere. Latency beats completeness.
- Processing runs off the GUI thread. The GUI only displays the latest result.
- Avoid unnecessary frame copies; reuse buffers where practical.
- Report FPS and end-to-end latency (capture timestamp → output) at runtime.
- Degrade gracefully: lower resolution / particle count when the frame budget is missed.

## Stack constraints

- Python **3.11** (64-bit), venv at `.venv/`. Versions are pinned in `requirements.txt`.
- MediaPipe: use the **Tasks API** only (`mediapipe.tasks.python.vision`:
  `GestureRecognizer`, `HandLandmarker`, `ImageSegmenter`). The legacy
  `mp.solutions` API is not used (mediapipe 1.x doesn't ship it).
- OpenCV: install **`opencv-contrib-python` only**. mediapipe depends on it, and having
  `opencv-python` installed alongside it breaks `cv2`.
- Virtual camera: `pyvirtualcam` with `backend="obs"` on Windows (requires OBS Studio
  installed; OBS itself need not be running).
- Model files (`.task`, `.tflite`) live in `assets/models/`.

## Conventions

- Git: develop on the session's assigned branch; commit per phase with a clear message.
- Tests go in `tests/` and must run headless (no camera, no display), using recorded
  or synthetic frames.
