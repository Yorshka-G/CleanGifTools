$ErrorActionPreference = 'Stop'

$projectRoot = (Resolve-Path -LiteralPath (Split-Path -Parent $MyInvocation.MyCommand.Path)).Path
$runtimeRoot = Join-Path $projectRoot '.runtime'
$tempRoot = Join-Path $runtimeRoot 'temp'
$vendorRoot = Join-Path $projectRoot 'video_vendor'
$ffmpeg = Join-Path $vendorRoot 'imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v7.1.exe'
$oxipng = Join-Path $projectRoot 'lossless_vendor\oxipng\oxipng-10.2.0-x86_64-pc-windows-msvc\oxipng.exe'
$gifsicle = Join-Path $projectRoot 'lossless_vendor\gifsicle\gifsicle.exe'
$distribution = Join-Path $projectRoot 'dist\index.html'

function Resolve-PythonCommand {
    $venvPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
    if (Test-Path -LiteralPath $venvPython -PathType Leaf) {
        return [PSCustomObject]@{ Exe = $venvPython; Prefix = @() }
    }

    $launcher = Get-Command 'py.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($launcher) {
        return [PSCustomObject]@{ Exe = $launcher.Source; Prefix = @('-3') }
    }

    foreach ($name in @('python.exe', 'python3.exe')) {
        $command = Get-Command $name -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($command) {
            return [PSCustomObject]@{ Exe = $command.Source; Prefix = @() }
        }
    }

    throw '未找到 Python 3。请安装 Python 3.10 或更高版本，或在项目内创建 .venv。 / Python 3 was not found. Install Python 3.10 or newer, or create .venv in the project directory.'
}

Set-Location -LiteralPath $projectRoot
New-Item -ItemType Directory -Force -Path $runtimeRoot, $tempRoot | Out-Null
$env:TEMP = $tempRoot
$env:TMP = $tempRoot
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONUTF8 = '1'
$env:PYTHONPATH = $vendorRoot + [System.IO.Path]::PathSeparator + $env:PYTHONPATH

Write-Host ''
Write-Host '隐格 · 图片与 GIF 打码工具 / Yinge · Image & GIF Privacy Toolkit' -ForegroundColor Magenta
Write-Host '正在检查运行环境… / Checking runtime requirements…' -ForegroundColor DarkGray

$pythonCommand = Resolve-PythonCommand
$checkArguments = @($pythonCommand.Prefix) + @('-c', 'import sys, flask, PIL, imageio_ffmpeg; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)')
& $pythonCommand.Exe @checkArguments
if ($LASTEXITCODE -ne 0) {
    throw '需要 Python 3.10+ 和 requirements.txt 中的依赖。 / Python 3.10+ and the packages in requirements.txt are required.'
}

foreach ($tool in @($ffmpeg, $oxipng, $gifsicle)) {
    if (-not (Test-Path -LiteralPath $tool -PathType Leaf)) {
        throw "缺少项目内图像处理组件：$tool / A bundled image-processing component is missing: $tool"
    }
}
if (-not (Test-Path -LiteralPath $distribution -PathType Leaf)) {
    throw '缺少网页构建产物。请安装 requirements-dev.txt 后运行 build_tool.ps1。 / The web build is missing. Install requirements-dev.txt, then run build_tool.ps1.'
}

Write-Host '环境检查通过，正在启动本地服务… / Requirements satisfied. Starting the local service…' -ForegroundColor Green
$runArguments = @($pythonCommand.Prefix) + @('-m', 'backend.app')
& $pythonCommand.Exe @runArguments
if ($LASTEXITCODE -ne 0) {
    throw "本地服务异常退出，代码：$LASTEXITCODE / The local service stopped with exit code $LASTEXITCODE"
}
