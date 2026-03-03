@echo off
echo 🛑 إيقاف daemon...
taskkill /F /FI "WINDOWTITLE eq daemon*" >nul 2>&1
for /f "tokens=2" %%i in ('tasklist ^| findstr "python.exe"') do (
    wmic process where "ProcessId=%%i and CommandLine like '%%daemon%%'" delete >nul 2>&1
)
echo ✅ تم الإيقاف
