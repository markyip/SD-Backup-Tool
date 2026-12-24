# SD Card Backup Tool | SD卡備份工具

<p align="center">
  <img src="assets/icon.png" alt="SD Card Backup Tool Icon" width="500">
</p>

![Version](https://img.shields.io/badge/version-1.5.0-blue)
![Downloads](https://img.shields.io/github/downloads/markyip/SD-Backup-Tool/total)
![License](https://img.shields.io/badge/license-MIT-green)

> A user-friendly tool for backing up files from SD cards to your computer.
> 一個簡單好用的 SD 卡檔案備份工具，備份至本機磁碟。

---

開發理念 | Project Purpose

This tool was created out of a personal need: helping my parent — a member of the older generation — enjoy their digital memories without struggling with technology. Tasks like copying photos from an SD card may seem trivial to tech-savvy users, but they can be overwhelming to others. This tool was designed with simplicity and clarity in mind, eliminating unnecessary options that could confuse rather than assist. My goal is to make file backup a pain-free, one-click process — so that everyone, regardless of technical background, can easily preserve their moments. ✨📸🔒

這個工具的開發初衷，來自於幫助我的父母 —— 一群對科技不那麼熟悉的長輩。對我們來說輕而易舉的操作，如從 SD 卡複製照片，對他們而言卻可能是困難重重。我希望透過這個工具，以「極簡易用」為核心設計理念，移除可能造成混淆的選項，讓備份過程盡可能簡單、直覺，幾乎只需一鍵即可完成備份，讓每個人都能輕鬆保存回憶。✨📸🔒

---

## 使用教學 | Quick Tutorial

![使用教學 | Tutorial](docs/tutorial.gif)

[觀看影片版 | Watch as a video](docs/tutorial.mp4)

## 功能特點 | Features

- 簡單直覽的使用者介面 / Simple and intuitive user interface
- 視覺化磁碟選擇和空間資訊 / Visual drive selection with space information
- 檔案類型偵測（照片、影片、RAW檔案） / File type detection (photos, videos, RAW files)
- **⚡ 多重來源支援** / **⚡ Multi-Source Support**
  - 手動資料夾選擇 / Manual folder selection fallback
  - 多裝置切換選單 / Multi-device selection dropdown
  - 詳細裝置資訊顯示 / Detailed source status display
- **🔥 MTP裝置支援** / **🔥 MTP Device Support**
  - 自動偵測手機、相機和運動相機（DJI Osmo Action、GoPro、Insta360）/ Automatic detection of phones, cameras and action cameras (DJI Osmo Action, GoPro, Insta360)
  - 專為手機最佳化的快速掃描 / Optimized high-speed scanning for mobile
  - 智慧型檔案類型識別 / Intelligent file type recognition
- 重複檔案偵測和跳過 / Duplicate file detection and skipping
- 多層資料夾結構組織 / Multi-level folder structure organization
- **🚀 高效能與穩定性** / **🚀 Performance & Stability**
  - 背景執行緒偵測，介面不卡頓 / Background thread detection, smooth UI
  - 每個檔案複製後都會檢查大小，不會留下不完整的檔案 / Every copy is size-checked; incomplete files are never left behind
  - 顯示速度與剩餘時間，可隨時取消 / Shows speed and time left; can be cancelled at any time

## 支援的檔案格式 | Supported File Formats 📷📹📑

### 照片格式 | Photo Formats

- JPEG (.jpg, .jpeg)
- PNG (.png)
- BMP (.bmp)
- GIF (.gif)
- HEIC / HEIF (.heic, .heif, .hif)
- WebP (.webp)
- TIFF (.tiff, .tif)
- Insta360 (.insp)

### RAW檔格式 | RAW File Formats

- Canon (.cr2, .cr3, .crw)
- Nikon (.nef)
- Sony (.arw, .sr2)
- Olympus (.orf)
- Panasonic (.rw2)
- Adobe (.dng)
- Fujifilm (.raf)
- Pentax (.pef)
- GoPro (.gpr)
- Generic (.raw)

### 影片格式 | Video Formats

- MP4 (.mp4)
- QuickTime (.mov)
- AVI (.avi)
- Matroska (.mkv)
- AVCHD (.mts, .m2ts)
- Windows Media (.wmv)
- Flash Video (.flv)
- 3GP (.3gp)
- iTunes Video (.m4v)
- MPEG (.mpg, .mpeg)
- 360° (.360, .insv, .osv)

## 系統需求 | Requirements

- Windows 10 或 11（64 位元）/ Windows 10 or 11 (64-bit)
- 從原始碼執行需要 Python 3.9–3.12 / Running from source needs Python 3.9–3.12

## 安裝方式 | Installation

### 選項 1: 安裝程式或免安裝版 / Installer or portable version

從 [Releases 頁面](https://github.com/markyip/SD-Backup-Tool/releases) 下載 / Download from the releases page:

- `SD_Backup_Tool_Installer_v*.exe` — 安裝程式，不需要系統管理員密碼 / Installer, no administrator password needed
- `SD_Backup_Tool.exe` — 免安裝，直接執行 / Portable, just run it

**解除安裝 / Uninstall:** Windows 設定 → 應用程式 → 相片影片備份工具。程式、設定和記錄檔會被移除，相片和備份不受影響。/ Windows Settings → Apps. The program, its settings and logs are removed; photos and backups are not touched.

### 選項 2: 從原始碼建置 / Building from Source

1. **複製儲存庫 / Clone the repository:**

   ```bash
   git clone https://github.com/markyip/SD-Backup-Tool.git
   cd SD-Backup-Tool
   ```

2. **建立虛擬環境 / Create a virtual environment:**

   ```bash
   python -m venv venv
   ```

3. **啟用虛擬環境 / Activate the virtual environment:**

   ```bash
   # Windows
   venv\Scripts\activate

   # Linux/Mac
   source venv/bin/activate
   ```

4. **建置 / Build:** `scripts\build_sd_backup_tool.bat`，或 / or:

   ```bash
   pip install -r requirements-build.txt
   python build_config/build.py
   ```

   免安裝版會建立在 `dist`；如已安裝 [Inno Setup 6](https://jrsoftware.org/isinfo.php)，也會建立安裝程式。/ The portable program is created in `dist`, plus the installer if Inno Setup 6 is present.

### 選項 3: 開發模式執行 / Development Mode

1. 完成上述步驟 1-3，再執行 `pip install -r requirements.txt` / Follow steps 1-3 above, then `pip install -r requirements.txt`
2. 直接使用 Python 執行 / Run directly:

   ```bash
   python main.py
   ```

3. 或使用批次檔 / Or use batch script:

   ```bash
   scripts\run_sd_backup_tool.bat
   scripts\run_sd_backup_tool_conda.bat
   ```

4. 執行測試 / Run the tests:

   ```bash
   python tests/test_core.py
   python tests/test_window.py
   ```

## 使用方式 | Usage

### SD卡備份 | SD Card Backup

1. 啟動應用程式 / Launch the application
2. 插入 SD 卡（會自動偵測並掃描）/ Insert SD card (auto-detected)
3. 選擇目標磁碟機 / Select target drive
4. 點擊「開始備份」/ Click "Start Backup"

### MTP裝置備份 | MTP Device Backup

1. 啟動應用程式 / Launch the application
2. 連接手機或相機到電腦 / Connect phone or camera to computer
3. 裝置會自動偵測並顯示 / Device will be auto-detected and displayed
4. 選擇目標磁碟機 / Select target drive
5. 點擊「開始備份」/ Click "Start Backup"

### DJI Osmo 及運動相機 | DJI Osmo and Action Cameras

1. 開啟相機，用 USB 資料線連接電腦 / Turn the camera on and connect it with a USB data cable
2. 相機螢幕出現提示時 / When the camera screen asks:
   - **Osmo Action 5 Pro:** 選擇「檔案傳輸」/ choose "File Transfer"
   - **Osmo Pocket:** 出現「Connect to computer?」時選擇「同意」/ choose "Accept" or "Agree"（較新型號為「檔案傳輸」/ "File Transfer" on newer models）
3. 程式會自動偵測並掃描，然後點擊「開始備份」/ It is detected and scanned automatically; then click "Start backup"

Osmo Pocket：請先取下手機轉接頭和擴充手柄，並使用機身底部的 USB-C 接口。/ Osmo Pocket: remove the phone adapter and any accessory handle, and use the USB-C port at the bottom of the camera.

Osmo 的內建儲存空間和 SD 卡會合併為一個來源，一次備份。/ An Osmo's internal storage and SD card are treated as one source and backed up together.

相機以 MTP 或磁碟機方式連接都可以。低解析度預覽檔（.LRF、.LRV）不會備份。/ Both MTP and drive-letter (USB storage) connections work. Low-resolution previews (.LRF, .LRV) are not backed up.

### 🎯 智慧功能 | Smart Features

- **自動檔案整理** / **Automatic file organization**: 按日期和類型分類 / Organized by date and type
- **智慧型重複跳過** / **Smart duplicate skipping**: 已備份的檔案會跳過；同名但不同的檔案會另存為「名稱 (2)」/ Files already backed up are skipped; different files with the same name are kept as "name (2)"
- **穩定視覺識別** / **Stable visual identification**: 固定磁碟代號配色 / Consistent drive letter coloring

## 語言 | Language

使用右上角的按鈕切換中文／English。/ Switch between Chinese and English with the button at the top right.

如要修改文字或新增語言，請編輯 `src/sd_backup_tool/locales/translations.py`。/ To change texts or add a language, edit that file.

## 專案結構 | Project Structure

```
sd_backup_tool/
├── assets/                          # 圖示與資源 / Icons & Assets
├── build_config/                   # 建置設定 / Build scripts
├── docs/                           # 說明文件 / Documentation
│   └── PROJECT_STRUCTURE.md        # 專案架構說明 / Project structure docs
├── scripts/                        # 批次工具 / Batch tools
├── src/                            # 原始碼 / Source Code
│   └── sd_backup_tool/             # 主要套件 / Main Package
│       ├── __main__.py             # 程式進入點 / Package Entry point
│       ├── core/                   # 核心模組 / Core logic
│       ├── locales/                # 多語言支援 / Multi-language support
│       └── ui/                     # 使用者介面 / User Interface
├── tests/                          # 測試工具 / Tests
├── main.py                         # 啟動器 / Launcher
├── requirements.txt                # 執行所需套件 / Runtime dependencies
├── requirements-build.txt          # 建置所需套件 / Build dependencies
├── LICENSE                         # 授權條款 / License
└── CHANGELOG.md                    # 版本發布記錄 / Changelog
```

### 🔧 核心技術特色 | Core Technical Features

**MTP 裝置整合 | MTP Device Integration**

- 直接使用 Windows Portable Devices (WPD) API / Uses the Windows Portable Devices (WPD) API directly
- 串流複製，可顯示進度、取消及驗證 / Streams files, so copies can show progress, be cancelled and be verified

**檔案組織系統 | File Organization System**

- 自動按日期分類 (Photos_YYYY/MM/DD) / Automatic date-based organization
- 重複檔案偵測與跳過 / Duplicate file detection and skipping
- 相機專用檔案格式支援 / Camera-specific file format support

**效能最佳化 | Performance Optimization**

- **非阻塞式 UI** / **Non-blocking UI**: 背景執行緒處理掃描與偵測 / Background thread scanning and detection
- **快取備份機制** / **Optimized Copying**: 1MB 緩衝區最佳化傳輸 / 1MB buffer optimized transfer

## 可用批次檔 | Available Scripts

### `build_sd_backup_tool.bat`

- 建置免安裝版和安裝程式 / Builds the portable program and the installer
- 自動檢查依賴、輸出至 `dist/` / Automatically checks dependencies and outputs to `dist/`

### `run_sd_backup_tool.bat`

- 使用 Python 執行應用程式 / Run with standard Python
- 適合開發者使用 / Suitable for developers

### `run_sd_backup_tool_conda.bat`

- 使用 Conda 環境執行 / Run with Conda environment
- 適合進階使用者 / Recommended for advanced users

## 開發者 | Developers

- **Mark Yip** - Lead Developer
- **Roo** - Co-Developer

## 參與貢獻 | Contributing

1. Fork 儲存庫 / Fork the repository
2. 建立功能分支 / Create a feature branch
3. 修改程式碼 / Make your changes
4. 提交 PR / Submit a pull request

## 疑難排解 | Troubleshooting

### MTP 裝置問題 | MTP Device Issues

**裝置未被偵測 | Device Not Detected**

- 在裝置螢幕上選擇「檔案傳輸」，而不是「僅充電」/ On the device, choose "File transfer", not "Charge only"
- 解鎖手機；iPhone 請按「信任」/ Unlock the phone; on an iPhone tap "Trust"
- 使用支援資料傳輸的 USB 線（有些線只能充電）/ Use a USB data cable (some only charge)
- 記錄檔 / Log file: `%LOCALAPPDATA%\SDBackupTool\logs\backup.log`

**檔案複製失敗 | File Copy Failures**

- 確保裝置有足夠的電量 / Ensure device has sufficient battery
- 檢查目標磁碟機空間 / Check destination drive space
- 重新連接後再備份一次，會從中斷的地方繼續 / Reconnect and back up again; it continues where it stopped

**效能問題 | Performance Issues**

- 使用高品質 USB 3.0 連接線 / Use high-quality USB 3.0 cable
- 關閉不必要的應用程式 / Close unnecessary applications
- 確保裝置未進入休眠模式 / Keep device from entering sleep mode

### 一般問題 | General Issues

**建置錯誤 | Build Errors**

- 確保已安裝所有依賴項目 / Ensure all dependencies are installed
- 使用虛擬環境 / Use virtual environment
- 檢查 Python 版本 (需要 3.9–3.12) / Check Python version (requires 3.9–3.12)

## 授權條款 | License

本專案採用 MIT 授權條款 / This project is licensed under the MIT License - see LICENSE
