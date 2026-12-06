# Reflex — 浏览器 benchmark 设计（Roadmap 4.④ / 4.⑤）

> 状态：✅ v1 定稿 2026-12-06（Q1–Q8 全部按推荐，Haichuan 拍板）· Owner：Haichuan（决策）· Claude（起草）
> 依据：DESIGN_PREDICTIVE §4（对照组 / 指标 / 建议通过线）。本文件把它落到具体任务、判定、执行方式和预算。

---

## 0. 要回答的问题
1. 没学过的网页任务，Reflex 完整模式（R）比「每步调一次模型」更快、更便宜吗？成功率掉不掉？
2. 快在哪：多步计划和预期状态各贡献多少（拆分对照）？
3. 和现成方案（browser-use）比站在哪？

## 1. 任务（推荐 8 个：本地 5 + 公开 3）

**本地站**放在 `benchmarks/web/sites/`，由 `benchmarks/web/server.py`（标准库 http.server）提供。状态存在**服务器端**，每次运行前 `/__reset`，判定读 `/__state`。这样各对照组用哪个浏览器都没关系（browser-use 用它自己的浏览器，我们读不到它的 localStorage）。
页面里故意放真实网站常见的麻烦：结果延迟出现、分页、行内重复按钮、确认弹窗、表单校验、新标签页。

| # | 站点 | 任务（{参数}，每个任务 2 组参数） | 考什么 | 判定 |
|---|---|---|---|---|
| L1 | shop | 在 {category} 里找最便宜且有货的商品，加 {qty} 件到购物车并结账 | 要看列表 → 段终点；之后结账是可预期的长段 | 订单 = 正确 sku × qty |
| L2 | shop | 打开帮助页找当前优惠码，给购物车用上、勾礼品包装、下单 | 新标签页 + 跨页带值 + 不可逆步 | 订单 coupon / gift / total |
| L3 | mail | 在 Bob 的邮件里找会议室号，回复 Alice 最新一封告诉她 | 跨页面带新变量（read） | 已发送：回复对象 = Alice 最新那封，正文含房间号 |
| L4 | admin | 把 Pending 状态里最早的 {n} 个订单标记为已发货 | 筛选 / 排序 / 分页 / 行内按钮（within）/ 确认弹窗 | 正好这 n 个变成 shipped，其余不变 |
| L5 | booking | 订 {date} {time} {party} 人，姓名 {name}，电话 {phone}，靠窗，提交 | 多步表单，大段可预期；电话格式校验会打断一次 | 预订记录逐字段对上 |

**公开站**（只读，不登录、不涉及验证码；都是专门给自动化练手或长期不变的演示站）：

| # | 站点 | 任务 | 考什么 | 判定 |
|---|---|---|---|---|
| P1 | the-internet.herokuapp.com | Dynamic Loading → Example 2：点 Start，报告出现的文字 | 加载要 5 s 左右，正好卡默认超时（考「多等一次」） | 答案含 `Hello World!` |
| P2 | books.toscrape.com | 在 {category} 分类里找最便宜的书，报告书名和价格 | 导航 + 读列表 | 答案对上（站点是静态的，建站时核对一次） |
| P3 | demo.playwright.dev/todomvc | 加 {a} {b} {c} 三条待办，把 {b} 勾完成，切到 Active，报告显示的待办 | 一段全可预期的长操作 | 答案含 a、c，不含 b |

- **开发 / 测试分开**：调提示词只用开发任务（`tests/web/shop` 现有流程 + the-internet 其他页面），上面 8 个在跑对照组之前冻结，不针对它们调。
- **开放式任务**（比如「总结某页内容」）只做 demo，不计分。

## 2. 对照组（同一模型 Sonnet 5.5，同一视口 1280×800，无头，每次新浏览器环境）

| 组 | 做法 | 实现 |
|---|---|---|
| B0 截图逐步 | Claude computer use，每步截图 | 复用 `agent.py`，换一个 Playwright 版 `Computer`（截图 = page.screenshot，点击 = page.mouse）：不碰桌面，浏览器和其他组一样 |
| B1 文本树逐步 | 每步：快照 → 模型出 1 个动作 → 执行 | 同一个 `run_task`，规划器设为「单步、不写预期」 |
| M 多步无预期 | 一次 ≤8 步，只查目标在不在，不查预期 | 同上，规划器设为「多步、不写预期」 |
| R 完整模式 | 一次 ≤8 步 + 每步预期，本地校验 | 现有 `run_task` |
| R-Haiku | R 换 Haiku 规划（P7） | 只换模型 |
| B2 browser-use | 默认设置、同模型 | `pip install browser-use`（固定版本），调用和 token 数从它的 history 读 |

M 是新加的：B1 → M 看「多步」的贡献，M → R 看「预期状态」的贡献，对应 DESIGN §1 说的「拆分对照数据」。几乎不用写新代码。

## 3. 指标与记录
- 每次运行：成功（判定器）、总耗时、等模型的时间（`model_s`）、模型调用次数、token 和成本、每段实际执行步数、升级（失配）次数和原因。
- 结果写 `runs/web_<时间>/<组>/<任务>_<k>/`，汇总脚本出 `benchmarks/web/REPORT.md` + 图（沿用 `scripts/report.py` 的形式）。
- 运行顺序在各组之间交替，避免公开站的时段差异都落在同一组上。单次上限 5 分钟 / 30 次调用，超了算失败。

## 4. 决定（2026-12-06 定稿，均取加粗推荐项）

### Q1 本地站
- **A 自己写 4 个小站**（shop / mail / admin / booking），服务器端状态，可重置 · B WebArena 的 docker 站点（真实、公认，但 Windows 上要 Docker、镜像几十 GB，留给 ⑨）
- 理由：A 一两天能写完、确定性强；被说「自家主场」的风险靠公开站 + 开发 / 测试分开来压。

### Q2 任务数量与构成
- **A 8 个（本地 5 + 公开 3）** · B 10 个（6 + 4）· C 6 个（4 + 2）
- 理由：8 个够覆盖上面列的难点，搭站和跑实验都在一周内。

### Q3 对照组
- **A B0 / B1 / M / R / R-Haiku / B2** · B 只用 DESIGN §4 原来的 B0 / B1 / B2 / R
- 理由：M 和 R-Haiku 几乎不花代码和钱，却能回答「快在哪」。

### Q4 B0 怎么跑
- **A Playwright 版 Computer**（无头、和其他组同一个浏览器）· B 真桌面 computer use（会占住桌面，和桌面基线一致）
- 理由：A 不打扰 Haichuan 用电脑，变量更少。

### Q5 次数与预算（粗估，Sonnet 5.5 价格）
- 单次粗估：R ≈ $0.07 · M ≈ $0.06 · B1 ≈ $0.14 · B2 ≈ $0.25 · B0 ≈ $0.65（截图 + 历史越积越长）· R-Haiku ≈ $0.01
- **A 每组每任务 3 次**：约 $30–40（含调提示词约 $5）· B R / M / B1 / R-Haiku 3 次，B0 / B2 各 1 次：约 $20
- ⚠️ 按 progress 记账，API 余额只剩约 $5（$14.02 − $8.6）：两种都要先充值；另外这个 shell 里拿不到 `ANTHROPIC_API_KEY`，要先解决。

### Q6 通过线
- **沿用 DESIGN §4：R 相对 B1 调用次数 ≤ 1/2、耗时 ≤ 0.6×、成功率不低于 B1 − 5 pp**；对 B2 只报数字，不设线（实现差异太多）。

### Q7 答案怎么交（公开站只读任务要用）
- **A 计划格式加 `answer`**：`{"steps": [], "done": true, "answer": "..."}`；其他组用它们的最终回复。判定 = 规范化后包含
- 这是 plan 格式的小改动，所以单列出来。

### Q8 参数与 ⑥ 闭环
- **每个任务 2 组参数**：⑤ 跑首次表现；⑥ 用成功轨迹编译成技能后，用另一组参数重放，验证「第二次 0 调用」。

## 5. 工作量与顺序
1. 4 个本地站 + 服务器 + 判定器（约 1.5 天）
2. 任务文件 `benchmarks/web/tasks.json` + 运行脚本 `scripts/bench_web.py`（各组、交替顺序、上限）
3. B1 / M 规划器设置；B0 的 Playwright Computer；装 browser-use 接 B2
4. 开发任务上调提示词 → 冻结 → 小样本冒烟（每组 1 次）→ 正式跑 → REPORT

## 6. 实现记录（2026-12-06）
- `benchmarks/web/server.py`（`SiteServer`，也能 `python benchmarks/web/server.py` 单独起）· `data.py`（种子：每组参数对应不同的隐藏值）· `sites/`（shop 7 页 / mail 3 页 / admin 1 页 / booking 2 页）· `tasks.json`（已冻结）· `judges.py`。
- 刻意的坑：L1 最便宜的商品没货、有货最便宜的在第 2 页；L4 订单号顺序 ≠ 日期顺序（最早 2 个 = #1031、#1003）；L5 第二组电话 `(555) 304-9921` 被格式校验拒；列表接口延迟 0.2–0.4 s。
- `tests/test_bench_web.py`：5 个本地任务 × 2 组参数，都用手写参考计划经真 `BrowserDriver` + `run_segment` 做完、判定通过；没动过的站判定全失败；错选商品、错优惠码、电话格式的失配都能被执行器看到。
- 公开站参考计划冒烟（不进测试，要联网）：P1 两组都过（加载约 5 s 被等待吸收）；P2、P3 可解。P2 判定放宽为书名前缀 + 价格（页面可见文字把书名截成「The Road to Little ...」）。

## 7. 对照组与运行脚本实现（4.⑤，2026-12-06；细则 Claude 定，待 Haichuan 审）
- `benchmarks/web/arms.py`：`run_arm(arm, ...)` 一个入口跑六组；`scripts/bench_web.py` 交替顺序、逐条写 `results.jsonl`、`--resume` 续跑、`--max-total-usd` 总预算闸；`scripts/report_web.py` 出 REPORT（按组汇总、通过线、B1→M→R 拆分、按任务成功率 / 耗时 / 调用、失败列表）。
- 单次上限：30 次调用 / 300 s / $1.5。参数组默认 0（组 1 留给 ⑥）。
- **B1 / M**：同一个规划器，换一套不写预期的提示词（`SYSTEM_NOEXPECT`，动作 / 目标 / 回复格式与 R 相同）；步骤只等目标出现。细则：**不写预期时，「done」带步骤不算数**（没人核对那些步），要再调一次看结果——否则 M 会白捡 R 才有的「带步骤直接完成」。
- **B0**：`PageComputer` 把 computer use 工具集映射到同一个无头 Chromium（视口 1280×800，坐标 = 视口像素）；没有地址栏，Alt+Left = 后退、Ctrl+W = 关掉链接打开的标签页。商店帮助页补了站点导航，没有 `goto` 的组也能回购物车。
- **B2**：browser-use **1.0.9** 装在独立的 `.venv-bu`（子进程，`-I`），不影响主环境依赖。1.0 是重写版：模型写 Python 单元格、在 CDP 上的 REPL 里执行（和 0.x 的逐步动作不同）。默认设置的改动只为留在本机、可比：默认是 Browser Use **云浏览器** → 本地 Playwright Chromium；**遥测和更新检查关闭**；`judge=False`（默认每次跑完多调一次模型自评）；`highlight_actions=False`。1.0 没有起始页选项，起始 URL 写进任务文本（约多一个动作）。成本：它不认识模型价格时按 usage 用我们的价目表算。
- 离线验证：假 Anthropic 客户端经真运行脚本 + 真站点 + 无头浏览器跑通 R / M / B1（L4：调用 1 / 2 / 7）和 B0；B2 只验证了结果解析和「没 key 时干净失败」，真跑要 key。

### 7.1 冒烟后的修正（2026-12-06，L1 + P1 各 1 次；细则 Claude 定，待审）
- **B2 浏览器**：Playwright 自带的完整版 `chrome.exe` 在这台 Windows 上根本起不来（WinError 14001，SxS 清单；从 Python 直接起也一样）。其他组无头时 Playwright 实际跑的是 `chrome-headless-shell.exe`，B2 无头时也改用它，**六组是同一个浏览器二进制**。另修：子进程的 `--out` 用绝对路径（子进程 cwd = 本次运行目录）。
- **API 侧失败重跑**：一次运行若以 API 侧错误结束（500 / 529 overloaded / 503 / 504 / 429 / 连接 / 超时），整次作废、等 30 s、重置站点后重跑，最多 2 次；作废那次的花费计入总预算闸，行里记 `api_discarded`（错误 / 花费 / 耗时），目录改名 `*_apifail0` 留档。这样故障期间的重试时间不进任何一组的耗时。组自己的错误（驱动报错、计划无效）照常算失败，不重跑。
- **结构化输出（未启用，待定）**：Sonnet 5.5 在不带工具的请求里经常先写 `<invoke …>` 之类的伪工具调用标记（冒烟 R 在 L1 的 9 次回复有 7 次带，1 次整条作废）。`predict/schema.py` 按驱动生成分段的 JSON schema，`Planner(structured=True)` 时作为 `output_config.format` 发出，回复格式本身不变。第二轮冒烟（B1 / M / R / RH）：B1 正常；R / RH 在 L1 因 schema 里 `expect` 可选、模型在单选框那步不写期望而报计划无效（已修：有预期的组 `expect` 必填）；M 在 L1 来回绕圈到 31 次上限（推测：回复只能是 JSON，模型没地方先写一句推理）。L1 / P1 是冻结的正式任务，不再在上面调；**默认 `structured=False`，即冒烟 1 的配置**，是否启用待 Haichuan 定。
