from supply_chain_agent_os.audit_store import AuditStore
from supply_chain_agent_os.llm import DeterministicProvider, load_provider_from_env


def test_audit_store_persists_across_reopen(tmp_path):
    db_file = tmp_path / "audit.db"
    store1 = AuditStore(db_file)
    res = {
        "run_id": "abc123",
        "status": "pending_approval",
        "plan": ["researcher", "critic"],
        "answer": "Sample grounded answer.",
        "citations": ["[doc#0] Title"],
        "critic_notes": [],
        "pending_action": "write_report",
        "faithfulness_score": 1.0,
        "trace": {"summary": {"total_latency_ms": 1.2, "cost_usd": 0.0, "provider": "deterministic"}},
    }
    store1.save_run(res, question="What is safety stock?")
    store1.create_pending_approval("abc123", "write_report", res)

    # Reopen from disk to prove persistence across restarts
    store2 = AuditStore(db_file)
    assert store2.get_run("abc123")["status"] == "pending_approval"
    decided = store2.decide_approval("abc123", approved=True, decided_by="samiur", reason="ok")
    assert decided["ok"] and decided["status"] == "done"

    # Replay must fail even on a third reopen
    store3 = AuditStore(db_file)
    replay = store3.decide_approval("abc123", approved=True)
    assert not replay["ok"]
    assert store3.stats()["approvals_by_status"]["approved"] == 1


def test_llm_provider_defaults_to_deterministic(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    provider = load_provider_from_env()
    assert isinstance(provider, DeterministicProvider)
    assert provider.complete("sys", "user") is None

    # OpenAI without key falls back cleanly to deterministic
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    assert isinstance(load_provider_from_env(), DeterministicProvider)

    # Ollama needs no API key
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    ollama = load_provider_from_env()
    assert ollama.name == "openai_compatible"


def test_cli_direct_and_subcommands(capsys):
    import json

    from supply_chain_agent_os.cli import main as cli_main

    cli_main(["schema"])
    out = json.loads(capsys.readouterr().out)
    assert "shipments" in out["tables"]

    cli_main(["ask", "How", "many", "shipments", "by", "mode?"])
    ask_out = json.loads(capsys.readouterr().out)
    assert ask_out["status"] == "done"

    cli_main(["What is safety stock?"])
    direct_out = json.loads(capsys.readouterr().out)
    assert direct_out["status"] == "done"
