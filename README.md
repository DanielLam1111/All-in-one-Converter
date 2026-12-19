# All-in-one Converter

An open-source universal Windows file format converter that can convert almost any format you want. Drop files, paste from clipboard (`Ctrl+V`), or right-click directly from Windows File Explorer — **All-in-one Converter** automatically detects your file format and dynamically presents all valid target formats and format-specific conversion options.

---

## Features

- **Three Seamless Entry Workflows**
  1. **Drag & Drop** single or multiple files/folders directly into the window.
  2. **Clipboard Paste (`Ctrl+V`)**: Paste copied files/folders from Explorer, screenshots (`Win+Shift+S`) or copied web images, or copied file paths.
  3. **Windows Explorer Right-Click Context Menu**: Select one or multiple files in File Explorer and choose *"Convert with All-in-one Converter"*. Built-in single-instance IPC automatically merges multi-file selections into the same open batch queue.
- **Auto-Detection & Dynamic Format Options**
  - Combines extension normalization, magic-byte sniffing, and `Pillow` / `ffprobe` metadata probing.
  - Dynamically renders the right controls for each conversion:
    - **PNG → JPG / WEBP**: Compression quality slider (1–100%), rotation & flip, transparency background fill, resize presets/custom dimensions, EXIF stripping.
    - **HEVC / MKV / MOV → MP4**: Output resolution (`4K`, `1080p`, `720p`, `480p`, `Custom`), video codec (`H.264 CPU`, **Auto GPU Hardware Acceleration NVENC/QSV/AMF**, `H.265`, `Stream Copy`), CRF quality, encoding preset, FPS, time-range trimming, and frame snapshots (`PNG`/`JPG`).
    - **MP4 → MP3 / WAV / FLAC**: Extract and trim audio directly from video with dynamic sample rate, bitrate, and channel controls.
    - **WAV → MP3 / FLAC / OPUS**: Sample rate (`48000` / `44100` / `32000` / `22050` / `16000 Hz`), bitrate (`320k`–`64k`), stereo/mono channels, and start/end trimming.
    - **PDF**: Render to `PNG`/`JPG` (DPI & page range), extract text, or **compress & split pages (`PDF → PDF`)**.
- **Live Non-Blocking File Previews & Conversion History**
  - Asynchronous cached previews for images (with checkerboard transparency background), video frames, PDF page 1, audio waveforms, and text/data snippets — automatically hidden for non-previewable archives like ZIP/7Z.
  - **Conversion History Drawer**: Tracks before/after file sizes (e.g. `1.5 MB → 240 KB (-84%)`) with one-click **Copy File to Clipboard** and **Open Folder**.
- **Flexible Queue & Multi-File Merge Actions**
  - Convert just the **selected file** (auto-removes from the queue on completion) or **Convert All** in parallel.
  - **Multi-File Merge**: Combine multiple images into a single **PDF** or animated **GIF**, merge multiple **PDFs**, or pack any set of files into **ZIP / 7Z / TAR.GZ / TAR**.
- **Multilingual & Themeable**
  - **English by default**, with instant live switching across **English, 繁體中文, 简体中文, 日本語, 한국어, and Español** (auto-discovered from `src/i18n/*.json` so adding a new language takes a single JSON file), plus **Dark** and **Light** themes.
- **Zero-Friction FFmpeg Setup**
  - Automatically detects system `ffmpeg` or provides a **one-click in-app Auto-Download FFmpeg** button if missing.

---

## Supported Formats

| Category | Input Formats | Output Formats |
| :--- | :--- | :--- |
| **Image** | PNG, JPG/JPEG, WEBP, BMP, TIFF, GIF, ICO, HEIC/HEIF, AVIF | JPG, PNG, WEBP, PDF, BMP, TIFF, ICO, GIF |
| **Video** | MP4, MKV, MOV, AVI, WEBM, HEVC/H.265, FLV, WMV, M4V, TS | MP4, MKV, WEBM, MOV, AVI, GIF, MP3, WAV, FLAC, AAC, M4A, OGG, OPUS, PNG, JPG |
| **Audio** | WAV, MP3, FLAC, AAC, M4A, OGG, OPUS, WMA, AIFF | MP3, WAV, FLAC, AAC, M4A, OGG, OPUS |
| **Document** | PDF, MD, TXT, HTML, DOCX | PNG, JPG (from PDF), PDF (compress/split), HTML, TXT, MD, DOCX |
| **Archive** | ZIP, 7Z, TAR, TAR.GZ / TGZ | ZIP, 7Z, TAR, TAR.GZ |
| **Data** | CSV, XLSX, JSON, YAML/YML | CSV, XLSX, JSON, YAML |

---

## Download & Install (End Users)

No Python installation required. Download the latest Windows release from the **[Releases](https://github.com/DanielLam1111/All-in-one-Converter/releases)** page:

- **Installer (Recommended)**: `AllInOneConverter-Setup-*.exe` — fast cold-start installation (no per-launch extraction), no administrator privileges required, with optional right-click context menu registration.
- **Portable**: `AllInOneConverter-Portable-win64.zip` — extract and run `AllInOneConverter.exe`.

> **Note on Video & Audio Conversion**: Video and audio transcoding uses [FFmpeg](https://ffmpeg.org/). If `ffmpeg` is already on your system `PATH` (or placed inside the app's `bin/` folder), it is detected automatically; otherwise, you can point to `ffmpeg.exe` in **Settings**.

---

## Windows Right-Click Context Menu

Open the app → click **Settings** → click **Install Context Menu** (registers per-user under `HKCU`, no administrator privileges needed).
- **Windows 10**: Appears directly in the file right-click menu.
- **Windows 11**: Appears under **Show more options** (`Shift + Right-Click`).

---

## Run from Source (Developers)

Requirements: Windows 10/11, Python 3.11+, and `ffmpeg` on `PATH` (for video/audio).

```powershell
# 1. Create a virtual environment and install dependencies
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt

# 2. Launch the GUI
.\.venv\Scripts\python.exe src\main.py

# 3. Run the automated test suite
.\.venv\Scripts\pytest.exe -v
```

### Building the Windows Installer & Portable Package

The build script uses PyInstaller `--onedir` (for instant startup without repeated temp extraction) and Inno Setup:

```powershell
# Build dist/AllInOneConverter/, portable ZIP, and Setup.exe (if Inno Setup 6 is installed)
.\build_exe.ps1

# Optional: bundle your local ffmpeg.exe / ffprobe.exe into the build
.\build_exe.ps1 -BundleFFmpeg
```

---

## Adding a Custom Converter

All-in-one Converter uses a modular plugin-style registry (`src/core/registry.py`):

1. Create a new subclass of `BaseConverter` in `src/core/converters/`.
2. Define `supported_inputs`, `get_target_formats()`, `get_options()` (returning `OptionSpec` descriptors), and `convert()`.
3. Register your converter in `create_default_registry()` (`src/core/converters/__init__.py`) — the GUI automatically discovers it and generates its dynamic options form.

---

## License

MIT License — see [LICENSE](LICENSE) for details.
