"""按顺序跑全部自检脚本（每个独立子进程，避免链式挂起）。

用法（工作目录 apps/api）：
    python tools/run_verifies.py [名称 ...]

为什么要重试：本机沙箱下 `subprocess` 偶发在 180s 内毫无输出地挂住（同样脚本单独跑
只要 0.3s，CPU 时间也几乎为 0）。这不是用例失败，但直接判红会误导人，所以超时只重试一次，
并把「重试后才过」明确标出来，别让偶发被当成常态。
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = [
    "verify_db.py",
    "verify_ingest.py",
    "verify_search.py",
    "verify_deploy.py",
    "verify_meili.py",
    "verify_user.py",
    "verify_calendar.py",
    "verify_vi.py",
    "verify_rss.py",
    "verify_seo.py",
    "verify_admin.py",
    "verify_guide.py",
    "verify_appeal.py",
    "verify_health.py",
    "verify_related.py",
    "verify_stats.py",
    "verify_runs.py",
    "verify_schedule.py",
    "verify_escalation.py",
    "verify_adapter.py",
    "verify_sources.py",
]

TIMEOUT = 120


def run_once(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-u", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=TIMEOUT,
        cwd=str(HERE.parent),
    )


def main(argv: list[str]) -> int:
    wanted = [s if s.endswith(".py") else f"{s}.py" for s in argv] or SCRIPTS
    failures: list[str] = []
    total = 0
    for name in wanted:
        path = HERE / name
        if not path.exists():
            failures.append(f"{name}: 不存在")
            continue
        started = time.perf_counter()
        result = None
        retried = False
        try:
            result = run_once(path)
        except subprocess.TimeoutExpired:
            retried = True
            try:
                result = run_once(path)
            except subprocess.TimeoutExpired:
                result = None

        elapsed = time.perf_counter() - started
        if result is None:
            print(f"FAIL {name:<20} 超时（重试后仍无输出）")
            failures.append(name)
            continue

        tail = [line for line in result.stdout.splitlines() if line.strip()][-3:]
        ok = result.returncode == 0
        flag = "ok  " if ok else "FAIL"
        note = "  （超时后重试通过）" if (retried and ok) else ""
        print(f"{flag} {name:<20} rc={result.returncode} {elapsed:5.2f}s  {' / '.join(tail)}{note}")
        if ok:
            total += 1
        else:
            failures.append(name)
            print(result.stderr[-800:])

    print(f"\n{total}/{len(wanted)} 套通过")
    if failures:
        print("失败：" + "、".join(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
