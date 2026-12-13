@echo off
chcp 65001 >nul
:: Legacy network cleanup helper (non-elevated safe; native Windows commands only).
:: xiexievpn.exe performs network cleanup directly in Python via winreg/ctypes/subprocess.

taskkill /IM sing-box.exe >nul 2>&1
timeout /t 1 /nobreak >nul
taskkill /IM sing-box.exe /F >nul 2>&1

reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings" /v ProxyEnable /t REG_DWORD /d 0 /f >nul 2>&1
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings" /v ProxyServer /f >nul 2>&1
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings" /v AutoConfigURL /f >nul 2>&1
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings" /v ProxyOverride /f >nul 2>&1

ipconfig /flushdns >nul 2>&1
exit /B 0
