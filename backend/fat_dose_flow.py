"""加脂计量服务 · tannbark-07。

主链路：同鼓次双席抢加脂计量落账。本服务取【乙路径】：
请求先落影子加脂草案，正式加脂区在升正前冻结，齐套后原子迁入正式区。

写路径唯一：draft -> (互斥「加脂鼓次互斥」) -> formal。
甲路径（同事务直写正式区）整体弃用，两路不得并用。

并发边界：两个席位的"检查+升正"必须串行。本服务用进程内
_WRITE_LOCK 把整段包成临界区，再用 SQLite 唯一索引
ux_fat_formal_per_drum 作库层最终断言；两条边界互不代替。
"""
from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from typing import Any

from backend import drum_load_flow, identity, mutex, policy
from backend.fat_policy import MUTEX_KIND, ZONE_DRAFT, ZONE_FORMAL

FAT_PCT_MAX = 100.0

# 全应用共享一条 SQLite 连接（check_same_thread=False），
# 同一时刻只允许一个加脂写路径进入检查+升正。
_WRITE_LOCK = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _require_pct(pct: float) -> float:
    """齐套判据 a：计量须为正且不超过上限。"""
    x = policy.require_positive(pct, "加脂计量")
    if x > FAT_PCT_MAX:
        raise policy.RuleError("加脂计量超过上限")
    return x


def list_doses(conn: sqlite3.Connection, drum: str | None = None, zone: str | None = None) -> list[dict]:
    sql = "SELECT * FROM fat_doses"
    where: list[str] = []
    args: list[Any] = []
    if drum:
        where.append("drum_code=?")
        args.append(drum)
    if zone:
        where.append("zone=?")
        args.append(zone)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY id"
    return [dict(r) for r in conn.execute(sql, args).fetchall()]


def list_contention(conn: sqlite3.Connection, drum: str | None = None) -> list[dict]:
    if drum:
        rows = conn.execute(
            "SELECT * FROM fat_contention WHERE drum_code=? ORDER BY id", (drum,)
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM fat_contention ORDER BY id").fetchall()
    return [dict(r) for r in rows]


def formal_side(conn: sqlite3.Connection, drum: str) -> str | None:
    row = conn.execute(
        "SELECT side FROM fat_doses WHERE drum_code=? AND zone=? ORDER BY id LIMIT 1",
        (drum, ZONE_FORMAL),
    ).fetchone()
    return row["side"] if row else None


def _record_contention(
    conn: sqlite3.Connection, drum: str, winner: str, loser: str, reason: str
) -> None:
    conn.execute(
        """
        INSERT INTO fat_contention
        (drum_code, mutex_kind, winner_side, loser_side, reason, logged_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (drum, MUTEX_KIND, winner, loser, reason[:120], _now()),
    )


def _promote(conn: sqlite3.Connection, dose_id: int, drum: str, side: str) -> bool:
    """把一笔草案原子迁入正式区，并单点刷新鼓次负荷。

    SQLite 单条 UPDATE 带 WHERE zone='draft' 本身即为原子迁移；
    唯一索引 ux_fat_formal_per_drum 兜底同鼓次双正式行。
    """
    cur = conn.execute(
        """
        UPDATE fat_doses
        SET zone=?, state='formal', promoted_at=?
        WHERE id=? AND zone=? AND drum_code=? AND side=?
        """,
        (ZONE_FORMAL, _now(), dose_id, ZONE_DRAFT, drum, side),
    )
    if cur.rowcount != 1:
        return False
    total = conn.execute(
        "SELECT COALESCE(SUM(pct),0) AS s FROM fat_doses WHERE drum_code=? AND zone=?",
        (drum, ZONE_FORMAL),
    ).fetchone()["s"]
    n = conn.execute(
        "SELECT COUNT(*) AS n FROM fat_doses WHERE drum_code=? AND zone=?",
        (drum, ZONE_FORMAL),
    ).fetchone()["n"]
    # 负荷栏由转鼓负荷服务单点刷新，加脂服务不直接写 tann_drums。
    drum_load_flow.refresh_load(conn, drum, side, float(total), int(n))
    return True


def submit_dose(
    conn: sqlite3.Connection,
    user: dict,
    *,
    side: str,
    drum: str,
    pct: float,
    note: str = "",
) -> dict[str, Any]:
    """提交一笔加脂计量。唯一写路径：草案 -> 齐套 -> 互斥 -> 升正。

    整段在 _WRITE_LOCK 临界区内执行，双席并发时后到者必看到先到者的草案，
    因此第二席必然触发齐套或转为争用败方。
    """
    side = policy.require_text(side, "席位", max_len=20)
    drum = policy.require_text(drum, "鼓次", max_len=40)
    pct = _require_pct(pct)

    with _WRITE_LOCK:
        drow = conn.execute("SELECT * FROM tann_drums WHERE drum_code=?", (drum,)).fetchone()
        if not drow:
            raise policy.RuleError("转鼓不存在")
        ref_id = int(drow["id"])

        # 0) 已在升正前被争用拒绝的席位：只留争用痕，不再新增草案
        winner = formal_side(conn, drum)
        if winner and winner != side:
            _record_contention(conn, drum, winner, side, f"鼓次已由 {winner} 升正")
            conn.commit()
            identity.audit(conn, user["username"], "加脂争用败方", f"{drum} {side}")
            return {
                "item": {
                    "drum_code": drum,
                    "side": side,
                    "zone": ZONE_DRAFT,
                    "state": "contention",
                },
                "contended": True,
                "winner": winner,
            }
        if winner == side:
            # 同席重复：保持已升正
            row = conn.execute(
                "SELECT * FROM fat_doses WHERE drum_code=? AND side=? AND zone=? ORDER BY id DESC LIMIT 1",
                (drum, side, ZONE_FORMAL),
            ).fetchone()
            return {"item": dict(row), "contended": False, "winner": side}

        # 1) 影子草案落库（正式区冻结不动）。同席重复提交时旧的持锁草案
        #    转 superseded，保证同席每鼓仅一笔可用草案，草案边界可数。
        conn.execute(
            "UPDATE fat_doses SET state='superseded' "
            "WHERE drum_code=? AND side=? AND zone=? AND state='held'",
            (drum, side, ZONE_DRAFT),
        )
        conn.execute(
            """
            INSERT INTO fat_doses (drum_code, side, pct, zone, state, operator, note, created_at)
            VALUES (?, ?, ?, ?, 'pending', ?, ?, ?)
            """,
            (drum, side, pct, ZONE_DRAFT, user["display_name"], note or "", _now()),
        )
        dose_id = conn.execute(
            "SELECT id FROM fat_doses WHERE drum_code=? AND side=? AND zone=? "
            "ORDER BY id DESC LIMIT 1",
            (drum, side, ZONE_DRAFT),
        ).fetchone()["id"]

        # 2) 齐套判定：持锁席已落草案 + 本席到达 => 齐套
        held = conn.execute(
            """
            SELECT d.id, d.side FROM fat_doses d
            JOIN mutex_locks m ON m.kind=? AND m.ref_id=?
            WHERE d.drum_code=? AND d.zone=? AND d.state='held' AND m.holder=d.side
            ORDER BY d.id DESC LIMIT 1
            """,
            (MUTEX_KIND, ref_id, drum, ZONE_DRAFT),
        ).fetchone()
        if held and held["side"] != side:
            if not _promote(conn, int(held["id"]), drum, held["side"]):
                raise policy.RuleError("加脂升正失败")
            _record_contention(conn, drum, held["side"], side, "同鼓次已由持锁席升正")
            conn.execute("UPDATE fat_doses SET state='contention' WHERE id=?", (dose_id,))
            conn.commit()
            identity.audit(conn, user["username"], "加脂争用败方", f"{drum} {side}")
            return {
                "item": dict(
                    conn.execute("SELECT * FROM fat_doses WHERE id=?", (dose_id,)).fetchone()
                ),
                "contended": True,
                "winner": held["side"],
            }

        # 3) 未齐套：取得鼓次占锁，草案停在影子态 held，正式区不增行。
        try:
            mutex.acquire(conn, MUTEX_KIND, ref_id, side)
        except PermissionError:
            holder = conn.execute(
                "SELECT holder FROM mutex_locks WHERE kind=? AND ref_id=?",
                (MUTEX_KIND, ref_id),
            ).fetchone()
            holder_side = holder["holder"] if holder else "未知"
            _record_contention(conn, drum, holder_side, side, "互斥被占")
            conn.execute("UPDATE fat_doses SET state='contention' WHERE id=?", (dose_id,))
            conn.commit()
            identity.audit(conn, user["username"], "加脂争用败方", f"{drum} {side}")
            return {
                "item": dict(
                    conn.execute("SELECT * FROM fat_doses WHERE id=?", (dose_id,)).fetchone()
                ),
                "contended": True,
                "winner": holder_side,
            }
        conn.execute("UPDATE fat_doses SET state='held' WHERE id=?", (dose_id,))
        conn.commit()
        identity.audit(conn, user["username"], "加脂草案落影", f"{drum} {side}")
        return {
            "item": dict(conn.execute("SELECT * FROM fat_doses WHERE id=?", (dose_id,)).fetchone()),
            "contended": False,
            "winner": "",
        }


def drum_rows(conn: sqlite3.Connection) -> list[dict]:
    """转鼓负荷读取口（委托转鼓负荷服务，保持单一来源）。"""
    return drum_load_flow.list_drums(conn)


def drum_line(conn: sqlite3.Connection, drum: str) -> dict | None:
    return drum_load_flow.drum_line(conn, drum)
