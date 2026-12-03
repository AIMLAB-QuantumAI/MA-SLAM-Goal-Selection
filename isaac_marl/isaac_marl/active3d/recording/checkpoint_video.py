"""Reusable RGB capture and deterministic artifact helpers for physical checkpoint replay.

Isaac Lab imports are intentionally deferred to :class:`IsaacOverheadRgbCamera`.  The validation,
hashing, archive, and encoding portions therefore remain pure and independently testable.
"""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any, Iterable, Sequence
import zipfile

import numpy as np


class CheckpointVideoError(RuntimeError):
    """Raised when a checkpoint recording contract cannot be satisfied."""


@dataclass(frozen=True)
class VideoSpec:
    """Frozen capture/encoding settings for one physical episode."""

    width: int = 1280
    height: int = 720
    sample_fps: int = 15
    encoding_fps: int = 30
    codec: str = "libx264"
    pixel_format: str = "yuv420p"

    @property
    def duplicate_factor(self) -> int:
        return self.encoding_fps // self.sample_fps

    def validate(self) -> None:
        counts = (self.width, self.height, self.sample_fps, self.encoding_fps)
        if any(isinstance(value, bool) or not isinstance(value, int) or value < 1 for value in counts):
            raise CheckpointVideoError("resolution and FPS fields must be positive integers")
        if self.width < 1280 or self.height < 720:
            raise CheckpointVideoError("physical evidence video must be at least 1280x720")
        if self.encoding_fps not in (20, 30):
            raise CheckpointVideoError("physical evidence video must use 20 or 30 FPS")
        if self.encoding_fps % self.sample_fps:
            raise CheckpointVideoError("encoding FPS must be an integer multiple of sample FPS")
        if self.codec != "libx264" or self.pixel_format != "yuv420p":
            raise CheckpointVideoError("recording contract requires libx264/yuv420p")


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def jsonable(value: Any) -> Any:
    """Convert scientific values to strict JSON and reject non-finite floats."""

    if isinstance(value, np.ndarray):
        return jsonable(value.tolist())
    if isinstance(value, np.generic):
        return jsonable(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        raise CheckpointVideoError("strict recording artifacts reject NaN/Inf")
    if isinstance(value, Path):
        return value.as_posix()
    if isinstance(value, (tuple, list)):
        return [jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    return value


def model_state_sha256(model: Any) -> str:
    """Hash a central joint-Q state identically to the full-training runner."""

    digest = hashlib.sha256(b"isaac3d-central-joint-q-state-v1\0")
    for name, tensor in sorted(model.state_dict().items()):
        digest.update(name.encode("utf-8") + b"\0")
        array = tensor.detach().to("cpu").contiguous().numpy()
        digest.update(str(array.dtype).encode("ascii") + b"\0")
        digest.update(json.dumps(list(array.shape)).encode("ascii") + b"\0")
        digest.update(array.tobytes())
    return digest.hexdigest()


def selection_is_valid(columns: Sequence[int], valid_mask: np.ndarray, candidates: int) -> bool:
    """Validate exact matching columns, including private IDLE columns."""

    selected = [int(value) for value in columns]
    mask = np.asarray(valid_mask, dtype=np.bool_)
    if mask.shape != (4, candidates) or len(selected) != 4 or len(set(selected)) != 4:
        return False
    return all(
        bool(mask[robot, column]) if 0 <= column < candidates else column == candidates + robot
        for robot, column in enumerate(selected)
    )


def _validated_rgb(frame: np.ndarray, spec: VideoSpec) -> np.ndarray:
    array = np.asarray(frame)
    if array.dtype != np.uint8:
        raise CheckpointVideoError(f"RGB frame dtype must be uint8, got {array.dtype}")
    if array.shape not in ((spec.height, spec.width, 3), (spec.height, spec.width, 4)):
        raise CheckpointVideoError(
            f"RGB frame shape must be {(spec.height, spec.width, 3)} or RGBA, got {array.shape}"
        )
    return np.ascontiguousarray(array[..., :3])


def _png_bytes(rgb: np.ndarray) -> bytes:
    from PIL import Image

    stream = BytesIO()
    Image.fromarray(rgb, mode="RGB").save(stream, format="PNG", optimize=False, compress_level=6)
    return stream.getvalue()


def _annotated_frame(rgb: np.ndarray, lines: Iterable[str]) -> np.ndarray:
    from PIL import Image, ImageDraw, ImageFont

    image = Image.fromarray(rgb, mode="RGB")
    draw = ImageDraw.Draw(image, mode="RGBA")
    text = [str(line) for line in lines]
    line_height = 22
    box_height = max(42, 16 + line_height * len(text))
    draw.rectangle((0, 0, image.width, box_height), fill=(0, 0, 0, 180))
    font = ImageFont.load_default(size=16)
    for index, line in enumerate(text):
        draw.text((12, 8 + index * line_height), line, fill=(255, 255, 255, 255), font=font)
    return np.asarray(image, dtype=np.uint8)


class DeterministicVideoWriter:
    """Stream raw PNGs into a deterministic ZIP and annotated frames into H.264 MP4."""

    def __init__(self, result_root: str | Path, spec: VideoSpec) -> None:
        self.result_root = Path(result_root).resolve(strict=True)
        self.spec = spec
        self.spec.validate()
        self.video_path = self.result_root / "checkpoint_episode.mp4"
        self.archive_path = self.result_root / "camera_frames.zip"
        # Keep the real extension last so imageio/FFmpeg and zipfile select their codecs.
        self._video_tmp = self.result_root / ".checkpoint_episode.tmp.mp4"
        self._archive_tmp = self.result_root / ".camera_frames.tmp.zip"
        if any(path.exists() for path in (self.video_path, self.archive_path, self._video_tmp, self._archive_tmp)):
            raise CheckpointVideoError("recording outputs must not already exist")
        import imageio.v2 as imageio

        self._zip = zipfile.ZipFile(
            self._archive_tmp, mode="x", compression=zipfile.ZIP_DEFLATED, compresslevel=6
        )
        try:
            self._video = imageio.get_writer(
                self._video_tmp,
                format="FFMPEG",
                mode="I",
                fps=self.spec.encoding_fps,
                codec=self.spec.codec,
                macro_block_size=1,
                ffmpeg_log_level="warning",
                output_params=["-pix_fmt", self.spec.pixel_format, "-movflags", "+faststart"],
            )
        except Exception:
            self._zip.close()
            if self._archive_tmp.is_file():
                self._archive_tmp.unlink()
            raise
        self.unique_frames = 0
        self.encoded_frames = 0
        self.closed = False

    def append(self, frame: np.ndarray, *, hud_lines: Iterable[str]) -> str:
        if self.closed:
            raise CheckpointVideoError("cannot append to a closed recording")
        rgb = _validated_rgb(frame, self.spec)
        raw_png = _png_bytes(rgb)
        frame_sha256 = hashlib.sha256(raw_png).hexdigest()
        info = zipfile.ZipInfo(f"frames/{self.unique_frames:06d}.png")
        info.date_time = (1980, 1, 1, 0, 0, 0)
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o100644 << 16
        self._zip.writestr(info, raw_png, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
        annotated = _annotated_frame(rgb, hud_lines)
        for _ in range(self.spec.duplicate_factor):
            self._video.append_data(annotated)
            self.encoded_frames += 1
        self.unique_frames += 1
        return frame_sha256

    def close(self) -> dict[str, Any]:
        if self.closed:
            raise CheckpointVideoError("recording is already closed")
        self._video.close()
        self._zip.close()
        os.replace(self._video_tmp, self.video_path)
        os.replace(self._archive_tmp, self.archive_path)
        self.closed = True
        return {
            "unique_frame_count": self.unique_frames,
            "encoded_frame_count": self.encoded_frames,
            "encoded_duration_s": self.encoded_frames / self.spec.encoding_fps,
            "video_bytes": self.video_path.stat().st_size,
            "video_sha256": sha256_file(self.video_path),
            "frame_archive_bytes": self.archive_path.stat().st_size,
            "frame_archive_sha256": sha256_file(self.archive_path),
        }

    def abort(self) -> None:
        if self.closed:
            return
        try:
            self._video.close()
        finally:
            self._zip.close()
        for path in (self._video_tmp, self._archive_tmp):
            if path.is_file() and path.parent == self.result_root:
                path.unlink()
        self.closed = True


class IsaacOverheadRgbCamera:
    """Capture the actual Isaac GUI viewport looking down on the frozen vendor world.

    Isaac Sim 5.1 on this workstation has a verified headless-viewport limitation, and the
    Replicator ``Camera`` path crashes natively for the composed vendor scene.  The repository's
    canonical GUI viewport path avoids that synthetic-data graph and captures renderer output.
    """

    def __init__(
        self,
        sim: Any,
        *,
        app: Any,
        scratch_root: str | Path,
        spec: VideoSpec,
        eye_xyz: Sequence[float] = (0.0, -1.0, 28.0),
        target_xyz: Sequence[float] = (0.0, -1.0, 0.0),
    ) -> None:
        spec.validate()
        if len(eye_xyz) != 3 or len(target_xyz) != 3:
            raise CheckpointVideoError("camera eye and target must be XYZ")
        if not all(math.isfinite(float(value)) for value in (*eye_xyz, *target_xyz)):
            raise CheckpointVideoError("camera parameters must be finite")
        from omni.kit.viewport.utility import capture_viewport_to_file, get_active_viewport

        self.sim = sim
        self.app = app
        self.spec = spec
        self.eye_xyz = tuple(float(value) for value in eye_xyz)
        self.target_xyz = tuple(float(value) for value in target_xyz)
        self._finalized = False
        self._capture_viewport_to_file = capture_viewport_to_file
        self.viewport = get_active_viewport()
        if self.viewport is None:
            raise CheckpointVideoError("Isaac GUI active viewport is unavailable")
        self.viewport.resolution = (spec.width, spec.height)
        root = Path(scratch_root).resolve(strict=True)
        self._scratch_path = root / ".viewport_capture.png"
        if self._scratch_path.exists():
            raise CheckpointVideoError("viewport scratch path already exists")

    def finalize_after_initial_reset(self) -> None:
        """Aim and warm the GUI viewport after the physical session's initial reset."""

        if self._finalized:
            raise CheckpointVideoError("Isaac viewport camera was already finalized")
        self.sim.set_camera_view(eye=self.eye_xyz, target=self.target_xyz)
        for _ in range(10):
            self.sim.render()
        self._finalized = True

    def capture(self) -> np.ndarray:
        if not self._finalized:
            raise CheckpointVideoError("Isaac viewport must be finalized after the initial reset")
        from PIL import Image

        if self._scratch_path.exists():
            self._scratch_path.unlink()
        self._capture_viewport_to_file(self.viewport, str(self._scratch_path))
        for _ in range(200):
            # SimulationContext.render() refreshes Kit with /app/player/playSimulations=False.
            # It therefore completes the scheduled viewport capture without pausing, resuming,
            # or advancing the physical timeline between control intervals.
            self.sim.render()
            if self._scratch_path.is_file() and self._scratch_path.stat().st_size > 0:
                break
        else:
            raise CheckpointVideoError("Isaac GUI viewport did not produce an RGB frame")
        with Image.open(self._scratch_path) as image:
            rgb = np.asarray(image.convert("RGB"), dtype=np.uint8).copy()
        if self._scratch_path.is_file():
            self._scratch_path.unlink()
        return _validated_rgb(rgb, self.spec).copy()

    def manifest(self) -> dict[str, Any]:
        return {
            "sensor": "Isaac Kit GUI active viewport RGB",
            "prim_path": "/OmniverseKit_Persp",
            "eye_xyz": self.eye_xyz,
            "target_xyz": self.target_xyz,
            "resolution": (self.spec.width, self.spec.height),
            "capture_api": "omni.kit.viewport.utility.capture_viewport_to_file",
        }


__all__ = [
    "CheckpointVideoError",
    "DeterministicVideoWriter",
    "IsaacOverheadRgbCamera",
    "VideoSpec",
    "jsonable",
    "model_state_sha256",
    "selection_is_valid",
    "sha256_file",
]
