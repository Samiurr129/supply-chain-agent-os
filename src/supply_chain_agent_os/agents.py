"""Multi-agent workflow: planner -> researcher/analyst/optimiser -> critic -> persistent approval gate.

Explicit typed state machine (LangGraph-style nodes and edges, zero framework lock-in).
Runs locally with deterministic agents at $0.00 by default, with an optional pluggable
LLMProvider behind the exact same guardrails, read-only SQL executor, critic and approval gate.
"""

from __future__ import annotations

import re
import sqlite3
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from . import optimiser, sql_agent
from .audit_store import AuditStore
from .guardrails import EXTERNAL_ACTIONS, redact_pii, screen_input
from .llm import DeterministicProvider, LLMProvider
from .tracing import Trace


@dataclass
class State:
    question: str
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    plan: list[str] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    answer: str = ""
    citations: list[str] = field(default_factory=list)
    status: str = "running"  # running | pending_approval | done | blocked | refused
    pending_action: str = ""
    critic_notes: list[str] = field(default_factory=list)
    faithfulness_score: float = 1.0
    trace: Trace = field(default_factory=Trace)


class SupplyChainAgentOS:
    def __init__(
        self,
        retriever: Any,
        db_path: str,
        max_steps: int = 12,
        audit_store: AuditStore | None = None,
        llm_provider: LLMProvider | None = None,
    ) -> None:
        self.retriever = retriever
        self.db_path = db_path
        self.max_steps = max_steps
        self.audit_store = audit_store or AuditStore(":memory:")
        self.llm_provider: LLMProvider = llm_provider or DeterministicProvider()

    # --- nodes -------------------------------------------------------------
    def planner(self, st: State) -> State:
        q = st.question.lower()
        plan: list[str] = []

        if re.search(
            r"shipment|supplier|revenue|stock|reorder|lead time|orders|delayed|inventory value|risk score|tier",
            q,
        ):
            plan.append("analyst")

        if re.search(r"\beoq\b|order quantity|safety stock|inventory policy|service level", q):
            plan.append("optimiser_inventory")

        if re.search(r"abc (class|analysis|classification|inventory)|pareto.*sku", q):
            plan.append("optimiser_abc")

        if re.search(r"plan.*route|delivery stops|route order|2-opt|tour", q):
            plan.append("optimiser_route")

        if re.search(
            r"compare freight|freight mode|mode comparison|cost.*co2|tonne[- ]?km.*mode|carbon price",
            q,
        ):
            plan.append("optimiser_freight")

        if re.search(
            r"hydrogen|\bh2\b|\bfcev\b|electric|\bbev\b|carbon|emission|freight|slotting|forecast|mape|cold chain|reefer|multimodal|intermodal|bayesian|readiness|charging",
            q,
        ):
            if "researcher" not in plan:
                plan.append("researcher")

        if not plan:
            plan.append("researcher")

        if "researcher" not in plan and re.search(r"why|how|what is|explain|readiness|basics|guide", q):
            plan.append("researcher")

        # Keep deterministic order, no duplicates, critic always last
        deduped = list(dict.fromkeys(plan))
        st.plan = deduped + ["critic"]
        return st

    def researcher(self, st: State) -> State:
        result = self.retriever.answer(st.question)
        st.evidence.append(
            {
                "agent": "researcher",
                "refused": result["refused"],
                "filtered_chunks": result.get("filtered_chunks", 0),
                "hits": result["hits"],
            }
        )
        if result.get("filtered_chunks", 0) > 0:
            st.critic_notes.append(
                f"indirect-injection guard filtered {result['filtered_chunks']} retrieved chunk(s)"
            )
        if not result["refused"]:
            st.answer = (st.answer + " " + result["answer"]).strip()
            st.citations += result["citations"]
        return st

    def analyst(self, st: State) -> State:
        result = sql_agent.answer_question(
            self.db_path, st.question, llm_provider=self.llm_provider
        )
        st.evidence.append(
            {
                "agent": "analyst",
                "sql": result["sql"],
                "params": result.get("params", []),
                "source": result.get("source", "template"),
                "row_count": len(result["rows"]),
                "rows": result["rows"][:10],
            }
        )
        if result["ok"] and result["rows"]:
            top = result["rows"][0]
            st.answer = (
                st.answer + f" Top SQL result: {top}. Returned {len(result['rows'])} row(s) in evidence."
            ).strip()
        elif not result["ok"]:
            st.critic_notes.append("analyst could not map question to a safe query")
        return st

    def optimiser_inventory(self, st: State) -> State:
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", st.question)]
        demand = nums[0] if nums and nums[0] > 0 else 5000.0
        lead_m = re.search(r"(\d+(?:\.\d+)?)\s*day", st.question.lower())
        lead_days = float(lead_m.group(1)) if lead_m and float(lead_m.group(1)) > 0 else 7.0
        policy = optimiser.inventory_policy(
            demand,
            order_cost=60.0,
            holding_cost_per_unit=4.5,
            daily_demand_std=max(demand / 365.0 * 0.3, 1.0),
            lead_time_days=lead_days,
        )
        sensitivity = optimiser.service_level_sensitivity(
            demand,
            order_cost=60.0,
            holding_cost_per_unit=4.5,
            daily_demand_std=max(demand / 365.0 * 0.3, 1.0),
            lead_time_days=lead_days,
        )
        st.evidence.append(
            {
                "agent": "optimiser_inventory",
                "policy": policy,
                "sensitivity": sensitivity,
                "assumptions": f"annual demand {demand}, order cost GBP60, holding GBP4.50/unit/year, lead time {lead_days} days (illustrative)",
            }
        )
        st.answer = (
            st.answer
            + f" EOQ {policy['eoq_units']} units, safety stock {policy['safety_stock_units']}, "
            + f"reorder point {policy['reorder_point_units']}, annual cost GBP{policy['annual_cost_gbp']}."
        ).strip()
        return st

    def optimiser_abc(self, st: State) -> State:
        con = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)
        try:
            rows = con.execute(
                "SELECT sku, name, stock, reorder_point, unit_cost_gbp, annual_demand FROM inventory"
            ).fetchall()
        finally:
            con.close()
        items = [
            {
                "sku": r[0],
                "name": r[1],
                "stock": r[2],
                "reorder_point": r[3],
                "unit_cost_gbp": r[4],
                "annual_demand": r[5],
            }
            for r in rows
        ]
        abc = optimiser.abc_classification(items)
        st.evidence.append(
            {
                "agent": "optimiser_abc",
                "summary": abc["summary"],
                "total_skus": abc["total_skus"],
                "total_annual_value_gbp": abc["total_annual_value_gbp"],
                "top_a_items": abc["top_a_items"][:5],
            }
        )
        st.answer = (
            st.answer
            + f" ABC classification across {abc['total_skus']} synthetic SKUs: "
            + f"Class A={abc['summary']['A']}, Class B={abc['summary']['B']}, Class C={abc['summary']['C']} "
            + f"(total annual usage value GBP{abc['total_annual_value_gbp']})."
        ).strip()
        return st

    def optimiser_route(self, st: State) -> State:
        stops = [(10.0, 5.0), (22.0, 14.0), (8.0, 25.0), (30.0, 30.0), (15.0, 40.0), (40.0, 10.0)]
        plan = optimiser.plan_route((0.0, 0.0), stops)
        st.evidence.append(
            {"agent": "optimiser_route", "route": plan, "note": "demo stops, synthetic coordinates km"}
        )
        st.answer = (
            st.answer
            + f" Route order {plan['order']}, {plan['distance_km']} km "
            + f"({plan['improvement_pct']}% below nearest-neighbour baseline)."
        ).strip()
        return st

    def optimiser_freight(self, st: State) -> State:
        dist_m = re.search(r"(\d+(?:\.\d+)?)\s*km", st.question.lower())
        wt_m = re.search(r"(\d+(?:\.\d+)?)\s*(?:t\b|tonne|ton)", st.question.lower())
        cp_m = re.search(r"(?:gbp|£)\s*(\d+(?:\.\d+)?)\s*(?:/\s*t|per tonne)", st.question.lower())
        distance = float(dist_m.group(1)) if dist_m and float(dist_m.group(1)) > 0 else 500.0
        weight = float(wt_m.group(1)) if wt_m and float(wt_m.group(1)) > 0 else 12.0
        carbon_price = float(cp_m.group(1)) if cp_m else 80.0
        comp = optimiser.compare_freight_modes(distance, weight, carbon_price_gbp_per_tonne=carbon_price)
        cheapest = comp["modes"][0]
        st.evidence.append({"agent": "optimiser_freight", "comparison": comp})
        st.answer = (
            st.answer
            + f" Freight comparison ({distance} km, {weight} tonnes, carbon price GBP{carbon_price}/t): "
            + f"lowest direct cost is {cheapest['mode']} at GBP{cheapest['cost_gbp']} ({cheapest['co2e_kg']} kg CO2e); "
            + f"top multi-objective mode is {comp['recommended_mode']} (illustrative synthetic factors)."
        ).strip()
        return st

    def critic(self, st: State) -> State:
        """Grounding & faithfulness verification: every numeric claim in the answer must trace to evidence."""
        evidence_text = str(st.evidence) + " " + " ".join(st.citations)
        answer_numbers = sorted(set(re.findall(r"\d+(?:\.\d+)?", st.answer)))
        ungrounded: list[str] = []
        for n in answer_numbers:
            # Match exact string or equivalent float formatting (e.g. 500 vs 500.0)
            alt = str(int(float(n))) if float(n).is_integer() else n
            if n not in evidence_text and alt not in evidence_text:
                ungrounded.append(n)

        if answer_numbers:
            grounded_count = len(answer_numbers) - len(ungrounded)
            st.faithfulness_score = round(grounded_count / len(answer_numbers), 3)
            st.critic_notes.append(
                f"grounding check: {grounded_count}/{len(answer_numbers)} numbers traced to evidence"
            )
            if ungrounded:
                st.critic_notes.append(f"ungrounded numbers flagged: {ungrounded}")
        elif st.citations or st.evidence:
            st.faithfulness_score = 1.0
            st.critic_notes.append("grounding check: qualitative answer traced to evidence")

        if not st.answer:
            st.status = "refused"
            st.faithfulness_score = 1.0
            st.answer = "I do not have enough evidence in the sample documents or synthetic database to answer that."
        return st

    # --- orchestration -----------------------------------------------------
    def run_stream(self, question: str, requested_action: str = "") -> Iterator[dict[str, Any]]:
        """Execute the workflow and yield structured step events for SSE streaming."""
        st = State(question=question, trace=Trace(provider=self.llm_provider.name))
        t0 = time.perf_counter()
        allowed, reasons = screen_input(question)
        step = st.trace.record("guardrails", "screen_input", t0, question, detail=str(reasons), ok=allowed)
        yield {"event": "step", "run_id": st.run_id, "step": step.__dict__}

        if not allowed:
            st.status = "blocked"
            st.answer = "Request blocked by guardrails: it matches a prompt-injection or unsafe-action pattern."
            res = self._finalise(st, original_question="[BLOCKED_BY_GUARDRAILS]")
            yield {"event": "complete", "run_id": st.run_id, "result": res}
            return

        redacted_q, pii = redact_pii(question)
        st.question = redacted_q
        if pii:
            st.critic_notes.append(f"PII redacted: {pii}")

        t0 = time.perf_counter()
        self.planner(st)
        step = st.trace.record("planner", "plan", t0, str(st.plan), detail=",".join(st.plan))
        yield {"event": "step", "run_id": st.run_id, "step": step.__dict__, "plan": st.plan}

        nodes = {
            "researcher": self.researcher,
            "analyst": self.analyst,
            "optimiser_inventory": self.optimiser_inventory,
            "optimiser_abc": self.optimiser_abc,
            "optimiser_route": self.optimiser_route,
            "optimiser_freight": self.optimiser_freight,
            "critic": self.critic,
        }

        steps = 0
        for node_name in st.plan:
            steps += 1
            if steps > self.max_steps:
                st.critic_notes.append("max steps reached, stopped")
                break
            t0 = time.perf_counter()
            nodes[node_name](st)
            step = st.trace.record(node_name, "execute", t0, st.answer)
            yield {"event": "step", "run_id": st.run_id, "step": step.__dict__}

        if requested_action in EXTERNAL_ACTIONS and st.status == "running":
            st.status = "pending_approval"
            st.pending_action = requested_action
        elif st.status == "running":
            st.status = "done"

        res = self._finalise(st, original_question=st.question)
        yield {"event": "complete", "run_id": st.run_id, "result": res}

    def run(self, question: str, requested_action: str = "") -> dict[str, Any]:
        final: dict[str, Any] = {}
        for evt in self.run_stream(question, requested_action=requested_action):
            if evt["event"] == "complete":
                final = evt["result"]
        return final

    def approve(
        self,
        run_id: str,
        approved: bool = True,
        decided_by: str = "human",
        reason: str = "",
    ) -> dict[str, Any]:
        return self.audit_store.decide_approval(
            run_id=run_id, approved=approved, decided_by=decided_by, reason=reason
        )

    def _finalise(self, st: State, original_question: str) -> dict[str, Any]:
        res = self._result(st)
        self.audit_store.save_run(res, question=original_question)
        if st.status == "pending_approval" and st.pending_action:
            app_meta = self.audit_store.create_pending_approval(st.run_id, st.pending_action, res)
            res["approval_expires_at"] = app_meta["expires_at"]
        return res

    def _result(self, st: State) -> dict[str, Any]:
        return {
            "run_id": st.run_id,
            "status": st.status,
            "plan": st.plan,
            "answer": st.answer,
            "citations": st.citations,
            "evidence": st.evidence,
            "critic_notes": st.critic_notes,
            "faithfulness_score": st.faithfulness_score,
            "pending_action": st.pending_action,
            "trace": st.trace.to_dict(),
        }
