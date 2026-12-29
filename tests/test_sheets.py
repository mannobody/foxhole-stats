import unittest
from unittest.mock import Mock

from foxhole_stats.domain.categories import Category
from foxhole_stats.domain.models import FieldResult, JournalResult
from foxhole_stats.integrations.sheets import HEADER, SavedSubmission, SheetsError, WarSheets


PLAYER = 353223743612649472


def submission(message=15, value=42, digest="first", corrected=True):
    journal = JournalResult(tuple(FieldResult(category, value) for category in Category))
    if corrected:
        journal = journal.correct(Category.HEALING, value)
    return SavedSubmission(PLAYER, 21, message, 22, digest, journal)


class WarSheetsTests(unittest.TestCase):
    def setUp(self):
        self.api = WarSheets("sheet", Mock())
        self.api._request = Mock()
        self.archive = {"properties": {"title": "War 142", "sheetId": 1059849472}}
        self.tab = {"properties": {"title": "war 143 auto", "sheetId": 1}}

    def test_create_and_write_atomically_without_touching_archive(self):
        self.api._request.side_effect = [{"sheets": [self.archive]}, {}]
        title, count, results = self.api.sync(1, 143, [submission()])
        self.assertEqual((title, count), ("war 143 auto", 1))
        request = self.api._request.call_args.kwargs["json"]["requests"]
        self.assertEqual(request[0]["addSheet"]["properties"]["title"], title)
        append = request[1]["appendCells"]
        self.assertEqual(append["sheetId"], 1)
        self.assertEqual(append["rows"][1]["values"][0]["userEnteredValue"],
                         {"stringValue": str(PLAYER)})
        self.assertEqual(results[PLAYER], submission().result)

    def test_confirmed_sync_renames_legacy_tab_in_place(self):
        for shard, old_title, new_title in (
            (1, "Foxhole Live-1 War 143", "war 143 auto"),
            (1, "war 143", "war 143 auto"),
            (2, "Foxhole Live-2 War 143", "Foxhole Live-2 War 143 auto"),
        ):
            with self.subTest(old_title=old_title):
                legacy = {"properties": {"title": old_title, "sheetId": 17}}
                self.api._request.side_effect = [
                    {"sheets": [self.archive, legacy]},
                    {"values": [list(HEADER), submission().row()]},
                    {},
                ]
                title, count, _ = self.api.sync(shard, 143, [submission()])
                self.assertEqual((title, count), (new_title, 0))
                self.assertEqual(self.api._request.call_args.kwargs["json"]["requests"], [
                    {"updateSheetProperties": {
                        "properties": {"sheetId": 17, "title": new_title}, "fields": "title",
                    }},
                ])

    def test_archive_title_collision_uses_separate_tab(self):
        self.api._request.side_effect = [{"sheets": [self.archive]}, {}]
        title, count, _ = self.api.sync(1, 142, [submission()])
        self.assertEqual((title, count), ("war 142 auto", 1))
        request = self.api._request.call_args.kwargs["json"]["requests"]
        self.assertEqual(request[0]["addSheet"]["properties"]["title"], title)
        self.assertNotEqual(request[1]["appendCells"]["sheetId"], 1059849472)

    def test_repeated_import_preserves_manual_correction(self):
        self.api._request.side_effect = [
            {"sheets": [self.archive, self.tab]},
            {"values": [list(HEADER), submission().row()]},
        ]
        _, count, results = self.api.sync(1, 143, [submission(corrected=False)])
        self.assertEqual(count, 0)
        self.assertEqual(results[PLAYER], submission().result)
        self.assertEqual(self.api._request.call_count, 2)

    def test_conflicting_import_cannot_write(self):
        self.api._request.side_effect = [
            {"sheets": [self.tab]},
            {"values": [list(HEADER), submission().row()]},
        ]
        with self.assertRaisesRegex(SheetsError, "Конфликт"):
            self.api.sync(1, 143, [submission(value=41)])
        self.assertEqual(self.api._request.call_count, 2)

    def test_older_upload_does_not_replace_current_result(self):
        self.api._request.side_effect = [
            {"sheets": [self.tab]},
            {"values": [list(HEADER), submission().row(),
                        submission(message=14, value=41, digest="older").row()]},
        ]
        self.assertEqual(self.api.load(1, 143)[PLAYER], submission().result)

    def test_reposted_file_retains_correction(self):
        self.api._request.side_effect = [
            {"sheets": [self.tab]},
            {"values": [list(HEADER), submission().row()]},
            {},
        ]
        _, count, results = self.api.sync(1, 143, [submission(message=16, corrected=False)])
        self.assertEqual(count, 1)
        self.assertEqual(results[PLAYER], submission().result)


class PermissionTests(unittest.TestCase):
    def test_denied_operation(self):
        session = Mock()
        response = session.request.return_value
        response.ok = False
        response.status_code = 403
        response.headers = {"Content-Type": "application/json"}
        response.json.return_value = {"error": {"message": "The caller does not have permission"}}
        for method, hint in [("GET", "чтение"), ("POST", "права редактора")]:
            with self.assertRaisesRegex(SheetsError, hint):
                WarSheets("sheet", session)._request(method)


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.api = WarSheets("sheet", Mock())
        self.api._request = Mock()
        self.tab = {"properties": {"title": "war 142 auto", "sheetId": 1}}
        self.summary = "war 142 auto · топ"

    def test_create_summary_and_pie_charts_in_same_batch(self):
        self.api._request.side_effect = [{"sheets": []}, {}]
        self.api.sync(1, 142, [submission()], names={PLAYER: "=Player"})
        batch = self.api._request.call_args.kwargs["json"]["requests"]
        self.assertEqual(batch[2]["addSheet"]["properties"]["sheetId"], 2)
        table = next(r["updateCells"] for r in batch if "updateCells" in r)
        row = table["rows"][1]["values"]
        self.assertEqual(row[0]["userEnteredValue"], {"stringValue": "=Player"})
        self.assertEqual(row[4]["userEnteredValue"], {"numberValue": 84})
        charts = [r["addChart"]["chart"]["spec"]["pieChart"] for r in batch if "addChart" in r]
        self.assertEqual(len(charts), 5)
        for i, chart in enumerate(charts, 1):
            block = chart["series"]["sourceRange"]["sources"][0]
            self.assertEqual(block["sheetId"], 2)
            self.assertEqual(block["startColumnIndex"], i)
            self.assertEqual(block["endRowIndex"], table["range"]["startRowIndex"] + 2)

    def test_refresh_without_new_uploads_uses_latest_and_reuses_charts(self):
        report = {"properties": {"title": self.summary, "sheetId": 2,
                                 "gridProperties": {"rowCount": 32, "columnCount": 17}},
                  "developerMetadata": [{"metadataKey": "foxhole_stats_report",
                                         "metadataValue": self.summary}],
                  "charts": [{"chartId": i, "spec": {"altText": f"foxhole_stats_report_{i}"}}
                             for i in range(5)]}
        other = submission(message=12, value=60).row()
        other[0] = "123"
        self.api._request.side_effect = [
            {"sheets": [self.tab, report]},
            {"values": [list(HEADER), submission().row(), submission(14, 99).row(), other]}, {},
        ]
        self.api.sync(1, 142, [], names={PLAYER: "Alice", 123: "Bob"})
        batch = self.api._request.call_args.kwargs["json"]["requests"]
        self.assertFalse(any("addChart" in r or "appendCells" in r for r in batch))
        self.assertEqual(sum("updateChartSpec" in r for r in batch), 5)
        self.assertEqual(batch[0]["appendDimension"]["length"], 2)
        rows = next(r["updateCells"]["rows"] for r in batch if "updateCells" in r)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[1]["values"][7]["userEnteredValue"], {"stringValue": "Bob"})
        self.assertEqual(rows[2]["values"][8]["userEnteredValue"], {"numberValue": 42})

    def test_manual_report_is_never_overwritten(self):
        manual = {"properties": {"title": self.summary, "sheetId": 2}}
        self.api._request.side_effect = [{"sheets": [manual]}]
        with self.assertRaisesRegex(SheetsError, "занята"):
            self.api.sync(1, 142, [submission()], names={})
        self.assertEqual(self.api._request.call_count, 1)
