"""Save a screenshot of the primary screen to runs/screen.png (lets Claude check the desktop layout)."""
from pathlib import Path

import mss
import mss.tools

out = Path(__file__).resolve().parents[1] / "runs" / "screen.png"
with mss.mss() as s:
    img = s.grab(s.monitors[1])
    mss.tools.to_png(img.rgb, img.size, output=str(out))
print(out)
