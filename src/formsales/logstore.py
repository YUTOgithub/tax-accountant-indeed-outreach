from __future__ import annotations

import csv
from pathlib import Path

HEADERS = [
    "会社名", "所在地", "公式URL", "メール", "フォームURL", "連絡手段",
    "お断り有無", "規約ページURL", "規約確認", "備考", "取得日時",
]
HUMAN_COLS = ("規約確認",)  # 人が編集する列。自動更新で上書きしない
TERMS_VALUES = ("未確認", "確認済", "NG")


def row_key(r: dict) -> str:
    return f'{r.get("会社名", "")}|{r.get("所在地", "")}'


def merge_rows(existing: list[dict], new: list[dict]) -> list[dict]:
    """会社名＋所在地をキーに upsert。人手の列（規約確認）は保持する。"""
    table = [dict(r) for r in existing]
    index = {row_key(r): i for i, r in enumerate(table)}
    for row in new:
        row = {h: row.get(h, "") for h in HEADERS}
        i = index.get(row_key(row))
        if i is not None:
            for h in HUMAN_COLS:
                if table[i].get(h):
                    row[h] = table[i][h]
        row["規約確認"] = row["規約確認"] or "未確認"
        if i is None:
            index[row_key(row)] = len(table)
            table.append(row)
        else:
            table[i] = row
    return table


class LocalCsvLog:
    """Sheets 未設定時の代替ログ（out/contacts.csv）。"""

    def __init__(self, path: Path):
        self.path = path
        self.location = str(path)

    def read_all(self) -> list[dict]:
        if not self.path.exists():
            return []
        with self.path.open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    def upsert(self, rows: list[dict]) -> None:
        table = merge_rows(self.read_all(), rows)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=HEADERS)
            w.writeheader()
            w.writerows(table)
