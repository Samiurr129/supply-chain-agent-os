"""Generate reproducible architecture & eval-results charts from measured docs/eval-results.json."""

from __future__ import annotations

import json
import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt

ROOT = pathlib.Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def generate_eval_chart() -> None:
    data = json.loads((DOCS / "eval-results.json").read_text(encoding="utf-8"))
    summary = data["summary"]
    by_kind = summary["by_kind"]

    label_map = {
        "approval_mcp": "Approval & MCP",
        "guardrail": "Guardrails",
        "multi_agent": "Multi-Agent",
        "optimiser": "Optimiser",
        "refusal": "Refusal",
        "retrieval": "Hybrid RAG",
        "sql": "Text-to-SQL",
    }
    labels = [label_map.get(k, k.replace("_", " ").title()) for k in by_kind]
    passed = [int(v.split("/")[0]) for v in by_kind.values()]
    totals = [int(v.split("/")[1]) for v in by_kind.values()]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 4.8), gridspec_kw={"width_ratios": [1.45, 1.0]})
    fig.patch.set_facecolor("#0f172a")

    for ax in (ax1, ax2):
        ax.set_facecolor("#111827")
        ax.tick_params(colors="#cbd5e1", labelsize=9.5)
        for spine in ax.spines.values():
            spine.set_color("#334155")

    y = range(len(labels))
    ax1.barh(y, totals, color="#1e293b", edgecolor="#334155", height=0.62, label="Total cases")
    ax1.barh(y, passed, color="#34d399", height=0.62, label="Passed")
    ax1.set_yticks(list(y))
    ax1.set_yticklabels(labels, color="#e2e8f0", fontweight="bold")
    ax1.invert_yaxis()
    ax1.set_xlabel("Cases", color="#94a3b8")
    ax1.set_title(
        f"Golden Eval Harness: {summary['passed']}/{summary['total']} Passed ({summary['pass_rate'] * 100:.1f}%)",
        color="#f8fafc",
        fontsize=11.5,
        fontweight="bold",
        pad=10,
    )
    for idx, (p, t) in enumerate(zip(passed, totals, strict=True)):
        ax1.text(t + 0.3, idx, f"{p}/{t}", va="center", color="#e2e8f0", fontsize=9.5, fontweight="bold")
    ax1.set_xlim(0, max(totals) + 3.2)

    # Right subplot: IR metrics + faithfulness + latency summary
    rm = summary["retrieval_metrics"]
    metric_names = ["Recall@3", "MRR@3", "nDCG@3", "Faithfulness"]
    metric_vals = [rm["recall_at_3"], rm["mrr_at_3"], rm["ndcg_at_3"], summary["faithfulness_avg"]]
    colors = ["#38bdf8", "#818cf8", "#a78bfa", "#34d399"]
    bars = ax2.bar(metric_names, metric_vals, color=colors, width=0.55)
    ax2.set_ylim(0, 1.18)
    ax2.set_ylabel("Score (0.0 – 1.0)", color="#94a3b8")
    ax2.set_title(
        f"Quality & Latency (p50={summary['latency_ms']['p50']} ms, p95={summary['latency_ms']['p95']} ms)",
        color="#f8fafc",
        fontsize=10.5,
        fontweight="bold",
        pad=10,
    )
    for bar, val in zip(bars, metric_vals, strict=True):
        ax2.text(
            bar.get_x() + bar.get_width() / 2,
            val + 0.03,
            f"{val:.3f}",
            ha="center",
            color="#f8fafc",
            fontsize=9.5,
            fontweight="bold",
        )

    fig.suptitle(
        "Supply Chain Agent OS v0.2.0 — Measured Local Eval Results ($0.00, Deterministic)",
        color="#38bdf8",
        fontsize=12.5,
        fontweight="bold",
        y=0.98,
    )
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    out = DOCS / "eval-results.png"
    fig.savefig(out, dpi=160, facecolor=fig.get_facecolor())
    plt.close(fig)
    print(f"wrote {out}")


def generate_architecture_diagram() -> None:
    fig, ax = plt.subplots(figsize=(13, 6.6))
    fig.patch.set_facecolor("#0b1120")
    ax.set_facecolor("#0b1120")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 56)
    ax.axis("off")

    def box(x: float, y: float, w: float, h: float, title: str, body: str, border: str, fill: str = "#111827") -> None:
        rect = mpatches.FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0.6,rounding_size=1.4",
            linewidth=1.6, edgecolor=border, facecolor=fill,
        )
        ax.add_patch(rect)
        ax.text(x + w / 2, y + h - 1.8, title, ha="center", va="top", color="#f8fafc", fontsize=9.8, fontweight="bold")
        ax.text(x + w / 2, y + h / 2 - 1.7, body, ha="center", va="center", color="#cbd5e1", fontsize=8.0, linespacing=1.35)

    def arrow(x1: float, y1: float, x2: float, y2: float, color: str = "#64748b") -> None:
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="->", color=color, lw=1.6))

    ax.text(50, 53.6, "Supply Chain Agent OS v0.2.0 — Multi-Agent & Safety Architecture",
            ha="center", va="center", color="#38bdf8", fontsize=14, fontweight="bold")
    ax.text(50, 50.8, "Local Deterministic Default ($0.00) · Optional Pluggable LLM · Synthetic Sample Data",
            ha="center", va="center", color="#94a3b8", fontsize=9.3)

    # Row 1: Entry points -> Guardrails -> Planner
    box(3, 39, 24, 9.5, "Entry Interfaces", "Web Dashboard (/) + SSE\nFastAPI REST + OpenAPI\nMCP Server (Tools/Res/Prompts) & CLI", "#38bdf8")
    box(33, 39, 28, 9.5, "Input Guardrails", "NFKC + Zero-Width + Base64 Screen\nPrompt-Injection Blocking\nUK PII Redaction (Email/NI/Postcode)", "#f87171")
    box(67, 39, 30, 9.5, "Planner & LLM Adapter", "Deterministic Intent Router (Default)\nOptional OpenAI/Ollama Provider\nMax-Steps & Loop Guards", "#a78bfa")

    arrow(27.8, 43.7, 32.2, 43.7, "#38bdf8")
    arrow(61.8, 43.7, 66.2, 43.7, "#f87171")

    # Row 2: Specialist Agents
    box(3, 21.5, 29, 12.5, "Hybrid RAG Researcher", "BM25 + Swappable TF-IDF Vector\nReciprocal-Rank Fusion + Synonyms\nIndirect-Injection Chunk Filter\nExtractive Citations & Refusal", "#34d399")
    box(35.5, 21.5, 29, 12.5, "Safe Text-to-SQL Analyst", "Parameterised SQL Templates\nStrict SELECT/WITH Validator\nSQLite Read-Only (?mode=ro)\nReal Wall-Clock Timeout & Row Cap", "#34d399")
    box(68, 21.5, 29, 12.5, "Supply-Chain Optimisers", "EOQ, Safety Stock & Sensitivity\nPareto ABC Inventory Classification\nNearest-Neighbour + 2-Opt Routing\nMulti-Objective Freight + CO2 Price", "#34d399")

    arrow(82, 38.2, 17.5, 34.8, "#a78bfa")
    arrow(82, 38.2, 50, 34.8, "#a78bfa")
    arrow(82, 38.2, 82.5, 34.8, "#a78bfa")

    # Row 3: Critic -> Persistent Approval Gate -> Observability & Evals
    box(3, 4, 29, 11.5, "Grounding Critic", "Traces Numeric Claims to Evidence\nComputes Faithfulness Score (0-1)\nCalibrated Refusal on Weak Support", "#fbbf24")
    box(35.5, 4, 29, 11.5, "Persistent Approval Gate", "Isolated Audit SQLite DB (audit.db)\nHalts External Actions (TTL + Audit)\nAtomic Single-Use Human Decision", "#fbbf24")
    box(68, 4, 29, 11.5, "Tracing & 64-Case Evals", "Per-Step Latency p50/p95 & Cost\nRecall@3, MRR@3, nDCG@3\nStrict CI Regression Gate (Py 3.11-3.13)", "#38bdf8")

    arrow(17.5, 20.7, 17.5, 16.3, "#34d399")
    arrow(50, 20.7, 25, 16.3, "#34d399")
    arrow(82.5, 20.7, 28, 16.3, "#34d399")
    arrow(32.8, 9.7, 34.7, 9.7, "#fbbf24")
    arrow(65.3, 9.7, 67.2, 9.7, "#fbbf24")

    out = DOCS / "architecture.png"
    fig.savefig(out, dpi=160, facecolor=fig.get_facecolor(), bbox_inches="tight")
    plt.close(fig)
    print(f"wrote {out}")


if __name__ == "__main__":
    generate_eval_chart()
    generate_architecture_diagram()
