"""CLI: run questions, evals, schema inspection, MCP server, or API server.

Backwards-compatible usage:
  python -m supply_chain_agent_os.cli "What makes hydrogen trucks ready for SME fleets?"

Subcommands:
  python -m supply_chain_agent_os.cli ask "Late shipments by supplier" [--action write_report]
  python -m supply_chain_agent_os.cli schema
  python -m supply_chain_agent_os.cli eval
"""

from __future__ import annotations

import argparse
import json
import sys

from . import sql_agent
from .mcp_server import ToolBox

DEFAULT_QUESTION = "What makes hydrogen trucks ready for SME fleets, and how many shipments by mode?"


def main(argv: list[str] | None = None) -> None:
    args_list = list(sys.argv[1:] if argv is None else argv)

    # Backwards-compatible direct question invocation
    if not args_list or (args_list[0] not in {"ask", "schema", "eval", "-h", "--help"}):
        question = " ".join(args_list) or DEFAULT_QUESTION
        box = ToolBox()
        print(json.dumps(box.agent.run(question), indent=2, default=str))
        return

    parser = argparse.ArgumentParser(prog="supply-chain-agent", description="Supply Chain Agent OS CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ask = sub.add_parser("ask", help="Run a question through the multi-agent workflow")
    p_ask.add_argument("question", nargs="+", help="Question text")
    p_ask.add_argument("--action", default="", help="Optional external action requiring human approval")

    sub.add_parser("schema", help="Show synthetic database schema and row counts")
    sub.add_parser("eval", help="Run the golden evaluation harness and update docs/eval-results.json")

    parsed = parser.parse_args(args_list)

    if parsed.cmd == "ask":
        box = ToolBox()
        out = box.agent.run(" ".join(parsed.question), requested_action=parsed.action)
        print(json.dumps(out, indent=2, default=str))
    elif parsed.cmd == "schema":
        box = ToolBox()
        print(json.dumps(sql_agent.get_schema(box.db_path), indent=2))
    elif parsed.cmd == "eval":
        from .evals import main as eval_main

        eval_main()


if __name__ == "__main__":
    main()
