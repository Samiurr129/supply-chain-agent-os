"""Tracing: per-step latency, token estimate and cost. Local model cost is $0."""
import time, statistics
from dataclasses import dataclass, field, asdict

@dataclass
class Step:
    agent: str; action: str; latency_ms: float
    tokens_est: int = 0; cost_usd: float = 0.0; detail: str = ""

@dataclass
class Trace:
    steps: list = field(default_factory=list)
    def record(self, agent, action, started, text="", detail=""):
        ms = (time.perf_counter() - started) * 1000
        step = Step(agent, action, round(ms, 3), max(1, len(text)//4), 0.0, detail)
        self.steps.append(step); return step
    def summary(self):
        lat = [s.latency_ms for s in self.steps] or [0.0]
        return {"steps": len(self.steps), "total_latency_ms": round(sum(lat),3),
                "p50_step_ms": round(statistics.median(lat),3),
                "tokens_est": sum(s.tokens_est for s in self.steps),
                "cost_usd": 0.0, "cost_note": "local deterministic agents, no API calls"}
    def to_dict(self):
        return {"steps":[asdict(s) for s in self.steps], "summary": self.summary()}

def percentile(values, q):
    if not values: return 0.0
    s = sorted(values); k = (len(s)-1) * q/100
    lo, hi = int(k), min(int(k)+1, len(s)-1)
    return round(s[lo] + (s[hi]-s[lo])*(k-lo), 3)
