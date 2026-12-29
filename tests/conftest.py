import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]/"src"))
import pytest
from supply_chain_agent_os.mcp_server import ToolBox
from supply_chain_agent_os.agents import SupplyChainAgentOS

@pytest.fixture(scope="session")
def box(tmp_path_factory):
    root = pathlib.Path(__file__).resolve().parents[1]
    db = tmp_path_factory.mktemp("db")/"test.db"
    from supply_chain_agent_os.data import build_database
    return ToolBox(sample_dir=root/"data"/"sample", db_path=build_database(db))

@pytest.fixture()
def agent(box):
    return SupplyChainAgentOS(box.retriever, box.db_path)
