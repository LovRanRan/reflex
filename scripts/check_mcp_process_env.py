"""Did the running reflex-mcp start after ANTHROPIC_API_KEY was set? (compares times, read-only)"""
import datetime as dt
import subprocess
import winreg

with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
    ns100 = winreg.QueryInfoKey(k)[2]
env_time = dt.datetime(1601, 1, 1) + dt.timedelta(microseconds=ns100 / 10)
env_local = env_time.replace(tzinfo=dt.timezone.utc).astimezone()
print("user Environment last changed:", env_local.strftime("%H:%M:%S"))
ps = ("Get-CimInstance Win32_Process -Filter \"Name='reflex-mcp.exe' or Name='python.exe'\" | "
      "Where-Object { $_.CommandLine -like '*reflex-mcp*' -or $_.Name -eq 'reflex-mcp.exe' } | "
      "ForEach-Object { '{0} {1} {2}' -f $_.ProcessId, $_.CreationDate.ToString('HH:mm:ss'), $_.Name }")
out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout.strip()
print("reflex-mcp processes (pid start name):", out or "none")
