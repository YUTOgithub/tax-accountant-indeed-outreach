from __future__ import annotations

from .logstore import HEADERS, TERMS_VALUES, merge_rows
from .state import State


class SheetsLog:
    """1つのスプレッドシートに、地域ごとのタブを作って記録する。無ければ自動作成して共有する。"""

    def __init__(self, creds_path: str | None, title: str, state: State, regions: list[str],
                 sheet_id: str | None = None, share_with: str | None = None,
                 creds_json: str | None = None):
        import gspread

        if creds_json:  # クラウド実行: 環境変数の JSON を使う（ファイルは不要）
            import json
            gc = gspread.service_account_from_dict(json.loads(creds_json))
        else:
            gc = gspread.service_account(filename=creds_path)
        sheet_id = sheet_id or state.sheet_id
        if sheet_id:
            self.sh = gc.open_by_key(sheet_id)
        else:
            self.sh = gc.create(title)
            if share_with:
                self.sh.share(share_with, perm_type="user", role="writer", notify=False)
            state.sheet_id = self.sh.id
            state.save()
        self.location = f"https://docs.google.com/spreadsheets/d/{self.sh.id}"

        existing = {ws.title: ws for ws in self.sh.worksheets()}
        self.tabs: dict[str, object] = {}
        for region in regions:
            if region in existing:
                self.tabs[region] = existing[region]
            else:
                ws = self.sh.add_worksheet(title=region, rows=1000, cols=len(HEADERS))
                ws.update(range_name="A1", values=[HEADERS])
                self._setup_validation(ws)
                self.tabs[region] = ws
        # 作成時の初期シート（Sheet1）が残っていれば削除
        if "Sheet1" in existing and "Sheet1" not in regions and len(self.sh.worksheets()) > len(regions):
            self.sh.del_worksheet(existing["Sheet1"])

    def _setup_validation(self, ws) -> None:
        col = HEADERS.index("規約確認")
        self.sh.batch_update({"requests": [{"setDataValidation": {
            "range": {"sheetId": ws.id, "startRowIndex": 1, "endRowIndex": 1000,
                      "startColumnIndex": col, "endColumnIndex": col + 1},
            "rule": {"condition": {"type": "ONE_OF_LIST",
                                   "values": [{"userEnteredValue": v} for v in TERMS_VALUES]},
                     "showCustomUi": True, "strict": False},
        }}]})

    def read_all(self, region: str) -> list[dict]:
        return [{k: str(v) for k, v in r.items()} for r in self.tabs[region].get_all_records()]

    def upsert(self, region: str, rows: list[dict]) -> None:
        ws = self.tabs[region]
        table = merge_rows(self.read_all(region), rows)
        values = [HEADERS] + [[r.get(h, "") for h in HEADERS] for r in table]
        ws.clear()
        ws.update(range_name="A1", values=values)
