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
