"""POST /api/chat  {"prompt": "...", "user": "alice"}

Every call is priced before it is sent (llm-prices), refused if it would break a cap, and
booked at its real cost afterwards.

Caps:
  * DAILY_CAP_USD: a per-instance daily cap kept in memory. Fine for one process; each
    serverless instance or replica keeps its own count.
  * TENSORUST_BUDGET_API_KEY set: one shared ledger for every instance, user and team
    (llm-budget Pro). The call leases its estimate first and settles the real cost after.
"""
from __future__ import annotations

import json
import math
import os
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler

import llm_prices

BUDGET_URL = os.environ.get("TENSORUST_BUDGET_URL", "https://budget.tensorust.com")
UPGRADE = "https://budget.tensorust.com/?channel=template-llm-app&utm_source=template-llm-app"

_local = {"day": "", "spent": 0.0}


def config() -> dict:
    return {
        "provider": os.environ.get("PROVIDER", "openai"),
        "model": os.environ.get("MODEL", "gpt-4o-mini"),
        "base_url": os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
        "max_output_tokens": int(os.environ.get("MAX_OUTPUT_TOKENS", "512")),
        "daily_cap_usd": float(os.environ.get("DAILY_CAP_USD", "5")),
        "llm_key": os.environ.get("OPENAI_API_KEY", ""),
        "budget_key": os.environ.get("TENSORUST_BUDGET_API_KEY", ""),
    }


def price_for(cfg: dict):
    p = llm_prices.lookup_provider(cfg["provider"], cfg["model"])
    if p is None:
        raise LookupError(f"no published price for {cfg['provider']}/{cfg['model']}; refusing to run unpriced")
    return p


def estimate_tokens(text: str) -> int:
    # About 4 characters per token for English text; the real count is booked after the call.
    return max(1, math.ceil(len(text) / 4)) + 8


def estimate_usd(price, prompt: str, max_output_tokens: int) -> float:
    return float(price.cost(estimate_tokens(prompt), max_output_tokens))


def local_admit(cost: float, cap: float, today: str | None = None) -> bool:
    today = today or time.strftime("%Y-%m-%d", time.gmtime())
    if _local["day"] != today:
        _local.update(day=today, spent=0.0)
    return _local["spent"] + cost <= cap


def local_book(cost: float) -> None:
    _local["spent"] += cost


def _post(url: str, body: dict, headers: dict, timeout: float = 60) -> tuple[int, dict]:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}


def handle(body: dict, cfg: dict | None = None) -> tuple[int, dict]:
    cfg = cfg or config()
    prompt = str(body.get("prompt", "")).strip()
    user = str(body.get("user", "anonymous"))[:64] or "anonymous"
    if not prompt:
        return 400, {"error": "send {\"prompt\": \"...\"}"}
    try:
        price = price_for(cfg)
    except LookupError as e:
        return 400, {"error": str(e)}
    est = estimate_usd(price, prompt, cfg["max_output_tokens"])
    meta = {"model": cfg["model"], "provider": cfg["provider"], "estimate_usd": round(est, 6),
            "price_per_1m": {"input": price.input, "output": price.output},
            "price_checked": price.checked, "price_source": price.source_url}

    lease = None
    if cfg["budget_key"]:
        auth = {"Authorization": f"Bearer {cfg['budget_key']}"}
        status, granted = _post(f"{BUDGET_URL}/api/budget/lease", {"scope": f"users/{user}", "usd": est, "min_usd": est, "ttl_seconds": 300}, auth)
        if status == 402:
            return 402, {**meta, "error": "budget reached", "binding_scope": granted.get("binding_scope")}
        if status != 200:
            return 502, {**meta, "error": f"budget service answered {status}"}
        lease = granted.get("lease")
        meta["cap"] = "shared (llm-budget Pro)"
    else:
        if not local_admit(est, cfg["daily_cap_usd"]):
            return 402, {**meta, "error": f"daily cap ${cfg['daily_cap_usd']} reached on this instance",
                         "shared_caps": UPGRADE}
        meta["cap"] = f"${cfg['daily_cap_usd']}/day, this instance only"
        meta["shared_caps"] = UPGRADE

    if not cfg["llm_key"]:
        if lease:
            _post(f"{BUDGET_URL}/api/budget/settle", {"lease": lease, "spent_usd": 0, "calls": 0, "model": cfg["model"]},
                  {"Authorization": f"Bearer {cfg['budget_key']}"})
        return 200, {**meta, "dry_run": True, "note": "Set OPENAI_API_KEY to send the call. This is what it would cost at most."}

    status, out = _post(f"{cfg['base_url']}/chat/completions",
                        {"model": cfg["model"], "messages": [{"role": "user", "content": prompt}], "max_tokens": cfg["max_output_tokens"]},
                        {"Authorization": f"Bearer {cfg['llm_key']}"}, timeout=120)
    usage = out.get("usage") or {}
    cost = float(price.cost(usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0))) if status == 200 else 0.0
    if lease:
        _post(f"{BUDGET_URL}/api/budget/settle", {"lease": lease, "spent_usd": cost, "calls": 1, "model": cfg["model"], "tags": {"user": user}},
              {"Authorization": f"Bearer {cfg['budget_key']}"})
    else:
        local_book(cost)
    if status != 200:
        return 502, {**meta, "error": f"provider answered {status}", "detail": out.get("error")}
    text = (out.get("choices") or [{}])[0].get("message", {}).get("content", "")
    return 200, {**meta, "answer": text, "usage": usage, "cost_usd": round(cost, 6)}


class handler(BaseHTTPRequestHandler):
    def _send(self, status: int, payload: dict) -> None:
        data = json.dumps(payload, indent=1).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        if not self.path.startswith("/api/"):
            page = (os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "index.html"))
            data = open(page, "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        cfg = config()
        self._send(200, {"model": cfg["model"], "provider": cfg["provider"], "llm_key_set": bool(cfg["llm_key"]),
                         "shared_budget": bool(cfg["budget_key"]), "daily_cap_usd": cfg["daily_cap_usd"]})

    def do_POST(self) -> None:
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except ValueError:
            return self._send(400, {"error": "body must be JSON"})
        status, payload = handle(body)
        self._send(status, payload)
