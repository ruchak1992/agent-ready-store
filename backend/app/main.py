"""HTTP API for live audits.

POST /api/audits            {url}  -> {id, status}   (starts an audit, or returns a cached one)
GET  /api/audits/{id}              -> {id, status, stage, report?, error?}
POST /api/audits/{id}/agent-read   -> agent-read result (cached, capped)
GET  /api/status                   -> whether agent reads are available today
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import secrets
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import agent_read, config, db
from .fetcher import AuditError, crawl
from .safety import UnsafeURL, normalise_domain
from .sampling import pick
from .scorer import build_report

log = logging.getLogger("agent-ready")
logging.basicConfig(level=logging.INFO)

ALLOWED_ORIGINS = [o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "http://localhost:8080,http://127.0.0.1:8080").split(",") if o.strip()]
AUDITS_PER_HOUR = int(os.environ.get("AUDITS_PER_HOUR", "10"))
LLM_DAILY_CAP = int(os.environ.get("LLM_DAILY_CAP", "15"))
LLM_MONTHLY_USD = float(os.environ.get("LLM_MONTHLY_USD", "5"))
LLM_ENABLED = os.environ.get("LLM_ENABLED", "1") == "1" and bool(os.environ.get("ANTHROPIC_API_KEY"))
IP_SALT = os.environ.get("IP_SALT", "dev-salt")
MAX_CONCURRENT_AUDITS = int(os.environ.get("MAX_CONCURRENT_AUDITS", "3"))
BENCHMARK_PATH = Path(os.environ.get("BENCHMARK_PATH", Path(__file__).resolve().parents[2] / "frontend" / "data" / "benchmark.json"))

app = FastAPI(title="Agent-Ready Store API", docs_url=None, redoc_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

_audit_slots = asyncio.Semaphore(MAX_CONCURRENT_AUDITS)
_inflight_reads: dict[str, asyncio.Task] = {}
_bg: set[asyncio.Task] = set()  # keep references so tasks aren't garbage-collected
_benchmark: dict | None = None


@app.on_event("startup")
def _startup() -> None:
    global _benchmark
    db.init()
    if BENCHMARK_PATH.exists():
        _benchmark = json.loads(BENCHMARK_PATH.read_text())
        log.info("benchmark loaded: %s stores", len(_benchmark.get("scores", [])))


# ---------------------------------------------------------------- helpers

def _ip_hash(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    ip = fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")
    return hashlib.sha256((IP_SALT + ip).encode()).hexdigest()[:32]


def percentile(score: int, category: str | None = None) -> dict | None:
    if not _benchmark:
        return None
    scores = _benchmark.get("scores", [])
    if not scores:
        return None

    def pct(vals: list[int]) -> int:
        below = sum(v < score for v in vals)
        equal = sum(v == score for v in vals)
        return round(100 * (below + 0.5 * equal) / len(vals))

    out = {"overall": pct([s["score"] for s in scores]), "benchmark_size": len(scores), "rules_version": _benchmark.get("rules_version")}
    if category:
        cat = [s["score"] for s in scores if s["category"] == category]
        if len(cat) >= 5:
            out.update({"category": category, "category_pct": pct(cat), "category_size": len(cat)})
    return out


def _public(row: dict) -> dict:
    out = {"id": row["id"], "status": row["status"], "stage": row.get("stage"), "domain": row["store_domain"]}
    if row.get("report"):
        out["report"] = row["report"]
    if row["status"] == "failed":
        out["error"] = {"code": row.get("error_code"), "message": row.get("error")}
    return out


async def _run_audit(audit_id: str, raw_url: str) -> None:
    async with _audit_slots:
        try:
            c = await asyncio.wait_for(
                crawl(raw_url, progress=lambda s: asyncio.to_thread(db.set_stage, audit_id, s)),
                timeout=75,
            )
            await asyncio.to_thread(db.set_stage, audit_id, "scoring")
            report = build_report(c)
            report["id"] = audit_id
            report["percentile"] = percentile(report["overall_score"])
            await asyncio.to_thread(db.upsert_store, c.domain, report["display_name"], True)
            await asyncio.to_thread(db.finish_audit, audit_id, report, pick(c.products))
        except AuditError as e:
            if e.code == "not_shopify":
                await asyncio.to_thread(db.upsert_store, normalise_domain(raw_url), None, False)
            await asyncio.to_thread(db.fail_audit, audit_id, e.code, e.message)
        except UnsafeURL as e:
            await asyncio.to_thread(db.fail_audit, audit_id, "invalid_url", str(e))
        except asyncio.TimeoutError:
            await asyncio.to_thread(db.fail_audit, audit_id, "timeout", "The audit took too long. The store may be slow or rate-limiting us. Try again in a minute.")
        except Exception:
            log.exception("audit %s crashed", audit_id)
            await asyncio.to_thread(db.fail_audit, audit_id, "internal", "Something went wrong on our side. Please try again.")


# ---------------------------------------------------------------- routes

class AuditIn(BaseModel):
    url: str = Field(max_length=300)
    fresh: bool = False


@app.get("/health")
def health() -> dict:
    return {"ok": True, "rules_version": config.RULES_VERSION}


@app.post("/api/audits")
async def start_audit(body: AuditIn, request: Request) -> JSONResponse:
    try:
        domain = normalise_domain(body.url)
    except UnsafeURL as e:
        raise HTTPException(400, detail={"code": "invalid_url", "message": str(e)})

    if not body.fresh:
        cached = await asyncio.to_thread(db.recent_audit, domain, config.RULES_VERSION)
        if cached:
            return JSONResponse({"id": cached["id"], "status": "cached"})

    if await asyncio.to_thread(db.hit_rate_limit, _ip_hash(request), AUDITS_PER_HOUR):
        raise HTTPException(429, detail={"code": "rate_limited", "message": "You've run a lot of audits this hour. Try again in a bit."})

    audit_id = secrets.token_urlsafe(6).replace("-", "a").replace("_", "b")
    await asyncio.to_thread(db.create_audit, audit_id, domain)
    t = asyncio.create_task(_run_audit(audit_id, body.url))
    _bg.add(t)
    t.add_done_callback(_bg.discard)
    return JSONResponse({"id": audit_id, "status": "running"}, status_code=202)


@app.get("/api/audits/{audit_id}")
def get_audit(audit_id: str) -> dict:
    if not audit_id.isalnum() or len(audit_id) > 16:
        raise HTTPException(404)
    row = db.get_audit(audit_id)
    if not row:
        raise HTTPException(404, detail={"code": "not_found", "message": "We couldn't find that report."})
    out = _public(row)
    ar = db.get_agent_read(audit_id)
    if ar:
        out["agent_read"] = ar
    return out


def _llm_available() -> tuple[bool, str | None]:
    if not LLM_ENABLED:
        return False, "Agent reads aren't switched on for this server."
    used, _ = db.usage_today()
    if used >= LLM_DAILY_CAP or db.usage_month_cost() >= LLM_MONTHLY_USD:
        return False, "Agent reads are paused for today to keep this free tool free. Your score above is complete. Try again tomorrow."
    return True, None


@app.get("/api/status")
def status() -> dict:
    ok, msg = _llm_available()
    return {"agent_read_available": ok, "message": msg, "rules_version": config.RULES_VERSION}


async def _do_agent_read(audit_id: str, domain: str, products: list[dict]) -> dict:
    if not await asyncio.to_thread(db.reserve_llm_slot, LLM_DAILY_CAP):
        raise HTTPException(429, detail={"code": "llm_cap", "message": _llm_available()[1] or "Agent reads are paused for today."})
    try:
        result = await agent_read.read_live(products)
    except Exception:
        await asyncio.to_thread(db.release_llm_slot)
        log.exception("agent read failed for %s", audit_id)
        raise HTTPException(502, detail={"code": "llm_failed", "message": "The agent read didn't finish. Your score above is complete; try again in a minute."})
    await asyncio.to_thread(db.add_cost, result["cost_usd"])
    await asyncio.to_thread(db.save_agent_read, audit_id, domain, result)
    return result


@app.post("/api/audits/{audit_id}/agent-read")
async def agent_read_route(audit_id: str) -> dict:
    row = await asyncio.to_thread(db.get_audit, audit_id) if audit_id.isalnum() else None
    if not row or row["status"] not in ("complete", "partial"):
        raise HTTPException(404, detail={"code": "not_found", "message": "Run an audit first."})
    cached = await asyncio.to_thread(db.get_agent_read, audit_id)
    if cached:
        return cached
    ok, msg = await asyncio.to_thread(_llm_available)
    if not ok:
        raise HTTPException(429, detail={"code": "llm_cap", "message": msg})
    products = await asyncio.to_thread(db.get_agent_sample, audit_id)
    if not products:
        raise HTTPException(409, detail={"code": "no_products", "message": "No products available to read."})
    # Collapse concurrent clicks on the same report into one LLM call
    task = _inflight_reads.get(audit_id)
    if task is None:
        task = asyncio.create_task(_do_agent_read(audit_id, row["store_domain"], products))
        _inflight_reads[audit_id] = task
        task.add_done_callback(lambda _: _inflight_reads.pop(audit_id, None))
    return await asyncio.shield(task)
