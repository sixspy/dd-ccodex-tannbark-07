"""工序总览服务 · tannbark-07。

对账口径写死：
- 「已加脂」只认 zone='formal' 的加脂行；
- 影子草案（zone='draft'）与败方争用痕（fat_contention）一律不计入；
- fed 标记与 formal_rows 同源（同一 SQL 计数），不得凭草案置位；
- 写口假绿与对账假绿不同构：草案写成功不抬高总览计数。

鼓次行另附 draft_rows / contention_rows，供页面把「已提交待升正」
与「已加脂」分开显示，避免单点救齐。鼓次读数统一委托转鼓负荷服务。
"""
from __future__ import annotations

import sqlite3
from typing import Any

from backend import drum_load_flow, store


def fat_drum_lines(conn: sqlite3.Connection) -> list[dict]:
    lines: list[dict] = []
    for r in drum_load_flow.list_drums(conn):
        lines.append(
            {
                "drum": r["drum_code"],
                "drum_code": r["drum_code"],
                "status": r["status"],
                "formal_side": r["formal_side"],
                "formal_rows": r["formal_rows"],
                "formal_pct": r["formal_pct"],
                "draft_rows": r["draft_rows"],
                "contention_rows": r["contention_rows"],
                # fed 与 formal_rows 同源：同一计数派生，草案不可置位。
                "fed": r["formal_rows"] > 0,
                "load_pct": float(r["load_pct"]),
            }
        )
    return lines


def overview(conn: sqlite3.Connection) -> dict[str, Any]:
    return {
        "stats": store.stats(conn),
        "fat_drums": fat_drum_lines(conn),
    }


def drums(conn: sqlite3.Connection) -> list[dict]:
    return drum_load_flow.list_drums(conn)
