"""离线自检用的 pydantic 极简替身（只在 tools/verify_search.py 里通过 sys.path 注入）。

本机没有网络、装不了 pydantic，但搜索引擎只用到 `BaseModel(**kwargs)` 的数据容器语义，
所以用这个替身把 `app.schemas` 跑起来。**不要**把这个目录加进运行环境：
真实服务必须用真 pydantic 做字段校验。
"""

from __future__ import annotations

from typing import Any


class BaseModel:
    def __init__(self, **data: Any) -> None:
        defaults: dict[str, Any] = {}
        for klass in reversed(type(self).__mro__):
            for name, value in getattr(klass, "__annotations__", {}).items():
                if name in klass.__dict__:
                    defaults[name] = klass.__dict__[name]
        merged = {**defaults, **data}
        for key, value in merged.items():
            setattr(self, key, value)

    def model_dump(self) -> dict[str, Any]:
        return {k: v for k, v in vars(self).items()}

    def __repr__(self) -> str:
        inner = ", ".join(f"{k}={v!r}" for k, v in vars(self).items())
        return f"{type(self).__name__}({inner})"
