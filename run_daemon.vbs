Set WshShell = CreateObject("WScript.Shell")
WshShell.Run "python """ & WScript.ScriptFullName & """\..\daemon.py", 0, False
Set WshShell = Nothing
