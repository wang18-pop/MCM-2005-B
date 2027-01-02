"""Regression tests for the local dashboard and the figure command's failure paths."""

import csv
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch
from uuid import uuid4

from src.batch import digest
from web import create_app
from web.data_loader import FIXTURES, ROOT

RESULTS = ROOT / "results"
DEFAULT = dict(alpha=0.25, arrival_rate_vph=1800, booths=8)
QUERY = "/api/summary?alpha=0.25&arrival_rate_vph=1800"
SIMULATE = "/api/simulate"


@contextmanager
def scratch_directory():
    # Inherit the fixture directory's ACL on Windows, including in restricted shells.
    path = FIXTURES / ("case-" + uuid4().hex)
    path.mkdir()
    try:
        yield path
    finally:
        shutil.rmtree(path)


class WebTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, TOLL_DEMO_MODE="0")
        env.start()
        self.addCleanup(env.stop)
        self.client = create_app().test_client()

    def test_home_and_local_assets(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("正式实验数据", html)
        self.assertNotRegex(html, r'(?i)<(?:script|link)\b[^>]*(?:https?:)?//')
        for name in ("styles.css", "app.js", "replay.js", "charts.js"):
            with self.client.get("/static/" + name) as asset:
                self.assertEqual(asset.status_code, 200)
                self.assertNotRegex(asset.get_data(as_text=True), r'(?i)(?:url\(|from\s+)[\s"\x27]*(?:https?:)?//')

    def test_config_and_full_grid(self):
        cfg = self.client.get("/api/config").json
        self.assertEqual(cfg["defaults"], DEFAULT)
        self.assertEqual(cfg["data_status"], "ready")
        self.assertFalse(cfg["is_demo_data"])
        for k, v in json.loads((ROOT / "configs/default.json").read_text("utf-8")).items():
            self.assertEqual(cfg[k], v)
        for a in cfg["alpha_grid"]:
            for rate in cfg["rate_grid"]:
                with self.subTest(alpha=a, rate=rate):
                    data = self.client.get("/api/summary", query_string={
                        "alpha": a, "arrival_rate_vph": rate}).json
                    self.assertEqual([r["booths"] for r in data["rows"]], list(range(4, 13)))
                    for r in data["rows"]:
                        b = r["booths"]
                        toll, exit_vph = 360*b, 3600/(1+a*(b/4-1))
                        self.assertEqual(r["toll_capacity_vph"], toll)
                        self.assertEqual(r["exit_capacity_vph"], exit_vph)
                        self.assertEqual(r["bottleneck_capacity_vph"], min(toll, exit_vph))
                        self.assertEqual(r["feasible"], int(rate < min(toll, exit_vph)))
                        self.assertEqual(bool(r["overload_reason"]), not r["feasible"])

    def test_main_summary_and_baseline(self):
        response = self.client.get(QUERY)
        self.assertEqual(response.status_code, 200)
        data = response.json
        self.assertFalse(data["is_demo_data"])
        self.assertEqual(len(data["rows"]), 9)
        self.assertEqual(data["best"]["best_booths"], 8)
        self.assertEqual(data["best"]["status"], "ok")
        baseline, recommended = data["rows"][0], data["rows"][4]
        self.assertEqual(data["baseline_one_per_lane"], baseline)
        self.assertEqual(baseline["feasible"], 0)
        self.assertEqual(baseline["overload_reason"], "收费能力不足")
        self.assertEqual(recommended["feasible"], 1)
        self.assertAlmostEqual(baseline["avg_total_time_s"], 601.187, places=3)
        self.assertAlmostEqual(recommended["avg_total_time_s"], 12.403, places=3)
        with (RESULTS / "summary.csv").open(encoding="utf-8-sig", newline="") as stream:
            rows = {int(r["booths"]): r for r in csv.DictReader(stream)
                    if float(r["alpha"]) == .25 and int(r["arrival_rate_vph"]) == 1800}
        for row in data["rows"]:
            for key in ("avg_total_time_s", "sd_total_s", "feasible"):
                self.assertEqual(row[key], float(rows[row["booths"]][key]))
        comparison = data["comparison_vs_baseline"]
        self.assertFalse(comparison["both_feasible"])
        self.assertAlmostEqual(comparison["delta_total_s"],
                               recommended["avg_total_time_s"] - baseline["avg_total_time_s"])
        self.assertIn("过载", comparison["conclusion"])

    def test_best_is_read_from_file(self):
        with scratch_directory() as folder:
            for name in ("summary.csv", "runs.csv"):
                shutil.copyfile(RESULTS / name, folder / name)
            best = folder / "best.csv"
            rows = (RESULTS / "best.csv").read_text(encoding="utf-8")
            best.write_text(rows.replace("0.25,1800,8,ok", "0.25,1800,7,ok"), encoding="utf-8")
            manifest = json.loads((RESULTS / "manifest.json").read_bytes())
            manifest["sha256_lf"]["best.csv"] = digest(best)
            (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            data = create_app(folder).test_client().get(QUERY).json
            self.assertEqual(data["best"]["best_booths"], 7)

    def test_overload_and_no_friction(self):
        overloaded = self.client.get(QUERY.replace("1800", "3000")).json
        self.assertIsNone(overloaded["best"]["best_booths"])
        self.assertEqual(overloaded["best"]["status"], "overloaded")
        comparison = overloaded["comparison_vs_baseline"]
        self.assertIsNone(comparison["delta_total_s"])
        for reason in ("收费能力不足", "出口合流能力不足", "两者均不足"):
            self.assertIn(reason, comparison["conclusion"])
        free = self.client.get("/api/summary?alpha=0&arrival_rate_vph=3000").json
        self.assertEqual(free["best"]["best_booths"], 12)
        self.assertEqual(free["best"]["status"], "ok")

    def test_invalid_queries(self):
        invalid = ["", "alpha=0.25", "arrival_rate_vph=1800", "alpha=0.2&arrival_rate_vph=1800",
                   "alpha=0&arrival_rate_vph=1801", "alpha=NaN&arrival_rate_vph=1800",
                   "alpha=../&arrival_rate_vph=1800", "alpha=0&arrival_rate_vph=..%2Fbest.csv",
                   "alpha=0&arrival_rate_vph=900&alpha=0", "alpha=0&arrival_rate_vph=900&path=x",
                   "alpha=0.25000000000000001&arrival_rate_vph=900"]
        for query in invalid:
            with self.subTest(query=query):
                r = self.client.get("/api/summary?" + query)
                self.assertEqual(r.status_code, 400)
                self.assertTrue(r.is_json)

    def test_real_trace(self):
        expected = json.loads((RESULTS / "demo.json").read_bytes())
        response = self.client.post(SIMULATE, json=DEFAULT)
        self.assertEqual(response.status_code, 200)
        data = response.json
        self.assertEqual(data["params"], json.loads((ROOT / "configs/default.json").read_bytes()))
        self.assertEqual(data["label"], "单次回放，种子 42")
        self.assertFalse(data["is_demo_data"])
        self.assertEqual(data["metrics"], expected["metrics"])
        self.assertAlmostEqual(data["metrics"]["avg_total_time_s"], 12.363698, places=6)
        self.assertEqual(data["metrics"]["backlog"], 6)
        events = data["events"]
        self.assertEqual(len(events), 2145)
        self.assertEqual(events, expected["events"])
        self.assertEqual(sum(e["arrival_s"] <= 600 < e["exit_s"] for e in events), 13)
        for i, event in enumerate(events, 1):
            self.assertEqual(event["id"], i)
            times = [event[k] for k in ("arrival_s", "start_s", "paid_s", "merge_s", "exit_s")]
            self.assertEqual(sorted(times), times)
            a, b, c, d, e = times
            self.assertAlmostEqual(e-a, (b-a)+(c-b)+(d-c)+(e-d))

    def test_invalid_simulation(self):
        payloads = [[], "path", {}, {**DEFAULT, "random_seed": 0}, {**DEFAULT, "booths": 13},
                    {**DEFAULT, "booths": 4.1}, {**DEFAULT, "alpha": False},
                    {**DEFAULT, "alpha": -1}, {**DEFAULT, "arrival_rate_vph": 9999},
                    {**DEFAULT, "booths": "../results"}, {**DEFAULT, "alpha": "0.25"}]
        for obj in payloads:
            with self.subTest(obj=obj):
                r = self.client.post(SIMULATE, json=obj)
                self.assertEqual(r.status_code, 400)
                self.assertTrue(r.is_json)
        for body in ("{", "null", "NaN", '{"alpha":0,"alpha":0,"arrival_rate_vph":900,"booths":4}'):
            r = self.client.post(SIMULATE, data=body, content_type="application/json")
            self.assertEqual(r.status_code, 400)
            self.assertTrue(r.is_json)
        self.assertEqual(self.client.post(SIMULATE, data=json.dumps(DEFAULT)).status_code, 400)
        self.assertEqual(self.client.post(SIMULATE+"?path=x", json=DEFAULT).status_code, 400)

    def test_no_implicit_demo(self):
        with scratch_directory() as tmp:
            for present in (None, "summary.csv", "best.csv"):
                path = Path(tmp) / str(present)
                if present:
                    path.mkdir()
                    shutil.copyfile(RESULTS / present, path / present)
                client = create_app(path).test_client()
                self.assertIn("等待实验数据", client.get("/").get_data(as_text=True))
                self.assertEqual(client.get("/api/config").json["data_status"], "missing")
                for r in (client.get(QUERY), client.post(SIMULATE, json=DEFAULT)):
                    self.assertEqual(r.status_code, 503)
                    self.assertEqual(r.json, {"error": "等待实验数据：缺少正式实验结果文件",
                                              "code": "DATA_MISSING"})

    def test_invalid_manifest_rejects_summary_and_replay(self):
        with scratch_directory() as folder:
            for name in ("summary.csv", "best.csv", "runs.csv"):
                shutil.copyfile(RESULTS / name, folder / name)
            official = (RESULTS / "manifest.json").read_text(encoding="utf-8")
            wrong_grid = json.loads(official)
            wrong_grid["config"]["booth_grid"][0] = 4.0
            client = create_app(folder).test_client()
            for label, text in [("empty", "{}"), ("deep", "[" * 1200 + "]" * 1200),
                                ("grid types", json.dumps(wrong_grid))]:
                (folder / "manifest.json").write_text(text, encoding="utf-8")
                with self.subTest(label=label), self.assertLogs("web.app", level="ERROR"):
                    self.assertEqual(client.get("/api/config").json["data_status"], "invalid")
                    self.assertIn("实验数据校验失败", client.get("/").get_data(as_text=True))
                    for response in (client.get(QUERY), client.post(SIMULATE, json=DEFAULT)):
                        self.assertEqual(response.status_code, 503)
                        self.assertEqual(response.json["code"], "DATA_INVALID")

    def test_fixture_directory_is_not_an_official_dataset(self):
        client = create_app(FIXTURES).test_client()
        self.assertEqual(client.get("/api/config").json["data_status"], "missing")
        for response in (client.get(QUERY), client.post(SIMULATE, json=DEFAULT)):
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json["code"], "DATA_MISSING")

    def test_explicit_demo(self):
        with scratch_directory() as tmp:
            client = create_app(Path(tmp)/"missing", demo_mode=True).test_client()
            self.assertIn("演示数据", client.get("/").get_data(as_text=True))
            self.assertEqual(client.get("/api/config").json["data_status"], "demo")
            trace = client.post(SIMULATE, json=DEFAULT).json
            self.assertEqual(trace["events"], json.loads((FIXTURES/"demo.json").read_bytes())["events"])
            summary = client.get(QUERY).json
            self.assertEqual(len(summary["rows"]), 9)
            for data in (trace, summary, client.get("/api/config").json):
                self.assertTrue(data["is_demo_data"])
            alternate = client.post(SIMULATE, json={**DEFAULT, "booths": 4}).json
            self.assertEqual(alternate["metrics"]["booths"], 4)
            self.assertTrue(alternate["is_demo_data"])
            with patch.dict(os.environ, TOLL_DEMO_MODE="1"):
                self.assertTrue(create_app().test_client().get("/api/config").json["is_demo_data"])


class FigureValidationTests(unittest.TestCase):
    def check_failure(self, reason, edit=None, options=()):
        with scratch_directory() as folder:
            output = folder / "figures"
            for name in ("summary.csv", "best.csv"):
                shutil.copyfile(RESULTS / name, folder / name)
            if edit:
                source = folder / "summary.csv"
                lines = source.read_text(encoding="utf-8").splitlines()
                source.write_text("\n".join(edit(lines))+"\n", encoding="utf-8")
            run = subprocess.run(
                [sys.executable, "scripts/generate_figures.py", "--results-dir", str(folder),
                 "--output-dir", str(output), *options],
                env={**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"},
                cwd=ROOT, capture_output=True, encoding="utf-8", timeout=60,
            )
            self.assertNotEqual(run.returncode, 0)
            self.assertIn(reason, run.stderr)
            self.assertEqual(list(output.rglob("*.png")), [])

    def test_two_tables_without_manifest(self):
        self.check_failure("manifest.json")

    def test_font_unavailable(self):
        self.check_failure("中文字体", options=("--font-name", "NonexistentTollTestFont12345"))

    def test_duplicate_key(self):
        self.check_failure("重复情景", lambda lines: lines+[lines[1]])

    def test_missing_case(self):
        self.check_failure("缺失", lambda lines: lines[:-1])

    def test_nan(self):
        def replace_value(lines):
            row = lines[1].split(",")
            row[3] = "NaN"
            lines[1] = ",".join(row)
            return lines
        self.check_failure("有限实数", replace_value)


if __name__ == "__main__":
    unittest.main()
