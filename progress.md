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

**成功判定**
- [ ] 验证期 go：热重放 ≥5×、成功率不降、≥2 位受访者愿意试用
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
| **Current Phase** | 验证期 · Week 1 ✅ → Week 2 |
| **Overall** | 文档 3/3 ✅ · 验证期 Week 1 ✅ · 简历版 0% · 用户版 0% · 已花 API ≈ $3.3 |
| **Blocker** | 无 |
| **Last Activity** | 2026-11-30 · 编译器初版：T1 5 步 / T2 24 步 / T3 11 步 |
| **Next Action** | Haichuan 审 3 个技能步骤表 → 写重放引擎；并行约访谈 |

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
- [/] 编译：参数化 + pre/post 谓词 — `reflex/compiler.py` + `scripts/compile_skill.py`；3 个技能已出，待 Haichuan 审 + 重放验证
- [ ] 带检查重放：逐步校验，失败即停
- [ ] 3 个任务热重放各 5 次，对比冷启动
- [ ] 5 位开发者访谈（见 Interviews）
- [ ] **Go / No-Go 决策**

### 2. 简历版（+2–4 周）
- [ ] 失配回退：单步交回 Claude + 技能修复
- [ ] 轨迹自动清理（删减步骤 + 重放验证，替代人工审）
- [ ] 技能存储与匹配（SQLite）
- [ ] 副作用动作安全检查（含副作用级别自动识别）
- [ ] 参数扩展：点按钮输入改写为键盘输入（T3 算式可参数化）
- [ ] 定位补强：接入 `uiautomation` 读 AutomationId + 焦点（D13 方案 B）
- [ ] 超时自适应：按重放实测等待时间 ×3 设置
- [ ] 循环步骤 `for_each`（文件数可变，可推到用户版）
- [ ] 扰动测试（弹窗、窗口移位、参数变化、界面语言）
- [ ] 5–10 任务 Benchmark + 分析脚本
- [ ] README（demo GIF + 数据表 + 架构图）
- [ ] repo 转 Public（先 secret scan + 删 V0.1 §18 个人背景）— 已有私有仓库 LovRanRan/reflex

### 3. 用户版（+6–8 周）
- [ ] Python SDK 稳定接口 + `pip install`
- [ ] MCP server（可接 Claude Code / Codex）
- [ ] 未传参数时可选由 Claude 自动标注参数
- [ ] 文档 + quickstart（首次跑通 ≤10 分钟）
- [ ] 发布推广（Reddit / HN / Discord）
- [ ] 首批外部用户 + 反馈记录

---

## 🧪 Experiments

| 日期 | 任务 | 模式 | 次数 | 成功 | 平均耗时 | 模型调用 | 成本 | 备注 |
|---|---|---|---|---|---|---|---|---|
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
| 2026-11-29 | 定位改为技能编译与带检查重放层 | 感知/批量层已被开源项目覆盖；Windows 桌面重放仍空缺 | V0.2 / V0.3 |
| 2026-11-29 | 底层复用 Cua Driver，接口预留 HCU | 后台操作、已被主流产品集成 | V0.3 |
| 2026-11-29 | 交付 Python SDK + MCP server 优先；首批用户为开发者 | 开源 + BYOK 契合，获客容易 | V0.3 |
| 2026-11-29 | 双里程碑：简历版 → 用户版；2 周验证期 go/no-go | 兼顾求职与真实用户 | V0.3 |
| 2026-11-30 | 技能格式 + 重放算法 v1（D1–D9）：一动作一步、分级 UIA 定位、串联 post、失败即停 | 精确定位失败、零模型、不盲点 | DESIGN_SKILL_REPLAY |

---

## 📝 Logs

> 倒序。格式：做了什么 / 验证 / 决策 / 下一步 / 谁写的。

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
