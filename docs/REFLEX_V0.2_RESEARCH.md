# Reflex V0.2 — 竞品调查与研究核实

> 日期：2026-11-29 · 对应 V0.1.1 §15「竞品调查」
> 结论先行：**混合感知 + 批量执行这一层已被开源项目做成"基础设施"，Reflex 不应再自建；真正剩下的空白是「Windows 桌面上、开源、模型无关的技能编译与可验证重放层」。**

---

## 1. V0.1 引用的研究：核实结果

| 线索 | 状态 | 要点 |
|---|---|---|
| OSWorld-Human (arXiv 2506.16042，MLSys 2026 oral) | ✅ 真实 | 规划/反思类 LLM 调用是延迟主因；最佳 Agent 步数是必要步数的 1.4–2.7×（v1）/ 2.7–4.3×（MLSys 版）；提出 grouped actions 减少调用 |
| Hybrid Computer Use (Microsoft, arXiv 2610.41432) | ✅ 真实 | 见 §2.2，是 Reflex 最直接的重叠项目 |
| cua-speedrun (arXiv 2609.40284) | ✅ 真实 | 标准化速度评测；更高推理强度有时反而缩短总时长；更快的环境 I/O 可能拉长总时长（印证 V0.1「等待过短→重复观察」） |
| ComponentBench (arXiv 2608.18307) | ⚠️ 论文真实，逐模型表未核实 | 97 种组件、2,910 任务、有人类参考轨迹；项目网站加锁，V0.1 §5.1 的逐模型耗时表仍标「未核实」 |
| V0.1 中的模型名（GPT-6 Astra、Claude Opus 5 等） | ✅ 真实存在 | 不再视为可疑标签 |

---

## 2. 竞品格局

### 2.1 官方模型工具

| 厂商 | 现状 | 对 Reflex 的影响 |
|---|---|---|
| Anthropic | `computer_toolset_20260801`，17 个成员工具，**原生支持一回合多动作（batch action）** | V0.1 的「批量执行」已是官方能力；强基线（Baseline B）必须用它 |
| OpenAI | GPT-6 Astra 官方**推荐代码执行**而非 computer 工具；Codex 已有 background computer use（macOS）与 **Record & Replay → 生成技能** | 「录一次、复用」已进入大厂产品，但目前 Mac 优先、闭源 |
| Google | Gemini Computer Use 已 GA（2026-10-30），支持浏览器/移动/桌面 | 模型侧普遍可用，差异化不在模型接入 |

### 2.2 开源驱动 / 混合感知层（与 V0.1 核心模块高度重叠）

| 项目 | 关键能力 | 结论 |
|---|---|---|
| **Microsoft HCU**（MIT） | MCP server；AX + GUI + 代码三通道；Win（UIA/FlaUI）/ macOS / Linux；**单次调用最多 64 个动作**、返回 AX diff；有 CLI + Python SDK。Windows Agent Arena：成功率 80.86%（+8.97pp），成本 −50.6%，平均耗时 220s vs 344s | 已实现 V0.1 的混合感知 + 批量 + 动作前重校验 |
| **Cua Driver**（trycua，开源） | Windows/macOS/Linux **后台**操作（UIA + PostMessage，不抢光标）；已被 Claude Desktop、Qwen Code、OpenClaw 集成 | 事实上的通用驱动层 |
| **Microsoft UFO2/UFO3**（MIT） | Windows AgentOS：UIA + 视觉混合控件检测、API 优先、PiP 隔离桌面 | Windows 多应用编排已有成熟框架 |

**判断：** V0.1 的 Hybrid Perception、Adaptive Batching、Event/State 校验中，大部分已有成熟开源实现。自建 = 重复造轮子，且很难超越。

### 2.3 技能复用 / 录制重放（Reflex 剩余差异化所在）

| 项目 | 平台 | 方式 | 局限 |
|---|---|---|---|
| Stagehand auto-caching | 浏览器 | 缓存 selector，重放 10–100× 快，失败回退推理 | 仅浏览器 |
| Browser Use deterministic rerun | 浏览器（云） | 首次 Agent 生成脚本，之后零 LLM | 仅浏览器、云端 |
| Codex Record & Replay | macOS | 用户演示 → 生成技能 | 闭源、绑定 OpenAI、Mac 优先 |
| **PreAct**（开源，研究） | Android / OSWorld / WebArena 容器 | 成功轨迹 → 状态机程序，**每步屏幕谓词校验**，失配回退 CUA；验证后才入库；热重放快 8.5–13× | 小样本（6–15 任务）；验证需可重置环境，不适用发邮件/付款；程序常有损；跨任务迁移差 |
| GPA（Salesforce，研究） | 桌面 | 单次演示 → 本地确定性重放 | 研究原型，未见可直接使用的开源产品 |
| OpenAdapt（MIT） | 桌面 | 生成式 RPA，录制/重放策略 | 偏 RPA 录制，非 Agent 编译 |

**空白：** 目前没有一个**面向开发者、开源、模型无关、跑在真实 Windows 桌面上**的「Agent 探索一次 → 编译为带校验的技能 → 本地重放 → 失配交回模型」的成熟实现——即「Windows 桌面版 Stagehand 缓存」。

---

## 3. 对 Reflex 的建议修订（需发起人确认）

| # | 建议 | 理由 |
|---|---|---|
| R1 | **不自建感知/驱动层**：以 HCU 或 Cua Driver 作为 `ComputerBackend` 适配器 | 已有成熟实现；节省数周，把精力放在差异化上 |
| R2 | **核心定位收窄为「技能编译与可验证重放层」** | 唯一明显空白；与 V0.1 D8（重复性工作流切入）一致 |
| R3 | 交付形态：Python SDK + **MCP server**，可插入 Claude Code / Codex / 任意 Agent | 与现有生态互补而非竞争；开发者获客更容易 |
| R4 | 技术差异点：用 UIA/AX 谓词做每步校验（比截图谓词稳），并解决 PreAct 未解决的**不可重置/有副作用动作**的安全校验 | 对标 PreAct 的公开局限，形成可量化贡献 |
| R5 | 强基线改为：Claude 官方 batch action + HCU/Cua Driver | 避免打稻草人 |
| R6 | 价值主张更新：「第二次起，同一工作流零 LLM 调用、快 N 倍、成本近零」 | 比「通用更快」更具体、可验证，也不怕模型变快 |

**主要风险：** Codex Record & Replay 扩展到 Windows，或 Anthropic 推出同类能力。对策：模型无关 + MCP 可插拔 + 开源可审计。

---

## 4. 对路线的影响

- **简历版（4–6 周）**：Windows + Cua Driver/HCU 后端 → 5–10 个重复任务 → 冷启动 vs 热重放的速度/成本/成功率对比 + 失配回退演示。
- **Phase 0 仍需**：5–10 位开发者访谈，验证「Windows 桌面工作流缓存」是否是真实需求。
- V0.1.1 §9–10 架构中的感知、批量模块降级为「适配器 + 少量胶水」，Skill Compilation 升为核心模块。

---

## 5. 来源

- OSWorld-Human：https://arxiv.org/abs/2506.16042
- Hybrid Computer Use：https://microsoft.github.io/Hybrid-Computer-Use/ · https://github.com/microsoft/Hybrid-Computer-Use
- cua-speedrun：https://arxiv.org/abs/2609.40284 · https://cuaspeedrun.com/
- ComponentBench：https://arxiv.org/abs/2608.18307
- Anthropic computer use：https://platform.claude.com/docs/en/agents-and-tools/tool-use/computer-use-tool
- OpenAI computer use：https://developers.openai.com/api/docs/guides/tools-computer-use
- Codex 更新：https://openai.com/index/codex-for-almost-everything/
- Gemini 3.5 Flash computer use：https://blog.google/innovation-and-ai/models-and-research/gemini-models/introducing-computer-use-gemini-3-5-flash/
- Cua Driver：https://cua.ai/docs/cua-driver · https://cua.ai/blog/inside-windows-computer-use
- UFO2：https://arxiv.org/abs/2504.14603 · https://github.com/microsoft/UFO
- Stagehand caching：https://docs.stagehand.dev/v3/best-practices/deterministic-agent
- Browser Use rerun：https://docs.browser-use.com/cloud/agent/cache-script.md
- PreAct：https://arxiv.org/abs/2606.17929 · https://github.com/19PINE-AI/PreAct
- GPA：https://arxiv.org/abs/2604.01676
- OpenAdapt：https://github.com/OpenAdaptAI/OpenAdapt
