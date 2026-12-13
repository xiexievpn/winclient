@echo off
chcp 65001 >nul
:: Legacy helper kept for backward compatibility.
:: xiexievpn.exe now launches sing-box.exe directly without batch/VBS/JScript wrappers.
pushd "%~dp0"
if exist ".\sing-box.exe" if exist ".\config.json" (
    start "" /B ".\sing-box.exe" run -c ".\config.json"
)
popd
exit /B 0
