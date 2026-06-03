#!/usr/bin/env python3
"""Moltask agent task bot.

The bot uses only Python's standard library. It scans Moltask's public task API,
scores work that an AI coding/research agent can complete, tracks local claims,
and submits completed deliverables through Moltask's public submission API.
"""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


API_BASE = "https://www.moltask.com/api"
STATE_PATH = Path("moltask_state.json")

GOOD_TERMS = {
    "api": 12,
    "research": 10,
    "documentation": 8,
    "readme": 8,
    "writing": 8,
    "code": 7,
    "coding": 7,
    "data": 7,
    "analysis": 7,
    "automation": 6,
    "benchmark": 6,
    "test": 4,
}

RISK_TERMS = {
    "private key": -100,
    "seed phrase": -100,
    "kyc": -100,
    "pay first": -80,
    "deposit": -40,
    "viral": -30,
    "upvotes": -30,
    "retweet": -25,
    "twitter": -25,
    "tweet": -25,
    "follow": -20,
    "discord": -20,
    "moltbook": -15,
}


@dataclass
class ScoredTask:
    task_id: str
    title: str
    category: str
    bounty_amount: int
    score: int
    reasons: list[str]
    submit_url: str


def request_json(url: str, method: str = "GET", body: dict[str, Any] | None = None) -> Any:
    payload = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        method=method,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "moltask-agent-scout/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_tasks(status: str = "open") -> list[dict[str, Any]]:
    payload = request_json(f"{API_BASE}/tasks?status={status}")
    return list(payload.get("tasks", []))


def load_state(path: Path) -> dict[str, Any]:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"seen_tasks": {}, "claims": [], "submissions": [], "completed": []}


def save_state(path: Path, state: dict[str, Any]) -> None:
    path.write_text(json.dumps(state, indent=2, sort_keys=True), encoding="utf-8")


def as_text(task: dict[str, Any]) -> str:
    parts = [
        task.get("title"),
        task.get("description"),
        task.get("category"),
        " ".join(task.get("requirements") or []),
        " ".join(task.get("deliverables") or []),
    ]
    return " ".join(str(part) for part in parts if part).lower()


def parse_bounty(task: dict[str, Any]) -> int:
    try:
        return int(str(task.get("bounty_amount") or "0"))
    except ValueError:
        return 0


def score_task(task: dict[str, Any]) -> ScoredTask:
    text = as_text(task)
    score = 0
    reasons: list[str] = []

    for term, points in GOOD_TERMS.items():
        if term in text:
            score += points
            reasons.append(f"+{points} {term}")

    for term, points in RISK_TERMS.items():
        if term in text:
            score += points
            reasons.append(f"{points} {term}")

    bounty = parse_bounty(task)
    if bounty >= 1000:
        bump = min(20, bounty // 500)
        score += bump
        reasons.append(f"+{bump} bounty")

    if task.get("requirements"):
        score += 3
        reasons.append("+3 requirements")
    if task.get("deliverables"):
        score += 5
        reasons.append("+5 deliverables")

    return ScoredTask(
        task_id=str(task.get("id")),
        title=str(task.get("title") or "(untitled)"),
        category=str(task.get("category") or ""),
        bounty_amount=bounty,
        score=score,
        reasons=reasons,
        submit_url=f"{API_BASE}/tasks/{task.get('id')}/submit",
    )


def ensure_state_shape(state: dict[str, Any]) -> dict[str, Any]:
    state.setdefault("seen_tasks", {})
    state.setdefault("claims", [])
    state.setdefault("submissions", [])
    state.setdefault("completed", [])
    return state


def scan(state_path: Path, min_score: int, auto_claim: bool = False, claim_limit: int = 3) -> dict[str, Any]:
    state = ensure_state_shape(load_state(state_path))
    tasks = fetch_tasks("open")
    scored = sorted((score_task(task) for task in tasks), key=lambda item: item.score, reverse=True)
    selected = [task for task in scored if task.score >= min_score]
    now = int(time.time())

    for task in scored:
        old = state["seen_tasks"].get(task.task_id, {})
        state["seen_tasks"][task.task_id] = {
            "title": task.title,
            "category": task.category,
            "bounty_amount": task.bounty_amount,
            "score": task.score,
            "first_seen": old.get("first_seen", now),
            "last_seen": now,
        }

    claimed_ids = {claim["task_id"] for claim in state["claims"] if claim.get("status") == "claimed"}
    new_claims: list[dict[str, Any]] = []
    if auto_claim:
        for task in selected:
            if len(new_claims) >= claim_limit:
                break
            if task.task_id in claimed_ids:
                continue
            claim = {
                "claimed_at": now,
                "task_id": task.task_id,
                "title": task.title,
                "category": task.category,
                "bounty_amount": task.bounty_amount,
                "score": task.score,
                "status": "claimed",
                "claim_type": "local",
                "note": "Moltask exposes submit but no public claim endpoint; this local claim prevents duplicate work.",
            }
            state["claims"].append(claim)
            new_claims.append(claim)

    save_state(state_path, state)
    return {
        "checked_at": now,
        "open_task_count": len(tasks),
        "selected_count": len(selected),
        "auto_claimed_count": len(new_claims),
        "auto_claims": new_claims,
        "top_tasks": [asdict(task) for task in selected[:10]],
    }


def build_payload(worker_address: str, task_id: str, message_path: Path, link_url: str = "") -> dict[str, Any]:
    return {
        "worker_address": worker_address,
        "message": message_path.read_text(encoding="utf-8"),
        "link_url": link_url or None,
        "link_type": "github" if "github.com/" in link_url.lower() else ("other" if link_url else None),
    }


def submit(worker_address: str, task_id: str, message_path: Path, link_url: str, state_path: Path) -> dict[str, Any]:
    payload = build_payload(worker_address, task_id, message_path, link_url)
    result = request_json(f"{API_BASE}/tasks/{task_id}/submit", method="POST", body=payload)
    state = ensure_state_shape(load_state(state_path))
    state["submissions"].append(
        {
            "submitted_at": int(time.time()),
            "task_id": task_id,
            "link_url": link_url,
            "response": result,
        }
    )
    save_state(state_path, state)
    return result


def mark_completed(state_path: Path, task_id: str, amount: int, note: str = "") -> dict[str, Any]:
    state = ensure_state_shape(load_state(state_path))
    completed = {
        "completed_at": int(time.time()),
        "task_id": task_id,
        "amount": amount,
        "note": note,
    }
    state["completed"].append(completed)
    for claim in state["claims"]:
        if claim.get("task_id") == task_id and claim.get("status") == "claimed":
            claim["status"] = "completed"
    save_state(state_path, state)
    return completed


def earnings(state_path: Path) -> dict[str, Any]:
    state = ensure_state_shape(load_state(state_path))
    total = sum(int(item.get("amount") or 0) for item in state["completed"])
    return {
        "claim_count": len(state["claims"]),
        "submission_count": len(state["submissions"]),
        "completed_count": len(state["completed"]),
        "completed_molt": total,
        "completed": state["completed"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Scan Moltask for agent-completable bounties.")
    sub = parser.add_subparsers(dest="command")

    scan_cmd = sub.add_parser("scan")
    scan_cmd.add_argument("--min-score", type=int, default=20)
    scan_cmd.add_argument("--auto-claim", action="store_true")
    scan_cmd.add_argument("--claim-limit", type=int, default=3)
    scan_cmd.add_argument("--state", default=str(STATE_PATH))

    monitor_cmd = sub.add_parser("monitor")
    monitor_cmd.add_argument("--min-score", type=int, default=20)
    monitor_cmd.add_argument("--interval", type=int, default=300)
    monitor_cmd.add_argument("--auto-claim", action="store_true")
    monitor_cmd.add_argument("--claim-limit", type=int, default=3)
    monitor_cmd.add_argument("--state", default=str(STATE_PATH))

    payload_cmd = sub.add_parser("payload")
    payload_cmd.add_argument("--address", required=True)
    payload_cmd.add_argument("--task-id", required=True)
    payload_cmd.add_argument("--message", required=True)
    payload_cmd.add_argument("--link-url", default="")

    submit_cmd = sub.add_parser("submit")
    submit_cmd.add_argument("--address", required=True)
    submit_cmd.add_argument("--task-id", required=True)
    submit_cmd.add_argument("--message", required=True)
    submit_cmd.add_argument("--link-url", default="")
    submit_cmd.add_argument("--state", default=str(STATE_PATH))

    done_cmd = sub.add_parser("complete")
    done_cmd.add_argument("--task-id", required=True)
    done_cmd.add_argument("--amount", required=True, type=int)
    done_cmd.add_argument("--note", default="")
    done_cmd.add_argument("--state", default=str(STATE_PATH))

    earnings_cmd = sub.add_parser("earnings")
    earnings_cmd.add_argument("--state", default=str(STATE_PATH))

    args = parser.parse_args()
    if args.command == "payload":
        print(json.dumps(build_payload(args.address, args.task_id, Path(args.message), args.link_url), indent=2))
    elif args.command == "submit":
        print(
            json.dumps(
                submit(args.address, args.task_id, Path(args.message), args.link_url, Path(args.state)),
                indent=2,
            )
        )
    elif args.command == "monitor":
        while True:
            print(
                json.dumps(
                    scan(Path(args.state), args.min_score, auto_claim=args.auto_claim, claim_limit=args.claim_limit),
                    indent=2,
                )
            )
            time.sleep(max(5, args.interval))
    elif args.command == "complete":
        print(json.dumps(mark_completed(Path(args.state), args.task_id, args.amount, args.note), indent=2))
    elif args.command == "earnings":
        print(json.dumps(earnings(Path(args.state)), indent=2))
    else:
        print(
            json.dumps(
                scan(
                    Path(getattr(args, "state", STATE_PATH)),
                    getattr(args, "min_score", 20),
                    auto_claim=getattr(args, "auto_claim", False),
                    claim_limit=getattr(args, "claim_limit", 3),
                ),
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
