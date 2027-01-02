# MCM 2005 B 高速公路收费站优化 · 启动与复现说明

本文档面向干净环境下的完整复现、交互网站启动、论文制图与中文论文编译。所有命令默认在仓库根目录执行，项目文件统一使用 UTF-8 编码。

> 声明：本项目所有实验数据均来自基于 `configs/default.json` 的教学情景仿真（固定进出口各 4 车道、预热 600 秒、观察窗 `[600, 4200)` 秒、20 次配对重复），未经真实收费站现场数据校准。

---

## 1. 环境准备

- **Python 版本**：Python 3.11（B 组仿真引擎仅依赖标准库；C 组网站与制图依赖 `Flask` 和 `matplotlib`）。
- **中文字体**（制图必需，`scripts/generate_figures.py` 启动时会严格检测，缺字会直接报错停止，不会输出方块字）：
  - **Windows**：系统自带 `Microsoft YaHei`（微软雅黑）或 `SimHei`（黑体），无需额外安装。
  - **macOS**：系统自带 `PingFang SC`。
  - **Linux**：请先安装思源黑体 / Noto CJK，例如 `sudo apt-get install -y fonts-noto-cjk`。
- **LaTeX 环境**（仅最终编译 A 组中文论文需要）：TeX Live / MiKTeX（含 `xelatex`、`ctex`、`latexmk` 及中文字体）。

### 创建虚拟环境并安装依赖

**Windows (PowerShell)：**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

> 若使用已有的 Conda Python 3.11 环境（如 `%USERPROFILE%\miniconda3\envs\py311\python.exe`），可将下文命令中的 `python` 替换为对应解释器路径。

**macOS / Linux：**

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

---

## 2. 一键全流程复现命令

以下命令应在仓库根目录依次执行（Windows 虚拟环境请用 `.\.venv\Scripts\python.exe` 替代 `python`）：

```bash
# 1. 安装依赖（自动引用 -r src/requirements.txt 以及 Flask、matplotlib）
python -m pip install -r requirements.txt

# 2. 运行 B 组仿真与正式数据单元测试
python -m unittest discover -s tests -v

# 3. 复跑全量批量实验（生成 3600 行 runs.csv、180 行 summary.csv、20 行 best.csv）
# 注意：该命令会覆盖 results/ 下正式数据；建议在干净临时副本中运行复现验证
python -m src.batch --config configs/default.json --full

# 4. 从正式 CSV 生成三张 300 dpi 论文图至 figures/
python scripts/generate_figures.py

# 5. 运行 C 组网站、接口与制图校验单元测试
python -m unittest discover -s web/tests -v

# 6. 启动本地交互式仿真网站（仅监听 127.0.0.1:5000，关闭 debug）
python -m web.app
```

可选核验（B 组独立交叉校验与扩展研究数据自检）：

```bash
python tests/crosscheck.py
python -m src.research --check
```

---

## 3. 本地交互网站使用与演示路线

运行 `python -m web.app` 后，在浏览器打开：

- **本地地址**：`http://127.0.0.1:5000`
- **特性**：静态资源完全本地化，无需联网、无需登录或数据库；窄屏设备自动切换为单列纵向滚动布局。
- **缺数据与演示模式**：
  - 若 `results/summary.csv` 或 `results/best.csv` 缺失，页面默认显示“等待实验数据”，接口返回 `503`。
  - 仅在显式开启测试模式（`python -m web.app --demo-mode` 或设置环境变量 `TOLL_DEMO_MODE=1`）时加载 `web/tests/fixtures/` 样例，并在页面顶部持续标明“演示数据”。

### 推荐答辩演示顺序

1. **默认主情景对比（`λ = 1800` 辆/小时，`α = 0.25`）**：
   - 点击快捷按钮 **`1800 · 4窗拥堵`**：观察 4 窗入口能力仅 `1440 < 1800` 导致入口排队持续溢出（20 次平均入口等待 `590.010 s`、总耗时 `601.187 s`、期末积压 `419.30` 辆，标记为过载）。
   - 切换 **`1800 · 8窗推荐`**：观察车流恢复通畅（20 次平均入口等待 `0.342 s`、合流等待 `0.817 s`、总耗时 `12.403 s`、期末积压 `6.40` 辆；单次回放种子 42 总耗时 `12.364 s`、积压 `6` 辆）。
2. **低峰与高峰切换**：将 `λ` 切到 `900` 辆/小时（推荐 6 窗，`11.422 s`），再切到 `2400` 辆/小时（推荐 8 窗，`15.080 s`），配合下方交互对比图和 9 行数据表说明“入口排队 vs 出口合流”的 U 形权衡。
3. **合流摩擦敏感性演示（`λ = 3000` 辆/小时）**：
   - 点击 **`3000 · α=0.25 全过载`**：说明为何全部候选窗口（4–12）均无长期可行解（推荐留空并展示原因）。
   - 点击 **`3000 · α=0 无摩擦`**：关闭额外合流惩罚后，推荐配置立刻变为 12 窗（`13.412 s`），直观体现模型对合流摩擦假设的敏感性。

---

## 4. 三张论文图产出清单

运行 `python scripts/generate_figures.py` 后，会在 `figures/` 下输出以下三张 300 dpi 白底中文 PNG（A 组在 `paper/` 下通过 `../figures/` 引用）：

| 文件路径 | 展示内容与口径 |
|---|---|
| `figures/total_time.png` | `α = 0.25` 下五档车流量（900–3000）的窗口数与平均总时间关系（全景对数轴 + 可行方案放大），单独标示过载点（`×`）与推荐 `B*`（`★`） |
| `figures/delay_split.png` | `α = 0.25` 下低峰（`λ = 900`）与高峰（`λ = 1800`）的 4 窗与 8 窗入口等待/合流等待分解（标题注明等待不含服务时间，含短时等待放大插图） |
| `figures/sensitivity.png` | 车流量 `λ` × 合流摩擦 `α` 的 20 格推荐窗口数热力图，无可行解以灰色斜线与文字标注 |

---

## 5. A 组合入后的中文论文编译

待 A 角色分支 `feature/paper` 合入 `main` 后，在仓库根目录依次执行以下命令生成正式表格并编译 `paper/main.pdf`：

```bash
# 1. 从正式 CSV 生成论文结果表
python paper/build_tables.py --final

# 2. 进入 paper 目录使用 XeLaTeX 编译中文 PDF
cd paper
latexmk -xelatex -interaction=nonstopmode -halt-on-error main.tex
```

编译完成后确认 `paper/main.pdf` 可正常打开、无缺图或未解析引用，且表中关键数值与 `results/summary.csv`、`results/best.csv` 及网站展示完全一致。
