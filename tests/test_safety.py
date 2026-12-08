import random
from datetime import date, datetime, timedelta

import pytest

from formsales.config import JST, ROOT, Sender, dummy_sender, effective_daily_limit, live_blockers, load_config
from formsales.guardrails import ErrorRateMonitor, StopRun, detect_captcha, find_refusal, is_optout_reply
from formsales.logstore import merge_rows
from formsales.scheduler import Pacer
from formsales.state import State

CFG = load_config(ROOT / "config" / "config.json")


def test_daily_limit_ramp():
    cfg = CFG.model_copy(deep=True)
    cfg.daily_limit.current = 100
    d0 = date(2026, 1, 1)
    assert effective_daily_limit(cfg, d0, date(2026, 1, 3)) == 50
    assert effective_daily_limit(cfg, d0, date(2026, 1, 8)) == 100
    cfg.daily_limit.current = 500
    assert effective_daily_limit(cfg, d0, date(2026, 2, 1)) == 100


def test_pacer_random_delay_and_domain_interval():
    p = Pacer(300, 60, 180, random.Random(1))
    now = datetime(2026, 1, 1, 9, tzinfo=JST)
    plans = p.plan([f"d{i}.jp" for i in range(5)], now, {}, 3)
    assert plans[3] is None and plans[4] is None
    ts = [now] + plans[:3]
    for a, b in zip(ts, ts[1:]):
        assert 60 <= (b - a).total_seconds() <= 180
    last = {"a.jp": now - timedelta(seconds=100)}
    assert p.delay("a.jp", now, last) >= 200


def test_refusal_captcha_optout():
    assert find_refusal("営業 お断り です", CFG.guardrails.skip_if_page_contains)
    assert find_refusal("通常のページ", CFG.guardrails.skip_if_page_contains) is None
    assert detect_captcha('<div class="g-recaptcha"></div>')
    assert is_optout_reply("配信停止依頼") and not is_optout_reply("返信あり")


def test_error_rate_stop():
    m = ErrorRateMonitor(0.10, 10)
    for _ in range(9):
        m.record(True)
    m.record(False)  # 10% は超過ではない
    with pytest.raises(StopRun):
        m.record(False)


def test_error_rate_needs_min_samples():
    ErrorRateMonitor(0.10, 10).record(False)


def test_live_blocked_by_default(monkeypatch):
    monkeypatch.delenv("ALLOW_LIVE", raising=False)
    cfg = CFG.model_copy(deep=True)
    cfg.sender = Sender()
    assert len(live_blockers(cfg)) == 2  # ALLOW_LIVE と送信者情報


def test_dummy_sender_is_not_live_ready():
    # ダミー値（「ダミー」表記を含む）は本番では使えない
    assert dummy_sender().is_placeholder() is True


def test_merge_keeps_human_terms_column():
    old = [{"会社名": "A", "所在地": "札幌", "メール": "old@a.jp", "規約確認": "確認済"}]
    new = [{"会社名": "A", "所在地": "札幌", "メール": "new@a.jp"},
           {"会社名": "B", "所在地": "福岡"}]
    t = merge_rows(old, new)
    assert t[0]["メール"] == "new@a.jp" and t[0]["規約確認"] == "確認済"
    assert t[1]["規約確認"] == "未確認"


def test_state_roundtrip(tmp_path):
    s = State(tmp_path / "s.json")
    s.ensure_first_run(date(2026, 1, 1))
    s.block("x.jp")
    s.save()
    s2 = State.load(tmp_path / "s.json")
    assert s2.first_run == "2026-01-01" and "x.jp" in s2.blocked


def test_local_log_is_split_by_region(tmp_path):
    from formsales.logstore import LocalCsvLog
    lg = LocalCsvLog(tmp_path)
    lg.upsert("北海道", [{"会社名": "A", "所在地": "札幌", "公式URL": "https://a.jp/"}])
    lg.upsert("東京", [{"会社名": "B", "所在地": "千代田"}])
    assert [r["会社名"] for r in lg.read_all("北海道")] == ["A"]
    assert [r["会社名"] for r in lg.read_all("東京")] == ["B"]
    assert (tmp_path / "北海道.csv").exists() and (tmp_path / "東京.csv").exists()
