"""tannbark-07 · 事故复现夹具「双席同鼓加脂双落」与甲路径失败测。

编号：tannbark-07。主链路：同鼓次双席抢加脂计量落账。
本班取乙路径（影子草案 + 升正），甲路径弃用；但「失败测甲」的
事故判据仍须保留：败方提交后正式加脂区不得增行。

夹具「双席同鼓加脂双落」：
- 两席（甲席/乙席）在同一鼓次各提交一笔加脂计量；
- 两笔都必须被系统接住（不得静默丢弃），即"双落"可复现；
- 但正式加脂区同鼓次升正后只允许一行，败方只留争用痕。

改前红灯基线：当前实现无加脂台账、无鼓次占锁，接口 404 即事故档案。
"""
from __future__ import annotations

import os
import tempfile

import pytest
from fastapi.testclient import TestClient

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["TANNBARK_DB"] = _tmp.name

from app import app  # noqa: E402
from backend.store import bootstrap  # noqa: E402

FIXTURE_DRUM = "DRUM-07-A"


@pytest.fixture(scope="module")
def client():
    bootstrap()
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, user: str = "tanner", password: str = "bark-demo") -> dict:
    r = client.post("/api/login", json={"username": user, "password": password})
    assert r.status_code == 200, r.text
    return {"X-Token": r.json()["token"]}


def _formal_rows(client: TestClient, h: dict, drum: str) -> list[dict]:
    r = client.get("/api/fat/doses", headers=h, params={"drum": drum, "zone": "formal"})
    assert r.status_code == 200, r.text
    return r.json()["items"]


def _draft_rows(client: TestClient, h: dict, drum: str) -> list[dict]:
    r = client.get("/api/fat/doses", headers=h, params={"drum": drum, "zone": "draft"})
    assert r.status_code == 200, r.text
    return r.json()["items"]


def test_fixture_both_sides_land_same_drum(client):
    """夹具复现：两席同鼓双落；单席冻结，齐套后恰一方升正。"""
    h = _login(client)
    r1 = client.post(
        "/api/fat/doses",
        headers=h,
        json={"side": "甲席", "drum": FIXTURE_DRUM, "pct": 3.0, "note": "夹具甲席"},
    )
    assert r1.status_code == 200, r1.text
    # 单席只落草案，正式区冻结
    assert r1.json()["item"]["zone"] == "draft", "单席直接落了正式区"
    assert len(_formal_rows(client, h, FIXTURE_DRUM)) == 0, "未齐套正式区已增行"
    r2 = client.post(
        "/api/fat/doses",
        headers=h,
        json={"side": "乙席", "drum": FIXTURE_DRUM, "pct": 3.0, "note": "夹具乙席"},
    )
    assert r2.status_code == 200, r2.text
    # 双落成立：两席请求均被接住；第二席到达即齐套，持锁席原子升正
    assert r2.json()["item"]["zone"] == "draft", r2.text
    assert r2.json()["item"]["state"] == "contention", r2.text
    formal = _formal_rows(client, h, FIXTURE_DRUM)
    assert len(formal) == 1, f"同鼓次正式加脂应仅一行：{formal}"
    assert formal[0]["side"] == "甲席", formal
    # 败方转影子草案，不丢请求
    assert any(
        x["side"] == "乙席" and x["state"] == "contention"
        for x in _draft_rows(client, h, FIXTURE_DRUM)
    )


def test_loser_adds_no_formal_fat(client):
    """失败测甲：败方（乙席）再次提交，正式加脂区不得增行。"""
    h = _login(client)
    before = _formal_rows(client, h, FIXTURE_DRUM)
    r = client.post(
        "/api/fat/doses",
        headers=h,
        json={"side": "乙席", "drum": FIXTURE_DRUM, "pct": 2.5, "note": "败方提交"},
    )
    assert r.status_code in (200, 202), r.text
    assert r.json()["item"]["zone"] == "draft", r.text
    assert r.json()["item"]["state"] == "contention", r.text
    after = _formal_rows(client, h, FIXTURE_DRUM)
    assert len(after) == len(before), (
        f"败方仍增正式加脂：before={len(before)} after={len(after)}"
    )
    assert {x["side"] for x in after} == {"甲席"}, "败方加脂栏未静，正式区出现败方行"


def test_incomplete_dose_rejected_without_formal_write(client):
    """甲路径事务判据的乙路径等价：未齐套（计量非法）整笔拒绝，不落任何库。"""
    h = _login(client)
    before = _formal_rows(client, h, FIXTURE_DRUM)
    drafts_before = _draft_rows(client, h, FIXTURE_DRUM)
    bad = client.post(
        "/api/fat/doses",
        headers=h,
        json={"side": "甲席", "drum": FIXTURE_DRUM, "pct": 0, "note": "零计量"},
    )
    assert bad.status_code == 400, bad.text
    assert "计量" in bad.json()["error"]
    assert len(_formal_rows(client, h, FIXTURE_DRUM)) == len(before)
    assert len(_draft_rows(client, h, FIXTURE_DRUM)) == len(drafts_before)
