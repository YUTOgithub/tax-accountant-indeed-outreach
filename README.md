# tax-accountant-indeed-outreach

税理士・会計事務所の連絡先（メール／問い合わせフォーム）を集めて記録するツールです。**送信機能はありません。**

## 流れ
1. **リスト作成（Claude が担当）**: Indeed 連携ツールで「税理士事務所＋地域」を10件検索し、公式URLも調べて `input/indeed/*.csv` を作る
   - Indeed のページを自動取得することはしません（利用規約のため）
2. **連絡先収集（このツール）**: 地域ローテーション順に公式サイトを確認して記録
   - 地域: 北海道 → 東京 → 大阪 → 中国地方 → 福岡 → 北海道…（各10件）
   - 読むのはトップ・お問い合わせ・規約ページのみ。robots.txt（Crawl-delay 含む）を守り、1リクエストごとに2〜5秒待機
   - お断り文言・CAPTCHA を記録。HTTPエラー率が10%を超えたら全体停止

## CSV の形式（input/indeed/）
`地域,会社名,所在地,公式URL,求人URL,取得日`（例: `input/indeed/sample.csv.example`）

## 記録される列
会社名／所在地／公式URL／メール／フォームURL／連絡手段／お断り有無／規約ページURL／規約確認（手動: 未確認・確認済・NG）／備考／取得日時

記録先は Google スプレッドシート（`.env` にサービスアカウントを設定した場合）、未設定なら `out/contacts.csv`。

## 使い方
```bash
pip install -r requirements.txt
cp .env.example .env
PYTHONPATH=src python -m formsales status              # 地域ごとの件数と次の地域
PYTHONPATH=src python -m formsales collect             # 次の地域を1つ処理
PYTHONPATH=src python -m formsales collect --rounds 5  # 5地域ぶん続けて処理
python -m pytest
```
