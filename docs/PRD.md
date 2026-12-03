# PROJECT INSTANT
## Product Requirements Document (PRD)
### Real-Time Gesture-Controlled VFX Virtual Camera

**Project Type:** Desktop Application
**Primary Platform:** Windows 11
**Development Approach:** Python-based, AI-assisted development using Claude Code
**Primary Objective:** Create a real-time virtual camera application that detects human gestures and triggers cinematic visual effects on the user's live webcam feed.

---

# 1. PRODUCT VISION

Build a desktop application that transforms an ordinary webcam into an interactive visual-effects camera.

Users should be able to perform specific gestures in front of their webcam to activate cinematic effects in real time.

Example:

A user joins a Google Meet call. They show a peace sign (✌️). The application recognizes the gesture, identifies the user's body, and makes the person disintegrate into thousands of glowing particles before completely disappearing.

The other person on the call sees the effect live.

This must be a genuine real-time effect, not a prerecorded video or post-processing workflow.

# 2. CORE OBJECTIVES

1. Real-time webcam processing.
2. Accurate hand gesture recognition.
3. Human segmentation and background separation.
4. GPU-accelerated particle effects wherever supported.
5. Low-latency visual effects.
6. Virtual camera output compatible with Google Meet, Zoom and Discord.
7. A simple desktop interface for controlling effects.

# 3. TARGET PLATFORM

Primary:
- Windows 11
- Desktop and laptop webcams
- 720p and 1080p camera inputs

Hardware target:
- Intel Core i5-class processors
- 16 GB RAM
- Integrated graphics compatibility where possible
- Optional NVIDIA GPU acceleration

The application must degrade gracefully on weaker hardware.

# 4. TECHNOLOGY STACK

Use the following technologies unless a strong technical reason requires a change.

**Core application**
- Python 3.11+
- OpenCV for webcam capture and image processing
- MediaPipe for hand landmark detection and gesture recognition
- NumPy for particle calculations
- ONNX Runtime for optional optimized inference

**Human segmentation**
- MediaPipe Image Segmenter or another suitable lightweight segmentation model.
- Must produce a person mask in real time.
- Separate the person from the background accurately enough for particle effects.

**Visual effects**
- OpenGL / ModernGL for GPU-accelerated particle rendering.
- Pygame or PySide6 for application and preview rendering.
- NumPy for particle simulation.

**Virtual camera**
- OBS Virtual Camera integration or a compatible virtual camera output method.
- Ensure the processed camera feed can be selected as a camera source in conferencing applications.

**Desktop interface**
- PySide6.
- Dark, modern interface.
- Real-time camera preview.

# 5. CORE FEATURES

## 5.1 Camera Input

- Detect available webcams.
- Allow users to select their camera.
- Display a live preview.
- Support configurable resolution and FPS.
- Allow camera mirroring.
- Handle camera disconnection gracefully.

## 5.2 Gesture Recognition

Use MediaPipe Hands to detect hand landmarks.

Initial gestures:

| Gesture | Action |
|---|---|
| Peace sign | Instant Transmission |
| Open palm | Energy Shield |
| Fist | Activate Aura |
| Two hands raised | Super Saiyan Aura |

Requirements:
- Gesture detection must work continuously.
- Avoid repeatedly triggering an effect while a gesture is held.
- Add a configurable gesture cooldown.
- Allow gestures to be enabled or disabled individually.
- Support a keyboard shortcut as an alternative trigger.

## 5.3 Human Segmentation

This is a critical feature.

The application must identify the user separately from the background.

Requirements:
- Generate a person segmentation mask.
- Smooth mask edges to avoid harsh outlines.
- Reduce flickering.
- Preserve the original person's appearance.
- Support different backgrounds and lighting conditions.

The segmentation mask must be usable by the particle engine.

## 5.4 EFFECT 1: INSTANT TRANSMISSION

This is the primary effect and must be implemented first.

Trigger: Peace sign.

Animation sequence:

1. Detect peace sign.
2. Confirm gesture stability.
3. Add a subtle energy glow around the person.
4. Convert the segmented person into thousands of particles.
5. Particles scatter outward with randomized velocities.
6. Add a subtle glowing trail.
7. Gradually fade particles.
8. Leave the original background visible after the person disappears.
9. Hold the empty scene briefly.
10. Optionally reconstruct the person using reverse particle animation.

Visual direction:
- Dragon Ball Z-inspired instant transmission.
- Cinematic energy dispersion.
- Orange, golden, white and electric-blue particle variations.
- Smooth animation.
- Avoid a cheap pixelation effect.
- Make particles originate from the actual person's silhouette.

Important: This must use the live camera frame and segmentation mask, not a prerecorded character animation.

## 5.5 EFFECT 2: ENERGY AURA

Trigger: Closed fist.

- Add a glowing aura around the segmented person.
- Use animated energy particles.
- Add subtle distortion and light effects.
- Allow colour customization.
- Aura should follow the person's movement.

## 5.6 EFFECT 3: ENERGY SHIELD

Trigger: Open palm.

- Generate a translucent energy shield.
- Position it relative to the detected hand.
- Animate the shield entrance and exit.
- Add a subtle glow and energy ripple.

## 5.7 EFFECT 4: SUPER SAIYAN

Trigger: Both hands raised.

- Add an animated aura around the entire person.
- Add floating energy particles.
- Add subtle lightning-like visual elements.
- Allow different aura colours.

# 6. USER INTERFACE

Create a polished desktop application.

Main window:

**LEFT SIDEBAR**
- Home
- Camera
- Effects
- Gesture Controls
- Settings

**MAIN PREVIEW**
- Live webcam preview.
- Processed camera preview.
- Toggle between original and processed footage.

**EFFECT PANEL**
- Instant Transmission
- Energy Aura
- Energy Shield
- Super Saiyan

**BOTTOM CONTROLS**
- Start Camera
- Stop Camera
- Enable Virtual Camera
- FPS indicator
- Processing status

Design:
- Dark interface.
- Minimal, futuristic aesthetic.
- Smooth transitions.
- Rounded panels.
- Clear typography.
- Avoid unnecessary UI elements.

# 7. VIRTUAL CAMERA INTEGRATION

The application must expose the processed video feed as a virtual camera.

Expected workflow:

1. Open Project Instant.
2. Start webcam.
3. Enable an effect.
4. Enable virtual camera output.
5. Open Google Meet or Zoom.
6. Select the Project Instant / OBS Virtual Camera.
7. Perform gestures and see the effects live.

The original webcam must remain accessible.

Do not assume that simply displaying a preview makes the application compatible with conferencing software. Implement and test an actual virtual camera output path.

# 8. PERFORMANCE REQUIREMENTS

Target:
- 720p at approximately 30 FPS on supported hardware.
- 1080p where hardware allows.
- Minimize latency between gesture recognition and effect activation.
- Avoid blocking the UI during video processing.
- Use separate processing threads or an appropriate asynchronous architecture.
- Avoid unnecessary frame copies.
- Keep particle simulation GPU accelerated where possible.

If hardware cannot maintain the target FPS, provide a lower-resolution or reduced-particle fallback.

Display real-time FPS and processing latency.

# 9. APPLICATION ARCHITECTURE

Separate the project into independent modules.

Suggested structure:

```
project-instant/
│
├── main.py
├── requirements.txt
├── README.md
│
├── app/
│   ├── camera.py
│   ├── gesture_detection.py
│   ├── segmentation.py
│   ├── effect_manager.py
│   ├── virtual_camera.py
│   └── settings.py
│
├── effects/
│   ├── instant_transmission.py
│   ├── energy_aura.py
│   ├── energy_shield.py
│   └── super_saiyan.py
│
├── rendering/
│   ├── particle_engine.py
│   ├── renderer.py
│   └── shaders/
│
├── ui/
│   ├── main_window.py
│   ├── camera_view.py
│   └── effect_panel.py
│
├── assets/
│
└── tests/
```

Claude Code may modify this structure if a better architecture is justified.

# 10. DEVELOPMENT PHASES

Do not attempt to implement everything in one giant code-generation step.

**PHASE 1 — Webcam foundation**
- Build camera capture.
- Display live preview.
- Add camera selection.
- Establish stable frame processing.

**PHASE 2 — Gesture detection**
- Implement MediaPipe hand tracking.
- Recognize peace sign.
- Add gesture cooldown and activation state.
- Show detected gesture in the interface.

**PHASE 3 — Human segmentation**
- Implement person segmentation.
- Generate a clean person mask.
- Test against different backgrounds.

**PHASE 4 — Instant Transmission**
- Implement particle generation from the person's silhouette.
- Animate particle dispersion.
- Add glow and trails.
- Make the person disappear while preserving the background.
- Implement optional reverse reconstruction.

**PHASE 5 — Virtual Camera**
- Connect the processed output to OBS Virtual Camera or another compatible solution.
- Verify compatibility with Google Meet and Zoom.

**PHASE 6 — Additional effects**
- Energy Aura.
- Energy Shield.
- Super Saiyan.

**PHASE 7 — UI and optimization**
- Complete desktop interface.
- Add effect controls.
- Optimize performance.
- Add error handling.

# 11. ACCEPTANCE CRITERIA

The MVP is complete when:

1. The application opens successfully on Windows 11.
2. Webcam footage appears in real time.
3. A peace sign is reliably detected.
4. Human segmentation separates the person from the background.
5. The person transforms into particles when the gesture is detected.
6. The original background remains visible.
7. The animation runs on live footage.
8. The processed footage is accessible through a virtual camera.
9. Google Meet or Zoom can use the virtual camera.
10. The application remains stable during a normal video call.

# 12. DEVELOPMENT RULES FOR CLAUDE CODE

- Work incrementally.
- Do not generate the entire project in one response.
- First inspect the development environment and available hardware.
- Create the project structure.
- Implement one phase at a time.
- Run and test each phase before moving forward.
- Never claim a feature works without testing it.
- Keep modules independent and maintainable.
- Use CPU-compatible fallbacks.
- Do not sacrifice performance for unnecessary visual effects.
- Explain important installation requirements.
- Maintain a README with setup and troubleshooting instructions.
- Do not leave placeholder implementations for core MVP features.

# 13. MVP PRIORITY

The first release should focus exclusively on:

1. Webcam input.
2. Peace sign detection.
3. Person segmentation.
4. High-quality particle disintegration.
5. Virtual camera output.

Everything else is secondary.

**FINAL PRODUCT VISION:**

A user opens Project Instant, joins a video call, makes a peace sign, and their live video transforms into a cinematic Dragon Ball Z-style instant transmission effect.

The effect must look intentional, smooth, responsive and genuinely impressive.
