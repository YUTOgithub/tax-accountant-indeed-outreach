import csv

from formsales.main import main


def _write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["地域", "会社名", "所在地", "公式URL", "求人URL", "取得日"])
        w.writeheader()
        w.writerows(rows)


def test_status_and_empty_region_stops(tmp_path, capsys):
    inp = tmp_path / "in"
    inp.mkdir()
    _write_csv(inp / "a.csv", [{"地域": "東京", "会社名": "X", "所在地": "千代田区"}])
    st = str(tmp_path / "s.json")
    assert main(["--state", st, "--input", str(inp), "status"]) == 0
    out = capsys.readouterr().out
    assert "次の地域: 北海道" in out and "東京: リスト1件 / 未処理1件" in out
    # 北海道のリストが無いので何もせず止まる（地域は進めない）
    assert main(["--state", st, "--input", str(inp), "collect", "--no-log"]) == 0
    assert "北海道で10件リストを作って" in capsys.readouterr().out


def test_cursor_and_done_come_from_the_log(tmp_path):
    from formsales.config import ROOT, load_config
    from formsales.logstore import LocalCsvLog
    from formsales.main import _done_from_log, _next_region_index
    cfg = load_config(ROOT / "config" / "config.json")
    log = LocalCsvLog(tmp_path)
    log.upsert("北海道", [{"会社名": "A", "所在地": "札幌", "取得日時": "2026-12-01 10:00"}])
    log.upsert("東京", [{"会社名": "B", "所在地": "千代田", "取得日時": "2026-12-05 10:00"}])
    assert _next_region_index(log, cfg.regions) == cfg.regions.index("東京") + 1
    assert _done_from_log(log, cfg.regions) == {"A|札幌", "B|千代田"}
