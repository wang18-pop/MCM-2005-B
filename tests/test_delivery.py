"""Exercise the official data boundary, including interrupted or stale deliveries."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from paper import build_tables as paper
from src.batch import digest


class DeliveryTests(unittest.TestCase):
    def test_reject_mixed_outputs(self):
        cfg = paper.load_config()
        with tempfile.TemporaryDirectory() as tmp, patch.object(paper, "RESULTS", Path(tmp)):
            target = Path(tmp)
            for name in ("runs.csv", "summary.csv", "best.csv", "manifest.json"):
                shutil.copyfile(Path("results") / name, target / name)
            manifest = target / "manifest.json"
            original = json.loads(manifest.read_text(encoding="utf-8"))
            for key in ("sha256_lf", "source_sha256_lf", "config", "rows"):
                broken = original.copy()
                broken[key] = {"runs.csv": 3600} if key == "rows" else {}
                manifest.write_text(json.dumps(broken), encoding="utf-8")
                with self.subTest(key=key), self.assertRaises((ValueError, paper.DataError)):
                    paper.load_and_validate(cfg)
            runs = target / "runs.csv"
            text = runs.read_text(encoding="utf-8")
            runs.write_text(text.replace(",900,", ",900.2,", 1), encoding="utf-8")
            original["sha256_lf"][runs.name] = digest(runs)
            manifest.write_text(json.dumps(original), encoding="utf-8")
            with self.assertRaises((ValueError, paper.DataError)):
                paper.load_and_validate(cfg)

    def test_result_macros_and_overload_differences(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(paper, "GEN", Path(tmp)):
            paper.build(paper.load_config(), True)
            macros = (paper.GEN / "macros.tex").read_text(encoding="utf-8")
            self.assertIn(r"\newcommand{\BoothCount}{9}", macros)
            self.assertIn(r"\newcommand{\ThrETwelve}{2400.00}", macros)
            table = (paper.GEN / "tab-main.tex").read_text(encoding="utf-8")
            for diff in ("588.783", "1574.947"):
                self.assertIn(diff + r"^\dagger", table)

    def test_final_requires_all_figures(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(paper, "FIGURES", Path(tmp)):
            with self.assertRaisesRegex(paper.DataError, "缺图"):
                paper.build(paper.load_config(), True)
