from formsales.main import main


def test_dry_run_runs_without_sending(monkeypatch, tmp_path):
    monkeypatch.delenv("ALLOW_LIVE", raising=False)
    assert main(["run"]) == 0


def test_live_refused_without_conditions(monkeypatch):
    monkeypatch.delenv("ALLOW_LIVE", raising=False)
    assert main(["run", "--mode", "live"]) == 2
