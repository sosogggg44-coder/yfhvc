' run_background.vbs
' شغّل save_chat.py في الخلفية بدون نافذة terminal
Set WshShell = CreateObject("WScript.Shell")
WshShell.Run "pythonw save_chat.py", 0, False
WScript.Quit
