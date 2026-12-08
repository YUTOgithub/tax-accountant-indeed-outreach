"""骨組み。リスト作成と営業方法は未実装（新しい方式を設計してから追加する）。

安全策:
- 既定は dry_run。送信処理は存在しない（今後追加する場合も live 条件を必ず通す）
- live は ALLOW_LIVE=yes、送信者情報の充足、人による最終確認の3点がそろうまで起動しない
"""
from __future__ import annotations

import argparse
import sys

from .config import ROOT, load_config, live_blockers, effective_daily_limit, now_jst
from .state import State


def run(args) -> int:
    cfg = load_config(args.config)
    mode = args.mode or cfg.mode
    now = now_jst()
    state = State.load(ROOT / "data" / "state.json")
    first_run = state.ensure_first_run(now.date())
    limit = effective_daily_limit(cfg, first_run, now.date())

    if mode == "live":
        problems = live_blockers(cfg)
        if problems:
            print("【本番を開始できません】")
            for p in problems:
                print(" ・", p)
            return 2
        print("本番モードの処理は、まだ実装されていません。")
        return 2

    print(f"mode=dry_run / 日次上限 {limit} / 初回実行日 {first_run}")
    print("※ リスト作成と営業処理は未実装です（骨組みのみ）。")
    state.save()
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="formsales")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="dry_run 既定で起動（現時点では骨組みのみ）")
    r.add_argument("--config", default=str(ROOT / "config" / "config.json"))
    r.add_argument("--mode", choices=["dry_run", "live"])
    args = p.parse_args(argv)
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
