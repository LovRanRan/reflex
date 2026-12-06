# Reflex — 预测执行设计（Roadmap 4.①）

> 状态：✅ v1 定稿 2026-12-06（P1–P10 全部按推荐，Haichuan 拍板）；§4 通过线仍为建议，4.④ 定任务时再确认· Owner：Haichuan（决策）· Claude（起草）
> 范围：browser use 主线（Playwright）；桌面 UIA 只要求接口兼容。依据：progress Decisions 2026-12-04「转向预测执行」。

---

## 0. 目标与假设
- **目标**：没学过的网页任务，第一次做就比「每步截图、调一次模型」更快、更便宜，成功率不降。
- **假设**：多数步骤的结果可以预期（点「下一页」→ URL 变、列表刷新）。让模型一次写出多步 + 每步预期状态，本地确定性核对；对上就继续，对不上才调模型。
- **时间模型**：总耗时 ≈ 调模型次数 × 单次耗时 + 本地执行。同时压两项：次数（多步计划）、单次（文本树代替截图）。

## 1. 已有工作与差异（2026-12-04 查）
| 项目 | 做法 | 与 Reflex 的差别 |
|---|---|---|
| browser-use | 一次最多 N 个动作，页面一变就停；flash 模式关掉思考 | 不写预期状态，跨页面必回模型 |
| Stagehand | observe 一次出多步候选再逐个 act；单动作缓存选择器 + 自愈 | 缓存是单动作级；首跑没有预测校验 |
| UFO²（微软，桌面） | 投机多动作：一次预测多步，执行前对照 UIA 状态校验，失败退回单步 | 最接近；文档没提预期后状态，也不沉淀技能 |
| Accio（2026-05 论文） | 每站离线画像 → URL 模板快捷路径，验证失败回退完整 agent | 要先画像，没见过的站点不加速 |
| Speculative Actions（ICLR 2026） | 快模型猜下一步并行执行，猜中才提交 | 通用框架，不针对 GUI 校验 |

- **Reflex 的位置**：每步带**可核对的预期状态** → 能跨页面连续执行；意外才回模型；成功计划直接编译成现有技能（第二次 0 调用）；附拆分对照数据（文本树 / 多步 / 预测各贡献多少）。
- **说实话**：单个点子都有人做过，贡献在组合 + 闭环 + 数据。

## 2. 流程
```
任务 → 快照（可访问性树文本）→ 模型出计划段：[动作 + 预期] × ≤N
     → 本地逐步：pre 检查 → 动作 → 等预期（超时）
          ├ 全对上 → 段结束 → 还没完成：新快照 → 下一段；完成 → done
          └ 对不上 → 新快照 + 失败步（预期 vs 实际）+ 剩余计划 → 模型改计划（必要时要截图）
     → 终态判定 → 成功则把实际执行轨迹编译成技能
```

## 3. 决定（2026-12-06 定稿，均取加粗推荐项）

### P1 计划一次多长
- A 整个任务一次出完 · **B 分段**：写到「不看结果就没法决定」的点（要读内容 / 搜索结果）为止，上限 8 步 · C 固定 K 步
- 理由：A 遇到要读内容的任务必错；C 浪费可预期的长段。

### P2 预期状态怎么写
- **A 受控谓词**（复用技能检查，加网页版：`url_contains` / `exists(role,name)` / `gone` / `text_visible` / `value_equals` / `title_contains` / `count`）· B 自然语言，小模型判 · C 不写，只查目标存在（UFO²、browser-use 式）
- 理由：A 确定、0 成本、能直接编译进技能；选 C 就没有差异点了。

### P3 元素怎么引用
- A 快照编号（只在当前页有效）· **B 语义定位** role + name（+ 所在区域），对应 Playwright `get_by_role` · C CSS 选择器
- 理由：未来页面还没有快照，只能语义写；和 UIA「名字 + 类型」同构，桌面直接复用；当前页可附编号作提示。

### P4 界面怎么压成文本
- **A 可访问性树**（Playwright `aria_snapshot`），只留可交互元素 + 标题 / 关键文本，长列表截断 · B 自写 DOM 精简（browser-use 式）· C 截图
- 理由：现成；role / name 与 P3 一致；截图只在升级时由模型按需调用。

### P5 对不上时
- **A 整段重规划**：新快照 + 失败步 + 预期 vs 实际 + 剩余计划 · B 只发差异 · C 本地先重试
- 推荐：A，外加一次「再等一会儿」重试（超时类）；B 留作优化。

### P6 读内容 / 变量
- 计划允许 `read` 步把元素文本存成 `{$var}`，后续步引用（沿用 D36–D38）；需要「理解」内容才能决定的，作为段终点交回模型。

### P7 模型
- 规划用 Sonnet（与基线同模型，公平）；附 Haiku 对照；不引入本地小模型（留后续）。

### P8 安全
- 不可逆步（提交、支付、删除）计划中必须标 `side_effect: irreversible`，默认暂停确认（沿用 MCP 开关）；benchmark 只用本地站点 + 公开站只读任务。

### P9 驱动接口（浏览器 / 桌面共用）
- `snapshot() -> str` · `act(action, target, value)` · `check(pred) -> bool` · `wait(pred, timeout)` · `screenshot()`
- 浏览器 = Playwright Chromium（有头、可无头）；桌面 = 现有 UIA 重放包一层。

### P10 技能沉淀
- 成功后把**实际执行**的步骤（含改过的段）+ 预期（作 post）交给现有编译 / 清理；网页技能多一个起始 `url`。第二次同任务直接重放。

## 4. 验收（对应 Roadmap ④⑤）
> 具体任务、对照组（加了 M 多步无预期、R-Haiku）、判定、预算见 `docs/BENCH_WEB.md`（v1 2026-12-06）；计划格式加 `answer`（只读任务交答案，BENCH_WEB Q7）。
- **对照组**：B0 截图逐步（Claude computer use）· B1 文本树逐步（同驱动，计划长 1、无预期）· B2 browser-use（默认设置，同模型）· R 完整模式
- **任务**：6–10 个没学过的；本地模拟站点为主（商店 / 表单 / 邮件 / 表格类，终态可判）+ 2–3 个稳定公开站只读任务
- **指标**：成功率、耗时、调模型次数、成本、每段平均执行步数、升级率
- **通过线（建议）**：R 相对 B1 调用次数 ≤ 1/2、耗时 ≤ 0.6×，成功率不低于 B1 − 5 pp

## 5. 实现（4.② 方案 A，2026-12-06）
不改 `replay.py`；新代码只通过驱动接口碰界面。`benchmarks/web/`（本地站点 + 任务 + 判定）留到 4.④。

| 文件 | 内容 |
|---|---|
| `drivers/base.py` | `Driver`：`snapshot` / `act` / `check` / `wait`（轮询，返回没满足的预期）/ `screenshot`；`DriverError` = 计划该知道的失败（交回模型），其他异常 = 崩溃 |
| `drivers/desktop.py` | `DesktopDriver`：包装现有 `Replayer`（`act` / `_check` 原样调用），新增 UIA 元素 → 缩进文本快照 |
| `drivers/browser.py` | `BrowserDriver`（Playwright Chromium，4.③）+ `compress_aria` 快照压缩 |
| `predict/plan.py` | 模型回复 → 校验 → 技能格式的步骤（`Segment`） |
| `predict/planner.py` | 提示词 + 调模型（无状态，每次一条用户消息）|
| `predict/executor.py` | `run_segment`（本地、0 调用）· `run_task`（主循环）|
| `predict/escalate.py` | 对不上时怎么办：多等一次 → 整段重规划；`Failure` 描述 |

**实现细则（Claude 定，待 Haichuan 审）**
1. 计划步就是技能步：`expect` → `post`；有目标的步自动加 `pre: [{"exists": "@target"}]`（等元素出现，没出现 = pre 失败 = 交回模型）。
2. `set_value` 没写预期时默认 `value_equals(@target, value)`；其余步（`read` 除外）没预期 = 计划无效。
3. `"done": true` 带步骤 = 这些步都对上就算完成（省一次调用）；超过 8 步截断并把 done 置为 false。
4. 无效回复给一次纠正机会（算一次调用），再错就停（`planner_error`）。
5. 超时重试：pre / post 都按同样超时多等一次（P5「再等一会儿」）。
6. 截图（P5「必要时」）：不让模型自己要，**连续 2 次失败**时自动附上截图，省一个来回。
7. 不可逆步没有确认：不算失配，任务停下返回 `needs_confirmation` + 该步（沿用 MCP 默认）。
8. 停止条件：`max_calls`（默认 20）、`budget_usd`、`planner_error`、`needs_confirmation`。
9. 轨迹同时存计划原样（`raw`，含 `{param}` / `{$var}`）和实际执行版（`step`），供 4.⑥ 编译技能。
10. 结果单独记 `model_s`（等模型的时间），便于拆「调用次数 × 单次耗时 + 本地执行」。
11. 桌面驱动动作：launch / click / set_value / type_text / key / read；预期用现有技能检查的子集。

**浏览器驱动细则（4.③，Claude 定，待 Haichuan 审）**
12. 快照 = `url` + `title` + `aria_snapshot`，压缩：去掉链接地址行；名字 / 文本超过 160 字截断并以 `…` 结尾（目标的 label 以 `…` 结尾时按前缀匹配）；同一角色连续超过 50 个兄弟节点（长列表）只留前 50 个 + `… N more listitem`（原定 15：books.toscrape 的 50 个分类侧栏被截掉，模型看不到要点的链接）；YAML 单引号包起来的行（名字里有「: 」）先拆包。
13. 目标必须正好匹配 1 个**可见**元素才动作；多个 → `DriverError`「N visible matches，加 within」→ 交回模型。预期（exists / gone / count）只数可见元素。
14. `within` 两种写法：`{role, label}`（有名字的容器，如对话框、导航）或 `{role, text}`（容器里含这段文字，用于列表行 / 表格行——listitem 通常没有名字）。
15. 伪角色 `text` + label = 含这段文字的元素（get_by_text，子串），主要给 `read` 读总价之类没有角色的文字。
16. `set_value`：复选框 / 单选 / 开关按 "true"/"false" 勾选；select 按选项文字选（不行再按 value）；其余 fill。`key` 按在当前焦点上（fill / click 后焦点就在那个元素）。
17. 点击打开新标签页（target=_blank）→ 驱动自动切到新页；当前页被关 → 切回剩下的最后一页。JS 弹框按 Playwright 默认自动关闭。
18. 驱动接口加 `sleep()`：同步版 Playwright 只在自己的调用里处理浏览器事件，`time.sleep` 轮询会让 `page.url` 永远停在旧值（实测踩到）→ 浏览器驱动用 `page.wait_for_timeout`。
19. 默认超时 5 s（动作与等待）；安装：`pip install -e .[browser]` + `python -m playwright install chromium`。
20. 计划格式加 `answer`（BENCH_WEB Q7）：带 `"done": true` 的回复里给出；`TaskResult.answer`。
21. 没有切换 / 关闭标签页的动作：新标签页打开后要回原页，用 `goto` 原页地址（快照第一行有 url）；本地站状态在服务器端，不受影响。
