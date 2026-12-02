"""API 冒烟测试：不依赖数据库，全部跑在内存 mock 上。

运行：cd apps/api && python -m pytest -q
"""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health() -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_categories_cover_all_twelve() -> None:
    r = client.get("/v1/categories")
    assert r.status_code == 200
    data = r.json()["items"]
    assert len(data) == 12
    slugs = {c["slug"] for c in data}
    assert "lectures" in slugs and "scholarships" in slugs
    assert "exchange" not in slugs  # 留学已按决策移除
    assert sum(c["count"] for c in data) > 0


def test_items_filter_by_category() -> None:
    r = client.get("/v1/items", params={"category": "lectures"})
    assert r.status_code == 200
    body = r.json()
    assert body["total"] >= 1
    assert all(i["category"] == "lectures" for i in body["items"])


def test_items_pagination() -> None:
    r = client.get("/v1/items", params={"page": 2, "page_size": 5})
    body = r.json()
    assert body["page"] == 2
    assert len(body["items"]) <= 5


def test_item_detail_and_404() -> None:
    r = client.get("/v1/items/evt-1001")
    assert r.status_code == 200
    assert r.json()["id"] == "evt-1001"
    assert client.get("/v1/items/not-exist").status_code == 404


def test_search_exact_and_empty() -> None:
    r = client.get("/v1/search", params={"q": "讲座"})
    body = r.json()
    assert r.status_code == 200
    assert body["total"] >= 1
    assert "讲座" in body["items"][0]["title"] or body["items"][0]["category"] == "lectures"

    empty = client.get("/v1/search", params={"q": "量子引力波对撞机"}).json()
    assert empty["total"] == 0
    assert empty["items"] == []


def test_search_includes_highlights() -> None:
    body = client.get("/v1/search", params={"q": "奖学金"}).json()
    assert body["total"] >= 1
    first = body["items"][0]
    assert "highlight" in first
    assert "奖学金" in first["highlight"]["title"] or "奖学金" in first["highlight"]["summary"]


def test_search_filters_compose() -> None:
    body = client.get("/v1/search", params={"q": "九龙湖", "category": "life"}).json()
    assert all(i["category"] == "life" for i in body["items"])
