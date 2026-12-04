import json, sys
p = r"C:\Users\13812\AppData\Local\Claude-Data\claude_pzs8sxrjxfjjc\claude_desktop_config.json"
d = json.load(open(p, encoding="utf-8"))
print({k: (type(v).__name__, list(v.keys())[:8] if isinstance(v, dict) else None) for k, v in d.items()})
