# 三个 Codex 的仓库约定

每个会话只认领一个角色。具体授权以当前用户发送的开工提示词为准。所有人先读 README.md、configs/default.json 和对应的 WORKFLOW。team.py 只做分支准备和文件检查，不会提交、推送、创建 PR 或合并。项目文件以 UTF-8 保存，根目录执行命令，Windows 可把 python 换成 py -3.11。

## 启动和交接

1. 核实当前目录是本项目，检查 git status、git remote -v 与 git branch --show-current。确认 origin 是团队指定仓库，别把凭据贴到聊天。检查 git 身份、GitHub 连接及写权限，使用已登录的 GitHub 工具或 gh。依赖不齐先做独立部分。不要将口令、令牌写入仓库。
2. 以下 R 代入本人字母。运行 python team.py start R，程序会从 origin/main 创建对应分支，已存在则切换。先核对本人分支是否落后于远端同名分支，必要时只做快进同步。恢复会话已有本地工作时用 python team.py status R 核验，保留现有改动。每个会话用独立克隆，不能在同一工作目录反复切分支。
3. A 只写 paper/，B 只写 src/、tests/、results/，C 只写 web/、scripts/、figures/、RUN.md、requirements.txt 和 .gitignore。可读取其他人的产物。在临时副本中复跑可能覆盖他人成果的命令。公共文件保持不变。不要把缓存、虚拟环境、凭据、草稿占位输出、临时日志纳入提交。
4. 完成独立阶段后检查实际差异，仅 git add 本人具体路径，再运行 python team.py staged R、git diff --cached --stat 并检查暂存内容。确认无误后 git commit，git push -u origin HEAD 到本人分支。B 优先推送能运行的样例。中间提交不能当成完成信号。
5. 持续交接顺序为 B、C、A。B 无前置依赖。C 需要 B 的正式结果，A 在 B 到位后生成表格，在 C 到位后编译正式 PDF。每次先 git fetch origin，再运行 python team.py status R。工具只显示文件是否存在，还要确认 PR 已合并、测试和数据有效。工作区干净才运行 git merge --no-edit origin/main，不能合并别人的未验收分支。冲突时停止合并并报告冲突文件，禁止硬重置、强推及绕开分支保护。
6. 上游未就绪时先完成其余事项。会话允许运行期间每隔约 3 分钟检查一次，等待最长 30 分钟后报告最后提交、缺少的文件和恢复命令。会话结束不会自动唤醒。组员可把开工提示词里的续工段发回原会话。
7. 按任务书实测后，提交最终文件，重新 fetch 并同步，运行 python team.py ready R，核验完整 diff 后推送。在已获用户授权时创建或更新本人分支到 main 的 PR，正文列明测试命令、实际结果、依赖提交号与未验证部分。禁止直接推 main。只在依赖已合入、检查通过、无冲突、仓库允许且用户明确授权时合并自己的 PR。若要求他人批准，请保留 PR 并报告链接，不能自行代签。若 gh 不可用，可用已授权的 GitHub 连接。无远程权限时交付本地提交号及待操作步骤。
8. 最终 main 由 A 在干净临时目录检查。确认 PDF 可打开、图表存在、三表行数正确、启动说明可用和网页可启动。用 git archive --format=zip -o ../MCM-2005-B-delivery.zip origin/main 在仓库外打包，另取 paper/main.pdf。不得自动对外提交或发布。报告包路径及 main 提交号。其他成员已经离线时由 A 执行最后检查，避免等待已结束的会话。
