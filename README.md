# 隐格 · 图片与 GIF 打码工具

[English README](README.en.md)

隐格是一款在 Windows 本机运行的图片/GIF 打码、压缩与 MP4 转 GIF 工具。文件只在本地服务中处理，不会上传到外部服务器，也不会覆盖原文件。

## 功能

- 支持拖放或选择 PNG、JPG/JPEG、WebP、GIF 和 MP4。
- 三种打码效果：黑色直线、区域高斯模糊、纯色条块遮挡。
- 模糊和遮挡均支持方框选择与圆头画笔涂抹。
- 支持撤销、重做、删除选中操作、全部清除、缩放和适应窗口。
- GIF 会把相同编辑应用到所有帧，并保留帧数、逐帧时长和循环设置。
- PNG/GIF 支持目标体积压缩，并可用 10%–100% 滑块设置等比输出尺寸；界面会实时显示具体宽高。
- GIF 提供高质量有损 LZW 和严格无损两种模式，不默认减色或抽帧。
- MP4 可设置起止时间、帧率、输出宽度、颜色数和循环次数，再转换为 GIF。
- 网页界面可随时切换中文和 English，并会记住选择。

## 运行要求

### 直接运行

- Windows 10/11 x64。
- Python 3.10 或更高版本；推荐 Python 3.12。
- `pip`。
- Edge、Chrome 或 Firefox 等现代浏览器。
- 约 150 MB 可用空间，不包含可选的前端开发依赖。

运行时 Python 依赖已固定在 [`requirements.txt`](requirements.txt)：

- Flask 3.0.3
- Pillow 10.4.0

MP4 解码使用仓库内附带的 `imageio-ffmpeg 0.6.0 / FFmpeg 7.1`，无需另行安装 FFmpeg。PNG/GIF 优化程序也随仓库提供。因此当前仓库面向 Windows x64；其他平台需要替换相应的二进制组件。

### 重新构建或开发

- Node.js 20、22 或 24 及更高版本。
- npm。
- [`requirements-dev.txt`](requirements-dev.txt) 中的 Python 测试依赖。

## 快速开始

```powershell
git clone https://github.com/Yorshka-G/CleanGifTools.git
cd CleanGifTools
py -3 -m venv .venv
& '.\.venv\Scripts\python.exe' -m pip install -r requirements.txt
powershell -NoProfile -File .\start_tool.ps1
```

如果系统没有 `py` 启动器，可以把创建虚拟环境的命令改为：

```powershell
python -m venv .venv
```

`start_tool.ps1` 会优先使用项目内的 `.venv`，自动选择空闲的 `127.0.0.1` 端口并打开浏览器。关闭启动窗口或按 `Ctrl+C` 即可停止服务。

仓库已经包含预构建的 `dist`。只使用应用时不需要安装 Node.js，也不需要重新构建前端。

## 重新构建

```powershell
& '.\.venv\Scripts\python.exe' -m pip install -r requirements-dev.txt
powershell -NoProfile -File .\build_tool.ps1
```

构建脚本会把 npm 缓存放在项目内，依次执行 `npm ci`、前端测试、后端测试和生产构建。

也可以分别运行：

```powershell
npm ci
npm test
& '.\.venv\Scripts\python.exe' -m pytest -q
npm run build
```

## 压缩方式

- PNG：在用户选择的输出尺寸上，使用 OxiPNG 的过滤器搜索和 Zopfli 数据流进行无损重压缩，不主动调整颜色。
- GIF 高质量模式：先执行 Gifsicle `-O3` 无损帧差优化；如果仍超过目标体积，再逐级尝试有损 LZW，直到达到用户设置的最大强度。
- GIF 严格无损模式：不使用有损 LZW，不改变所选尺寸上的像素、帧数或时序。
- 输出尺寸：默认 100%。只有用户主动调低滑块时，才使用 Lanczos 做一次等比重采样。
- 如果目标体积无法达到，工具会返回最小的有效结果并明确提示，不会伪报成功。

## 文件与隐私

- 服务只监听 `127.0.0.1`，不调用外部处理接口。
- 原文件永远不会被覆盖。
- 上传暂存、任务结果和临时文件位于项目内的 `.runtime`。
- 任务取消后或闲置 30 分钟后会自动清理。
- 只有用户点击下载后，浏览器才会把结果保存到用户选择的位置。

## 支持范围与限制

- 一次处理一个文件，单文件最大 250 MB。
- MP4 单次转换最多输出 900 帧。
- 动画 WebP 和 APNG 暂不支持；检测到后会显示错误，不会静默转成静态图。
- JPG/WebP 支持打码和原格式导出；目标体积压缩用于 PNG、GIF 和 MP4 转换结果。
- 当前附带的 FFmpeg、OxiPNG 和 Gifsicle 为 Windows x64 版本。

## 项目结构

```text
backend/             Flask 服务与 Pillow 图像处理
src/                 React/TypeScript 前端源码
tests/               后端测试
dist/                预构建网页
video_vendor/        imageio-ffmpeg 与 FFmpeg
lossless_vendor/     OxiPNG 与 Gifsicle
requirements*.txt    Python 依赖
start_tool.ps1       启动脚本
build_tool.ps1       测试与构建脚本
LICENSE              项目原创代码的 MIT 许可证
THIRD_PARTY_NOTICES.md 第三方组件清单与来源
LICENSES/            随仓库分发的第三方许可证正文
```

## 许可证与第三方代码

本项目原创代码采用 [MIT License](LICENSE)，版权署名为 `Copyright (c) 2026 Yorshka-G`。第三方代码和可执行文件仍按各自的许可证授权，项目的 MIT 许可证不会改变这些条款。

| 组件 | 版本 | 在项目中的用途 | 许可证 |
| --- | --- | --- | --- |
| React / React DOM | 19.2.8 | 网页界面 | MIT |
| gifuct-js | 2.1.2 | GIF 动画预览解码 | MIT |
| lucide-react | 0.468.0 | 界面图标 | ISC |
| Flask | 3.0.3 | 本地 HTTP 服务 | BSD 3-Clause |
| Pillow | 10.4.0 | 图片与 GIF 处理 | HPND |
| imageio-ffmpeg | 0.6.0 | FFmpeg 的 Python 封装 | BSD 2-Clause |
| FFmpeg | 7.1 essentials build | MP4 信息读取与逐帧解码 | GPL-3.0-or-later |
| OxiPNG | 10.2.0 | PNG 无损重压缩 | MIT |
| Gifsicle | 1.95 | GIF 优化与可选的有损 LZW 压缩 | GPL-2.0-only |

完整的版权声明、源码链接、二进制哈希和许可证位置见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。随仓库分发的许可证正文保存在 [`LICENSES`](LICENSES)；OxiPNG 和 Gifsicle 的下载来源与发布包校验值另见 [`lossless_vendor/SOURCES.md`](lossless_vendor/SOURCES.md)。npm 的确切版本、间接依赖和许可证标识记录在 [`package-lock.json`](package-lock.json) 中。

如果再次分发仓库内附带的 FFmpeg 或 Gifsicle 可执行文件，需要同时遵守对应的 GPL 条款，包括许可证声明和对应源码的提供要求。
