# Xiexie VPN — Windows Client

Official Windows client for [Xiexie VPN](https://xiexievpn.com), powered by `sing-box` (VLESS + Reality & Hysteria 2).

## Packaging & Security Highlights

- **Direct-Run Single-File Executable (`xiexievpn.exe`):** Double-click and run immediately with zero install wizard (`xiexievpn.spec`, PyInstaller `--onefile`, `upx=False`), automatically running in seamless Global TUN mode with a clean minimal UI.
- **Microsoft Store MSIX Ready (`msix/`, `xiexievpn_msix.spec`):** Clean unpacked `--onedir` (`upx=False`, no `wintun.dll`) Desktop Bridge (`runFullTrust`) MSIX packaging for $0 Microsoft-hosted Store signing (eliminating SmartScreen warnings). Automatically runs in silent non-admin System Proxy mode (`winreg` + WinINet refresh, zero UAC, self-updater disabled) with the exact same minimal UI. See [msix/README.md](msix/README.md) for the 3-step Partner Center upload guide.
- **AV-Clean Build:** `upx=False` across all builds, no VBS/JScript droppers, no PowerShell script-policy bypass wrappers, and no temporary batch update scripts.
- **Hardened Self-Updater:** Disabled completely in Microsoft Store MSIX builds; direct-download builds enforce a strict HTTPS domain allowlist, fail-closed SHA-256 verification, mandatory force-update gate, and pure-Python atomic `.exe` in-place replacement (renaming the running `.exe` to `.old` and cleaning `.old` on next startup).
- **Verifiable CI Pipeline:** `.github/workflows/build-windows.yml` pins all upstream binaries (`sing-box`, `wintun`, `geoip-cn.srs`, `geosite-cn.srs`) by SHA-256, builds direct-run `xiexievpn.exe` (`--onefile`, `upx=False`) + unsigned `.msix` (`--onedir`, `upx=False`), outputs `SHA256SUMS.txt`, and generates SLSA provenance attestations via `actions/attest@v4`.

## Local Build (Windows)

1. Install Python 3.11+ (with "Add Python to PATH").
2. Install Python dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
3. Download and verify pinned `sing-box.exe`, `wintun.dll`, `geoip-cn.srs`, and `geosite-cn.srs` (matching the pinned versions and SHA-256 checksums in `.github/workflows/build-windows.yml`).
4. Build the direct-run `--onefile` executable (no UPX):
   ```powershell
   pyinstaller --clean --noconfirm xiexievpn.spec
   ```
   Output file: `dist/xiexievpn.exe`
5. Build the unpacked `--onedir` bundle for Microsoft Store MSIX packaging (no UPX):
   ```powershell
   pyinstaller --clean --noconfirm xiexievpn_msix.spec
   ```
   Output directory: `dist/xiexievpn/`

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```
