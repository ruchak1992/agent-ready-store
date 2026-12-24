"""Storage: Postgres (Neon) when DATABASE_URL is set, otherwise a local SQLite file.

Reports are stored whole as JSON on the audit row (issues, worst products and the
per-check detail live inside it), which is all v1 needs to serve share links.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterator

DATABASE_URL = os.environ.get("DATABASE_URL", "")
IS_PG = DATABASE_URL.startswith(("postgres://", "postgresql://"))

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS stores (
        domain TEXT PRIMARY KEY,
        display_name TEXT,
        category TEXT,
        is_shopify BOOLEAN,
        is_benchmark BOOLEAN DEFAULT FALSE,
        first_seen_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS audits (
        id TEXT PRIMARY KEY,
        store_domain TEXT NOT NULL,
        created_at TEXT NOT NULL,
        source TEXT NOT NULL,
        status TEXT NOT NULL,
        stage TEXT,
        rules_version TEXT,
        overall_score INTEGER,
        error_code TEXT,
        error TEXT,
        duration_ms INTEGER,
        report TEXT,
        agent_sample TEXT
    )""",
    "CREATE INDEX IF NOT EXISTS audits_store_idx ON audits (store_domain, created_at)",
    """CREATE TABLE IF NOT EXISTS agent_reads (
        audit_id TEXT PRIMARY KEY,
        store_domain TEXT NOT NULL,
        model TEXT NOT NULL,
        run_kind TEXT NOT NULL,
        result TEXT NOT NULL,
        input_tokens INTEGER,
        output_tokens INTEGER,
        cost_usd REAL,
        created_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS usage_counter (
        day TEXT PRIMARY KEY,
        llm_audits INTEGER NOT NULL DEFAULT 0,
        est_cost_usd REAL NOT NULL DEFAULT 0
    )""",
    """CREATE TABLE IF NOT EXISTS rate_limit (
        ip_hash TEXT NOT NULL,
        window_start TEXT NOT NULL,
        audit_count INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (ip_hash, window_start)
    )""",
]

_lock = threading.Lock()
_sqlite: sqlite3.Connection | None = None
_pool = None


def now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


@contextmanager
def conn() -> Iterator[Any]:
    global _sqlite, _pool
    if IS_PG:
        if _pool is None:
            from psycopg_pool import ConnectionPool

            _pool = ConnectionPool(DATABASE_URL, min_size=1, max_size=5, kwargs={"autocommit": True}, open=True)
        with _pool.connection() as c:
            yield c
    else:
        with _lock:
            if _sqlite is None:
                path = os.environ.get("SQLITE_PATH", os.path.join(os.path.dirname(__file__), "..", "local.db"))
                _sqlite = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
            yield _sqlite


def _q(sql: str) -> str:
    return sql if IS_PG else sql.replace("%s", "?")


def execute(sql: str, params: tuple = ()) -> None:
    with conn() as c:
        c.execute(_q(sql), params)


def fetchone(sql: str, params: tuple = ()) -> dict | None:
    with conn() as c:
        cur = c.execute(_q(sql), params)
        row = cur.fetchone()
        if row is None:
            return None
        cols = [d[0] for d in cur.description]
        return dict(zip(cols, row))


def init() -> None:
    for s in SCHEMA:
        execute(s)


# ---------------------------------------------------------------- audits

def upsert_store(domain: str, display_name: str | None, is_shopify: bool | None) -> None:
    execute(
        "INSERT INTO stores (domain, display_name, is_shopify, first_seen_at) VALUES (%s, %s, %s, %s) "
        "ON CONFLICT (domain) DO UPDATE SET display_name = COALESCE(EXCLUDED.display_name, stores.display_name), "
        "is_shopify = COALESCE(EXCLUDED.is_shopify, stores.is_shopify)",
        (domain, display_name, is_shopify, iso(now())),
    )


def create_audit(audit_id: str, domain: str) -> None:
    execute(
        "INSERT INTO audits (id, store_domain, created_at, source, status, stage) VALUES (%s, %s, %s, 'live', 'running', 'queued')",
        (audit_id, domain, iso(now())),
    )


def set_stage(audit_id: str, stage: str) -> None:
    execute("UPDATE audits SET stage = %s WHERE id = %s", (stage, audit_id))


def finish_audit(audit_id: str, report: dict, agent_sample: list[dict]) -> None:
    execute(
        "UPDATE audits SET status = %s, stage = 'done', rules_version = %s, overall_score = %s, duration_ms = %s, "
        "report = %s, agent_sample = %s WHERE id = %s",
        (report["status"], report["rules_version"], report["overall_score"], report["duration_ms"],
         json.dumps(report), json.dumps(agent_sample), audit_id),
    )


def fail_audit(audit_id: str, code: str, message: str) -> None:
    execute("UPDATE audits SET status = 'failed', stage = 'done', error_code = %s, error = %s WHERE id = %s", (code, message, audit_id))


def get_audit(audit_id: str) -> dict | None:
    row = fetchone("SELECT * FROM audits WHERE id = %s", (audit_id,))
    if row and row.get("report"):
        row["report"] = json.loads(row["report"])
    return row


def recent_audit(domain: str, rules_version: str, days: int = 7) -> dict | None:
    """Latest completed audit of this store under the current rules, within the cache window."""
    cutoff = iso(now() - timedelta(days=days))
    return fetchone(
        "SELECT id FROM audits WHERE store_domain = %s AND rules_version = %s AND status IN ('complete', 'partial') "
        "AND created_at >= %s ORDER BY created_at DESC LIMIT 1",
        (domain, rules_version, cutoff),
    )


def get_agent_sample(audit_id: str) -> list[dict]:
    row = fetchone("SELECT agent_sample FROM audits WHERE id = %s", (audit_id,))
    return json.loads(row["agent_sample"]) if row and row.get("agent_sample") else []


# ---------------------------------------------------------------- agent reads + caps

def get_agent_read(audit_id: str) -> dict | None:
    row = fetchone("SELECT result FROM agent_reads WHERE audit_id = %s", (audit_id,))
    return json.loads(row["result"]) if row else None


def save_agent_read(audit_id: str, domain: str, result: dict, run_kind: str = "live") -> None:
    execute(
        "INSERT INTO agent_reads (audit_id, store_domain, model, run_kind, result, input_tokens, output_tokens, cost_usd, created_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (audit_id) DO NOTHING",
        (audit_id, domain, result["model"], run_kind, json.dumps(result), result.get("input_tokens"),
         result.get("output_tokens"), result.get("cost_usd"), iso(now())),
    )


def usage_today() -> tuple[int, float]:
    row = fetchone("SELECT llm_audits, est_cost_usd FROM usage_counter WHERE day = %s", (date.today().isoformat(),))
    return (row["llm_audits"], row["est_cost_usd"]) if row else (0, 0.0)


def usage_month_cost() -> float:
    start = date.today().replace(day=1).isoformat()
    row = fetchone("SELECT COALESCE(SUM(est_cost_usd), 0) AS c FROM usage_counter WHERE day >= %s", (start,))
    return float(row["c"]) if row else 0.0


def reserve_llm_slot(daily_cap: int) -> bool:
    """Atomically take one of today's live agent-read slots. False if the cap is reached."""
    day = date.today().isoformat()
    execute("INSERT INTO usage_counter (day, llm_audits, est_cost_usd) VALUES (%s, 0, 0) ON CONFLICT (day) DO NOTHING", (day,))
    with conn() as c:
        cur = c.execute(_q("UPDATE usage_counter SET llm_audits = llm_audits + 1 WHERE day = %s AND llm_audits < %s"), (day, daily_cap))
        return cur.rowcount == 1


def release_llm_slot() -> None:
    execute("UPDATE usage_counter SET llm_audits = llm_audits - 1 WHERE day = %s AND llm_audits > 0", (date.today().isoformat(),))


def add_cost(usd: float) -> None:
    execute("UPDATE usage_counter SET est_cost_usd = est_cost_usd + %s WHERE day = %s", (usd, date.today().isoformat()))


# ---------------------------------------------------------------- rate limiting

def hit_rate_limit(ip_hash: str, limit: int) -> bool:
    """Count one audit for this visitor in the current hour. True if they're over the limit."""
    window = iso(now().replace(minute=0, second=0, microsecond=0))
    execute(
        "INSERT INTO rate_limit (ip_hash, window_start, audit_count) VALUES (%s, %s, 1) "
        "ON CONFLICT (ip_hash, window_start) DO UPDATE SET audit_count = rate_limit.audit_count + 1",
        (ip_hash, window),
    )
    row = fetchone("SELECT audit_count FROM rate_limit WHERE ip_hash = %s AND window_start = %s", (ip_hash, window))
    execute("DELETE FROM rate_limit WHERE window_start < %s", (iso(now() - timedelta(hours=24)),))
    return bool(row and row["audit_count"] > limit)
