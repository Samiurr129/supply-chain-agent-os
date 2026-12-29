import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

import pytest

from supply_chain_agent_os.agents import SupplyChainAgentOS
from supply_chain_agent_os.audit_store import AuditStore
from supply_chain_agent_os.data import build_database
from supply_chain_agent_os.mcp_server import ToolBox


@pytest.fixture(scope="session")
def box(tmp_path_factory):
    root = pathlib.Path(__file__).resolve().parents[1]
    db = tmp_path_factory.mktemp("db") / "test.db"
    audit_db = tmp_path_factory.mktemp("audit") / "audit.db"
    return ToolBox(
        sample_dir=root / "data" / "sample",
        db_path=build_database(db),
        audit_db_path=audit_db,
    )


@pytest.fixture()
def agent(box, tmp_path):
    return SupplyChainAgentOS(
        box.retriever,
        box.db_path,
        audit_store=AuditStore(tmp_path / "run_audit.db"),
    )
