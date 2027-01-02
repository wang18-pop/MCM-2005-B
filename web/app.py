"""Run with python -m web.app [--demo-mode]."""

import argparse
import csv
import json
import os
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

from flask import Flask, render_template, request
from werkzeug.exceptions import RequestEntityTooLarge

from src import engine
from src.batch import verify_manifest
from .data_loader import FIXTURES, ROOT, read_summary

GRIDS = {"alpha": "alpha_grid", "arrival_rate_vph": "rate_grid", "booths": "booth_grid"}
SOURCES = {"ready": "正式实验数据", "missing": "等待实验数据", "invalid": "实验数据校验失败",
           "demo": "演示数据"}


def unique_object(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("duplicate keys")
    return data


def parameters(config, *, replay=False):
    fields = set(GRIDS) if replay else {"alpha", "arrival_rate_vph"}
    if replay:
        if not request.is_json or request.args:
            raise ValueError
        values = json.loads(request.get_data().decode("utf-8"), parse_float=Decimal,
                            object_pairs_hook=unique_object)
        if type(values) is not dict or any(type(x) not in (int, Decimal) for x in values.values()):
            raise ValueError
    else:
        values = unique_object(list(request.args.items(multi=True)))
        if any(not re.fullmatch(r"[0-9]{1,5}(?:\.[0-9]{1,16})?", x) for x in values.values()):
            raise ValueError
    if set(values) != fields:
        raise ValueError
    # Canonical grid entries also preserve the engine's required integer types.
    selected = {}
    for key, value in values.items():
        options = {Decimal(str(x)): x for x in config[GRIDS[key]]}
        selected[key] = options[Decimal(value)]
    return selected


def create_app(results_dir=None, config_path=None, demo_mode=False):
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 4096
    app.json.ensure_ascii = False
    config = json.loads(Path(config_path or ROOT / "configs/default.json").read_text("utf-8"))
    demo = bool(demo_mode or os.getenv("TOLL_DEMO_MODE") == "1")
    directory = FIXTURES if demo else Path(results_dir or ROOT / "results")
    defaults = {key: config[key] for key in GRIDS}

    def status():
        if demo:
            return "demo"
        try:
            verify_manifest(directory, config)
        except FileNotFoundError:
            return "missing"
        except (OSError, ValueError, KeyError, TypeError):
            app.logger.exception("Invalid experiment manifest")
            return "invalid"
        return "ready"

    @app.get("/")
    def index():
        state = status()
        return render_template("index.html", source=SOURCES[state], state=state, cfg=config)

    @app.get("/api/config")
    def configuration():
        return dict(**config, defaults=defaults, data_status=status(), is_demo_data=demo)

    @app.get("/api/summary")
    @app.post("/api/simulate")
    def scenario():
        replay = request.method == "POST"
        try:
            selected = parameters(config, replay=replay)
        except (ValueError, KeyError, InvalidOperation, RecursionError, RequestEntityTooLarge):
            return dict(error="请仅提供配置网格内的情景参数", code="INVALID_PARAMS"), 400
        try:
            state = status()
            if state == "missing":
                raise FileNotFoundError
            if state == "invalid":
                return dict(error=SOURCES[state], code="DATA_INVALID"), 503
            if not replay:
                return dict(**read_summary(directory, config, **selected), is_demo_data=demo)
            params = {**config, **selected}
            if demo and selected == defaults:
                trace = json.loads((directory / "demo.json").read_text("utf-8"))
            else:
                trace = engine.simulate(params, trace=True)
            return dict(params=params, label=f"单次回放，种子 {params['random_seed']}",
                        is_demo_data=demo, metrics=trace["metrics"],
                        events=sorted(trace["events"], key=lambda car: car["id"]))
        except FileNotFoundError:
            message = "演示数据缺失" if demo else "等待实验数据：缺少正式实验结果文件"
            return dict(error=message, code="DATA_MISSING"), 503
        except (OSError, ValueError, KeyError, TypeError, csv.Error):
            app.logger.exception("Invalid experiment data")
            return dict(error="实验数据不完整或格式错误", code="DATA_INVALID"), 503

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo-mode", action="store_true")
    create_app(demo_mode=parser.parse_args().demo_mode).run(
        host="127.0.0.1", port=5000, debug=False
    )
