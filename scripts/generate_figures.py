"""从正式 summary.csv 和 best.csv 绘制三张论文图。仓库根目录运行。"""

import argparse
import csv
import io
import json
import math
import sys
import warnings
from itertools import product
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.batch import verify_manifest

import matplotlib

matplotlib.use("Agg")
from matplotlib import font_manager, pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
from matplotlib.ticker import NullFormatter, ScalarFormatter


FONTS = (
    "Microsoft YaHei", "SimHei", "DengXian", "PingFang SC", "Noto Sans CJK SC",
    "Source Han Sans SC", "WenQuanYi Micro Hei", "Noto Sans CJK JP",
)
FONT_HELP = (
    "找不到可完整显示图中文字的中文字体。请在 Windows 安装 Microsoft YaHei 或 SimHei，"
    "macOS 启用 PingFang SC，Linux 安装 Noto Sans CJK SC（fonts-noto-cjk），再重试。"
)
SUMMARY = (
    "alpha", "arrival_rate_vph", "booths", "avg_wait_s", "avg_merge_delay_s",
    "avg_total_time_s", "throughput_vph", "backlog", "sd_total_s", "feasible",
)
BEST = ("alpha", "arrival_rate_vph", "best_booths", "status")
INK, MUTED, GRID = "#162F46", "#465E72", "#DCE4EB"
BLUE, TEAL, ALERT = "#1767A3", "#087F77", "#BE432F"
COLORS = {900: BLUE, 1350: TEAL, 1800: "#76499B", 2400: "#C15D08", 3000: ALERT}


def configure_style(requested):
    # 显式指定时只尝试该字体，防止自动回退掩盖缺字。
    for name in [requested] if requested is not None else FONTS:
        try:
            path = font_manager.findfont(
                font_manager.FontProperties(family=[name]), fallback_to_default=False
            )
            face = font_manager.get_font(path)
        except (ValueError, OSError, RuntimeError):
            continue
        if all(face.get_char_index(ord(c)) for c in "收费窗口车流量合流等待时间过载推荐方案αλ×→·"):
            break
    else:
        raise ValueError(FONT_HELP)
    plt.rcParams.update({
        "font.family": [name], "font.size": 10, "axes.unicode_minus": False,
        "figure.facecolor": "white", "axes.facecolor": "white", "savefig.dpi": 300,
        "text.color": INK, "axes.labelcolor": INK, "axes.labelsize": 11,
        "axes.labelpad": 7, "axes.edgecolor": "#9AABBA", "axes.linewidth": 0.8,
        "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True,
        "axes.titlesize": 12, "axes.titlepad": 11, "axes.titleweight": "bold",
        "xtick.color": MUTED, "ytick.color": MUTED, "grid.color": GRID,
        "grid.linewidth": 0.7, "legend.frameon": False, "hatch.linewidth": 0.7,
    })


def read_config(path):
    cfg = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(cfg, dict):
        raise ValueError(f"{path} 必须为 JSON 对象")
    for key in ("lanes", "service_time_s", "merge_capacity_vph", "alpha", "repeats"):
        value = cfg.get(key)
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"{path} 中 {key} 必须为有限正数")
    if cfg["lanes"] != 4 or cfg["alpha"] != 0.25 or not float(cfg["repeats"]).is_integer():
        raise ValueError("论文图要求 lanes=4、alpha=0.25，repeats 为正整数")
    # 固定论文实验设计，避免配置和 CSV 同时缺一档仍通过覆盖检查。
    for key, expected in (
        ("alpha_grid", [0, 0.125, 0.25, 0.375]),
        ("rate_grid", list(COLORS)),
        ("booth_grid", list(range(4, 13))),
    ):
        grid = cfg.get(key)
        if (not isinstance(grid, list)
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in grid)
                or sorted(grid) != expected):
            raise ValueError(f"{path} 中 {key} 应完整包含 {expected}，且不得重复")
        cfg[key] = sorted(grid)
    return cfg


def read_rows(path, columns, expected):
    records = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        header = reader.fieldnames or []
        missing = set(columns) - set(header)
        if missing or len(set(header)) != len(header):
            raise ValueError(f"{path} 表头重复或缺少必需列 {sorted(missing)}")
        for row in reader:
            where = f"{path} 第 {reader.line_num} 行"
            if None in row or None in row.values():
                raise ValueError(f"{where} 列数与表头不符")
            if "status" in columns:
                if row["status"] not in ("ok", "overloaded"):
                    raise ValueError(f"{where} status 必须为 ok 或 overloaded")
                if row["status"] == "overloaded" and row["best_booths"] != "":
                    raise ValueError(f"{where} overloaded 时 best_booths 必须为空")
            elif row["feasible"] not in ("0", "1"):
                raise ValueError(f"{where} feasible 必须为 0 或 1")
            for field in columns:
                if field == "status" or (field == "best_booths" and row["status"] == "overloaded"):
                    continue
                try:
                    value = float(row[field])
                except ValueError:
                    raise ValueError(f"{where} {field} 为空或不是数值") from None
                if not math.isfinite(value):
                    raise ValueError(f"{where} {field} 必须为有限实数")
                row[field] = value
            key = (row["alpha"], row["arrival_rate_vph"])
            if "booths" in columns:
                key += (row["booths"],)
                if row["avg_total_time_s"] <= 0:
                    raise ValueError(f"{where} 对数轴要求 avg_total_time_s 大于零")
            if key in records:
                raise ValueError(f"{where} 重复情景 {key}")
            if key not in expected:
                raise ValueError(f"{where} 情景超出配置网格 {key}")
            records[key] = row
    missing = expected - records.keys()
    if missing:
        raise ValueError(f"{path} 缺失 {len(missing)} 个情景，例如 {min(missing)}")
    return records


def read_results(directory, cfg):
    alphas, rates, booths = cfg["alpha_grid"], cfg["rate_grid"], cfg["booth_grid"]
    summary = read_rows(directory / "summary.csv", SUMMARY, set(product(alphas, rates, booths)))
    best = read_rows(directory / "best.csv", BEST, set(product(alphas, rates)))
    recommendations = {}
    for key, row in best.items():
        if row["status"] == "overloaded":
            if any(summary[*key, b]["feasible"] for b in booths):
                raise ValueError(f"best.csv {key} 标为 overloaded，但 summary.csv 有可行方案")
            recommendations[key] = None
        else:
            b = row["best_booths"]
            if b not in booths or not summary[*key, b]["feasible"]:
                raise ValueError(f"best.csv {key} 的 best_booths={b:g} 超出网格或不可行")
            recommendations[key] = int(b)
    return summary, recommendations


def total_time(cfg, summary, best):
    alpha, booths = cfg["alpha"], cfg["booth_grid"]
    fig, (full, zoom) = plt.subplots(1, 2, figsize=(13, 5.4))
    fig.subplots_adjust(left=0.072, right=0.98, bottom=0.233, top=0.80, wspace=0.19)
    fig.suptitle(f"不同车流量下的平均总时间与推荐窗口数（α = {alpha:g}）",
                 y=0.974, fontsize=16, weight="bold")
    full.set_title("(a)  全部方案 · 对数纵轴", loc="left")
    zoom.set_title("(b)  可行方案放大 · 线性纵轴", loc="left")
    for ax in (full, zoom):
        ax.set(xlabel="收费窗口数 B（窗）", ylabel="平均总时间（秒）",
               xticks=booths, xlim=(3.65, 12.35))
        ax.grid(axis="y")
    full.set_yscale("log")
    full.set_ylim(9, 3400)
    full.set_yticks([10, 20, 50, 100, 300, 1000, 3000])
    full.yaxis.set_major_formatter(ScalarFormatter())
    full.yaxis.set_minor_formatter(NullFormatter())
    zoom.set(ylim=(10, 30), yticks=range(10, 31, 5))
    # 主情景标注锚点使用数据坐标，星号位置和读数始终取自两张正式表。
    anchors = {900: (5.48, 18.3), 1350: (6.18, 22.8), 1800: (10.9, 16.2),
               2400: (8.65, 22.3), 3000: (10.6, 27.7)}
    legend = []
    for rate in cfg["rate_grid"]:
        color = COLORS[rate]
        rows = [summary[alpha, rate, b] for b in booths]
        times = [row["avg_total_time_s"] for row in rows]
        ok = [bool(row["feasible"]) for row in rows]
        # 只要一端过载就画虚线，避免实线越过不可行区间。
        for i in range(len(booths) - 1):
            if not (ok[i] and ok[i+1]):
                full.plot(booths[i:i+2], times[i:i+2], "--", lw=1.4, color=color, alpha=0.7)
        full.plot(booths, [math.nan if f else t for t, f in zip(times, ok)],
                  ls="none", marker="x", ms=7, mew=1.8, color=color, zorder=3)
        feasible = [t if f else math.nan for t, f in zip(times, ok)]
        for ax in (full, zoom):
            ax.plot(booths, feasible, "o-", color=color, lw=1.7,
                    ms=4 if ax is full else 5, mec="white", mew=0.45)
        b = best[alpha, rate]
        legend.append(Line2D([], [], color=color, lw=2.2, ls="-" if b else "--",
                             label=f"λ = {rate:g}"))
        if b is None:
            zoom.text(0.97, 0.95, f"λ = {rate:g} 辆/小时无可行方案", transform=zoom.transAxes,
                      ha="right", va="top", color=MUTED, fontsize=9.5,
                      bbox=dict(boxstyle="round,pad=0.35", fc="#F1F4F7", ec="none"))
            continue
        t = summary[alpha, rate, b]["avg_total_time_s"]
        for ax in (full, zoom):
            ax.plot(b, t, "*", ms=11 if ax is full else 14, color=color,
                    mec="white", mew=0.65, zorder=5)
        zoom.annotate(f"{rate:g} → {b} 窗\n{t:.3f} s", xy=(b, t), xytext=anchors[rate],
                      ha="center", va="center", color=color, fontsize=9.5, weight="bold",
                      arrowprops=dict(arrowstyle="->", color=color, lw=1, shrinkB=6,
                                      connectionstyle="arc3,rad=0.32" if rate == 900 else "arc3,rad=0.10"),
                      bbox=dict(fc="white", ec="none", pad=1))
    legend.extend([
        Line2D([], [], color=INK, marker="o", ms=5, label="可行方案"),
        Line2D([], [], color=INK, marker="*", ls="none", ms=12, label="推荐 B*"),
        Line2D([], [], color=ALERT, marker="x", mew=1.6, ls="--",
               label="过载方案（理论不可行，有限时段统计）"),
    ])
    fig.legend(handles=legend, loc="lower center", bbox_to_anchor=(0.5, 0.012),
               ncol=len(legend), columnspacing=1.35, handlelength=1.9, handletextpad=0.55)
    return fig


def delay_split(cfg, summary, best):
    alpha = cfg["alpha"]
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.2))
    fig.subplots_adjust(left=0.072, right=0.98, top=0.79, bottom=0.20, wspace=0.20)
    fig.suptitle(f"低峰与高峰下 4 窗与 8 窗的等待时间分解（α = {alpha:g}，等待不含服务时间）",
                 fontsize=15, weight="bold", y=0.97)
    fields = ("avg_wait_s", "avg_merge_delay_s")
    for ax, rate, title, ymax in zip(axes, (900, 1800), ("(a)  低峰", "(b)  高峰"), (1.55, 720)):
        rows = [summary[alpha, rate, b] for b in (4, 8)]
        states = ["过载" if not row["feasible"] else "推荐" if best[alpha, rate] == b else "可行"
                  for row, b in zip(rows, (4, 8))]
        caption = "均可行" if states == ["可行"] * 2 else f"4 窗{states[0]}，8 窗{states[1]}"
        ax.set_title(f"{title}   λ = {rate} 辆/小时 · {caption}", loc="left")
        ax.set(xlim=(-0.55, 1.55), ylim=(0, ymax), ylabel="平均等待时间（秒）")
        ax.set_xticks([0, 1], ["4 窗（每车道一窗）", "8 窗（双倍窗口）"])
        ax.set_yticks([i * 0.25 for i in range(7)] if rate == 900 else range(0, 721, 120))
        ax.grid(axis="y")
        for i, row in enumerate(rows):
            for j, field in enumerate(fields):
                overload = not row["feasible"] and j == 0
                color = ALERT if overload else (BLUE, TEAL)[j]
                bars = ax.bar(i + (j - 0.5) * 0.34, row[field], 0.30, color=color,
                              hatch="///" if overload else None, edgecolor="white", lw=0)
                label = f"{row[field]:.3f}" + ("（过载）" if overload else "")
                ax.bar_label(bars, labels=[label], padding=5, color=color, weight="bold")

    high = axes[1]
    detail = high.inset_axes([0.43, 0.32, 0.535, 0.63])
    for spine in detail.spines.values():
        spine.set_visible(True)
        spine.set_color("#74899C")
    detail.set(ylim=(0, 1.15), yticks=[0, 0.25, 0.50, 0.75, 1])
    detail.grid(axis="y")
    detail.tick_params(labelsize=8.5, length=2)
    detail.text(0.5, 0.955, "短时等待放大（秒）", transform=detail.transAxes,
                ha="center", va="top", weight="bold", fontsize=9.5)
    values = [summary[alpha, 1800, 4][fields[1]],
              *[summary[alpha, 1800, 8][field] for field in fields]]
    bars = detail.bar(range(3), values, width=0.54, color=[TEAL, BLUE, TEAL])
    detail.set_xticks(range(3), ["4 窗合流", "8 窗入口", "8 窗合流"])
    detail.bar_label(bars, fmt="%.3f", padding=3, fontsize=9, weight="bold")
    fig.legend(handles=[Patch(color=BLUE, label="入口等待"), Patch(color=TEAL, label="合流等待"),
                        Patch(facecolor=ALERT, hatch="///", edgecolor="white", label="入口过载")],
               loc="lower center", bbox_to_anchor=(0.275, 0.025), ncol=3, handlelength=1.6)
    capacity = 4 * 3600 / cfg["service_time_s"]
    if not summary[alpha, 1800, 4]["feasible"] and capacity < 1800:
        fig.text(0.773, 0.068, f"4 窗收费能力 {capacity:g} < 1800，属有限时段过载统计",
                 ha="center", va="center", color=ALERT, fontsize=10.5)
    return fig


def sensitivity(cfg, summary, best):
    alphas, rates = cfg["alpha_grid"], cfg["rate_grid"]
    fig, ax = plt.subplots(figsize=(9.6, 5.2))
    fig.subplots_adjust(left=0.158, right=0.887, top=0.835, bottom=0.219)
    fig.suptitle("不同车流量与合流摩擦下的推荐窗口数及平均总时间",
                 y=0.959, fontsize=15, weight="bold")
    matrix = [[best[a, r] or math.nan for r in rates] for a in alphas]
    heat = ax.imshow(matrix, cmap="YlGnBu", vmin=4, vmax=12, aspect="auto", interpolation="none")
    cb = fig.colorbar(heat, ax=ax, pad=0.035, fraction=0.036, ticks=range(4, 13))
    cb.set_label("推荐收费窗口数 B*", labelpad=10)
    cb.outline.set_visible(False)
    ax.set_xticks(range(len(rates)), [f"{r:g}" for r in rates])
    ax.set_yticks(range(len(alphas)), [
        f"{a:g} (主情景)" if a == cfg["alpha"] else f"{a:g}" for a in alphas
    ])
    ax.set(xlabel="车流量 λ（辆/小时）", ylabel="合流摩擦系数 α")
    ax.tick_params(length=0, pad=8)
    ax.spines[:].set_visible(False)
    for i, a in enumerate(alphas):
        for j, r in enumerate(rates):
            b = best[a, r]
            if b is None:
                ax.add_patch(Rectangle((j-0.5, i-0.5), 1, 1, fc="#D1D5DB", ec="#ADB7C2",
                                       hatch="///", lw=0))
                label, value, color = "无可行解", "(过载)", INK
            else:
                label = f"B* = {b} 窗"
                value = f"{summary[a, r, b]['avg_total_time_s']:.2f} s"
                red, green, blue, _ = heat.cmap(heat.norm(b))
                luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
                color = "#061B2C" if luminance > 0.46 else "white"
            ax.add_patch(Rectangle((j-0.5, i-0.5), 1, 1, fc="none", ec="white", lw=1.6))
            ax.text(j, i-0.145, label, ha="center", va="center", color=color,
                    fontsize=11.5, weight="bold")
            ax.text(j, i+0.165, value, ha="center", va="center", color=color, fontsize=10)
    fig.text(0.5, 0.045,
             f"固定 L = {cfg['lanes']:g} 车道，s = {cfg['service_time_s']:g} s，"
             f"$C_0$ = {cfg['merge_capacity_vph']:g} 辆/小时，"
             f"{cfg['repeats']:g} 次配对仿真均值（教学情景，未实测校准）",
             ha="center", color=MUTED, fontsize=9.5)
    return fig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/default.json"))
    parser.add_argument("--results-dir", type=Path, default=Path("results"))
    parser.add_argument("--output-dir", type=Path, default=Path("figures"))
    parser.add_argument("--font-name", help="只使用指定字体，缺字时停止")
    args = parser.parse_args()
    try:
        configure_style(args.font_name)
        cfg = read_config(args.config)
        summary, best = read_results(args.results_dir, cfg)
        verify_manifest(args.results_dir, cfg)
        # 全部渲染成功后再落盘，后两张图缺字时也不会留下部分结果。
        images = {}
        with warnings.catch_warnings():
            warnings.filterwarnings("error", message="Glyph .* missing from font")
            for plot in (total_time, delay_split, sensitivity):
                fig = plot(cfg, summary, best)
                with io.BytesIO() as buffer:
                    fig.savefig(buffer, format="png", dpi=300, facecolor="white")
                    images[plot.__name__ + ".png"] = buffer.getvalue()
                plt.close(fig)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        for filename, data in images.items():
            path = args.output_dir / filename
            path.write_bytes(data)
            print(f"{path}  300 dpi  {len(data):,} bytes")
    except UserWarning as exc:
        print(f"制图失败：{FONT_HELP} ({exc})", file=sys.stderr)
        return 1
    except (OSError, ValueError, OverflowError, csv.Error) as exc:
        print(f"制图失败：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
