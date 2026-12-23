"""Try the knight on a made-up desktop in the .demo folder of this project. Your real folders are not touched.

Run:  python tools/demo.py
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
base = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".demo"
os.environ["KNIGHT_HOME"] = str(base / "data")

from knight import app, winutil

folders = {n: base / n.capitalize() for n in ("desktop", "downloads", "documents", "pictures", "music", "videos")}
for f in folders.values():
    f.mkdir(parents=True, exist_ok=True)
if not any(folders["desktop"].iterdir()):
    for name in ["Screenshot 1.png", "Screenshot 2.png", "holiday.jpg", "castle.png", "trip.mp4", "song.mp3", "report.docx", "budget.xlsx", "invoice march.pdf", "تقرير.pdf",
                 "backup.zip", "Game.lnk", "notes.txt", "strange.xyz"] + [f"photo {i}.jpg" for i in range(1, 13)]:
        (folders["desktop"] / name).write_bytes(name.encode() * 400)
winutil.user_folders = lambda: folders
print("demo folder:", base, flush=True)
raise SystemExit(app.main())
