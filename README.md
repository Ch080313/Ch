# 泥车知道

东南大学校园信息聚合站。代码随后由 Git Data API 推送。

## 27. 定时采集（第 23 步）

采集不能靠人手跑。这一节是 systemd 单元，不引入 Celery / APScheduler：一个 `oneshot` 服务 + 一个 `timer`，跑完就退出。

| 文件 | 作用 |
| --- | --- |
| `deploy/systemd/nicheknow-ingest.service` | 跑一轮 `python -m app.ingest.batch --limit 5` |
| `deploy/systemd/nicheknow-ingest.timer` | 每天 06:10 / 12:10 / 18:10，重启后补跑，随机延迟 5 分钟 |
| `apps/api/app/ingest/batch.py` | 逐来源调用既有采集入口，单源失败不影响其它源 |

三个选择：

1. **一次跑全部来源，而不是一个来源一个 timer**。单元数量不随来源增长；日志在一处，`crawl_runs` 里也按来源分行。
2. **`Persistent=true`**。机器夜里重启，第二天开机会把错过的那次补上，不会整天没有新内容。
3. **`RandomizedDelaySec=300`**。三个来源本来就在不同域名，打散只是礼貌；但如果以后把同一学院的多个栏目都接进来，它能避免同一秒并发。

失败处理沿用第 22 步：每来源的 `status=failed` 与 `error` 会写进 `crawl_runs`，后台「最近采集」直接可见；连续失败 5 次由来源健康度自动暂停。

自检：`python tools/verify_schedule.py` 35 项（单元键值、入口接线、批量覆盖全部来源、部分失败退出码、文档命令、无新依赖）。
