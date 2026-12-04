import pathlib

from app.ingest import adapters

for sid in ("seu_arch", "seu_auto", "seu_em"):
    spec = adapters.SPECS[sid]
    html = (pathlib.Path("tests/fixtures") / f"{sid}_index.html").read_text(encoding="utf-8")
    p = adapters._ListParser(spec)
    p.feed(html)
    p.close()
    print("=" * 10, sid, len(p.items))
    for row in p.items[:5]:
        print("   ", {k: (v[:34] if isinstance(v, str) else v) for k, v in row.items()})
