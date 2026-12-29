"""Persistent SQLite audit & human-approval store (isolated from the read-only supply-chain DB)."""

from __future__ import annotations

import json
import pathlib
import sqlite3
from datetime import datetime, timedelta, timezone


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


class AuditStore:
    """Persists agent runs, traces, and single-use human approval decisions."""

    def __init__(self, db_path: str | pathlib.Path = ":memory:") -> None:
        self.db_path = str(db_path)
        self._is_memory = self.db_path == ":memory:"
        if not self._is_memory:
            pathlib.Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._mem_con: sqlite3.Connection | None = (
            sqlite3.connect(":memory:", check_same_thread=False) if self._is_memory else None
        )
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        if self._mem_con is not None:
            return self._mem_con
        con = sqlite3.connect(self.db_path, timeout=5.0)
        con.row_factory = sqlite3.Row
        return con

    def _close(self, con: sqlite3.Connection) -> None:
        if not self._is_memory:
            con.close()

    def _init_schema(self) -> None:
        con = self._connect()
        try:
            con.row_factory = sqlite3.Row
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    question TEXT NOT NULL,
                    status TEXT NOT NULL,
                    plan_json TEXT NOT NULL,
                    answer TEXT NOT NULL,
                    citations_json TEXT NOT NULL,
                    critic_notes_json TEXT NOT NULL,
                    pending_action TEXT NOT NULL DEFAULT '',
                    provider TEXT NOT NULL DEFAULT 'deterministic',
                    faithfulness_score REAL,
                    total_latency_ms REAL NOT NULL DEFAULT 0.0,
                    cost_usd REAL NOT NULL DEFAULT 0.0,
                    result_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS approvals (
                    run_id TEXT PRIMARY KEY,
                    action TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    decided_at TEXT,
                    decided_by TEXT,
                    reason TEXT,
                    result_json TEXT NOT NULL
                );
                """
            )
            con.commit()
        finally:
            self._close(con)

    def save_run(self, result: dict, question: str) -> None:
        con = self._connect()
        try:
            summary = result.get("trace", {}).get("summary", {})
            con.execute(
                """
                INSERT OR REPLACE INTO runs (
                    run_id, created_at, question, status, plan_json, answer,
                    citations_json, critic_notes_json, pending_action, provider,
                    faithfulness_score, total_latency_ms, cost_usd, result_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result["run_id"],
                    _iso(_utc_now()),
                    question,
                    result["status"],
                    json.dumps(result.get("plan", [])),
                    result.get("answer", ""),
                    json.dumps(result.get("citations", [])),
                    json.dumps(result.get("critic_notes", [])),
                    result.get("pending_action", ""),
                    summary.get("provider", "deterministic"),
                    result.get("faithfulness_score"),
                    float(summary.get("total_latency_ms", 0.0)),
                    float(summary.get("cost_usd", 0.0)),
                    json.dumps(result, default=str),
                ),
            )
            con.commit()
        finally:
            self._close(con)

    def get_run(self, run_id: str) -> dict | None:
        con = self._connect()
        try:
            con.row_factory = sqlite3.Row
            row = con.execute("SELECT result_json, created_at, question FROM runs WHERE run_id = ?", (run_id,)).fetchone()
            if not row:
                return None
            payload = json.loads(row["result_json"])
            payload["created_at"] = row["created_at"]
            payload["question"] = row["question"]
            return payload
        finally:
            self._close(con)

    def list_runs(self, limit: int = 50) -> list[dict]:
        con = self._connect()
        try:
            con.row_factory = sqlite3.Row
            rows = con.execute(
                """
                SELECT run_id, created_at, question, status, pending_action,
                       provider, faithfulness_score, total_latency_ms, cost_usd
                FROM runs ORDER BY rowid DESC LIMIT ?
                """,
                (max(1, min(limit, 200)),),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            self._close(con)

    def create_pending_approval(
        self, run_id: str, action: str, result: dict, ttl_minutes: int = 60
    ) -> dict:
        now = _utc_now()
        exp = now + timedelta(minutes=ttl_minutes)
        con = self._connect()
        try:
            con.execute(
                """
                INSERT OR REPLACE INTO approvals (
                    run_id, action, status, created_at, expires_at,
                    decided_at, decided_by, reason, result_json
                ) VALUES (?, ?, 'pending', ?, ?, NULL, NULL, NULL, ?)
                """,
                (run_id, action, _iso(now), _iso(exp), json.dumps(result, default=str)),
            )
            con.commit()
            return {"run_id": run_id, "action": action, "status": "pending", "expires_at": _iso(exp)}
        finally:
            self._close(con)

    def decide_approval(
        self,
        run_id: str,
        approved: bool,
        decided_by: str = "human",
        reason: str = "",
    ) -> dict:
        """Atomically decide a pending approval once; prevents replay across restarts."""
        now_dt = _utc_now()
        now_iso = _iso(now_dt)
        con = self._connect()
        try:
            con.row_factory = sqlite3.Row
            row = con.execute("SELECT * FROM approvals WHERE run_id = ?", (run_id,)).fetchone()
            if row is None:
                return {"ok": False, "error": "unknown or already-decided run_id"}
            if row["status"] != "pending":
                return {
                    "ok": False,
                    "error": f"approval already decided ({row['status']}) at {row['decided_at']}",
                }
            if datetime.fromisoformat(row["expires_at"]) < now_dt:
                con.execute(
                    "UPDATE approvals SET status = 'expired', decided_at = ? WHERE run_id = ? AND status = 'pending'",
                    (now_iso, run_id),
                )
                con.commit()
                return {"ok": False, "error": "approval request has expired"}

            new_status = "approved" if approved else "rejected"
            cur = con.execute(
                """
                UPDATE approvals
                SET status = ?, decided_at = ?, decided_by = ?, reason = ?
                WHERE run_id = ? AND status = 'pending'
                """,
                (new_status, now_iso, decided_by, reason, run_id),
            )
            if cur.rowcount != 1:
                con.commit()
                return {"ok": False, "error": "unknown or already-decided run_id"}

            payload = json.loads(row["result_json"])
            action = row["action"]
            payload["status"] = "done"
            note = (
                f"human approved action: {action} by {decided_by}"
                + (f" ({reason})" if reason else "")
                + " (simulated locally, nothing sent externally)"
                if approved
                else f"human rejected action: {action} by {decided_by}"
                + (f" ({reason})" if reason else "")
            )
            payload.setdefault("critic_notes", []).append(note)
            payload["approval_record"] = {
                "status": new_status,
                "action": action,
                "decided_by": decided_by,
                "decided_at": now_iso,
                "reason": reason,
            }
            con.execute(
                "UPDATE runs SET status = ?, critic_notes_json = ?, result_json = ? WHERE run_id = ?",
                ("done", json.dumps(payload["critic_notes"]), json.dumps(payload, default=str), run_id),
            )
            con.commit()
            return {"ok": True, **payload}
        finally:
            self._close(con)

    def list_approvals(self, status: str | None = None, limit: int = 50) -> list[dict]:
        con = self._connect()
        try:
            con.row_factory = sqlite3.Row
            if status:
                rows = con.execute(
                    """
                    SELECT run_id, action, status, created_at, expires_at, decided_at, decided_by, reason
                    FROM approvals WHERE status = ? ORDER BY rowid DESC LIMIT ?
                    """,
                    (status, max(1, min(limit, 200))),
                ).fetchall()
            else:
                rows = con.execute(
                    """
                    SELECT run_id, action, status, created_at, expires_at, decided_at, decided_by, reason
                    FROM approvals ORDER BY rowid DESC LIMIT ?
                    """,
                    (max(1, min(limit, 200)),),
                ).fetchall()
            return [dict(r) for r in rows]
        finally:
            self._close(con)

    def stats(self) -> dict:
        con = self._connect()
        try:
            con.row_factory = sqlite3.Row
            run_counts = {
                r["status"]: r["c"]
                for r in con.execute("SELECT status, COUNT(*) AS c FROM runs GROUP BY status").fetchall()
            }
            app_counts = {
                r["status"]: r["c"]
                for r in con.execute("SELECT status, COUNT(*) AS c FROM approvals GROUP BY status").fetchall()
            }
            avg_lat = con.execute("SELECT AVG(total_latency_ms) AS avg_ms FROM runs").fetchone()["avg_ms"]
            return {
                "total_runs": sum(run_counts.values()),
                "runs_by_status": run_counts,
                "approvals_by_status": app_counts,
                "avg_latency_ms": round(float(avg_lat), 3) if avg_lat is not None else 0.0,
            }
        finally:
            self._close(con)
