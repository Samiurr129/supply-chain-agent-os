install:
	pip install -r requirements-dev.txt
lint:
	ruff check src tests scripts
test:
	PYTHONPATH=src python -m pytest -q --cov=supply_chain_agent_os
eval:
	PYTHONPATH=src python -m supply_chain_agent_os.evals --strict
charts:
	PYTHONPATH=src python scripts/generate_charts.py
demo:
	PYTHONPATH=src python -m supply_chain_agent_os.cli
serve:
	PYTHONPATH=src uvicorn supply_chain_agent_os.api:app --port 8000
mcp:
	PYTHONPATH=src python -m supply_chain_agent_os.mcp_server
