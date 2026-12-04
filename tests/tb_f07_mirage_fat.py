"""tannbark-07 · 总览对账假绿失败测。

乙路径口径：影子加脂草案升正前冻结，正式加脂栏不动；
总览页「已加脂」只统计 zone='formal' 的行。
本测盯两处假绿，且要求二者不同构：
1. 写口假绿——草案接口成功却在正式区提前落账；
2. 对账假绿——总览把未升正草案/败方刷成已加脂。

改前红灯基线：当前无草案区、总览无加脂口径，断言失败即事故档案。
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

FIXTURE_DRUM = "DRUM-07-B1"


@pytest.fixture(scope="module")
def client():
    bootstrap()
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, user: str = "tanner", password: str = "bark-demo") -> dict:
    r = client.post("/api/login", json={"username": user, "password": password})
    assert r.status_code == 200, r.text
    return {"X-Token": r.json()["token"]}


def _overview_fat(client: TestClient, h: dict) -> dict[str, dict]:
    r = client.get("/api/overview", headers=h)
    assert r.status_code == 200, r.text
    return {x["drum"]: x for x in r.json()["data"]["fat_drums"]}


def test_draft_success_does_not_touch_formal(client):
    """写口假绿：单席草案成功（200），正式加脂栏与总览计数都不动。"""
    h = _login(client)
    before_formal = client.get("/api/fat/doses", headers=h, params={"drum": FIXTURE_DRUM, "zone": "formal"})
    assert before_formal.status_code == 200, before_formal.text
    ov_before = _overview_fat(client, h).get(FIXTURE_DRUM, {})
    r = client.post(
        "/api/fat/doses",
        headers=h,
        json={"side": "甲席", "drum": FIXTURE_DRUM, "pct": 3.2, "note": "影子草案"},
    )
    assert r.status_code in (200, 202), r.text
    assert r.json()["item"]["zone"] == "draft", "写口假绿：草案直接落了正式区"
    after_formal = client.get("/api/fat/doses", headers=h, params={"drum": FIXTURE_DRUM, "zone": "formal"})
    assert after_formal.status_code == 200, after_formal.text
    assert len(after_formal.json()["items"]) == len(before_formal.json()["items"]), "正式加脂栏在升正前被改写"
    assert after_formal.json()["items"] == before_formal.json()["items"], "正式区行内容被草案污染"
    ov_after = _overview_fat(client, h).get(FIXTURE_DRUM, {})
    assert ov_after.get("fed") is (ov_before.get("fed", False)), "草案写成功却置位总览 fed"
    assert ov_after.get("formal_rows", 0) == ov_before.get("formal_rows", 0), "草案写成功却抬高总览正式计数"


def test_overview_never_marks_loser_as_fed(client):
    """对账假绿：齐套升正后，总览不得把败方刷成已加脂。"""
    h = _login(client)
    # 甲席已落草案（上一测），乙席到达即齐套：甲席升正，乙席败
    r = client.post(
        "/api/fat/doses",
        headers=h,
        json={"side": "乙席", "drum": FIXTURE_DRUM, "pct": 3.2, "note": "败方草案"},
    )
    assert r.status_code in (200, 202), r.text
    assert r.json()["item"]["zone"] == "draft"
    assert r.json()["item"]["state"] == "contention"
    lines = _overview_fat(client, h)
    line = lines.get(FIXTURE_DRUM) or {}
    assert line.get("formal_side") == "甲席", f"总览把败方刷成已加脂：{line}"
    assert line.get("formal_rows") == 1, f"总览正式计数被影子草案污染：{line}"
    assert line.get("draft_rows", 0) >= 1, f"总览应单列草案数：{line}"


def test_overview_fed_flag_requires_formal_row(client):
    """单点救齐禁令：总览 fed 标记必须与正式区行数同源，不得凭草案置位。"""
    h = _login(client)
    drum = "DRUM-07-B2"
    client.post(
        "/api/fat/doses",
        headers=h,
        json={"side": "乙席", "drum": drum, "pct": 3.2, "note": "仅草案不可置 fed"},
    )
    raw = client.get("/api/fat/doses", headers=h, params={"drum": drum, "zone": "formal"})
    assert raw.status_code == 200, raw.text
    formal_n = len(raw.json()["items"])
    line = _overview_fat(client, h).get(drum) or {}
    assert line.get("fed") is (formal_n > 0), f"fed 标记与正式区行数不同源：{line} / formal_n={formal_n}"
