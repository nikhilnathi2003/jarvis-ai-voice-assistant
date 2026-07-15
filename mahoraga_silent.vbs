' Runs MAHORAGA's always-on listener with NO visible window.
Set fso = CreateObject("Scripting.FileSystemObject")
folder = fso.GetParentFolderName(WScript.ScriptFullName)
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = folder
sh.Run "pythonw.exe """ & folder & "\mahoraga_background.py""", 0, False
