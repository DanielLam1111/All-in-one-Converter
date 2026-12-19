# All-in-one Converter

**All-in-one Converter** 是一款開源的 Windows 通用檔案格式轉換器，提供現代化桌面圖形介面（PySide6），支援**拖放檔案**與 **Windows 右鍵選單**兩種啟動方式，並根據輸入檔案格式自動顯示所有可行的轉換格式與專屬選項。

An open-source universal Windows file format converter with a modern desktop GUI (PySide6), supporting **Drag & Drop** and **Windows Explorer Right-Click Context Menu** integration, automatic format detection, dynamic conversion options, batch processing, and multi-file merge workflows.

---

## 主要功能 / Features

- **三種快速入口 / Three Entry Workflows**
  1. **拖放檔案或資料夾**至程式視窗（支援單檔與多檔批次轉換）。
  2. **剪貼簿貼上（`Ctrl+V`）**：支援貼上檔案總管複製的檔案／資料夾、截圖或網頁圖片、以及「複製為路徑」文字。
  3. **Windows 檔案總管右鍵選單**：「使用 All-in-one Converter 轉換」（內建單一執行個體 IPC，右鍵多選多個檔案會自動合併到同一個視窗的批次佇列）。
- **即時檔案預覽與靈活轉換 / Live Previews & Flexible Queue**
  - 自動非同步產生預覽（圖片含透明棋盤格、影片擷取畫面、PDF 首頁、音訊波形、文件與數據文字摘要；壓縮檔自動隱藏預覽區）。
  - 支援 **「轉換目前所選 / 轉換此檔案」**（完成後自動移出佇列）以及 **「全部轉換」** 批次處理。
- **自動格式偵測與動態選項 / Auto-Detection & Dynamic Options**
  - 結合副檔名、檔案 Magic Bytes 與 `ffprobe` / `Pillow` 中繼資料偵測。
  - 依照來源與目標格式自動呈現對應參數，例如：
    - `PNG → JPG`：壓縮品質（1–100%）、透明背景填充色、縮放尺寸、移除 EXIF。
    - `HEVC / MKV / MOV → MP4`：解析度（4K / 1080p / 720p / 480p / 自訂）、編碼器（H.264 / H.265 / 複製串流）、CRF 畫質、FPS、音軌處理。
    - `MP4 → MP3 / WAV / FLAC`：直接由影片擷取音訊，並自動切換為音訊採樣率、位元率、聲道選項。
    - `WAV → MP3`：採樣頻率（48000 / 44100 / 32000 / 22050 / 16000 Hz）、位元率（320k–64k）、立體聲 / 單聲道。
- **多檔合併功能 / Multi-File Merge Actions**
  - 多張圖片（可調順序）→ **合併為單一 PDF**（A4 / 符合原圖、邊距、品質）。
  - 多張圖片 → **合成 GIF 動圖**（每幀停留時間、寬度、循環）。
  - 多個 PDF → **合併為單一 PDF**。
  - 任意多個檔案 → **打包為 ZIP / 7Z / TAR.GZ / TAR**。
- **中英雙語與深淺色主題 / Bilingual & Theming**
  - 一鍵即時切換 **繁體中文 / English** 及 **Dark / Light** 主題。

---

## 支援格式矩陣 / Supported Formats

| 類別 Category | 輸入格式 Input | 輸出格式 Output |
| :--- | :--- | :--- |
| **圖片 Image** | PNG, JPG/JPEG, WEBP, BMP, TIFF, GIF, ICO, HEIC/HEIF, AVIF | JPG, PNG, WEBP, PDF, BMP, TIFF, ICO, GIF |
| **影片 Video** | MP4, MKV, MOV, AVI, WEBM, HEVC/H.265, FLV, WMV, M4V, TS | MP4, MKV, WEBM, MOV, AVI, GIF, MP3, WAV, FLAC, AAC, M4A, OGG, OPUS |
| **音訊 Audio** | WAV, MP3, FLAC, AAC, M4A, OGG, OPUS, WMA, AIFF | MP3, WAV, FLAC, AAC, M4A, OGG, OPUS |
| **文件 Document** | PDF, MD, TXT, HTML, DOCX | PNG, JPG (from PDF), PDF, HTML, TXT, MD, DOCX |
| **壓縮檔 Archive** | ZIP, 7Z, TAR, TAR.GZ / TGZ | ZIP, 7Z, TAR, TAR.GZ |
| **數據 Data** | CSV, XLSX, JSON, YAML/YML | CSV, XLSX, JSON, YAML |

---

## 快速開始（開發者）/ Quick Start (From Source)

需求：Windows 10/11、Python 3.11+（影片與音訊轉換需安裝 `ffmpeg` 並加入 `PATH`，或於設定指定路徑）。

```powershell
# 1. 建立虛擬環境並安裝依賴
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt

# 2. 啟動 GUI
.\.venv\Scripts\python.exe src\main.py

# 3. 執行自動化測試
.\.venv\Scripts\pytest.exe -v
```

### 啟用 Windows 右鍵選單 / Enable Right-Click Context Menu

開啟程式 → 點擊右上角 **「設定 / Settings」** → 點擊 **「一鍵安裝右鍵選單 / Install Context Menu」**（寫入 `HKCU`，**無需系統管理員權限**）。
- Windows 10：直接顯示於檔案右鍵選單。
- Windows 11：顯示於「顯示更多選項」（或按住 `Shift + 右鍵`）。

---

## 打包發行版 / Building Installer & Portable Release

本專案採用 PyInstaller **`--onedir`** 模式（避免 `--onefile` 每次啟動重複解壓縮造成延遲），搭配 **Inno Setup** 產生免管理員權限安裝程式：

```powershell
# 打包 --onedir 執行檔、免安裝 .zip 與（若有安裝 Inno Setup）Setup.exe
.\build_exe.ps1

# 若想一併內建本機 ffmpeg.exe / ffprobe.exe（開箱即用版）
.\build_exe.ps1 -BundleFFmpeg
```

---

## 擴充新格式轉換器 / Adding a New Converter

本專案採插件式註冊架構（`src/core/registry.py`）：
1. 在 `src/core/converters/` 新增一個繼承 `BaseConverter` 的類別。
2. 定義 `supported_inputs`、`get_target_formats()`、`get_options()`（回傳 `OptionSpec` 清單）與 `convert()`。
3. 在 `src/core/converters/__init__.py` 的 `create_default_registry()` 註冊即可，UI 會自動偵測並生成對應的動態選項面板。

---

## License

MIT License — see [LICENSE](LICENSE) for details.
