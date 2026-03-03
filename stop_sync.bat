@echo off
:: stop_sync.bat — أوقف save_chat.py من الخلفية
taskkill /F /IM pythonw.exe /T >nul 2>&1
echo تم إيقاف السكريبت.
pause
