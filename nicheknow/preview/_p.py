from pathlib import Path
t = Path("index.html").read_text(encoding="utf-8")
i = t.find("function showMine")
print(repr(t[i:i+420]))
