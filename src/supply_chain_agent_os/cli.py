"""CLI demo: python -m supply_chain_agent_os.cli "your question" """
import json, sys
from .mcp_server import ToolBox
from .agents import SupplyChainAgentOS

def main(argv=None):
    argv = argv or sys.argv[1:]
    question = " ".join(argv) or "What makes hydrogen trucks ready for SME fleets, and how many shipments by mode?"
    box = ToolBox(); agent = SupplyChainAgentOS(box.retriever, box.db_path)
    print(json.dumps(agent.run(question), indent=2, default=str))

if __name__ == "__main__":
    main()
