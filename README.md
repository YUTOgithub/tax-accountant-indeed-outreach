# tax-accountant-indeed-outreach（骨組み）

税理士事務所向けの営業ツールを、Indeed からのリスト作成とあわせて作り直すための基盤です。

## 含まれているもの
- 設定の仕組み（`config/config.json`、`.env.example`）
- 安全策: 日次上限（初回7日間は50件）、ドメイン間隔、ランダム待機、停止条件、お断り文言の判定、HTTPエラー率監視
- 記録: 状態保存（`data/state.json`）、ログの整形、Google スプレッドシート連携
- 送信の安全装置: 既定は dry_run、live は ALLOW_LIVE=yes と送信者情報の充足が必要

## 未実装
- Indeed からのリスト作成（MCP 経由。方式は設計中）
- 営業方法（連絡手段・文面・送信）

## 使い方
```bash
pip install -r requirements.txt
cp .env.example .env
python -m formsales run          # dry_run（現時点では骨組みのみ）
python -m pytest
```
