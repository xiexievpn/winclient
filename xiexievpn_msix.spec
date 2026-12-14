# -*- mode: python ; coding: utf-8 -*-
# Microsoft Store MSIX unpacked --onedir bundle (NO UPX, System Proxy only).
from PyInstaller.utils.hooks import collect_all

datas = [
    ('favicon.ico', '.'),
    ('sing-box.exe', '.'),
    ('geoip-cn.srs', '.'),
    ('geosite-cn.srs', '.'),
    ('languages.json', '.'),
    ('flags', 'flags'),
]
binaries = []
hiddenimports = [
    'pywin32',
    'win32event',
    'win32api',
    'win32job',
    'PIL',
    'socks',
    'pysocks',
    'urllib3.contrib.socks',
]
tmp_ret = collect_all('pywin32')
datas += tmp_ret[0]
binaries += tmp_ret[1]
hiddenimports += tmp_ret[2]
tmp_ret = collect_all('pysocks')
datas += tmp_ret[0]
binaries += tmp_ret[1]
hiddenimports += tmp_ret[2]

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='xiexievpn',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['favicon.ico'],
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='xiexievpn',
)
