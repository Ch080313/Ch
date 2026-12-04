"""定时采集自检：单元文件是否合规、批量入口是否覆盖全部来源、文档是否对得上。"""

from __future__ import annotations

import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]  # nicheknow/
API = HERE.parent
WORKSPACE = ROOT.parent

sys.path.insert(0, str(API))
sys.path.insert(0, str(API / "tools" / "_offline"))

from app.ingest import adapters, batch  # noqa: E402

PASS = 0
FAIL: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    global PASS
    if condition:
        PASS += 1
    else:
        FAIL.append(f"{label}: {detail}" if detail else label)


def parse_unit(text: str) -> dict[str, dict[str, str]]:
    """极简 systemd 解析：够用来断言键值，不处理续行。"""
    out: dict[str, dict[str, str]] = {}
    section = ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            out.setdefault(section, {})
            continue
        if "=" in line and section:
            key, value = line.split("=", 1)
            out[section][key.strip()] = value.strip()
    return out


service_path = ROOT / "deploy/systemd/nicheknow-ingest.service"
timer_path = ROOT / "deploy/systemd/nicheknow-ingest.timer"
readme_path = ROOT / "deploy/systemd/README.md"

check("服务单元存在", service_path.exists())
check("定时器单元存在", timer_path.exists())
check("部署说明存在", readme_path.exists())

service_raw = service_path.read_text(encoding="utf-8") if service_path.exists() else ""
service = parse_unit(service_raw) if service_path.exists() else {}
timer = parse_unit(timer_path.read_text(encoding="utf-8")) if timer_path.exists() else {}

# 服务单元
unit = service.get("Unit", {})
install = service.get("Service", {})
check("服务有 Description", "Description" in unit)
check("oneshot 类型", install.get("Type") == "oneshot", install.get("Type", ""))
check("非 root 运行", install.get("User") == "nicheknow", install.get("User", ""))
check("工作目录是 apps/api", install.get("WorkingDirectory", "").endswith("/apps/api"), install.get("WorkingDirectory", ""))
exec_line = install.get("ExecStart", "")
check("入口是 batch 模块", "app.ingest.batch" in exec_line, exec_line)
check("带 --limit", "--limit" in exec_line, exec_line)
check("单次超时上限", "TimeoutStartSec" in install, "缺失")
check("失败不自动重启", install.get("Restart") == "no", install.get("Restart", ""))
check("提权保护", install.get("NoNewPrivileges") == "true")
check("只读系统目录", install.get("ProtectSystem") == "strict")
check("日志走 journald", "PYTHONUNBUFFERED=1" in service_raw)

# 定时器
timer_section = timer.get("Timer", {})
check("有 OnCalendar", "OnCalendar" in timer_section, "缺失")
check("一天三次", timer_section.get("OnCalendar", "").startswith("*-*-* 06,12,18"), timer_section.get("OnCalendar", ""))
check("错过的补跑", timer_section.get("Persistent") == "true")
check("打散启动", "RandomizedDelaySec" in timer_section)
check("指向服务单元", timer_section.get("Unit") == "nicheknow-ingest.service", timer_section.get("Unit", ""))
check("挂到 timers.target", timer.get("Install", {}).get("WantedBy") == "timers.target")

# 批量入口
table = adapters.sources()
rows = batch.plan(table, limit=3)
check("覆盖全部来源", len(rows) == len(table), f"{len(rows)} vs {len(table)}")
check("来源 id 排序稳定", [r[0] for r in rows] == sorted(table))
check("默认每源 5 条", batch.DEFAULT_LIMIT == 5, str(batch.DEFAULT_LIMIT))
check("行里带名称", all(len(r) == 3 and r[1] for r in rows), str(rows[:1]))
check("三个来源已接入", len(table) >= 3, str(sorted(table)))

# 批量入口行为：单源失败不影响其它源（用假 run 模块替换，不联网）
calls: list[list[str]] = []
original = batch.run_mod.main


def fake_main(argv: list[str] | None = None) -> int:
    calls.append(list(argv or []))
    return 1 if calls[-1].count("seu_lib") else 0


batch.run_mod.main = fake_main  # type: ignore[assignment]
try:
    rc = batch.main(["--dry-run", "--limit", "2", "--retries", "0"])
finally:
    batch.run_mod.main = original  # type: ignore[assignment]
check("每个来源都调用一次", len(calls) == len(table), str(len(calls)))
check("部分成功退出码为 0", rc == 0, str(rc))
check("dry-run 透传", all("--dry-run" in c for c in calls), str(calls[:1]))
check("limit 透传", all("2" in c for c in calls), str(calls[:1]))

# 重试：第一次失败、第二次成功，应当标记 retried 且最终算成功
attempts: dict[str, int] = {}
retry_calls: list[list[str]] = []


def flaky_main(argv: list[str] | None = None) -> int:
    args = list(argv or [])
    retry_calls.append(args)
    source = args[args.index("--source") + 1] if "--source" in args else ""
    attempts[source] = attempts.get(source, 0) + 1
    # 只有 seu_lib 第一次失败
    if source == "seu_lib" and attempts[source] == 1:
        return 1
    return 0


batch.run_mod.main = flaky_main  # type: ignore[assignment]
try:
    rc = batch.main(["--dry-run", "--limit", "1", "--retries", "1", "--retry-delay", "0"])
finally:
    batch.run_mod.main = original  # type: ignore[assignment]
check("失败后重试一次", attempts.get("seu_lib") == 2, str(attempts))
check("成功来源不重跑", attempts.get("seu_jwc") == 1, str(attempts))
check("重试成功退出码为 0", rc == 0, str(rc))
check("重试轮只跑失败来源", len(retry_calls) == len(table) + 1, str(len(retry_calls)))

# --retries 0 时不重试
attempts.clear()
retry_calls.clear()
batch.run_mod.main = flaky_main  # type: ignore[assignment]
try:
    rc0 = batch.main(["--dry-run", "--limit", "1", "--retries", "0"])
finally:
    batch.run_mod.main = original  # type: ignore[assignment]
check("retries=0 不重试", attempts.get("seu_lib") == 1, str(attempts))
check("仍有成功来源时退出码 0", rc0 == 0, str(rc0))

# dry-run 文案不该说「入库」
run_src = (API / "app/ingest/run.py").read_text(encoding="utf-8")
check("dry-run 有独立文案", 'verb = "解析" if args.dry_run else "入库"' in run_src)

# 文档
readme = readme_path.read_text(encoding="utf-8") if readme_path.exists() else ""
check("文档有安装命令", "systemctl enable --now nicheknow-ingest.timer" in readme)
check("文档有排障命令", "journalctl -u nicheknow-ingest.service" in readme)
check("文档给了 cron 备选", "crontab" in readme)
check("文档指向 crawl_runs", "crawl_runs" in readme)
check("文档说明重试", "重试" in readme)


# 退避：连续失败达到 N 次的来源先跳过，--force 才跑
probe_calls: list[list[str]] = []


def probe_main(argv: list[str] | None = None) -> int:
    probe_calls.append(list(argv or []))
    return 0


rows_all = batch.plan(limit=1)
run_rows, skipped = batch.split_backoff(rows_all, {"seu_jwc": 3, "seu_lib": 5}, max_failures=3)
check("失败 3 次的来源被跳过", {s for s, _ in skipped} == {"seu_jwc", "seu_lib"}, str(skipped))
check("其余来源照跑", len(run_rows) == len(rows_all) - 2, str(len(run_rows)))
check("跳过项带次数", dict(skipped)["seu_lib"] == 5, str(skipped))

run_rows2, skipped2 = batch.split_backoff(rows_all, {"seu_jwc": 3}, max_failures=5)
check("阈值可调：3 次在 5 次门槛下不跳过", skipped2 == [] and len(run_rows2) == len(rows_all))
check("max_failures=0 等于关闭退避", batch.split_backoff(rows_all, {"seu_jwc": 9}, max_failures=0)[1] == [])

forced_rows, forced_skipped = batch.split_backoff(rows_all, {"seu_jwc": 9}, max_failures=3, force=True)
check("--force 忽略退避", forced_skipped == [] and len(forced_rows) == len(rows_all))

check("空库读失败次数不报错", batch.load_failures("") == {})
check("不存在的库也不报错", batch.load_failures("no-such-dir/none.db") == {})

orig_load = batch.load_failures
batch.load_failures = lambda db: {sid: 9 for sid, _, _ in rows_all}  # type: ignore[assignment]
batch.run_mod.main = probe_main  # type: ignore[assignment]
try:
    rc_skip = batch.main(["--dry-run", "--limit", "1", "--retries", "0", "--json"])
finally:
    batch.run_mod.main = original  # type: ignore[assignment]
    batch.load_failures = orig_load  # type: ignore[assignment]
check("跳过后没有来源时退出码 1", rc_skip == 1, str(rc_skip))

batch_src = (API / "app/ingest/batch.py").read_text(encoding="utf-8")
check("CLI 暴露 --max-failures", "--max-failures" in batch_src)
check("CLI 暴露 --force", '"--force"' in batch_src)
check("JSON 汇总含 skipped", '"skipped"' in batch_src)

# 不引入新依赖
req = (API / "requirements.txt").read_text(encoding="utf-8")
check("没有新增调度依赖", "celery" not in req.lower() and "apscheduler" not in req.lower())

print()
if FAIL:
    print("失败：")
    for item in FAIL:
        print("  -", item)
print(f"通过 {PASS} 项，失败 {len(FAIL)} 项")
sys.exit(1 if FAIL else 0)
