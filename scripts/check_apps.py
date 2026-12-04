"""Which candidate apps for T7-T10 exist on this machine (prints paths, nothing else)."""
import glob
import os
import shutil
import subprocess

pats = {
    "word": [r"C:\Program Files\Microsoft Office\root\Office*\WINWORD.EXE", r"C:\Program Files (x86)\Microsoft Office\root\Office*\WINWORD.EXE"],
    "excel": [r"C:\Program Files\Microsoft Office\root\Office*\EXCEL.EXE", r"C:\Program Files (x86)\Microsoft Office\root\Office*\EXCEL.EXE"],
    "wps": [os.path.expandvars(r"%LOCALAPPDATA%\Kingsoft\WPS Office\*\office6\wps.exe")],
    "edge": [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"],
}
for k, ps in pats.items():
    hits = [h for p in ps for h in glob.glob(p)]
    print(k, hits[:2])
print("mspaint", shutil.which("mspaint"))
ps = "Get-AppxPackage *Photos*,*Paint*,*Office* | Select-Object -ExpandProperty Name"
print(subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout)
