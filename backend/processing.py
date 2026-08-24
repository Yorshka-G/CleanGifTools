from __future__ import annotations

import io
import math
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps, UnidentifiedImageError


PROJECT_ROOT = Path(__file__).resolve().parents[1]
VENDOR_ROOT = PROJECT_ROOT / "video_vendor"
if VENDOR_ROOT.is_dir() and str(VENDOR_ROOT) not in sys.path:
    sys.path.insert(0, str(VENDOR_ROOT))


SUPPORTED_FORMATS = {"PNG", "JPEG", "WEBP", "GIF"}
STATIC_FORMATS = {"PNG", "JPEG", "WEBP"}
FORMAT_MIME = {
    "PNG": "image/png",
    "JPEG": "image/jpeg",
    "WEBP": "image/webp",
    "GIF": "image/gif",
}
FORMAT_EXTENSION = {"PNG": ".png", "JPEG": ".jpg", "WEBP": ".webp", "GIF": ".gif"}
MAX_VIDEO_FRAMES = 900
LOSSLESS_VENDOR_ROOT = PROJECT_ROOT / "lossless_vendor"
OXIPNG_EXE = (
    LOSSLESS_VENDOR_ROOT
    / "oxipng"
    / "oxipng-10.2.0-x86_64-pc-windows-msvc"
    / "oxipng.exe"
)
GIFSICLE_EXE = LOSSLESS_VENDOR_ROOT / "gifsicle" / "gifsicle.exe"


class ProcessingError(Exception):
    """A user-facing processing error."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class JobCancelled(Exception):
    pass


ProgressCallback = Callable[[str, float], None]
CancelCallback = Callable[[], bool]


@dataclass(slots=True)
class SourceImage:
    image_format: str
    frames: list[Image.Image]
    durations: list[int]
    loop: int
    icc_profile: bytes | None
    original_size: tuple[int, int]


@dataclass(slots=True)
class ProcessResult:
    data: bytes
    image_format: str
    width: int
    height: int
    frame_count: int
    target_reached: bool | None
    warnings: list[str]

    @property
    def mime_type(self) -> str:
        return FORMAT_MIME[self.image_format]

    @property
    def extension(self) -> str:
        return FORMAT_EXTENSION[self.image_format]


@dataclass(slots=True)
class CompressionChoice:
    data: bytes
    size: tuple[int, int]
    frame_count: int
    lossy_level: int | None = None


def _progress(callback: ProgressCallback | None, phase: str, value: float) -> None:
    if callback:
        callback(phase, max(0.0, min(1.0, value)))


def _check_cancel(cancel: CancelCallback | None) -> None:
    if cancel and cancel():
        raise JobCancelled()


def validate_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(manifest, dict) or manifest.get("version") != 1:
        raise ProcessingError("invalid_manifest", "任务参数版本无效。")

    operations = manifest.get("operations", [])
    if not isinstance(operations, list) or len(operations) > 500:
        raise ProcessingError("invalid_operations", "操作列表无效或数量过多。")

    for operation in operations:
        _validate_operation(operation)

    compression = manifest.get("compression")
    if compression is not None:
        if not isinstance(compression, dict):
            raise ProcessingError("invalid_compression", "压缩参数无效。")
        target = compression.get("targetBytes")
        if not isinstance(target, int) or isinstance(target, bool) or target <= 0:
            raise ProcessingError("invalid_target", "目标体积必须是大于 0 的整数。")
        gif_mode = compression.get("gifMode", "balanced")
        if gif_mode not in {"balanced", "lossless"}:
            raise ProcessingError("invalid_gif_mode", "GIF 压缩模式无效。")
        gif_lossy_level = compression.get("gifLossyLevel", 75)
        if (
            not isinstance(gif_lossy_level, int)
            or isinstance(gif_lossy_level, bool)
            or gif_lossy_level < 0
            or gif_lossy_level > 200
        ):
            raise ProcessingError("invalid_gif_lossy_level", "GIF 有损强度必须在 0–200 之间。")
        scale_percent = compression.get("scalePercent", 100)
        if (
            not isinstance(scale_percent, int)
            or isinstance(scale_percent, bool)
            or scale_percent < 10
            or scale_percent > 100
        ):
            raise ProcessingError("invalid_scale_percent", "输出尺寸比例必须是 10–100 之间的整数。")
        compression = {
            "targetBytes": target,
            "scalePercent": scale_percent,
            "gifMode": gif_mode,
            "gifLossyLevel": gif_lossy_level,
        }

    video = manifest.get("video")
    if video is not None:
        if not isinstance(video, dict):
            raise ProcessingError("invalid_video", "视频转换参数无效。")
        start = _validate_number(video.get("startSeconds"), "开始时间", 0.0, 86_400.0)
        end = _validate_number(video.get("endSeconds"), "结束时间", 0.01, 86_400.0)
        if end <= start:
            raise ProcessingError("invalid_video_range", "结束时间必须晚于开始时间。")
        fps = video.get("fps")
        width = video.get("width")
        colors = video.get("colors")
        loop = video.get("loop")
        if not isinstance(fps, int) or isinstance(fps, bool) or fps < 1 or fps > 30:
            raise ProcessingError("invalid_video_fps", "GIF 帧率必须在 1–30 FPS 之间。")
        if not isinstance(width, int) or isinstance(width, bool) or width < 64 or width > 1920:
            raise ProcessingError("invalid_video_width", "输出宽度必须在 64–1920 像素之间。")
        if not isinstance(colors, int) or isinstance(colors, bool) or colors < 16 or colors > 256:
            raise ProcessingError("invalid_video_colors", "颜色数必须在 16–256 之间。")
        if not isinstance(loop, int) or isinstance(loop, bool) or loop < 0 or loop > 20:
            raise ProcessingError("invalid_video_loop", "循环次数必须在 0–20 之间，0 表示无限循环。")

    return {"version": 1, "operations": operations, "compression": compression, "video": video}


def _validate_number(value: Any, field: str, low: float = 0.0, high: float = 1.0) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        raise ProcessingError("invalid_operation", f"{field} 必须是有效数字。")
    number = float(value)
    if number < low or number > high:
        raise ProcessingError("invalid_operation", f"{field} 超出允许范围。")
    return number


def _validate_point(point: Any) -> None:
    if not isinstance(point, dict):
        raise ProcessingError("invalid_operation", "坐标点格式无效。")
    _validate_number(point.get("x"), "x")
    _validate_number(point.get("y"), "y")


def _validate_shape(shape: Any) -> None:
    if not isinstance(shape, dict):
        raise ProcessingError("invalid_operation", "蒙版形状无效。")
    shape_type = shape.get("type")
    if shape_type == "rect":
        for field in ("x", "y", "width", "height"):
            _validate_number(shape.get(field), field)
    elif shape_type == "brush":
        points = shape.get("points")
        if not isinstance(points, list) or not points or len(points) > 20_000:
            raise ProcessingError("invalid_operation", "画笔轨迹为空或过长。")
        for point in points:
            _validate_point(point)
        _validate_number(shape.get("width"), "画笔宽度", 0.0001, 0.5)
    else:
        raise ProcessingError("invalid_operation", "不支持的蒙版形状。")


def _validate_operation(operation: Any) -> None:
    if not isinstance(operation, dict):
        raise ProcessingError("invalid_operation", "操作格式无效。")
    kind = operation.get("kind")
    if kind == "line":
        _validate_point(operation.get("start"))
        _validate_point(operation.get("end"))
        _validate_number(operation.get("width"), "线宽", 0.0001, 0.5)
    elif kind == "blur":
        _validate_shape(operation.get("shape"))
        _validate_number(operation.get("radius"), "模糊半径", 0.0001, 0.2)
    elif kind == "cover":
        _validate_shape(operation.get("shape"))
        color = operation.get("color")
        if not isinstance(color, str) or len(color) != 7 or color[0] != "#":
            raise ProcessingError("invalid_operation", "遮挡颜色格式无效。")
        try:
            int(color[1:], 16)
        except ValueError as exc:
            raise ProcessingError("invalid_operation", "遮挡颜色格式无效。") from exc
    else:
        raise ProcessingError("invalid_operation", "存在不支持的操作类型。")


def load_source(data: bytes) -> SourceImage:
    try:
        with Image.open(io.BytesIO(data)) as image:
            image_format = (image.format or "").upper()
            if image_format not in SUPPORTED_FORMATS:
                raise ProcessingError("unsupported_format", "仅支持 PNG、JPG/JPEG、WebP 和 GIF。")

            frame_count = int(getattr(image, "n_frames", 1))
            if image_format in {"PNG", "WEBP"} and frame_count > 1:
                label = "APNG" if image_format == "PNG" else "动画 WebP"
                raise ProcessingError("unsupported_animation", f"暂不支持 {label}，请转换为 GIF 后再试。")

            icc_profile = image.info.get("icc_profile")
            if image_format == "GIF":
                durations: list[int] = []
                frames: list[Image.Image] = []
                default_duration = int(image.info.get("duration", 100) or 100)
                loop = int(image.info.get("loop", 0) or 0)
                for frame_index in range(frame_count):
                    image.seek(frame_index)
                    durations.append(max(10, int(image.info.get("duration", default_duration) or default_duration)))
                    frames.append(image.convert("RGBA").copy())
                return SourceImage(image_format, frames, durations, loop, icc_profile, image.size)

            oriented = ImageOps.exif_transpose(image)
            return SourceImage(
                image_format=image_format,
                frames=[oriented.convert("RGBA").copy()],
                durations=[],
                loop=0,
                icc_profile=icc_profile,
                original_size=oriented.size,
            )
    except ProcessingError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ProcessingError("invalid_image", "文件已损坏或不是可识别的图片。") from exc


def probe_video(path: Path) -> dict[str, Any]:
    try:
        import imageio_ffmpeg

        reader = imageio_ffmpeg.read_frames(path, pix_fmt="rgb24", bits_per_pixel=24)
        try:
            metadata = next(reader)
        finally:
            reader.close()
        source_size = metadata.get("source_size") or metadata.get("size")
        if not source_size or len(source_size) != 2:
            raise ProcessingError("video_metadata", "无法读取 MP4 的画面尺寸。")
        return {
            "width": int(source_size[0]),
            "height": int(source_size[1]),
            "fps": float(metadata.get("fps") or 0),
            "duration": float(metadata.get("duration") or 0),
            "codec": str(metadata.get("codec") or "unknown"),
        }
    except ProcessingError:
        raise
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        raise ProcessingError("video_decode_failed", "无法读取 MP4，请确认文件编码有效。") from exc


def decode_video(
    path: Path,
    options: dict[str, Any],
    progress: ProgressCallback | None = None,
    cancel: CancelCallback | None = None,
) -> SourceImage:
    try:
        import imageio_ffmpeg
    except ImportError as exc:
        raise ProcessingError("video_dependency_missing", "项目内缺少 MP4 解码组件，请重新构建工具。") from exc

    metadata = probe_video(path)
    start = float(options["startSeconds"])
    end = float(options["endSeconds"])
    fps = int(options["fps"])
    source_width = metadata["width"]
    source_height = metadata["height"]
    source_duration = metadata["duration"]
    if source_duration > 0 and start >= source_duration:
        raise ProcessingError("invalid_video_range", "开始时间超出了视频时长。")
    if source_duration > 0:
        end = min(end, source_duration)
    duration = end - start
    if duration <= 0:
        raise ProcessingError("invalid_video_range", "所选视频时间段为空。")

    estimated_frames = math.ceil(duration * fps) + 1
    if estimated_frames > MAX_VIDEO_FRAMES:
        raise ProcessingError(
            "too_many_video_frames",
            f"预计生成约 {estimated_frames} 帧，最多支持 {MAX_VIDEO_FRAMES} 帧；请缩短时间范围或降低帧率。",
        )

    requested_width = min(int(options["width"]), source_width)
    target_width = max(2, requested_width - requested_width % 2)
    target_height = max(2, round(source_height * target_width / source_width))
    target_height -= target_height % 2
    filter_value = f"fps={fps},scale={target_width}:{target_height}:flags=lanczos"
    reader = imageio_ffmpeg.read_frames(
        path,
        pix_fmt="rgb24",
        bits_per_pixel=24,
        input_params=["-ss", f"{start:.6f}"],
        output_params=["-t", f"{duration:.6f}", "-vf", filter_value],
    )
    frames: list[Image.Image] = []
    expected_bytes = target_width * target_height * 3
    try:
        next(reader)
        for index, raw_frame in enumerate(reader):
            _check_cancel(cancel)
            if len(raw_frame) != expected_bytes:
                raise ProcessingError("video_frame_size", "MP4 解码后的帧尺寸与预期不一致。")
            frames.append(Image.frombytes("RGB", (target_width, target_height), raw_frame).convert("RGBA"))
            if len(frames) > MAX_VIDEO_FRAMES:
                raise ProcessingError("too_many_video_frames", f"输出帧数超过 {MAX_VIDEO_FRAMES} 帧限制。")
            _progress(progress, "正在解码 MP4", min(0.98, (index + 1) / max(1, estimated_frames)))
    except ProcessingError:
        raise
    except (OSError, RuntimeError, ValueError) as exc:
        raise ProcessingError("video_decode_failed", "解码 MP4 时发生错误。") from exc
    finally:
        reader.close()

    if not frames:
        raise ProcessingError("empty_video_range", "所选时间范围内没有可转换的视频帧。")
    frame_duration = max(20, round(1000 / fps))
    return SourceImage(
        image_format="GIF",
        frames=frames,
        durations=[frame_duration] * len(frames),
        loop=int(options["loop"]),
        icc_profile=None,
        original_size=(target_width, target_height),
    )


def _point(point: dict[str, float], width: int, height: int) -> tuple[int, int]:
    return (
        round(max(0.0, min(1.0, float(point["x"]))) * (width - 1)),
        round(max(0.0, min(1.0, float(point["y"]))) * (height - 1)),
    )


def _stroke_width(ratio: float, size: tuple[int, int]) -> int:
    return max(1, round(float(ratio) * min(size)))


def build_mask(size: tuple[int, int], shape: dict[str, Any]) -> Image.Image:
    width, height = size
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    if shape["type"] == "rect":
        x1 = round(shape["x"] * width)
        y1 = round(shape["y"] * height)
        x2 = round((shape["x"] + shape["width"]) * width)
        y2 = round((shape["y"] + shape["height"]) * height)
        left, right = sorted((max(0, x1), min(width, x2)))
        top, bottom = sorted((max(0, y1), min(height, y2)))
        draw.rectangle((left, top, right, bottom), fill=255)
        return mask

    points = [_point(point, width, height) for point in shape["points"]]
    brush_width = _stroke_width(shape["width"], size)
    radius = brush_width / 2
    if len(points) > 1:
        draw.line(points, fill=255, width=brush_width, joint="curve")
    for x, y in (points[0], points[-1]):
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=255)
    return mask


def apply_operation(frame: Image.Image, operation: dict[str, Any]) -> Image.Image:
    result = frame.convert("RGBA")
    width, height = result.size
    kind = operation["kind"]
    if kind == "line":
        draw = ImageDraw.Draw(result)
        start = _point(operation["start"], width, height)
        end = _point(operation["end"], width, height)
        line_width = _stroke_width(operation["width"], result.size)
        radius = line_width / 2
        draw.line((start, end), fill=(0, 0, 0, 255), width=line_width)
        for x, y in (start, end):
            draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=(0, 0, 0, 255))
        return result

    mask = build_mask(result.size, operation["shape"])
    if kind == "blur":
        radius = max(0.5, operation["radius"] * min(result.size))
        blurred = result.filter(ImageFilter.GaussianBlur(radius=radius))
        return Image.composite(blurred, result, mask)

    color = operation["color"]
    rgb = tuple(int(color[index : index + 2], 16) for index in (1, 3, 5))
    overlay = Image.new("RGBA", result.size, (*rgb, 255))
    return Image.composite(overlay, result, mask)


def apply_operations(
    frames: Sequence[Image.Image],
    operations: Sequence[dict[str, Any]],
    progress: ProgressCallback | None = None,
    cancel: CancelCallback | None = None,
) -> list[Image.Image]:
    if not operations:
        return [frame.copy() for frame in frames]

    output: list[Image.Image] = []
    total = max(1, len(frames) * len(operations))
    completed = 0
    for frame in frames:
        current = frame.copy()
        for operation in operations:
            _check_cancel(cancel)
            current = apply_operation(current, operation)
            completed += 1
            _progress(progress, "正在应用马赛克", completed / total)
        output.append(current)
    return output


def resize_frames_for_output(
    frames: Sequence[Image.Image],
    scale_percent: int,
    progress: ProgressCallback | None = None,
    cancel: CancelCallback | None = None,
) -> list[Image.Image]:
    """Apply one explicit, proportional high-quality resize chosen by the user."""
    if not frames or scale_percent >= 100:
        return list(frames)
    width = max(1, round(frames[0].width * scale_percent / 100))
    height = max(1, round(frames[0].height * scale_percent / 100))
    resized: list[Image.Image] = []
    for index, frame in enumerate(frames):
        _check_cancel(cancel)
        resized.append(frame.resize((width, height), Image.Resampling.LANCZOS))
        _progress(progress, "正在按设置调整输出尺寸", (index + 1) / len(frames))
    return resized


def encode_static(frame: Image.Image, image_format: str, icc_profile: bytes | None = None) -> bytes:
    buffer = io.BytesIO()
    common: dict[str, Any] = {}
    if icc_profile:
        common["icc_profile"] = icc_profile
    if image_format == "PNG":
        frame.save(buffer, format="PNG", optimize=True, compress_level=9, **common)
    elif image_format == "JPEG":
        background = Image.new("RGB", frame.size, "white")
        background.paste(frame.convert("RGB"), mask=frame.getchannel("A"))
        background.save(
            buffer,
            format="JPEG",
            quality=95,
            subsampling=0,
            optimize=True,
            progressive=True,
            **common,
        )
    elif image_format == "WEBP":
        frame.save(buffer, format="WEBP", quality=95, method=6, **common)
    else:
        raise ProcessingError("unsupported_format", "无法导出该图片格式。")
    return buffer.getvalue()


def _global_palette(frames: Sequence[Image.Image], colors: int) -> tuple[list[int], int]:
    opaque_colors = min(255, max(2, colors))
    sample_width = min(256, frames[0].width)
    sample_height = min(256, frames[0].height)
    sample_frames = frames if len(frames) <= 20 else frames[:: max(1, len(frames) // 20)][:20]
    palette_samples: list[Image.Image] = []
    previous: Image.Image | None = None
    for frame in sample_frames:
        sample = frame.convert("RGB").resize((sample_width, sample_height), Image.Resampling.BOX)
        if previous is None:
            palette_samples.append(sample)
        else:
            changed_box = ImageChops.difference(sample, previous).getbbox()
            if changed_box:
                changed = sample.crop(changed_box)
                palette_samples.append(
                    changed.resize((sample_width, sample_height), Image.Resampling.BOX)
                )
        previous = sample
    if not palette_samples:
        palette_samples = [frames[0].convert("RGB").resize((sample_width, sample_height))]
    strip = Image.new("RGB", (sample_width, sample_height * len(palette_samples)))
    for index, sample in enumerate(palette_samples):
        strip.paste(sample, (0, index * sample_height))
    palette_source = strip.quantize(
        colors=opaque_colors,
        method=Image.Quantize.MEDIANCUT,
        kmeans=3,
        dither=Image.Dither.NONE,
    )
    palette = list(palette_source.getpalette() or [])[: opaque_colors * 3]
    palette.extend([0] * (768 - len(palette)))
    return palette, opaque_colors


def _quantize_gif_frames(
    frames: Sequence[Image.Image], colors: int, dither: bool = True
) -> tuple[list[Image.Image], bool]:
    palette, _ = _global_palette(frames, colors)
    palette_image = Image.new("P", (1, 1))
    palette_image.putpalette(palette)
    output: list[Image.Image] = []
    has_transparency = any(frame.getchannel("A").getextrema()[0] < 128 for frame in frames)
    dither_method = Image.Dither.FLOYDSTEINBERG if dither else Image.Dither.NONE
    for frame in frames:
        rgba = frame.convert("RGBA")
        quantized = rgba.convert("RGB").quantize(palette=palette_image, dither=dither_method)
        quantized.putpalette(palette)
        if has_transparency:
            alpha = rgba.getchannel("A").tobytes()
            indexes = bytearray(quantized.tobytes())
            for index, alpha_value in enumerate(alpha):
                if alpha_value < 128:
                    indexes[index] = 255
            quantized = Image.frombytes("P", rgba.size, bytes(indexes))
            quantized.putpalette(palette)
            quantized.info["transparency"] = 255
        output.append(quantized)
    return output, has_transparency


def encode_gif_candidate(
    frames: Sequence[Image.Image],
    durations: Sequence[int],
    loop: int,
    colors: int = 256,
    dither: bool = True,
) -> bytes:
    quantized, has_transparency = _quantize_gif_frames(frames, colors, dither)
    buffer = io.BytesIO()
    options: dict[str, Any] = {
        "format": "GIF",
        "save_all": True,
        "append_images": quantized[1:],
        "duration": list(durations),
        "loop": loop,
        "disposal": 2,
        "optimize": False,
    }
    if has_transparency:
        options["transparency"] = 255
    quantized[0].save(buffer, **options)
    return buffer.getvalue()


def _png_pixels_equal(before: bytes, after: bytes) -> bool:
    try:
        with Image.open(io.BytesIO(before)) as source, Image.open(io.BytesIO(after)) as candidate:
            return (
                source.format == candidate.format == "PNG"
                and source.size == candidate.size
                and source.convert("RGBA").tobytes() == candidate.convert("RGBA").tobytes()
            )
    except (OSError, ValueError):
        return False


def _gif_render_signature(data: bytes) -> tuple[tuple[int, int], int, tuple[int, ...], tuple[bytes, ...]]:
    with Image.open(io.BytesIO(data)) as image:
        loop = int(image.info.get("loop", 0) or 0)
        durations: list[int] = []
        frames: list[bytes] = []
        for index in range(image.n_frames):
            image.seek(index)
            durations.append(int(image.info.get("duration", 0) or 0))
            frames.append(image.convert("RGBA").tobytes())
        return image.size, loop, tuple(durations), tuple(frames)


def _gif_pixels_and_timing_equal(before: bytes, after: bytes) -> bool:
    try:
        return _gif_render_signature(before) == _gif_render_signature(after)
    except (OSError, ValueError):
        return False


def _gif_structure_and_timing_equal(before: bytes, after: bytes) -> bool:
    try:
        before_size, before_loop, before_durations, before_frames = _gif_render_signature(before)
        after_size, after_loop, after_durations, after_frames = _gif_render_signature(after)
        return (
            before_size == after_size
            and before_loop == after_loop
            and before_durations == after_durations
            and len(before_frames) == len(after_frames)
        )
    except (OSError, ValueError):
        return False


def _optimizer_parent(runtime_dir: Path | None) -> Path:
    parent = (runtime_dir or PROJECT_ROOT / ".runtime").resolve()
    parent.mkdir(parents=True, exist_ok=True)
    return parent


def _optimize_png_losslessly(
    data: bytes,
    runtime_dir: Path | None = None,
    cancel: CancelCallback | None = None,
) -> bytes:
    """Recompress PNG scanlines without changing decoded RGBA pixels."""
    if not OXIPNG_EXE.is_file():
        return data
    _check_cancel(cancel)
    with tempfile.TemporaryDirectory(prefix="oxipng-", dir=_optimizer_parent(runtime_dir)) as temp_value:
        temp_dir = Path(temp_value)
        source_path = temp_dir / "source.png"
        output_path = temp_dir / "optimized.png"
        source_path.write_bytes(data)
        command = [
            str(OXIPNG_EXE),
            "--opt",
            "4",
            "--zopfli",
            "--zi",
            "10",
            "--ziwi",
            "3",
            "--threads",
            "1",
            "--timeout",
            "60",
            "--nx",
            "--quiet",
            "--out",
            str(output_path),
            str(source_path),
        ]
        try:
            completed = subprocess.run(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
                timeout=120,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError):
            return data
        _check_cancel(cancel)
        if completed.returncode != 0 or not output_path.is_file():
            return data
        optimized = output_path.read_bytes()
    if len(optimized) < len(data) and _png_pixels_equal(data, optimized):
        return optimized
    return data


def _optimize_gif_losslessly(
    data: bytes,
    runtime_dir: Path | None = None,
    cancel: CancelCallback | None = None,
) -> bytes:
    """Optimize changed rectangles without changing rendered frames or timing."""
    if not GIFSICLE_EXE.is_file():
        return data
    _check_cancel(cancel)
    with tempfile.TemporaryDirectory(prefix="gifsicle-", dir=_optimizer_parent(runtime_dir)) as temp_value:
        temp_dir = Path(temp_value)
        source_path = temp_dir / "source.gif"
        output_path = temp_dir / "optimized.gif"
        source_path.write_bytes(data)
        command = [
            str(GIFSICLE_EXE),
            "--optimize=3",
            "--careful",
            "--no-comments",
            "--no-names",
            "--output",
            str(output_path),
            str(source_path),
        ]
        try:
            completed = subprocess.run(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
                timeout=120,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError):
            return data
        _check_cancel(cancel)
        if completed.returncode != 0 or not output_path.is_file():
            return data
        optimized = output_path.read_bytes()
    if len(optimized) < len(data) and _gif_pixels_and_timing_equal(data, optimized):
        return optimized
    return data


def _optimize_gif_with_lossy_lzw(
    data: bytes,
    lossiness: int,
    runtime_dir: Path | None = None,
    cancel: CancelCallback | None = None,
) -> bytes:
    """Apply Gifsicle's lossy LZW while preserving animation structure and timing."""
    if not GIFSICLE_EXE.is_file() or lossiness <= 0:
        return data
    _check_cancel(cancel)
    with tempfile.TemporaryDirectory(prefix="giflossy-", dir=_optimizer_parent(runtime_dir)) as temp_value:
        temp_dir = Path(temp_value)
        source_path = temp_dir / "source.gif"
        output_path = temp_dir / "optimized.gif"
        source_path.write_bytes(data)
        command = [
            str(GIFSICLE_EXE),
            "--optimize=3",
            f"--lossy={max(1, min(200, lossiness))}",
            "--no-comments",
            "--no-names",
            "--output",
            str(output_path),
            str(source_path),
        ]
        try:
            completed = subprocess.run(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
                timeout=120,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError):
            return data
        _check_cancel(cancel)
        if completed.returncode != 0 or not output_path.is_file():
            return data
        optimized = output_path.read_bytes()
    if len(optimized) < len(data) and _gif_structure_and_timing_equal(data, optimized):
        return optimized
    return data


def _lossy_search_levels(maximum: int) -> tuple[int, ...]:
    if maximum <= 0:
        return ()
    standard_levels = (10, 20, 35, 50, 65, 75, 100, 125, 150, 175, 200)
    levels = {value for value in standard_levels if value <= maximum}
    levels.add(maximum)
    return tuple(sorted(levels))


def compress_png(
    data: bytes,
    target_bytes: int,
    progress: ProgressCallback | None,
    cancel: CancelCallback | None,
    runtime_dir: Path | None = None,
) -> tuple[CompressionChoice, bool]:
    _progress(progress, "正在进行 PNG 无损重压缩", 0.1)
    optimized = _optimize_png_losslessly(data, runtime_dir, cancel)
    _progress(progress, "正在验证 PNG 像素", 0.95)
    with Image.open(io.BytesIO(optimized)) as image:
        choice = CompressionChoice(optimized, image.size, 1)
    return choice, len(optimized) <= target_bytes


def compress_gif(
    data: bytes,
    target_bytes: int,
    progress: ProgressCallback | None,
    cancel: CancelCallback | None,
    runtime_dir: Path | None = None,
    gif_mode: str = "balanced",
    max_lossy_level: int = 75,
) -> tuple[CompressionChoice, bool]:
    _progress(progress, "正在进行 GIF 无损帧差优化", 0.1)
    lossless = _optimize_gif_losslessly(data, runtime_dir, cancel)
    with Image.open(io.BytesIO(lossless)) as image:
        best = CompressionChoice(lossless, image.size, image.n_frames)
    if len(lossless) <= target_bytes or gif_mode == "lossless" or max_lossy_level <= 0:
        _progress(progress, "正在验证 GIF 像素与时序", 0.95)
        return best, len(lossless) <= target_bytes

    levels = _lossy_search_levels(max_lossy_level)
    for index, level in enumerate(levels):
        _check_cancel(cancel)
        _progress(
            progress,
            f"正在尝试高质量有损 LZW（强度 {level}）",
            0.15 + 0.75 * index / max(1, len(levels)),
        )
        candidate_data = _optimize_gif_with_lossy_lzw(data, level, runtime_dir, cancel)
        if len(candidate_data) < len(best.data):
            with Image.open(io.BytesIO(candidate_data)) as image:
                best = CompressionChoice(candidate_data, image.size, image.n_frames, level)
        if len(candidate_data) <= target_bytes:
            _progress(progress, "正在验证 GIF 尺寸、帧数与时序", 0.95)
            return best, True

    _progress(progress, "正在验证 GIF 尺寸、帧数与时序", 0.95)
    return best, len(best.data) <= target_bytes


def process_image(
    data: bytes,
    manifest: dict[str, Any],
    progress: ProgressCallback | None = None,
    cancel: CancelCallback | None = None,
    filename: str | None = None,
    input_path: Path | None = None,
) -> ProcessResult:
    validated = validate_manifest(manifest)
    _progress(progress, "正在读取图片", 0.02)
    is_mp4 = bool(filename and Path(filename).suffix.lower() == ".mp4")
    if is_mp4:
        if len(data) < 12 or data[4:8] != b"ftyp":
            raise ProcessingError("invalid_mp4", "文件扩展名为 MP4，但内容不是有效的 MP4 容器。")
        if validated["video"] is None:
            raise ProcessingError("missing_video_options", "缺少 MP4 转 GIF 参数。")
        if input_path is None:
            raise ProcessingError("missing_video_file", "MP4 临时文件不可用。")
        source = decode_video(input_path, validated["video"], progress, cancel)
    else:
        if validated["video"] is not None:
            raise ProcessingError("unexpected_video_options", "只有 MP4 文件可以使用视频转换参数。")
        source = load_source(data)
    _check_cancel(cancel)

    operations = validated["operations"]
    frames = apply_operations(source.frames, operations, progress, cancel)
    compression = validated["compression"]
    warnings: list[str] = []

    if compression and source.image_format not in {"PNG", "GIF"}:
        raise ProcessingError("compression_not_supported", "目标体积压缩仅支持 PNG 和 GIF。")

    if (
        not is_mp4
        and not operations
        and compression
        and compression["scalePercent"] == 100
        and len(data) <= compression["targetBytes"]
    ):
        _progress(progress, "原文件已满足目标体积", 1.0)
        return ProcessResult(
            data=data,
            image_format=source.image_format,
            width=source.original_size[0],
            height=source.original_size[1],
            frame_count=len(source.frames),
            target_reached=True,
            warnings=[],
        )

    if source.image_format == "GIF":
        export_frames = resize_frames_for_output(
            frames,
            compression["scalePercent"] if compression else 100,
            progress,
            cancel,
        )
        if compression and compression["scalePercent"] < 100:
            warnings.append(
                f"已按设置将输出尺寸调整为 {export_frames[0].width} × {export_frames[0].height}（{compression['scalePercent']}%）。"
            )
        video_colors = int(validated["video"]["colors"]) if is_mp4 else 256
        encoded = (
            data
            if not is_mp4 and not operations and (not compression or compression["scalePercent"] == 100)
            else encode_gif_candidate(export_frames, source.durations, source.loop, video_colors)
        )
        if compression:
            choice, reached = compress_gif(
                encoded,
                compression["targetBytes"],
                progress,
                cancel,
                input_path.parent if input_path else None,
                compression["gifMode"],
                compression["gifLossyLevel"],
            )
            if choice.lossy_level is not None:
                warnings.append(
                    f"已使用高质量有损 LZW（强度 {choice.lossy_level}）；保留所选尺寸、帧数和时序，但会产生轻微像素误差。"
                )
            if not reached:
                if compression["gifMode"] == "lossless":
                    warnings.append("严格无损优化已到极限；未改变所选尺寸上的颜色或帧数，但未达到目标体积。")
                else:
                    warnings.append(
                        f"已尝试到有损强度 {compression['gifLossyLevel']}；为避免减色、额外缩放或抽帧，未达到目标体积。"
                    )
            _progress(progress, "处理完成", 1.0)
            return ProcessResult(
                choice.data,
                "GIF",
                choice.size[0],
                choice.size[1],
                choice.frame_count,
                reached,
                warnings,
            )
        _progress(progress, "处理完成", 1.0)
        return ProcessResult(encoded, "GIF", export_frames[0].width, export_frames[0].height, len(export_frames), None, warnings)

    if source.image_format == "PNG":
        export_frames = resize_frames_for_output(
            frames,
            compression["scalePercent"] if compression else 100,
            progress,
            cancel,
        )
        if compression and compression["scalePercent"] < 100:
            warnings.append(
                f"已按设置将输出尺寸调整为 {export_frames[0].width} × {export_frames[0].height}（{compression['scalePercent']}%）。"
            )
        encoded = (
            data
            if not operations and (not compression or compression["scalePercent"] == 100)
            else encode_static(export_frames[0], "PNG", source.icc_profile)
        )
        if compression:
            choice, reached = compress_png(
                encoded,
                compression["targetBytes"],
                progress,
                cancel,
                input_path.parent if input_path else None,
            )
            if not reached:
                warnings.append("严格无损优化已到极限；为避免改色或额外缩放，未达到目标体积。")
            _progress(progress, "处理完成", 1.0)
            return ProcessResult(
                choice.data,
                "PNG",
                choice.size[0],
                choice.size[1],
                1,
                reached,
                warnings,
            )
        _progress(progress, "处理完成", 1.0)
        return ProcessResult(encoded, "PNG", export_frames[0].width, export_frames[0].height, 1, None, warnings)

    encoded = encode_static(frames[0], source.image_format, source.icc_profile)
    _progress(progress, "处理完成", 1.0)
    return ProcessResult(
        encoded,
        source.image_format,
        frames[0].width,
        frames[0].height,
        1,
        None,
        warnings,
    )


def build_output_name(
    original_name: str, extension: str, has_operations: bool, compressed: bool, converted: bool = False
) -> str:
    stem = Path(original_name).stem.strip() or "image"
    if has_operations and compressed:
        suffix = "_mosaic_compressed"
    elif has_operations:
        suffix = "_mosaic"
    elif converted and compressed:
        suffix = "_converted_compressed"
    elif converted:
        suffix = "_converted"
    else:
        suffix = "_compressed" if compressed else "_mosaic"
    return f"{stem}{suffix}{extension}"
