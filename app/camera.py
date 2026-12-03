"""Webcam capture on a dedicated thread. Phase 1.

Owns device enumeration, open/close, resolution/FPS/mirroring and reconnect.
Publishes frames through a latest-frame-wins slot: a slow consumer gets the
newest frame and older ones are dropped, never queued.
"""
