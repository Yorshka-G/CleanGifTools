from __future__ import annotations

import io
import random
import shutil
import uuid
from pathlib import Path

import pytest
from PIL import Image, ImageSequence

from backend.processing import (
    ProcessingError,
    _gif_pixels_and_timing_equal,
    _gif_structure_and_timing_equal,
    _optimize_gif_losslessly,
    _optimize_gif_with_lossy_lzw,
    _optimize_png_losslessly,
    _png_pixels_equal,
    apply_operation,
    build_output_name,
    compress_gif,
    compress_png,
    encode_gif_candidate,
    process_image,
    validate_manifest,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def png_bytes(size: tuple[int, int] = (80, 60)) -> bytes:
    image = Image.new("RGBA", size, (240, 80, 40, 255))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def gif_bytes() -> bytes:
    frames = [
        Image.new("RGBA", (40, 30), (255, 0, 0, 255)),
        Image.new("RGBA", (40, 30), (0, 255, 0, 255)),
        Image.new("RGBA", (40, 30), (0, 0, 255, 180)),
    ]
    buffer = io.BytesIO()
    frames[0].save(
        buffer,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=[40, 80, 120],
        loop=2,
        disposal=2,
    )
    return buffer.getvalue()


def rich_color_frame(size: tuple[int, int] = (144, 96), phase: int = 0) -> Image.Image:
    image = Image.new("RGBA", size)
    randomizer = random.Random(4200 + phase)
    pixels = []
    for y in range(size[1]):
        for x in range(size[0]):
            noise = randomizer.randint(-42, 42)
            pixels.append(
                (
                    max(0, min(255, round(x * 255 / max(1, size[0] - 1)) + noise)),
                    max(0, min(255, round(y * 255 / max(1, size[1] - 1)) - noise)),
                    max(0, min(255, round((x + y) * 255 / max(1, sum(size) - 2)) + noise // 2)),
                    255,
                )
            )
    image.putdata(pixels)
    return image


def test_line_is_straight_black_and_uses_normalized_coordinates() -> None:
    frame = Image.new("RGBA", (100, 100), "white")
    result = apply_operation(
        frame,
        {
            "kind": "line",
            "start": {"x": 0.1, "y": 0.1},
            "end": {"x": 0.9, "y": 0.9},
            "width": 0.08,
        },
    )
    assert result.getpixel((50, 50))[:3] == (0, 0, 0)
    assert result.getpixel((50, 20))[:3] == (255, 255, 255)


def test_cover_and_blur_only_affect_their_masks() -> None:
    frame = Image.new("RGBA", (100, 100), "white")
    for x in range(100):
        frame.putpixel((x, 50), (0, 0, 0, 255))

    blurred = apply_operation(
        frame,
        {
            "kind": "blur",
            "shape": {"type": "rect", "x": 0.25, "y": 0.25, "width": 0.5, "height": 0.5},
            "radius": 0.04,
        },
    )
    assert blurred.getpixel((50, 46)) != frame.getpixel((50, 46))
    assert blurred.getpixel((10, 50)) == frame.getpixel((10, 50))

    covered = apply_operation(
        frame,
        {
            "kind": "cover",
            "shape": {"type": "brush", "points": [{"x": 0.2, "y": 0.2}, {"x": 0.8, "y": 0.2}], "width": 0.1},
            "color": "#8b5cf6",
        },
    )
    assert covered.getpixel((50, 20))[:3] == (139, 92, 246)
    assert covered.getpixel((50, 80))[:3] == (255, 255, 255)


def test_gif_operations_apply_to_every_frame_and_preserve_timing() -> None:
    result = process_image(
        gif_bytes(),
        {
            "version": 1,
            "operations": [
                {
                    "kind": "cover",
                    "shape": {"type": "rect", "x": 0.1, "y": 0.1, "width": 0.3, "height": 0.3},
                    "color": "#000000",
                }
            ],
            "compression": None,
        },
    )
    assert result.data[:6] in {b"GIF87a", b"GIF89a"}
    with Image.open(io.BytesIO(result.data)) as image:
        assert image.n_frames == 3
        assert image.info.get("loop") == 2
        durations = []
        for frame in ImageSequence.Iterator(image):
            durations.append(frame.info.get("duration"))
            assert frame.convert("RGB").getpixel((8, 6)) == (0, 0, 0)
        assert durations == [40, 80, 120]


def test_png_compression_reaches_reasonable_target() -> None:
    source = png_bytes((320, 240))
    result = process_image(
        source,
        {"version": 1, "operations": [], "compression": {"targetBytes": max(100, len(source) // 2)}},
    )
    assert result.data.startswith(b"\x89PNG")
    assert len(result.data) <= max(100, len(source) // 2) or result.target_reached is False
    Image.open(io.BytesIO(result.data)).verify()


def test_png_lossless_optimizer_preserves_every_pixel_and_dimension() -> None:
    frame = rich_color_frame()
    source_buffer = io.BytesIO()
    frame.save(source_buffer, format="PNG", compress_level=0)
    source = source_buffer.getvalue()
    optimized = _optimize_png_losslessly(source)

    assert len(optimized) < len(source)
    assert _png_pixels_equal(source, optimized)
    with Image.open(io.BytesIO(source)) as before, Image.open(io.BytesIO(optimized)) as after:
        assert before.size == after.size
        assert before.convert("RGBA").tobytes() == after.convert("RGBA").tobytes()


def test_png_impossible_target_stays_lossless_and_reports_unreached() -> None:
    frame = rich_color_frame()
    source_buffer = io.BytesIO()
    frame.save(source_buffer, format="PNG", compress_level=0)
    source = source_buffer.getvalue()

    choice, reached = compress_png(source, 1, None, None)

    assert reached is False
    assert choice.size == frame.size
    assert _png_pixels_equal(source, choice.data)


def test_gif_lossless_optimizer_preserves_pixels_timing_loop_and_frames() -> None:
    frames = []
    for phase in range(4):
        frame = Image.new("RGBA", (120, 80), "white")
        for y in range(18, 42):
            for x in range(12 + phase * 14, 36 + phase * 14):
                frame.putpixel((x, y), (45, 125, 235, 255))
        frames.append(frame)
    durations = [40, 60, 80, 100]
    source = encode_gif_candidate(frames, durations, 2, 256)
    optimized = _optimize_gif_losslessly(source)

    assert len(optimized) < len(source)
    assert _gif_pixels_and_timing_equal(source, optimized)
    with Image.open(io.BytesIO(optimized)) as image:
        assert image.size == frames[0].size
        assert image.n_frames == len(frames)
        assert image.info.get("loop") == 2


def test_gif_impossible_target_stays_lossless_and_reports_unreached() -> None:
    frames = [rich_color_frame((96, 64), phase) for phase in range(4)]
    durations = [40, 60, 80, 100]
    source = encode_gif_candidate(frames, durations, 2, 256)
    choice, reached = compress_gif(source, 1, None, None, gif_mode="lossless")

    assert reached is False
    assert choice.size == frames[0].size
    assert choice.frame_count == len(frames)
    assert _gif_pixels_and_timing_equal(source, choice.data)


def test_gif_balanced_mode_uses_lossy_lzw_without_resizing_or_dropping_frames() -> None:
    frames = [rich_color_frame((128, 80), phase) for phase in range(5)]
    durations = [40, 60, 80, 100, 120]
    source = encode_gif_candidate(frames, durations, 3, 256)
    lossy = _optimize_gif_with_lossy_lzw(source, 75)

    assert len(lossy) < len(source)
    assert _gif_structure_and_timing_equal(source, lossy)
    assert not _gif_pixels_and_timing_equal(source, lossy)

    choice, reached = compress_gif(source, len(lossy), None, None, gif_mode="balanced", max_lossy_level=75)
    assert reached is True
    assert choice.lossy_level is not None
    assert choice.lossy_level <= 75
    assert choice.size == frames[0].size
    assert choice.frame_count == len(frames)
    assert _gif_structure_and_timing_equal(source, choice.data)


def test_gif_compression_manifest_defaults_and_limits() -> None:
    validated = validate_manifest(
        {"version": 1, "operations": [], "compression": {"targetBytes": 1024}}
    )
    assert validated["compression"]["gifMode"] == "balanced"
    assert validated["compression"]["gifLossyLevel"] == 75
    assert validated["compression"]["scalePercent"] == 100

    with pytest.raises(ProcessingError):
        validate_manifest(
            {
                "version": 1,
                "operations": [],
                "compression": {
                    "targetBytes": 1024,
                    "gifMode": "balanced",
                    "gifLossyLevel": 201,
                },
            }
        )

    for invalid_scale in (9, 101, 50.5, True):
        with pytest.raises(ProcessingError):
            validate_manifest(
                {
                    "version": 1,
                    "operations": [],
                    "compression": {
                        "targetBytes": 1024,
                        "scalePercent": invalid_scale,
                    },
                }
            )


def test_png_explicit_output_scale_uses_requested_dimensions() -> None:
    source = png_bytes((80, 60))
    result = process_image(
        source,
        {
            "version": 1,
            "operations": [],
            "compression": {
                "targetBytes": len(source) + 10_000,
                "scalePercent": 50,
            },
        },
    )

    assert result.target_reached is True
    assert (result.width, result.height) == (40, 30)
    assert any("40 × 30" in warning for warning in result.warnings)
    with Image.open(io.BytesIO(result.data)) as image:
        assert image.format == "PNG"
        assert image.size == (40, 30)


def test_gif_explicit_output_scale_preserves_animation_timing() -> None:
    source = gif_bytes()
    result = process_image(
        source,
        {
            "version": 1,
            "operations": [],
            "compression": {
                "targetBytes": len(source) + 10_000,
                "scalePercent": 50,
                "gifMode": "lossless",
            },
        },
    )

    assert result.target_reached is True
    assert (result.width, result.height) == (20, 15)
    assert result.frame_count == 3
    with Image.open(io.BytesIO(result.data)) as image:
        assert image.size == (20, 15)
        assert image.n_frames == 3
        assert image.info.get("loop") == 2
        assert [frame.info.get("duration") for frame in ImageSequence.Iterator(image)] == [40, 80, 120]


def test_original_bytes_are_returned_when_already_below_target() -> None:
    source = png_bytes()
    result = process_image(
        source,
        {"version": 1, "operations": [], "compression": {"targetBytes": len(source) + 100}},
    )
    assert result.data == source
    assert result.target_reached is True


def test_output_names() -> None:
    assert build_output_name("照片.png", ".png", True, False) == "照片_mosaic.png"
    assert build_output_name("a.gif", ".gif", False, True) == "a_compressed.gif"
    assert build_output_name("a.gif", ".gif", True, True) == "a_mosaic_compressed.gif"
    assert build_output_name("clip.mp4", ".gif", False, False, True) == "clip_converted.gif"
    assert build_output_name("clip.mp4", ".gif", False, True, True) == "clip_converted_compressed.gif"


def test_mp4_converts_to_gif_with_selected_parameters() -> None:
    import imageio_ffmpeg

    directory = PROJECT_ROOT / ".runtime" / "test-video" / uuid.uuid4().hex
    directory.mkdir(parents=True)
    video_path = directory / "sample.mp4"
    writer = imageio_ffmpeg.write_frames(
        video_path,
        (96, 64),
        fps=6,
        codec="libx264",
        macro_block_size=1,
        ffmpeg_log_level="error",
    )
    writer.send(None)
    try:
        for index in range(6):
            frame = Image.new("RGB", (96, 64), (235, 235, 235))
            for x in range(12):
                for y in range(12):
                    frame.putpixel((10 + index * 10 + x, 20 + y), (220, 60, 70))
            writer.send(frame.tobytes())
    finally:
        writer.close()

    try:
        data = video_path.read_bytes()
        result = process_image(
            data,
            {
                "version": 1,
                "operations": [
                    {
                        "kind": "line",
                        "start": {"x": 0.0, "y": 0.0},
                        "end": {"x": 1.0, "y": 1.0},
                        "width": 0.04,
                    }
                ],
                "compression": None,
                "video": {
                    "startSeconds": 0.0,
                    "endSeconds": 1.0,
                    "fps": 5,
                    "width": 64,
                    "colors": 64,
                    "loop": 0,
                },
            },
            filename="sample.mp4",
            input_path=video_path,
        )
        assert result.image_format == "GIF"
        assert result.width == 64
        assert 4 <= result.frame_count <= 6
        with Image.open(io.BytesIO(result.data)) as image:
            assert image.format == "GIF"
            assert image.n_frames == result.frame_count
            assert image.info.get("loop") == 0
            for frame in ImageSequence.Iterator(image):
                assert frame.convert("RGB").getpixel((16, 11)) == (0, 0, 0)
    finally:
        shutil.rmtree(directory, ignore_errors=True)
