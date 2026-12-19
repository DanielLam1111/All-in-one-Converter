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
    - **Images (incl. SVG)**: Compression quality slider (1–100%), **target max file size (KB)** auto-compression, rotation & flip, transparency fill, resize presets/custom dimensions, EXIF stripping, and **live estimated output size**.
    - **Video (HEVC / MKV / MOV / MP4)**: Output resolution (`4K`–`360p`/`Custom`), **target max file size (MB)**, Auto GPU Hardware Acceleration (NVENC/QSV/AMF), CRF, FPS, time-range trimming, **live ETA remaining time**, and frame snapshots (`PNG`/`JPG`).
    - **Audio (WAV / MP3 / FLAC / OPUS)**: Sample rate, bitrate, channels, **EBU R128 loudness normalization / volume gain**, and start/end trimming.
    - **PDF**: Render to `PNG`/`JPG`, extract text, **compress & split pages**, and **AES-256 password encryption / unlocking**.
    - **Archives (ZIP / 7Z / TAR / TAR.GZ)**: Repack between formats, preview internal file lists, or **one-click Extract to Folder**.
- **Interactive Previews, Presets, Tooltips & History**
  - Asynchronous cached previews (click any preview image to open full **Lightbox** view), **Quick Presets** (e.g. Form < 500 KB, Discord < 8 MB), **instant 6-language hover tooltips** on every format & option, drag-and-drop queue reordering, remembered format/window preferences, and **Conversion History** with before/after size comparison & one-click **Copy File**.
- **Native Windows 11 Fluent Design & Multilingual**
  - Authentic Windows 11 Dark/Light themes with native DWM titlebar sync, **English by default** with 6 languages (`EN`, `繁中`, `简中`, `日本語`, `한국어`, `ES`), custom output filename templates, one-click **Auto-Download FFmpeg**, and non-intrusive GitHub update notifications.

---

## Supported Formats

| Category | Input Formats | Output Formats |
| :--- | :--- | :--- |
| **Image** | PNG, JPG/JPEG, WEBP, BMP, TIFF, GIF, ICO, HEIC/HEIF, AVIF, SVG | JPG, PNG, WEBP, PDF, BMP, TIFF, ICO, GIF |
| **Video** | MP4, MKV, MOV, AVI, WEBM, HEVC/H.265, FLV, WMV, M4V, TS | MP4, MKV, WEBM, MOV, AVI, GIF, MP3, WAV, FLAC, AAC, M4A, OGG, OPUS, PNG, JPG |
| **Audio** | WAV, MP3, FLAC, AAC, M4A, OGG, OPUS, WMA, AIFF | MP3, WAV, FLAC, AAC, M4A, OGG, OPUS |
| **Document** | PDF, MD, TXT, HTML, DOCX | PNG, JPG (from PDF), PDF (compress/split/encrypt/unlock), HTML, TXT, MD, DOCX |
| **Archive** | ZIP, 7Z, TAR, TAR.GZ / TGZ | Extract to Folder, ZIP, 7Z, TAR, TAR.GZ |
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
