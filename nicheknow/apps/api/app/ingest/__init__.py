"""采集流水线（第二阶段）。

模块划分：
- `policy`     来源与合规校验：只允许机构号/官网/白名单，硬拒个人公众号与社交平台
- `normalize`  HTML→纯文本、中文日期解析、校区/地点/主办方启发式
- `categorize` 关键词规则 → 12 类 + 活动/通知
- `dedup`      标题归一 + SimHash 近似去重
- `pipeline`   RawDoc → 入库行（纯函数，便于离线验证）
- `run`        CLI：`python -m app.ingest.run --fixture`
"""
