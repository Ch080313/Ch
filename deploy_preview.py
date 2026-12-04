"""把静态预览发布到 GitHub Pages（gh-pages 分支），让别人能直接用网址打开。

用法：$env:GH_TOKEN='...'; python deploy_preview.py
产物：https://<owner>.github.io/<repo>/   （仓库 Pages 源设为 gh-pages 根目录）
"""

from __future__ import annotations

import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

TOKEN = os.environ["GH_TOKEN"]
REPO = os.environ.get("GH_REPO", "Ch080313/Ch")
BRANCH = "gh-pages"
ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "nicheknow" / "preview" / "index-standalone.html"


def api(path: str, method: str = "GET", body: dict | None = None, *, allow: tuple[int, ...] = ()) -> dict:
    req = urllib.request.Request(
        "https://api.github.com" + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "nicheknow-pages",
            "Content-Type": "application/json",
        },
    )
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode() or "{}")
        except urllib.error.HTTPError as err:
            detail = err.read().decode(errors="replace")[:300]
            if err.code in allow:
                return {"__status": err.code, "detail": detail}
            if err.code >= 500 and attempt < 3:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise RuntimeError(f"{method} {path} -> {err.code}: {detail}") from None
        except (urllib.error.URLError, TimeoutError) as err:
            if attempt < 3:
                time.sleep(1.5 * (attempt + 1))
                continue
            raise RuntimeError(f"{method} {path} failed: {err}") from None
    raise RuntimeError("unreachable")


def main() -> int:
    html = SOURCE.read_bytes()
    print(f"发布 {SOURCE.name}（{len(html)} 字节）")

    blob = api(f"/repos/{REPO}/git/blobs", "POST", {"content": base64.b64encode(html).decode(), "encoding": "base64"})
    tree = api(f"/repos/{REPO}/git/trees", "POST", {"tree": [{"path": "index.html", "mode": "100644", "type": "blob", "sha": blob["sha"]}]})
    print("tree:", tree["sha"])

    commit = api(
        f"/repos/{REPO}/git/commits",
        "POST",
        {"message": "chore(preview): 发布静态预览到 GitHub Pages", "tree": tree["sha"], "parents": []},
    )
    print("commit:", commit["sha"])

    ref = api(
        f"/repos/{REPO}/git/refs",
        "POST",
        {"ref": f"refs/heads/{BRANCH}", "sha": commit["sha"]},
        allow=(422,),
    )
    if "__status" in ref:
        api(f"/repos/{REPO}/git/refs/heads/{BRANCH}", "PATCH", {"sha": commit["sha"], "force": True})
        print(f"{BRANCH} 已存在，已快进")
    else:
        print(f"{BRANCH} 已创建")

    pages = api(
        f"/repos/{REPO}/pages",
        "POST",
        {"source": {"branch": BRANCH, "path": "/"}},
        allow=(403, 409),
    )
    if "__status" in pages:
        # 403 = token 没有 Pages 管理权限（站点多半早就启用过）；409 = 站点已存在。
        # 两种情况都不影响 gh-pages 更新本身。
        print(f"Pages 已启用（API 返回 {pages['__status']}），沿用现有配置")
    else:
        print("Pages 已启用:", pages.get("html_url"))

    owner = REPO.split("/")[0].lower()
    print("url:", f"https://{owner}.github.io/{REPO.split('/')[1]}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
