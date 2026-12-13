# Xiexie VPN — Windows Client

Official Windows client for [Xiexie VPN](https://xiexievpn.com), powered by `sing-box` (VLESS + Reality & Hysteria 2).

## Packaging & Security Highlights

- **Non-admin System Proxy mode by default:** Works immediately without a UAC elevation prompt using native `winreg` + WinINet refresh. Optional **TUN Global Mode** is available on direct-download builds via explicit user confirmation.
- **Microsoft Store MSIX Ready (`msix/`):** Clean Desktop Bridge (`runFullTrust`) MSIX packaging for $0 Microsoft-hosted Store signing (eliminating SmartScreen warnings). See [msix/README.md](msix/README.md) for the 3-step Partner Center upload guide.
- **AV-Clean Build:** Uses PyInstaller `--onedir` with `upx=False` (no UPX packer, no VBS/JScript droppers, and no PowerShell script-policy bypass wrappers).
- **Hardened Self-Updater:** Disabled completely in Microsoft Store MSIX builds; direct-download builds enforce a strict HTTPS domain allowlist, SHA-256 verification (fail-closed), and explicit user confirmation.
- **Verifiable CI Pipeline:** `.github/workflows/build-windows.yml` pins all upstream binaries (`sing-box`, `wintun`, `geoip-cn.srs`, `geosite-cn.srs`) by SHA-256, builds Portable ZIP + Inno Setup Installer + unsigned `.msix`, outputs `SHA256SUMS.txt`, and generates SLSA provenance attestations via `actions/attest@v4`.

## Local Build (Windows)

1. Install Python 3.11+ (with "Add Python to PATH").
2. Install Python dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
3. Download and verify pinned `sing-box.exe`, `wintun.dll`, `geoip-cn.srs`, and `geosite-cn.srs` (matching the pinned versions and SHA-256 checksums in `.github/workflows/build-windows.yml`).
4. Build the clean `--onedir` distribution (no UPX):
   ```powershell
   pyinstaller --clean --noconfirm xiexievpn.spec
   ```
   Output directory: `dist/xiexievpn/`

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```
