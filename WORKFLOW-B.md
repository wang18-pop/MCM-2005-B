# B 工作流　离散事件仿真与实验

认领分支 feature/simulation。仅写 src/、tests/、results/。你是本角色的执行 Codex。阅读本文末尾约定、README.md、configs/default.json，核对 git status 和 git branch --show-current 后直接实现。分支不符先报告，不覆盖已有工作，按 AGENTS.md 和本次开工授权提交并交接。

开工先读 AGENTS.md。首次运行 python team.py start B。已有未提交工作时按续工规则处理。

## 交付目标

实现 src/engine.py、src/batch.py、src/__init__.py、src/requirements.txt、tests/ 和 results/。先交付最小可运行接口，再完成批量实验。推荐 Python 标准库 heapq、random、statistics、csv 与 unittest，可避免安装额外依赖。若未用第三方库，依赖文件只写注释。

## 第一阶段　两小时内交给 A 和 C 一个可核验样例

- [ ] 实现 simulate(config, trace=False)。拒绝非正流量、容量、收费时间、观察时长，拒绝负 α、负预热时间及 B<L。局部随机数生成器分离到达与服务样本，种子不能依赖 B 或 α。不要改变传入字典或全局随机状态。
- [ ] 按到达顺序，用最小堆维护每个窗口的下次空闲时间及编号。b=max(a,窗口空闲时刻)，c=b+收费时间。对全部收费完成事件按 (c,id) 排序后，d=max(c,上一车离开时刻)，e=d+3600/C(B)。再按 id 恢复输出。不要按入口顺序直接计算出口。
- [ ] random.expovariate 的参数是 λ/3600。对数正态的对数标准差为 sqrt(log(1+0.3²))，对数均值为 log(s)−σ²/2。到达时间从第一个随机间隔开始。观察窗无到达时明确报错，不伪造零等待。
- [ ] 从根目录运行以下约定命令。生成默认场景的 results/demo.json，内容为完整 simulate 返回对象，供 C 接口联调。通知 A、C 获取分支名与提交号。分支未合并前可通过 PR 下载样例，其他人不得重写正式结果。

```bash
python -m src.batch --config configs/default.json --demo
python -m unittest discover -s tests -v
python -m src.batch --config configs/default.json --full
```

## 第二阶段　跑实验和防止假结果

- [ ] 分离确定性调度函数，传入固定到达和服务样本做手算测试。L=B=1、出口容量 1800、α=0，两车到达 0 和 1 秒，服务各 3 秒，离开应为 5 和 8 秒。再测两窗口后到车辆先缴完费的情况。
- [ ] 覆盖固定种子复现、时间单调、每个窗口无重叠、车辆守恒、预热和截止边界、清空、无可行配置、精确相等容量判过载。检查相同种子改变 B 后各车到达和服务样本在浮点误差内相同。
- [ ] 全量命令按文末约定生成三个 CSV，顺序固定，先写临时文件再替换。逐场景运行，批量实验不保留所有车辆的轨迹。输出 results/manifest.json 记录配置、版本、命令、文件哈希和运行环境。不要将运行日期混入结果 CSV。
- [ ] 默认网格行数应为 3600、180、20，不含表头。按完整键查重，确认每组种子齐全，无 NaN、负等待、缺数据。理论独立检查，α=0.25 时 λ=1800、B=4 过载，B=8 可行。λ=3000 在本候选集下无可行解。发现不符先查实现。
- [ ] 在 results/verification.md 列出执行命令、运行耗时、通过及失败测试和上述场景的真实数值。报告最佳配置与 B=L 的差异，检查 α=0 对结论的影响。按开工授权优先完成本人 PR 交接，告知 A 和 C 读取哪个提交。不得手改 CSV 迎合预期。

## 第三阶段　独立复核

从最终 main 的全新副本重新执行测试和批量命令，比对 CSV 的哈希或数值。抽查 PDF 与网页使用同一行数据，差异只允许来自显示精度。将问题交还对应作者，报告验证结果。

正式数据合并后即通知下游。若最终 main 尚未完成，独立复核可稍后续工，不阻塞 C 和 A。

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
