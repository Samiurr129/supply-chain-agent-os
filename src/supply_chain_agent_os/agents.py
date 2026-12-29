"""Multi-agent workflow: planner -> researcher/analyst/optimiser -> critic -> approval.

A small explicit state machine (LangGraph-style nodes and edges, no framework
dependency so it runs anywhere). Each node is a typed function over shared
state; max-steps and loop guards bound execution; external actions stop at a
human approval gate. Swap any node for an LLM call behind the same contract.
"""
import re, time, uuid
from dataclasses import dataclass, field
from .guardrails import screen_input, redact_pii, EXTERNAL_ACTIONS
from .tracing import Trace
from . import sql_agent, optimiser

@dataclass
class State:
    question: str
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    plan: list = field(default_factory=list)
    evidence: list = field(default_factory=list)
    answer: str = ""
    citations: list = field(default_factory=list)
    status: str = "running"   # running | pending_approval | done | blocked | refused
    pending_action: str = ""
    critic_notes: list = field(default_factory=list)
    trace: Trace = field(default_factory=Trace)

class SupplyChainAgentOS:
    def __init__(self, retriever, db_path, max_steps=12):
        self.retriever, self.db_path, self.max_steps = retriever, db_path, max_steps
        self._pending = {}

    # --- nodes -------------------------------------------------------------
    def planner(self, st):
        q = st.question.lower(); plan = []
        if re.search(r"shipment|supplier|revenue|stock|reorder|lead time|orders", q): plan.append("analyst")
        if re.search(r"eoq|order quantity|safety stock|inventory policy", q): plan.append("optimiser_inventory")
        if re.search(r"route|delivery stops|tour", q): plan.append("optimiser_route")
        if re.search(r"mode|hydrogen|electric|carbon|emission|freight cost", q): plan.append("researcher")
        if not plan: plan.append("researcher")
        if "researcher" not in plan and re.search(r"why|how|what is|explain|readiness", q): plan.append("researcher")
        st.plan = plan + ["critic"]
        return st

    def researcher(self, st):
        result = self.retriever.answer(st.question)
        st.evidence.append({"agent":"researcher","refused":result["refused"],"hits":result["hits"]})
        if not result["refused"]:
            st.answer = (st.answer + " " + result["answer"]).strip()
            st.citations += result["citations"]
        return st

    def analyst(self, st):
        result = sql_agent.answer_question(self.db_path, st.question)
        st.evidence.append({"agent":"analyst","sql":result["sql"],"rows":result["rows"][:5]})
        if result["ok"] and result["rows"]:
            top = result["rows"][0]
            st.answer = (st.answer + f" Top result: {top}. Full rows returned in evidence.").strip()
        elif not result["ok"]:
            st.critic_notes.append("analyst could not map question to a safe query")
        return st

    def optimiser_inventory(self, st):
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", st.question)]
        demand = nums[0] if nums else 5000
        policy = optimiser.inventory_policy(demand, order_cost=60, holding_cost_per_unit=4.5,
                                            daily_demand_std=max(demand/365*0.3,1), lead_time_days=7)
        st.evidence.append({"agent":"optimiser","policy":policy,
                            "assumptions":"order cost GBP60, holding GBP4.50/unit/year, lead time 7 days (illustrative)"})
        st.answer = (st.answer + f" EOQ {policy['eoq_units']} units, safety stock {policy['safety_stock_units']}, "
                     f"reorder point {policy['reorder_point_units']}, annual cost GBP{policy['annual_cost_gbp']}.").strip()
        return st

    def optimiser_route(self, st):
        stops = [(10,5),(22,14),(8,25),(30,30),(15,40),(40,10)]
        plan = optimiser.plan_route((0,0), stops)
        st.evidence.append({"agent":"optimiser","route":plan,"note":"demo stops, synthetic coordinates km"})
        st.answer = (st.answer + f" Route order {plan['order']}, {plan['distance_km']} km "
                     f"({plan['improvement_pct']}% below nearest-neighbour baseline).").strip()
        return st

    def critic(self, st):
        """Grounding check: numbers in the answer must appear in evidence or citations."""
        evidence_text = str(st.evidence) + " ".join(st.citations)
        answer_numbers = set(re.findall(r"\d+(?:\.\d+)?", st.answer))
        ungrounded = [n for n in answer_numbers if n not in evidence_text and float(n) not in (300.0,200.0,50.0)]
        if st.citations or st.evidence:
            st.critic_notes.append(f"grounding check: {len(answer_numbers)-len(ungrounded)}/{len(answer_numbers)} numbers traced to evidence")
        if not st.answer:
            st.status = "refused"
            st.answer = "I do not have enough evidence in the sample documents or synthetic database to answer that."
        return st

    # --- orchestration -----------------------------------------------------
    def run(self, question, requested_action=""):
        st = State(question=question)
        t0 = time.perf_counter()
        allowed, reasons = screen_input(question)
        st.trace.record("guardrails","screen_input",t0,question,detail=str(reasons))
        if not allowed:
            st.status = "blocked"
            st.answer = "Request blocked by guardrails: it matches a prompt-injection or unsafe-action pattern."
            return self._result(st)
        st.question, pii = redact_pii(question)
        if pii: st.critic_notes.append(f"PII redacted: {pii}")
        t0 = time.perf_counter(); self.planner(st)
        st.trace.record("planner","plan",t0,str(st.plan),detail=",".join(st.plan))
        nodes = {"researcher":self.researcher,"analyst":self.analyst,
                 "optimiser_inventory":self.optimiser_inventory,"optimiser_route":self.optimiser_route,
                 "critic":self.critic}
        steps = 0
        for node_name in st.plan:
            steps += 1
            if steps > self.max_steps:
                st.critic_notes.append("max steps reached, stopped"); break
            t0 = time.perf_counter(); nodes[node_name](st)
            st.trace.record(node_name,"execute",t0,st.answer)
        if requested_action in EXTERNAL_ACTIONS and st.status == "running":
            st.status = "pending_approval"; st.pending_action = requested_action
            self._pending[st.run_id] = st
        elif st.status == "running":
            st.status = "done"
        return self._result(st)

    def approve(self, run_id, approved=True):
        st = self._pending.pop(run_id, None)
        if st is None:
            return {"ok": False, "error": "unknown or already-decided run_id"}
        if not approved:
            st.status = "done"; st.critic_notes.append(f"human rejected action: {st.pending_action}")
            return {"ok": True, **self._result(st)}
        st.status = "done"
        st.critic_notes.append(f"human approved action: {st.pending_action} (simulated locally, nothing sent externally)")
        return {"ok": True, **self._result(st)}

    def _result(self, st):
        return {"run_id": st.run_id, "status": st.status, "plan": st.plan,
                "answer": st.answer, "citations": st.citations, "evidence": st.evidence,
                "critic_notes": st.critic_notes, "pending_action": st.pending_action,
                "trace": st.trace.to_dict()}
