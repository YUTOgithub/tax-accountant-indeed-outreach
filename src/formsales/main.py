"""税理士事務所の連絡先収集ツール（送信機能はありません）。

流れ:
1. Claude が Indeed 連携ツールで地域ごとに10件検索し、公式URLも調べて input/indeed/*.csv を作る
2. `python -m formsales collect` で、地域ローテーション順に公式サイトを確認し連絡先を記録する
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .collector import Collector
from .config import ROOT, load_config, now_jst
from .fetcher import SiteFetcher
from .guardrails import ErrorRateMonitor, StopRun
from .leads import load_leads, next_batch
from .logstore import LocalCsvLog, row_key
from .state import State


def open_log(cfg, state: State):
    creds_json = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "")
    creds = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "")
    path = ROOT / creds  # 絶対パスならそのまま
    if creds_json or (creds and path.exists()):
        from .sheets import SheetsLog
        return SheetsLog(str(path) if creds and not creds_json else None, cfg.log.title, state,
                         regions=cfg.regions,
                         sheet_id=os.environ.get("SHEET_ID") or None,
                         share_with=os.environ.get("SHARE_WITH_EMAIL") or None,
                         creds_json=creds_json or None)
    return LocalCsvLog(ROOT / "out")


def _done_from_log(log, regions) -> set[str]:
    """記録済みの事務所（会社名|所在地）。クラウド実行でも二重処理しないための判定基準。"""
    return {row_key(r) for region in regions for r in log.read_all(region)}


def _next_region_index(log, regions) -> int:
    """記録上の最新の取得日時の地域の次を返す（記録がなければ先頭）。"""
    best_ts, best_i = "", None
    for i, region in enumerate(regions):
        for r in log.read_all(region):
            ts = r.get("取得日時", "")
            if ts and ts > best_ts:
                best_ts, best_i = ts, i
    return 0 if best_i is None else (best_i + 1) % len(regions)


def collect(args) -> int:
    cfg = load_config(args.config)
    state = State.load(Path(args.state))
    leads = load_leads(Path(args.input))
    log = open_log(cfg, state) if not args.no_log else None
    done = set(state.done_leads)
    cursor = state.region_cursor
    if log:
        done |= _done_from_log(log, cfg.regions)
        cursor = _next_region_index(log, cfg.regions)
    monitor = ErrorRateMonitor(cfg.http.error_rate_threshold, cfg.http.error_rate_min_samples)
    collector = Collector(SiteFetcher(cfg, monitor), cfg)

    code = 0
    for _ in range(args.rounds):
        region, batch = next_batch(leads, cfg.regions, cursor, done, cfg.list_source.per_region)
        if not batch:
            print(f"【{region}】の未処理リストがありません。Claude に「{region}で10件リストを作って」と依頼してください。")
            break
        print(f"【{region}】{len(batch)}件を確認します")
        rows = []
        try:
            for lead in batch:
                res = collector.collect(lead)
                rows.append(res.to_row(now_jst().strftime("%Y-%m-%d %H:%M")))
                state.done_leads.add(lead.key)
                done.add(lead.key)
                print(f"  - {lead.name}: {res.method}{'（お断りあり）' if res.refusal else ''}")
        except StopRun as e:
            print(f"【停止】{e.reason}。ここまでの結果を保存します。")
            code = 3
        if log and rows:
            log.upsert(region, rows)
        if code:
            state.save()
            break
        cursor = (cursor + 1) % len(cfg.regions)
        state.region_cursor = cursor
        state.save()

    print(f"次の地域: {cfg.regions[cursor % len(cfg.regions)]}")
    if log:
        print(f"記録先: {log.location}")
    return code


def status(args) -> int:
    cfg = load_config(args.config)
    state = State.load(Path(args.state))
    leads = load_leads(Path(args.input))
    print(f"次の地域: {cfg.regions[state.region_cursor % len(cfg.regions)]}")
    for r in cfg.regions:
        rs = [l for l in leads if l.region == r]
        pending = sum(1 for l in rs if l.key not in state.done_leads)
        print(f"  {r}: リスト{len(rs)}件 / 未処理{pending}件")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="formsales")
    p.add_argument("--config", default=str(ROOT / "config" / "config.json"))
    p.add_argument("--state", default=str(ROOT / "data" / "state.json"))
    p.add_argument("--input", default=None, help="Indeed CSV のフォルダ（既定: config の list_source.dir）")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect", help="次の地域から連絡先を収集して記録する")
    c.add_argument("--rounds", type=int, default=1, help="何地域ぶん続けて処理するか（既定1）")
    c.add_argument("--no-log", action="store_true", help="記録せず画面表示のみ")
    sub.add_parser("status", help="地域ごとのリスト件数と次の地域を表示")
    args = p.parse_args(argv)
    if args.input is None:
        args.input = str(ROOT / load_config(args.config).list_source.dir)
    return collect(args) if args.cmd == "collect" else status(args)


if __name__ == "__main__":
    sys.exit(main())
