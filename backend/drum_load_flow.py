"""转鼓负荷服务 · tannbark-07。

职责：鼓次台账的登记、负荷栏与「升正方」读取。本服务不写正式加脂区，
只接收加脂计量服务在升正事务内提交的负荷刷新请求，保证：
- 鼓次负荷栏只认已升正（zone='formal'）的加脂行；
- 影子草案与争用痕永不计入 load_pct / fat_side；
- 同一鼓次 formal_rows 与加脂正式区行数同源（同一 SQL 计数）。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

from backend.fat_policy import ZONE_DRAFT, ZONE_FORMAL


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def list_drums(conn: sqlite3.Connection) -> list[dict]:
    """转鼓页读取口：每鼓一行，附正式行数与草案/争用分列。"""
    out: list[dict] = []
    for r in conn.execute("SELECT * FROM tann_drums ORDER BY drum_code").fetchall():
        item = dict(r)
        formal = conn.execute(
            "SELECT side, pct FROM fat_doses WHERE drum_code=? AND zone=? ORDER BY id",
            (r["drum_code"], ZONE_FORMAL),
        ).fetchall()
        item["formal_rows"] = len(formal)
        item["formal_side"] = formal[0]["side"] if formal else ""
        item["formal_pct"] = round(sum(float(x["pct"]) for x in formal), 3)
        item["draft_rows"] = int(
            conn.execute(
                "SELECT COUNT(*) FROM fat_doses WHERE drum_code=? AND zone=?",
                (r["drum_code"], ZONE_DRAFT),
            ).fetchone()[0]
        )
        item["contention_rows"] = int(
            conn.execute(
                "SELECT COUNT(*) FROM fat_contention WHERE drum_code=?",
                (r["drum_code"],),
            ).fetchone()[0]
        )
        item["fed"] = item["formal_rows"] > 0
        out.append(item)
    return out


def drum_line(conn: sqlite3.Connection, drum: str) -> dict | None:
    for x in list_drums(conn):
        if x["drum_code"] == drum:
            return x
    return None


def refresh_load(
    conn: sqlite3.Connection, drum: str, side: str, total_pct: float, formal_rows: int
) -> None:
    """加脂计量服务升正事务内调用：单点刷新鼓次负荷栏。

    只在此处更新 tann_drums 的 fat_side / fat_pct / load_pct / formal_rows，
    其余模块不得另行改写，避免负荷栏与正式区脱钩。
    """
    if formal_rows <= 0 or not side:
        raise ValueError("未升正不得刷新鼓次负荷")
    conn.execute(
        """
        UPDATE tann_drums
        SET status='加脂升正', fat_side=?, fat_pct=?, load_pct=?, formal_rows=?,
            updated_at=?
        WHERE drum_code=?
        """,
        (side, float(total_pct), float(total_pct), int(formal_rows), _now(), drum),
    )


def require_drum(conn: sqlite3.Connection, drum: str) -> dict:
    row = conn.execute("SELECT * FROM tann_drums WHERE drum_code=?", (drum,)).fetchone()
    if not row:
        from backend import policy

        raise policy.RuleError("转鼓不存在")
    return dict(row)


def stats(conn: sqlite3.Connection) -> dict[str, Any]:
    rows = list_drums(conn)
    return {
        "drums": len(rows),
        "fed_drums": sum(1 for x in rows if x["fed"]),
        "formal_fat_rows": sum(x["formal_rows"] for x in rows),
        "draft_fat_rows": sum(x["draft_rows"] for x in rows),
        "contention_rows": sum(x["contention_rows"] for x in rows),
    }
