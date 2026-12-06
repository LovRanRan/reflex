---
project: reflex
phase: validation
status: planning
created: 2026-11-29
validation_deadline: 2026-12-13
---
# Reflex — Progress Tracker

> 单文件进度板：Dashboard + Roadmap + 实验数据 + 决策 + Logs
> 方案准绳：`docs/REFLEX_V0.3.md`（本文件只记进度，不重复方案）
> Owner：Haichuan · Start：2026-11-29

---

## 📌 一句话

Windows 桌面上开源、模型无关的「技能编译与带检查重放」层：AI 探索一次 → 编译成带检查点的技能 → 之后本地重放、零模型调用 → 对不上才交回 AI。

**新方向（2026-12-04）**：给 computer / browser use 装一个「自动驾驶层」——模型一次规划多步并写出每步的预期状态，本地按结构化界面（DOM / UIA）校验、连续执行，只在意外时才调用模型；成功的计划自动编译成技能（即上面的重放层）。目标是**没见过的任务第一次做也更快**。主攻 browser use，桌面作泛化证明；按 project（作品集）做，不做产品化。

**成功判定**
- [x] 验证期 go（简历版）：热重放 ≥5× ✅、成功率不降 ✅ — 2026-11-30
- [ ] 用户版 go：≥2 个愿意试用的信号（访谈 / 发帖回复 / 问卷，挪到用户版开工前）
- [ ] 简历版：5–10 任务 Benchmark + 公开 repo + README demo
- [ ] 用户版：`pip install` 可用 + MCP server + 首批外部用户

---

## 🔒 Core Principles

1. **Don't think twice.** 同一工作流第二次起不调用模型；能本地验证的不交给模型。
2. **Verify every step.** 每步执行前后都校验状态，对不上就停、交回 AI（「回退」= 交回 AI，不是撤销操作），绝不盲点。
3. **Reuse the commodity, own the differentiator.** 底层用 Cua Driver；精力只花在编译、重放、回退、Benchmark。
4. **Numbers or it didn't happen.** 所有性能结论来自可复现实验，失败数据同样记录。

---

## 🚪 New Chat Pickup Protocol

1. **Dashboard** → 当前状态 / blocker / next action
2. **Roadmap** → 下一个 `[ ]` 或 `[/]`
3. **Logs 最近 3 条** → 上次做了什么、卡在哪
4. 需要方案细节时才读 `docs/REFLEX_V0.3.md`

## 🔄 Update Protocol

每次有进度变化：
1. **Logs** 追加一条（倒序，最新在上）
2. **Dashboard** 同步
3. **Roadmap** 勾选：`[x]` + 日期；进行中用 `[/]`
4. 有实验结果 → 填 **Experiments**；有方向性决定 → 填 **Decisions**
5. **最后才 commit + push**：progress.md 的改动与对应代码放在同一个提交里（先改 progress，再提交）

## ✍️ Ownership Protocol

| 内容 | 主导 |
|---|---|
| 架构、模块边界、技能格式、重放/回退逻辑、测试设计、Benchmark 设计、README/面试解释 | **Haichuan**（AI 可提方案，Haichuan 拍板） |
| 样板代码、局部实现、debug、测试补全、安装脚本、文档整理 | AI 辅助，Haichuan 审 |

- 每个核心模块完成后，Haichuan 能口头讲清：输入、输出、失败情况、取舍 → 才算完成。
- 讲代码时：切小块，一次一块，先语法后作用，每块确认看懂再继续。

---

## 📊 Dashboard

| Field | Value |
|---|---|
| **Current Phase** | 简历版 ✅ · 用户版 ①② 基本完成 → **预测执行（主攻 browser use，2026-12-04 转向）** |
| **Overall** | 文档 3/3 ✅ · 验证期 ✅（简历版 Go） · 简历版 9/11（⑥ 后推不计） · 用户版 1/9 · 已花 API ≈ $22.3 |
| **Blocker** | 无（API key 从 Windows 用户环境变量读到；余额 $9.03 + 赠送额度 $96.54，**赠送额度 2026-12-13 到期**，正式跑要在这之前） |
| **Last Activity** | 2026-12-06 · 4.⑤ 正式跑 v1 → 修三处（P3 判分、驱动等页面稳定、结构化输出 + note）→ v2：伪标记 0、旧表格多发货消失，但 note 不进历史导致「看完就忘」绕圈，R 对 B1 调用 0.66 ❌ / 耗时 1.08 ❌ / 成功 +4 pp ✅ |
| **Next Action** | Haichuan 定：模型怎么记住看过的内容（BENCH_WEB §7.2 末尾；推荐 note 进历史）→ 跑 v3（约 $6.3，12-13 前）→ ⑥。待审：DESIGN_PREDICTIVE §5 细则 1–21、BENCH_WEB §7 / §7.1 / §7.2。可顺手：PyPI 发布（需 Haichuan 账号 + token） |

---

## 🗺️ Roadmap

### 0. 规划 ✅
- [x] V0.1.1 讨论档案 ✅ 2026-11-29
- [x] V0.2 竞品调查 ✅ 2026-11-29
- [x] V0.3 定位与方案 ✅ 2026-11-29

### 1. 验证期（2 周，截止 2026-12-13）

**Week 1 — 环境 + 冷启动基线**
- [x] 记录机器参数（Windows 版本、分辨率、DPI、GPU）→ `docs/machine.md` ✅ 2026-11-29
- [x] 安装 Python、Git、venv；初始化本地 git repo + `pyproject.toml` ✅ 2026-11-29
- [x] 安装 Cua Driver，跑通 hello world（计算器 6×7=42，UIA 点击 + 快照验证）✅ 2026-11-29
- [x] 配置 Claude API Key（Haichuan 本人设置，30 天过期；余额 $14.02 + 关闭自动充值作上限）✅ 2026-11-29
- [x] 最小 agent 循环：Claude computer toolset + mss/pyautogui（经典截图基线）✅ 2026-11-30
- [x] 选定 3 个重复任务，写任务定义与成功判定（T1 Notepad 保存 / T2 Explorer 改名移动 / T3 计算器→Notepad）✅ 2026-11-30
- [x] 每个任务冷启动跑 3 次，记录耗时 / 调用次数 / 成本 / 成功率 — 正式基线 v2（9/9）✅ 2026-11-30

**Week 2 — 最小重放 + 访谈**
- [/] 设计文档：技能格式 + 重放算法（Haichuan 写）→ `docs/DESIGN_SKILL_REPLAY.md` — v1 D1–D12 ✅，Haichuan 已通读；口头检查（3 题）待补后勾选
- [x] 录制：从冷启动轨迹提取步骤 + UIA 目标 — `reflex/recorder.py` + `bench.py --record`；Sonnet ×3 9/9 ✅ 2026-11-30
- [x] 编译：参数化 + pre/post 谓词 — `reflex/compiler.py` + `scripts/compile_skill.py` ✅ 2026-11-30
- [x] 带检查重放：逐步校验，失败即停 — `reflex/replay.py` + `scripts/replay.py` ✅ 2026-11-30
- [x] 3 个任务热重放各 5 次，对比冷启动 — 15/15；vs 基线 v3：T1 6.0× / T2 7.7× / T3 13.2×，总耗时 9.1× ✅ 2026-11-30
- [~] 5 位开发者访谈 → 挪到用户版门槛（2026-11-30 决策）
- [x] **Go / No-Go 决策**：简历版 Go ✅ 2026-11-30（技术条件达成；市场验证挪到用户版前）

### 2. 简历版（+2–4 周）— 顺序按「撑起 Benchmark + README」排（2026-11-30）
- [x] 失配回退：单步交回 Claude + 技能修复 — D22–D28；实测 rename 3/3、exists 3/3，候选 6/6 转正 ✅ 2026-11-30
- [x] ① 轨迹自动清理 — D29–D33；T1 与人工版一致（14→5），T2 步数一致（46→20），均 3/3；T3 推到 ③ ✅ 2026-11-30
- [x] ② 超时自适应 — D34–D35；回归 15/15 无误判；回退 exists 9.1→7.5 s、rename 10.7→12.0 s（换稳定性）✅ 2026-11-30
- [x] ③ 参数扩展 + 读屏取值 — D36–D38；新参数 9/9，T3 自动清理 20→12 与人工等价（D33 完成）✅ 2026-12-01
- [x] ③ 全后台 — D39–D42；三任务前台键盘步 → 0，15/15；回退两场景 6/6 ✅ 2026-12-01
- [x] ④ 扰动测试 + 可选步 — D43–D47；弹窗 / 平移 / 缩小 / 边界全过，可选步 9/9，同时打字 T1、T3 0 丢、T2 0–1 丢（焦点归还）；语言未测 ✅ 2026-12-01
- [x] ⑤ 5–10 任务 Benchmark + 分析脚本 — D48–D51；6 任务，热 30/30、合计 6.9×；`scripts/report.py` ✅ 2026-12-01
- [x] ⑤ README（demo GIF + 数据表 + 架构图）— 英文；`docs/demo.gif`（T3 后台跑 + 用户同时打字）；数字全部对照 `REPORT.md` ✅ 2026-12-01
- [x] ⑤ repo 转 Public — secret scan 通过；V0.1 §18 从全部历史移除；Apache-2.0 + LICENSE；https://github.com/LovRanRan/reflex ✅ 2026-12-01
- [~] ⑤ 收集试用信号（搁置 2026-12-03，挪到用户版 ④）：发帖（r/ClaudeAI、r/LocalLLaMA、Cua / browser-use Discord，附对比数据）+ 同学/前同事 3 题问卷（README 完成后）
- [~] ⑥ 拆进用户版（2026-12-03）：技能存储与匹配（SQLite）· 副作用级别自动识别与安全检查 · 循环步骤 `for_each` · 定位补强（`uiautomation` AutomationId + 焦点，D13 方案 B）

### 3. 用户版（+6–8 周）— 顺序 2026-12-03 重排：先能装能接，再收信号
- [x] ① pip 包 + 稳定 SDK 接口 — D52–D81；`pip install -e .` 可用（PyPI 发布并入 ②）；验收：T7–T10 由 SDK 在 4 个新应用做成，Benchmark 10 任务热 50/50、7.0× ✅ 2026-12-04
- [/] ② MCP server（基于 JSON 技能文件：列出技能 / 按 skill_id 调用；可接 Claude Code / Codex）— D82–D84 ✅；`reflex-mcp` 实现 + Claude 桌面 app 实测 list / run / 不可逆确认 ✅ 2026-12-04；learn_skill 经 MCP 实测 ✅（暴露 D88 / D89）；待：PyPI
- [ ] ③ 副作用级别自动识别 + 安全检查（外部用户的应用无法手标，pip 发布前必须有）
- [ ] ④ 收集试用信号：发帖（草稿见项目文档 `claude/reflex-launch-posts.md`）+ 问卷；≥2 个信号才继续 ⑤ 之后
- [ ] ⑤ 按反馈：定位补强（AutomationId + 焦点）· SQLite 存储与匹配 · `for_each` · UIA 多选（D47 根治）
- [ ] 后台替代规则自动化：表外快捷键编译时由 Claude 映射为元素动作，重放验证后转正（D39 方案 B，DESIGN §11.2）
- [ ] 未传参数时可选由 Claude 自动标注参数
- [ ] 文档 + quickstart（首次跑通 ≤10 分钟）
- [ ] 首批外部用户 + 反馈记录
- 注：2026-12-04 转向预测执行后，③ 之后整体搁置（按 project 做、不做产品化）；② 的 PyPI 可顺手完成；现有不可逆确认够 demo 用

### 4. 预测执行 — 主攻 browser use，桌面作泛化证明（2026-12-04 开始，约 2–3 周）
- [x] ① 设计文档 `docs/DESIGN_PREDICTIVE.md`（v1 定稿，P1–P10 全部按推荐）✅ 2026-12-06：计划格式（元素动作 + 预期状态，复用技能检查）· 本地校验与升级规则 · DOM / UIA 压缩成文本 · 驱动接口
- [x] ② 抽出共享核心（规划 / 校验 / 升级）+ 驱动接口；现有 UIA 重放作为桌面驱动 — 方案 A（不改 replay.py）；编译技能并入 ⑥（轨迹已存 raw / step）；桌面驱动只做了离线测试 ✅ 2026-12-06
- [x] ③ Playwright 浏览器驱动（DOM 快照、元素动作、预期状态检查）— `BrowserDriver` + `compress_aria`；本地小商店 `tests/web/shop`，无头 8 测试（跨页 + within + read 变量 + 新标签页 + 不可逆确认 + run_task 重规划）；真模型未跑 ✅ 2026-12-06
- [x] ④ 浏览器 benchmark：8 个没学过的任务（本地 4 站 5 个 + 公开只读 3 个），终态 / 答案自动判定；开放式任务只做 demo — 设计 `docs/BENCH_WEB.md` v1 ✅ 2026-12-06；本地 4 站 + 服务器 + `tasks.json`（冻结）+ 判定器，参考计划本地 10/10、公开 3 个冒烟可解 ✅ 2026-12-06
- [/] ⑤ 对照实验：截图基线 · DOM 文本逐步调用 · browser-use · Reflex 完整模式（多步计划 + 预测校验）；指标：耗时 / 调用次数 / 成本 / 成功率 — 六组（+ M、R-Haiku）+ `scripts/bench_web.py` + `report_web.py` 离线跑通 ✅ 2026-12-06；冒烟 L1 + P1 12/12 ✅ 2026-12-06；正式跑 v1、v2 ✅ 2026-12-06（BENCH_WEB §7.2）；v2 暴露「看完就忘」，修法待定 → v3
- [ ] ⑥ 闭环：成功计划自动编译成技能，第二次直接重放
- [ ] ⑦ 泛化：桌面驱动跑 2–3 个没学过的任务
- [ ] ⑧ 包装：README 新叙事（人为什么快 → AI 缺什么 → Reflex 补什么）· 并排 demo 视频 · 技术 write-up
- [ ] ⑨（有效果后）WebArena 子集正式数据

---

## 🧪 Experiments

| 日期 | 任务 | 模式 | 次数 | 成功 | 平均耗时 | 模型调用 | 成本 | 备注 |
|---|---|---|---|---|---|---|---|---|
| 2026-12-06 | **浏览器正式跑 v2**（8 任务） | 六组 × 3 次；驱动等页面稳定 + 结构化输出 + note | 144 | B0 24 · B1 22 · M 22 · R 23 · RH 17 · B2 24 | B0 20.7 · B1 30.1 · M 22.6 · R 32.5 · RH 45.3 · B2 19.8 s | 7.5 / 10.5 / 7.2 / 7.0 / 9.7 / 5.2 | ≈ $6.34 | R 对 B1：调用 0.66 ❌、耗时 1.08 ❌、成功 +4 pp ✅。伪标记 0；R 在 L1 / L4 / L5 / P3 领先，L2 / L3 因「看完就忘」绕圈大输（L3 129 s）。B0 P2 r0 因 runner 打印编码崩溃，修后补跑；P3 判分再补一种说法、改判 1 次。REPORT `runs/web_full2_20261206/REPORT.md` |
| 2026-12-06 | 浏览器冒烟 3 L1 + P1 | 六组各 1 次，修正后 | 12 | 12/12 | B0 31.2 · B1 26.1 · M 20.5 · R 30.6 · RH 31.2 · B2 30.4 s（L1） | — | $0.42 | 51 次规划回复 `<invoke` 0 次，每条带 note。REPORT `runs/web_smoke3_20261206/REPORT.md` |
| 2026-12-06 | **浏览器正式跑 v1**（8 任务） | 六组 × 3 次 | 144 | 重判后 B0 24 · B1 23 · M 22 · R 21 · RH 18 · B2 24 | B0 20.0 · B1 52.5 · M 42.9 · R 33.5 · RH 53.5 · B2 19.7 s | 7.5 / 13.4 / 8.9 / 6.1 / 11.6 / 4.8 | $6.16 | 重判后 R 对 B1：调用 0.45 ✅、耗时 0.64 ❌、成功 −8 pp ❌。P3 判分误判 9 次（已重判）；L4 旧表格多发货、L3 停在 Loading（驱动没等页面稳定）；`<invoke>` 伪标记占回复 19–56%。REPORT `runs/web_full_20261206/REPORT.md`（重判前 `REPORT_v0.md`） |
| 2026-12-06 | 浏览器冒烟 L1 + P1 | B0 / B1 / M / R / RH / B2 各 1 次（修完重跑 RH、B2） | 12 | 12/12 | B0 25.1 · B1 37.6 · M 30.9 · **R 21.4** · RH 30.7 · B2 24.3 s | 8.0 / 10.0 / 7.5 / **5.5** / 8.0 / 5.0 | 合计 $0.38 | R 对 B1：调用 0.55（线 ≤0.50 ❌）、耗时 0.57 ✅、成功 +0；R 平均每段 1.4 步（L1 9 次调用，段长 [1,1,1,3,1,2,1,0]：每次翻页都停）；B2 L1 8 次 / 30.9 s / $0.033。REPORT `runs/web_smoke_20261206/REPORT.md` |
| 2026-12-06 | 浏览器冒烟 2 L1 + P1 | B1 / M / R / RH，结构化输出 | 8 | 5/8 | — | — | $0.42 | R / RH 在 L1 计划无效（schema 里 `expect` 可选 → 已修）；M 在 L1 绕圈到 31 次上限；P1 全过。默认关回结构化输出（BENCH_WEB §7.1） |
| 2026-12-04 | MCP learn_skill | notepad_append_line（新任务，经 MCP） | 3 冷 + 11 清理 | 3/3 冷、验证 3/3 | 冷 30–41 s；重放 4.73 s | 20 | $0.148 | 学成 7 步；重放把文件整个覆盖（D88）→ 用原录制按新规则重学 8 步（保留 Ctrl+End）3/3，重放 5.07 s 原内容保留，但新行接在行尾（D89） |
| 2026-12-04 | MCP（Claude 桌面 app 对话） | list / run / 不可逆确认 | 3 | 3/3 | edge_print_pdf 7.43 s；calc_to_notepad 5.07 s | 0 | $0 | edge 用新 pdf 名 test.pdf（参数化生效）；calc 不带开关被拒（`needs_confirmation`），确认后执行，result2.txt = 9 |
| 2026-12-04 | T1–T10 | **warm · 正式（10 任务，当前代码）** | 5 ×10 | 50/50 | 3.42 / 7.95 / 5.00 / 2.10 / 4.60 / 4.50 / 10.18 / 7.17 / 10.95 / 6.36 s | 0 | $0 | 合计 434.1 → 62.2 s（7.0×）；T1–T6 比 12-01 慢约 2%（27.57 vs 27.14 s）。CSV `20261204-023659_replay_warm.csv` |
| 2026-12-04 | T1–T10 | 回归（D81 前） | 5 ×10 | 46/50 | — | 0 | $0 | T2 1/5（临时菜单宿主窗口挡住 folder_open）；另一轮 T9 0/5（学到 1 s 启动超时 + 被强杀的 Word 重开文档）。CSV `20261204-021521`、`20261204-022700` |
| 2026-12-04 | T10 | **warm（SDK learn）** | 5 | 5/5 | 6.09 s | 0 | $0 | 8 步。CSV `20261204-021049_replay_warm.csv` |
| 2026-12-04 | T10 | **cold（Sonnet）基线** | 3 | 3/3 | 42.7 s | 7.0 | $0.054 avg | CSV `20261204-021217_claude-sonnet-5-5_cold.csv` |
| 2026-12-04 | T9 | **warm（SDK learn）** | 5 | 5/5 | 11.27 s | 0 | $0 | 10 步。CSV `20261204-014650_replay_warm.csv` |
| 2026-12-04 | T9 | **cold（Sonnet）基线** | 3 | 3/3 | 89.2 s | 12.3 | $0.087 avg | CSV `20261204-014831_claude-sonnet-5-5_cold.csv`；→ 7.9× |
| 2026-12-04 | T8 | **warm（SDK learn）** | 5 | 5/5 | 7.20 s | 0 | $0 | 5 步。CSV `20261204-012142_replay_warm.csv` |
| 2026-12-04 | T8 | **cold（Sonnet）基线** | 3 | 3/3 | 49.2 s | 7.3 | $0.053 avg | CSV `20261204-012255_claude-sonnet-5-5_cold.csv`；→ 6.8× |
| 2026-12-04 | T7 | **cold（Sonnet）基线** | 3 | 3/3 | 64.7 s | 11.7 | $0.073 avg | CSV `20261204-005244_claude-sonnet-5-5_cold.csv`；vs 热 9.62 s → 6.7× |
| 2026-12-04 | T7 | **warm（SDK learn 的技能）** | 5 | 5/5 | 9.62 s | 0 | $0 | 11 步；冷启动录制 71–117 s（正式冷基线待跑）。CSV `20261204-005002_replay_warm.csv` |
| 2026-12-03 | SDK 冒烟（Notepad，sdk_smoke.py） | learn（3 冷启动 + 清理）→ run ×2 换参数 | 1 | ✅ | 冷 21–39 s；热 3.92 s（中文参数） | learn 15 + 1 提议；run 1 + 0 | $0.117 learn + $0.02 回退 | 第 5 次尝试通过（前 4 次各暴露一个 bug → D58–D63）；清理 6→5 步，验证 3/3；run 1 遇「文件已存在」→ 回退加可选步，run 2 干净通过转正。`runs/sdk_home`（不入库） |
| 2026-12-03 | T1–T6 | **回归（D58–D64 后，学习超时）** | 5 ×6 | 30/30 | 3.75 / 8.55 / 5.48 / 2.38 / 4.99 / 4.71 s | 0 | $0 | 全过；比 12-01 正式值慢 5–12%（D61 launch 后轮询窗口 / 机器状态，未拆分）。README 仍引用正式 REPORT。CSV `20261203-231739_replay_warm.csv` |
| 2026-12-03 | T1–T6 | 回归（D60/D61 后） | 1 ×6 + T6 ×8 | 5/6；T6 0/8 | — | 0 | $0 | T1–T5 过；T6 后台勾只读不生效，关 D61 / 挪开遮挡窗口 / 用旧提交 e93d986 都一样失败 → 环境变化。CSV `20261203-225936`、`230123`、`230247`、`230335` |
| 2026-12-01 | T1–T6 | **warm · 正式（6 任务，全后台 + 焦点归还）** | 5 ×6 | 30/30 | 3.36 / 7.81 / 5.25 / 2.30 / 4.23 / 4.19 s | 0 | $0 | 前台步 0；vs 冷启动 5.0 / 6.1 / 10.7 / 7.0 / 5.0 / 7.2×，合计 6.9×。CSV `20261201-081435_replay_warm.csv` |
| 2026-12-01 | T4 / T5 / T6 | **cold（Sonnet）基线** | 3 ×3 | 9/9 | 16.2 / 21.1 / 30.1 s | 4.7 / 5.3 / 7.3 | $0.039 avg | T4 第 2–3 次沾了 Notepad 查找记忆的光（偏快）。CSV `20261201-073900_claude-sonnet-5-5_cold.csv`，$0.39 |
| 2026-12-01 | T4 / T5 / T6 | cold-rec（Sonnet）录制 | 3 ×3 + T4 ×3 | 12/12 | 15–36 s | 4–8 | $0.44 合计 | T4 换词后补录 3 次（只有第 1 次真输入了词） |
| 2026-12-01 | T4 / T5 / T6 | **流水线做技能（零人工）** | 13 / 34 / 20 次清理重放 | 3/3 验证 | 1.6 / 4.5 / 2.9 min | 0 | $0 | 11→8、10→9、9→6 步。前两版 T4 / T5 因环境泄漏误删关键步，修复后重做 |
| 2026-12-01 | T4 / T5 / T6 | 扰动 · 同时打字 | 3 ×3 | 6/9 | 1.94 / 4.44 / 3.35 s | 0 | $0 | T4、T5 0 丢；T6 丢 1 / 1 / 15（属性对话框抢焦点）。CSV `20261201-081830_replay_warm-typing.csv` |
| 2026-12-01 | T4 | 边界参数（中文词 待定 → 已批准） | 3 | 3/3 | 2.26 s | 0 | $0 | 证明技能自己写词。CSV `20261201-081945_replay_warm-boundary.csv` |
| 2026-12-01 | T1 / T2 / T3 | **扰动 · 用户同时打字 · 焦点归还（D47）** | 3 ×3 | 8/9 | 2.97 / 7.55 / 4.57 s | 0 | $0 | T2 丢字 0 / 1 / 0（原 41–47），每次归还 1 次；T1、T3 仍 0 丢。CSV `20261201-071338_replay_warm-typing.csv` |
| 2026-12-01 | T1 / T2 / T3 | **扰动 · 用户同时打字** | 3 ×3 | 6/9 | 2.98 / 7.82 / 4.73 s | 0 | $0 | T1、T3 0 字丢失、焦点从未被拿走；**T2 0/3**：任务完成但丢 41–47 字（第 14 步「全部选择」激活窗口）。CSV `20261201-065546_replay_warm-typing.csv`、诊断 `20261201-070649` |
| 2026-12-01 | T1 / T2 / T3 | 扰动 · 无关弹窗（置顶、抢前台） | 3 ×3 | 9/9 | 3.61 / 8.32 / 5.02 s | 0 | $0 | 含扰动自身 0.4 s 等待。CSV `20261201-065718_replay_warm-popup.csv` |
| 2026-12-01 | T1 / T2 / T3 | 扰动 · 窗口平移 ×2 次 | 3 ×3 | 9/9 | 3.10 / 7.65 / 4.72 s | 0 | $0 | CSV `20261201-065840_replay_warm-move.csv` |
| 2026-12-01 | T1 / T2 / T3 | 扰动 · 缩到 560×520（回退开） | 3 ×3 | 9/9 | 3.31 / 8.41 / 5.22 s | 0 | $0 | 命令栏按钮仍在，未触发回退。CSV `20261201-065959_replay_warm+fb-shrink.csv` |
| 2026-12-01 | T1 / T2 | 边界参数（中文、空格、长文本、括号） | 3 ×2 | 6/6 | 3.03 / 7.80 s | 0 | $0 | CSV `20261201-070120_replay_warm-boundary.csv` |
| 2026-12-01 | T3 | 边界参数 `0,0,5` / `99999999,1,9` | 3 ×2 | 6/6 | 4.52 / 4.56 s | 0 | $0 | 结果 0、900,000,000。CSV `20261201-070214_replay_warm.csv` |
| 2026-12-01 | T1 Notepad 保存 | **可选步 · exists（修复 → 候选 → 无文件）** | 3 ×3 | 9/9 | 6.96 / 3.66 / 3.08 s | 1.0（仅修复次） | $0.020 | 无文件时跳过可选步 3/3（首轮 `017` 撞上对话框关闭竞态，已修）。CSV `20261201-070531_replay_fallback-exists.csv` |
| 2026-12-01 | T1 / T2 / T3 | 回归（找窗口顺序改为最新优先） | 3 ×3 | 9/9 | 2.99 / 7.54 / 4.48 s | 0 | $0 | 启动后不再拉前台，略快。CSV `20261201-065406_replay_warm.csv` |
| 2026-12-01 | T1 / T2 / T3 | **warm · 全后台（T1 v2 / T2 v2 / T3 v3）** | 5 ×3 | 15/15 | 均 3.15 / 7.77 / 4.77 s | 0 | $0 | `fg_steps` 全 0；vs 前台版 2.92 / 6.38 / 4.82 s；vs 冷启动 v3 5.3× / 6.1× / 11.8×，合计 7.7×。CSV `20261201-063540_replay_warm.csv` |
| 2026-12-01 | T3 计算器→Notepad | warm · 全后台 · 新参数 999,1,12 | 3 | 3/3 | 均 4.65 s | 0 | $0 | keypad 点按钮 + 读屏。CSV `20261201-063749_replay_warm.csv` |
| 2026-12-01 | T1 Notepad 保存 | **fallback · 目标改名 · 全后台 v2** | 3 | 3 | 修复次 均 10.50 s；候选 3.11 s | 1.0 | $0.020 | 候选 3/3 转正（场景副本内）。CSV `20261201-063816_replay_fallback-rename.csv` |
| 2026-12-01 | T1 Notepad 保存 | **fallback · 文件已存在 · 全后台 v2** | 3 | 3 | 修复次 均 6.84 s；候选 3.81 s | 1.0 | $0.020 | 候选 3/3 转正。CSV `20261201-063920_replay_fallback-exists.csv` |
| 2026-12-01 | 选中文件不打开（Explorer） | `probe_bg.py --only select` | 5 条路线 | 2 条 | 0.6 / 1.7 s | 0 | $0 | 点 ListItem（含 action=select）= 打开文件；点名称格 ✅；右键 + Esc ✅；后台打字跳转 ✗ |
| 2026-12-01 | 后台替代探测（Notepad / Explorer / 计算器） | `probe_bg.py` v2–v4 | 16 条路线 | 真后台 9 条 | 0.1–0.7 s / 动作 | 0 | $0 | Ctrl+S→菜单元素、对话框/改名框回车→窗口级单键、F2/Ctrl+A/X/V→命令栏按钮均 front=no；Ctrl 组合键、`invoke_menu`、计算器按键不可行；计算器点按钮会激活窗口。JSON `runs/probe_bg_20261201-060431.json` 等 |
| 2026-12-01 | T3 计算器→Notepad | **warm · 新参数（D38）** | 3 ×3 | 9/9 | (1+2)*3 4.70 s / (999+1)*12 4.87 s / (123456+654321)*3 4.95 s | 0 | $0 | 读出 9 / 12000 / 2333331，全对。CSV `20261201-044132_replay_warm.csv` |
| 2026-12-01 | T3 计算器→Notepad | **warm · 原参数 v2（读屏）** | 5 | 5/5 | 均 4.82 s / 中 4.83 s | 0 | $0 | vs v1 4.37 s：+0.45 s 读屏开销；vs 冷启动 v3 11.7×（原 13.2×）。CSV `20261201-044703_replay_warm.csv` |
| 2026-12-01 | T1 / T2 | warm 回归（③a 后） | 3 ×2 | 6/6 | 2.92 / 6.38 s | 0 | $0 | 噪声内。CSV `20261201-045047_replay_warm.csv` |
| 2026-12-01 | T3 计算器→Notepad | **自动清理（D33）** | 62 次重放 | ✅ 3/3 | 清理 9.9 min；技能 4.7 s | 0 | $0 | 20→12 步，同人工步数、等价（保留第 1 次 Clear）；计算器步骤全判必需。报告 `clean_20261201-045429_T3/clean_report.json` |
| 2026-11-30 | T1 / T2 / T3 | **warm 回归 · 自适应超时（D34）** | 5 ×3 | 15/15 | 均 2.85 / 6.25 / 4.37 s | 0 | $0 | 速度不变、无误判。CSV `20261130-195005_replay_warm.csv` |
| 2026-11-30 | T1 Notepad 保存 | **fallback · 文件已存在 · 自适应超时（修复次）** | 3 | 3 | 均 7.49 s / 中 7.37 s | 1.0 | $0.019 | 回车步 post 超时 3→1 s：9.11→7.49 s；候选 3/3 转正。CSV `20261130-195247_replay_fallback-exists.csv` |
| 2026-11-30 | T1 Notepad 保存 | **fallback · 目标改名 · 自适应超时（修复次）** | 3 | 3 | 均 12.03 s / 中 11.92 s | 1.0 | $0.018 | Ctrl+S 步 post 超时 3→4.5 s：10.74→12.03 s（换稳定性）；候选 3/3 转正。CSV `20261130-195449_replay_fallback-rename.csv` |
| 2026-11-30 | T2 Explorer 改名移动 | **A/B：人工版 vs 自动清理版**（同时段） | 5 + 5 | 10/10 | 人工 均 6.28 s / 中 6.26 s；自动 均 6.38 s / 中 6.36 s | 0 | $0 | 差 0.10 s（< 0.2 s 噪声线）；清理时测的 7.0 s 是机器状态差异。余下 0.1 s 疑为 2 个多余 `window_gone` 检查。CSV `20261130-194132_replay_warm.csv` / `20261130-194251_replay_warm.csv` |
| 2026-11-30 | T1 Notepad 保存 | **自动清理 v3（最终）** | 28 次重放 | ✅ 3/3 | 清理 3.5 min；技能 2.8 s | 0 | $0 | 14→5 步，删除列表与人工版完全一致。报告 `20261130-185601_clean_T1.json` |
| 2026-11-30 | T2 Explorer 改名移动 | **自动清理 v3（最终）** | 181 次重放 | ✅ 3/3 | 清理 33.8 min；技能 7.0 s | 0 | $0 | 46→20 步，同人工步数、组合等价（第一轮文件 1–2 + 第二轮文件 3）；第 72 次已得 20 步。报告 `20261130-190147_clean_T2.json` |
| 2026-11-30 | T2 Explorer 改名移动 | 自动清理 v2（无块删除） | 64 次重放 | 3/3 | 12.7 min；技能 7.6 s | 0 | $0 | 46→25 步：4 步「撞名再纠正」垃圾逐个删不掉 → D32 |
| 2026-11-30 | T2 Explorer 改名移动 | 自动清理 v1（卡点 = 已完成最大 seq） | 47 次重放 | ❌ | 8.4 min | 0 | $0 | 连环阻塞（第一轮改名重放成功 → 第二轮全阻塞），每次删一个看不出前进 → 卡点度量改为「第一个未走到的步」 |
| 2026-11-30 | T1 Notepad 保存 | 自动清理 v0（3 次失败） | 14–15 次重放 ×3 | ❌ | ~2 min ×3 | 0 | $0 | ① 卡点用失败步自身 seq → 误删 launch；② 截断看不到「post 失败但任务已完成」；③ 一次写回拿到旧文件（之后每次核对校验和） |
| 2026-11-30 | T1 Notepad 保存 | **fallback · 目标改名（修复次）** | 3 | 3 | 均 10.74 s / 中 10.87 s | 1.0 | $0.017 | 全部 rebind、1 回合；含 3 s post 超时判失配。CSV `20261130-175350_replay_fallback-rename.csv` |
| 2026-11-30 | T1 Notepad 保存 | **fallback · 目标改名（候选验证）** | 3 | 3 | 均 2.79 s / 中 2.85 s | 0 | $0 | 3/3 转正 v2，与热重放同速 |
| 2026-11-30 | T1 Notepad 保存 | **fallback · 文件已存在（修复次）** | 3 | 3 | 均 9.11 s / 中 9.32 s | 1.0 | $0.018 | 全部插入「点 Yes」、1 回合。CSV `20261130-175526_replay_fallback-exists.csv` |
| 2026-11-30 | T1 Notepad 保存 | **fallback · 文件已存在（候选验证）** | 3 | 3 | 均 2.91 s / 中 2.95 s | 0 | $0 | 3/3 转正 v2（6 步） |
| 2026-11-30 | T1 / T2 / T3 | warm 回归（D28 后） | 1 | 3 | 2.85 / 6.07 / 4.07 s | 0 | $0 | 加 `window_gone` / `file_updated` 后无退化。CSV `20261130-175246_replay_warm.csv` |
| 2026-11-30 | T1 Notepad 保存 | **warm 重放 · 正式 v2（去重复读）** | 5 | 5 | 均 2.80 s / 中 2.82 s | 0 | $0 | 区间 2.68–2.85 s；**vs 冷启动 v3 6.0×** |
| 2026-11-30 | T2 Explorer 改名移动 | **warm 重放 · 正式 v2（去重复读）** | 5 | 5 | 均 6.22 s / 中 6.23 s | 0 | $0 | 区间 6.21–6.24 s；**7.7×** |
| 2026-11-30 | T3 计算器→Notepad | **warm 重放 · 正式 v2（去重复读）** | 5 | 5 | 均 4.27 s / 中 4.33 s | 0 | $0 | 区间 4.17–4.36 s；**13.2×**。CSV `20261130-132650_replay_warm.csv` |
| 2026-11-30 | T1 Notepad 保存 | **cold（Sonnet）基线 v3 · 正式** | 3 | 3 | 均 16.8 s / 中 16.7 s | 4.0 | $0.034 | 修 `\n` 粘贴后；区间 16.5–17.3 s |
| 2026-11-30 | T2 Explorer 改名移动 | **cold（Sonnet）基线 v3 · 正式** | 3 | 3 | 均 47.6 s / 中 43.6 s | 8.0 | $0.066 | 区间 40.3–58.8 s |
| 2026-11-30 | T3 计算器→Notepad | **cold（Sonnet）基线 v3 · 正式** | 3 | 3 | 均 56.4 s / 中 53.4 s | 9.3 | $0.067 | 合计 $0.50；CSV `20261130-131724_claude-sonnet-5-5_cold.csv` |
| 2026-11-30 | T1 Notepad 保存 | warm 重放 · 正式 v1（优化前） | 5 | 5 | 均 3.56 s / 中 3.56 s | 0 | $0 | 区间 3.47–3.62 s；**vs v3 ≈ 4.7×**（vs v2 23×）；5 步，2 步前台 |
| 2026-11-30 | T2 Explorer 改名移动 | warm 重放 · 正式 v1（优化前） | 5 | 5 | 均 7.20 s / 中 7.17 s | 0 | $0 | 区间 7.14–7.32 s；**vs v3 ≈ 6.6×**（vs v2 17×）；20 步，18 步前台 |
| 2026-11-30 | T3 计算器→Notepad | warm 重放 · 正式 v1（优化前） | 5 | 5 | 均 5.43 s / 中 5.44 s | 0 | $0 | 区间 5.33–5.53 s；**vs v3 ≈ 10.4×**（vs v2 24×）；11 步，6 步前台。CSV `20261130-131126_replay_warm.csv` |
| 2026-11-30 | T2 Explorer 改名移动 | **warm 重放（首次通过）** | 1 | 1 | 7.47 s | 0 | $0 | 20 步，18 步前台（D21）；此前 8 次失败均已定位修复 |
| 2026-11-30 | T2 Explorer 改名移动 | warm 重放（D17 后） | 1 | 0 | 5.53 s | 0 | $0 | 后台 Ctrl+A 变成「a」→ 改名错 → D18 |
| 2026-11-30 | T3 计算器→Notepad | **warm 重放（首跑）** | 1 | 1 | 6.56 s | 0 | $0 | 11 步，1 步前台兜底 |
| 2026-11-30 | T2 Explorer 改名移动 | warm 重放（首跑） | 1 | 0 | 6.41 s | 0 | $0 | 卡第 3 步：后台回车没生效 → D17 |
| 2026-11-30 | T1 Notepad 保存 | **warm 重放（首跑）** | 1 | 1 | 4.37 s | 0 | $0 | 5 步，1 步前台兜底；另存为对话框出现等了 1.49 s |
| 2026-11-30 | T1 Notepad 保存 | cold-rec（Sonnet）录制 | 3 | 3 | 均 93.5 s / 中 97.5 s | 13.3 | $0.096 | 含捕获开销，不计入基线 |
| 2026-11-30 | T2 Explorer 改名移动 | cold-rec（Sonnet）录制 | 3 | 3 | 均 87.1 s / 中 83.4 s | 14.7 | $0.120 | 同上 |
| 2026-11-30 | T3 计算器→Notepad | cold-rec（Sonnet）录制 | 3 | 3 | 均 141.7 s / 中 113.4 s | 20.0 | $0.139 | T3_3 227 s / 27 次；合计 $1.06 |
| 2026-11-30 | T1 Notepad 保存 | cold-rec（Haiku）录制冒烟 | 1 | 1 | 31.5 s | 7 | $0.0033 | 含捕获开销，不计入基线；record.jsonl 29 行 |
| 2026-11-30 | T1 Notepad 保存 | **cold（Sonnet）基线 v2 · 正式** | 3 | 3 | 均 83.4 s / 中 79.3 s | 13.0 | $0.104 | 截图前等 0.5s |
| 2026-11-30 | T2 Explorer 改名移动 | **cold（Sonnet）基线 v2 · 正式** | 3 | 3 | 均 121.4 s / 中 120.7 s | 16.3 | $0.133 | 区间 78–165 s，波动大 |
| 2026-11-30 | T3 计算器→Notepad | **cold（Sonnet）基线 v2 · 正式** | 3 | 3 | 均 130.7 s / 中 123.0 s | 17.3 | $0.122 | 合计 $1.08 |
| 2026-11-30 | T1 Notepad 保存 | cold（Sonnet）基线 v1 | 3 | 3 | 均 111.0 s / 中 86.5 s | 14.3 | $0.106 | 「回车没反应」重试多 |
| 2026-11-30 | T2 Explorer 改名移动 | cold（Sonnet）基线 v1 | 3 | 3 | 均 133.1 s / 中 137.3 s | 17.3 | $0.138 | |
| 2026-11-30 | T3 计算器→Notepad | cold（Sonnet）基线 v1 | 3 | 3 | 均 78.5 s / 中 73.8 s | 12.7 | $0.096 | 合计 $1.02 |
| 2026-11-30 | T1 Notepad 保存 | cold（Haiku）冒烟 | 1 | 1 | 21.1 s | 5 | $0.0030 | |
| 2026-11-30 | T2 Explorer 改名移动 | cold（Haiku）冒烟 | 1 | 1 | 182.5 s | 20 | $0.0124 | 最慢，重放加速空间最大 |
| 2026-11-30 | T3 计算器→Notepad | cold（Haiku）冒烟 | 1 | 1 | 70.9 s | 12 | $0.0066 | Notepad 恢复了 T1 的 note.txt 标签造成干扰 |
| 2026-11-30 | Notepad 输入 hello reflex | cold（Haiku） | 1 | 1 | 15.2 s（模型 7.4 / 动作 7.7） | 4 | $0.0018 | 剪贴板粘贴修复输入法后；冒烟测试，不计入正式基线 |
| 2026-11-29 | Notepad 输入 hello reflex | cold（Haiku） | 1 | 1 | 63.2 s（模型 38.4 / 动作 24.7） | 12 | $0.0056 | 中文输入法干扰，约一半回合浪费；缓存读 11.4 万 token；不计入正式基线 |
| 2026-11-29 | hello：计算器 6×7 | 手写重放（非 Benchmark） | 1 | 1 | 0.22 s（4 次点击+验证） | 0 | $0 | 快照 42 元素 / 96 ms；仅作可行性参考 |

## 🗣️ Interviews

| 日期 | 对象（角色） | 渠道 | 痛点 | 愿意试用？ | 关键原话 / 结论 |
|---|---|---|---|---|---|
| — | — | — | — | — | — |

## 🧭 Decisions

| 日期 | 决策 | 原因 | 文档 |
|---|---|---|---|
| 2026-12-06 | **正式跑 v1 后的三处修正 + v2 全量重跑**：P3 判分器分句、说 b 已完成 / 隐藏 / 不显示的句子不算列出，答案类任务用 `scripts/rejudge_web.py` 重判旧结果；驱动每个动作后、每次快照前等页面稳定（请求结束 + DOM 150 ms 不变，最多 3 s）；结构化输出默认开，schema 最前面加可选 `note`（只记日志）；六组全部重跑 | Haichuan：三项都选推荐；P3 9 次误判答案都对；L4 / L3 失败是驱动给了旧页面；`<invoke>` 伪标记让 R 白花调用。v2 证明前两项有效，note 不进历史反而让模型忘事（BENCH_WEB §7.2） | BENCH_WEB §7.2 |
| 2026-12-06 | **浏览器 benchmark v1**（BENCH_WEB Q1–Q8）：自建 4 个本地站（shop / mail / admin / booking，服务器端状态可重置）5 个任务 + 公开只读 3 个（the-internet、books.toscrape、todomvc）；调提示词只用开发任务、测试任务先冻结；对照组 B0（Playwright 版 computer use）/ B1 文本单步 / M 多步无预期 / R / R-Haiku / B2 browser-use，同模型 Sonnet；每组每任务 3 次，预算约 $30–40；通过线沿用 DESIGN §4（对 B1），对 B2 只报数；计划格式加 `answer`；每任务 2 组参数，第二组给 ⑥ | Haichuan：全部按推荐；M 让「多步」和「预期」的贡献能拆开；服务器端状态让各组用什么浏览器都能判定；B0 无头不占桌面 | BENCH_WEB |
| 2026-12-06 | **4.② 模块划分方案 A**：不改 `replay.py`；新增 `drivers/`（base 接口 · desktop 包装 Replayer · browser）和 `predict/`（plan / planner / executor / escalate）；计划步 = 技能步格式；网页技能重放走同一个 executor | Haichuan：「按 A 开工」；浏览器主线马上能开工，桌面 10 任务不用重跑回归；B（Replayer 改走 Driver）留到真需要时 | DESIGN_PREDICTIVE §5 |
| 2026-12-06 | **预测执行设计 v1**（P1–P10）：分段计划 ≤8 步、写到需看结果为止；预期状态 = 受控谓词（复用技能检查 + 网页版）；元素按 role + name 语义定位；界面压成 aria 树文本、截图仅升级时按需；对不上整段重规划 + 一次超时重试；`read` 步存变量；Sonnet 规划、Haiku 对照；不可逆步标记默认暂停；浏览器 / 桌面共用驱动接口 snapshot/act/check/wait/screenshot；成功轨迹编译成技能（网页技能带起始 url） | Haichuan：全部按推荐；谓词确定、0 成本、可直接编进技能，是相对 UFO² / browser-use 的差异点；语义定位能写未来页面且与 UIA 同构 | DESIGN_PREDICTIVE §3 |
| 2026-12-04 | **转向预测执行**：目标从「重复任务重放」扩为「没见过的任务第一次也更快」——模型一次出多步计划 + 预期状态，本地结构化校验、只在意外时调模型，成功计划编译成技能；**主攻 browser use**（Playwright），桌面 UIA 作泛化证明；**按 project 做**，不做桌面 app / 产品化；benchmark 用没学过、可自动判定的任务，对照含截图基线与 browser-use；用户版 ③ 之后搁置 | Haichuan 觉得只做重复任务「和脚本一样」，初衷是加速 computer use 本身；人快在「预判 + 只在意外时思考 + 肌肉记忆」，Reflex 只补了肌肉记忆；目标是求职，project 比的是想法和数据；Haichuan 更想做浏览器 | progress Roadmap §4 |
| 2026-11-29 | 定位改为技能编译与带检查重放层 | 感知/批量层已被开源项目覆盖；Windows 桌面重放仍空缺 | V0.2 / V0.3 |
| 2026-11-29 | 底层复用 Cua Driver，接口预留 HCU | 后台操作、已被主流产品集成 | V0.3 |
| 2026-11-29 | 交付 Python SDK + MCP server 优先；首批用户为开发者 | 开源 + BYOK 契合，获客容易 | V0.3 |
| 2026-11-29 | 双里程碑：简历版 → 用户版；2 周验证期 go/no-go | 兼顾求职与真实用户 | V0.3 |
| 2026-11-30 | Go 条件按里程碑拆分：简历版只看技术条件；访谈挪到用户版开工前（≥2 个试用信号，可用发帖/问卷代替） | 约不到访谈对象；简历版目标是求职，技术数据已足够；用户版投入大，必须先有需求信号 | progress Roadmap |
| 2026-11-30 | 冷启动基线 v3 为正式基线（v1/v2 作对照） | v2 有 `\n` 粘贴 bug，冷启动被拖慢 2–5×，对比会变成稻草人 | progress Experiments |
| 2026-11-30 | 技能格式 + 重放算法 v1（D1–D9）：一动作一步、分级 UIA 定位、串联 post、失败即停 | 精确定位失败、零模型、不盲点 | DESIGN_SKILL_REPLAY |
| 2026-11-30 | 失配回退 v1（D22–D26）：单步优先可升级接管、UIA 列表+截图按元素动作、候选版验证后转正、5/20 回合上限 | 保留零模型优势、修复可直接编译回技能、不污染技能 | DESIGN_SKILL_REPLAY §7 |
| 2026-11-30 | 回退补充 D27（rebind 修复）、D28（对话框关闭检查 + `file_updated`） | 推演两场景时发现原设计修不了改名、触发不了文件已存在 | DESIGN_SKILL_REPLAY §7 |
| 2026-11-30 | 轨迹自动清理 v1（D29–D33）：删 seq 重编译；修通 → 截断 → 精简（含 2–4 块）→ 3/3 验证；T3 推到 ③ | 替代人工审轨迹，扩到 5–10 任务的前提 | DESIGN_SKILL_REPLAY §8 |
| 2026-11-30 | 超时自适应（D34–D35）：最近 20 次最长 × 3，[1, 15] s；统计不进 git；冷启动沿用编译默认 + 导入历史 | 超时只决定失配发现速度与误判风险；Ctrl+S 原 3 s 余量仅 2× | DESIGN_SKILL_REPLAY §9 |
| 2026-12-01 | 参数扩展 + 读屏取值（D36–D38）：T3 参数 a/b/c；编译时现场探测非参数数字 → `read` 步 + `{$变量}`，规格存进技能；测试含 3 组新参数 | 证明「换参数仍能跑」；零模型、不重录；清理时重编译照用 | DESIGN_SKILL_REPLAY §10 |
| 2026-12-01 | 后台替代规则手写（D39）：无修饰单键 → 窗口级后台；快捷键 → 菜单 / 命令栏元素映射表。**方案 B（编译时 Claude 映射）留给用户版** | 3 任务映射已探测验证，确定、$0；Haichuan 要求保留 B | DESIGN_SKILL_REPLAY §11.2 |
| 2026-12-01 | 计算器逐字符点按钮（D40）；后台改写放编译时、出新版本、原版保留（D41）；测试清单（D42） | Haichuan：「都按照推荐来」 | DESIGN_SKILL_REPLAY §11.3–11.4 |
| 2026-12-01 | ④ 扰动范围（D43，语言不测）；可选步 `optional` + `any_of`（D44）；无关弹窗只关不写（D45）；测试 ×3（D46） | Haichuan：「都按照推荐的来」 | DESIGN_SKILL_REPLAY §12 |
| 2026-12-01 | 焦点归还（D47）：后台步若让技能窗口拿走前台，立即还给原窗口；UIA 多选根治方案留 ⑥ | Haichuan 选 A；丢字 41–47 → 0–1 | DESIGN_SKILL_REPLAY §12 |
| 2026-12-01 | ⑤ 新增 T4 查找替换 / T5 新建文件夹 + 移动 / T6 设只读（D48）；全自动做技能（D49）；report.py + 清单（D50）；完成标准（D51） | Haichuan：「A」「都按照推荐来」 | DESIGN_SKILL_REPLAY §13 |
| 2026-12-01 | README 英文，顺序：GIF → 结果表 + 图 → 架构图 → 技能样例 → 上手 → 局限 → 路线；数字只引 `REPORT.md`；demo GIF 遮挡技能以外的窗口、任务栏和另存为对话框 | 面向海外开发者；可复现；不泄露桌面内容 | README、`scripts/demo_gif.py` |
| 2026-12-04 | 打字编成 `set_value` 仅当框里打完的内容正好等于打入的文字；否则在光标处粘贴并保留前面的移光标按键（D88）；新判定 `file_ends_with`、`file_last_line`（最后一行正好是该文字，D89），Claude 提议判定时优先 `file_last_line` + 内容保留检查；runner 改用 `os.replace`、单任务异常不退出、读任务前等 0.3 s | 经 MCP 学的技能重放时把 todo.txt 整个覆盖（Ctrl+End 后打字被编成整体替换），判定只查「包含该行」没发现；之后新行被接在上一行末尾（文件末尾没有换行时重放同样的按键），`file_ends_with` 也没发现；runner 因半截写入的任务文件崩溃 | DESIGN_SKILL_REPLAY §16 |
| 2026-12-04 | 桌面锁加文件锁 `~/.reflex/desk.lock`，跨进程互斥（D86）；reflex-mcp 启动时，进程里缺的 `ANTHROPIC_API_KEY` / `ANTHROPIC_AUTH_TOKEN` / `REFLEX_HOME` 从 Windows 用户（再系统）环境变量读取，不覆盖已有值（D87） | 桌面 app 同时起了 2 个 reflex-mcp，线程锁互相看不见；app 只传白名单环境变量，设成用户变量并重启后进程里仍无 key；不把 key 明文写进配置文件 | DESIGN_SKILL_REPLAY §16 |
| 2026-12-04 | 技能存学习时的示例参数（D85），`list_skills` 返回；T1–T6 补 `task` / `check` / 示例参数，T7–T10 补示例参数（步骤不变） | 对话里 Claude 只看到参数名，不知道填完整路径还是文件名；T1–T6 无描述 | DESIGN_SKILL_REPLAY §16 |
| 2026-12-04 | MCP server（D82–D84）：工具 = `list_skills` / `run_skill` / `learn_skill`（后台任务，立即返回 job_id）/ `get_job`；`run_skill` 默认 `allow_irreversible=false`，有不可逆步就不执行、列出这些步，由 Claude 在对话里问用户后带开关重调；失配回退默认开、单次上限 $0.10 | Haichuan：都按推荐；learn 要 5–10 分钟，客户端会取消长调用（桌面版 stdio 约 60 s）；MCP 里不能用控制台 input() | DESIGN_SKILL_REPLAY §16 |
| 2026-12-04 | 路径参数派生 `{p:dir}` / `{p:name}`（D79）；启动步超时不随学习降到编译值以下（D80）；菜单宿主「主机弹出窗口」排除在窗口列表外、`folder_open` 不再要求在最前（D81）；Word / Excel / 画图也先正常关闭（D75 扩展）；正式热数据改用一次 T1–T10 全量回归 | T10 录制先进文件夹再双击文件 → 参数未用；T9 在交替运行里被学到 1 s 的启动超时卡住、被强杀的 Word 自动重开上次文档；T2 被临时菜单窗口卡住 2/5 | DESIGN_SKILL_REPLAY §15 |
| 2026-12-04 | T9：PDF 参数改为 `exported.pdf`（≠ Word 默认名），任务注明「文件 > 打开 > 浏览，输入完整路径」；D69 扩到组合框的下拉按钮；D78 复选框按录制后的勾选状态设置（已是目标状态则不点） | 首轮 3 次冷启动都没输入参数（默认名正好等于参数、从最近文件打开）→ `learn()` 拒绝编译（参数检查生效）；Word 记住「发布后打开文件」，盲点可能反而勾上 | DESIGN_SKILL_REPLAY §15 |
| 2026-12-04 | T8 暴露的 4 处（D74–D77）：启动时 exe 不在 PATH → 查 App Paths（msedge）；先 WM_CLOSE 再强杀（Edge 被杀会提示还原页面）；D17 只对 Explorer 且文件夹路径生效；浏览器地址栏跳转 → `launch <浏览器> <url>`；D72 等待扩到启动步，带修饰键且要等元素的快捷键超时 6 s。D76（SwitchToThisWindow）未测即撤回 | Haichuan 发现网页被 Chrome 打开且切了桌面 → 查出清理删掉启动步后 D17 把 Edge 地址栏误编成 `launch explorer.exe page.html`（交给默认浏览器）；SwitchToThisWindow 会切虚拟桌面 | DESIGN_SKILL_REPLAY §15 |
| 2026-12-04 | 窗口稳定等待（D70 / D72）：写值后紧跟同窗口按钮、或下一步是没有目标的键盘步 → 本步后等整个窗口连续两次读数一致（≤2 s）。D71（窗口相对坐标）、D73（真鼠标点 OK）实验后撤回 | 画图在 Resize 对话框关闭后才异步缩放，紧接的 Ctrl+Shift+S 存下旧图；插 1.5 s 延迟 2/2 通过证实；调试模式能过也是因为多了快照的耗时 | DESIGN_SKILL_REPLAY §15 |
| 2026-12-04 | T7 画图暴露的 4 处（D66–D69）：开始菜单搜索 / 点击启动 → 启动之后出现的进程；任务中途「点桌面」且应用不变 → 丢弃；组合框里的文件名框拒绝 set_value → 点击 + 粘贴；点组合框 + 看不见的下拉列表 → 录制后续 2 个动作前的组合框值，编成选项 set_value；`learn(records=)` 复用已有录制（D67） | 每处都来自 T7 实跑；D66 的「丢弃」一度把选 PNG 的那下丢了（存成 AVIF）→ 由 D69 补上真正的选项 | DESIGN_SKILL_REPLAY §15 |
| 2026-12-03 | T7–T10（D65）：画图缩放 50% 另存 / Edge 本地网页打印 PDF / Word 另存 PDF / Excel 表尾加一行保存；技能用 SDK `learn()` 做（显式判定），冷基线与热重放沿用 bench；照片旋转留作 T11 | Haichuan：「好的」（Excel 录入为 Claude 建议，替代照片：真实用户最常重复、参数化最明显） | DESIGN_SKILL_REPLAY §15 |
| 2026-12-03 | 复选框点击加验证（D64）：Win32 复选框点前点后读 BM_GETCHECK，没变则补点一次，两次都不变则失败；读不到状态照旧点一次 | 新弹出的 Properties 里第一下点击被吞（两种 Cua API 都一样）；Cua 快照没有勾选状态；不能盲点两下（可能勾上又取消） | DESIGN_SKILL_REPLAY §14.5 |
| 2026-12-03 | SDK 冒烟中修 6 处（D58–D63）：前台键后的单键留前台；打字窗口取打字前的窗口；键盘步无应用则拒绝；launch 等新窗口出现；下一键盘步在新窗口时先等窗口；录制器把结尾回车拆成单独一步。唯一候选失败时保留、修复后存新候选（D59） | 每处都对应一次实跑失败（Save as 对话框 + 应用已开着）；bench 从没碰到，因为每次都先关应用、任务里没有对话框打字 | DESIGN_SKILL_REPLAY §14.5 |
| 2026-12-03 | 环境重置（D56）：workdir 快照每次还原 + 可选 setup；关掉学习开始后出现的窗口（新进程 kill、老进程窗口 WM_CLOSE）、清剪贴板；有重置录 3 次、没有录 1 次（D57） | Haichuan 选推荐；清理要重放几十次，每次都有真实副作用 | DESIGN_SKILL_REPLAY §14 |
| 2026-12-03 | 用户版 ① SDK（D52–D55）：`learn()` / `run()`；无判定器时 Claude 提议终态检查、用户可覆盖；技能存 `~/.reflex/skills/`；包名 `reflex-replay` / `reflex_replay`；T7–T10 用 SDK 在新应用上做 | Haichuan：「都按照推荐来」；`reflex-agent` 已被占、`import reflex` 撞 reflex.dev；新应用回答「换应用能不能用」 | DESIGN_SKILL_REPLAY §14 |
| 2026-12-03 | 开工用户版；试用信号门槛（≥2）从「用户版开工前」后移到「pip + MCP 完成后、继续投入前」；⑥ 拆进用户版，按需要拉入 | 能 pip 装、能接 Claude Code 后发帖更好试、反馈更有用；Haichuan：「按照你的意思，开工用户版」 | progress Roadmap |
| 2026-12-01 | 公开前：改写 git 历史移除 V0.1 §18（保留全部提交）；许可证 Apache-2.0；文档「简历版」字样保留 | Haichuan：「都按照推荐」；保留提交记录可见真实迭代；Apache 2.0 含专利授权，与 Cua（MIT）兼容；「简历版」多处是 Haichuan 原话 | progress、LICENSE |

---

## 📝 Logs

> 倒序。格式：做了什么 / 验证 / 决策 / 下一步 / 谁写的。

### 2026-12-06 — 4.⑤ 正式跑 v2
- **结果**（`runs/web_full2_20261206`，144 次，≈ $6.34）：成功 B0 24 · B1 22 · M 22 · R 23 · RH 17 · B2 24；耗时 20.7 / 30.1 / 22.6 / 32.5 / 45.3 / 19.8 s；调用 7.5 / 10.5 / 7.2 / 7.0 / 9.7 / 5.2。R 对 B1：调用 0.66 ❌、耗时 1.08 ❌、成功 +4 pp ✅。
- **修正生效**：`<invoke` 0 次；L3 不再停在 Loading；L4 旧表格多发货消失（R、M 3/3；剩下 3 次是模型自己数错）。去掉伪标记后 B1 耗时 −43%，v1 里 R 的领先有一部分来自 B1 被拖慢。
- **新问题「看完就忘」**：模型把读到的内容写进 note，不再用 `read` + `var`（read 步数 B1 25 → 9、M 40 → 9、R 17 → 9、RH 15 → 5）；note 不进历史 → 下次调用不知道 → 来回看到上限。R L3 三次全中、L2 一次；RH L2 三次、L3 两次；M L1 两次；B1 L1 一次。B0 / B2 自带对话记忆，不受影响。
- **顺手修**：B0 P2 r0 崩在 runner 打印上（管道输出 gbk + £）→ `bench_web.py` stdout 改 UTF-8，单独补跑（通过，原记录在 `results_v0.jsonl`）；P3 判分再补「was not shown」等说法，v2 改判 1 次、v1 0 次。
- **验证**：离线 168/168；planner.json 逐条看过 R L2 / L3、RH L2 / L4、B1 L1 / L4、M L1 的失败。
- **待定**：怎么让模型记住看过的内容（推荐 note 进历史）→ 跑 v3。
- **谁写的**：Claude。

### 2026-12-06 — 4.⑤ 正式跑 v1 → 三处修正
- **结果**（`runs/web_full_20261206`，144 次，$6.16）：重判前 R 20/24、RH 16/24，R 对 B1 成功 −12 pp。
- **发现**：① P3 判分器误判 9 次（答案顺带说了 call mom 已完成）；② 驱动只等 `domcontentloaded`，L4 模型拿到旧表格多发 #1007、L3 看到「Loading…」；③ Sonnet 5.5 回复里夹 `<invoke>` 伪标记（B1 41%、M 56%、R 52%、RH 19%），R 有 15 次回复没有 JSON。
- **修了什么**（Haichuan 三项都选推荐）：判分器分句 + `scripts/rejudge_web.py` 重判（v1 重判后 R 21、RH 18、B0 / B2 24）；`BrowserDriver._settle`（在途请求 + MutationObserver，最多 3 s），动作后、快照前都调用；结构化输出默认开 + 可选 `note`。
- **验证**：离线 168/168（新增驱动等待的有 / 无对照、判分 v1 真实答案、重判脚本）；冒烟 3 12/12，`<invoke` 0 次。
- **谁写的**：Claude。

### 2026-12-06 — 4.⑤ 冒烟（六组 × L1 + P1）
- **结果**：修完后 12/12 通过（REPORT `runs/web_smoke_20261206/REPORT.md`）。平均耗时 B0 25.1 / B1 37.6 / M 30.9 / **R 21.4** / RH 30.7 / B2 24.3 s；调用 8.0 / 10.0 / 7.5 / **5.5** / 8.0 / 5.0。R 对 B1：调用 0.55（线 ≤0.50，差一点）、耗时 0.57 ✅、成功持平。R 的时间几乎全在等模型（L1：29.0 / 29.7 s），执行本身 < 1 s。
- **发现**：① R 段很短（平均 1.4 步/段）：每次翻页模型都停，因为下一页的标签没见过，不能猜（提示词要求）——跨页只能靠 ⑥ 的技能重放。② B2（browser-use 1.0）很强：L1 8 次调用 / 30.9 s / $0.033（一次调用里的 Python 能做多个动作）。③ Sonnet 5.5 在不带工具的请求里常先写 `<invoke …>` 伪标记，浪费输出、偶尔整条作废。
- **修了什么**：B2 起不来 = Playwright 完整版 chrome.exe 在本机 WinError 14001 → 改用其他组同样在跑的 `chrome-headless-shell.exe`；B2 输出路径改绝对路径；runner 遇 API 侧错误（RH 碰到一次 500）整次作废、30 s 后重跑（最多 2 次，花费照计）；report 在 GBK 控制台打印崩溃。
- **结构化输出**：`predict/schema.py` 按驱动生成分段 JSON schema（`output_config.format`），真 API 四种 schema 都被接受。第二轮冒烟（B1 / M / R / RH）5/8：R / RH 因 schema 里 `expect` 可选、在单选框那步不写期望 → 已改成必填；M 在 L1 绕圈到 31 次上限（推测：回复只能是 JSON，没地方先写一句推理）。L1 / P1 是冻结任务，不在上面继续调 → **默认关**（= 冒烟 1 配置），开不开待定（BENCH_WEB §7.1）。
- **验证**：离线 165/165（新增 API 失败重跑、schema 与真实计划对照、B2 绝对路径）。本轮花费 ≈ $0.80。
- **待定 / 待审**：正式跑（约 $30–40，赠送额度 12-13 到期）；结构化输出；BENCH_WEB §7.1 细则。
- **下一步**：Haichuan 点头后正式跑 → REPORT → ⑥。
- **谁写的**：Claude。

### 2026-12-06 (07:20) — 4.⑤ 对照组 + 运行脚本
- **做了什么**：`benchmarks/web/arms.py`（六组一个入口）：R / RH / M / B1 都走 `run_task`，B1 / M 用不写预期的提示词（`SYSTEM_NOEXPECT`），`validate` 加 `max_steps` / `expectations` 参数；B0 = `PageComputer`（computer use 工具集映射到同一个无头 Chromium）+ `agent.py` 加 `system` / `max_seconds` 参数；B2 = browser-use 1.0.9，装在独立 `.venv-bu`，`arm_browser_use.py` 子进程跑。`run_task` 加 `max_seconds`。`scripts/bench_web.py`（交替顺序、逐条落盘、续跑、总预算闸）、`scripts/report_web.py`（汇总、通过线、B1→M→R 拆分）。商店帮助页补站点导航（没有地址栏的 B0 也能回购物车）。
- **发现**：browser-use 1.0 是重写版（模型写 Python、在 CDP REPL 里执行），默认用它的**云浏览器**、默认开遥测、默认每次多调一次模型自评 → 改成本地 Chromium、关遥测和更新检查、关自评（写进 BENCH_WEB §7）。
- **验证**：`tests/test_bench_web_runner.py` 7 个：假 Anthropic 客户端经真运行脚本 + 真站点跑通 R / M / B1（L4 调用 1 / 2 / 7，判定全过、REPORT 通过线 0.14 ✅、续跑跳过已有）和 B0；PageComputer 点击 / 打字 / 新标签页 / Ctrl+W；B2 结果解析与成本换算。B2 没 key 时干净失败。离线 163/163。未花 API。
- **待审**：BENCH_WEB §7 细则（尤其「不写预期时 done 带步骤不算数」、browser-use 默认设置的四处改动）。
- **下一步**：充值 + API key → 冒烟 → 正式跑。
- **谁写的**：Claude。

### 2026-12-06 (06:10) — 4.④ 本地站 + 任务 + 判定器
- **做了什么**：`benchmarks/web/`：`server.py`（静态页 + JSON API，服务器端状态，`/__reset` 按种子重置、`/__state` 给判定器）、`data.py`（商品 / 邮件 / 订单 / 预订种子）、`sites/` 4 个站（shop、mail、admin 带确认弹窗和分页、booking 两步表单带电话校验）、`tasks.json`（8 任务 × 2 组参数，冻结）、`judges.py`。计划格式加 `answer`（Q7）。
- **驱动修正**：① `value_equals` 对复选框 / 单选读勾选状态（原来比较 `value="on"`）；② 列表截断 15 → 50（books.toscrape 50 个分类的侧栏被截，模型看不到 Poetry）；③ aria_snapshot 的 YAML 单引号行先拆包（否则这些行不截断、不计数）。
- **验证**：`tests/test_bench_web.py` 14 个：5 个本地任务 × 2 组参数都用参考计划经真浏览器做完并判定通过；没动过的站全判失败；错选、错优惠码、电话格式失配都被执行器看到。公开 3 个任务参考计划联网冒烟：P1 两组过，P2 / P3 可解（P2 判定放宽为书名前缀 + 价格）。离线 156/156。
- **下一步**：4.⑤ 运行脚本 + 对照组；开跑前要充值 + API key。
- **谁写的**：Claude。

### 2026-12-06 (05:00) — 4.④ 浏览器 benchmark 设计 v1
- **做了什么**：起草 `docs/BENCH_WEB.md`（8 个任务 + 判定、六个对照组、指标、预算粗估、通过线），Haichuan 拍板 Q1–Q8 全部按推荐；DESIGN_PREDICTIVE §4 指向它。
- **决策**：见 Decisions 2026-12-06「浏览器 benchmark v1」。
- **注意**：跑 ⑤ 要约 $30–40，余额按记账约 $5 → 需充值；本 shell 没有 `ANTHROPIC_API_KEY`。
- **下一步**：搭本地 4 站 + 服务器 + 判定器。
- **谁写的**：Claude 起草，Haichuan 决策。

### 2026-12-06 (04:30) — 4.③ Playwright 浏览器驱动
- **做了什么**：Haichuan 同意后装 playwright 1.65.3 + Chromium（`.[browser]` 可选依赖）。`drivers/browser.py`：`BrowserDriver`（get_by_role 语义定位、只认可见元素、多个匹配要求 `within`、`within` 支持 `{role, text}` 定位列表行、伪角色 `text`、select / 复选框 set_value、新标签页自动跟随、7 个本地预期）+ `compress_aria`（去链接地址、长文本截断带 `…`、长列表留 15 个）。本地测试站 `tests/web/shop`（搜索 → 结果延迟 300 ms 出现 → 购物车 → 下单，localStorage 存状态）。细则 12–19 写进 DESIGN_PREDICTIVE §5，待 Haichuan 审。
- **踩坑**：① `time.sleep` 轮询时同步版 Playwright 不处理事件，`page.url` 一直是旧值 → 驱动接口加 `sleep()`，浏览器用 `page.wait_for_timeout`；② `context.on("page", list.append)` 报错（Playwright 要给回调挂属性）→ 改成 lambda；测试的「没装 Chromium 就跳过」原先吞掉了所有异常、把这个错误藏成了 skip → 只在缺浏览器时跳过。
- **验证**：`tests/test_browser.py` 8 个（无头，不碰桌面窗口，约 7 s）；离线 141/141。
- **没做**：真模型规划没跑（本 shell 没有 `ANTHROPIC_API_KEY`）；本地站还没有商品详情页。
- **下一步**：Haichuan 审 §5；4.④ benchmark 任务清单 + 通过线（Claude 出方案）。
- **谁写的**：Claude。

### 2026-12-06 (03:40) — 4.② 共享核心 + 驱动接口
- **做了什么**：按方案 A 新增 `reflex_replay/drivers/`（`base.py` 接口 + `DriverError`；`desktop.py` 包装现有 Replayer，新增 UIA → 缩进文本快照；`browser.py` 骨架，动作 / 预期键名已定）和 `reflex_replay/predict/`（`plan.py` 回复校验 → 技能格式步骤；`planner.py` 提示词 + 调模型，无效回复纠正一次；`executor.py` `run_segment` / `run_task`；`escalate.py` 多等一次 → 整段重规划，连续 2 次失败附截图）。实现细则 11 条写进 DESIGN_PREDICTIVE §5，待 Haichuan 审。
- **验证**：新增 `tests/test_predict.py` 28 个（假商店站点跨页执行、read 变量、post 失配描述、慢元素重试、不可逆确认、重规划 + 截图、停止条件、假 Anthropic 客户端、桌面驱动包装）；离线 134/134。顺手修 `test_sdk` 3 个用例：依赖进程里有 API key（本 shell 没有），改为测试内设假 key。
- **没做**：真机 / 真模型都没跑；编译技能并入 ⑥。
- **下一步**：Haichuan 审 §5 细则；4.③ Playwright 驱动（需同意安装 playwright + Chromium）。
- **谁写的**：Haichuan 定方案 A，Claude 实现。

### 2026-12-06 (03:00) — DESIGN_PREDICTIVE v1 定稿
- **做了什么**：Haichuan 拍板 P1–P10，全部按推荐（P1 分段 ≤8 步 · P2 受控谓词 · P3 role+name · P4 aria 树 · P5–P10 按草案）；设计文档改为 v1，Roadmap 4.① 勾选。§4 通过线仍为建议，4.④ 定任务时再确认。
- **决策**：见 Decisions 2026-12-06。
- **下一步**：4.② Claude 出模块划分方案（drivers / predict 与现有 replay、checks 的边界），Haichuan 确认后实现。
- **谁写的**：Haichuan 决策，Claude 整理。

### 2026-12-06 (02:40) — 转到 Claude Code
- **做了什么**：Haichuan 决定之后在 Claude Code 里继续做 Reflex；新增 `CLAUDE.md`（开工读什么、分工 / 进度 / 提交规则、环境、测试命令）。
- **下一步**：不变——Haichuan 拍板 DESIGN_PREDICTIVE P1–P10。
- **谁写的**：Claude。

### 2026-12-04 (10:10) — 预测执行设计草案 v0
- **做了什么**：`docs/DESIGN_PREDICTIVE.md`：目标与时间模型、竞品差异（browser-use / Stagehand / UFO² / Accio / Speculative Actions）、流程、P1–P10 选项 + 推荐、验收对照组（B0 截图 / B1 文本树逐步 / B2 browser-use / R）。
- **发现**：「一次多步 + 校验」已有 UFO² 投机多动作、browser-use 多动作；差异点只能是每步可核对的预期状态（可跨页连续执行）+ 沉淀技能 + 拆分数据。
- **下一步**：Haichuan 拍板 P1–P10。
- **谁写的**：Claude 起草，待 Haichuan 决策。

### 2026-12-04 (09:55) — 方向调整：预测执行，主攻 browser use
- **做了什么**：讨论项目意义与初衷。结论：现在的重放层只覆盖重复任务；人比 AI 快在连续感知、预判、只在意外时思考、肌肉记忆；Reflex 补上「预判 + 意外才调模型」就能加速没见过的任务。定为 project（不做 app），主攻 browser use，桌面作泛化证明。Roadmap 新增 §4。
- **决策**：见 Decisions 2026-12-04「转向预测执行」。
- **下一步**：4.① 设计文档（Claude 出方案，Haichuan 拍板）。
- **谁写的**：Haichuan 定方向，Claude 整理。

### 2026-12-04 (04:20) — 重启后经 MCP 复核
- **验证**：reflex-mcp 04:13 启动（新代码）；list_skills 11 个，全部带 task / example_params；notepad_append_line 经 MCP 重放（文件末尾有换行时）5.05 s、0 调用，todo.txt = 原两行 + 新一行。
- **下一步**：PyPI。
- **谁写的**：Claude；Haichuan 重启 app。

### 2026-12-04 (04:15) — 经 MCP 学会新技能；D88 / D89
- **做了什么**：重启 app 后经 MCP 调 `learn_skill`（notepad_append_line，workdir `sandbox/mcp_learn`）→ 4 分钟、$0.148，3 次冷启动全过，7 步 3/3。经 MCP 用新内容重放 4.73 s 通过，但 todo.txt 只剩新的一行：Ctrl+End 后打字被编成 `set_value`（整体替换），判定只查「包含」没发现 → D88。`scripts/learn_from_records.py`（任意技能用已有录制重学）按新规则重学 8 步 3/3（保留 Ctrl+End，判定加 `file_ends_with` + 原内容保留）；`scripts/run_skill.py` 重放：原内容保留，但新行接在上一行末尾（学习后文件末尾没有换行）→ D89 `file_last_line`，并把这一局限写进 README。期间 runner 被半截写入的任务文件弄崩 → 加固（os.replace、单任务异常不退出、读前等 0.3 s）；学习脚本加 faulthandler（每 90 s 打印调用栈，便于查卡住）。
- **验证**：离线 106/106。
- **待办**：桌面 app 里的 reflex-mcp 还是旧代码，需重启 app。
- **谁写的**：Claude；Haichuan 重启 runner / app。

### 2026-12-04 (03:35) — 桌面 app 不传 key：D86 / D87
- **做了什么**：Haichuan 设好用户级 `ANTHROPIC_API_KEY`（检查：`sk-ant-`、106 字符，未打印）并重启 app；新进程 03:27 启动（晚于 03:26 的设置），learn 仍报无 key → MCP 客户端只给 stdio 服务器传白名单环境变量。D87：`load_user_env()` 从 HKCU / HKLM Environment 补齐缺失的变量。另发现 app 起了 2 个 reflex-mcp 进程 → D86 文件锁跨进程互斥。新增 `scripts/check_api_key_env.py`、`check_mcp_process_env.py`、`check_load_user_env.py`（都只读、不打印 key）。
- **验证**：离线 103/103；Windows 上去掉 key 的进程经 D87 读到 key。
- **下一步**：再重启 app，重测 learn。
- **谁写的**：Claude；Haichuan 设 key、重启 app。

### 2026-12-04 (03:25) — 经 MCP 首测 learn_skill：缺 API key
- **做了什么**：在桌面 app 对话里调 `learn_skill`（notepad_append_line，workdir `sandbox/mcp_learn`）→ job 6.5 s 失败，3 次冷启动 0 s / 0 调用；`scripts/show_run.py` 看 summary：认证错误——桌面 app 启动的进程没有 `ANTHROPIC_API_KEY`（key 只在 VS Code 终端里）。改：`learn()` 在碰桌面前先查 key（`sdk.has_api_key` / `NO_KEY` 说明怎么设）；冷启动 error 原因写进 notes；`run_skill` 无 key 时自动关回退并注明。
- **验证**：离线 101/101。
- **下一步**：Haichuan 设用户级环境变量、重启 app，重测。
- **谁写的**：Claude。

### 2026-12-04 (03:20) — 技能描述与示例参数（D85）；README MCP
- **做了什么**：`learn()` 把参数值存为 `example_params`，`list_skills` 返回；`scripts/backfill_skill_meta.py` 给 T1–T6 补任务描述、check（= bench 终态检查）、示例参数，给 T7–T10 补示例参数；README 加「Use it from Claude (MCP)」（Claude Code / 桌面 app 配置、工具说明）。
- **验证**：离线 99/99；MCP 冒烟：list_skills 带描述与示例，run_skill T4（补 check 后）2.09 s 通过。
- **注意**：桌面 app 里正在跑的 reflex-mcp 进程还是旧代码（看不到 example_params），重启 app 后才更新。
- **下一步**：learn_skill 实测。
- **谁写的**：Claude。

### 2026-12-04 (03:15) — MCP 在 Claude 桌面 app 里实测通过
- **做了什么**：设置里显示「No servers added」→ 查出商店版 18.x 实际读 `%LOCALAPPDATA%\Claude-Data\claude_pzs8sxrjxfjjc\claude_desktop_config.json`（之前写的 Packages\…\Roaming 副本不被读取）；app 运行时会改写该文件 → `register_desktop_mcp.py --wait-exit` 等 app 退出后再改（已备份 `.bak-20261204-031308`）。重启后 `reflex` 状态 announced，4 个工具经桌面 app 转到本对话。
- **验证**：list_skills 10 个（不可逆步标出 calc_to_notepad / notepad_save）；run_skill edge_print_pdf（page → test.pdf）7.43 s、0 调用、%PDF；calc_to_notepad 不带开关被拒，Haichuan 确认后带 `allow_irreversible=true` 执行，5.07 s，result2.txt = 9。
- **发现**：T1–T6 技能是 SDK 之前编译的，没有 `task` 描述和 `check`，list_skills 里 task 为空，Claude 只能靠技能名猜用途。
- **下一步**：learn_skill 实测；补描述；README。
- **谁写的**：Claude；Haichuan 重启 app、确认不可逆步。

### 2026-12-04 (03:10) — 接入 Claude 桌面 app
- **做了什么**：本机没有 Claude Code CLI；Haichuan 选接 Claude 桌面 app。`scripts/register_desktop_mcp.py`（先预演、备份，只加 `mcpServers.reflex`）：商店版配置在 `%LOCALAPPDATA%\Packages\Claude_pzs8sxrjxfjjc\LocalCache\Roaming\Claude\`，原先无配置文件；写入 `reflex-mcp.exe --skills-dir D:\Reflex\skills`。
- **下一步**：重启 app，对话里实测。
- **谁写的**：Claude；Haichuan 同意改配置。

### 2026-12-04 (03:05) — MCP server 实现 + 冒烟通过
- **做了什么**：`reflex_replay/mcp_server.py`（工具主体 `Reflex` 类不依赖 SDK，可单测；`Desk` 锁保证同一时间只有一个任务操作桌面；`Jobs` 后台线程跑 learn，日志进 job、打印重定向到 stderr；`gate` 拦不可逆步；SDK v2 `MCPServer`，v1 回退 `FastMCP`）；回退加金额上限 `Fallback(max_cost_usd=)`，`run(max_fallback_usd=)`；pyproject 加 `[project.scripts] reflex-mcp`、extra `mcp`；`scripts/install_extras.py`（卸旧 reflex-agent、`pip install -e .[mcp]`）、`scripts/mcp_smoke.py`（stdio 客户端）、`scripts/check_claude_code.py`。
- **验证**：离线 99/99（新增 `tests/test_mcp.py` 5 个、回退金额上限 1 个）；冒烟：工具 4 个，`list_skills` 10 个，`run_skill` T4 经 MCP 2.15 s / 0 调用 / 判定通过，未知 job 正确报错。
- **发现**：`calc_to_notepad` 有 1 个不可逆步（保存对话框 Return）→ 经 MCP 调用会先被拒，需确认。
- **下一步**：接 Claude Code。
- **谁写的**：Claude 实现与实跑。

### 2026-12-04 (03:00) — 用户版 ② MCP 接口定稿（D82–D84）
- **做了什么**：查 MCP Python SDK 现状：v2 用 `from mcp.server import MCPServer`（`FastMCP` 路径已移除，协议 2026-07-28）；stdout 是协议通道，不能打印；Claude Code 主对话里超过 2 分钟的调用转后台、stdio 空闲 30 分钟，但有桌面版约 60 s 取消的报告 → learn 必须是后台任务。定 M1–M3。
- **下一步**：实现。
- **谁写的**：Claude 调研与提方案，Haichuan 拍板。

### 2026-12-04 (02:45) — 用户版 ① 完成：10 任务 7.0×
- **做了什么**：learn T10（$0.33）冷启动 3/3，但录制是「进文件夹 + 双击文件」，book 参数未用 → D79 路径参数派生 `{book:dir}` / `{book:name}`，复用录制清理 → 8 步 3/3；热 5/5 6.1 s，冷 3/3 42.7 s。T1–T10 全量回归：T9 0/5（学到 1 s 启动超时 → D80；被强杀的 Word 重开上次文档 → 正常关闭扩到 Word / Excel / 画图），T2 1/5（临时菜单宿主窗口 → D81）。修完再跑 50/50。`benchmarks/clean/T7–T10.json` 由 learn 运行目录补算；manifest、report.py（10 任务名）、REPORT.md、speed.png（云端 matplotlib 生成后写回）、README（10 任务表、SDK 用法、局限、路线图）更新。
- **验证**：热 50/50；合计冷 434.1 s → 热 62.2 s（7.0×）；离线 93/93。
- **下一步**：用户版 ② MCP server；发帖草稿数字改为 10 任务。
- **谁写的**：Claude 实现与实跑。

### 2026-12-04 (01:50) — T9 通过
- **做了什么**：learn T9 首轮（$0.20）冷启动 3/3，但 `learn()` 报「每次都有参数没用上」：Word 另存 PDF 默认名 report.pdf 正好等于参数，doc 从最近文件 / Explorer 打开 → 技能不参数化，按设计拒绝。改任务：pdf = `exported.pdf`，提示「文件 > 打开 > 浏览，输入完整路径」。录制发现「保存类型」点的是组合框里的下拉按钮 → D69 扩展；「发布后打开文件」复选框 Word 会记住 → D78 录最终勾选状态。重录（$0.23）→ 清理 21 次试跑，10 步 3/3。
- **验证**：热 5/5 11.3 s；冷 3/3 89.2 s（7.9×）；离线 92/92。
- **已知**：技能未操作「发布后打开文件」（首轮已被取消勾选、Word 记住）→ 依赖该设置；若被勾上，发布后会打开 PDF 阅读器。
- **下一步**：T10。
- **谁写的**：Claude 实现。

### 2026-12-04 (01:25) — T8 通过；T7 / T8 冷基线
- **做了什么**：learn T8（冷启动 3/3，$0.14）。清理依次卡在：msedge 不在 PATH（D74 App Paths）、D62 等浏览器标题（启动步不再适用）、强杀 Edge 后的「还原页面」（D75 先 WM_CLOSE；`scripts/edge_reset.py` 清掉残留提示）。Haichuan 看到网页被 Chrome 打开并切了桌面 → 查出清理删掉启动步后，D17 把 Edge 地址栏「Ctrl+L + 路径 + 回车」误编成 `launch explorer.exe page.html`，交给默认浏览器 Chrome → D17 限定 Explorer + 文件夹；D77 浏览器地址栏 → `launch msedge.exe <page>`（主窗口才算，另存为对话框不算）。之后 Ctrl+P 后 3 s 内打印预览没出来 → D72 扩到启动步（等页面稳定）+ 快捷键超时 6 s。D76（SwitchToThisWindow）会切虚拟桌面，未测即撤回。
- **验证**：`learn(records=)` → `edge_print_pdf.v1.json` 5 步 3/3；热 5/5 7.2 s；冷 3/3 49.2 s（6.8×）；T7 冷 3/3 64.7 s（6.7×）；离线 91/91。
- **待处理**：Haichuan 的 Chrome 里可能留有一个 Reflex T8 标签页（在他已开的窗口里打开，未自动关）。
- **下一步**：T9。
- **谁写的**：Claude 排查与实现；Haichuan 发现 Chrome 问题。

### 2026-12-04 (00:50) — T7 通过：画图异步缩放（D70 / D72）
- **做了什么**：重录 T7（$0.24，D69 读到 PNG）。清理仍不过：探测显示第 10 步后图是 400×300。逐个排除：写值后等稳定（D70）、真鼠标点 OK（D73）、窗口相对坐标（D71）、前台写值 + Tab（XAML 提交）都不是；截图看到 Invoke 后画布已是 200×150 但存出来的是原图像素；在 Ctrl+Shift+S 前插 1.5 s 延迟 2/2 通过 → 画图在对话框关闭后才异步缩放。D72：下一步是没目标可等的键盘步时，本步后等整个窗口读数稳定；D70 同用此等待。D71 / D73 / 前台写值撤回。新增 `scripts/probe_skill.py`（重放前 N 步 / 探测 / 截图 / 列按钮坐标）。
- **验证**：`learn(records=)` 清理 15 → 11 步、3/3 验证 → `skills/paint_resize.v1.json`；热 5/5，9.6 s；离线 89/89。
- **下一步**：T7 冷基线，再 T8。
- **谁写的**：Claude 排查与实现。

### 2026-12-04 (00:05) — T7 画图：两轮 learn 未通过清理，修 D66–D69
- **做了什么**：learn T7 ×2（冷启动 6/6 全过，72–134 s、10–19 次调用，$0.58）。第一轮 3 条录制都编不出来：开始菜单点击启动没有程序名、Save as 下拉列表被录成点桌面图标 → D66。用 `learn(records=)`（D67）复用录制再编：Open 对话框文件名框 set_value 被拒（Cua 视为下拉选项）→ D68 退回点击 + 粘贴；启动等待被输入法窗口提前放行 → D61 忽略系统窗口、等 10 s；存出来的是 AVIF：D66 丢掉的那下其实是选 PNG → D69 录组合框选中值；`image_size` 加格式须与扩展名一致；D62 不再等开始菜单窗口。第二轮重录后发现 D69 读值早了一步（读到选之前的值）→ 改为读后续 2 个动作前的值、取最后一个。
- **验证**：离线 89/89；T7 尚未通过。
- **发现**：画图 Save as 对 Claude 冷启动也难（3 次 15–24 步，一次文件名写成相对路径致参数未用）。
- **下一步**：重录 T7。
- **谁写的**：Claude 实跑、排查、实现。

### 2026-12-03 (23:40) — T7–T10 接入 bench（D65）
- **做了什么**：`bench.py` 加 `APP_TASKS`（模板 + 参数 + 判定）与夹具（PIL 画 png；手写最小 docx / xlsx，无需 openpyxl）、独立判定（PIL 尺寸、`%PDF-` 头、xlsx 文本）；重放新增 `image_size`，`file_contains` 能读 docx / xlsx / pptx 文本；bench / replay 启动前若 Notepad / 画图 / Word / Excel 开着则拒绝（会被强关）；`scripts/learn_bench.py`、`scripts/check_apps.py`。
- **验证**：离线 88/88。
- **下一步**：learn T7。
- **谁写的**：Claude 实现；Haichuan 选任务。

### 2026-12-03 (23:25) — T6 查明并修复（D64）；回归 30/30
- **做了什么**：`scripts/probe_t6.py`（重放到 Properties 打开，比较各种点法）、`scripts/cua_tool_schema.py`、`scripts/screenshot.py`（让 Claude 看桌面布局）。结论：新弹出的 Properties 对话框里**第一下点击被吞**，typed `d.click` 和 `call_tool("click")` 都一样，第二下才生效（「应用」变亮，确定后只读生效）。不是遮挡（挪开窗口照样失败）。Cua 快照里复选框 value 为空，读不到勾选状态 → 用 Win32 `BM_GETCHECK` 读（按标签找 Button 子窗口，去掉 `&`）。
- **决策**：D64，见 Decisions。
- **验证**：离线 87/87；T6 3/3（4.5 s）；T1–T6 ×5 = 30/30。
- **下一步**：T7–T10。
- **谁写的**：Claude 排查与实现；Haichuan 配合挪窗口。

### 2026-12-03 (23:15) — SDK 冒烟通过；修 D58–D63；发现 T6 环境回归
- **做了什么**：`sdk_smoke.py` 实跑 5 次。前 4 次各失败在一处：(1) Save as 里的 Return 被编成后台窗口键，发给了主窗口 → D58；(2) `路径\n` 关掉对话框，录制器把主窗口当打字窗口，粘贴发给了当时最前的 Claude 桌面 app → D60（取打字前窗口 + 键盘步无应用一律拒绝）；(3) 上一次的 Notepad 还开着，launch 后的检查被旧窗口满足，文字写进旧文件（回退 Claude 主动放弃，没覆盖）→ D61；(4) Ctrl+Shift+S 后没等对话框，键盘抢跑 → D62；(5) 文件名框仍是前台粘贴 → D63 录制器拆开结尾回车，编成 set_value + Return。另：唯一候选失败时保留，修复后存为新候选（D59）。
- **验证**：第 5 次 learn → 6 步清理到 5 步，3/3 验证，存为 v1 正式版；run 1（目标文件已存在）回退 1 次加可选步 → v2 候选；run 2（中文参数）0 调用 3.92 s 通过 → v2 转正。离线 84/84。
- **回归**：T1–T5 过；T6 0/8。关掉 D61、挪开遮挡的窗口、直接用 e93d986 旧代码都一样失败 → 12-01 之后环境变了（推测 Windows / Explorer 更新），不是本次改动。截图显示点完「只读」后「应用」仍是灰的 = 后台点击没生效。
- **下一步**：查 T6；再做 T7–T10。
- **谁写的**：Claude 实现、实跑与排查；Haichuan 配合挪窗口。

### 2026-12-03 (23:00) — SDK 初版（离线通过，待实跑）
- **做了什么**：包 `reflex/` → `reflex_replay/`（pyproject 名 `reflex-replay` 0.1.0.dev0，pytest 加 pythonpath）；新增 `home.py`（`~/.reflex` / `REFLEX_HOME`）、`env.py`（workdir 快照/还原，拒绝家目录/盘根/超 2000 文件或 200 MB；`Desktop.tidy()`）、`checks.py`（判定谓词白名单 + Claude 一次提议 + 当场验证）、`sdk.py`（`learn` / `run` / `list_skills`）；重放新增 `file_contains` 谓词（UTF-8 / BOM / UTF-16 / ANSI 都能读）；`scripts/sdk_smoke.py`。
- **规则**：清理验证通过 → 正式版本；否则存为候选，下次 `run()` 干净通过才转正（复用 D24）。learn 结束不还原 workdir（保留最后一次通过的结果），只关窗口。
- **验证**：离线 80/80（新增 `tests/test_sdk.py` 18 个）。未实跑。
- **已知限制**：读屏取值（D37 `--probe-reads`）还没接进 learn；两个 Cua Driver 实例同进程（录制器 + 重放器）未验证。
- **下一步**：实跑 sdk_smoke。
- **谁写的**：Claude 实现与单测；Haichuan 定 U5 / U6。

### 2026-12-03 (22:40) — 用户版 ① SDK 接口定稿 D52–D55
- **做了什么**：定 U1–U4；查 PyPI：`reflex-agent` 已被占，`reflex-replay` 未占；DESIGN 新增 §14。Benchmark 扩到 10 的方式：用 SDK 在新应用上做 T7–T10（不走 bench 旧流程）。
- **发现**：用户任务清理时要重放几十次，每次都有真实副作用（文件改名后第二次就失败）→ 需要环境重置，新增 U5。
- **下一步**：Haichuan 定 U5，然后实现。
- **谁写的**：Claude 提方案，Haichuan 拍板。

### 2026-12-03 (22:30) — 开工用户版 + Roadmap 重排
- **做了什么**：发帖搁置；用户版顺序定为 pip + SDK → MCP → 副作用自动识别 → 收信号 → 按反馈补强；⑥ 拆进用户版。
- **决策**：见 Decisions 2026-12-03。
- **下一步**：① SDK 接口，Haichuan 定 U1–U4。
- **谁写的**：Claude 提方案，Haichuan 拍板。

### 2026-12-03 (22:20) — 发帖草稿 + 问卷
- **做了什么**：r/ClaudeAI、Show HN、Discord（Cua / Claude Developers）三份英文草稿 + 3 题中文问卷，存 claude.ai 项目文档 `claude/reflex-launch-posts.md`（不进 repo）。
- **建议（待 Haichuan 定）**：r/LocalLLaMA 规则要求内容与本地 AI 相关并限制自我推广 → 换成 Show HN。
- **下一步**：定渠道 → 发帖 + 发问卷 → 记录链接与试用信号。
- **谁写的**：Claude。

### 2026-12-03 (22:15) — GitHub 仓库补齐
- **做了什么**：`gh repo edit` 设描述（一句话 + 6.9×）和 10 个 topics（computer-use、ai-agents、llm-agents、desktop-automation、windows-automation、ui-automation、rpa、claude、anthropic、python）；一次性脚本跑完移到 `runs/`。`pyproject.toml` 加 `[project.urls]`。
- **验证**：`gh repo view` 显示描述、topics、PUBLIC、apache-2.0。
- **决策**：Haichuan「先把仓库补齐」。
- **下一步**：发帖 + 问卷。
- **谁写的**：Claude。

### 2026-12-01 (08:45) — repo 转 Public
- **做了什么**：`gh repo edit --visibility public`（一次性脚本，跑完移到 `runs/`）。
- **验证**：`gh repo view` → PUBLIC，license 识别为 apache-2.0；外部访问 README 正常显示（GIF、对比图、结果表）。
- **决策**：Haichuan「转」。
- **下一步**：发帖 + 问卷收集试用信号。
- **谁写的**：Claude。

### 2026-12-01 (08:40) — 公开前：历史改写 + LICENSE
- **做了什么**：一次性脚本（跑完移到 `runs/scrub_history.py`，不进 git）逐个重建 25 个提交：作者 / 日期 / 提交说明不变，只把 V0.1 换成删掉 §18 的版本，progress.md 里引用的旧提交号换成新的。先 dry run 再实跑；旧历史备份 `runs/pre-scrub-20261201-083547.bundle`；`--force-with-lease` 强推，本地旧对象已清。加 `LICENSE`（Apache-2.0 官方原文）。
- **验证**：新历史所有文本文件不含个人信息关键词；最终文件树与改写前只差 progress.md 那一个提交号；作者 / 日期 / 说明一致；origin/main = `0bee19b`。
- **决策**：Haichuan「都按照推荐」（改写历史 · Apache-2.0 · 保留「简历版」）。
- **注意**：旧提交在 GitHub 上只能凭完整提交号直接打开，且这些提交号从未公开（progress 里唯一引用已替换）。
- **下一步**：Haichuan 确认后切换 Public。
- **谁写的**：Claude。

### 2026-12-01 (08:30) — ⑤ README + demo GIF；公开前清理
- **做了什么**：`scripts/demo_gif.py` 录 T3 后台重放 + 用户同时在另一窗口打字 → `docs/demo.gif`（0.4 MB，57 帧；4.68 s，打字 143 字 0 丢）。按 DWM 窗口层级合成：只保留计算器、Notepad、打字窗口，另存为对话框灰块遮住，其他窗口涂白，裁掉任务栏。README 重写为英文：一句话、GIF、6 任务结果表 + `speed.png`、扰动结果、Mermaid 架构图、技能 JSON 样例、上手命令、目录、局限、路线。V0.1 §18（个人背景 / 求职）及相关 3 处删除。
- **验证**：README 每个数字对照 `benchmarks/REPORT.md`；命令参数对照脚本 argparse；GIF 逐帧检查无隐私泄露；tracked 文件 secret scan 无 key / 邮箱 / 电话，个人信息只在 V0.1 §18（已删）。
- **待定（Haichuan）**：① §18 仍在 git 历史里，转 Public 前选：只加新提交 / 改写历史 / 新建单提交仓库；② 许可证（pyproject 写 Apache-2.0，V0.1 §17.3 写「待确认」，还没有 LICENSE 文件）；③ 文档里「简历版」字样是否改名。
- **下一步**：定完 ①–③ → 转 Public → 发帖收集试用信号。
- **谁写的**：Claude（Haichuan 授权「你直接开始吧」）。

### 2026-12-01 (08:25) — ⑤ Benchmark 6 任务完成：合计 6.9×，T4–T6 零人工
- **做了什么**：T4 查找替换 / T5 新建文件夹 + 移动 / T6 设只读（bench 定义 + 离线测试）；冷启动 ×3、录制 ×3；`scripts/build_skill.py`（选录制 → 自动清理 → 后台编译 → 验证）；`scripts/report.py` + `benchmarks/manifest.json` → `REPORT.md` + `speed.png`（dataviz 规范，配色经校验）；清理报告复制到 `benchmarks/clean/`（runs/ 不进 git）。
- **结果**：热重放 30/30、前台步 0，提速 5.0–10.7×、合计 6.9×；T4 中文词边界 3/3；同时打字 T4 / T5 0 丢，T6 丢 1–15。
- **过程中修的**（DESIGN §13.2）：Notepad 记住查找内容 → 清理器永不删带参数的步、优先选用上全部参数的录制；剪贴板残留 → 每轮清空；菜单短暂不可用 → 等可用；同窗口导航被当对话框 → 按窗口 ID 判断；Run 参数进 launch；映射表 +3。
- **API**：+$0.83（冷启动 $0.39 + 录制 $0.44）。
- **下一步**：README。
- **谁写的**：Haichuan 决策（「A」「都按照推荐来」），Claude 实现 + 经 runner 跑测。

### 2026-12-01 (07:15) — ④ 完成：焦点归还后 T2 打字几乎不丢
- **决策**：D47 = A（Haichuan）。后台步执行后与 post 后各查一次前台，技能窗口抢走了就还回去。
- **结果**：同时打字 T2 丢字 41–47 → 0 / 1 / 0（446 字丢 1），每次归还 1 次；T1、T3 仍 0 丢；速度不变。
- **④ 总结**：弹窗、平移、缩小、边界参数全过；可选步修复 → 候选 → 无文件跳过 9/9；不碰键鼠已由「同时打字」实测（README 可用）。缺口：界面语言未测；「按钮被收进溢出菜单」路径未触发；UIA 多选（根治 T2）留 ⑥。
- **下一步**：⑤ Benchmark 扩到 5–10 任务。
- **谁写的**：Haichuan 决策，Claude 实现 + 经 runner 跑测。

### 2026-12-01 (07:10) — ④ 扰动实测：只剩 T2「全部选择」抢焦点
- **做了什么**：可选步（D44）、无关弹窗只关不写（D45）；扰动工具 `reflex/perturb.py`（popup / move / shrink / typing）+ `scripts/perturb_typing.py`；`--boundary`（T1 / T2 换参数）；找窗口改为「最新出现优先」；启动后不再拉前台（仅后台步时）；窗口列出后被关闭视为无匹配。离线 55/55。
- **结果**：弹窗、平移、缩小、边界参数 全部 3/3；可选步 9/9（修复 → 候选 → 无文件时跳过）；同时打字 T1、T3 0 字丢失，**T2 0/3**——任务都完成，但第 14 步（「更多选项」弹出菜单里点「全部选择」）会激活 Explorer，之后的 ~2 s 按键进了 Explorer。
- **待定 D47**（T2 抢焦点）：
  - A 焦点归还：每步后若技能的窗口从别处拿走了前台，立即还给原窗口；只剩该步本身的约 0.2 s。
  - B 只记缺口：README 写明 T2 有一步会短暂抢焦点。
  - C 绕开弹出菜单：用 UIA SelectionItem.AddToSelection 直接多选（需引入 `uiautomation` / comtypes，属 ⑥ 定位补强）。
- **API**：+$0.12（exists 场景两轮）。
- **谁写的**：Claude 实现 + 经 runner 跑测，Haichuan 决策（「都按照推荐的来」）。

### 2026-12-01 (06:45) — ③b 实测：全后台 15/15，前台步 0
- **结果**：

| 测试 | 结果 |
|---|---|
| 三任务 ×5 | 15/15，`fg_steps` 全 0；3.15 / 7.77 / 4.77 s（前台版 2.92 / 6.38 / 4.82） |
| T3 新参数 ×3 | 3/3，4.65 s |
| T1 回退 rename / exists ×3 | 6/6，修复次 10.50 / 6.84 s、各 $0.020；候选 6/6 转正 |

- **过程中修的**（T2 编译验证两次失败）：① 后台点 ListItem = UIA Invoke = 打开文件（scan_001.pdf 进了 Chrome）→ 小探测 `--only select` 找到「点该行名称格」只选中不打开；② 命令栏按钮名带零宽空格（`重命名\u200b\u200b`，`diag_t2.py` 查出）→ 查找时去掉零宽字符。另：父路径筛完为 0 视为「还没出现」。
- **结论**：三任务不碰键鼠、不抢前台（启动与计算器激活除外）；代价 T1 +0.2 s、T2 +1.4 s（检查更多），合计提速 7.7×（前台版 9.1×）。
- **工具**：`scripts/runner.py`——Haichuan 启动一次，Claude 往 `runs/queue/` 放任务、读结果，免去复制粘贴；只允许 `scripts/*.py` 与 pytest，不经 shell。
- **API**：+$0.12（回退两场景）。
- **下一步**：④ 扰动测试 + 可选步。
- **谁写的**：Claude 实现 + 经 runner 跑测，Haichuan 决策（「都按照推荐来」）。

### 2026-12-01 (07:00) — ③b 全后台：实现 + 离线测试
- **做了什么**：`reflex/background.py`（编译时改写：快捷键 → 菜单 / 命令栏点击、无修饰单键 → 窗口级后台键、改名框打字 → `set_value`、计算器打字 → `keypad`）；`Replayer` 支持 `bg` 键与 `keypad`，驱动调用拆成可替换的小方法；`compile_skill.py --from-skill / --no-background`（重编译后验证重放，通过才写）；回退场景改为测最新版本（`skills.latest`）。
- **决策**：D40 计算器点按钮；D41 编译时改写、出新版本；D42 测试清单（Haichuan 洗澡前：「都按照推荐来」）。
- **顺带修复**：token 过期时重新查找一次；D28 把「启动后的第一个窗口」误判为对话框（合成 T2 测出，真实 T2 只是碰巧没踩到）。
- **验证**：离线 53/53（新增 `test_background.py` 5 个；`test_reads.py` 改为只替换驱动调用、走真实 `act`）。真实录制离线编译：T1 6 步、T2 18 步、T3 13 步，前台键盘步全为 0；`--no-background` 可逐步复现 T2 v1 / T3 v2（T1 v1 只差一个记录字段）。
- **下一步**（Windows，`D:\Reflex`，venv，先关 Notepad）：
  1. `python -m pytest -q`
  2. `python scripts\compile_skill.py --task T1 --from-skill`（→ v2，自带一次验证重放）；T2（→ v2）、T3（→ v3）同上
  3. `python scripts\replay.py --tasks T1,T2,T3 --trials 5`（CSV `fg_steps` 须为 0）
  4. `python scripts\replay.py --tasks T3 --trials 3 --t3 999,1,12`
  5. `python scripts\replay.py --tasks T1 --trials 3 --scenario rename`，再 `--scenario exists`（约 $0.11）
- **谁写的**：Haichuan 决策，Claude 实现。

### 2026-12-01 (06:10) — ③b 后台替代探测：T1 / T2 键盘步都有真后台路线
- **做了什么**：`scripts/probe_bg.py`（每条路线开新应用，效果从新快照 / 磁盘确认，记录目标窗口是否被拉到前台）；跑 4 轮，修了脚本自身 3 个问题（token 过期、命令栏名字、同名按钮两份）。
- **结果**（详见 DESIGN §11.1）：Ctrl+S → 逐级点 `File` → `Save as`；另存为 / 改名框回车 → 窗口级单键；F2 → `重命名`；Ctrl+A → `更多选项` → `全部选择`；Ctrl+X / V → `剪切` / `粘贴`——全部不抢前台。不可行：Ctrl 组合键（PostMessage 不带修饰键）、`invoke_menu`（新版 Notepad 非原生菜单）、计算器按键；计算器点按钮可行但会激活窗口。
- **发现**：元素级 `press_key` 靠 UIA 设焦点，会激活窗口，不算后台；同一按钮可在 UIA 树出现两份，靠父路径区分。
- **下一步**：Haichuan 定 I4（替代规则来源）。
- **谁写的**：Haichuan 跑测，Claude 写探测 + 整理。

### 2026-12-01 (05:10) — ③a 实测：换参数 9/9，T3 自动清理与人工等价
- **结果**：

| 测试 | 结果 |
|---|---|
| 编译探测 | `4053` → 计算器 `Display is 4,053`，整条验证 PASS |
| T3 新参数 3 组 ×3 | 9/9（9 / 12,000 / 2,333,331），4.70 / 4.87 / 4.95 s |
| T3 原参数 ×5 | 5/5，4.82 s（v1 4.37 s → +0.45 s） |
| T1 / T2 回归 ×3 | 6/6，2.92 / 6.38 s |
| T3 自动清理 | 20 → 12 步，与人工等价，62 次 / 9.9 min，3/3 |

- **过程中修的**：探测撞上「设置」窗口里的计算器显示屏副本（UWP 共用 `ApplicationFrameHost.exe`）→ 同应用同文字去重、优先录制过的标题；`replay.py` 多组参数的调试目录互相覆盖 → 目录名带参数。测试 48/48。
- **结论**：T3 技能对任意 a/b/c 都对，不再写死结果；代价是读屏 0.45 s，T3 提速 13.2× → 11.7×。D33 完成：有了读屏，删任何计算器步骤都会被判定拦下。
- **下一步**：③b 全后台。可选：读屏开销优化（§10.3）。
- **谁写的**：Haichuan 跑测，Claude 实现 + 整理。

### 2026-12-01 (04:40) — ③a 参数扩展 + 读屏取值：实现 + 离线测试
- **做了什么**：`reflex/reads.py`（找数、取值、插步）；`compile_record(reads=)`；`Replayer` 支持 `read` 步、`{$变量}`、通配标签（`glob`）；`bench.t3_use(a, b, c)`；`compile_skill.py --version / --probe-reads`（探测后整条重放一次，通过才写文件）；`replay.py --t3 a,b,c`（可重复，CSV 加 params 列）；`auto_clean.py` 沿用最新版本的 `reads` 与版本号。
- **决策**：D36 三个操作数；D37 编译时探测；D38 测试清单。
- **验证**：`tests/test_reads.py` 13 个（合成 T3 录制 + 假计算器 / Notepad：4 组参数结果正确、无读屏步时会写死 4053、非数字读取失败、删消费步时读屏步跟着跳过）；全部测试 47/47。真实 T3 录制离线编译：12 步，读屏步插在启动 Notepad 之后。
- **下一步**（Windows，`D:\Reflex`，venv，先关 Notepad）：
  1. `python -m pytest -q`
  2. `python scripts\compile_skill.py --task T3 --record runs\bench_20261130-121257_claude-sonnet-5-5_rec\T3_1\record.jsonl --drop 12,15,16,20,23,24,45 --irreversible 65 --version 2 --probe-reads`
  3. `python scripts\replay.py --tasks T3 --trials 3 --t3 1,2,3 --t3 999,1,12 --t3 123456,654321,3`
  4. `python scripts\replay.py --tasks T3 --trials 5`
  5. `python scripts\replay.py --tasks T1,T2 --trials 3`
  6. `python scripts\auto_clean.py --task T3`
- **谁写的**：Haichuan 决策，Claude 实现。

### 2026-11-30 (20:00) — 超时自适应：回归无误判，失配发现按步提速或放宽
- **做了什么**：`reflex/timeouts.py`、`scripts/learn_timeouts.py`（导入 49 次历史重放）、`replay(learned=)`；`.gitignore` 加 `skills/.stats/`。补上决策表漏掉的 D27–D28、§8 两行。
- **决策**：D34 公式与存储；D35 冷启动沿用编译默认 + 导入历史。
- **验证**：测试 34/34；回归 15/15（2.85 / 6.25 / 4.37 s，速度不变）；回退 exists 修复次 9.11→7.49 s，rename 10.74→12.03 s（Ctrl+S 超时放宽到 4.5 s，换稳定性）；API +$0.11。
- **下一步**：③ 参数扩展 + 全后台。
- **谁写的**：Haichuan 决策 + 跑测，Claude 实现。

### 2026-11-30 (19:45) — A/B：自动清理版与人工版同速
- **做了什么**：T2 人工版、自动版同时段各重放 5 次（清理时测得自动版慢 0.9 s，需公平对比）。
- **结果**：人工 6.28 s，自动 6.38 s，10/10 通过；差 0.10 s，低于噪声线 → 自动清理的技能与人工一样快。余下 0.1 s 疑为 D28 带入的 2 个多余 `window_gone` 检查（DESIGN §8.3 缺口）。
- **下一步**：② 超时自适应。
- **谁写的**：Haichuan 跑测，Claude 整理。

### 2026-11-30 (19:40) — 轨迹自动清理：T1 完全一致、T2 等价
- **做了什么**：`reflex/cleaner.py` + `scripts/auto_clean.py`；`replay(on_step=)` 探测模式；路线图按「撑起 Benchmark + README」重排。
- **决策**：D29 删 seq 重编译；D30 修通 → 截断 → 精简；D31 最终 3/3；D32 连续块试删；D33 T3 推到 ③。
- **验证**：T1 14→5 步，删除列表与人工版逐个一致（28 次、3.5 min）；T2 46→20 步，同人工步数、组合等价（181 次、33.8 min）；均 3/3、0 调用。测试 28/28。
- **过程中修的 bug**（失败数据见 Experiments）：卡点度量改了两次（失败步自身 seq → 已完成最大 seq → 第一个未走到的步）；探测在 post 失败时也查任务；块删除前只有逐个删（T2 卡在 25 步）；一次写回拿到旧文件 → 之后每次核对 md5。
- **下一步**：② 超时自适应。
- **谁写的**：Haichuan 决策 + 跑测，Claude 实现。

### 2026-11-30 (18:00) — 失配回退实测：两场景 6/6，候选 6/6 转正
- **做了什么**：Windows 实测。先回归（T1/T2/T3 纯重放 3/3，2.85 / 6.07 / 4.07 s，D28 无退化），再两场景各 3 trial（每 trial = 修复次 + 候选验证次）。修 `test_bench` 在 Windows 的 CRLF 写入 bug（测试 19/19）。
- **结果**：

| 场景 | 修复次 | 调用 | 成本 | 候选验证 | 转正 |
|---|---|---|---|---|---|
| 目标改名（rebind） | 3/3，均 10.7 s | 1 | $0.017 | 3/3，2.79 s，0 调用 | 3/3 |
| 文件已存在（插入点 Yes） | 3/3，均 9.1 s | 1 | $0.018 | 3/3，2.91 s，0 调用 | 3/3 |

- **结论**：失配时一次修复约 9–11 s、$0.02（冷启动 v3：16.8 s、$0.034），修好后回到 0 调用热重放。修复次耗时含 3 s 超时判失配，可由 D5 自适应超时压缩。
- **缺口**：exists 候选的「点 Yes」是必经步，文件不存在时会失败 → 需可选步（DESIGN §7.7）。
- **下一步**：Haichuan 选简历版下一项；口头检查待补。
- **谁写的**：Haichuan 跑测，Claude 整理。

### 2026-11-30 (18:30) — 回退实现 + 离线测试
- **做了什么**：`reflex/fallback.py`、`reflex/skills.py`，`replay.py` 接入回退，`scripts/replay.py --fallback / --scenario`；T1 / T3 v1 技能补 D28 检查。
- **决策**：D27 rebind 修复；D28 对话框关闭检查 + `file_updated`（推演场景时发现的漏洞）。
- **验证**：`tests/test_fallback.py` 11/11（假 UI + 假 Claude 跑真实重放循环：改名 → rebind → 候选 → 转正；文件已存在 → 插入点 Yes；第 2 次回退升级接管；预算耗尽失败）；全部测试 16/16。
- **下一步**：Windows 实测 + 填 Experiments，再一起 commit。
- **谁写的**：Haichuan 决策，Claude 实现。

### 2026-11-30 (17:40) — 失配回退设计 v1
- **做了什么**：DESIGN §7 新增回退 + 技能修复设计，F1–F5 逐题定（D22–D26）。
- **决策**：单步优先、连续回退或超 5 回合 → 接管（≤20 回合）；Claude 看 UIA 元素列表 + 截图、按元素编号动作；修复 = 第 k 步替换为 Claude 动作序列，写候选版、下次重放通过才转正；测试场景：目标改名、文件已存在，各 3 次。
- **下一步**：实现 `reflex/fallback.py` + `scripts/replay.py --fallback`；造 2 个失配场景。
- **谁写的**：Haichuan 决策，Claude 整理。

### 2026-11-30 (15:10) — 验证期结束：简历版 Go
- **决策**：Go 条件按里程碑拆分（Haichuan 选 A）。简历版 Go（技术条件达成：3 任务 6.0–13.2×，15/15）；访谈约不到 → 挪到用户版开工前，≥2 个试用信号，发帖回复 / 问卷均可。简历版后期加「收集试用信号」一项（README 完成后发帖更有说服力）。
- **验证期总结**：2 天、API 约 $3.8；冷启动基线修了 2 个测试框架 bug（截图等待、`\n` 粘贴），避免稻草人对比；重放引擎经 8 次 T2 失败定型为 D21（元素级后台、键盘前台）。
- **下一步**：简历版第一项「失配回退」。
- **谁写的**：Haichuan 决策，Claude 整理。

### 2026-11-30 (15:05) — 优化后热重放 15/15：三个任务均 ≥5×
- **做了什么**：去重复读界面后重测 3 × 5。CSV：`benchmarks/results/20261130-132650_replay_warm.csv`。
- **结果**（vs 冷启动 v3）：

| 任务 | 冷启动 v3 | 热重放 v1 → v2 | 提速 | 调用 | 成本 |
|---|---|---|---|---|---|
| T1 | 16.8 s | 3.56 → **2.80 s** | **6.0×** | 4 → 0 | $0.034 → $0 |
| T2 | 47.6 s | 7.20 → **6.22 s** | **7.7×** | 8 → 0 | $0.066 → $0 |
| T3 | 56.4 s | 5.43 → **4.27 s** | **13.2×** | 9.3 → 0 | $0.067 → $0 |
| 合计 | 120.8 s | 16.19 → **13.29 s** | **9.1×** | | |

- **Go 技术条件**：≥5×（单任务与总体均满足）✅；成功率 15/15 vs 9/9 不降 ✅。剩访谈条件。
- **如实说明**：优化前 T1 4.7× 未达标，v1 数据保留；优化是通用的（所有任务受益约 1 s），非针对 T1。热重放波动极小（T2 6.21–6.24 s）。
- **下一步**：访谈。
- **谁写的**：Haichuan 实跑，Claude 分析。

### 2026-11-30 (15:00) — 重放优化：去掉重复读界面
- **决策**：Haichuan 选 B——先优化明显浪费再重测，优化前后数据都保留（防止「为凑门槛而优化」）。
- **做了什么**：(1) 本步 pre 与上一步刚通过的 post 完全相同 → 跳过（刚验证过）；(2) 0.5 s 内刚找到的目标直接复用，动作前不再重读窗口。逐步检查不变：每个状态仍在动作前被验证过一次。
- **下一步**：3 × 5 重测。
- **谁写的**：Haichuan 决策，Claude 实现。

### 2026-11-30 (14:55) — 冷启动基线 v3：bug 修复后冷启动快 2–5 倍，提速修正为 4.7–10.4×
- **做了什么**：修 `\n` 粘贴后 `bench.py --model claude-sonnet-5-5 --trials 3`。CSV：`benchmarks/results/20261130-131724_claude-sonnet-5-5_cold.csv`，$0.50。
- **结果**：9/9 PASS。T1 16.8 s / 4 次 / $0.034（v2 83.4 s）；T2 47.6 s / 8 次 / $0.066（v2 121.4 s）；T3 56.4 s / 9.3 次 / $0.067（v2 130.7 s）。
- **对热重放的修正对比**：

| 任务 | 冷启动 v3（均） | 热重放（均） | 提速 | 调用 | 成本 |
|---|---|---|---|---|---|
| T1 | 16.8 s | 3.56 s | **4.7×** | 4 → 0 | $0.034 → $0 |
| T2 | 47.6 s | 7.20 s | **6.6×** | 8 → 0 | $0.066 → $0 |
| T3 | 56.4 s | 5.43 s | **10.4×** | 9.3 → 0 | $0.067 → $0 |
| 合计 | 120.8 s | 16.19 s | **7.5×** | | |

- **结论**：之前的 17–24× 是**稻草人对比**，修 bug 是对的。Go 技术条件「≥5× 且成功率不降」：总体 7.5× 达成，**T1 单项 4.7× 未达**；成功率 15/15 vs 9/9 不降。规律：任务越长、越多步骤，提速越大（简单任务模型本身就快）。
- **T1 可优化点**：pre 检查与上一步 post 重复读界面（另存为窗口每次快照约 0.4 s）。
- **决策**：v3 为正式冷启动基线。
- **下一步**：Haichuan 决定 Go 口径 / 是否优化 T1。
- **谁写的**：Haichuan 实跑，Claude 分析。

### 2026-11-30 (14:40) — 修复冷启动 `\n` 粘贴 bug，准备基线 v3
- **做了什么**：`ScreenshotComputer._paste` 按 `\n` 分段粘贴，换行改为真按 Enter（Claude `type` 的 xdotool 语义）。
- **原因**：原实现把换行当字符粘进单行框 → Run「找不到 notepad\n」、文件名非法、改名报错，人为拖慢基线（同 v1 的截图等待问题）。
- **决策**：重跑基线 v3（Sonnet × 3），v3 作为正式冷启动基线；v2 保留作对照。
- **下一步**：跑 v3。
- **谁写的**：Haichuan 决策，Claude 修复。

### 2026-11-30 (14:35) — 热重放正式数据：15/15，17–24×
- **做了什么**：`python scripts\replay.py --tasks T1,T2,T3 --trials 5`。CSV：`benchmarks/results/20261130-131126_replay_warm.csv`。
- **结果**：

| 任务 | 冷启动 v2（均 / 中） | 热重放（均 / 中） | 提速（均） | 调用 | 成本 |
|---|---|---|---|---|---|
| T1 | 83.4 / 79.3 s | 3.56 / 3.56 s | **23×** | 13 → 0 | $0.104 → $0 |
| T2 | 121.4 / 120.7 s | 7.20 / 7.17 s | **17×** | 16.3 → 0 | $0.133 → $0 |
| T3 | 130.7 / 123.0 s | 5.43 / 5.44 s | **24×** | 17.3 → 0 | $0.122 → $0 |

- **稳定性**：成功率 15/15（冷启动 9/9，不降）；热重放波动极小（T1 3.47–3.62 s），冷启动波动大（T2 78–165 s）。
- **Go 技术条件**（≥5× 且成功率不降）：**达成**。访谈条件未开始。
- **保留意见**：(1) 冷启动框架有 `\n` 粘贴 bug，基线偏慢 → 即便冷启动快一倍，仍 ≥8×，结论不变，但公开前应修复并重跑 v3；(2) 「大部分后台」不成立——T2 20 步中 18 步前台，后台只覆盖元素级动作；(3) 不含编译与人工清理的一次性成本；(4) n=5，同一台机器、同一组参数。
- **下一步**：访谈；冷启动 v3 决定。
- **谁写的**：Haichuan 实跑，Claude 分析。

### 2026-11-30 (14:30) — T2 热重放首次 PASS：7.47 s
- **结果**：PASS，20/20 步，7.47 s，0 次模型调用；18 步走前台（D21）。冷启动 v2 均 121.4 s → 约 16×（n=1）。
- **T2 一共失败 8 次才通过**，逐个定位：后台回车被忽略（D17）→ 后台 Ctrl 丢失（D18）→ ALT 置前取消改名框 → Explorer 开在终端后 → F2 时序竞争（D19）→ 后台文字进错地方（D20）→ 后台 F2 不稳定（D21）→ 后台点击不移焦点 → z_index 排序错。每次都在出错那一步停下，没有一次「继续改错」。
- **注意**：T1 / T3 的首跑早于 D21 和前台点击修复，需在正式 5 次里重新验证。
- **下一步**：3 任务 × 5 次。
- **谁写的**：Haichuan 实跑，Claude 修复。

### 2026-11-30 (14:25) — T2：焦点推断证实，3 个文件全部改名成功；卡在「最前窗口」判断
- **结果**：FAIL，18/20 步，20.88 s（含 debug 开销）。**3 个文件全部改名成功**，前台真点击修复证实了「焦点在左侧树」的推断。
- **新问题**：打开 archive 后它确实在前台（`fg: archive`），但 Cua 的 `z_index` 排序把 inbox 排在前面 → `folder_open` 判断错，且下一步 Ctrl+V 会发给 inbox。
- **修复**：「最前窗口」优先用 Windows 真实前台窗口，不属于该应用时才用 z_index。
- **下一步**：重跑 T2（不加 --debug）。
- **谁写的**：Haichuan 实跑，Claude 修复。

### 2026-11-30 (14:20) — T2：前台 F2 也没出改名框 → 焦点在左侧树
- **结果**：FAIL，2/20 步，5.90 s。前台 F2 后仍无改名框。
- **推断依据**：上次 debug 的选中项同时有 `scan_001.pdf` 和左侧树的 `inbox`——后台 UIA 点击只「选中」文件，键盘焦点仍在左侧文件夹树，F2 作用到树上。
- **修复**（D21 补充）：紧接键盘步骤的点击改为前台真点击，坐标取元素当前中心；重放进程设 DPI 感知；`--debug` 失败时也导出状态。
- **下一步**：`--debug` 重跑 T2 验证推断。
- **谁写的**：Haichuan 实跑，Claude 分析与修复。

### 2026-11-30 (14:15) — 调试证据：后台 F2 时灵时不灵 → D21
- **证据**（`--debug`）：点击后 `scan_001.pdf` 已选中、前台正确；后台 F2 后 3 s 内无改名框（上一次 0.34 s 就出现）。
- **归纳**：T2 全部失败都出在后台键盘——回车被忽略（D17）、Ctrl 丢失（D18）、文字进错地方（D20）、F2 不稳定（本次）；元素级后台动作（点击元素、set_value）0 失效。
- **决策**：D21 有目标元素 → 后台；纯键盘 → 一律前台（合并 D16/D18/D20）。D19、D20 一并确认。
- **下一步**：重跑 T2（先不用 --debug）。
- **谁写的**：Haichuan 决策，Claude 分析与修改。

### 2026-11-30 (14:10) — T2 第七次：改名仍未生效 → 停止猜测，加调试模式
- **结果**：FAIL，7/20 步，7.27 s。第一个文件仍未改名；给第二个文件按 F2 后改名框没出现。「粘贴 → 回车 → 点下一个」中有一步没生效，现有记录分不出是哪步。
- **做了什么**：`replay.py --debug`：每步后记录前台窗口、该应用所有 Edit 的名字/值、选中项，并截图 `step_NN.png`。
- **反思**：T2 连续 6 次靠推断修复，只修对了一部分 → 改为证据驱动。
- **下一步**：`--debug` 跑 T2 一次，逐步看状态。
- **谁写的**：Haichuan 实跑，Claude 写调试工具。

### 2026-11-30 (14:05) — T2 第六次：改名框等到了，但文字没进去 → D20
- **结果**：FAIL，6/20 步，6.59 s。D19 生效：改名框 0.34 s 出现。但后台 `type_text` 的文字没进改名框（进了文件列表），回车后 Chrome 打开了 scan_003.pdf，文件未改名。
- **决策**：D20 窗口级打字（无目标元素，靠焦点）一律前台粘贴；有目标元素的 `set_value` 仍后台。
- **下一步**：重跑 T2。
- **谁写的**：Haichuan 实跑，Claude 修复。

### 2026-11-30 (14:00) — T2 第五次：窗口已在最前仍失败 → 时序竞争，D19
- **证据**：`front: True`（窗口已在最前），F2 这步 post 为空、0 s 就过 → Ctrl+A（前台）在**改名框出现之前**就到了，全选的是文件列表。之前全后台那次没暴露，是因为后台 Ctrl+A 要扫 UIA，慢了一拍。
- **决策**：D19 点击 ListItem 后的 F2 → post 等改名框出现（Edit，名字 = 旧文件名；常驻的名称列是 `Edit '名称'`，不会误判）。查找支持「名字为空 = 任意名字」与路径通配。
- **教训**：「按键步没有检查」不只是安全问题，也是时序问题——没有 post 就等于盲等 0 秒。
- **下一步**：重跑 T2。
- **谁写的**：Haichuan 实跑，Claude 分析与修复。

### 2026-11-30 (13:50) — T2 第四次：同样失败 → 真正原因是 Explorer 启动在终端后面
- **结果**：FAIL，5/20 步，5.98 s；Chrome 又打开了 scan_001.pdf（假 PDF 加载失败）。
- **原因修正**：不是（只是）ALT——用 `subprocess` 启动的 Explorer 交给已在运行的 shell，**窗口开在终端后面**；点击/F2 在后台成功打开改名框，随后 Ctrl+A 前台兜底需要切换焦点，**焦点一切走，改名框就结束了**。T1/T3 的 Notepad 自己会到最前，所以没暴露。
- **修复**：每个 launch 步通过后，立即把该应用窗口切到最前（只换焦点，不发按键），后续前台兜底就不用中途换焦点。
- **下一步**：重跑 T2。
- **谁写的**：Haichuan 实跑，Claude 分析与修复。

### 2026-11-30 (13:45) — T2 第三次：置前窗口的 ALT 技巧取消了改名框
- **结果**：FAIL，5/20 步，5.92 s；文件都没改名，且 Chrome 打开了 `scan_001.pdf`。
- **原因**：D16 置前窗口用的「按一下 ALT」技巧在 Explorer 里**取消了 F2 打开的改名框** → Ctrl+A 全选了文件 → 粘贴进了列表 → 回车打开了选中的 PDF。
- **修复**（bug，非设计变更）：窗口已在最前就什么都不做；否则用 AttachThreadInput + SetForegroundWindow，不再发 ALT。
- **缺口**：按键步没有 pre 检查，回车在错误状态下照样执行 → 记入设计 §5。
- **下一步**：重跑 T2。
- **谁写的**：Haichuan 实跑，Claude 分析与修复。

### 2026-11-30 (13:40) — T2 第二次：后台 Ctrl+A 丢修饰键 → D18
- **结果**：FAIL，5/20 步，5.53 s。第一个文件被改成 `ainvoice_01.pdf.pdf`：后台 Ctrl+A 到达 Explorer 时只剩字母 `a`（替换了 F2 选中的 `scan_001`），再粘贴新名。下一步找不到 `scan_002` 的位置 → 停下，没有继续改错。
- **决策**：D18 带修饰键的组合键一律前台；单键（F2、回车）后台已验证可用，保留。
- **发现**：后台动作「不报错但做错」比「被拒」更危险——逐步检查第二次实证。
- **下一步**：重跑 T2。
- **谁写的**：Haichuan 实跑与决策，Claude 修复。

### 2026-11-30 (13:35) — T3 首跑 PASS 6.56 s；T2 卡住 → D17
- **结果**：T3 PASS，11/11，6.56 s（冷启动 v2 均 130.7 s → 约 20×）。T2 FAIL，第 3 步：地址栏 `set_value` 成功，但后台回车**不报错也没生效**（焦点不在地址栏，被文件列表吃掉），窗口停在「主文件夹」。
- **决策**：D17 编译规则——Explorer 地址栏跳转改写为 `launch explorer.exe <路径>`，post 新增受控检查 `folder_open`（最前面的 Explorer 窗口标题是该文件夹）。T2 技能 24 → 20 步，全后台。
- **发现**：后台动作可能静默失效，只有 post 能发现 → 逐步检查必要性实证。
- **下一步**：重跑 T2。
- **谁写的**：Haichuan 实跑与决策，Claude 修复。

### 2026-11-30 (13:25) — T1 首次热重放 PASS：4.37 s
- **结果**：PASS，5/5 步，4.37 s，0 次模型调用，$0；1 步前台兜底（Ctrl+S）。CSV：`benchmarks/results/20261130-124904_replay_warm.csv`。
- **分步**：启动 0.84 s · 写正文 0.27 s · Ctrl+S（前台）+ 等另存为对话框 1.79 s · 写路径 1.24 s · 回车（后台成功）+ 等文件出现 0.22 s。
- **对比**：冷启动 v2 均 83.4 s / 13 次调用 / $0.104 → 单次约 **19×**（n=1，待 5 次）。另存为对话框实际要等 1.49 s，基线固定猜 0.5 s ——「按状态等待」的价值有了实证。
- **下一步**：T2 / T3 首跑。
- **谁写的**：Haichuan 实跑，Claude 分析。

### 2026-11-30 (13:20) — 重放首跑：T1 卡在第 3 步 → D16
- **结果**：FAIL，2/5 步，1.33 s。启动 Notepad 到编辑区出现 0.85 s；`set_value` 写正文 + `value_equals` 验证 0.29 s。
- **原因**：后台 Ctrl+S 被 Cua 拒绝——新版 Notepad（XAML）的后台快捷键要找对应 UIA 元素，「保存」藏在未展开的 File 菜单里。
- **决策**：D16 后台按键/打字被拒 → 自动置前窗口 + 真键盘（pyautogui）；CSV 记 `fg_steps`。「全后台」改为「大部分后台」；快捷键→菜单点击列入简历版。
- **下一步**：重跑 T1 × 1。
- **谁写的**：Haichuan 实跑与决策，Claude 修复。

### 2026-11-30 (13:10) — 重放引擎初版
- **做了什么**：`reflex/replay.py`（`Replayer`：参数代入 → 等 pre → 不可逆步确认 → 动作 → 等 post；查找按「目标所属应用的窗口、最前面优先，第一个含匹配的窗口里必须唯一命中」，第 1 级 role+label，第 2 级加父路径；动作：launch / click（后台按元素）/ set_value / type_text / key；失败即停，写 `report.json` + `fail.png`；每步记 pre/动作/post 耗时）；`scripts/replay.py`（warm 基准，mode=warm，单独 CSV）。技能预设参数移到 `reflex/bench.py` 的 `skill_preset()`，编译结果不变（已对比）。
- **偏离设计**：等待未用 Cua `verify_state`（只支持 role+label_contains，不够表达父路径 / value_equals / file_exists），改为自写 100 ms 轮询。用户可能开着别的 Explorer 窗口 → 唯一性限定在「最前面的含匹配窗口」内。
- **验证**：VM 内编译通过；未在 Windows 实跑。
- **下一步**：T1 × 1 首跑。
- **谁写的**：Claude 写代码。

### 2026-11-30 (12:55) — 编译器初版 + D15：3 个技能出炉
- **决策**：D15 打字编译为 `set_value`（覆盖写值），post 用 `value_equals`；`\n` → 写值 + 回车；不支持时退回窗口级 `type_text`。
- **做了什么**：`reflex/compiler.py`（丢截图/等待；Win+R / 开始菜单 / Win+E 合并为 `launch`，重试的启动合并成一步；Text/Image、ListItem 内的 Edit 上溯；set_value 前的点击 / Ctrl+A 自动去掉；参数替换值 + 目标名字；串联 post；超时；`--drop` / `--irreversible` 让人工清理可复现）；`scripts/compile_skill.py`（T1–T3 预设参数）。
- **结果**（人工清理后）：
  - T1 `notepad_save.v1`：5 步 ← `T1_2`，`--drop 10,29,32,35,40,43,44,45,48 --irreversible 24`
  - T2 `explorer_rename_move.v1`：24 步 ← `T2_3`，`--drop 2,3,11-22,25,58,59,60,62,65,66,69,72,75`
  - T3 `calc_to_notepad.v1`：11 步 ← `T3_1`，`--drop 12,15,16,20,23,24,45 --irreversible 65`
- **发现**：(1) **冷启动的粘贴把 `\n` 当成字符粘进去**（Run 框「找不到 notepad\n」、文件名非法、改名报错）——这是测试框架缺陷，和之前的 0.5s 等待一样会人为拖慢基线，待定是否修复并重跑基线 v3；(2) Explorer 改名框的名字随内容变化，找不回 → 退回窗口级 `type_text`；(3) 录制时前台窗口在窗口切换中不可靠，按键改为只看键本身；(4) T3 写入的 `4053` 是计算器算出的运行时值，算式一旦参数化就需要「读屏取值」步骤；(5) T2 的「快速访问」TreeItem 导航太脆，改用地址栏路线。
- **验证**：VM 内编译通过，3 个 JSON 已写入 `skills/`；**尚未重放验证**。
- **下一步**：Haichuan 审步骤表 → 重放引擎。
- **谁写的**：Haichuan 决策，Claude 写代码与清理建议。

### 2026-11-30 (12:35) — Sonnet 带录制 9/9：选出编译用轨迹
- **做了什么**：`bench.py --model claude-sonnet-5-5 --trials 3 --record`。CSV：`benchmarks/results/20261130-121257_claude-sonnet-5-5_cold-rec.csv`。
- **验证**：9/9 PASS，$1.06；9 份 record.jsonl 捕获零错误。
- **选择**（按有效动作数最少）：T1_2（20 个）、T2_3（49 个）、T3_1（32 个）。**没有一次是干净的**：都有 Win+R 没反应重打、文件名框重输、计算器重算 → 编译后人工审必不可少（印证 D10）。
- **发现**：(1) Explorer 是中文界面（「名称」「确定」）——D13 假设的「英文界面」不成立，但同一台机器上名字稳定；(2) T2 点文件名时目标是 `Edit '名称'`，每行都有一个（重复 2–4 个），靠父元素 `ListItem 'scan_001.pdf'` 才能区分 → D2 第 2 级的父路径必须带名字，且点中的元素要上溯到 ListItem；(3) **参数出现在目标名字里**（`ListItem 'scan_001.pdf'`），D3 只替换打字值，不够；(4) 计算器其实接受键盘输入（`123+456=*7=`），T3 算式可当打字参数。
- **下一步**：定参数进目标名字的规则 → 写编译器。
- **谁写的**：Haichuan 实跑，Claude 分析。

### 2026-11-30 (12:15) — 录制器 Haiku 冒烟：T1 PASS
- **做了什么**：`bench.py --model claude-haiku-5-5 --tasks T1 --trials 1 --record`。
- **验证**：PASS 31.5s / 7 次 / $0.0033；`record.jsonl` 29 行。Cua `window_id` = HWND（全部 hwnd 匹配）；元素 frame 是屏幕坐标；Notepad 编辑区、另存为文件名框、OK 按钮均捕获到且同名同类型唯一（dup=1）；打字后能定位文字进入的框。
- **发现**：(1) 元素自带 `set_value` 动作 → 重放可直接写值，不需要焦点也不用先点击，比 D13「先点再打字」更稳，待定；(2) agent 三连击没选中文件名，路径接在默认名后面 → 报错 → 重来：典型脏轨迹，印证 D10；(3) 这种错误下 `value_contains(path)` 仍成立 → 文件名框应改用「值等于」检查；(4) 另存为窗口 96 个元素，单次快照 0.3–0.4 s，比计算器（96 ms）慢 3–4 倍，影响 D1 的耗时估计；(5) Haiku 走开始菜单搜索而非 Win+R，launch 改写需覆盖两种路径。
- **下一步**：Sonnet × 3 带录制。
- **谁写的**：Haichuan 实跑，Claude 分析。

### 2026-11-30 (12:20) — 录制器初版 + D13
- **发现**：Cua Driver 0.58.1 元素只有 role/label/value/frame/父子关系，**无 AutomationId、无焦点**；动作只能指定到窗口。
- **决策**：D13 只用 Cua Driver——D2 去掉 AutomationId 级；`focused` 暂缓，打字前插入点击 + `value_contains` 兜底；等待用 `verify_state`。`uiautomation` 补强列入简历版。
- **做了什么**：`reflex/recorder.py`（`RecordingComputer`：点击前取点下元素 + 祖先路径 + 窗口；打字后找值含输入文字的元素；按键记前台窗口；写 `record.jsonl`，捕获出错不影响运行）；`bench.py --record`（mode=cold-rec，单独 CSV）。
- **验证**：仅语法编译通过；未在 Windows 实跑。未确认：Cua window_id 是否等于 HWND、frame 是屏幕还是窗口坐标（两种都试并记录）。
- **下一步**：Haiku 冒烟 T1 × 1 检查 record.jsonl；通过后 Sonnet × 3。
- **谁写的**：Haichuan 决策，Claude 写代码。

### 2026-11-30 (12:02) — 设计 v1：实现前 4 个缺口定稿（D10–D12）
- **决策**：D10 带录制器每任务重跑冷启动 3 次，选最干净一次编译 + 人工审；D11 重放执行用 Cua Driver（后台），invoke 不支持时点元素当前中心；D12 参数替换规则（长者优先、同值报错、未出现则警告移除）。
- **验证**：`docs/DESIGN_SKILL_REPLAY.md` §5 实现前缺口全部 `[x]`。
- **待办**：设计口头检查 3 题（Haichuan 选择延后）。
- **下一步**：写录制器。
- **谁写的**：Haichuan 决策，Claude 整理。

### 2026-11-30 (11:05) — 设计文档初稿完成（D1–D9）
- **做了什么**：引导式问答 9 题，Haichuan 决策、Claude 整理成 `docs/DESIGN_SKILL_REPLAY.md`：步粒度、分级 UIA 定位、参数化、串联 post 检查、超时、launch 改写、失败报告、副作用 3 级、JSON 存储；含 T1 技能示例 + 重放伪代码。
- **决策**：原则 2 明确「回退」= 交回 AI，不是撤销；Roadmap 新增参数扩展、`for_each`、超时自适应、自动标注参数。
- **发现**：现有 trace 无 UIA 信息 → 需带录制器重跑冷启动。
- **下一步**：Haichuan 审阅；定 §5 四个实现前缺口；写录制器。
- **谁写的**：Haichuan 决策，Claude 整理。

### 2026-11-30 (08:15) — Week 2 开始：设计文档骨架
- **做了什么**：建 `docs/DESIGN_SKILL_REPLAY.md` 骨架，列出 9 个待决问题（步粒度、目标定位、参数化、pre/post、等待、起始状态、失败、副作用、存储）。
- **验证**：文件已落盘。
- **下一步**：逐题问答，Haichuan 决策、Claude 整理。
- **谁写的**：Claude 起草骨架。

### 2026-11-30 (01:25) — 首次提交并推送 GitHub
- **做了什么**：装 GitHub CLI 并登录（LovRanRan）；git 身份设为 Haichuan Zhou + GitHub 隐私邮箱；首次提交 `d0abbd7`（22 个文件）；`gh repo create reflex --private --source=. --push`。
- **验证**：推送成功，私有仓库 https://github.com/LovRanRan/reflex 。提交前检查：`.venv` / `runs` / `sandbox` / `Claude outputs` 未入库，代码中无 API Key。
- **决策**：仓库保持 Private，简历版里程碑转 Public；公开前删除 `docs/REFLEX_PROJECT_V0.1.md` §18 个人背景。
- **谁写的**：Haichuan 操作，Claude 指导。

### 2026-11-30 (01:06) — 正式冷启动基线 v2：9/9 · Week 1 完成
- **做了什么**：截图前等待 0.5s 后重跑 `bench.py --model claude-sonnet-5-5 --trials 3`。
- **验证**：9/9 PASS。T1 均 83.4s（v1 111.0）/13.0 次/$0.104；T2 均 121.4s（v1 133.1）/16.3 次/$0.133；T3 均 130.7s（v1 78.5）/17.3 次/$0.122；合计 $1.08。CSV：`benchmarks/results/20261130-004814_claude-sonnet-5-5_cold.csv`。
- **发现**：等待修复对 T1/T2 有效、T3 变慢，总体持平——单次波动大（T2 78–165s）。剩余「Enter didn't register」集中在 Notepad 另存为对话框：应用本身慢，固定等待时长猜不准。→ 正是重放引擎「按 UIA 状态等待」要解决的问题，可作为设计依据与 demo 卖点。
- **决策**：v2 为正式冷启动基线（每任务 80–130s / 13–17 次调用 / $0.10–0.13）；v1 保留作对照。小样本（n=3），报告时给出区间而非只报均值。
- **下一步**：Week 2 设计文档。
- **谁写的**：Haichuan 实跑，Claude 分析。

### 2026-11-30 (00:46) — Sonnet 冷启动基线 v1：9/9
- **做了什么**：Haichuan 关闭 Notepad 会话恢复后跑 `bench.py --model claude-sonnet-5-5 --trials 3`。
- **验证**：9/9 PASS。T1 均 111.0s（中 86.5s）/14.3 次/$0.106；T2 均 133.1s（中 137.3s）/17.3 次/$0.138；T3 均 78.5s（中 73.8s）/12.7 次/$0.096；合计 $1.02。CSV：`benchmarks/results/20261130-002924_claude-sonnet-5-5_cold.csv`。
- **发现**：大量回合是「Enter didn't register」后重试——截图紧跟动作，UI 还没反应，模型看到旧画面（与 cua-speedrun「环境 I/O 更快反而更慢」一致）。这是测试框架缺陷，会人为削弱基线（稻草人）。另：Haiku 冒烟时 T1 仅 21s，比 Sonnet 快，部分因为没撞上这个问题。
- **决策**：`ScreenshotComputer` 截图前固定等待 0.5s（`settle_s`）；v1 保留作对照，正式基线以 v2 为准。
- **下一步**：重跑 v2；开始 Week 2 设计文档。
- **谁写的**：Haichuan 实跑，Claude 分析与修复。

### 2026-11-30 (00:26) — Haiku 冒烟基线 3/3 通过
- **做了什么**：`bench.py --model claude-haiku-5-5 --trials 1`。
- **验证**：T1 PASS 21.1s/5 次/$0.0030；T2 PASS 182.5s/20 次/$0.0124；T3 PASS 70.9s/12 次/$0.0066；共 $0.022。CSV：`benchmarks/results/20261130-002108_claude-haiku-5-5_cold.csv`。
- **发现**：(1) T2（Explorer 改名移动）最慢，是重放加速与 demo 的最佳素材；(2) Win11 Notepad 会话恢复：T3 打开 Notepad 时恢复了 T1 的 note.txt 标签，agent 误操作后自行改回 → 污染基线，需关闭会话恢复；(3) 计算器不接受粘贴表达式，agent 改为逐个点按钮。
- **决策**：正式基线前关闭 Notepad 会话恢复（Haichuan 改设置）；正式基线用 Sonnet，Haiku 结果作参考。
- **下一步**：Sonnet × 3 轮。
- **谁写的**：Haichuan 实跑，Claude 分析。

### 2026-11-30 (night) — 基线任务 + 批量运行器
- **做了什么**：`reflex/bench.py`：3 个任务，各含 prompt / setup / 自动 checker，全部在 `sandbox/` 内（T1 Notepad 写三行并保存 note.txt；T2 Explorer 把 3 个 PDF 改名移入 archive，用 md5 防止文件被调换；T3 计算器算 (123+456)×7 → Notepad 保存 result.txt，期望 4053）。`scripts/bench.py`：任务轮换执行（T1,T2,T3,T1…）、每次前后关闭测试用应用（Explorer 只关显示 sandbox 的窗口）、只看磁盘终态判定成功、逐条写 CSV 到 `benchmarks/results/`、结束打印汇总表。启动前若 Notepad 已开则拒绝运行，避免误关用户文件。
- **验证**：8 个单测通过（含 CRLF/BOM 容错、文件调换检测、千分位容错）。未在 Windows 实跑。
- **决策**：判定只看终态、不信 agent 自述；结果 CSV 纳入 git 作为证据，`runs/` 与 `sandbox/` 不入库。
- **已知限制**：T3 无法证明 agent 真的用了计算器（可能心算）；Notepad 会话恢复可能干扰，建议设置「启动时打开新窗口」。
- **下一步**：Haiku 冒烟 → Sonnet 正式基线。
- **谁写的**：Claude 实现与单测；任务选择 Haichuan 确认。

### 2026-11-30 (later) — 输入法修复验证
- **做了什么**：重跑 Notepad 任务验证剪贴板粘贴方案。
- **验证**：done，15.2s（之前 63.2s），4 次调用（之前 12），14 个动作，$0.0018。Agent 注意到已有 general.ini 窗口，主动 Ctrl+N 新建且未改动原文件。
- **下一步**：定 3 个基线任务 + 自动判定。
- **谁写的**：Haichuan 实跑。

### 2026-11-30 — 第一个冷启动任务跑通
- **做了什么**：Haichuan 实跑 `run_task.py "Open Notepad and type: hello reflex"`（Haiku）。顺带修复：pip 指向清华镜像在美国超时 → 改回官方源；`type` 动作被中文输入法截获（空格被吞、乱码）→ 改为剪贴板粘贴 + Ctrl+V（绕过输入法、支持中文，粘贴后恢复原剪贴板），新增依赖 pyperclip。
- **验证**：status=done，63.2s，12 次模型调用，65 个动作，0 错误，$0.0056；trace 与 summary 正常落盘（`runs/20261129-235851_...`）。提示词缓存生效（cache read 113,781 vs 普通输入 26）。
- **发现**：Haiku 单次冷启动成本极低，预算远比估计宽松；输入法问题让约一半回合浪费 → 本次不计入正式基线。经典截图方式会占用当前虚拟桌面，是后续 Cua Driver 后台操作的卖点之一。
- **下一步**：重跑确认修复 → 定 3 个基线任务。
- **谁写的**：Claude 修复，Haichuan 实跑。

### 2026-11-29 (late) — 冷启动 agent 循环
- **做了什么**：`reflex/agent.py`（Claude `computer_toolset_20260801` 循环；批量动作按序执行、首个失败即停；滚动缓存断点；逐轮 trace：模型耗时 / token / 成本 / 动作耗时；回合与金额上限）、`reflex/computer.py`（mss 截图缩到 1280 宽 + pyautogui 输入，DPI aware，17 个成员工具映射，左上角 failsafe）、`reflex/pricing.py`、`scripts/run_task.py`（CLI，默认 Haiku、单次 $0.50 上限、启动确认 + 倒计时）、`tests/test_agent.py`。
- **验证**：3 个单测通过（假模型 + 假电脑：消息格式 / toolset_name 回传 / 单一缓存断点 / 批量失败处理 / 回合上限）。未在 Windows 实跑。
- **决策**：冷启动基线用经典「截图 + 像素」方式（这就是 Reflex 要对比的对象），Cua Driver 留给 Week 2 录制与重放。发现 Cua Driver 自带 `verify_state`（确定性谓词校验窗口），可直接用于重放的 pre/post 检查；其 `replay_trajectory` 已弃用，不与 Reflex 冲突。
- **已知限制**：基线后端暂不支持非 ASCII 输入（中文）。
- **下一步**：Haichuan 实跑 Notepad 任务。
- **谁写的**：Claude 实现与单测；Haichuan 设置 API Key。

### 2026-11-29 (night) — 环境装好 + hello world 跑通
- **做了什么**：Haichuan 运行 `setup.ps1`；修 3 个问题：(1) `pyproject` license 写法过时；(2) 老版 Git 不支持 `git init -b` 且脚本误报成功 → 改 `git symbolic-ref`；(3) Win11 计算器窗口挂在 `ApplicationFrameHost.exe` 下，按应用名找不到 → 改为按窗口标题找（中英文），加进度输出与诊断列表。
- **验证**：`hello_driver.py` 在 Windows 实跑：找到计算器 → UIA 点 6×7= → 新快照确认 42。4 次点击+验证 0.22s，单次快照 96ms（42 元素），0 次模型调用。
- **发现**：venv 实际是 Python 3.14（暂无问题）；一次文件同步回报成功但未落盘 → 之后每次同步后核对。
- **下一步**：设 API Key + 月度上限 → 最小 agent 循环。
- **谁写的**：Claude 写脚本与修复，Haichuan 运行验证。

### 2026-11-29 (later) — Week 1 环境脚本
- **做了什么**：repo 骨架（`pyproject.toml`、`.gitignore`、`README.md`、`reflex/`）；`scripts/setup.ps1`（记录机器参数 → `docs/machine.md`、检查/安装 Python 3.12 与 Git、建 `.venv`、装依赖、检查 API Key、`git init`）；`scripts/hello_driver.py`（打开计算器，用 UIA 元素点 6×7=，新快照验证 42，记录快照耗时）。
- **验证**：Python 语法检查通过；未在 Windows 上实跑（Claude 这边只有 Linux）。Cua Driver API 依据官方 SDK 文档，计算器按钮名按 Win11 默认，若不匹配脚本会打印实际 label。
- **决策**：Windows 上 Cua Driver 用 `pip install cua-driver` 进程内运行，不装 CLI daemon；用 venv + pip，不引入 uv。
- **下一步**：Haichuan 运行脚本并贴回输出。
- **谁写的**：Claude 起草，待 Haichuan 运行验证。

### 2026-11-29 — 项目启动 + 方案定稿
- **做了什么**：整理 ChatGPT 讨论为 V0.1.1；完成竞品调查 V0.2（HCU、Cua Driver、UFO2、Stagehand、Codex Record & Replay、PreAct 等）；定稿 V0.3；建 progress.md。
- **验证**：V0.1 引用的 4 项研究均已核实存在；ComponentBench 逐模型数据未能核实。
- **决策**：见 Decisions 四条。
- **下一步**：Week 1 环境配置。
- **谁写的**：Claude 调研与起草，Haichuan 决定方向。
