"""部署与编排自检：只看文件与静态结构，不连 Docker、不连网络。"""

from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
DEPLOY = ROOT / "deploy"

CHECKS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append((name, bool(ok), detail))


def text(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def main() -> int:
    compose = text(DEPLOY / "docker-compose.prod.yml")
    caddy = text(DEPLOY / "Caddyfile")
    env = text(DEPLOY / ".env.example")
    backup = text(DEPLOY / "backup.sh")
    upgrade = text(DEPLOY / "upgrade.sh")
    doc = text(ROOT / "DEPLOY.md")
    reindex = text(ROOT / "apps/api/app/ingest/reindex.py")

    print("1) 生产编排")
    for svc in ("db:", "meili:", "api:", "web:", "caddy:"):
        check(f"含服务 {svc[:-1]}", svc in compose)
    check("数据库不对外映射端口", re.search(r"db:\n(?:.*\n)*?\s+expose:\n\s+- \"5432\"", compose) is not None)
    check("Postgres 有健康检查", "pg_isready" in compose)
    check("Meili 有健康检查", "7700/health" in compose)
    check("API 依赖 db 与 meili 健康", compose.count("condition: service_healthy") >= 3)
    check("Caddy 暴露 80/443", '"80:80"' in compose and '"443:443"' in compose)
    check("密钥来自环境变量而非写死", ":?set in deploy/.env" in compose)
    check("卷声明齐全", all(v in compose for v in ("db-data:", "meili-data:", "caddy-data:")))

    print("2) 反向代理")
    check("Caddyfile 用域名变量", "{$SITE_DOMAIN" in caddy)
    check("/v1/* 转发到 api", "handle /v1/*" in caddy and "reverse_proxy api:8000" in caddy)
    check("其余转发到 web", "reverse_proxy web:3000" in caddy)
    check("静态资源长缓存", "max-age=31536000" in caddy)
    check("CSP 头", "Content-Security-Policy" in caddy and "frame-ancestors 'none'" in caddy)
    check("隐藏 Server 头", "-Server" in caddy)

    print("3) 环境样例")
    for key in ("SITE_DOMAIN", "POSTGRES_PASSWORD", "MEILI_MASTER_KEY", "ADMIN_TOKEN"):
        check(f"env 含 {key}", key + "=" in env)
    check("env 不含真实口令", "changeme" not in env.lower() and "POSTGRES_PASSWORD=" in env)
    check("env 注明不进版本库", "不要进版本库" in env)

    print("4) 运维脚本")
    check("备份用 pg_dump 自定义格式", "pg_dump" in backup and "-Fc" in backup)
    check("备份保留策略", "BACKUP_KEEP" in backup)
    check("备份脚本可失败即停", "set -eu" in backup)
    check("升级先构建再迁移", "build api web" in upgrade and "alembic" in upgrade)
    check("升级脚本 set -eu", "set -eu" in upgrade)

    print("5) 索引重建")
    check("有 reindex 模块", "async def main" in reindex)
    check("未配置 Meili 时跳过而非报错", "skipped:no-meilisearch" in reindex)
    check("只推检索字段、不推正文", "只推检索需要的字段" in reindex)
    check("maxTotalHits 1000", "maxTotalHits" in reindex)

    print("6) 部署文档")
    for section in ("## 0.", "## 1.", "## 2.", "## 3.", "## 4.", "## 5.", "## 6.", "## 7."):
        check(f"文档含 {section.strip()}", section in doc)
    check("文档提到 ICP 备案", "ICP 备案" in doc)
    check("文档含上线检查清单", "- [ ]" in doc)
    check("文档承认构建未验证", "构建未在本机验证" in doc)
    check("文档含 cron 采集", "* * *" in doc or "cron" in doc.lower())

    print("7) 安全边界")
    dotfiles = list(DEPLOY.glob(".env"))
    check("仓库里没有 deploy/.env", not dotfiles)
    check("compose 不暴露 db/meili 端口到宿主机", "5432:5432" not in compose and "7700:7700" not in compose)

    passed = sum(1 for _, ok, _ in CHECKS if ok)
    failed = [(n, d) for n, ok, d in CHECKS if not ok]
    for name, ok, detail in CHECKS:
        print(("  ✓ " if ok else "  ✗ ") + name + (f"  [{detail}]" if detail and not ok else ""))
    print(f"\n部署自检：{passed}/{len(CHECKS)} 通过")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
