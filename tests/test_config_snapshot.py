"""Offline contract tests. Only the entry-point wiring uses mocked device functions."""
import csv
import importlib.util
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PLATFORMS = [ROOT / "mac", ROOT / "win/scripts"]


def load_reader(directory):
    spec = importlib.util.spec_from_file_location("desktop_config", directory / "car_config.py")
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    return reader


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        # Any attempt to use a real subprocess fails this test.
        stop = patch("subprocess.Popen", side_effect=AssertionError("no device access"))
        stop.start()
        self.addCleanup(stop.stop)
        self.readers = [load_reader(p) for p in PLATFORMS]
        self.common = self.readers[0].config_snapshot
        self.catalog = self.readers[0].load_catalog()
        self.first, self.second = [entry["key"] for entry in self.catalog[:2]]
        for index, reader in enumerate(self.readers):
            reader.BACKUP = str(self.directory / str(index))

    def test_catalogs_agree(self):
        reference = (ROOT / "mac/catalog.tsv").read_bytes()
        for path in ("win/catalog.tsv", "win/scripts/catalog.tsv"):
            self.assertEqual(reference, (ROOT / path).read_bytes())
        self.assertGreater(len(self.catalog), 0)
        self.assertEqual(len(self.catalog), len({item["key"] for item in self.catalog}))
        self.assertEqual(self.catalog, self.readers[1].load_catalog())

    def test_bundled_module_lookup(self):
        for directory in PLATFORMS:
            with self.subTest(directory=directory), patch.dict(sys.modules):
                sys.modules.pop("config_snapshot", None)
                for p in (directory / "car_config.py", directory / "catalog.tsv",
                          ROOT / "shared/config_snapshot.py"):
                    shutil.copyfile(p, self.directory / p.name)
                reader = load_reader(self.directory)
                self.assertEqual(self.catalog, reader.load_catalog())
                self.assertEqual(Path(reader.config_snapshot.__file__).parent, self.directory)

    def test_offline_and_failed(self):
        for connected, values, state in [(False, None, "offline"), (True, None, "failed"),
                                         (True, {}, "failed"), (True, {"other": "true"}, "failed"),
                                         (True, {self.first: "   "}, "failed")]:
            result = self.common.snapshot(self.catalog, connected, values, {self.first: "old"})
            self.assertEqual((result["state"], result["received"], result["changed"]), (state, 0, 0))
            # 未连通时 current 为空；连通但车机没有该键时 current 为 catalog 默认值并标记 live_missing
            self.assertTrue(all(not item["current"] or item["live_missing"] for item in result["items"]))
            self.assertTrue(result["offline"])
        self.assertEqual(self.common.snapshot([], True, {}, {})["state"], "no_catalog")
        self.assertFalse(self.common.has_readings(self.catalog, {self.first: None}))
        self.assertTrue(self.common.has_readings(self.catalog, {self.first: 0}))

    def test_partial_does_not_compare_missing_items(self):
        report = self.common.snapshot(self.catalog, True, {self.first: "false"},
                                      {self.first: "0", self.second: "previous"})
        self.assertEqual(report["state"], "partial")
        self.assertEqual(report["received"], 1)
        self.assertEqual(report["missing"], len(self.catalog) - 1)
        self.assertEqual(report["changed"], 0)
        self.assertEqual(report["items"][0]["current"], "false")
        self.assertTrue(report["items"][1]["live_missing"])
        self.assertEqual(report["items"][1]["current"], self.catalog[1]["default"])
        self.assertEqual(report["items"][1]["source"], "default")
        self.assertEqual(report["items"][1]["default"], self.catalog[1]["default"])
        self.assertEqual(report["live_missing"], len(self.catalog) - 1)

    def test_complete_and_meaningful_changes(self):
        values = {item["key"]: "0" for item in self.catalog}
        values[self.first] = "mode-A"
        report = self.common.snapshot(self.catalog, True, values,
                                      {self.first: "mode-B", self.second: "false"})
        self.assertEqual(report["state"], "complete")
        self.assertEqual(report["missing"], 0)
        self.assertEqual(report["changed"], 1)
        self.assertTrue(report["items"][0]["changed"])
        self.assertIsNotNone(datetime.fromisoformat(report["checked_at"]).tzinfo)

    def test_read_only_status_never_saves_or_leaks_values(self):
        for reader in self.readers:
            output = io.StringIO()
            with patch.object(reader, "tunnel_up", return_value=True), \
                 patch.object(reader, "read_live", return_value=({self.first: "private-test"}, "raw-error")), \
                 patch.object(reader, "save_initial", side_effect=AssertionError("backup attempted")), \
                 redirect_stdout(output), patch.object(sys, "argv", ["config", "--status"]):
                reader.main()
            report = json.loads(output.getvalue())
            self.assertEqual((report["state"], report["received"]), ("partial", 1))
            self.assertFalse(Path(reader.BACKUP).exists())
            self.assertNotIn("private-test", output.getvalue())
            self.assertNotIn("raw-error", output.getvalue())
            self.assertNotIn("items", report)

    def test_initial_record_and_partial_refresh(self):
        for reader in self.readers:
            reader.tunnel_up = lambda: True
            reader.read_live = lambda: ({}, None)
            self.assertEqual(reader.dump()["state"], "failed")
            self.assertFalse(Path(reader.initial_path()).exists())
            reader.read_live = lambda: ({self.first: "false"}, None)
            self.assertEqual(reader.dump()["items"][0]["initial"], "false")
            before = Path(reader.initial_path()).read_bytes()
            reader.read_live = lambda: ({self.first: "true"}, None)
            self.assertEqual(reader.dump()["changed"], 1)
            reader.tunnel_up = lambda: False
            self.assertEqual(reader.dump()["changed"], 0)
            self.assertEqual(Path(reader.initial_path()).read_bytes(), before)

    def test_csv_unknown_and_special_characters(self):
        item = dict(self.catalog[0], desc='第一行,中文"引号"\n下一行')
        report = self.common.snapshot([item], False, None, {})
        dest = self.directory / "test.csv"
        self.common.write_csv(dest, report)
        with dest.open(encoding="utf-8-sig", newline="") as stream:
            header, row = list(csv.reader(stream))
        self.assertEqual((len(header), len(row)), (8, 8))
        self.assertEqual(row[2:5], ["", "", item["desc"]])
        self.assertEqual(row[7], "-")


if __name__ == "__main__":
    unittest.main()
