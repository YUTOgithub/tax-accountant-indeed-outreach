"""Claude が Indeed 連携ツールで作成した CSV を読み込む（Indeed への自動アクセスはしない）。"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

CSV_COLUMNS = ["地域", "会社名", "所在地", "公式URL", "求人URL", "取得日"]


@dataclass
class Lead:
    region: str
    name: str
    address: str
    site_url: str
    job_url: str = ""

    @property
    def key(self) -> str:
        return f"{self.name}|{self.address}"


def load_leads(folder: Path) -> list[Lead]:
    """フォルダ内の *.csv をすべて読み、会社名＋所在地で重複を除く。"""
    out: list[Lead] = []
    seen: set[str] = set()
    for path in sorted(folder.glob("*.csv")):
        with path.open(encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                name = (r.get("会社名") or "").strip()
                if not name:
                    continue
                lead = Lead(
                    region=(r.get("地域") or "").strip(), name=name,
                    address=(r.get("所在地") or "").strip(),
                    site_url=(r.get("公式URL") or "").strip(),
                    job_url=(r.get("求人URL") or "").strip(),
                )
                if lead.key not in seen:
                    seen.add(lead.key)
                    out.append(lead)
    return out


def next_batch(leads: list[Lead], regions: list[str], cursor: int, done: set[str],
               per_region: int) -> tuple[str, list[Lead]]:
    """ローテーション上の現在地域から、未処理の最大 per_region 件を返す。"""
    region = regions[cursor % len(regions)]
    batch = [l for l in leads if l.region == region and l.key not in done][:per_region]
    return region, batch
