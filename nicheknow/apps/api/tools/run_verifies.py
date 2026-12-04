"""按顺序跑全部自检脚本（每个独立子进程，避免链式挂起）。

用法（工作目录 apps/api）：
    python tools/run_verifies.py [名称 ...]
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
        try:
            result = subprocess.run(
                [sys.executable, "-u", str(path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=180,
                cwd=str(HERE.parent),
            )
            elapsed = time.perf_counter() - started
            tail = [line for line in result.stdout.splitlines() if line.strip()][-3:]
            ok = result.returncode == 0
            print(f"{'ok  ' if ok else 'FAIL'} {name:<20} rc={result.returncode} {elapsed:5.2f}s  {' / '.join(tail)}")
            if not ok:
                failures.append(name)
                print(result.stderr[-800:])
            else:
                total += 1
        except subprocess.TimeoutExpired:
            print(f"FAIL {name:<20} 超时")
            failures.append(name)
    print(f"\n{total}/{len(wanted)} 套通过")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
