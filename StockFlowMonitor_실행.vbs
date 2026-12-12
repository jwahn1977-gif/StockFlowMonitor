' StockFlowMonitor launcher (no console window). Paths are relative to this file.
Set fso = CreateObject("Scripting.FileSystemObject")
here = fso.GetParentFolderName(WScript.ScriptFullName)
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = here
sh.Run "pythonw """ & here & "\bin\sfm_app.py""", 1, False
