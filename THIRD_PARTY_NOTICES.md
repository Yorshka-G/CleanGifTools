# Third-party notices / 第三方软件声明

This repository contains or depends on software written by other projects. The
MIT license in [`LICENSE`](LICENSE) applies to the original project code owned
by Yorshka-G. It does not replace or alter any third-party license.

本仓库包含或依赖其他项目开发的软件。根目录 [`LICENSE`](LICENSE) 中的 MIT
许可证适用于 Yorshka-G 拥有的项目原创代码，不会替代或变更任何第三方许可证。

## Code included in the web application / 网页应用包含的代码

| Component | Version | Purpose | License and copyright | Source |
| --- | --- | --- | --- | --- |
| React and React DOM | 19.2.8 | User interface runtime | MIT, Copyright (c) Meta Platforms, Inc. and affiliates | <https://github.com/facebook/react/tree/v19.2.8> |
| gifuct-js | 2.1.2 | GIF decoding for the animated preview | MIT, Copyright (c) 2015 Matt Way | <https://github.com/matt-way/gifuct-js> |
| lucide-react | 0.468.0 | Interface icons | ISC, portions Copyright (c) Cole Bemis 2013-2022 and Lucide Contributors 2022 | <https://github.com/lucide-icons/lucide/tree/0.468.0> |

Their license texts are retained in [`LICENSES`](LICENSES). Exact npm versions
and the complete transitive dependency tree are recorded in
[`package-lock.json`](package-lock.json).

上述组件的许可证正文保存在 [`LICENSES`](LICENSES) 中。npm 的确切版本和完整间接
依赖树记录在 [`package-lock.json`](package-lock.json) 中。

## Bundled Python wrapper and native programs / 随仓库分发的 Python 封装与原生程序

### imageio-ffmpeg 0.6.0

- Purpose / 用途: locating and invoking the bundled FFmpeg executable / 定位并调用内附的 FFmpeg 可执行文件。
- License / 许可证: BSD 2-Clause.
- Copyright: Copyright (c) 2019-2025, imageio.
- Source / 源码: <https://github.com/imageio/imageio-ffmpeg/tree/v0.6.0>
- License text / 许可证正文: [`LICENSES/IMAGEIO-FFMPEG-BSD-2-CLAUSE.txt`](LICENSES/IMAGEIO-FFMPEG-BSD-2-CLAUSE.txt)

### FFmpeg 7.1 essentials build

- Purpose / 用途: MP4 probing and frame decoding / MP4 信息读取与逐帧解码。
- Distributed file / 分发文件: `video_vendor/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v7.1.exe`
- Reported build / 程序报告的构建: `7.1-essentials_build-www.gyan.dev`, static build with `--enable-gpl --enable-version3`.
- License / 许可证: GNU General Public License version 3 or any later version (`GPL-3.0-or-later`).
- Copyright: Copyright (c) 2000-2024 the FFmpeg developers.
- FFmpeg source reference / FFmpeg 源码参考: <https://github.com/FFmpeg/FFmpeg/tree/n7.1>
- Build provider and linked-library list / 构建提供方与链接库清单: <https://www.gyan.dev/ffmpeg/builds/>
- License text / 许可证正文: [`LICENSES/FFMPEG-GPL-3.0-OR-LATER.txt`](LICENSES/FFMPEG-GPL-3.0-OR-LATER.txt)
- SHA-256: `2CE797A0F88D7F067180338FB227F7B1928EA727BD9A4D7A1D022F7C52AF71A3`

The links above identify the upstream version and build provider. Anyone who
redistributes this executable must independently ensure that the complete
corresponding source remains available as required by the GPL.

以上链接用于标识上游版本和构建来源。再次分发该可执行文件时，分发者仍需按照 GPL
要求，确认完整的对应源码持续可获取。

### OxiPNG 10.2.0

- Purpose / 用途: lossless PNG recompression / PNG 无损重压缩。
- License / 许可证: MIT.
- Copyright: Copyright (c) 2016 Joshua Holmer.
- Source and binary provenance / 源码与二进制来源: [`lossless_vendor/SOURCES.md`](lossless_vendor/SOURCES.md)
- License text / 许可证正文: [`LICENSES/OXIPNG-MIT.txt`](LICENSES/OXIPNG-MIT.txt)
- SHA-256: `394FEF4CCBC6EE5A50BA96FE75AF3557C4365349EB80371EF9CCC76F903C2530`

### Gifsicle 1.95

- Purpose / 用途: GIF frame optimization and optional lossy LZW compression / GIF 帧差优化与可选的有损 LZW 压缩。
- License / 许可证: GNU General Public License version 2 only (`GPL-2.0-only`).
- Copyright: Copyright (c) 1997-2024 Eddie Kohler.
- Source and binary provenance / 源码与二进制来源: [`lossless_vendor/SOURCES.md`](lossless_vendor/SOURCES.md)
- License text / 许可证正文: [`LICENSES/GIFSICLE-GPL-2.0.txt`](LICENSES/GIFSICLE-GPL-2.0.txt)
- SHA-256: `6F60CC7F696AB4B861BF9E6FB5B4FD940B3CB6B9731E2EF04708334AF95A7DE4`

## Dependencies installed by the user / 由用户安装的依赖

The repository does not contain these packages. They are installed from the
version-pinned requirements files:

仓库不包含以下软件包；用户根据锁定版本的依赖文件自行安装：

| Component | Version | Use | License | Source |
| --- | --- | --- | --- | --- |
| Flask | 3.0.3 | Local HTTP service | BSD 3-Clause | <https://github.com/pallets/flask/tree/3.0.3> |
| Pillow | 10.4.0 | Image and GIF processing | HPND | <https://github.com/python-pillow/Pillow/tree/10.4.0> |
| pytest | 7.4.4 | Backend tests only | MIT | <https://github.com/pytest-dev/pytest/tree/7.4.4> |

Frontend build and test dependencies are declared in [`package.json`](package.json),
with exact resolved versions and license identifiers in
[`package-lock.json`](package-lock.json). Each package remains subject to its
own license.

前端构建及测试依赖声明在 [`package.json`](package.json) 中，确切解析版本与许可证
标识可在 [`package-lock.json`](package-lock.json) 中查看。每个软件包仍按各自的
许可证授权。
