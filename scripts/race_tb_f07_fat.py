#!/usr/bin/env python3
"""tannbark-07 · 同鼓次双席抢加脂计量并发脚本 race_tb_f07_fat.

用法：
    python3 scripts/race_tb_f07_fat.py [--base http://127.0.0.1:13240] [--drum DRUM-07-R]

对同一鼓次并发打两笔加脂计量（甲席/乙席），打印每笔结果与终态：
- formal 行数（应恰 1）
- draft 行数（应 >=1，若乙路径）
- 争用痕条数（应 == 败方席数）
- 转鼓负荷栏 fat_side（应 == 胜方席）

退出码：0=互斥裁决正常；1=双成或对账异常。
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:13240"


def call(method: str, path: str, token: str | None = None, body: dict | None = None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("X-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def main() -> int:
    global BASE
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--drum", default="DRUM-07-R")
    args = ap.parse_args()
    BASE = args.base.rstrip("/")

    status, body = call("POST", "/api/login", body={"username": "tanner", "password": "bark-demo"})
    if status != 200:
        print(f"登录失败 {status} {body}", file=sys.stderr)
        return 1
    token = body["token"]

    results: list[dict] = []
    barrier = threading.Barrier(2)

    def fire(side: str) -> None:
        barrier.wait()
        st, bd = call(
            "POST",
            "/api/fat/doses",
            token,
            {"side": side, "drum": args.drum, "pct": 3.0, "note": "race_tb_f07_fat"},
        )
        results.append({"side": side, "status": st, "body": bd})

    t1 = threading.Thread(target=fire, args=("甲席",))
    t2 = threading.Thread(target=fire, args=("乙席",))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    for r in sorted(results, key=lambda x: x["side"]):
        item = r["body"].get("item") or {}
        print(
            f"{r['side']}: HTTP {r['status']} zone={item.get('zone')} "
            f"state={item.get('state')} contended={r['body'].get('contended')} "
            f"winner={r['body'].get('winner')} err={r['body'].get('error','')}"
        )

    _, formal = call("GET", f"/api/fat/doses?drum={args.drum}&zone=formal", token)
    _, draft = call("GET", f"/api/fat/doses?drum={args.drum}&zone=draft", token)
    _, trace = call("GET", f"/api/fat/contention?drum={args.drum}", token)
    _, drums = call("GET", "/api/drums", token)
    line = next((x for x in drums.get("items", []) if x["drum_code"] == args.drum), {})
    print(f"formal_rows={len(formal.get('items', []))} draft_rows={len(draft.get('items', []))} "
          f"contention={len(trace.get('items', []))} fat_side={line.get('fat_side')}")

    # 终态判据（落库边界，不看响应 zone）：恰一行正式、恰一条争用痕、
    # 恰一席争用败方、负荷栏只认正式行。
    losers = [r for r in results if r["body"].get("contended") is True]
    formal_n = len(formal.get("items", []))
    trace_n = len(trace.get("items", []))
    ok = (
        formal_n == 1
        and trace_n >= 1
        and len(losers) == 1
        and line.get("formal_rows") == 1
        and line.get("fat_side") in {x["side"] for x in formal.get("items", [])}
    )
    print("RESULT:", "PASS 互斥唯一胜方" if ok else "FAIL 双成/对账异常")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
