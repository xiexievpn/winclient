@echo off
chcp 65001 >nul
:: Legacy helper kept for backward compatibility.
:: Stops sing-box.exe and disables HKCU system proxy using native Windows tools only.
taskkill /IM sing-box.exe >nul 2>&1
timeout /t 1 /nobreak >nul
taskkill /IM sing-box.exe /F >nul 2>&1
reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings" /v ProxyEnable /t REG_DWORD /d 0 /f >nul 2>&1
exit /B 0
