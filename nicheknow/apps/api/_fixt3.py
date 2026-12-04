import pathlib
import urllib.request

from app.ingest import adapters

UA = adapters.UA
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
root = pathlib.Path("tests/fixtures")

for sid in ("seu_arch", "seu_auto", "seu_em"):
    spec = adapters.SPECS[sid]
    req = urllib.request.Request(spec.list_url, headers={"User-Agent": UA})
    with opener.open(req, timeout=25) as resp:
        html = resp.read().decode(resp.headers.get_content_charset() or "utf-8", "replace")
    (root / f"{sid}_index.html").write_text(html, encoding="utf-8")
    rows = adapters.parse_list(html, spec.list_url, spec)
    dated = [r for r in rows if r.published_at]
    print(f"{sid}: {len(rows)} 条，带日期 {len(dated)}，示例：{rows[0].title[:30] if rows else '-'} | {rows[0].published_at if rows else '-'}")
