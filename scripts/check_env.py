#!/usr/bin/env python3
"""Project Instant environment check.

Reports everything the app depends on:
  * OS / Windows version and build
  * Python interpreters available (and the one running this script)
  * CPU, RAM
  * GPU(s), driver versions, VRAM
  * OpenGL version actually obtainable from Python (via moderngl)
  * Connected webcams, and which resolutions/frame rates they really deliver
  * OBS Virtual Camera registration, and a live pyvirtualcam open/send test
  * Installed package versions vs. requirements.txt pins

Standard library only, so it runs before the venv exists. Sections that need a
package (OpenGL, camera, virtual-camera probes) are skipped with a hint when the
package is missing. Run it again from inside the venv for the full report.

Each hardware probe runs in a child process with a timeout, so a hung camera or
a crashing GL driver cannot take the whole report down.

Usage:
    python scripts/check_env.py                 # full report
    python scripts/check_env.py --no-camera     # don't open webcams (camera light stays off)
    python scripts/check_env.py --no-vcam       # don't start the virtual camera
    python scripts/check_env.py --json out.json # report path (default: env_report.json)
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

IS_WIN = sys.platform == "win32"
ROOT = Path(__file__).resolve().parent.parent

# DirectShow filter CLSID that OBS Studio registers for its virtual camera.
# pyvirtualcam's 'obs' backend checks exactly this key
# (pyvirtualcam/native_windows_obs/virtual_output.h).
OBS_VCAM_CLSID = "{A3FCE0F5-3493-419F-958A-ABA1250EC20B}"
# CLSID_VideoInputDeviceCategory: software (filter-based) capture devices are
# registered under ...\CLSID\{this}\Instance.
DSHOW_VIDEO_INPUT_CATEGORY = "{860BB310-5D01-11D0-BD3B-00A0C911CE86}"
# Device setup class for display adapters.
DISPLAY_CLASS_KEY = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"

MIN_GL = (3, 3)  # moderngl requires an OpenGL 3.3 core context.
TARGET_PY = (3, 11)


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def run(cmd: list[str], timeout: float = 20) -> tuple[int, str, str]:
    """Run a command; never raises. Returns (returncode, stdout, stderr)."""
    try:
        p = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout,
            encoding="utf-8", errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return p.returncode, p.stdout.strip(), p.stderr.strip()
    except FileNotFoundError:
        return 127, "", f"not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, "", f"timed out after {timeout}s"
    except Exception as e:  # noqa: BLE001
        return 1, "", repr(e)


def powershell_json(script: str, timeout: float = 30) -> list[dict] | None:
    """Run a PowerShell snippet that ends in ConvertTo-Json; always return a list."""
    exe = shutil.which("powershell") or shutil.which("pwsh")
    if not exe:
        return None
    rc, out, _ = run([exe, "-NoProfile", "-NonInteractive", "-Command", script], timeout)
    if rc != 0 or not out:
        return None
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, list) else [data]


def reg_get(root, path: str, name: str | None = ""):
    """Read a registry value (Windows only). Returns None if missing."""
    if not IS_WIN:
        return None
    import winreg
    for view in (winreg.KEY_WOW64_64KEY, 0):
        try:
            with winreg.OpenKey(root, path, 0, winreg.KEY_READ | view) as k:
                return winreg.QueryValueEx(k, name)[0]
        except OSError:
            continue
    return None


def reg_subkeys(root, path: str) -> list[str]:
    if not IS_WIN:
        return []
    import winreg
    try:
        with winreg.OpenKey(root, path, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            out, i = [], 0
            while True:
                try:
                    out.append(winreg.EnumKey(k, i))
                    i += 1
                except OSError:
                    return out
    except OSError:
        return []


def run_probe(name: str, args: list[str], timeout: float) -> dict:
    """Re-invoke this script in probe mode in a child process; parse its JSON."""
    cmd = [sys.executable, str(Path(__file__).resolve()), "--_probe", name, *args]
    rc, out, err = run(cmd, timeout=timeout)
    last = out.splitlines()[-1] if out else ""
    try:
        return json.loads(last)
    except json.JSONDecodeError:
        return {"ok": False, "error": err or f"probe exited with code {rc}", "stdout": out[-2000:]}


# --------------------------------------------------------------------------- #
# sections
# --------------------------------------------------------------------------- #
def check_os() -> dict:
    info = {
        "system": platform.system(),
        "release": platform.release(),
        "version": platform.version(),
        "machine": platform.machine(),
    }
    if IS_WIN:
        import winreg
        cv = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
        build = reg_get(winreg.HKEY_LOCAL_MACHINE, cv, "CurrentBuild")
        ubr = reg_get(winreg.HKEY_LOCAL_MACHINE, cv, "UBR")
        build_n = int(build) if build and str(build).isdigit() else 0
        # ProductName still says "Windows 10" on Windows 11; the build number is authoritative.
        info.update(
            product_name_registry=reg_get(winreg.HKEY_LOCAL_MACHINE, cv, "ProductName"),
            edition=reg_get(winreg.HKEY_LOCAL_MACHINE, cv, "EditionID"),
            display_version=reg_get(winreg.HKEY_LOCAL_MACHINE, cv, "DisplayVersion"),
            build=f"{build}.{ubr}" if ubr is not None else build,
            windows=11 if build_n >= 22000 else (10 if build_n >= 10240 else None),
        )
    return info


def check_python() -> dict:
    cur = {
        "version": platform.python_version(),
        "implementation": platform.python_implementation(),
        "bits": 64 if sys.maxsize > 2**32 else 32,
        "executable": sys.executable,
        "in_venv": sys.prefix != getattr(sys, "base_prefix", sys.prefix),
        "windows_store_python": "WindowsApps" in sys.executable,
    }
    found: list[dict] = []
    if IS_WIN and shutil.which("py"):
        rc, out, _ = run(["py", "-0p"])
        for line in out.splitlines():
            # e.g. " -V:3.11 *        C:\Python311\python.exe"  or  " -3.11-64 C:\..."
            m = re.match(r"\s*-V?:?([\w.\-]+)\s*\*?\s+(.+)$", line)
            if m:
                found.append({"tag": m.group(1), "path": m.group(2).strip(), "via": "py launcher"})
    seen = {f["path"].lower() for f in found}
    names = ["python", "python3"] + [f"python3.{m}" for m in range(9, 15)]
    for n in names:
        p = shutil.which(n)
        if p and p.lower() not in seen:
            rc, out, _ = run([p, "-c", "import sys,platform;print(platform.python_version(), 64 if sys.maxsize>2**32 else 32)"], 10)
            if rc == 0 and out:
                ver, bits = out.split()
                found.append({"tag": f"{ver}-{bits}", "path": p, "via": "PATH"})
                seen.add(p.lower())
    has_311 = any(re.match(r"3\.11", f["tag"]) for f in found) or cur["version"].startswith("3.11.")
    return {"current": cur, "available": found, "has_3_11": has_311}


def check_cpu_ram() -> dict:
    info: dict = {"logical_cores": os.cpu_count(), "cpu": platform.processor()}
    if IS_WIN:
        import ctypes
        import winreg
        name = reg_get(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString")
        if name:
            info["cpu"] = name.strip()

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        ms = MEMORYSTATUSEX()
        ms.dwLength = ctypes.sizeof(ms)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
            info["ram_gb"] = round(ms.ullTotalPhys / 2**30, 1)
    elif Path("/proc/meminfo").exists():
        m = re.search(r"MemTotal:\s+(\d+)", Path("/proc/meminfo").read_text())
        if m:
            info["ram_gb"] = round(int(m.group(1)) / 2**20, 1)
        cpu = re.search(r"model name\s*:\s*(.+)", Path("/proc/cpuinfo").read_text()) if Path("/proc/cpuinfo").exists() else None
        if cpu:
            info["cpu"] = cpu.group(1).strip()
    return info


def check_gpus() -> dict:
    gpus: list[dict] = []
    if IS_WIN:
        rows = powershell_json(
            "Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion, "
            "@{n='DriverDate';e={if($_.DriverDate){$_.DriverDate.ToString('yyyy-MM-dd')}}}, "
            "VideoProcessor, Status, CurrentHorizontalResolution, CurrentVerticalResolution, "
            "CurrentRefreshRate, AdapterCompatibility | ConvertTo-Json -Depth 2"
        ) or []
        # Win32_VideoController.AdapterRAM is a uint32 and caps at 4 GB; the driver's
        # registry key carries the real 64-bit size.
        import winreg
        vram: dict[str, int] = {}
        for sub in reg_subkeys(winreg.HKEY_LOCAL_MACHINE, DISPLAY_CLASS_KEY):
            if not sub.isdigit():
                continue
            key = f"{DISPLAY_CLASS_KEY}\\{sub}"
            desc = reg_get(winreg.HKEY_LOCAL_MACHINE, key, "DriverDesc")
            size = reg_get(winreg.HKEY_LOCAL_MACHINE, key, "HardwareInformation.qwMemorySize")
            if size is None:
                size = reg_get(winreg.HKEY_LOCAL_MACHINE, key, "HardwareInformation.MemorySize")
            if isinstance(size, bytes):
                size = int.from_bytes(size, "little")
            if desc and isinstance(size, int):
                vram[desc] = size
        for r in rows:
            name = r.get("Name") or "?"
            gpus.append({
                "name": name,
                "vendor": r.get("AdapterCompatibility"),
                "driver_version": r.get("DriverVersion"),
                "driver_date": r.get("DriverDate"),
                "vram_gb": round(vram[name] / 2**30, 1) if name in vram else None,
                "status": r.get("Status"),
                "display_mode": (f"{r.get('CurrentHorizontalResolution')}x{r.get('CurrentVerticalResolution')}"
                                 f"@{r.get('CurrentRefreshRate')}Hz" if r.get("CurrentHorizontalResolution") else None),
            })
    elif shutil.which("lspci"):
        rc, out, _ = run(["lspci"])
        for line in out.splitlines():
            if re.search(r"VGA|3D controller|Display controller", line):
                gpus.append({"name": line.split(": ", 1)[-1]})

    nvidia = None
    if shutil.which("nvidia-smi"):
        rc, out, _ = run(["nvidia-smi", "--query-gpu=name,driver_version,memory.total",
                          "--format=csv,noheader"])
        if rc == 0:
            rc2, out2, _ = run(["nvidia-smi"])
            cuda = re.search(r"CUDA Version:\s*([\d.]+)", out2 or "")
            nvidia = {"gpus": [l.strip() for l in out.splitlines() if l.strip()],
                      "cuda_driver_api": cuda.group(1) if cuda else None}
    return {"adapters": gpus, "nvidia_smi": nvidia}


def check_opengl() -> dict:
    try:
        import moderngl  # noqa: F401
    except ImportError:
        return {"ok": None, "skipped": "moderngl not installed (run inside the venv)"}
    return run_probe("gl", [], timeout=30)


def check_cameras(skip_probe: bool, max_index: int) -> dict:
    out: dict = {"pnp_devices": [], "directshow_software_devices": [], "ffmpeg_dshow_names": None}
    if IS_WIN:
        rows = powershell_json(
            "Get-PnpDevice -PresentOnly -Class Camera,Image -ErrorAction SilentlyContinue | "
            "Select-Object FriendlyName, Status, Class, InstanceId | ConvertTo-Json -Depth 2"
        ) or []
        out["pnp_devices"] = [{"name": r.get("FriendlyName"), "status": r.get("Status"),
                               "class": r.get("Class"), "instance_id": r.get("InstanceId")} for r in rows]
        import winreg
        inst = rf"CLSID\{DSHOW_VIDEO_INPUT_CATEGORY}\Instance"
        for sub in reg_subkeys(winreg.HKEY_CLASSES_ROOT, inst):
            fn = reg_get(winreg.HKEY_CLASSES_ROOT, rf"{inst}\{sub}", "FriendlyName")
            out["directshow_software_devices"].append({"name": fn, "clsid": sub})
        # ffmpeg (if present) gives exact DirectShow names in OpenCV CAP_DSHOW index order.
        if shutil.which("ffmpeg"):
            rc, so, se = run(["ffmpeg", "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"], 20)
            names = re.findall(r'"([^"]+)"\s*\(video\)', se + so)
            out["ffmpeg_dshow_names"] = names
    else:
        out["v4l_devices"] = sorted(str(p) for p in Path("/dev").glob("video*"))

    if skip_probe:
        out["probe"] = {"ok": None, "skipped": "--no-camera"}
        return out
    try:
        import cv2  # noqa: F401
    except ImportError:
        out["probe"] = {"ok": None, "skipped": "opencv not installed (run inside the venv)"}
        return out
    out["probe"] = run_probe("camera", [str(max_index)], timeout=40 + 25 * (max_index + 1))
    return out


def check_obs(skip_vcam: bool) -> dict:
    info: dict = {"vcam_registered": None, "vcam_dll": None, "obs_installed": None,
                  "obs_version": None, "obs_path": None}
    if IS_WIN:
        import winreg
        clsid = rf"CLSID\{OBS_VCAM_CLSID}"
        name = reg_get(winreg.HKEY_CLASSES_ROOT, clsid, "")
        dll = reg_get(winreg.HKEY_CLASSES_ROOT, rf"{clsid}\InprocServer32", "")
        info["vcam_registered"] = name is not None or dll is not None
        info["vcam_name"] = name
        info["vcam_dll"] = dll
        info["vcam_dll_exists"] = bool(dll) and Path(os.path.expandvars(dll)).exists()
        info["obs_path"] = reg_get(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\OBS Studio", "")
        for base in (r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
                     r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"):
            ver = reg_get(winreg.HKEY_LOCAL_MACHINE, rf"{base}\OBS Studio", "DisplayVersion")
            if ver:
                info["obs_version"] = ver
                break
        info["obs_installed"] = bool(info["obs_path"] or info["obs_version"])
    else:
        info["note"] = "OBS Virtual Camera registry check is Windows-only."

    if skip_vcam:
        info["live_test"] = {"ok": None, "skipped": "--no-vcam"}
        return info
    try:
        import pyvirtualcam  # noqa: F401
    except ImportError:
        info["live_test"] = {"ok": None, "skipped": "pyvirtualcam not installed (run inside the venv)"}
        return info
    info["live_test"] = run_probe("vcam", [], timeout=30)
    return info


def parse_pins(path: Path) -> dict[str, str]:
    pins: dict[str, str] = {}
    if not path.exists():
        return pins
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        m = re.match(r"^([A-Za-z0-9_.\-]+)==([^\s;]+)", line)
        if m:
            pins[m.group(1)] = m.group(2)
    return pins


def check_packages() -> dict:
    from importlib import metadata

    def ver(name: str) -> str | None:
        try:
            return metadata.version(name)
        except metadata.PackageNotFoundError:
            return None

    pins = parse_pins(ROOT / "requirements.txt")
    optional = parse_pins(ROOT / "requirements-optional.txt")
    rows = []
    for name, want in {**pins, **optional}.items():
        have = ver(name)
        rows.append({"package": name, "pinned": want, "installed": have,
                     "optional": name not in pins, "match": have == want})
    cv_variants = [n for n in ("opencv-python", "opencv-contrib-python",
                               "opencv-python-headless", "opencv-contrib-python-headless") if ver(n)]
    return {"packages": rows, "opencv_variants_installed": cv_variants,
            "opencv_conflict": len(cv_variants) > 1}


# --------------------------------------------------------------------------- #
# probes (run in a child process; print one JSON line)
# --------------------------------------------------------------------------- #
def probe_gl() -> dict:
    import moderngl
    errors = []
    for kwargs in ({}, {"backend": "egl"}):
        try:
            ctx = moderngl.create_standalone_context(require=330, **kwargs)
            info = ctx.info
            res = {
                "ok": True,
                "backend": kwargs.get("backend", "default"),
                "vendor": info.get("GL_VENDOR"),
                "renderer": info.get("GL_RENDERER"),
                "version": info.get("GL_VERSION"),
                "glsl": ctx.version_code,
                "max_texture_size": info.get("GL_MAX_TEXTURE_SIZE"),
            }
            # Prove we can render and read back, which the app needs to feed the virtual camera.
            fbo = ctx.simple_framebuffer((64, 64))
            fbo.use()
            fbo.clear(0.25, 0.5, 0.75, 1.0)
            px = fbo.read(components=3)[:3]
            res["readback_ok"] = list(px) == [64, 128, 191] or list(px) == [64, 128, 192]
            sw = re.search(r"llvmpipe|softpipe|swrast|Microsoft Basic Render|GDI Generic",
                           f"{res['renderer']}", re.I)
            res["software_renderer"] = bool(sw)
            ctx.release()
            return res
        except Exception as e:  # noqa: BLE001
            errors.append(f"{kwargs or 'default'}: {e}")
    return {"ok": False, "error": " | ".join(errors)}


def probe_camera(max_index: int) -> dict:
    os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
    os.environ.setdefault("OPENCV_VIDEOIO_DEBUG", "0")
    import cv2

    if IS_WIN:
        backends = [("DSHOW", cv2.CAP_DSHOW), ("MSMF", cv2.CAP_MSMF)]
    elif sys.platform.startswith("linux"):
        backends = [("V4L2", cv2.CAP_V4L2)]
    else:
        backends = [("ANY", cv2.CAP_ANY)]

    def fourcc_str(v: float) -> str:
        v = int(v)
        s = "".join(chr((v >> 8 * i) & 0xFF) for i in range(4))
        return s if s.isprintable() and s.strip() else str(v)

    def measure(cap, seconds: float = 1.5) -> tuple[int, int, float]:
        for _ in range(5):  # let exposure / format switch settle
            cap.read()
        n, t0, shape = 0, time.perf_counter(), (0, 0)
        while time.perf_counter() - t0 < seconds:
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            shape = frame.shape[:2]
            n += 1
        dt = time.perf_counter() - t0
        return shape[1], shape[0], round(n / dt, 1) if dt > 0 and n else 0.0

    results = []
    for bi, (bname, bid) in enumerate(backends):
        misses = 0
        for idx in range(max_index + 1):
            t0 = time.perf_counter()
            cap = cv2.VideoCapture(idx, bid)
            opened = cap.isOpened()
            open_s = round(time.perf_counter() - t0, 2)
            if not opened:
                cap.release()
                misses += 1
                if misses >= 2:
                    break
                continue
            misses = 0
            entry = {"backend": bname, "index": idx, "open_seconds": open_s,
                     "default": None, "modes": []}
            ok, frame = cap.read()
            entry["default"] = {
                "frame_ok": bool(ok),
                "width": frame.shape[1] if ok else int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                "height": frame.shape[0] if ok else int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
                "fourcc": fourcc_str(cap.get(cv2.CAP_PROP_FOURCC)),
                "fps_reported": cap.get(cv2.CAP_PROP_FPS),
            }
            if bi == 0 and ok:  # full mode test on the primary backend only
                for w, h in ((1280, 720), (1920, 1080)):
                    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
                    cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
                    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
                    cap.set(cv2.CAP_PROP_FPS, 30)
                    aw, ah, fps = measure(cap)
                    entry["modes"].append({
                        "requested": f"{w}x{h}@30 MJPG", "actual": f"{aw}x{ah}",
                        "fourcc": fourcc_str(cap.get(cv2.CAP_PROP_FOURCC)),
                        "measured_fps": fps, "exact": (aw, ah) == (w, h),
                    })
            cap.release()
            results.append(entry)
    return {"ok": any(r["default"]["frame_ok"] for r in results), "devices": results}


def probe_vcam() -> dict:
    import numpy as np
    import pyvirtualcam
    kwargs = {"backend": "obs"} if IS_WIN else {}
    try:
        with pyvirtualcam.Camera(width=1280, height=720, fps=30, **kwargs) as cam:
            frame = np.zeros((720, 1280, 3), np.uint8)
            t0 = time.perf_counter()
            for i in range(30):
                frame[:] = (i * 8) % 256
                cam.send(frame)
                cam.sleep_until_next_frame()
            dt = time.perf_counter() - t0
            return {"ok": True, "backend": cam.backend, "device": cam.device,
                    "sent_frames": 30, "achieved_fps": round(30 / dt, 1)}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


# --------------------------------------------------------------------------- #
# report
# --------------------------------------------------------------------------- #
def verdicts(r: dict) -> list[tuple[str, str]]:
    v: list[tuple[str, str]] = []
    add = lambda lvl, msg: v.append((lvl, msg))  # noqa: E731

    os_ = r["os"]
    if not IS_WIN:
        add("WARN", f"Not Windows ({os_['system']}). Target is Windows 11; hardware results here are not representative.")
    elif os_.get("windows") == 11:
        add("OK", f"Windows 11 {os_.get('display_version') or ''} build {os_.get('build')}")
    else:
        add("WARN", f"Windows build {os_.get('build')} is not Windows 11 (target platform).")

    py = r["python"]
    cur = py["current"]
    if py["has_3_11"]:
        add("OK", "Python 3.11 available")
    else:
        add("FAIL", "Python 3.11 not found. Install 64-bit CPython 3.11 from python.org.")
    if cur["bits"] != 64:
        add("FAIL", "Running a 32-bit Python; mediapipe/moderngl need 64-bit.")
    if cur["windows_store_python"]:
        add("WARN", "Running the Microsoft Store Python; prefer the python.org installer (sandboxing quirks).")
    if not cur["in_venv"]:
        add("INFO", "Not running inside a venv; package/GL/camera/vcam checks need the venv.")

    ram = r["cpu_ram"].get("ram_gb")
    if ram is not None and ram < 8:
        add("WARN", f"Only {ram} GB RAM; expect to need reduced resolution/particle counts.")

    gl = r["opengl"]
    if gl.get("ok"):
        m = re.match(r"(\d+)\.(\d+)", gl.get("version") or "")
        glv = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
        if glv >= MIN_GL:
            add("OK", f"OpenGL {gl['version']} on {gl['renderer']}")
        else:
            add("FAIL", f"OpenGL {gl.get('version')} < 3.3 required by moderngl; GPU path unavailable (CPU fallback only).")
        if gl.get("software_renderer"):
            add("WARN", f"OpenGL is a software renderer ({gl['renderer']}); GPU particles will be slow. Update GPU drivers.")
        if not gl.get("readback_ok"):
            add("WARN", "GL framebuffer readback returned unexpected pixels.")
        nvidia = r["gpus"].get("nvidia_smi")
        if nvidia and "nvidia" not in (gl.get("renderer") or "").lower():
            add("INFO", "NVIDIA GPU present but Python's GL context is on another adapter. "
                        "Set python.exe to 'High performance' in Windows Settings > Display > Graphics if you want the dGPU.")
    elif gl.get("ok") is False:
        add("FAIL", f"Could not create an OpenGL 3.3 context: {gl.get('error')}")
    else:
        add("INFO", f"OpenGL: {gl.get('skipped')}")

    cams = r["cameras"]
    probe = cams.get("probe", {})
    if probe.get("ok"):
        prim = [d for d in probe["devices"] if d["modes"]]
        for d in prim:
            m720 = next((m for m in d["modes"] if m["requested"].startswith("1280x720")), None)
            if m720 and m720["exact"] and m720["measured_fps"] >= 25:
                add("OK", f"Camera {d['backend']}#{d['index']}: 720p at {m720['measured_fps']} fps")
            elif m720:
                add("WARN", f"Camera {d['backend']}#{d['index']}: 720p request gave {m720['actual']} at "
                            f"{m720['measured_fps']} fps (lighting can cap fps; retry in a bright room)")
    elif probe.get("ok") is False and probe.get("error"):
        add("FAIL", f"Camera probe crashed: {probe['error']}")
    elif probe.get("ok") is False:
        add("FAIL", "No camera produced a frame. Check it isn't in use by another app and that "
                    "Settings > Privacy & security > Camera allows desktop apps.")
    else:
        add("INFO", f"Camera probe: {probe.get('skipped')}")

    obs = r["obs"]
    if IS_WIN:
        if obs["vcam_registered"] and obs.get("vcam_dll_exists"):
            add("OK", f"OBS Virtual Camera registered (OBS {obs.get('obs_version') or '?'})")
        elif obs["vcam_registered"]:
            add("WARN", "OBS Virtual Camera CLSID registered but its DLL is missing. Reinstall OBS Studio.")
        else:
            add("FAIL", "OBS Virtual Camera not registered. Install OBS Studio (>= 26.1) from obsproject.com.")
    lt = obs.get("live_test", {})
    if lt.get("ok"):
        add("OK", f"pyvirtualcam opened '{lt['device']}' and streamed 30 frames at {lt['achieved_fps']} fps")
    elif lt.get("ok") is False:
        add("FAIL", f"pyvirtualcam could not start: {lt.get('error')}")
    else:
        add("INFO", f"Virtual camera live test: {lt.get('skipped')}")

    pk = r["packages"]
    if pk["opencv_conflict"]:
        add("FAIL", f"Multiple OpenCV wheels installed {pk['opencv_variants_installed']}; "
                    "uninstall all and reinstall requirements.txt.")
    missing = [p["package"] for p in pk["packages"] if not p["optional"] and not p["installed"]]
    wrong = [f"{p['package']} {p['installed']} (want {p['pinned']})" for p in pk["packages"]
             if p["installed"] and not p["match"]]
    if cur["in_venv"]:
        if missing:
            add("FAIL", f"Missing packages: {', '.join(missing)}")
        if wrong:
            add("WARN", f"Version mismatch: {'; '.join(wrong)}")
        if not missing and not wrong:
            add("OK", "All pinned packages installed at the pinned versions")
    return v


def print_report(r: dict) -> None:
    def h(t: str) -> None:
        print(f"\n== {t} " + "=" * max(0, 66 - len(t)))

    def kv(k: str, val) -> None:
        if val not in (None, "", [], {}):
            print(f"  {k:<22} {val}")

    print("Project Instant - environment check")
    print(f"  generated {r['generated']}")

    h("Operating system")
    o = r["os"]
    if IS_WIN:
        kv("Windows", o.get("windows"))
        kv("Version", o.get("display_version"))
        kv("Build", o.get("build"))
        kv("Edition", o.get("edition"))
    else:
        kv("System", f"{o['system']} {o['release']}")
    kv("Arch", o["machine"])

    h("Python")
    c = r["python"]["current"]
    kv("Running", f"{c['implementation']} {c['version']} {c['bits']}-bit")
    kv("Executable", c["executable"])
    kv("In venv", c["in_venv"])
    for f in r["python"]["available"]:
        kv(f"  {f['via']}", f"{f['tag']:<12} {f['path']}")

    h("CPU / RAM")
    kv("CPU", r["cpu_ram"].get("cpu"))
    kv("Logical cores", r["cpu_ram"].get("logical_cores"))
    kv("RAM (GB)", r["cpu_ram"].get("ram_gb"))

    h("GPU")
    if not r["gpus"]["adapters"]:
        print("  (no adapters found)")
    for g in r["gpus"]["adapters"]:
        print(f"  - {g['name']}")
        kv("    driver", f"{g.get('driver_version') or ''} {('(' + g['driver_date'] + ')') if g.get('driver_date') else ''}".strip())
        kv("    VRAM (GB)", g.get("vram_gb"))
        kv("    display", g.get("display_mode"))
    if r["gpus"]["nvidia_smi"]:
        for l in r["gpus"]["nvidia_smi"]["gpus"]:
            kv("nvidia-smi", l)
        kv("CUDA (driver)", r["gpus"]["nvidia_smi"]["cuda_driver_api"])

    h("OpenGL (via moderngl)")
    gl = r["opengl"]
    if gl.get("ok"):
        for k in ("version", "renderer", "vendor", "glsl", "max_texture_size", "backend", "readback_ok", "software_renderer"):
            kv(k, gl.get(k))
    else:
        print(f"  {gl.get('skipped') or gl.get('error')}")

    h("Cameras")
    cams = r["cameras"]
    for d in cams.get("pnp_devices", []):
        print(f"  PnP: {d['name']}  [{d['class']}, {d['status']}]")
    for d in cams.get("directshow_software_devices", []):
        print(f"  DirectShow software device: {d['name']}")
    if cams.get("ffmpeg_dshow_names"):
        for i, n in enumerate(cams["ffmpeg_dshow_names"]):
            print(f"  DSHOW index {i}: {n}")
    for p in cams.get("v4l_devices", []):
        print(f"  V4L: {p}")
    probe = cams.get("probe", {})
    if probe.get("devices"):
        for d in probe["devices"]:
            df = d["default"]
            print(f"  {d['backend']}#{d['index']}: opened in {d['open_seconds']}s, default "
                  f"{df['width']}x{df['height']} {df['fourcc']} (frame {'ok' if df['frame_ok'] else 'FAILED'})")
            for m in d["modes"]:
                print(f"      {m['requested']:<20} -> {m['actual']:<10} {m['fourcc']:<5} {m['measured_fps']:>5} fps measured")
    elif probe:
        msg = probe.get("skipped") or probe.get("error") or "no camera could be opened on any backend"
        print(f"  probe: {msg}")

    h("OBS Virtual Camera")
    obs = r["obs"]
    for k in ("obs_installed", "obs_version", "obs_path", "vcam_registered", "vcam_name", "vcam_dll", "vcam_dll_exists", "note"):
        kv(k, obs.get(k))
    lt = obs.get("live_test", {})
    if lt.get("ok"):
        kv("live test", f"OK - device '{lt['device']}', backend {lt['backend']}, {lt['achieved_fps']} fps")
    else:
        kv("live test", lt.get("skipped") or lt.get("error"))

    h("Packages (vs requirements pins)")
    for p in r["packages"]["packages"]:
        mark = "ok" if p["match"] else ("--" if not p["installed"] else "!!")
        opt = " (optional)" if p["optional"] else ""
        print(f"  [{mark}] {p['package']:<24} pinned {p['pinned']:<12} installed {p['installed'] or '-'}{opt}")

    h("Summary")
    for lvl, msg in r["verdicts"]:
        print(f"  [{lvl:<4}] {msg}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-camera", action="store_true", help="don't open webcams")
    ap.add_argument("--no-vcam", action="store_true", help="don't start the virtual camera")
    ap.add_argument("--max-camera-index", type=int, default=5)
    ap.add_argument("--json", default=str(ROOT / "env_report.json"), help="where to write the JSON report")
    ap.add_argument("--_probe", help=argparse.SUPPRESS)
    ap.add_argument("probe_args", nargs="*", help=argparse.SUPPRESS)
    a = ap.parse_args()

    if a._probe:
        try:
            if a._probe == "gl":
                res = probe_gl()
            elif a._probe == "camera":
                res = probe_camera(int(a.probe_args[0]) if a.probe_args else 5)
            elif a._probe == "vcam":
                res = probe_vcam()
            else:
                res = {"ok": False, "error": f"unknown probe {a._probe}"}
        except Exception as e:  # noqa: BLE001
            res = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        print(json.dumps(res, default=str))
        return 0

    print("Checking environment (camera and virtual-camera probes take ~30s)...", flush=True)
    report = {
        "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "os": check_os(),
        "python": check_python(),
        "cpu_ram": check_cpu_ram(),
        "gpus": check_gpus(),
        "opengl": check_opengl(),
        "cameras": check_cameras(a.no_camera, a.max_camera_index),
        "obs": check_obs(a.no_vcam),
        "packages": check_packages(),
    }
    report["verdicts"] = verdicts(report)
    print_report(report)
    try:
        Path(a.json).write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
        print(f"\nJSON report written to {a.json}")
    except OSError as e:
        print(f"\nCould not write JSON report: {e}")
    return 1 if any(lvl == "FAIL" for lvl, _ in report["verdicts"]) else 0


if __name__ == "__main__":
    sys.exit(main())
