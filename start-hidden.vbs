' Starts run.bat (next to this file) without a visible window (0 = hidden).
Set fso = CreateObject("Scripting.FileSystemObject")
here = fso.GetParentFolderName(WScript.ScriptFullName)
CreateObject("WScript.Shell").Run """" & here & "\run.bat""", 0, False
