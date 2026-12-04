# 定时采集（systemd）

没有 Celery、没有常驻进程：一个 oneshot 服务 + 一个 timer，跑完就退出，失败也留痕（`crawl_runs`）。

## 文件

| 文件 | 作用 |
| --- | --- |
| `nicheknow-ingest.service` | 跑一轮 `python -m app.ingest.batch --limit 5` |
| `nicheknow-ingest.timer` | 每天 06:10 / 12:10 / 18:10 触发，重启后补跑 |
| `apps/api/app/ingest/batch.py` | 逐个来源调用既有采集入口，单源失败不影响其它源 |

## 安装

```bash
# 1) 代码放到 /opt/nicheknow，建虚拟环境
sudo mkdir -p /opt/nicheknow && sudo chown nicheknow:nicheknow /opt/nicheknow
python3 -m venv /opt/nicheknow/.venv
/opt/nicheknow/.venv/bin/pip install -r apps/api/requirements.txt

# 2) 装单元
sudo cp nicheknow-ingest.service nicheknow-ingest.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now nicheknow-ingest.timer

# 3) 先手动跑一次，确认能入库
sudo systemctl start nicheknow-ingest.service
journalctl -u nicheknow-ingest.service -n 50 --no-pager
```

## 排障

```bash
systemctl list-timers nicheknow-ingest.timer      # 下次触发时间
journalctl -u nicheknow-ingest.service -f         # 跟一轮日志
sqlite3 apps/api/dev.db "select started_at,status,fetched,inserted from crawl_runs order by started_at desc limit 5"
```

后台 `/admin` 的「最近采集」与这里是同一份数据；来源连续失败 5 次会被自动暂停，恢复在「来源健康度」里点。

## 失败了会重试一次

`app.ingest.batch` 默认 `--retries 1`：第一轮里失败的来源会等 15 秒（`--retry-delay`）再跑一轮，成功的来源不会重跑。两轮都失败才在汇总里列为「仍失败」。

想看单轮结果就加 `--retries 0`；不想等就把 `--retry-delay 0` 调成 0（dry-run 本来就不等待）。

## 为什么不是 cron

timer 的 `Persistent=true` 会补跑错过的触发，`RandomizedDelaySec` 能打散请求；`systemctl list-timers` 也能直接看到下次时间。cron 要自己处理这些。

## 一分钟版（不想装 systemd）

```bash
cd /opt/nicheknow/apps/api && .venv/bin/python -m app.ingest.batch --limit 5
```

放进 `crontab -e` 也一样能用：

```cron
10 6,12,18 * * * cd /opt/nicheknow/apps/api && /opt/nicheknow/.venv/bin/python -m app.ingest.batch --limit 5 >> /var/log/nicheknow-ingest.log 2>&1
```

退避：来源连续失败 3 次后会自动跳过（`--max-failures` 可调）；确认站点恢复后用 `--force` 重跑一次。
