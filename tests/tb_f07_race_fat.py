"""tannbark-07 · 争用失败测：加脂鼓次互斥双成须红。

互斥名「加脂鼓次互斥」。同一鼓次两席并发抢加脂计量：
- 互斥必须裁决出唯一胜方：恰一行升正（zone='formal'）；
- 两方都升正即「双成」，本测判红；
- 败方只留争用痕（贫困轨迹），正式加脂栏安静；
- 转鼓负荷服务须同笔联动：鼓次负荷栏只认胜方。
"""
from __future__ import annotations

import os
import tempfile
import threading

import pytest
from fastapi.testclient import TestClient

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["TANNBARK_DB"] = _tmp.name

from app import app  # noqa: E402
from backend.store import bootstrap  # noqa: E402

FIXTURE_DRUM = "DRUM-07-R"
MUTEX_NAME = "加脂鼓次互斥"


@pytest.fixture(scope="module")
def client():
    bootstrap()
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, user: str = "tanner", password: str = "bark-demo") -> dict:
    r = client.post("/api/login", json={"username": user, "password": password})
    assert r.status_code == 200, r.text
    return {"X-Token": r.json()["token"]}


def _drum_line(client: TestClient, h: dict, drum: str) -> dict:
    r = client.get("/api/drums", headers=h)
    assert r.status_code == 200, r.text
    for x in r.json()["items"]:
        if x["drum_code"] == drum:
            return x
    return {}


def test_mutex_double_win_is_red(client):
    """并发双请求：互斥双成须红，恰一方升正。"""
    h = _login(client)
    results: list[dict] = []
    barrier = threading.Barrier(2)

    def fire(side: str) -> None:
        barrier.wait()
        r = client.post(
            "/api/fat/doses",
            headers=h,
            json={"side": side, "drum": FIXTURE_DRUM, "pct": 3.0, "note": "争用夹具"},
        )
        results.append({"side": side, "status": r.status_code, "body": r.json()})

    t1 = threading.Thread(target=fire, args=("甲席",))
    t2 = threading.Thread(target=fire, args=("乙席",))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert len(results) == 2, results
    assert all(x["status"] in (200, 202) for x in results), results
    # 互斥裁决：同鼓次正式区恰一行（双成=两行，判红）；败方只留争用痕。
    formal_rows = client.get("/api/fat/doses", headers=h, params={"drum": FIXTURE_DRUM, "zone": "formal"})
    assert formal_rows.status_code == 200, formal_rows.text
    rows = formal_rows.json()["items"]
    assert len(rows) == 1, f"加脂鼓次互斥双成/未裁决唯一胜方：{results} formal={rows}"
    winner_side = rows[0]["side"]
    losers = [x for x in results if x["side"] != winner_side]
    assert len(losers) == 1, f"应恰有一席败：{results}"
    assert all(x["body"].get("contended") is True for x in losers), losers
    assert all(x["body"]["item"].get("zone") == "draft" for x in losers), losers
    # 败方只留争用痕
    trace = client.get("/api/fat/contention", headers=h, params={"drum": FIXTURE_DRUM})
    assert trace.status_code == 200, trace.text
    assert len(trace.json()["items"]) >= 1, "败方未留争用痕"
    assert {x["loser_side"] for x in trace.json()["items"]} == {losers[0]["side"]}
    # 转鼓负荷联动：负荷栏只认胜方
    line = _drum_line(client, h, FIXTURE_DRUM)
    assert line, "转鼓负荷服务未登记该鼓"
    assert line["fat_side"] == winner_side, line
    assert line["formal_rows"] == 1, line


def test_mutex_named_lock_registered(client):
    """互斥名须落在「加脂鼓次互斥」，且持有者即胜方（鼓次占锁保留至鼓次结束）。"""
    h = _login(client)
    r = client.get("/api/mutex/locks", headers=h)
    assert r.status_code == 200, r.text
    line = _drum_line(client, h, FIXTURE_DRUM)
    kind_rows = [x for x in r.json()["items"] if x["kind"] == MUTEX_NAME]
    assert kind_rows, f"互斥台账无「{MUTEX_NAME}」记录"
    assert any(x["holder"] == line.get("fat_side") for x in kind_rows), (kind_rows, line)
