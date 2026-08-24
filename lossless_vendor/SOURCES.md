# 图像优化组件来源 / Image optimizer sources

## OxiPNG 10.2.0

- 项目 / Project: https://github.com/oxipng/oxipng
- Windows x64 发布包 / Windows x64 release: https://github.com/oxipng/oxipng/releases/download/v10.2.0/oxipng-10.2.0-x86_64-pc-windows-msvc.zip
- SHA-256: `A5AD52C9C288DC99C2EAE90DCAD73DEE64E39BF3F5AA5303C0FB55AC9C5F069B`
- 许可证 / License: MIT. The license text is retained in the bundled OxiPNG directory.

运行时只使用无损重压缩，不启用会改变像素通道的 `--alpha`、`--scale16` 等选项。

Runtime processing only uses lossless recompression. Options that alter pixel channels, such as `--alpha` and `--scale16`, are not used.

## Gifsicle 1.95 Windows x64

- 上游项目 / Upstream project: https://github.com/kohler/gifsicle
- 官网 / Official site: https://www.lcdf.org/gifsicle/
- Windows x64 发布包 / Windows x64 release: https://eternallybored.org/misc/gifsicle/releases/gifsicle-1.95-win64.zip
- SHA-256: `7E47DD0BFD5EE47F911464C57FAEED89A8709A7625DD1C449B16579889539EE8`
- 许可证 / License: the bundled license text is retained at `gifsicle/doc/COPYING`.

严格无损模式只使用 `--optimize=3`。高质量有损模式额外使用 Gifsicle 的 `--lossy=N`，默认最大强度为 75；不会调用 `--colors`、`--dither`、`--resize` 或删除帧参数。

Strict lossless mode only uses `--optimize=3`. High-quality lossy mode additionally uses Gifsicle's `--lossy=N`, with a default maximum level of 75. The application does not invoke `--colors`, `--dither`, `--resize`, or frame-removal options.
