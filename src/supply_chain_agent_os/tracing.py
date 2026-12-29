"""Tracing: per-step latency, token estimate, provider metadata and cost reporting."""

from __future__ import annotations

import statistics
import time
from dataclasses import asdict, dataclass, field


@dataclass
class Step:
    agent: str
    action: str
    latency_ms: float
    tokens_est: int = 0
    cost_usd: float = 0.0
    provider: str = "deterministic"
    detail: str = ""
    ok: bool = True


@dataclass
class Trace:
    provider: str = "deterministic"
    steps: list[Step] = field(default_factory=list)

    def record(
        self,
        agent: str,
        action: str,
        started: float,
        text: str = "",
        detail: str = "",
        cost_usd: float = 0.0,
        ok: bool = True,
        provider: str | None = None,
    ) -> Step:
        ms = (time.perf_counter() - started) * 1000.0
        step = Step(
            agent=agent,
            action=action,
            latency_ms=round(ms, 3),
            tokens_est=max(1, len(text) // 4),
            cost_usd=round(cost_usd, 6),
            provider=provider or self.provider,
            detail=detail,
            ok=ok,
        )
        self.steps.append(step)
        return step

    def summary(self) -> dict:
        lat = [s.latency_ms for s in self.steps] or [0.0]
        total_cost = round(sum(s.cost_usd for s in self.steps), 6)
        cost_note = (
            "local deterministic agents, no API calls"
            if self.provider == "deterministic" and total_cost == 0.0
            else f"provider={self.provider}"
        )
        return {
            "steps": len(self.steps),
            "total_latency_ms": round(sum(lat), 3),
            "p50_step_ms": round(statistics.median(lat), 3),
            "p95_step_ms": percentile(lat, 95),
            "tokens_est": sum(s.tokens_est for s in self.steps),
            "cost_usd": total_cost,
            "provider": self.provider,
            "cost_note": cost_note,
        }

    def to_dict(self) -> dict:
        return {"steps": [asdict(s) for s in self.steps], "summary": self.summary()}


def percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * q / 100.0
    lo = int(k)
    hi = min(lo + 1, len(s) - 1)
    return round(s[lo] + (s[hi] - s[lo]) * (k - lo), 3)
