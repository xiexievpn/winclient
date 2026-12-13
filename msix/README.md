# Xiexie VPN — Microsoft Store MSIX Packaging Guide

Publishing Xiexie VPN through the **Microsoft Store** gives Windows users **$0 Microsoft-hosted code signing**, eliminating Windows Defender SmartScreen "Unknown Publisher" warnings automatically with no paid EV certificate renewal.

## Store Compliance Built Into This Package

- **No UAC elevation on startup:** Store builds run cleanly as a standard non-admin user in **System Proxy mode** (`HKCU` WinINet proxy backed by bundled `sing-box.exe`).
- **No kernel drivers:** `wintun.dll` is automatically omitted from the MSIX staging directory during CI packaging.
- **No self-updater:** `is_msix_package()` detects Store identity via `GetCurrentPackageFullName` (plus the staged `msix_store_build.flag` marker) and disables in-app updates so Microsoft Store handles updates exclusively.
- **No UPX / No VBS / No PowerShell bypass scripts:** Clean PyInstaller `--onedir` layout with `upx=False` and native Python (`winreg` / `ctypes` / `subprocess`).
- **Writable user config:** Runtime `config.json` and logs live in `%APPDATA%\XieXieVPN`, never inside the read-only MSIX package directory.

## 3-Step Microsoft Partner Center Upload Instructions

### Step 1: Reserve Your App Name & Copy Partner Center Identity
1. Sign in to [Microsoft Partner Center](https://partner.microsoft.com/dashboard/windows/overview) -> **Apps and games** -> **New product** -> **MSIX or PWA app**.
2. Reserve your display name (e.g., `Xiexie VPN`).
3. Open **Product management -> Product identity** and copy:
   - **Package/Identity/Name** (replaces `XiexieVPN.XiexieVPN`)
   - **Package/Identity/Publisher** (replaces `CN=REPLACE_WITH_PARTNER_CENTER_PUBLISHER`, e.g. `CN=12345678-ABCD-EF01-2345-6789ABCDEF01`)

### Step 2: Configure Identity Values & Trigger CI Build
Choose either option:
- **Option A (Recommended — GitHub Secrets):** Add repository secrets `MSIX_IDENTITY_NAME` and `MSIX_PUBLISHER` in `xiexievpn/winclient` -> **Settings -> Secrets and variables -> Actions**. The `Build Windows Client` workflow automatically stamps both values and the 4-part `Version` from `main.py` into `AppxManifest.xml` during packaging.
- **Option B (Direct manifest edit):** Replace the placeholder `Name` and `Publisher` attributes directly in `winclient/msix/AppxManifest.xml`.

Then push to `master`/`main` or run **Actions -> Build Windows Client -> Run workflow**.

### Step 3: Upload the Unsigned `.msix` to Partner Center
1. Download the `xiexievpn-windows` artifact from the GitHub Actions run and extract `XiexieVPN-<version>-x64.msix` (and verify its hash against `SHA256SUMS.txt`).
2. In Partner Center, open your submission -> **Packages** -> upload `XiexieVPN-<version>-x64.msix`. Microsoft Store automatically validates and signs the package with its trusted Store certificate at **$0 cost** (no local `signtool` step is required for Store submission).
3. In **Submission options -> Notes for certification**, include the `runFullTrust` declaration below, then click **Submit to the Store**:

> **Suggested `runFullTrust` Certification Note:**
> Xiexie VPN is a Desktop Bridge (Python/Tkinter) VPN client that requires `runFullTrust` solely to launch its bundled `sing-box` local proxy binary and configure per-user (`HKCU`) system proxy settings while connected. The app requires no Administrator/UAC elevation, bundles no kernel drivers, and disables self-updating inside Microsoft Store packages.

## Regenerating Store Visual Assets

Visual PNG assets (`Assets/Square44x44Logo.png`, `Assets/Square150x150Logo.png`, `Assets/StoreLogo.png`, `Assets/Wide310x150Logo.png`) can be regenerated at any time with Pillow:

```bash
python3 winclient/msix/generate_assets.py
```
