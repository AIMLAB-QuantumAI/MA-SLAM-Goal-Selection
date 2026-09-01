"""probe_isaac_env.py -- TERRA T1: probe the Isaac execution environment (V-01, V-02, V-06).

Records, by actual execution:
  * V-01  Isaac Lab / Isaac Sim / torch / gymnasium versions + interpreter path
  * V-02  GPU model, VRAM, CUDA device count
  * V-06  whether a headless Isaac app boots, and whether a headless PNG capture succeeds

Every probe is wrapped in try/except: a failure is recorded (with its error string) and the
next probe still runs. Results are written as JSON (default:
``docs/agents/logs/TERRA/isaac_env.json``). The JSON is written once BEFORE the app-boot
attempt (so a boot hang still leaves the version/GPU facts on disk) and again after.

Design constraints (see repo CLAUDE.md / AGENT_PREAMBLE):
  * Isaac imports are DEFERRED -- never at module import time -- so ``--help`` and
    ``python -m py_compile`` work on ANY interpreter, with or without Isaac installed.
  * stdout is ASCII-only (the console is cp949; non-ASCII raises UnicodeEncodeError).
  * If the app is booted, the process hard-exits with ``os._exit(0)`` after writing JSON,
    because GUI ``simulation_app.close()`` can hang for minutes (repo convention).

Usage (needs the Isaac interpreter):
    conda activate env_isaaclab
    python isaac_marl\\tools\\probe_isaac_env.py                # full probe incl. headless app boot
    python isaac_marl\\tools\\probe_isaac_env.py --no-app       # versions/GPU only, no app boot
    python isaac_marl\\tools\\probe_isaac_env.py --gui          # boot GUI instead of headless
"""
from __future__ import annotations

import argparse
import json
import platform
import sys
import time
import traceback
from pathlib import Path

# This file lives at isaac_marl/tools/probe_isaac_env.py -> repo root is parents[2].
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = REPO_ROOT / "docs" / "agents" / "logs" / "TERRA" / "isaac_env.json"

# Candidate distribution package names to look up via importlib.metadata (no import/app needed).
_PKG_CANDIDATES = [
    "isaaclab",
    "isaacsim",
    "isaacsim-app",
    "isaacsim.simulation_app",
    "omniisaacgymenvs",
    "torch",
    "gymnasium",
    "gym",
    "skrl",
    "numpy",
    "warp-lang",
]


def _log(msg: str) -> None:
    """ASCII-only progress line to stdout (cp949 console safe)."""
    try:
        print("[probe] " + msg, flush=True)
    except Exception:
        pass


def _err(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}"


# --------------------------------------------------------------------------------------------------
# Individual probe sections. Each returns a plain dict; callers wrap in try/except.
# --------------------------------------------------------------------------------------------------
def probe_platform() -> dict:
    return {
        "system": platform.system(),
        "release": platform.release(),
        "version": platform.version(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "node": platform.node(),
    }


def probe_interpreter() -> dict:
    return {
        "python_version": sys.version.split()[0],
        "python_full": sys.version.replace("\n", " "),
        "executable": sys.executable,
        "prefix": sys.prefix,
        "maxsize_64bit": sys.maxsize > 2**32,
    }


def probe_packages() -> dict:
    """Distribution versions via importlib.metadata -- reads metadata only, no imports, no app."""
    import importlib.metadata as md

    out: dict = {}
    for name in _PKG_CANDIDATES:
        try:
            out[name] = md.version(name)
        except Exception as exc:  # noqa: BLE001 -- record every miss
            out[name] = "MISSING:" + type(exc).__name__
    return out


def probe_torch_cuda() -> dict:
    """torch + CUDA device inventory (V-02)."""
    import torch

    out: dict = {
        "torch_version": torch.__version__,
        "torch_cuda_build": torch.version.cuda,
        "cuda_available": bool(torch.cuda.is_available()),
        "device_count": 0,
        "devices": [],
    }
    if torch.cuda.is_available():
        out["device_count"] = torch.cuda.device_count()
        out["cudnn_version"] = torch.backends.cudnn.version()
        for i in range(torch.cuda.device_count()):
            p = torch.cuda.get_device_properties(i)
            out["devices"].append(
                {
                    "index": i,
                    "name": p.name,
                    "vram_gb": round(p.total_memory / 1024**3, 2),
                    "capability": f"{p.major}.{p.minor}",
                    "multi_processor_count": p.multi_processor_count,
                }
            )
    return out


def probe_app_boot(headless: bool, enable_cameras: bool, device: str | None,
                   capture: bool, out_png: Path) -> dict:
    """V-06: boot the Isaac app; optionally attempt a headless PNG capture.

    Returns a dict describing boot success/time and (if capture) whether a PNG was written,
    with the exact error if it failed. Never re-raises: all failures are captured into the dict.
    """
    section: dict = {
        "attempted": True,
        "headless": headless,
        "enable_cameras": enable_cameras,
        "device": device,
        "booted": False,
        "boot_seconds": None,
        "isaaclab_version_attr": None,
        "isaacsim_version": None,
        "capture_attempted": bool(capture),
        "capture_succeeded": None,
        "capture_path": None,
        "capture_error": None,
        "errors": [],
    }

    app = None
    t0 = time.time()
    try:
        from isaaclab.app import AppLauncher

        kwargs: dict = {"headless": headless, "enable_cameras": enable_cameras}
        if device:
            kwargs["device"] = device
        _log(f"launching AppLauncher({kwargs}) ...")
        app_launcher = AppLauncher(**kwargs)
        app = app_launcher.app
        section["booted"] = True
        section["boot_seconds"] = round(time.time() - t0, 1)
        _log(f"app up in {section['boot_seconds']}s")
    except Exception as exc:  # noqa: BLE001
        section["boot_seconds"] = round(time.time() - t0, 1)
        section["errors"].append("boot: " + _err(exc))
        section["boot_traceback"] = traceback.format_exc()
        _log("app boot FAILED: " + _err(exc))
        return section  # nothing else to do without an app

    # Version attributes that only resolve once the app / extensions are live.
    try:
        import isaaclab  # noqa: F401

        section["isaaclab_version_attr"] = getattr(isaaclab, "__version__", None)
    except Exception as exc:  # noqa: BLE001
        section["errors"].append("isaaclab_attr: " + _err(exc))
    for getter in ("isaacsim.core.version", "isaacsim"):
        try:
            if getter == "isaacsim.core.version":
                from isaacsim.core.version import get_version  # type: ignore

                v = get_version()
                section["isaacsim_version"] = list(v) if isinstance(v, (tuple, list)) else str(v)
            else:
                import isaacsim  # type: ignore

                section["isaacsim_version"] = getattr(isaacsim, "__version__", None)
            if section["isaacsim_version"]:
                break
        except Exception as exc:  # noqa: BLE001
            section["errors"].append(f"isaacsim_version[{getter}]: " + _err(exc))

    if capture:
        _headless_capture(section, device, out_png, app)

    return section


def _headless_capture(section: dict, device: str | None, out_png: Path, app) -> None:
    """Render a trivial scene and attempt a viewport PNG capture (matches screenshot_world.py path)."""
    try:
        from isaaclab.sim import SimulationCfg, SimulationContext
        import isaaclab.sim as sim_utils

        _log("building minimal scene for capture test")
        sim = SimulationContext(SimulationCfg(dt=1.0 / 60.0, device=device or "cuda:0"))
        # Procedural prims only (asset server is offline): a ground cuboid + a dome light.
        # Spawn API matches isaac_marl/scene_build.py: cfg.func(path, cfg, translation=...).
        ground = sim_utils.CuboidCfg(
            size=(20.0, 20.0, 0.2),
            visual_material=sim_utils.PreviewSurfaceCfg(diffuse_color=(0.3, 0.3, 0.35)),
        )
        ground.func("/World/ground", ground, translation=(0.0, 0.0, -0.1))
        dome = sim_utils.DomeLightCfg(intensity=1500.0)
        dome.func("/World/DomeLight", dome)
        sim.reset()
        sim.set_camera_view(eye=[6.0, 6.0, 6.0], target=[0.0, 0.0, 0.0])
        for _ in range(30):
            sim.step(render=True)

        out_png.parent.mkdir(parents=True, exist_ok=True)
        if out_png.exists():
            out_png.unlink()
        from omni.kit.viewport.utility import capture_viewport_to_file, get_active_viewport

        vp = get_active_viewport()
        if vp is None:
            raise RuntimeError("no active viewport (headless render kit provided none)")
        capture_viewport_to_file(vp, str(out_png))
        for _ in range(200):
            app.update()
            if out_png.exists() and out_png.stat().st_size > 0:
                section["capture_succeeded"] = True
                section["capture_path"] = str(out_png)
                _log("headless capture SUCCEEDED: " + str(out_png))
                return
        raise RuntimeError("viewport capture produced no file within 200 update() frames")
    except Exception as exc:  # noqa: BLE001
        section["capture_succeeded"] = False
        section["capture_error"] = _err(exc)
        section["capture_traceback"] = traceback.format_exc()
        _log("headless capture FAILED: " + _err(exc))


# --------------------------------------------------------------------------------------------------
def _run_safe(result: dict, key: str, fn) -> None:
    """Run fn() into result[key]; on failure store {'_error': ...} and continue."""
    try:
        result[key] = fn()
    except Exception as exc:  # noqa: BLE001
        result[key] = {"_error": _err(exc), "_traceback": traceback.format_exc()}
        _log(f"probe '{key}' FAILED: " + _err(exc))


def _write(out_path: Path, result: dict) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2, sort_keys=False), encoding="utf-8")
    _log("wrote " + str(out_path))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="probe_isaac_env.py",
        description="Probe the Isaac execution environment (V-01/V-02/V-06). "
                    "Isaac imports are deferred so --help works without Isaac installed.",
    )
    p.add_argument("--output", default=str(DEFAULT_OUT),
                   help="output JSON path (default: docs/agents/logs/TERRA/isaac_env.json)")
    p.add_argument("--no-app", action="store_true",
                   help="skip the Isaac app boot; report versions + GPU only")
    p.add_argument("--gui", action="store_true",
                   help="boot the GUI app instead of headless (default: headless)")
    p.add_argument("--no-capture", action="store_true",
                   help="boot the app but do NOT attempt the headless PNG capture test")
    p.add_argument("--device", default=None,
                   help="device override passed to AppLauncher/SimulationContext (e.g. cuda:0, cpu)")
    p.add_argument("--capture-out", default=None,
                   help="path for the V-06 capture-test PNG "
                        "(default: docs/agents/logs/TERRA/isaac_headless_capture_test.png)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    out_path = Path(args.output)
    capture_out = Path(args.capture_out) if args.capture_out else (
        DEFAULT_OUT.parent / "isaac_headless_capture_test.png")

    result: dict = {
        "probe": "probe_isaac_env",
        "task": "T1",
        "verifies": ["V-01", "V-02", "V-06"],
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "argv": sys.argv,
    }

    # --- no-app probes first (fast, durable) ---
    _run_safe(result, "platform", probe_platform)
    _run_safe(result, "interpreter", probe_interpreter)
    _run_safe(result, "packages", probe_packages)
    _run_safe(result, "torch_cuda", probe_torch_cuda)

    if args.no_app:
        result["app_boot"] = {"attempted": False, "reason": "--no-app"}
        _write(out_path, result)
        _log("done (--no-app); exit 0")
        return 0

    # Write a pre-boot snapshot so a boot hang still leaves V-01/V-02 on disk.
    result["app_boot"] = {"attempted": True, "status": "pending"}
    _write(out_path, result)

    _run_safe(
        result,
        "app_boot",
        lambda: probe_app_boot(
            headless=not args.gui,
            enable_cameras=True,
            device=args.device,
            capture=not args.no_capture,
            out_png=capture_out,
        ),
    )
    _write(out_path, result)

    # The app was booted (or attempted). Hard-exit to avoid a hanging GUI/kit shutdown.
    _log("done (app path); hard exit 0")
    sys.stdout.flush()
    import os

    os._exit(0)


if __name__ == "__main__":
    raise SystemExit(main())
