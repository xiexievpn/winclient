# Xiexie VPN — Windows Client

Official open-source Windows client for [Xiexie VPN](https://xiexievpn.com), powered by `sing-box` (VLESS + Reality & Hysteria 2).

## Build Locally (Windows)

1. Install Python 3.11+ (check "Add Python to PATH").
2. Install Python dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
3. Download `sing-box.exe` (v1.10.7), `wintun.dll` (0.14.1), `geoip-cn.srs`, and `geosite-cn.srs` into this directory (matching `.github/workflows/build-windows.yml`).
4. Build the standalone `xiexievpn.exe` (no UPX):
   ```powershell
   pyinstaller --clean --noconfirm xiexievpn.spec
   ```
   Output file: `dist/xiexievpn.exe`
