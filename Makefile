install:
	pip install -r requirements-dev.txt
test:
	PYTHONPATH=src python -m pytest -q
eval:
	PYTHONPATH=src python -m supply_chain_agent_os.evals
demo:
	PYTHONPATH=src python -m supply_chain_agent_os.cli
serve:
	PYTHONPATH=src uvicorn supply_chain_agent_os.api:app --port 8000
mcp:
	PYTHONPATH=src python -m supply_chain_agent_os.mcp_server
