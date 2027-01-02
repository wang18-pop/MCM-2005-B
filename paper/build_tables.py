"""从 B 组正式结果生成论文表格与摘要数字宏。

用法（仓库根目录）：
    python paper/build_tables.py            # 草稿模式：缺数据时写占位表格，供草稿编译
    python paper/build_tables.py --final    # 正式模式：缺数据、数据不一致或缺图均报错
    python paper/build_tables.py --check    # 只做校验与关键数字打印，不写文件

仅依赖 Python 标准库。所有数值直接来自 results/ 下三张正式 CSV，不手填。
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import statistics as st
import sys
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAPER = Path(__file__).resolve().parent
GEN = PAPER / "generated"
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"
CONFIG = ROOT / "configs" / "default.json"

RUNS_COLS = ["alpha", "arrival_rate_vph", "booths", "seed", "avg_wait_s",
             "avg_merge_delay_s", "avg_total_time_s", "throughput_vph", "backlog"]
SUMMARY_COLS = ["alpha", "arrival_rate_vph", "booths", "avg_wait_s",
                "avg_merge_delay_s", "avg_total_time_s", "throughput_vph",
                "backlog", "sd_total_s", "feasible"]
BEST_COLS = ["alpha", "arrival_rate_vph", "best_booths", "status"]
FIGURE_FILES = ["total_time.png", "delay_split.png", "sensitivity.png"]
T_CRIT = 2.093  # t_{0.975, 19}


class DataError(RuntimeError):
    pass


def fail(msg: str) -> None:
    raise DataError(msg)


def fmt(x: float) -> str:
    return f"{x:.3f}"


def read_csv(path: Path, cols: list[str]) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))
    if not rows:
        fail(f"{path.name}: 文件为空")
    header = [c.strip() for c in rows[0]]
    if header != cols:
        fail(f"{path.name}: 表头不符，期望 {cols}，实际 {header}")
    out = []
    for i, r in enumerate(rows[1:], start=2):
        if len(r) != len(cols):
            fail(f"{path.name} 第 {i} 行列数不符：{len(r)} != {len(cols)}")
        out.append(dict(zip(cols, r)))
    return out


def load_config() -> dict:
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    expected = {
        "version": "1.0", "lanes": 4, "service_time_s": 10,
        "merge_capacity_vph": 3600, "alpha": 0.25, "warmup_s": 600,
        "duration_s": 3600, "random_seed": 42, "repeats": 20,
        "booth_grid": [4, 5, 6, 7, 8, 9, 10, 11, 12],
        "rate_grid": [900, 1350, 1800, 2400, 3000],
        "alpha_grid": [0, 0.125, 0.25, 0.375],
    }
    for k, v in expected.items():
        if cfg.get(k) != v:
            fail(f"configs/default.json 的 {k} 与约定 v1.0 不符：{cfg.get(k)!r} != {v!r}")
    return cfg


def theory_feasible(alpha: Fraction, lam: int, booths: int, cfg: dict) -> bool:
    """λ 严格小于 min(3600B/s, C(B))。用有理数精确比较。"""
    lanes = cfg["lanes"]
    s = cfg["service_time_s"]
    c0 = cfg["merge_capacity_vph"]
    if not lam * s < 3600 * booths:  # λ < 3600B/s
        return False
    if alpha == 0:
        return Fraction(lam) < c0
    # λ < C0 / (1 + α(B/L − 1))  ⇔  λ·(L + α(B−L)) < C0·L
    return Fraction(lam) * (lanes + alpha * (booths - lanes)) < Fraction(c0 * lanes)


def theory_bounds(alpha: Fraction, lam: int, cfg: dict) -> tuple[int, int | None, list[int]]:
    """返回 (B 下界, B 上界(None=无穷), 候选网格内理论可行 B 列表)。"""
    lanes, s, c0 = cfg["lanes"], cfg["service_time_s"], cfg["merge_capacity_vph"]
    grid = cfg["booth_grid"]
    # 收费条件：B > λs/3600 → B ≥ floor(λs/3600)+1
    lower = (lam * s) // 3600 + 1
    upper = None
    if alpha == 0:
        if Fraction(lam) >= c0:
            lower = max(lower, grid[-1] + 1)  # 出口不可行，集合为空
    else:
        bound = lanes * (1 + (Fraction(c0, lam) - 1) / alpha)  # B < bound
        upper = math.ceil(bound) - 1  # B ≤ ceil(bound)−1（严格小于）
    feasible = [b for b in grid if theory_feasible(alpha, lam, b, cfg)]
    return lower, upper, feasible


def alpha_frac(a: float) -> Fraction:
    return Fraction(str(a))


def load_and_validate(cfg: dict):
    for p in (RESULTS / "runs.csv", RESULTS / "summary.csv", RESULTS / "best.csv"):
        if not p.exists():
            fail(f"缺少 {p.relative_to(ROOT)}")
    runs = read_csv(RESULTS / "runs.csv", RUNS_COLS)
    summary = read_csv(RESULTS / "summary.csv", SUMMARY_COLS)
    best = read_csv(RESULTS / "best.csv", BEST_COLS)

    alphas, rates, grids = cfg["alpha_grid"], cfg["rate_grid"], cfg["booth_grid"]
    seeds = list(range(cfg["random_seed"], cfg["random_seed"] + cfg["repeats"]))
    n_runs = len(alphas) * len(rates) * len(grids) * len(seeds)
    n_sum = len(alphas) * len(rates) * len(grids)
    n_best = len(alphas) * len(rates)
    if len(runs) != n_runs:
        fail(f"runs.csv 行数 {len(runs)} != {n_runs}")
    if len(summary) != n_sum:
        fail(f"summary.csv 行数 {len(summary)} != {n_sum}")
    if len(best) != n_best:
        fail(f"best.csv 行数 {len(best)} != {n_best}")

    def num(sv: str, where: str) -> float:
        try:
            v = float(sv)
        except ValueError:
            fail(f"{where}: 非数值 {sv!r}")
        if not math.isfinite(v):
            fail(f"{where}: 非有限值 {sv!r}")
        return v

    run_map: dict[tuple, dict] = {}
    for r in runs:
        a, lam, b, seed = float(r["alpha"]), int(float(r["arrival_rate_vph"])), int(r["booths"]), int(r["seed"])
        if a not in alphas or lam not in rates or b not in grids or seed not in seeds:
            fail(f"runs.csv 出现网格外键 {(a, lam, b, seed)}")
        key = (a, lam, b, seed)
        if key in run_map:
            fail(f"runs.csv 重复键 {key}")
        rec = {"alpha": a, "lam": lam, "booths": b, "seed": seed}
        for c in ("avg_wait_s", "avg_merge_delay_s", "avg_total_time_s", "throughput_vph", "backlog"):
            v = num(r[c], f"runs.csv {key} {c}")
            if v < 0:
                fail(f"runs.csv {key} {c} 为负: {v}")
            rec[c] = v
        run_map[key] = rec
    if len(run_map) != n_runs:
        fail("runs.csv 组合不完整")

    sum_map: dict[tuple, dict] = {}
    for r in summary:
        a, lam, b = float(r["alpha"]), int(float(r["arrival_rate_vph"])), int(r["booths"])
        if a not in alphas or lam not in rates or b not in grids:
            fail(f"summary.csv 出现网格外键 {(a, lam, b)}")
        key = (a, lam, b)
        if key in sum_map:
            fail(f"summary.csv 重复键 {key}")
        rec = {"alpha": a, "lam": lam, "booths": b}
        for c in ("avg_wait_s", "avg_merge_delay_s", "avg_total_time_s", "throughput_vph", "backlog", "sd_total_s"):
            v = num(r[c], f"summary.csv {key} {c}")
            if v < 0:
                fail(f"summary.csv {key} {c} 为负: {v}")
            rec[c] = v
        feas = r["feasible"].strip()
        if feas not in ("0", "1"):
            fail(f"summary.csv {key} feasible 非 0/1: {feas!r}")
        rec["feasible"] = int(feas)
        sum_map[key] = rec
    if len(sum_map) != n_sum:
        fail("summary.csv 组合不完整")

    # 1) 理论可行集合与 summary.feasible 一致
    mismatches = []
    for (a, lam, b), rec in sum_map.items():
        th = 1 if theory_feasible(alpha_frac(a), lam, b, cfg) else 0
        if th != rec["feasible"]:
            mismatches.append(((a, lam, b), th, rec["feasible"]))
    if mismatches:
        fail(f"理论可行集合与 summary.feasible 不一致：{mismatches[:5]}")

    # 2) summary 是 runs 的等权平均，sd_total_s 为 20 个均值的样本标准差
    for (a, lam, b), rec in sum_map.items():
        block = [run_map[(a, lam, b, s)] for s in seeds]
        for c in ("avg_wait_s", "avg_merge_delay_s", "avg_total_time_s", "throughput_vph", "backlog"):
            mean = sum(x[c] for x in block) / len(block)
            if not math.isclose(mean, rec[c], rel_tol=1e-9, abs_tol=1e-9):
                fail(f"summary.csv {(a, lam, b)} {c} 与 runs 均值不符：{rec[c]} vs {mean}")
        sd = st.stdev(x["avg_total_time_s"] for x in block)
        if not math.isclose(sd, rec["sd_total_s"], rel_tol=1e-9, abs_tol=1e-9):
            fail(f"summary.csv {(a, lam, b)} sd_total_s 与 runs 样本标准差不符：{rec['sd_total_s']} vs {sd}")

    # 3) best.csv 与 summary 的选优一致（可行集内最小平均总时间，精确并列取小 B）
    best_map: dict[tuple, dict] = {}
    for r in best:
        a, lam = float(r["alpha"]), int(float(r["arrival_rate_vph"]))
        if a not in alphas or lam not in rates:
            fail(f"best.csv 出现网格外键 {(a, lam)}")
        key = (a, lam)
        if key in best_map:
            fail(f"best.csv 重复键 {key}")
        bb = r["best_booths"].strip()
        status = r["status"].strip()
        if status not in ("ok", "overloaded"):
            fail(f"best.csv {key} status 非法: {status!r}")
        feas_bs = [b for b in grids if sum_map[(a, lam, b)]["feasible"] == 1]
        if not feas_bs:
            if status != "overloaded" or bb != "":
                fail(f"best.csv {key} 无可行方案但 status/best_booths 不符: {status!r}, {bb!r}")
            best_map[key] = {"alpha": a, "lam": lam, "best_booths": None, "status": status}
        else:
            pick = min(feas_bs, key=lambda b: (sum_map[(a, lam, b)]["avg_total_time_s"], b))
            if status != "ok" or bb == "" or int(bb) != pick:
                fail(f"best.csv {key} 与 summary 选优不符：记录 {bb!r}/{status!r}，应为 {pick}/ok")
            best_map[key] = {"alpha": a, "lam": lam, "best_booths": pick, "status": status}
    if len(best_map) != n_best:
        fail("best.csv 组合不完整")

    # 4) manifest.json 哈希（CRLF→LF 规范化后 SHA-256）
    manifest = RESULTS / "manifest.json"
    if manifest.exists():
        man = json.loads(manifest.read_text(encoding="utf-8"))
        for name, expect in man.get("sha256_lf", {}).items():
            data = (RESULTS / name).read_bytes().replace(b"\r\n", b"\n")
            got = hashlib.sha256(data).hexdigest()
            if got != expect:
                fail(f"manifest.json 中 {name} 的 SHA-256 不符：{got} != {expect}")
        if man.get("rows", {}).get("runs.csv") != len(runs):
            fail("manifest.json 的 rows 与 runs.csv 行数不一致")
    else:
        fail("缺少 results/manifest.json")

    return runs, summary, best, run_map, sum_map, best_map


def paired_diff(run_map: dict, a: float, lam: int, b: int, b_star: int) -> dict:
    """按种子配对计算 T(b) − T(b_star)，返回均值、样本标准差、近似 95% 区间。"""
    ds = []
    for seed in sorted({k[3] for k in run_map if k[0] == a and k[1] == lam and k[2] == b}):
        x = run_map[(a, lam, b, seed)]["avg_total_time_s"]
        y = run_map[(a, lam, b_star, seed)]["avg_total_time_s"]
        ds.append(x - y)
    n = len(ds)
    mean = sum(ds) / n
    sd = st.stdev(ds)
    half = T_CRIT * sd / math.sqrt(n)
    return {"mean": mean, "sd": sd, "half": half, "lo": mean - half, "hi": mean + half, "n": n}


def draft_table(rel: str) -> str:
    return (
        f"% 草稿占位（{rel}）：实验数据尚未接入\n"
        "{\\centering\\small 草稿，实验待接入\\par}\n"
    )


def write(rel: str, text: str) -> None:
    path = GEN / rel
    path.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))


MACRO_EMPTY = "--"


def all_macro_names() -> list[str]:
    names: list[str] = []
    for L in "ABCDE":
        names += [f"TFour{L}", f"TEight{L}", f"Best{L}", f"BestT{L}", f"Diff{L}", f"DiffMag{L}",
                  f"DiffLo{L}", f"DiffHi{L}", f"DiffSd{L}"]
    for tag in ("C", "E"):
        for word in ("Four", "Eight", "Nine"):
            names += [f"Wait{tag}{word}", f"Merge{tag}{word}", f"Total{tag}{word}",
                      f"Thr{tag}{word}", f"Backlog{tag}{word}"]
    for tag in ("Zero", "Low", "Main", "High"):
        for L in "ABCDE":
            names += [f"Sens{tag}{L}", f"SensT{tag}{L}"]
    names += ["PairTotal", "PairNegCount", "PairNegSigCount", "FourIsBestCount",
              "PairNegAlpha", "PairNegRate", "PairNegB", "PairNegDiff", "PairNegLo", "PairNegHi",
              "FourMaxRate", "LaneCap", "NumRuns", "NumSummary", "NumBest",
              "FeasibleCheckCount", "ScenarioCount", "AZeroBestE", "AZeroTE"]
    return names


def build(cfg: dict, final: bool) -> int:
    GEN.mkdir(parents=True, exist_ok=True)
    table_files = ["tab-main.tex", "tab-detail.tex", "tab-ci.tex", "tab-sens.tex",
                   "tab-feasible.tex", "macros.tex", "status.tex"]
    have_data = all((RESULTS / n).exists() for n in ("runs.csv", "summary.csv", "best.csv"))

    if not have_data and not final:
        for name in table_files:
            if name == "status.tex":
                write(name, "\\draftmodetrue\n")
            elif name == "macros.tex":
                mlines = ["% 草稿占位：实验数据尚未接入，全部宏取占位值"]
                mlines += [f"\\newcommand{{\\{k}}}{{{MACRO_EMPTY}}}" for k in all_macro_names()]
                write(name, "\n".join(mlines) + "\n")
            else:
                write(name, draft_table(name))
        print("草稿模式：results/ 下正式 CSV 不完整，已写入占位表格（草稿，实验待接入）。")
        return 0

    runs, summary, best, run_map, sum_map, best_map = load_and_validate(cfg)

    if final:
        missing_figs = [f for f in FIGURE_FILES if not (FIGURES / f).exists() or (FIGURES / f).stat().st_size == 0]
        if missing_figs:
            fail("final 模式缺图：" + ", ".join("figures/" + f for f in missing_figs))

    main_alpha = cfg["alpha"]
    rates, alphas = cfg["rate_grid"], cfg["alpha_grid"]
    letters = "ABCDE"
    macros: dict[str, str] = {}

    # ---------- 主表情景 (α = main_alpha) ----------
    main_rows = []
    best_t: dict[int, float] = {}
    for lam in rates:
        b4, b8 = 4, 8
        s4, s8 = sum_map[(main_alpha, lam, b4)], sum_map[(main_alpha, lam, b8)]
        bk = best_map[(main_alpha, lam)]
        bs = bk["best_booths"]
        if bs is not None:
            best_t[lam] = sum_map[(main_alpha, lam, bs)]["avg_total_time_s"]
        main_rows.append((lam, s4, s8, bs))

    def mark(rec: dict) -> str:
        return fmt(rec["avg_total_time_s"]) + ("" if rec["feasible"] else "$^\\dagger$")

    lines = [r"\setlength{\tabcolsep}{3pt}", r"\begin{tabular}{rcccccl}", r"\toprule",
             r"$\lambda$（辆/小时） & $T(4)$（秒） & $T(8)$（秒） & 推荐扩窗 $B^\ast$ & $T(B^\ast)$（秒） & $T(4)-T(B^\ast)$（秒） & 结论 \\",
             r"\midrule"]
    for lam, s4, s8, bs in main_rows:
        e4 = sum_map[(main_alpha, lam, 4)]["feasible"]
        if bs is None:
            lines.append(f"{lam} & {mark(s4)} & {mark(s8)} & 无可行方案 & -- & -- & 全过载 $^\\dagger$ \\\\")
        else:
            tb = best_t[lam]
            if e4:
                d = s4["avg_total_time_s"] - tb
                cell = f"${d:+.3f}$"
                verdict = "扩窗更快"
            else:
                cell = "--"
                verdict = "4 窗过载 $^\\dagger$"
            lines.append(f"{lam} & {mark(s4)} & {mark(s8)} & {bs} & {fmt(tb)} & {cell} & {verdict} \\\\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    write("tab-main.tex", "\n".join(lines) + "\n")

    for i, lam in enumerate(rates):
        L = letters[i]
        s4, s8 = sum_map[(main_alpha, lam, 4)], sum_map[(main_alpha, lam, 8)]
        macros[f"TFour{L}"] = fmt(s4["avg_total_time_s"])
        macros[f"TEight{L}"] = fmt(s8["avg_total_time_s"])
        bs = best_map[(main_alpha, lam)]["best_booths"]
        if bs is None:
            for name in (f"Best{L}", f"BestT{L}", f"Diff{L}", f"DiffMag{L}"):
                macros[name] = MACRO_EMPTY
        else:
            macros[f"Best{L}"] = str(bs)
            macros[f"BestT{L}"] = fmt(best_t[lam])
            if s4["feasible"]:
                d = s4["avg_total_time_s"] - best_t[lam]
                macros[f"Diff{L}"] = f"{d:+.3f}"
                macros[f"DiffMag{L}"] = fmt(abs(d))
            else:
                macros[f"Diff{L}"] = MACRO_EMPTY
                macros[f"DiffMag{L}"] = MACRO_EMPTY

    # ---------- 逐窗口明细表：λ=1800 与 λ=3000 ----------
    detail_blocks = []
    for lam, title in ((1800, r"$\lambda=1800$ 辆/小时（主情景）"), (3000, r"$\lambda=3000$ 辆/小时（主情景）")):
        rows = []
        for b in cfg["booth_grid"]:
            rec = sum_map[(main_alpha, lam, b)]
            feas = "是" if rec["feasible"] else "否"
            rows.append(f"{b} & {fmt(rec['avg_wait_s'])} & {fmt(rec['avg_merge_delay_s'])} & "
                        f"{fmt(rec['avg_total_time_s'])} & {rec['throughput_vph']:.2f} & "
                        f"{rec['backlog']:.2f} & {feas} \\\\")
        detail_blocks.append((title, rows))
    dlines = [r"\setlength{\tabcolsep}{4pt}", r"\begin{tabular}{rcccccc}", r"\toprule",
              r"$B$ & 入口等待（秒） & 合流等待（秒） & 平均总时间（秒） & 吞吐量（辆/小时） & 期末积压（辆） & 理论可行 \\",
              r"\midrule"]
    for k, (title, rows) in enumerate(detail_blocks):
        if k:
            dlines.append(r"\midrule")
        dlines.append(f"\\multicolumn{{7}}{{l}}{{{title}}} \\\\")
        dlines += rows
    dlines += [r"\bottomrule", r"\end{tabular}"]
    write("tab-detail.tex", "\n".join(dlines) + "\n")

    for lam, tag in ((1800, "C"), (3000, "E")):
        for b in (4, 8, 9):
            rec = sum_map[(main_alpha, lam, b)]
            word = {4: "Four", 8: "Eight", 9: "Nine"}[b]
            macros[f"Wait{tag}{word}"] = fmt(rec["avg_wait_s"])
            macros[f"Merge{tag}{word}"] = fmt(rec["avg_merge_delay_s"])
            macros[f"Total{tag}{word}"] = fmt(rec["avg_total_time_s"])
            macros[f"Thr{tag}{word}"] = f"{rec['throughput_vph']:.2f}"
            macros[f"Backlog{tag}{word}"] = f"{rec['backlog']:.2f}"

    # ---------- 配对差与区间（主情景；4 窗与推荐扩窗） ----------
    ci_rows = []
    for lam, s4 in ((l, sum_map[(main_alpha, l, 4)]) for l in rates):
        bs = best_map[(main_alpha, lam)]["best_booths"]
        if bs is None or not s4["feasible"] or bs == 4:
            continue
        d = paired_diff(run_map, main_alpha, lam, 4, bs)
        ci_rows.append((lam, bs, d))
    clines = [r"\begin{tabular}{rcccc}", r"\toprule",
              r"$\lambda$（辆/小时） & $B^\ast$ & 配对差均值 $\bar d$（秒） & $s_d$（秒） & 近似 95\% 区间（秒） \\",
              r"\midrule"]
    for lam, bs, d in ci_rows:
        clines.append(f"{lam} & {bs} & ${d['mean']:+.3f}$ & {fmt(d['sd'])} & "
                      f"$[{fmt(d['lo'])},\\,{fmt(d['hi'])}]$ \\\\")
    clines += [r"\bottomrule", r"\end{tabular}"]
    write("tab-ci.tex", "\n".join(clines) + "\n")
    for lam, bs, d in ci_rows:
        L = letters[rates.index(lam)]
        macros[f"DiffLo{L}"] = f"{d['lo']:+.3f}".replace("-", "-")
        macros[f"DiffHi{L}"] = fmt(d["hi"])
        macros[f"DiffSd{L}"] = fmt(d["sd"])
    for lam in rates:
        L = letters[rates.index(lam)]
        macros.setdefault(f"DiffLo{L}", MACRO_EMPTY)
        macros.setdefault(f"DiffHi{L}", MACRO_EMPTY)
        macros.setdefault(f"DiffSd{L}", MACRO_EMPTY)

    # ---------- 4 窗 vs 各可行扩窗（全网格配对比较） ----------
    pair_total = 0
    neg_cases = []   # 4 窗均值快于某扩窗（T4 − TB < 0）
    for a in alphas:
        for lam in rates:
            if sum_map[(a, lam, 4)]["feasible"] != 1:
                continue
            t4 = sum_map[(a, lam, 4)]["avg_total_time_s"]
            for b in cfg["booth_grid"]:
                if b == 4 or sum_map[(a, lam, b)]["feasible"] != 1:
                    continue
                pair_total += 1
                d = paired_diff(run_map, a, lam, 4, b)
                if d["mean"] < 0:
                    neg_cases.append((a, lam, b, d))
    four_best_count = 0
    for a in alphas:
        for lam in rates:
            feas = [b for b in cfg["booth_grid"] if sum_map[(a, lam, b)]["feasible"] == 1]
            if not feas:
                continue
            pick = min(feas, key=lambda b: (sum_map[(a, lam, b)]["avg_total_time_s"], b))
            if pick == 4:
                four_best_count += 1
    macros["PairTotal"] = str(pair_total)
    macros["PairNegCount"] = str(len(neg_cases))
    macros["PairNegSigCount"] = str(sum(1 for *_, d in neg_cases if d["hi"] < 0))
    macros["FourIsBestCount"] = str(four_best_count)
    if neg_cases:
        a, lam, b, d = neg_cases[0]
        macros["PairNegAlpha"] = str(a)
        macros["PairNegRate"] = str(lam)
        macros["PairNegB"] = str(b)
        macros["PairNegDiff"] = f"{d['mean']:+.3f}"
        macros["PairNegLo"] = fmt(d["lo"])
        macros["PairNegHi"] = fmt(d["hi"])
    else:
        for name in ("PairNegAlpha", "PairNegRate", "PairNegB", "PairNegDiff", "PairNegLo", "PairNegHi"):
            macros[name] = MACRO_EMPTY

    # 4 窗可行的最大流量档（网格内）
    four_ok_rates = [lam for lam in rates if sum_map[(main_alpha, lam, 4)]["feasible"] == 1]
    macros["FourMaxRate"] = str(max(four_ok_rates)) if four_ok_rates else MACRO_EMPTY
    macros["LaneCap"] = str(3600 * cfg["lanes"] // cfg["service_time_s"])  # 4 窗入口能力 1440
    macros["NumRuns"] = str(len(runs))
    macros["NumSummary"] = str(len(summary))
    macros["NumBest"] = str(len(best))

    # ---------- 推荐窗口数敏感性表（α × λ） ----------
    slines = [r"\setlength{\tabcolsep}{5pt}", r"\begin{tabular}{rccccc}", r"\toprule",
              r"$\alpha$ & 900 & 1350 & 1800 & 2400 & 3000 \\", r"\midrule"]
    for a in alphas:
        cells = []
        for lam in rates:
            bk = best_map[(a, lam)]
            cells.append(str(bk["best_booths"]) if bk["status"] == "ok" else "无可行方案")
        name = f"${a}$" + ("（主情景）" if a == main_alpha else "")
        slines.append(f"{name} & " + " & ".join(cells) + r" \\")
    slines += [r"\bottomrule", r"\end{tabular}"]
    write("tab-sens.tex", "\n".join(slines) + "\n")
    for a in alphas:
        tag = {0: "Zero", 0.125: "Low", 0.25: "Main", 0.375: "High"}[a]
        for i, lam in enumerate(rates):
            bk = best_map[(a, lam)]
            macros[f"Sens{tag}{letters[i]}"] = str(bk["best_booths"]) if bk["status"] == "ok" else MACRO_EMPTY
            rec_t = sum_map[(a, lam, bk["best_booths"])]["avg_total_time_s"] if bk["status"] == "ok" else None
            macros[f"SensT{tag}{letters[i]}"] = fmt(rec_t) if rec_t is not None else MACRO_EMPTY
    macros["AZeroBestE"] = macros["SensZeroE"]
    macros["AZeroTE"] = macros["SensTZeroE"]

    # ---------- 理论可行集合核查表 ----------
    flines = [r"\setlength{\tabcolsep}{4pt}", r"\begin{tabular}{rrcclc}", r"\toprule",
              r"$\alpha$ & $\lambda$ & 入口下界 & 出口上界 & 理论可行集合 & 与汇总一致 \\",
              r"\midrule"]
    ok_all = 0
    for a in alphas:
        for lam in rates:
            af = alpha_frac(a)
            lower, upper, feas = theory_bounds(af, lam, cfg)
            ub = "无上界" if upper is None else f"$B\\le {upper}$"
            sset = ",".join(str(b) for b in cfg["booth_grid"] if sum_map[(a, lam, b)]["feasible"] == 1)
            tset = ",".join(str(b) for b in feas)
            same = "是" if sset == tset else "否"
            ok_all += sset == tset
            if not feas:
                fset = "无（空集）"
            elif feas == list(range(feas[0], feas[-1] + 1)) and len(feas) >= 3:
                fset = f"{feas[0]}--{feas[-1]}"
            else:
                fset = ",".join(map(str, feas))
            lower_cell = f"$B\\ge {lower}$" if lower <= cfg["booth_grid"][-1] else "无下界约束"
            flines.append(f"${a}$ & {lam} & {lower_cell} & {ub} & {fset} & {same} \\\\")
    flines += [r"\bottomrule", r"\end{tabular}"]
    write("tab-feasible.tex", "\n".join(flines) + "\n")
    macros["FeasibleCheckCount"] = str(ok_all)
    macros["ScenarioCount"] = str(len(alphas) * len(rates))

    # ---------- 状态与宏文件 ----------
    missing_macros = [k for k in all_macro_names() if k not in macros]
    if missing_macros:
        fail("内部错误：缺少宏定义 " + ", ".join(missing_macros))
    write("status.tex", "\\draftmodefalse\n")
    mlines = ["% 由 paper/build_tables.py 自动生成，请勿手改；数值来自 results/*.csv"]
    for k in sorted(macros):
        if not k.isalpha():
            fail(f"宏名含非法字符: {k}")
        mlines.append(f"\\newcommand{{\\{k}}}{{{macros[k]}}}")
    write("macros.tex", "\n".join(mlines) + "\n")

    # ---------- 控制台摘要 ----------
    print(f"校验通过：runs={len(runs)} summary={len(summary)} best={len(best)}；"
          f"理论可行集合与 summary 一致 {ok_all}/{len(alphas)*len(rates)}；"
          f"4 窗全局最优情景数 {four_best_count}/{len(alphas)*len(rates)}；"
          f"4 窗 vs 扩窗可行对 {pair_total} 对，4 窗更快 {len(neg_cases)} 对")
    for lam, s4, s8, bs in main_rows:
        if bs is not None:
            print(f"  α={main_alpha} λ={lam}: T4={fmt(s4['avg_total_time_s'])}{'' if s4['feasible'] else '(过载)'} "
                  f"T8={fmt(s8['avg_total_time_s'])} B*={bs} T*={fmt(best_t[lam])}")
        else:
            print(f"  α={main_alpha} λ={lam}: 无可行方案")
    for lam, bs, d in ci_rows:
        print(f"  CI λ={lam} B*= {bs}: T4-TB* = {d['mean']:+.3f} "
              f"sd={fmt(d['sd'])} [{fmt(d['lo'])}, {fmt(d['hi'])}]")
    print("已写入 paper/generated/：" + ", ".join(table_files))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--final", action="store_true", help="正式模式：缺数据/缺图/不一致均报错")
    ap.add_argument("--check", action="store_true", help="只校验并打印，不写文件")
    args = ap.parse_args()
    cfg = load_config()
    if args.check:
        runs, summary, best, run_map, sum_map, best_map = load_and_validate(cfg)
        print(f"OK runs={len(runs)} summary={len(summary)} best={len(best)}")
        return 0
    try:
        return build(cfg, args.final)
    except DataError as e:
        print(f"[build_tables] 错误：{e}", file=sys.stderr)
        if args.final:
            return 1
        # 草稿模式：数据存在但不一致也要显式失败，避免把错误数据写进占位
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
