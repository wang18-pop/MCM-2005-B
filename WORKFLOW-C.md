# C 工作流　交互式网站、论文制图与集成

认领分支 feature/web。只写 web/、scripts/、figures/、RUN.md、requirements.txt 和 .gitignore。你是本角色的执行 Codex，阅读文末约定、README.md、configs/default.json，核对 git status 和 git branch --show-current。分支不符先报告。不得改 B 的引擎和实验数据、A 的论文或公共配置。按 AGENTS.md 和本次开工授权提交并交接。

开工先读 AGENTS.md。首次运行 python team.py start C。已有未提交工作时按续工规则处理。

## 交付目标

实现 Flask 本地网站、Canvas 车辆回放、交互式对比图、三个论文 PNG 和一份从零启动说明。以离线可用为目标，静态资源本地化。无需登录、云部署或数据库。初次启动时显示当前数据来源、观察时段和假设。

## 第一阶段　不等待 B，先做完整交互

- [ ] 建 web/app.py、web/__init__.py、web/templates/、web/static/、web/tests/、scripts/generate_figures.py。根 requirements.txt 引用 -r src/requirements.txt 并列明 Flask 和 Matplotlib 等依赖。B 未交付前用 web/requirements.txt 安装网页端依赖，根文件也可引用它。
- [ ] 控制台支持切换车流量、窗口数、合流摩擦和播放速度，支持运行、暂停、重播及恢复默认。L 固定为 4，标清每个单位。推荐卡展示当前情景的可行性、最佳 B、与一车道一窗口的差异。无可行配置时给出过载原因，禁止硬选一个最小值。
- [ ] 先写接口适配器。临时测试数据仅放在 web/tests/fixtures/。缺真实结果时默认显示“等待实验数据”，只有显式测试模式可加载样例，界面持续显示“演示数据”。不得把测试数据写入 results 或论文图。
- [ ] 规划三个区域，分别为场景控制与推荐、入口至合流的车流动画、方案比较图与数据表。颜色与文字共同标注排队、收费、合流、驶离。手机可纵向滚动，桌面能同时看见参数和主要结果。

## 第二阶段　接入 B 后生成真实展示

- [ ] GET /api/summary 按 alpha 与 arrival_rate_vph 返回对应方案行和 best 记录。POST /api/simulate 仅接受默认网格内的参数，固定其余配置，调用 src.engine.simulate(config, trace=True)。不允许浏览器传文件路径或任意执行代码。错误输入返回 400，缺数据返回 503。仅监听 127.0.0.1，关闭 debug。
- [ ] 动画用事件时间戳决定各车所在阶段。保持时钟、窗口编号和出口放行次序一致。共用队列的车辆到开始服务后才进入具体窗口。用文字区分“单次回放，种子 42”和“20 次实验平均”。可对车辆抽样显示，但要标识抽样且汇总保留全量。
- [ ] 优先从 B 的 CSV 绘制以下三张 300 dpi PNG，中文字体可读，图例不遮挡。脚本启动时检查字体、字段、重复行和缺失场景。找不到中文字体就明确告知安装方法，不输出方块字。
  - total_time.png 展示 α=0.25 时各流量下 B 与平均总时间的关系。过载点单独标示。
  - delay_split.png 对照 B=4 与 B=8 在低峰和高峰的入口等待及合流等待。标题注明等待不包含服务时间。
  - sensitivity.png 以流量和 α 为两轴显示推荐 B，无可行解使用灰色和文字。
- [ ] 将图交 A，附具体参数、读数说明与 B 的数据提交号。网站对比表读取 CSV，禁止在 JavaScript 内另写一套最优判断。

## 第三阶段　交付与联调

在全新副本验证以下命令，写入 RUN.md。Windows 可用 py -3.11 -m venv .venv 创建环境，并用 .venv/Scripts/python.exe 替代 python。把缺失依赖、操作系统差异及 A 的论文编译方式写清。

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m src.batch --config configs/default.json --full
python scripts/generate_figures.py
python -m unittest discover -s web/tests -v
python -m web.app
```

- [ ] 在 http://127.0.0.1:5000 打开网页。实际操作参数、暂停、重播、刷新。检查 λ=1800 时切换 B=4 和 8 的状态变化，α=0.25、λ=3000 时应提示过载。测试错误参数、接口和窄屏布局。如无法打开浏览器，区分自动测试与尚待人工检查的项。
- [ ] 时间不足时先改为按网格读取预计算汇总和真实回放。预生成回放放 web/replays/，只提供已生成的情景。严禁拿同一段动画冒充多个情景。保留切换、回放、对比与推荐。
- [ ] 最终向组员报告本地网址、图表路径、已验证情景、未解决问题和复现命令。按 B、C、A 的顺序完成交接，确认源码包包含 PDF、图、数据和启动说明。

在临时克隆执行 --full，避免重写 B 的正式数据。RUN.md 写明最终合并 A 后的编译命令。

## 共同约定 v1.0

三份任务书末尾的约定相同。数值是教学情景假设，未用真实收费站数据校准。不得把仿真结果称为实测，不能为了得到某个最佳窗口数而改参数。

### 原题和研究范围

[COMAP 2005 年 B 题 Tollbooths](https://contest.comap.org/undergraduate/contests/mcm/contests/2005/problems/) 讨论固定车道数下收费窗口开多少合适。须明确最优标准，并专门回答每车道一个窗口何时优于或劣于增加窗口。入口和出口都有 L 条车道。原题没指定实际收费站配置，用所有 B>L 的候选逐一比较，另列 B=2L 为示例，避免把它说成行业标准。

### 统一模型

1. 车辆按泊松过程到达，车流量 λ 的单位为辆/小时。车间隔以秒计，均值 3600/λ。入口共用一条先到先服务队列，空出的窗口接下一辆。每车收费时间用对数正态分布，均值 s，变异系数 0.3。窗口编号从 1 起，优先选最早空闲的窗口，空闲时刻相同取小号。
2. 出口统一排队，按收费完成时间排序，同一时刻按车号排序。用单个等效通道表示 L 条出口车道的总放行能力。设 C₀ 为不受额外合流影响的总容量，C(B)=C₀/[1+α(B/L−1)]，每车放行占用 3600/C(B) 秒。α 表示额外合流摩擦。这个经验函数可能偏向小 B，务必比较 α=0 的结果。出口缓冲无限，不模拟排队倒灌阻塞收费窗口。
3. 每车记录到达 a、开始收费 b、结束收费 c、开始放行 d、离开 e。入口等待 b−a，合流等待 d−c，总时间 e−a，含收费与放行。校验 e−a=(b−a)+(c−b)+(d−c)+(e−d)。
4. 正式实验固定 L=4，B=4 至 12 的每个整数，λ 取 900、1350、1800、2400、3000。s=10 秒，C₀=3600 辆/小时。主实验 α=0.25，敏感性再取 0、0.125、0.375。每个组合做 20 次，种子 42 至 61。同一流量和种子预生成同一批到达与收费样本，供不同 B 和 α 配对比较。
5. 从空系统开始，前 600 秒预热，随后观察 3600 秒。停止到达后清空系统。等待和总时间统计观察窗 [600,4200) 内到达的车辆，含其清空阶段耗时。吞吐量按窗口内实际离开数折算，含预热期到达者。期末积压取 4200 秒前一刻仍在系统内的车辆数。过载时仅解释有限时段结果。
6. λ 严格小于 min(3600B/s, C(B)) 才算理论可行。在每个 λ、α 下选平均总时间最小的可行 B，精确相等取小 B。无可行解时保留该行，best_booths 留空并标明 overloaded。报告 B=L 对比最优扩窗方案的时间差和可行性，不能将不可行方案推荐为长期配置。所有比较限于给定候选集。

### 交接接口

Python 3.11，仓库根目录运行。所有文件使用 UTF-8、英文逗号和小数点。网页和论文共用下列数据。每行用 alpha、arrival_rate_vph、booths 辨识情景，重复实验再加 seed。

- B 提供 src/engine.py 的 simulate(config, trace=False)，输入为完整配置字典，单次运行使用标量字段。返回字典含 metrics 和 events。metrics 对应下方 runs.csv 一行，events 为按车号排列的数组，未请求时为空。每车字段为 id,booth,arrival_s,start_s,paid_s,merge_s,exit_s，均为原始仿真时钟。回放可从预热结束开始，保留跨窗车辆。
- B 提供以下文件。summary 对重复实验等权平均，sd_total_s 是 20 个单次均值的样本标准差。feasible 取 1 或 0。best 的 status 取 ok 或 overloaded。对比各方案时使用未四舍五入的值。

```text
results/runs.csv
alpha,arrival_rate_vph,booths,seed,avg_wait_s,avg_merge_delay_s,avg_total_time_s,throughput_vph,backlog
results/summary.csv
alpha,arrival_rate_vph,booths,avg_wait_s,avg_merge_delay_s,avg_total_time_s,throughput_vph,backlog,sd_total_s,feasible
results/best.csv
alpha,arrival_rate_vph,best_booths,status
```

- C 提供 figures/total_time.png、figures/delay_split.png、figures/sensitivity.png。A 从 paper/ 编译，使用 ../figures/ 引用图片。正式 CSV 只由 B 生成，图片只由 C 生成，A 不手填未经核验的结果。
- 各自提交所负责目录的依赖和运行说明。接口冲突在 GitHub Issue 记录字段、影响、提议和决定，由三人确认后统一变更。不要静默修改单位、公式、路径或默认参数。
