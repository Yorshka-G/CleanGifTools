$ErrorActionPreference = 'Stop'

$projectRoot = (Resolve-Path -LiteralPath (Split-Path -Parent $MyInvocation.MyCommand.Path)).Path
$cacheRoot = Join-Path $projectRoot '.npm-cache'
$runtimeTemp = Join-Path $projectRoot '.runtime\temp'
$vendorRoot = Join-Path $projectRoot 'video_vendor'
$ffmpeg = Join-Path $vendorRoot 'imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v7.1.exe'
$oxipng = Join-Path $projectRoot 'lossless_vendor\oxipng\oxipng-10.2.0-x86_64-pc-windows-msvc\oxipng.exe'
$gifsicle = Join-Path $projectRoot 'lossless_vendor\gifsicle\gifsicle.exe'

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
    throw '未找到 Python 3。 / Python 3 was not found.'
}

function Invoke-ProjectPython {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments)
    $commandArguments = @($script:pythonCommand.Prefix) + $Arguments
    & $script:pythonCommand.Exe @commandArguments
}

Set-Location -LiteralPath $projectRoot
New-Item -ItemType Directory -Force -Path $cacheRoot, $runtimeTemp | Out-Null
$env:npm_config_cache = $cacheRoot
$env:TEMP = $runtimeTemp
$env:TMP = $runtimeTemp
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONUTF8 = '1'
$env:PYTHONPATH = $vendorRoot + [System.IO.Path]::PathSeparator + $env:PYTHONPATH

$script:pythonCommand = Resolve-PythonCommand
$npmCommand = Get-Command 'npm.cmd' -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $npmCommand) {
    throw '未找到 npm。请安装受支持的 Node.js 版本（20、22 或 24+）。 / npm was not found. Install a supported Node.js release (20, 22, or 24+).'
}
$npm = $npmCommand.Source
$nodeCommand = Get-Command 'node.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $nodeCommand) {
    throw '未找到 Node.js。 / Node.js was not found.'
}
& $nodeCommand.Source -e 'const major = Number(process.versions.node.split(".")[0]); process.exit(major === 20 || major === 22 || major >= 24 ? 0 : 1)'
if ($LASTEXITCODE -ne 0) {
    throw '需要 Node.js 20、22 或 24 及更高版本。 / Node.js 20, 22, or 24 and newer is required.'
}

Invoke-ProjectPython -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'
if ($LASTEXITCODE -ne 0) {
    throw '需要 Python 3.10 或更高版本。 / Python 3.10 or newer is required.'
}
Invoke-ProjectPython -c 'import flask, PIL, imageio_ffmpeg, pytest'
if ($LASTEXITCODE -ne 0) {
    throw '缺少 Python 依赖，请安装 requirements-dev.txt。 / Python dependencies are missing. Install requirements-dev.txt.'
}
foreach ($tool in @($ffmpeg, $oxipng, $gifsicle)) {
    if (-not (Test-Path -LiteralPath $tool -PathType Leaf)) {
        throw "缺少项目内图像处理组件：$tool / A bundled image-processing component is missing: $tool"
    }
}

Write-Host ''
Write-Host '正在安装前端依赖… / Installing frontend dependencies…' -ForegroundColor Cyan
& $npm ci
if ($LASTEXITCODE -ne 0) {
    throw "npm ci 失败，代码：$LASTEXITCODE / npm ci failed with exit code $LASTEXITCODE"
}

Write-Host '正在运行测试并构建网页… / Running tests and building the web interface…' -ForegroundColor Cyan
& $npm test
if ($LASTEXITCODE -ne 0) {
    throw "前端测试失败，代码：$LASTEXITCODE / Frontend tests failed with exit code $LASTEXITCODE"
}
Invoke-ProjectPython -m pytest -q
if ($LASTEXITCODE -ne 0) {
    throw "后端测试失败，代码：$LASTEXITCODE / Backend tests failed with exit code $LASTEXITCODE"
}
& $npm run build
if ($LASTEXITCODE -ne 0) {
    throw "前端构建失败，代码：$LASTEXITCODE / Frontend build failed with exit code $LASTEXITCODE"
}

Write-Host ''
Write-Host '构建完成，请运行 start_tool.ps1。 / Build complete. Run start_tool.ps1.' -ForegroundColor Green
