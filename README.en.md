# Yinge · Image & GIF Privacy Toolkit

[中文说明](README.md)

Yinge is a Windows desktop-local tool for masking and compressing images and animated GIFs, with MP4-to-GIF conversion. Files are processed by a service running on your computer. They are not uploaded to an external service, and source files are never overwritten.

## Features

- Drag and drop or choose PNG, JPG/JPEG, WebP, GIF, and MP4 files.
- Three masking effects: straight black line, Gaussian area blur, and solid-color cover.
- Rectangle selection and round brush painting for blur and cover effects.
- Undo, redo, delete selected edit, clear all, zoom, and fit-to-window controls.
- Apply the same edits to every GIF frame while preserving frame count, per-frame duration, and loop settings.
- Compress PNG/GIF files toward a target file size and select proportional output dimensions from 10% to 100%, with live pixel dimensions in the UI.
- High-quality lossy LZW and strict lossless GIF compression modes, without default color reduction or frame dropping.
- Convert a selected MP4 range to GIF with frame-rate, width, color-count, and loop controls.
- Switch the web interface between 中文 and English at any time. The selection is remembered locally.

## Requirements

### Running the prebuilt application

- Windows 10 or 11, x64.
- Python 3.10 or newer; Python 3.12 is recommended.
- `pip`.
- A modern browser such as Edge, Chrome, or Firefox.
- About 150 MB of free space, excluding optional frontend development dependencies.

Runtime Python packages are pinned in [`requirements.txt`](requirements.txt):

- Flask 3.0.3
- Pillow 10.4.0

MP4 decoding uses the bundled `imageio-ffmpeg 0.6.0 / FFmpeg 7.1`. OxiPNG and Gifsicle are also included, so no system-wide media tools are required. The bundled binaries target Windows x64; other platforms need equivalent native binaries.

### Rebuilding or developing

- Node.js 20, 22, or 24 and newer.
- npm.
- Python test dependencies from [`requirements-dev.txt`](requirements-dev.txt).

## Quick start

```powershell
git clone https://github.com/Yorshka-G/CleanGifTools.git
cd CleanGifTools
py -3 -m venv .venv
& '.\.venv\Scripts\python.exe' -m pip install -r requirements.txt
powershell -NoProfile -File .\start_tool.ps1
```

If the Python launcher (`py`) is unavailable, create the environment with:

```powershell
python -m venv .venv
```

`start_tool.ps1` prefers the repository-local `.venv`, selects an available `127.0.0.1` port, and opens the browser. Close the launch window or press `Ctrl+C` to stop the service.

The repository includes a prebuilt `dist` directory. Node.js is not required unless you want to rebuild or modify the frontend.

## Rebuild and test

```powershell
& '.\.venv\Scripts\python.exe' -m pip install -r requirements-dev.txt
powershell -NoProfile -File .\build_tool.ps1
```

The build script keeps the npm cache inside the repository, then runs `npm ci`, frontend tests, backend tests, and the production build.

Equivalent manual commands:

```powershell
npm ci
npm test
& '.\.venv\Scripts\python.exe' -m pytest -q
npm run build
```

## Compression behavior

- PNG: lossless recompression with OxiPNG filter search and a Zopfli data stream at the selected output dimensions. Colors are not intentionally reduced.
- GIF high-quality mode: starts with Gifsicle `-O3` lossless frame-difference optimization, then gradually increases lossy LZW up to the user-selected limit when necessary.
- GIF strict lossless mode: does not use lossy LZW and preserves pixels, frame count, and timing at the selected dimensions.
- Output dimensions: default to 100%. Lanczos proportional resampling runs once only when the user moves the size slider below 100%.
- If a target file size cannot be reached, the smallest valid result is returned with a clear warning.

## Files and privacy

- The service only listens on `127.0.0.1` and does not call an external processing API.
- Source files are never overwritten.
- Uploads, job results, and temporary files stay in the repository-local `.runtime` directory.
- Cancelled jobs and jobs idle for 30 minutes are removed automatically.
- A result leaves the project directory only when the user downloads it through the browser.

## Supported formats and limits

- One file at a time, up to 250 MB.
- MP4 conversion is limited to 900 output frames per job.
- Animated WebP and APNG are not supported. They are rejected instead of being silently flattened.
- JPG and WebP support masking and same-format export. Target-size compression is available for PNG, GIF, and MP4 conversion results.
- The bundled FFmpeg, OxiPNG, and Gifsicle executables target Windows x64.

## Repository layout

```text
backend/             Flask service and Pillow processing
src/                 React/TypeScript frontend source
tests/               Backend tests
dist/                Prebuilt web interface
video_vendor/        imageio-ffmpeg and FFmpeg
lossless_vendor/     OxiPNG and Gifsicle
requirements*.txt    Python dependencies
start_tool.ps1       Launcher
build_tool.ps1       Test and build script
LICENSE              MIT license for the original project code
THIRD_PARTY_NOTICES.md Third-party component list and provenance
LICENSES/            License texts for redistributed third-party software
```

## License and third-party code

The original project code is released under the [MIT License](LICENSE), with `Copyright (c) 2026 Yorshka-G`. Third-party code and executables keep their own licenses. The project license does not change those terms.

| Component | Version | Use in this project | License |
| --- | --- | --- | --- |
| React / React DOM | 19.2.8 | Web interface | MIT |
| gifuct-js | 2.1.2 | Animated GIF preview decoding | MIT |
| lucide-react | 0.468.0 | Interface icons | ISC |
| Flask | 3.0.3 | Local HTTP service | BSD 3-Clause |
| Pillow | 10.4.0 | Image and GIF processing | HPND |
| imageio-ffmpeg | 0.6.0 | Python wrapper for FFmpeg | BSD 2-Clause |
| FFmpeg | 7.1 essentials build | MP4 probing and frame decoding | GPL-3.0-or-later |
| OxiPNG | 10.2.0 | Lossless PNG recompression | MIT |
| Gifsicle | 1.95 | GIF optimization and optional lossy LZW compression | GPL-2.0-only |

[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) contains copyright notices, source links, binary hashes, and license locations. License texts for software distributed with the repository are in [`LICENSES`](LICENSES). Download provenance and release archive checksums for OxiPNG and Gifsicle are also recorded in [`lossless_vendor/SOURCES.md`](lossless_vendor/SOURCES.md). Exact npm versions, transitive dependencies, and license identifiers are recorded in [`package-lock.json`](package-lock.json).

Redistributing the bundled FFmpeg or Gifsicle executables requires compliance with their GPL terms, including the license notice and corresponding source requirements.
