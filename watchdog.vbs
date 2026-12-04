' Watchdog: if the bot is not running, start it again (hidden).
' Task Scheduler runs this every 10 minutes (task "Dota bot watchdog").
' "Running" = a python process with bot.py, or the run.bat loop
' (run.bat may be in its 10-second pause between restarts).
Set fso = CreateObject("Scripting.FileSystemObject")
here = fso.GetParentFolderName(WScript.ScriptFullName)
Set wmi = GetObject("winmgmts:\\.\root\cimv2")

alive = False
For Each p In wmi.ExecQuery("SELECT CommandLine FROM Win32_Process WHERE Name LIKE 'python%' OR Name = 'cmd.exe'")
    cmd = LCase("" & p.CommandLine)
    If InStr(cmd, "bot.py") > 0 Or InStr(cmd, "run.bat") > 0 Then alive = True
Next

If Not alive Then
    ' The log line is optional: if bot.log is busy, start the bot anyway.
    On Error Resume Next
    Set logFile = fso.OpenTextFile(here & "\bot.log", 8, True)
    logFile.WriteLine "[" & Now & "] Watchdog: bot was not running, starting it"
    logFile.Close
    On Error GoTo 0
    CreateObject("WScript.Shell").Run """" & here & "\start-hidden.vbs""", 0, False
End If
