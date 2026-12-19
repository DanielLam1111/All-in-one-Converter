param(
    [switch]$BundleFFmpeg,
    [switch]$CreateZip = $true,
    [switch]$BuildInstaller = $true
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$PyInstaller = Join-Path $ProjectRoot ".venv\Scripts\pyinstaller.exe"

if (-not (Test-Path $Python)) {
    throw "Virtual environment not found at $Python. Run: python -m venv .venv; .\.venv\Scripts\pip install -r requirements.txt"
}

Write-Host "1. Generating Windows application icon (assets\app.ico)..." -ForegroundColor Cyan
& $Python -c "import sys; sys.path.insert(0, 'src'); from pathlib import Path; from ui.icon_generator import ensure_ico_file; ensure_ico_file(Path('assets/app.ico'))"

Write-Host "2. Building standalone directory (--onedir) with PyInstaller..." -ForegroundColor Cyan
& $PyInstaller `
    --noconfirm `
    --clean `
    --onedir `
    --windowed `
    --name "AllInOneConverter" `
    --icon "assets\app.ico" `
    --paths "src" `
    --add-data "src\i18n;i18n" `
    --hidden-import "pillow_heif" `
    --exclude-module "PySide6.QtWebEngineCore" `
    --exclude-module "PySide6.QtWebEngineWidgets" `
    --exclude-module "PySide6.QtWebEngineQuick" `
    --exclude-module "PySide6.QtQml" `
    --exclude-module "PySide6.QtQuick" `
    --exclude-module "PySide6.Qt3DCore" `
    --exclude-module "PySide6.Qt3DRender" `
    --exclude-module "PySide6.QtCharts" `
    --exclude-module "PySide6.QtMultimedia" `
    --exclude-module "PySide6.QtPdf" `
    --exclude-module "PySide6.QtPdfWidgets" `
    --exclude-module "onnxruntime" `
    --exclude-module "numpy" `
    --exclude-module "networkx" `
    --exclude-module "pymupdf_layout" `
    --exclude-module "pymupdf4llm" `
    --exclude-module "scipy" `
    --exclude-module "matplotlib" `
    --exclude-module "tkinter" `
    "src\main.py"

$DistDir = Join-Path $ProjectRoot "dist\AllInOneConverter"

if ($BundleFFmpeg) {
    Write-Host "3. Bundling FFmpeg binaries into dist\AllInOneConverter\bin\..." -ForegroundColor Cyan
    $BinDest = Join-Path $DistDir "bin"
    New-Item -ItemType Directory -Force -Path $BinDest | Out-Null

    $LocalBin = Join-Path $ProjectRoot "bin"
    $FfmpegSrc = if (Test-Path (Join-Path $LocalBin "ffmpeg.exe")) {
        Join-Path $LocalBin "ffmpeg.exe"
    } else {
        (Get-Command ffmpeg -ErrorAction SilentlyContinue).Source
    }

    if ($FfmpegSrc -and (Test-Path $FfmpegSrc)) {
        Copy-Item $FfmpegSrc -Destination $BinDest -Force
        $FfprobeSrc = Join-Path (Split-Path $FfmpegSrc) "ffprobe.exe"
        if (Test-Path $FfprobeSrc) {
            Copy-Item $FfprobeSrc -Destination $BinDest -Force
        }
        Write-Host "   Bundled FFmpeg from: $FfmpegSrc" -ForegroundColor Green
    } else {
        Write-Warning "FFmpeg not found; skipping bundle."
    }
}

if ($CreateZip) {
    $ZipPath = Join-Path $ProjectRoot "dist\AllInOneConverter-Portable-win64.zip"
    if (Test-Path $ZipPath) { Remove-Item $ZipPath -Force }
    Write-Host "4. Creating portable ZIP archive..." -ForegroundColor Cyan
    Compress-Archive -Path "$DistDir\*" -DestinationPath $ZipPath -CompressionLevel Optimal
    Write-Host "   Created: $ZipPath" -ForegroundColor Green
}

if ($BuildInstaller) {
    $IsccPaths = @(
        "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        "C:\Program Files\Inno Setup 6\ISCC.exe"
    )
    $Iscc = $IsccPaths | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $Iscc) {
        $Cmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
        if ($Cmd) { $Iscc = $Cmd.Source }
    }

    if ($Iscc) {
        Write-Host "5. Compiling Inno Setup installer (AllInOneConverter-Setup.exe)..." -ForegroundColor Cyan
        & $Iscc "installer.iss"
        Write-Host "   Installer created in Output\" -ForegroundColor Green
    } else {
        Write-Host "5. Inno Setup (ISCC.exe) not installed locally; skipped Setup.exe build." -ForegroundColor Yellow
        Write-Host "   Install Inno Setup 6 or run the GitHub Actions release workflow to build Setup.exe." -ForegroundColor Yellow
    }
}

Write-Host "Build completed successfully!" -ForegroundColor Green
