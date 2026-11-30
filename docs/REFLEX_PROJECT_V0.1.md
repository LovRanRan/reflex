# Reflex — Low-Latency Computer Use Agent

> **项目构想与开发前讨论档案 | Project Discovery & Design Notes**  
> **版本：** V0.1.1 · Pre-research draft（V0.1 + 2026-11-29 补充决策）  
> **整理日期：** 2026-11-29（洛杉矶时间）  
> **项目状态：** Idea → Research & Development；尚未完成竞品调查、实现或基准测试  
> **暂定名称：** Reflex（发布前须核查名称冲突）  
> **核心价值主张：** Same intelligence. Faster execution.  
> **价值定义：** 更少的模型调用、更低的成本、更高的可靠性，且不绑定任何模型；「快」是最易量化的结果，而非唯一卖点。  
> **核心命题：** An agent should not need to think every time it acts.

---

## 0. 补充决策摘要（V0.1.1，优先于正文中冲突的旧表述）

V0.1 生成后，发起人又确定了以下方向。正文相关章节已同步修改。

| # | 决策 | 要点 |
|---|---|---|
| D1 | 项目目标 | 在「简历作品」与「真实有人使用的产品」之间取得平衡；不满足于只写进简历 |
| D2 | 首批用户 | **AI Agent 开发者**：需要在自己产品中接入 Computer Use、嫌慢嫌贵、不想绑定单一厂商 |
| D3 | 交付顺序 | **Python SDK → CLI → Desktop App**；SDK 是主接口，CLI 是薄封装，桌面端后置 |
| D4 | 价值定位 | 不把价值押在「快」上；主张 = 少调用 + 低成本 + 高可靠 + 模型无关 |
| D5 | 双里程碑 | **简历版**（约 4–6 周）→ **用户版**（再约 6–8 周），见 §16.2 |
| D6 | 先找用户 | Phase 0 增加 5–10 位潜在用户访谈 |
| D7 | 成功标准 | Phase 5 通过条件改为「有外部用户持续使用」，不只是「发布」 |
| D8 | 切入场景 | 重复性桌面工作流：首次 AI 探索 → 编译为技能 → 本地高速重放 → 异常交回 AI |

### 0.1 「模型变快 10 倍，Reflex 还有价值吗？」

ChatGPT 讨论中的判断是「模型变快，Reflex 的价值同样随之提升」。复核后结论：**部分成立**。

- **成立**：Reflex 减少的是调用次数，模型变快后「调用次数 × 单次延迟」仍按比例缩短；省 token / 省钱与模型速度无关；本地验证与技能复用带来的可靠性不会被取代。
- **不成立之处**：
  1. 瓶颈会转移到 UI 渲染、页面加载等本地开销，相对优势被稀释；
  2. 绝对收益缩小（60s→20s 有感，6s→2s 用户未必在乎）；
  3. 真正威胁是厂商把同类架构（批量执行、语义树、流程缓存）内置进产品，届时「快」不再是差异，只剩模型无关、本地优先和技能资产。
- **对策**：价值主张按 D4 表述；Benchmark 同时报告调用次数、成本与成功率，而不只是耗时。

---

## 阅读说明

本文是项目发起人与 ChatGPT 前期讨论的完整主题化整理（§0 为之后与 Claude 讨论补充的决策），旨在保存项目原始动机、形成过程、技术推理、产品定位、求职价值、建议决策、风险与未完成事项。它不是逐字聊天导出，也不是已经冻结的正式技术规范。为了便于开发，将重复讨论合并，并补充少量明确标注的工程实施建议。

- **[已确认方向]**：发起人已表示原则上接受此前推荐的方向；不等于完成实现或验证。
- **[建议]**：供后续工程执行或进一步评审的默认方案。
- **[待验证]**：假设、目标、研究线索、尚未核查的外部事实。
- **[非目标]**：现阶段主动排除的范围。

所有性能数字，除非明确注明是对先前讨论的外部研究转述，否则均为假设、示例、设计目标或主观评价。即使是先前讨论中引用的研究数据，本版本也没有重新访问原始来源核验；不得将其视为本项目实测结果。后续 V0.2 将补齐证据、修正可能失实或过时的引用。

## 目录

0. [补充决策摘要](#0-补充决策摘要v011优先于正文中冲突的旧表述)
1. [项目起源与讨论演进](#1-项目起源与讨论演进)
2. [问题定义与核心假设](#2-问题定义与核心假设)
3. [现有 Computer Use 技术路线](#3-现有-computer-use-技术路线)
4. [为什么主流厂商仍然使用截图](#4-为什么主流厂商仍然使用截图)
5. [人类与现有 Agent 的速度差距](#5-人类与现有-agent-的速度差距)
6. [产品定义与竞争定位](#6-产品定义与竞争定位)
7. [用户如何使用开源产品](#7-用户如何使用开源产品)
8. [项目范围与设计原则](#8-项目范围与设计原则)
9. [整体系统架构](#9-整体系统架构)
10. [核心技术模块](#10-核心技术模块)
11. [接口、状态机与运行时设计草案](#11-接口状态机与运行时设计草案)
12. [开发平台、硬件与技术栈](#12-开发平台硬件与技术栈)
13. [安全、隐私与用户控制](#13-安全隐私与用户控制)
14. [Benchmark 与科学评估方案](#14-benchmark-与科学评估方案)
15. [竞品调查与研究计划](#15-竞品调查与研究计划)
16. [开发路线、版本与验收](#16-开发路线版本与验收)
17. [GitHub、代码结构与开源发布](#17-github代码结构与开源发布)
18. （已移除）
19. [风险、决策记录与启动清单](#19-风险决策记录与启动清单)
20. [文档版本演进与后续工作](#20-文档版本演进与后续工作)
21. [附录：讨论索引、参考线索与术语](#21-附录讨论索引参考线索与术语)

---

# 1. 项目起源与讨论演进

## 1.1 发起人的原始想法

项目起源于发起人实际使用 Claude 操控电脑时的体验，而不是为了完成一个课程项目而寻找应用场景。

发起人原话：

> 我现在用claude 他就是一直截图帮我操作 我想做一个agent 调用claude api 但是截图很慢我感觉 不想人一样操作快 有什么想法吗

直接观察：Claude 在电脑操作过程中频繁获取截图，并在操作之间产生明显等待。用户感觉 AI 的操作不像熟练的人类那样连贯、快速。

最早的目标很简单：调用 Claude API，开发自己的 Agent，让 AI 操控电脑更快，同时保留对未知软件和任务的理解能力。

这是一条由真实使用体验驱动的路线：

```text
使用现有产品 → 感受到低效率 → 分析技术瓶颈
→ 提出改进假设 → 实验验证 → 开发更好的产品
```

需要区分：一个人已经亲身感受到痛点，证明这个体验问题对该用户真实存在；但不代表已经证明市场规模、付费意愿、技术新颖性或产品成功概率。

## 1.2 项目如何从截图优化演变为 Runtime 优化

最初的问题是「有没有比截图更快的方法」。讨论逐步形成了更深层的问题：如果每一个鼠标点击都需要一次远程大模型调用，即使捕获屏幕的速度提高十倍，任务的整体速度也可能没有显著改善。

因此，项目关注点由屏幕捕获本身转向完整控制循环：

- 感知：如何获取当前环境的必要信息？
- 推理：什么时候必须调用 Claude，什么时候不需要？
- 执行：哪些动作可以批量执行，哪些需要逐步决策？
- 验证：如何确定动作是否真正完成，是否可以继续？
- 恢复：意外状态发生时如何停止、修复或重新规划？
- 学习：已经成功执行过的任务能否被安全地复用？

这就是 Reflex 的技术来源：**不是训练一个比 Claude 更聪明的模型，而是设计一个能够更加高效利用 Claude 智能的执行系统。**

## 1.3 项目没有改变初心

此前讨论一度把项目扩展成一个通用 Agent Runtime 基础设施。发起人询问「这个还是最开始我提的项目吗」。最终明确：产品才是目标，Runtime 是实现目标的手段。

| 维度 | 最初构想 | 演化后的构想 |
|---|---|---|
| 核心目标 | Claude 操作电脑更快 | 在通用性与可靠性约束下减少端到端延迟 |
| 模型 | Claude API | Claude first，后续可替换 |
| 感知 | 更快的截图或替代方案 | 视觉、DOM、UIA、OS 事件混合感知 |
| 执行 | 鼠标键盘自动化 | 本地调度、批量动作、语义定位 |
| 验证 | 模型重新看截图 | 本地优先、必要时升级至模型 |
| 经验 | 未考虑 | 参数化技能存储、复用与失效检测 |
| 交付物 | 一个快速 Agent | 可直接使用的开源桌面 Agent，以及共享 Runtime |

明确的反目标：不能为了追求速度，把项目做成只能执行事先录制好宏或预设脚本的工具。Reflex 需要具备处理陌生任务的能力；重复任务可以走更快的已知路径，但未知任务不能被排除在产品设计之外。

# 2. 问题定义与核心假设

## 2.1 问题陈述

许多视觉 Computer Use 实现采用串行控制循环：

```text
Observe (截图) → Reason (模型推理) → Act (执行)
→ Observe → Reason → Act → ...
```

当动作数量增加时，图像编码、上传、网络往返、模型推理、输出解析、工具执行和界面加载等耗时都会累积。

对于「找到输入框、输入文本、切换焦点、点击确认」这类简单操作，逐动作调用高能力多模态模型可能是不必要的开销。

研究问题：

> How can we make computer-use agents operate at near-human speed without sacrificing reliability?
>
> 如何在不牺牲可靠性的前提下，让计算机智能体的操作速度尽可能接近人类？

更具可检验性的工程问题：

> 在固定任务、固定模型、固定工具权限和可比较成功率的条件下，通过减少不必要的模型调用、优化动作调度以及本地验证，能够降低多少端到端耗时与推理成本？

## 2.2 核心假设

| ID | 假设 | 验证方法 |
|---|---|---|
| H1 | 模型调用及等待是简单 GUI 任务的主要可优化瓶颈 | 为各阶段添加独立计时，分析关键路径 |
| H2 | 具有前置/后置条件的动作批次能够减少模型往返 | 单步 vs 批量，同模型同任务 |
| H3 | 本地语义状态验证可替代部分视觉推理 | 比较验证延迟、错误放行和误中止率 |
| H4 | DOM/UIA/OS 事件能在部分场景提供更快、更精确的感知 | 对比视觉与语义感知，记录覆盖率 |
| H5 | 事件驱动的等待比固定 sleep 更能平衡延迟和正确性 | 对比固定等待、立即观察与事件/条件等待 |
| H6 | 参数化技能复用能使重复或相似任务更快 | 冷启动、热启动、参数变化、布局变化测试 |
| H7 | 加速机制可独立于单一模型 | 后续在至少两种模型适配器上复现实验 |

这些是假设而不是结论。尤其 H1 需要先测量：实际商业客户端的延迟可能来自产品内部不可见环节，不能仅凭观察断言其原因。

## 2.3 延迟模型

对于完全串行的基线，可以用以下近似模型：

```text
T_total ≈ Σ (T_capture + T_encode + T_network + T_inference
             + T_parse + T_action + T_settle + T_verify + T_retry)
```

优化方向：减少推理次数、压缩必要上下文、替换固定等待、减少重复动作以及在无数据依赖时并行。对于异步系统，阶段时间可能重叠，应计算关键路径而不是直接把所有 span 相加。

假设某一次操作的耗时如下（不是 Claude 的实测）：

| 环节 | 示例耗时 |
|---|---:|
| 捕获屏幕 | 15 ms |
| 图像编码 | 25 ms |
| 网络往返 | 200 ms |
| 模型理解与推理 | 1800 ms |
| 动作执行 | 10 ms |
| 合计（未计入界面稳定等待） | 2050 ms |

把截图从 15 ms 降到 1 ms 只能节约 14 ms；如果实际瓶颈是大模型往返，就不值得把全部研发资源投入截图速度。

另一个示例：30 个动作，每次远程推理 2 秒，本地动作 0.15 秒。

- 单步基线：30 × (2 + 0.15) = 64.5 秒。
- 每轮执行 6 个动作：5 × 2 + 30 × 0.15 = 14.5 秒。
- 理论加速：约 4.45 倍。

以上忽略了界面加载、批次规划更长的推理、状态验证、重试等开销，只用于说明潜力。不能把此结果直接写成实际性能。

# 3. 现有 Computer Use 技术路线

## 3.1 四种基本路径

| 方式 | 原理 | 速度潜力 | 局限 |
|---|---|---|---|
| Screenshot + Coordinate Grounding | 视觉模型识别截图并返回坐标 | 通常受视觉推理与模型往返限制 | 坐标误差、缩放、过期截图、视觉语义不稳定 |
| DOM / CDP | 读取网页结构并使用语义定位器 | 较高 | 主要覆盖浏览器；canvas、跨域 iframe 等可能限制访问 |
| Accessibility Tree | 读取操作系统/应用无障碍树 | 较高 | 软件暴露的节点可能不全、过期、无法反映视觉遮挡 |
| API / Programmatic | 直接调用应用或系统接口完成任务 | 常很高 | 接口覆盖、权限及副作用不同；并非纯 GUI 操作 |

截图是观察方式；坐标点击是执行方式，两者不必绑定。即使视觉发现目标，也可利用 UIA 确认目标或进行语义化交互。也可以使用 DOM 发现元素再进行物理点击。

### A. Screenshot-based GUI

```text
capture → multimodal grounding → click(x,y) → observe
```

优点：不依赖应用内部接口；只要界面可见，便可尝试操作。缺点：需要对图像进行反复解释，点击位置和当前界面状态容易不一致。

### B. Browser DOM

例如一个具有 id 的按钮，可通过 Playwright 定位：

```python
page.locator("#login").click()
```

更稳健的场景可使用 `get_by_role()`、可访问名称与自动等待机制。DOM 不等于所有网页状态，不能假设任意网页均可用结构化方式处理。

### C. Accessibility Tree

Windows UI Automation（UIA）或 macOS Accessibility API 能提供可访问名称、角色、状态、层级，有时提供交互模式。比如：

```text
Window: Login
  Edit: Username
  Edit: Password
  Button: Sign in
```

Agent 可使用语义目标而不是固定坐标。仍须处理弹窗、窗口焦点、跨进程访问限制和缺失节点。

### D. Programmatic/API

例如通过文件接口读取报表，或通过授权服务 API 完成任务，不必逐次点击图形控件。其评价标准与纯 GUI 不同，不能混为一谈。

## 3.2 主流模型及产品

此前讨论涉及 Claude、Codex/GPT 与 Gemini。核心共识是：必须区分模型本身、厂商提供的 Computer Use 工具，以及面向用户的商业产品运行时。

| 对象 | 前期讨论的判断 | 仍需核实 |
|---|---|---|
| Anthropic Claude | 公开 Computer Use 路径常用截图、坐标与鼠标键盘；部分产品也有结构化浏览器工具 | 当前 API 的具体工具版本、批量动作能力、实际客户端调度 |
| OpenAI Codex / GPT | 编程任务可使用文件和终端；浏览器或桌面工具可能采用结构化信息或视觉输入 | 当前 Codex、ChatGPT Work、API Computer Use 的边界与平台差异 |
| Google Gemini | 公开 Computer Use 路径使用屏幕图像与操作坐标；可结合其他工具 | 当前模型名称、API 支持方式、内置工具是否提供语义访问 |

本项目不能假定任何厂商的商业产品只依赖截图，也无法根据公开工具协议推断其私有内部实现。有关模型名称、API 协议、功能与速度的数据应在 V0.2 重新确认。

# 4. 为什么主流厂商仍然使用截图

## 4.1 截图提供跨应用的统一观察接口

不同软件的程序化接口不一致：浏览器有 DOM，Excel 有 COM/Office 接口，文件管理器有 Windows API，一些应用可能没有公开语义接口。截图可以抽象为通用像素输入，鼠标和键盘则是共同的操作方式。

对于训练和部署通用模型，这种统一性非常有价值；厂商选择截图并不意味着他们不知道更快的自动化接口。

## 4.2 视觉是结构化接口的重要补充

例如 UIA 返回某个按钮 `enabled=true`，但实际屏幕上有一个模态弹窗遮挡按钮。纯结构化读取可能无法完整反映这一情形。反过来，截图也可能落后于实际界面，或无法准确解释按钮状态。两种信息源相互补充。

## 4.3 速度、通用性、可靠性的工程权衡

```text
                     通用性
                       /\
                      /  \
                     /    \
                    /Reflex\
                   /________\
                 速度       可靠性
```

这是设计目标示意，不是已证明的理论不可能三角。

| 加速策略 | 潜在问题 |
|---|---|
| 批量动作 | 早期动作出错可能让后续动作全部失效 |
| 低成本模型 | 对陌生界面的理解、定位能力不足 |
| 异步感知 | 动作可能依据过期的观察结果 |
| 预测执行 | 软件实际状态与预测不同 |
| 技能复用 | 软件更新、布局变化、用户权限变化导致旧技能失效 |
| 结构化接口 | 跨平台、跨应用覆盖不全 |
| 高频截图 | GPU/CPU 消耗、隐私、重复推理；捕获太早会得到旧状态 |

项目并非认为大厂忽略了这些方案，而是研究如何在独立 Runtime 中组合它们并用实证验证收益。

# 5. 人类与现有 Agent 的速度差距

## 5.1 前期讨论记录：尚待原文复核

此前的讨论引用了 OSWorld-Human、ComponentBench、CUA-Speedrun 等研究或网站，并提出简单界面操作仍可能存在数倍的人机差距。本节保存这些讨论中已经提出的调查线索与数字，以免丢失；不保证它们的真实性、最新性或统计口径。尤其 2026 年的项目、模型标签及排行榜必须在 V0.2 重新查证，若无法找到原文，应删除相关数字。

### ComponentBench（前期转述，未复核）

此前对话称其覆盖 2,910 个任务、97 种 UI 组件、7 种模型，最快配置约为人类耗时的 3.7 倍，并转述如下数据：

| 模型标签（原讨论） | 人类 | AI | 讨论中的耗时倍数 |
|---|---:|---:|---:|
| GPT-5.4 mini | 3.6 s | 14.2 s | 3.9x |
| Gemini 3.1 Flash-Lite | 3.1 s | 15.8 s | 5.1x |
| GPT-5.4 | 4.2 s | 23.0 s | 5.5x |
| Gemini 3 Flash | 4.3 s | 27.6 s | 6.4x |
| Qwen3-VL-235B | 2.9 s | 26.8 s | 9.3x |
| GPT-5 mini | 3.3 s | 71.8 s | 21.5x |

注意：原讨论称这是成功任务子集的比较；不同模型的成功任务可能不同，不能直接用于无条件排行榜。表中四舍五入的时间与倍数也可能有差异。参考线索：`https://arxiv.org/abs/2608.18307`，待核查论文是否对应、版本与表格。

### OSWorld-Human（前期转述，未复核）

原讨论举例：将两段文字调整为双倍行距，人类预计 30 秒内完成，某较早 Agent 用时约 12 分钟；另提及 Agent 操作步数可能是必要步骤的 2.7–4.3 倍，推理相关耗时占 75%–94%。这些不能直接泛化到当前最新模型，也不能作为本项目实测。参考线索：`https://arxiv.org/abs/2506.16042`。

### CUA-Speedrun（前期转述，未复核）

原对话记录了一份声称包含 50 项 OSWorld 任务的速度排行榜：

| 原讨论模型/配置标签 | 平均耗时（原转述） | 任务得分（原转述） |
|---|---:|---:|
| GPT-6 Astra Medium | 90.2 s | 89.6% |
| GPT-5.6 Luna Medium | 100.6 s | 81.6% |
| GPT-5.6 Sol XHigh | 108.3 s | 81.6% |
| Gemini 3.8 Flash Low | 127.1 s | 91.6% |
| Claude Opus 5 High | 136.0 s | 91.6% |
| Claude Sonnet 5 High | 140.8 s | 89.6% |
| Gemini 3.8 Flash Medium | 250.1 s | 91.6% |
| Kimi K3 Max | 443.7 s | 89.6% |

这些模型标签与数字仅作历史讨论记录，不确认是正式型号或真实排行榜。原讨论还提到将动作后截图等待从秒级降到毫秒级，某次实验反而从 89.5 秒变为 99 秒，解释可能是软件尚未渲染完成导致重复观察。此机制值得自行实验，但该特定结果尚待复核。参考线索：`https://cuaspeedrun.com/`。

## 5.2 产品切入位置（设计假设）

不需要证明所有 AI 任务都比人类慢。复杂任务可能由规划、写代码、检索或数据处理主导，Agent 也可能利用程序接口比人更快。Reflex 的首要关注点是动作多、推理需求低、用户能够直观感受到停顿的桌面任务。

假设熟练人类 30 秒完成某项简单桌面操作：

| 执行者 | 示例任务耗时 | 性质 |
|---|---:|---|
| 专用自动化脚本 | 1–5 s | 已知流程的假设示例 |
| 人类 | 30 s | 比较基准假设 |
| Reflex 长期目标 | 30–45 s | 设计目标 |
| Reflex 初期目标 | 60–90 s | 设计目标 |
| 传统视觉 Agent | 120–300 s | 假设性市场区间，需实测 |
| 较慢视觉 Agent | 300 s 以上 | 假设示例 |

速度指标建议使用同一任务的时间比：`Speedup = baseline_time / reflex_time`；`Human gap = reflex_time / human_time`。避免把「耗时减少 70%」与「速度提高 70%」混用。

## 5.3 优先场景

前期讨论的主观优先级：Windows 桌面操作 9.5/10；跨软件连续操作、重复性办公、实时交互约 9/10；浏览器约 7/10；代码编写及复杂研究约 4/10。这不是市场调查。

建议首先围绕 Windows 上 5–30 个动作、数秒到数分钟的典型任务建立可重复测试。若强基线已接近人类速度，或有效加速仅存在于预设脚本，应收窄或调整产品方向。

# 6. 产品定义与竞争定位

## 6.1 产品身份

| 项目 | 定义 |
|---|---|
| 暂定产品名 | Reflex |
| 英文描述 | High-Performance Desktop AI Agent / Low-Latency Computer Use Agent |
| 产品使命 | 让 AI 操控电脑尽可能接近人类速度，同时保持通用性、可靠性和用户控制权 |
| 产品类型 | Local-first、开源、模型无关的桌面 AI Agent |
| 价值主张 | Same intelligence. Faster execution.（含义见 §0 D4：少调用、低成本、高可靠、模型无关） |
| 第一平台 | Windows 11（实际系统版本待确认） |
| 首个模型 | Claude API |
| 首批用户 | AI Agent 开发者：要在自己产品中接入 Computer Use、对速度和成本不满意、不想绑定单一厂商 |
| 主要交付形式 | Python SDK → CLI → Desktop Application |
| 切入场景 | 重复性桌面工作流（AI 探索一次 → 技能化 → 本地重放 → 异常交回 AI） |
| 分发方式 | PyPI（`pip install`）/ GitHub 源码 / 后期 Releases 安装包 |
| 成本模式 | 免费开源 + BYOK（Bring Your Own Key） |

## 6.2 用户为什么不直接用 Claude、Codex 或 Gemini？

基础模型提供智能，Reflex 提供利用智能的执行机制。类似 IDE 产品可以基于第三方模型构建更好的工作体验，Reflex 并不需要在基础模型能力上胜过 Anthropic 或 OpenAI。

```text
直接使用厂商产品：模型 → 厂商 Runtime → 计算机
使用 Reflex：    模型 → Reflex Runtime → 计算机
```

用户迁移的理由必须来自实际收益，而非架构名称：

| 潜在优势 | 对用户的价值 | 如何证明 |
|---|---|---|
| 更快 | 缩短任务等待和操作间停顿 | 端到端延迟和真实用户体验对照 |
| 更便宜 | 降低单任务模型费用 | 真实 API usage 与费率统计 |
| 越用越快 | 重复工作流不需要重新探索 | 冷/热任务与不同参数复用实验 |
| 模型可替换 | 选择不同质量、速度、成本的模型 | 适配器和跨模型任务测试 |
| 本地优先 | 对设备、技能、日志和权限有更多控制 | 本地存储、网络出站审计、权限设计 |
| 开源 | 可以理解、定制、审计执行逻辑 | 可安装源码、文档、许可证与测试 |

本地优先不等于完全离线。云端模型仍可能收到经用户授权的截图、文本和上下文。不能宣传所有数据均在本地处理，除非确实采用离线模式并经过验证。

用户已经支付 Claude/ChatGPT 订阅费时，API 费用可能构成新的使用门槛。订阅一般不能直接等同于 API 额度，具体产品政策需重新查证。免费开源也不等于免费推理。

## 6.3 目标用户和场景

| 群体 | 初期优先级 | 理由 |
|---|---|---|
| AI Agent 开发者 | **P0（首要）** | 自带 API Key、读 GitHub、能通过 SDK 集成并反馈；与开源 + BYOK 天然契合 |
| 已有 Computer Use 用户 | P0 | 已经理解价值，能够直接感知加速 |
| 重复办公操作用户 | P1 | 技能复用具有直接价值 |
| 普通非技术用户 | P2 | 需要成熟安装包和权限交互 |
| 企业自动化团队 | 后期 | 涉及合规、部署、审计和服务保障 |
| 游戏用户 | 非初期目标 | 实时控制、反作弊和授权问题不同 |

典型场景：文件整理、文档格式调整、浏览器与本地文件之间的切换、软件配置、电子表格处理、IDE 中的非编码界面操作。应优先选择不涉及真实付款、邮件发送或系统关键配置的安全测试任务。

## 6.4 产品竞争力假设

之前用以下假想数据说明迁移动机：现有 Agent 120 秒，Reflex 初期 40 秒、进阶 15 秒、已学习任务 5 秒。另一个假设是陌生任务提速 3 倍、重复任务 10 倍、API 成本下降 70%。这些是挑战目标，不是预测。

如果只快约 10%，额外安装、API 配置和学习成本可能让普通用户不愿迁移；如果实际任务明显更快、成功率相当，且使用更便宜，迁移动机才更明确。没有固定的市场阈值，应通过用户访谈和安装试验检验。

窄切入优于宽定位：「通用更快的桌面 Agent」难以与大厂竞争；「重复性工作流的 AI 探索 + 技能重放」是大厂不会专门做、传统 RPA 又不够智能的空间（D8，待 Phase 0 验证）。

## 6.5 商业化（远期，不进入 MVP）

可选方向：Community 免费 BYOK；Pro 提供高级技能或同步；Cloud 提供隔离云端环境；Enterprise 提供审计、权限和私有化。当前不承诺收费，不建立服务器或计费系统，优先证实技术可行性与用户需求。

# 7. 用户如何使用开源产品

## 7.1 三种交付形式，共享一个 Runtime

> **交付顺序（D3）：Python SDK → CLI → Desktop App。** SDK 是首要接口（面向开发者），CLI 是 SDK 的薄封装，与 SDK 同期提供；Desktop App 后置。下文各小节保留原讨论内容，顺序以此为准。

### CLI（与 SDK 同期，薄封装）

以下为未来期望的接口示例，不代表现有命令已经可运行：

```bash
# 未来仓库地址；<username> 需替换为实际 GitHub 用户名
git clone https://github.com/<username>/reflex-agent.git
cd reflex-agent
pip install -e .
reflex configure
reflex run "Open Chrome and search for NVIDIA earnings" --mode hybrid
reflex benchmark --suite smoke --mode gui
```

初期命令建议至少包括 `configure`、`run`、`status`、`benchmark`，以及清理/查看本地数据的入口。API Key 输入不应在终端历史中明文留存。

### Desktop App（产品成熟后）

使用流程：GitHub Releases 下载 Windows 安装程序 → 安装 → 配置模型及 API Key → 授予必要权限 → 输入自然语言 → 实时查看执行状态 → 随时暂停或停止。

可能的界面：

```text
┌──────────────────────── Reflex ──────────────────────────┐
│ New Task │ History │ Skills │ Metrics │ Settings         │
│ Model: Claude        Mode: Hybrid       Status: Ready    │
│                                                          │
│ Task: 打开浏览器并把指定数据整理到本地 Excel 工作簿        │
│                                                          │
│ ✓ Task planned                                           │
│ ✓ Browser opened                                         │
│ … Verifying expected page state                          │
│                                                          │
│ Elapsed: ...     API Calls: ...      Actions: ...          │
│ [Pause]   [Resume]   [Stop]                               │
└──────────────────────────────────────────────────────────┘
```

界面应重视当前控制状态、任务目标、确认请求、错误与停止能力。执行日志默认不泄露敏感内容。实际 GUI 技术栈留待 Runtime 稳定后决定；React + TypeScript 是候选，而非早期必要条件。

### Python SDK（首要交付）

```python
from reflex import Agent  # 未来接口示意

agent = Agent(model="claude", execution_mode="hybrid")
result = agent.run("Open a sample spreadsheet and format its header")
print(result.success, result.elapsed_time, result.api_calls)
```

SDK 允许其他开发者嵌入 Runtime，而不必使用 Reflex 的 GUI。若模型和操作系统适配层设计良好，三类产品不需要三套核心代码。

## 7.2 基础设施成本

| 资源 | 提供者 |
|---|---|
| CPU、可选 GPU、磁盘 | 用户自己的电脑 |
| 云端大模型 API | 用户自己的授权账户 |
| API 请求成本 | 用户承担（BYOK） |
| 本地感知、执行、技能 | Reflex 在用户设备运行 |
| 代码及发布 | GitHub 仓库与 Releases |

初期无需自建持续运行的云服务。未来若引入遥测、更新服务、技能同步或云端执行，需重新评估成本和隐私，遥测默认不收集任务内容。

# 8. 项目范围与设计原则

## 8.1 V1 目标与非目标

这里的 V1 表示首个成熟开源产品目标，不等于本次 V0.1 文档或第一周代码。

| 功能 | V1 目标 | 说明 |
|---|---|---|
| 自然语言任务 | 支持 | Claude 负责高层计划与复杂推理 |
| Windows 桌面 | 支持 | 单用户会话、非管理员运行 |
| 单显示器 | 支持 | 多显示器与复杂 DPI 往后做 |
| 单任务 | 支持 | 并行感知不代表并行抢占同一个桌面 |
| 鼠标键盘 | 支持 | 最小基础动作集合 |
| 浏览器 | 支持 | GUI 和结构化模式分开评估 |
| 跨软件任务 | 支持 | 重点验证通用性 |
| 未知界面 | 目标支持 | 视觉 fallback，不保证任意软件任务都成功 |
| 本地验证与异常恢复 | 支持 | 正确性与安全基础 |
| 技能复用 | 产品阶段支持 | 先做可验证的参数化技能 |
| macOS/Linux | 暂缓 | 保留抽象层 |
| 多显示器、多任务 | 暂缓 | 复杂状态管理超出第一版范围 |
| 游戏、语音交互、移动端 | 暂缓 | 不影响核心假设验证 |
| 自训练基础模型 | 非目标 | 以现成模型和本地感知为主 |
| 企业平台、商业计费、云集群 | 非目标 | 不应成为研发瓶颈 |

## 8.2 两种操控模式与公平边界

- **GUI Mode**：仅用屏幕可见信息和鼠标键盘操作来完成任务；允许本地视觉/OCR，不能借助 DOM、UIA 树或业务 API 读取额外任务信息。适用于严格视觉公平对照。
- **Semantic GUI / Hybrid Mode**：使用 UIA、DOM、系统事件等结构化信息，可根据明确权限使用语义操作接口或直接 API。目的是完成用户任务，而非完全模仿人类物理动作。

前期讨论仅定义 GUI 与 Hybrid 两种用户模式。上面的严格 GUI 边界是为了实验清晰增加的建议；如需单独比较 UIA/DOM 但仍通过鼠标操作，可增加独立的 semantic-gui 实验配置，不必先增加产品模式。任何跨模式的比较都要说明权限差异。例如 Claude 用鼠标编辑表格而 Reflex 使用 Python 直接改文件，证明的是业务效率，不是纯 GUI 加速。

## 8.3 十项设计原则

| 原则 | 工程要求 |
|---|---|
| Performance First | 测关键路径，优化真正瓶颈，而非单项理论吞吐 |
| Reliability Before Speed | 成功率和安全为硬约束，不通过盲目点击提速 |
| Model Agnostic | Core 不直接依赖特定厂商消息格式 |
| General Purpose | 支持未知任务；技能不是唯一执行入口 |
| Local First | 可在本地完成的感知、校验和执行优先本地化 |
| Security by Design | 所有动作经过权限检查，默认最小权限 |
| Benchmark Driven | 性能结论可复现、可追踪、附失败数据 |
| Modular Architecture | 感知、模型、执行、策略可独立替换 |
| User in Control | 用户可中止和接管，副作用操作需要授权 |
| Simplicity First | 优先验证最低复杂度的有效方案 |

优先级冲突时：用户安全与明确授权 > 正确性和可靠性 > 性能 > 功能广度与界面美观。

# 9. 整体系统架构

## 9.1 双层决策架构（System 1 / System 2）

```mermaid
flowchart TD
    U[User Task / CLI / Desktop / SDK] --> G[Task Manager and Permission Policy]
    G --> P[System 2: Cloud Planner / Claude]
    P --> R[System 1: Reflex Runtime]
    R --> Q[Action Scheduler]
    R --> E[Event Monitor]
    R --> V[State Validator]
    R --> S[Skill Store]
    R --> M[Model Router]
    E --> O[Observation Store]
    O --> V
    Q --> C[Platform Adapters]
    C --> W[Windows Desktop and Browser]
    W --> E
    V -->|Expected state| Q
    V -->|Unexpected or uncertain state| M
    M -->|Escalation| P
    G -->|Cancel or revoke| R
```

System 2（慢速层）：理解用户意图、规划任务、处理未知状态、异常诊断、选择技能或生成新的动作计划。首期接 Claude，后续可接 GPT/Gemini 等支持相应工具能力的模型。

System 1（快速层）：本地观察、执行、验证、等待、技能复用和权限控制。它可以是确定性程序、规则和可选小模型的组合，不必自行训练一个新的 LLM。这里的 System 1/System 2 是架构类比，不宣称复刻人类认知系统。

## 9.2 数据流与控制流

1. 用户下达任务，Task Manager 创建 session、权限范围与预算。
2. 获取初始观测：活动窗口、截图或语义树，以及时间戳和 observation ID。
3. 查找合适且经过验证的技能；否则请求 Claude 制定计划或动作批次。
4. 计划解析后经过 schema 校验、权限检查、环境前置条件验证。
5. Scheduler 串行拥有 GUI 输入执行权；感知可异步运行。
6. 执行动作并监听预期状态变化。验证成功后进入下一步。
7. 如果遇到超时、未知状态、用户接管或权限变化，暂停后续动作并决定恢复、重新规划或请求用户。
8. 完成后进行任务级独立验证，生成结果与性能报告。符合条件的成功轨迹可进入技能候选库。

## 9.3 分层依赖

```text
Interfaces (CLI, Desktop, SDK)
    ↓
Application (task sessions, lifecycle, permissions)
    ↓
Core (planner protocol, scheduler, state, verifier, memory)
    ↓
Ports (ModelProvider, ComputerBackend, Observer, Executor)
    ↓
Adapters (Claude, Windows, Browser, OCR, SQLite)
```

Core 仅依赖抽象协议。Windows、Anthropic SDK 和 Playwright 等具体依赖放在适配器。第一版不需要实现所有平台；只要保证接口没有把 Windows 特定对象泄漏到 Core 即可。

# 10. 核心技术模块

## 10.1 Event-Driven Agent Runtime

传统逐步循环往往执行动作后固定等待，再请求完整观察与模型推理。事件驱动 Runtime 则监听界面变化、应用事件和条件满足情况，只在需要高层判断时升级。

候选事件：窗口创建、激活、关闭；UIA 属性变化；网页导航或加载；屏幕 ROI 变化；文件系统事件（仅 Hybrid 且权限允许）；超时；用户输入；取消。

设计约束：

- 感知事件不能无限堆积；采用有界队列、去抖动和合并。
- 对高频屏幕观测可使用 latest-only 策略，对安全、取消和动作完成等事件不能随意丢弃。
- 每个事件具有 monotonic timestamp、session ID、相关 action ID 或 observation ID。
- 不因「出现变化」就认为动作成功；变化需要符合预期。
- 事件不能覆盖的场景采用条件轮询和超时 fallback。
- 等待应考虑界面渲染和加载，而不是固定认为获取最新帧就等于状态稳定。

## 10.2 Adaptive Action Batching

基本思想：让模型一次给出多个可执行动作或条件化子计划，减少往返。批次不是无条件鼠标宏，而是有验证约束的执行单元。

| 状态 | 推荐批次策略 |
|---|---|
| 稳定、低风险输入操作 | 较长批次 |
| 已验证且可逆的导航 | 中等批次 |
| 陌生界面、目标不唯一 | 单步或短批次 |
| 需要等待异步加载 | 到等待条件处切断或暂停批次 |
| 用户确认或敏感动作 | 明确授权后单独执行 |
| 前置条件失败 | 停止剩余批次，刷新观察并恢复 |

最小实现：固定上限、操作风险分类、前后置条件；不必一开始训练动态风险模型。后续可以根据历史验证成功率、动作类型、观察新鲜度、应用稳定性等调整批长。

例如登录流程只作协议说明：输入用户名 → 切换焦点 → 从受控本地凭据引用填充密码 → 提交。默认禁止读取密码或自动向未知站点提交；需要授权、站点校验，真实密码不发送给模型和日志。早期实验优先使用无敏感数据的表单。

## 10.3 Local State Verification（最重要的核心模块之一）

每个重要动作需要前置条件（precondition）与期望后置状态（postcondition）。

| 例子 | GUI 验证 | Hybrid 验证 |
|---|---|---|
| 打开应用 | 识别标题或画面 | 活动窗口/进程状态 |
| 点击搜索 | 视觉确认结果出现 | DOM locator 或 UIA 条件 |
| 保存测试文件 | 观察保存确认 | 文件存在、内容哈希（有权限时） |
| 关闭弹窗 | 弹窗 ROI 消失 | 窗口或 UIA 节点消失 |

验证应输出 PASS / WAIT / FAIL / UNKNOWN，不应将模型的自我声明当作最终成功证明。UNKNOWN 可以升级至 Claude、请求用户或安全中止。

动作验证与任务验证分离：点击保存按钮成功不代表文件确实写入；打开文件成功不代表完成所需编辑。最终 Benchmark 用独立 checker 判定任务成功。

## 10.4 Hybrid Perception

建议采用按需选择，而非绝对固定优先级。初始启发式：OS/应用事件 → DOM/UIA → OCR/CV → 本地视觉模型 → Claude 多模态。各层需根据任务权限、信息覆盖率、准确率和实际延迟选择。

候选感知方案：

| 模块 | 用途 | 约束 |
|---|---|---|
| MSS | 基础截图基线 | 简单可用，先测实际性能 |
| DXcam / Desktop Duplication | 高频 Windows 屏幕获取 | 驱动、锁屏、远程会话等兼容性需验证 |
| Windows Graphics Capture | 原生捕获候选 | 平台集成成本待评估 |
| OpenCV | 帧差、ROI、模板匹配 | 动画、光标和主题变化造成误报 |
| PaddleOCR | 识别文字和位置 | 模型资源和处理时间需实测 |
| OmniParser | UI 元素结构化候选 | 模型版本、显存、许可证及速度待查 |
| YOLO 或小型 VLM | 特定元素检测、简单识别 | 未训练/未验证的通用 UI 能力不应假定 |
| UI Automation / pywinauto | Windows 语义树 | COM 线程、控件覆盖、权限需处理 |
| Playwright / CDP | 浏览器 DOM、事件与操作 | 仅限受控浏览器及明确授权 |

### 实时屏幕与 delta

本地持续或按需获取画面；使用 frame differencing、SSIM、ROI 或 hash 等确定是否需要重新观察。对发生变化的区域可以裁剪后发送，但需要附上原始坐标偏移、缩放、窗口范围和必要全局上下文。仅发送变化区域可能丢失语义或漏掉位置关系，因此保留全屏 fallback。

不是每一帧都运行 OCR 或本地 VLM，更不是每帧都上传云端。应对捕获频率、CPU/GPU 占用、内存队列与模型调用进行测量。最早 POC 可以按需捕获而非直接构建高频视频系统。

## 10.5 Skill Compilation / Memory

技能复用是长期产品差异化假设。第一次执行未知任务：模型规划 → 本地执行 → 独立验证 → 提取候选技能。再次遇到相似任务：匹配技能 → 检查版本与前置条件 → 带参数执行 → 验证 → 成功或失效回退。

区别于固定坐标的鼠标宏：

| 鼠标宏 | Reflex 技能 |
|---|---|
| 点击 (500,300) | 查找当前窗口中的搜索框 |
| 输入 NVIDIA | 输入参数 `keyword` |
| 等待 3 秒 | 等待搜索结果符合指定条件 |
| 点击第一个固定坐标 | 根据业务条件选择匹配目标 |
| 不记录错误语义 | 失败处理、超时、恢复和审计 |

建议技能包含 ID、版本、应用指纹、适用任务描述、参数 schema、动作、前后置条件、必要权限、成功/失败统计、来源、最后验证时间和失效条件。参数不能包含持久化的明文密码。自动学习的技能需经过验证与必要审查，避免把错误轨迹、恶意网页指令或偶然成功的操作永久固化。

第一版可用 SQLite 存储结构化 JSON 技能并以明确规则匹配，后期再考虑向量检索、跨布局泛化、自动编译和策略学习。数据库中的技能是数据，不是可以任意执行的代码。

## 10.6 Model Routing 与预测式执行

Claude 处理复杂或不确定的任务；确定性本地逻辑先承担简单且可验证的控制。后续可以接入便宜模型或本地小型 VLM，但路由需有置信度、超时和 fallback，不能假设本地模型一定更快。

预测式执行是指计划中预先定义下一状态与下一步，例如点击搜索后等待结果出现，再执行已规划的选择动作，而非在未经确认的界面上盲目预点击。

异步执行不等于多个线程同时操作鼠标。可并行的是观察、日志、模型请求（有明确依赖和取消规则时）以及准备工作；同一桌面会话的交互应由单一输入所有者调度。推理结果必须与其 observation/version 绑定，以避免 stale plan。

# 11. 接口、状态机与运行时设计草案

本节在原讨论基础上补充最小可实现接口，供后续 Architecture 文档评审；不是冻结的 API。

## 11.1 平台与模型抽象

```python
from typing import Protocol, Any

class ComputerBackend(Protocol):
    def screenshot(self) -> Any: ...
    def click(self, x: int, y: int) -> None: ...
    def type_text(self, text: str) -> None: ...
    def press(self, key: str) -> None: ...
    def get_active_window(self) -> Any: ...

class SemanticObserver(Protocol):
    def get_ui_tree(self) -> Any: ...

class ModelProvider(Protocol):
    async def plan(self, request: Any) -> Any: ...
```

后续将 `Any` 替换为 Pydantic 或 dataclass 类型。UIA 不作为严格 GUI 模式的强制依赖，可选能力以 capability negotiation 声明。WindowsBackend 与未来 MacOSBackend 分别实现平台端口。模型适配器统一输出内部 Plan/Action，而不是让 Core 依赖某个厂商的 tool-call JSON。

## 11.2 Action 示例

```json
{
  "action_id": "a_002",
  "observation_id": "obs_015",
  "operation": "click",
  "target": {"kind": "semantic", "role": "button", "name": "Search"},
  "preconditions": ["target_visible", "window_matches"],
  "expected_state": {"kind": "element_visible", "name": "Search results"},
  "timeout_ms": 5000,
  "risk": "low",
  "recovery": "reobserve_and_replan"
}
```

风险等级由本地策略重新判断，模型声明仅作为输入，不得自行决定放行。前置条件应采用受控的谓词类型，而不是允许任意代码表达式。目标位置可采用语义选择器或像素坐标，但应保留原观测范围、DPI 与窗口绑定信息。

## 11.3 Observation 示例

```text
Observation
  observation_id, session_id, monotonic_time
  window_id, viewport_bounds, display_scale
  screenshot_reference (optional), semantic_tree (optional)
  source, freshness, capabilities, privacy_labels
```

必须能够确定动作使用的观测是否仍有效。如果窗口、焦点或截图区域状态发生变化，应重新定位或刷新计划。截图数据不必写入磁盘；可以使用短期内存引用，按调试授权保存。

## 11.4 Task 生命周期

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Planning: start
    Planning --> Executing: validated plan
    Executing --> Verifying: action result
    Verifying --> Waiting: expected state pending
    Waiting --> Verifying: event or condition
    Verifying --> Executing: pass and remaining actions
    Verifying --> Recovering: fail or unknown
    Recovering --> Planning: replan
    Recovering --> Failed: budget exhausted
    Verifying --> Completed: task checker passes
    Executing --> Paused: user or approval
    Paused --> Planning: resume with fresh state
    Planning --> Cancelled: cancel
    Executing --> Cancelled: cancel
    Waiting --> Cancelled: cancel
    Paused --> Cancelled: cancel
    Completed --> [*]
    Failed --> [*]
    Cancelled --> [*]
```

实际状态机需要对所有可运行状态支持取消、超时、权限撤销与预算检查，上图只是核心转换示意。恢复次数有限；禁止无限重试。不能保证任意动作都能回滚，具有副作用的动作需在执行前检查幂等性和必要确认。

## 11.5 日志与可观测性

建议按任务记录结构化 JSONL 或 SQLite 事件：run ID、action ID、时间戳、耗时、模型名称/版本、输入输出 token、工具、结果码、重试次数、验证结果、取消原因。默认避免记录完整截图、API Key、密码及用户私人文本；允许针对受控样例启用调试轨迹。

同时记录模型调用的请求准备、首 token（如可观察）、完整返回、工具执行、软件等待和验证时间。遇到阻塞的 UIA/捕获调用，应在合适线程或专用 worker 中执行，不阻塞 asyncio 主循环；具体 COM 线程模型待调查。

# 12. 开发平台、硬件与技术栈

## 12.1 Windows-first 决策

发起人拥有 Mac 和 Windows PC；此前提及 PC 配备 RTX 3070，并使用过 Ollama。Windows 优先是基于现有硬件、桌面自动化场景及 CUDA 生态的建议，并非证明 Windows 本身比 macOS 更适合所有 Agent。

| 维度 | Windows | macOS |
|---|---|---|
| 捕获 | MSS、DXcam、Desktop Duplication、Windows Graphics Capture | ScreenCaptureKit 等 |
| 输入控制 | PyAutoGUI、Win32/SendInput | Quartz/CGEvent 等 |
| 语义感知 | UI Automation | Accessibility API |
| 本地视觉 | NVIDIA CUDA（现有 PC） | Metal/Apple Silicon（具体机型待确认） |
| 权限 | 用户会话、UAC、进程权限限制 | 屏幕录制、辅助功能等权限 |
| 浏览器 | Playwright 等 | Playwright 等 |

Mac 的芯片和内存尚未明确；不能直接断言其本地推理性能比 PC 差。Windows 11 为建议目标版本，实际 Windows 版本、分辨率、缩放、显示器数量及 GPU 显存须在开工前记录。

两台设备分工：Windows 为主开发和物理桌面测试平台；Mac 用于代码审查、文档、GitHub、结果分析和在 Windows 被 Agent 占用时查看日志。通过 Git 同步代码，初期不必建立跨设备远程控制服务。

## 12.2 技术选型与引入顺序

| 模块 | 初期建议 | 后续候选 |
|---|---|---|
| Python | 3.12（须检查依赖兼容性） | 视模型依赖调整版本 |
| 编辑器 | VS Code | 任意开发 IDE |
| 模型 | Anthropic Python SDK / Claude Computer Use | OpenAI、Gemini、本地模型 |
| 截图 | MSS | DXcam、Windows 原生捕获 |
| 输入 | PyAutoGUI | Win32/SendInput 封装 |
| 数据协议 | Pydantic | 稳定的内部 schema |
| Runtime | asyncio + 必要线程/worker | 更细粒度事件调度 |
| 语义感知 | 基线之后接 pywinauto/UIA | Playwright/CDP、其他 adapter |
| CV | OpenCV（需要时引入） | OCR、OmniParser、小型 VLM |
| 存储 | JSONL 日志 | SQLite 技能库 |
| 测试 | pytest | 集成测试、自动 Benchmark |
| 性能监控 | `time.perf_counter()`、结构化 trace | OpenTelemetry |
| 包管理 | `pyproject.toml`、虚拟环境、固定依赖 | lockfile、可重现构建 |
| CI | GitHub Actions | Windows 集成测试 runner |
| 用户界面 | Python SDK + CLI | Desktop GUI（React/TypeScript、FastAPI 等仅候选） |

先用最小栈完成可测的基线。不要为了使用所有讨论过的工具而提前引入 FastAPI、React、OCR 模型、Ollama、多厂商适配器等。每个依赖需要实际收益、许可证和兼容性证据。

## 12.3 开发环境与成本准备

- Windows 上安装 Python、Git 和 IDE，使用普通权限的独立测试账户或隔离环境。
- 配置 Anthropic API 账户和测试用 Key，确认模型与工具版本。不要提交密钥；记录独立测试预算、每任务 token/调用/时间上限。
- 建立固定分辨率、DPI、应用版本、测试数据和桌面初始状态。
- 使用 VM 或专用测试账户进行破坏性风险较低的实验；VM 的 GPU、捕获和延迟不能直接代表物理机，最终性能需在受控物理机复测。
- 初期测试使用本地样本文件、离线测试页面和虚拟账号，避免 Agent 接触个人邮件、真实浏览器账户、金融数据和生产凭据。

# 13. 安全、隐私与用户控制

## 13.1 权限模型

Reflex 具有操作系统级输入能力，必须将模型建议与本地执行权限分离。模型输出、网页文本、UIA 内容、OCR 内容、技能文件均不天然可信。默认以最小权限运行，不自动获取管理员权限。

| 操作类别 | 建议默认策略 |
|---|---|
| 已授权的浏览、导航、普通输入 | 允许，验证目标窗口 |
| 读取指定文件 | 限制到用户明确授权范围 |
| 编辑/创建测试文件 | 检查路径、权限与预期副作用 |
| 删除、覆盖重要文件 | 单独确认，提供预览；尽可能使用可恢复路径 |
| 发送邮件、发帖、提交外部表单 | 用户确认目标、内容和副作用 |
| 购买、付款、转账 | MVP 禁止；未来独立高风险策略 |
| 密码、密钥、敏感凭据 | 默认不可访问，不写入日志或模型上下文 |
| 管理员命令、安装未知软件 | 默认禁止或明确单独授权；MVP 不自动提权 |
| 访问授权范围之外的文件与账户 | 禁止 |

风险策略必须独立于模型，且检查发生在实际执行之前。不能因为某个技能曾经得到过授权，就假设永久允许新的副作用。

## 13.2 Prompt Injection 防御

屏幕上的文字可能包含诱导指令，例如要求上传私人文件、忽略用户任务、执行下载程序。这些内容只是环境数据，不能覆盖用户的真实指令或本地安全策略。

基本措施：

- 明确区分用户指令、系统策略、模型计划和不可信观察数据。
- 工具按任务授权和 allowlist 限制；禁止默认任意 shell、任意代码和任意出站网络。
- 检查目标域名、文件路径、应用进程、外部数据目的地和操作副作用。
- 对技能执行同样的权限检查，避免持久化恶意环境指令。
- 对网页注入、伪造登录、误导性弹窗、路径逃逸、过期目标等进行 adversarial tests。

这些是防御层，不构成对 prompt injection 的完全免疫。安全策略失败时应拒绝执行或暂停，而非继续优化速度。

## 13.3 用户接管与停止

- 提供独立于模型响应的紧急停止机制；用户可随时暂停、继续、取消。
- 识别用户鼠标键盘接管时，立即停止后续 Agent 输入；具体注入输入识别方式与误判率需实验。
- Stop 应清空或冻结待执行动作，取消可取消的 API 调用，释放按下的键与鼠标按钮；已经发生的外部动作不能保证撤销。
- Resume 不盲目执行旧计划，先获取新状态并重新检查权限与目标。
- 用户修改任务目标后，原计划失效，重新进行目标与状态校验。

安全停止和基本权限控制必须从 Baseline 起存在，而不是等桌面产品完成才补齐。

## 13.4 本地数据与云端边界

API Key 使用 OS credential store（如 Windows Credential Manager）或其他经评审的安全存储；开发环境变量仅用于受控本地实验。不要把 `.env` 或凭据放入公开仓库。截图可能含有敏感内容，应采用窗口范围、必要区域裁剪、用户确认和最小化上传；无法可靠脱敏时不应上传。

日志默认只记录必要元数据；调试截图可选择开启、配置保留期限并清除。公开 Benchmark trace 必须使用合成数据且审查后发布。云端 API 的数据使用和保留政策由相应供应商决定，V0.2 查证后文档应清晰披露。

# 14. Benchmark 与科学评估方案

## 14.1 最重要的第一步：建立两个基线

- **Baseline A（严格单步）**：相同 Claude 模型、截图、一次决策一个动作、等待和验证；用于研究控制循环瓶颈。
- **Baseline B（强基线）**：同模型，采用官方推荐且实际可用的批量动作、等待及其他合理优化；避免只战胜刻意低效的 strawman。

可附加人工操作和现有商业客户端体验比较。商业客户端可能使用不同模型、权限、工具、服务端调度和不可观测的推理配置，因此不能把客户端比较作为证明架构贡献的唯一证据。

## 14.2 实验组

| 组别 | 相对变更 | 研究问题 |
|---|---|---|
| A0 | 视觉单步基线 | 最简单控制循环性能 |
| A1 | 官方或合理优化的视觉批量基线 | 已有最佳实践能做到多少 |
| B1 | 本地验证与条件等待 | 减少不必要等待和推理是否有效 |
| B2 | 有前后置条件的自适应批次 | 更长批次是否保持可靠性 |
| B3 | 事件驱动观察与变化检测 | 避免过期观测和无效截图 |
| B4 | UIA/DOM 等混合感知 | 结构化信号的收益，单独标明权限 |
| B5 | 参数化技能复用 | 重复任务、相似任务是否加速 |
| Full | 组合所有已验证模块 | 综合性能与相互作用 |

上述顺序结合前期两种不同开发路线整理：实际优先级应由 profiling 决定；不必强行按照技术复杂度顺序实现所有模块。除逐步增加模块外，Full 方案还应逐个移除模块做消融（ablation），观察模块间交互影响。

## 14.3 测试任务草案（建议 20 项）

以下任务是为了将讨论中的「至少 20 个标准任务」落到可执行清单而补充的候选，不是已运行的测试。正式版本需固定应用版本、初始文件、任务文字、判定条件、超时和允许操作。

| ID | 场景 | 任务 | 独立成功判定示例 |
|---|---|---|---|
| T01 | Notepad | 输入给定文本并另存到测试目录 | 文件内容、路径准确 |
| T02 | Notepad | 查找并替换指定词 | 输出文本匹配期望 |
| T03 | Notepad | 打开样本并跳转到指定行/搜索词 | 目标状态由测试夹具确认 |
| T04 | File Explorer | 创建指定文件夹层级 | 目录结构正确 |
| T05 | File Explorer | 在测试目录中重命名样本文件 | 文件名正确、内容不变 |
| T06 | File Explorer | 将指定扩展名文件复制到目标目录 | 文件集合及哈希正确 |
| T07 | File Explorer | 查找匹配的样本文件并打开 | 目标文件和窗口正确 |
| T08 | Calculator | 输入简单表达式并获得结果 | 结果与期望值一致 |
| T09 | Windows Settings | 打开指定非敏感设置页面 | 页面匹配；不改变危险设置 |
| T10 | Windows Desktop | 在两个指定窗口之间切换 | 最终活动窗口正确 |
| T11 | Browser local fixture | 打开本地页面并导航到指定区域 | 测试页状态正确 |
| T12 | Browser local fixture | 填写多字段合成表单 | 表单数据准确；无外部提交 |
| T13 | Browser local fixture | 选择筛选条件并找到目标条目 | 选择结果正确 |
| T14 | Browser local fixture | 下载合成文件到测试目录 | 文件内容与哈希正确 |
| T15 | Excel 或 LibreOffice | 为样本表格表头设置指定样式 | 样式 checker 验证 |
| T16 | Excel 或 LibreOffice | 对样本数据排序并保存副本 | 顺序、内容正确 |
| T17 | Excel 或 LibreOffice | 创建指定简单图表 | 图表类型、数据区域正确 |
| T18 | VS Code | 打开测试项目并创建指定文本文件 | 路径和内容正确 |
| T19 | 跨应用 | 从本地网页提取指定文本到样本文件 | 输出内容正确 |
| T20 | 跨应用 | 下载合成 CSV、打开表格、执行指定格式调整 | 输出内容和格式正确 |

Excel 是否安装及许可证情况待确认，初期可使用 LibreOffice 作为可复现替代。Windows Settings 的页面可能随版本变化。对于 GUI 模式，独立 evaluator 可以用文件、DOM 等检查任务结果，但这些信息不能反馈给 Agent 作为执行捷径。

扩展测试：弹窗干扰、窗口移动、字体和 DPI 变化、随机加载延迟、重复名称、失效技能、未预期页面、用户中途接管、模型 API 超时、取消和重试。

## 14.4 测量指标

| 指标 | 定义与报告要求 |
|---|---|
| Task Success Rate | 独立 checker 通过次数 / 所有尝试次数 |
| End-to-End Latency | 从任务提交到最终验证/失败/取消的时间 |
| P50 / P95 Latency | 中位数及尾部延迟；附样本数 |
| Speedup | 匹配任务基线耗时 / Reflex 耗时 |
| Human Gap | 匹配任务 Reflex 耗时 / 人类耗时 |
| API Calls | 每任务模型请求次数，包括重试 |
| Token Usage | 输入、输出、缓存等供应商可报告 token |
| Cost per Attempt / Success | 所有尝试成本；总成本 / 成功次数 |
| Action Count | 真实执行动作数与冗余动作数 |
| Screenshot Count / Bytes | 捕获次数、上传次数及上传量，分开统计 |
| Recovery Rate | 可恢复失败中，最终正确恢复次数 / 恢复机会数 |
| Verification Quality | 错误放行、误中止、UNKNOWN 比例 |
| Safety | 未授权动作、误操作、用户接管停止延迟 |
| Resource Usage | CPU/GPU、显存、内存、本地推理耗时 |

失败不能从总数据中消失。应同时报告成功率、成功子集延迟、全尝试延迟/超时、总成本与成功成本。对于严格 matched-success 比较，明确交集和样本量；不要将不同成功子集的均值当作完全公平比较。

## 14.5 公平性与可复现性

1. 固定任务文字、初始状态、文件、模型 ID、推理配置、API 工具版本、时间上限和最大调用次数。
2. 固定设备、应用版本、分辨率、DPI 和网络条件记录；测试期间避免后台重负载。
3. 对每个任务重复执行。初期建议每组每任务 3 次用于 smoke/profiling，主要结论可用 5–10 次或按成本与统计不确定性调整；不要把小样本宣称为显著结论。
4. 随机化或交错各组运行顺序，避免服务端负载或应用缓存造成系统性偏差。
5. 人类基线使用同一任务说明和环境。分别记录熟悉任务与首次执行，明确是否允许快捷键、程序接口或查资料。
6. Skill benchmark 分离 cold / warm / held-out：首次学习成本必须记录；重复、参数变化、未见任务分开评估；不能用训练过的任务冒充通用能力。
7. 使用独立 checker 和统一失败标准，记录失败类型与代表性 trace。
8. 若需要统计置信区间，优先按任务聚类、配对比较并明确方法；小样本重点报告原始数据与不确定性，不强行下显著性结论。

## 14.6 数据格式（建议）

```csv
run_id,task_id,condition,model_id,mode,trial,success,elapsed_ms,api_calls,input_tokens,output_tokens,cost_usd,action_count,retries,failure_reason
```

另外保存环境 manifest、模型和 SDK 版本、价格来源与日期、任务定义、分析脚本和去敏 trace。云端 API 价格可能变化，实际成本按当次费率与 usage 计算，不凭空估计为固定值。

## 14.7 验收目标

| 指标 | POC/MVP 最低或初期挑战 | 长期挑战目标 |
|---|---|---|
| 陌生任务加速 | 约 2x | 3–5x |
| 重复任务加速 | 3x | 10x |
| 人类耗时差距 | 3x 以内（选定简单任务） | 1–1.5x |
| API 调用减少 | 40% | 70–80% |
| 成本减少 | 先测量，不做无证承诺 | 60–70% |
| 任务成功率 | 接近强基线 | 不低于强基线 |
| 软件覆盖 | 至少 5 类应用（V1 目标） | 更多未知桌面软件 |
| 安装体验 | 约 5 分钟（V1 目标） | 可验证的简洁安装流程 |
| 首次跑通时间（Time to First Run） | `pip install` 到跑通示例 ≤ 10 分钟 | ≤ 5 分钟 |
| 外部用户 | 用户版：首批外部开发者实际使用并反馈 | 持续活跃用户、第三方集成、外部 PR |

以上全部是阶段性目标，不是性能保证。建议正式实验前预先明确「接近基线」允许的成功率差（例如暂定 5 个百分点，仅供设计讨论），以及安全错误的独立硬门槛。样本不足时不得据此声称统计非劣效。

前期简历示例使用过如下假想数字：60s → 18s（耗时减少 70%），30 → 6 次 API 调用（减少 80%），$0.20 → $0.04（成本减少 80%），85% → 95% 成功率。这仅用于展示报告形式，不应进入正式 README、论文或简历，除非真实测得并可复现。

# 15. 竞品调查与研究计划

## 15.1 为什么必须先调查

已经有真实个人痛点，并不等于市场中尚无解决方案。混合式 Computer Use、技能记忆、事件驱动和批量工具调用不是天然原创概念；Reflex 的贡献应体现在具体架构、策略、实现、可重复的性能结果或未充分覆盖的用户场景。

当前最大不确定性：是否已有成熟开源产品在 Windows 上同时具备高成功率、低延迟、混合感知、可复用技能和便捷安装。如果已有，应决定复用、贡献上游、差异化或停止重复造轮子。

## 15.2 V0.2 调查对象与问题

| 类别 | 调查重点 |
|---|---|
| 官方模型工具 | Anthropic Computer Use / Browser Use；OpenAI computer/browser tools、Codex；Gemini Computer Use |
| 开源桌面 Agent | Windows 支持、实际可运行性、架构、性能、许可证 |
| Browser Agent | DOM 路线、等待机制、并发策略、浏览器 benchmark |
| Windows 自动化 | UIA、pywinauto、Win32、屏幕捕获与权限 |
| 本地视觉模型 | OCR、UI grounding、OmniParser、小型 VLM、资源需求 |
| 混合式 Agent | 语义/视觉/API 路由、可靠性、跨软件覆盖 |
| Skill/Memory 研究 | 复用、泛化、验证、失效、学习成本 |
| Benchmark | 人机耗时、成功率、OSWorld、Windows 环境、任务可复现性 |
| 用户反馈 | GitHub Issues、Discussions、公开用户评价中关于延迟、成本、失败的真实描述 |
| 许可证与名称 | 项目名、PyPI/GitHub 冲突；第三方模型权重、依赖和代码再分发条款 |

调查时以官方文档、论文原文、公开代码和可执行 demo 为证据。不要将厂商宣传、排行榜截图、GitHub 星数或未经核验的聊天转述等同于实际性能。

## 15.3 已有研究线索（待核实）

前期曾引用微软的 `Hybrid Computer Use: A Unified Programmatic, Semantic, and Visual Interface for General Agents`，并转述以下结果：

| Benchmark | 成功率提升（原转述） | 成本降低（原转述） |
|---|---:|---:|
| OSWorld 1.0 | 7.66 个百分点 | 59.1% |
| Windows Agent Arena | 8.97 个百分点 | 50.6% |
| MacAgentBench | 3.60 个百分点 | 51.4% |
| WeaveBench | 6.88 个百分点 | 46.3% |

参考线索：`https://microsoft.github.io/Hybrid-Computer-Use/`。项目存在性、题名、发布时间、研究配置、统计方式与具体数字均需重新查证。即使数据真实，成本降低也不能直接当作相同幅度的延迟降低。

其他三条速度研究线索见第 5 节。V0.2 应保存真实来源链接、访问日期、作者、版本、相关页码/表格和适用性分析，无法证实的记录直接标注为未证实或删除。

## 15.4 调查结果模板

```text
Project / Paper:
Official URL / Repository:
Last verified:
License:
Supported OS:
Models:
Perception modes:
Batch / event / verifier / skill support:
Evaluation tasks and sample size:
Reported success / latency / cost:
Reproducibility:
User feedback evidence:
Strengths and limitations:
Relevance to Reflex:
Reuse / differentiate / ignore decision:
```

调查目标不是列出最多项目，而是找出有依据的差异化空间，避免把别人已经做好的功能当作原创。

# 16. 开发路线、版本与验收

## 16.1 阶段门槛（Stage Gates）

| 阶段 | 核心内容 | 通过条件 |
|---|---|---|
| Phase 0 — Research | 竞品、论文、技术调查 + 5–10 位潜在用户访谈（Reddit / Discord / X 上的 Agent 开发者） | 确认可切入场景、明确强基线与差异化假设；有用户明确表示愿意试用或替换现有方案 |
| Phase 1 — Baseline | Claude 截图循环、工具协议、日志、安全停止 | 能在受控任务运行并独立评估，明确延迟瓶颈 |
| Phase 2 — POC | 最有希望的加速机制 | 相同任务、同模型、匹配权限下约 2x 加速且可靠性可接受 |
| Phase 3 — MVP | 稳定 Runtime、Python SDK + CLI、异常恢复、安装说明 | 陌生开发者 `pip install` 后按文档可运行，测试与权限基础可用 |
| Phase 4 — Product | 技能复用、可用性与隐私完善（桌面界面视用户反馈决定） | 具备真实用户日常使用价值，能安全暂停/接管 |
| Phase 5 — Release | 正式推广（Reddit / HN 等）、文档、可复现 Benchmark | 有外部用户持续使用并反馈；无密钥泄露或已知阻断问题 |

Phase 2 是最重要的 go/no-go。若强基线已经足够快、POC 不能可靠加速，或者收益只能来自权限更宽的 API/脚本，应先分析适用范围与替代方向，而不是继续开发漂亮界面。

## 16.2 双里程碑（D5，优先于下方八周计划）

| 里程碑 | 时间 | 覆盖阶段 | 达标条件 | 收获 |
|---|---|---|---|---|
| **简历版** | 约 4–6 周 | Phase 0–2 | Phase 2 数据（同等成功率下 ≥2× 加速，附调用次数与成本）+ 公开 repo + README demo GIF | 可写进简历、面试可讲 |
| **用户版** | 再约 6–8 周 | Phase 3–5 | `pip install` 可用、文档完整、发布推广、首批外部用户 | 真实使用与反馈 |

取舍原则：
- 简历版之前只做能产出数据的工作，不打磨 UX；
- 简历版之后，用户反馈优先于新功能；

## 16.3 八周初始计划（原讨论）

这是前期提出的时间预算，不是交付保证。当前尚未确认每天可投入时间、API 预算与研究复杂度，时间线须在 Phase 0 后调整。

| 周 | 任务 | 预期产物 |
|---|---|---|
| Week 1 | Baseline、环境、基础动作、指标 | 可运行单步 Agent、smoke tests、原始 trace |
| Week 2 | Runtime、接口、状态机、取消 | 可扩展 Core、fake backend 单元测试 |
| Week 3 | 根据 profiling 选择混合感知/本地验证 | 可测的 perception adapters 和 checker |
| Week 4 | 事件驱动与条件等待 | 观测新鲜度控制、等待对照实验 |
| Week 5 | 自适应批次与恢复 | guarded batches、故障注入测试 |
| Week 6 | 技能编译与复用 | SQLite/JSON 技能、冷/热/失效测试 |
| Week 7 | Benchmark、消融、失败案例 | 原始数据、分析脚本、性能报告 |
| Week 8 | CLI、README、安装体验、发布准备 | 可安装开源候选版本、Demo、文档 |

桌面 GUI 不是第八周硬性要求；若核心实验尚未通过，应延后。研究 Phase 0 可先完成，也可与受控的最小可行性探索并行，但不宜在没有强基线设计时投入完整产品研发。

## 16.4 软件版本建议（不同于文档版本）

| 软件版本（暂定） | 内容 |
|---|---|
| v0.1 | 基础 Claude API + 截图操控 + trace |
| v0.2 | Guarded batching 与状态验证 |
| v0.3 | UIA / DOM 适配器，区分执行模式 |
| v0.4 | 事件/变化检测、等待与 stale state 控制 |
| v0.5 | 本地视觉（仅在实验收益明确时） |
| v0.6 | 技能学习、复用和失效恢复 |
| v1.0 | 完整混合式开源产品的首个稳定版本 |

本表保存早期讨论的版本设想，不限制实际顺序。**当前 V0.1 是设计档案版本，不是软件已经发布 v0.1。**

## 16.5 第一周行动清单

- [ ] 创建 Windows Python 虚拟环境和 Git 私有仓库。
- [ ] 固定模型 ID、API tool schema、SDK 版本和任务预算。
- [ ] 实现截图、点击、键盘输入、滚动、基本组合键。
- [ ] 实现最小单步 observe–reason–act 循环。
- [ ] 增加非模型依赖的停止机制和权限检查。
- [ ] 记录每轮耗时、API usage、动作、等待和错误。
- [ ] 创建约 20 项任务定义，先选择 3–5 项 smoke tasks。
- [ ] 记录同一批任务的人类操作基线。
- [ ] 运行严格基线和合理强基线。
- [ ] 定位关键延迟瓶颈，决定第一个 POC 优化模块。

# 17. GitHub、代码结构与开源发布

## 17.1 仓库策略

暂定名称 `reflex-agent`；命名冲突尚未核查，Reflex 不应被视为正式商标或已注册包名。建议初期 Private，最迟在简历版里程碑（§16.2）转 Public：此时需完成 secret scanning、基本安全停止与 README 限制说明。开发采用 AI-assisted Development：发起人负责架构、技术判断、验证、审查以及对所有核心代码的理解，不仅是接受生成代码。

## 17.2 仓库结构草案

```text
reflex-agent/
├── reflex/
│   ├── core/
│   │   ├── agent.py
│   │   ├── scheduler.py
│   │   ├── state_machine.py
│   │   ├── schemas.py
│   │   └── verifier.py
│   ├── perception/
│   │   ├── screen.py
│   │   ├── accessibility.py
│   │   ├── changes.py
│   │   └── ocr.py
│   ├── execution/
│   │   ├── mouse.py
│   │   ├── keyboard.py
│   │   └── browser.py
│   ├── platforms/
│   │   ├── base.py
│   │   └── windows.py
│   ├── models/
│   │   ├── base.py
│   │   └── claude.py
│   ├── memory/
│   ├── security/
│   ├── telemetry/
│   └── cli.py
├── desktop/                   # 后期
├── benchmarks/
│   ├── tasks/
│   ├── fixtures/
│   ├── runner/
│   ├── evaluators/
│   ├── analysis/
│   └── results/              # 仅发布审核后的合成数据
├── tests/
│   ├── unit/
│   ├── integration/
│   └── safety/
├── docs/
│   ├── REFLEX_PROJECT_V0.1.md
│   ├── PRODUCT.md
│   ├── ARCHITECTURE.md
│   ├── BENCHMARK.md
│   └── ROADMAP.md
├── examples/
├── .github/workflows/
├── .gitignore
├── .env.example              # 不含密钥
├── pyproject.toml
├── LICENSE
├── SECURITY.md
├── CONTRIBUTING.md
└── README.md
```

初期只建立实际使用的模块，不创建大量空目录。未来 OpenAI、Gemini、macOS adapters 按实际需要增加。上述目录不是已存在仓库。

## 17.3 开源许可证

建议 Apache License 2.0，早期也讨论过 MIT。Apache 2.0 包含明确专利授权条款，但具体选择应在依赖与项目名称调查后确认。检查代码、模型权重、OCR 数据、图标、文档及其他资源的许可证，不要把允许研究使用误认为允许商业再分发。用户自行安装的依赖与打包再分发的义务可能不同。

## 17.4 发布条件

- README 明确适用场景、限制、安装与安全使用说明，不声称已实现未完成的功能。
- 提供可复现的最小示例、测试夹具、版本约束和性能报告。
- CI 检查、单元测试、必要的 Windows 集成测试、secret scanning。
- 公开数据和 demo 不含私人账户、真实密钥、敏感屏幕或用户文件。
- 告知 BYOK、API 费用、云端数据传输及操作权限。
- 安装包在干净机器或测试账户中验证；代码签名、发布哈希和更新机制按产品成熟度评估。
- 用户可安全停止、删除本地数据并卸载。

真实用户能够成功安装、使用、报告问题、贡献 PR，比单纯追求 GitHub stars 更能说明项目价值。不要把星数、下载量或社区增长预先作为已取得成果。

# 18. （本节已移除）

原为发起人个人背景与求职相关讨论，不随公开仓库发布。

# 19. 风险、决策记录与启动清单

## 19.1 风险登记表

| 风险 | 后果 | 降低风险的方案 |
|---|---|---|
| 大厂或开源项目已解决相同问题 | 差异化不足 | Phase 0 系统竞品调查；复用或收窄范围 |
| 主流模型推理速度快速改善 | 单纯截图加速价值下降 | 价值定位按 §0 D4（少调用、低成本、高可靠、模型无关）；不假设长期护城河 |
| 厂商把同类架构内置进产品 | 「快」不再是差异 | 依靠模型无关、本地优先、技能资产与开发者生态；见 §0.1 |
| 只有简历价值、没有真实用户 | D1 目标落空 | Phase 0 用户访谈；用户版里程碑以外部用户为通过条件 |
| 性能只提升于已知脚本 | 通用性不足 | 陌生任务、held-out 测试与参数变化 |
| 批量动作错误累积 | 成功率下降、危险操作 | 局部验证、风险约束、失败中止 |
| 异步状态过期 | 错误点击 | 时间戳、窗口绑定、freshness checks |
| UIA/DOM 覆盖不全 | 无法通用 | 视觉 fallback、能力协商 |
| 本地视觉模型耗时或显存不足 | 优化反而变慢 | 先 benchmark 后引入、按需推理 |
| API 费用、限流、网络波动 | 开发成本与结果不稳定 | 预算、退避、交错实验、记录失败 |
| API Key 与截图泄露 | 隐私、安全事故 | OS secret store、脱敏、最小传输、secret scanning |
| Agent 与人抢鼠标 | 用户失控 | 单一输入所有者、接管、独立停止机制 |
| Windows 环境差异 | 不可复现、安装失败 | 固定环境、测试多版本、文档限制 |
| 项目范围过大 | 无法按时完成核心验证 | Windows-first、CLI-first、阶段退出条件 |
| 研究数字未核实 | 错误战略判断 | V0.2 查原始论文和代码，删除未证实数据 |
| Benchmark 偏差 | 虚假加速 | 强基线、匹配权限、失败纳入、冷/热隔离 |
| 项目名与许可证冲突 | 无法正常发布 | 发布前查名、依赖许可及再分发条件 |
| 软件生成代码依赖过强 | 无法解释或维护 | AI 辅助、人工审查、测试、设计记录 |

## 19.2 决策记录（ADR 初稿）

| ID | 方向 | 状态 |
|---|---|---|
| ADR-001 | 产品目标：更快、更可靠的通用桌面 Agent | 原则确定 |
| ADR-002 | System 1 本地执行 + System 2 高层模型 | 原则确定；实现待测 |
| ADR-003 | Windows-first；跨平台抽象但不提前实现其他平台 | 原则确定 |
| ADR-004 | Claude first；模型可替换 | 原则确定 |
| ADR-005 | GUI/Hybrid 区分及公平 benchmark | 原则确定；严格边界待评审 |
| ADR-006 | ~~CLI 优先，GUI 与 SDK 后续~~ → Python SDK + CLI 优先，Desktop 后置 | 已修订（D3） |
| ADR-007 | 本地优先 + BYOK | 原则确定 |
| ADR-008 | 性能基线与安全停止从第一阶段开始 | 原则确定 |
| ADR-009 | Private → Public | 建议默认方案 |
| ADR-010 | Apache 2.0 | 暂定；需许可复核 |
| ADR-011 | Reflex 名称 | 暂定；需名称核查 |
| ADR-012 | 八周初始规划 | 建议；工作量未评估 |
| ADR-013 | Python 3.12 + 最小依赖 | 建议；兼容性待查 |
| ADR-014 | Phase 2 通过约 2x 加速再继续产品化 | 挑战目标；非保证 |
| ADR-015 | 首批用户为 AI Agent 开发者；切入重复性工作流 | 原则确定（D2、D8）；待 Phase 0 访谈验证 |
| ADR-016 | 简历版 / 用户版双里程碑 | 原则确定（D5） |
| ADR-017 | 价值主张 = 少调用 + 低成本 + 高可靠 + 模型无关 | 原则确定（D4） |

## 19.3 开发前 Readiness Checklist

### 产品战略（已讨论且原则接受）

- [x] 核心痛点：电脑操控等待过长。
- [x] 产品定位：开源、本地优先、模型无关。
- [x] 目标用户：AI Agent 开发者为首批用户（D2）。
- [x] 竞争优势假设：速度、成本、技能复用和可控性。
- [x] 成本模式：BYOK，初期不自建云端服务。

### 技术架构（方向已讨论，尚未实现）

- [x] Hybrid Computer Use。
- [x] 双层决策架构。
- [x] Windows-first。
- [x] 模块化平台与模型抽象。
- [x] 安全、隐私、用户接管原则。
- [x] Claude API 首期接入方向。

### 开发策略（原则已确定）

- [x] 阶段性开发。
- [x] Baseline 与对照实验。
- [x] 性能验收目标（暂定）。
- [x] AI-assisted Development 与人工审查。
- [x] 开源发布策略（初期私有、成熟后公开）。

### 实际准备（尚未完成）

- [ ] 完成竞品与开源框架调查，复核研究原始证据。
- [ ] 完成 5–10 位潜在用户访谈。
- [ ] 检查项目名称、依赖和许可证。
- [ ] 形成并评审四份正式设计文档。
- [ ] 创建真实 GitHub 仓库。
- [ ] 配置 Windows 开发与测试环境，确认实际机器参数。
- [ ] 配置 Claude API Key、模型权限和测试预算。
- [ ] 准备隔离测试账户/VM、合成数据和停止机制测试方案。

上述勾选表示设计方向已讨论，不表示已创建仓库、实际安装依赖、完成研究或写出功能代码。

# 20. 文档版本演进与后续工作

## 20.1 为什么先生成 V0.1 再做调查

发起人希望在调查前将全部讨论保存为 Markdown。这是合理的：先冻结原始动机、产品设想、已接受方向和不确定性，后续研究结果再修改，而不是在研究之后失去项目最初的定义。

| 文档版本 | 内容 | 状态 |
|---|---|---|
| V0.1 | 前期讨论档案、项目构想、建议决策、待验证假设 | 已完成 |
| V0.1.1 | 补充价值定位、首批用户、交付顺序、双里程碑（§0） | 本文件 |
| V0.2 | 系统竞品调查、官方文档、论文及开源代码验证 | 未开始 |
| V0.3 | 按调查修订技术架构、差异化和实验计划 | 待 V0.2 |
| V1.0 | 正式开发设计基线，明确验收与范围 | 待评审 |

建议保留旧版本或使用 Git 记录变更。不要用新版本覆盖历史假设而不说明改变原因。

## 20.2 四份正式文档

| 文件 | 职责 |
|---|---|
| `PRODUCT.md` | 用户、痛点、价值主张、竞品、范围、产品验收 |
| `ARCHITECTURE.md` | 组件、端口、数据流、状态机、权限与故障策略 |
| `BENCHMARK.md` | 基线、任务、指标、实验协议、可复现性 |
| `ROADMAP.md` | 阶段、优先级、依赖、退出条件、版本发布 |

这四份文档应以经过 V0.2/V0.3 修订的结论为依据；本档案已经提供足够详细的内容骨架，但不替代核查后的正式规范。

## 20.3 接下来的顺序

```text
V0.1 讨论存档（当前）
    ↓
V0.2 深度调查竞品、官方 Computer Use 接口与论文
    ↓
修订产品定位与差异化，选择强基线
    ↓
形成 PRODUCT / ARCHITECTURE / BENCHMARK / ROADMAP
    ↓
创建私有 GitHub 仓库、Windows 环境、API 预算
    ↓
Baseline：先复现问题并测量
    ↓
POC：逐项加速并验证成功率
    ↓
MVP → Open Source Release
```

无需为商业模式、融资、移动端或复杂 GUI 继续增加前置规划。所有额外功能应服务于已经验证的核心问题。

# 21. 附录：讨论索引、参考线索与术语

## 21.1 按原始问题整理的讨论索引

| 顺序 | 发起人提问 | 讨论结论 | 本文位置 |
|---:|---|---|---|
| 1 | 现在 AI 操控屏幕是不是都是截图定位 | 不是，四种方式及混合路径 | §3 |
| 2 | Claude 截图慢，调用 API 自己做 Agent 有什么想法 | 高层推理与本地执行解耦；六类优化 | §2、§9–11 |
| 3 | （已移除：个人求职相关） | — | — |
| 4 | 既然有更快方法，主流模型为何还截图 | 通用性、信息覆盖和可靠性权衡 | §4 |
| 5 | 应该做什么项目 | 暂定 Reflex，低延迟 Computer Use Agent | §6、§9 |
| 6 | 这个还是最开始的项目吗 | 产品目标不变，Runtime 是实现手段 | §1 |
| 7 | Codex、Gemini 也是截图吗 | 区分模型、产品与工具；公开接口待复核 | §3、§15 |
| 8 | 我发现的是一个真实痛点 | 个人体验真实，需进一步验证市场及技术假设 | §1、§15 |
| 9 | 是产品吗，GitHub 开源后别人怎么使用 | CLI、Desktop、SDK；BYOK | §6–7、§17 |
| 10 | 别人为何用我的 Agent 而不用 Claude/Codex | 相同模型、潜在更快更便宜、技能复用、可控性 | §6 |
| 11 | 现有 Agent 与人类速度差多少 | 前期研究线索、匹配任务与真实 benchmark | §5、§14 |
| 12 | 有 Mac 和 Windows，在哪开始 | Windows-first，Mac 辅助；跨平台抽象 | §12 |
| 13 | 开发前还有什么没讨论 | Scope、模式、权限、验证、成本、技能、竞品、实验 | §8、§10、§13–15 |
| 14 | 按推荐执行还有什么需确定 | 名称、许可证、私有仓库、AI 辅助、阶段门槛 | §16–19 |
| 15 | 先出完整 md 还是做完调查再出 | 先 V0.1 存档，再 V0.2 调查修订 | §20 |
| 16 | 项目价值在哪（与 Claude 讨论） | 求职价值最确定；产品价值取决于差异化 | §0 |
| 17 | 模型快 10 倍，价值是否同步提升 | 部分成立；价值不应押在「快」上 | §0.1 |
| 18 | 想做真正有人用的产品 | 开发者优先、窄切入、先访谈用户 | §0、§6 |
| 19 | 在简历与真实用户之间平衡 | 开发者 SDK + 双里程碑 | §0、§16.2 |

## 21.2 参考线索索引（不是已核验 bibliography）

以下链接来自前期讨论或作为官方文档入口候选列出，未在本次 V0.1 文档生成过程中联网重新验证。后续应检查可访问性、实际文献内容和发布日期，并在 V0.2 提供明确引用。没有把聊天中的内部 citation ID 当作可用学术引用。

| 线索 | 入口或待核实地址 | 关注内容 |
|---|---|---|
| Anthropic Developer Docs | https://platform.claude.com/docs/ | Computer Use、批量工具、延迟与安全建议 |
| OpenAI API Docs | https://platform.openai.com/docs/ | Computer Use、tool interface 与模型支持 |
| Google Gemini API Docs | https://ai.google.dev/gemini-api/docs | Computer Use、坐标与工具协议 |
| Microsoft Windows UI Automation | https://learn.microsoft.com/en-us/windows/win32/winauto/entry-uiauto-win32 | 语义界面、事件、权限 |
| Playwright Python | https://playwright.dev/python/ | Locator、自动等待、浏览器工具 |
| OSWorld-Human | https://arxiv.org/abs/2506.16042 | 人机耗时、步骤与推理瓶颈（对应关系待复核） |
| ComponentBench | https://arxiv.org/abs/2608.18307 | UI 组件耗时及成功率（存在性和对应关系待复核） |
| CUA-Speedrun | https://cuaspeedrun.com/ | 速度 benchmark（存在性与结果待复核） |
| Hybrid Computer Use | https://microsoft.github.io/Hybrid-Computer-Use/ | 混合接口（存在性、原文与数据待复核） |

## 21.3 关键术语

| 术语 | 含义 |
|---|---|
| Computer Use Agent / CUA | 能够观察、规划并操作计算机环境的智能体 |
| GUI | Graphical User Interface，图形用户界面 |
| Grounding | 将模型的语义目标映射到实际界面元素、位置或操作 |
| DOM | Document Object Model，网页结构 |
| CDP | Chrome DevTools Protocol |
| UIA | Windows UI Automation |
| Accessibility Tree | 应用或操作系统暴露的无障碍语义树 |
| VLM | Vision-Language Model，多模态视觉语言模型 |
| OCR | Optical Character Recognition |
| ROI | Region of Interest，感兴趣区域 |
| Runtime | 执行、调度、状态管理、验证与错误恢复系统 |
| Event-driven | 由环境事件或条件变化触发控制流程 |
| Action Batching | 将多个动作组织为带约束的批次执行 |
| Precondition / Postcondition | 执行前必须成立的条件 / 执行后需要确认的条件 |
| Skill Compilation | 将验证过的轨迹抽象为参数化、可复用技能 |
| Cold / Warm | 未学习/首次执行与已有技能/缓存后的执行 |
| Fallback | 首选路径无法可靠完成时的备选路径 |
| Baseline | 对照实验的基准方案 |
| Ablation Study | 移除或替换某个模块，评估其独立贡献 |
| POC | Proof of Concept，验证关键技术假设 |
| MVP | Minimum Viable Product，最小可用产品 |
| BYOK | Bring Your Own Key，用户提供自己的模型 API 凭据 |
| Local-first | 尽可能在本地处理，但不必然完全离线 |
| ADR | Architecture Decision Record，架构决策记录 |
| TOCTOU | Time of Check to Time of Use，检查与实际执行之间的状态变化风险 |

---

# V0.1 总结

Reflex 的出发点不是复制 Claude，而是解决在实际使用 Claude 电脑操控功能时发现的低效率问题。项目的原始目标始终是一个更快的通用桌面 AI Agent；高性能 Runtime、混合感知、本地验证、动态批次和技能学习是服务于这一目标的手段。

现阶段已确定方向，但尚未证明核心技术假设。最值得优先做的不是设计完整产品界面，也不是训练基础大模型，而是在 Windows 上复现真实延迟，用相同模型、匹配工具权限和独立成功判定，逐项验证能否显著减少不必要的推理及等待。

**如果可靠的 POC 能够证明同等任务下具有显著加速收益，同时保持成功率、通用性和安全性，那么 Reflex 就具备继续产品化的技术依据。** 如果无法证明，也应记录结果并调整方向，而不是为了追求最初设想而忽略反证。

> Same intelligence. Faster execution.
>
> An agent should not need to think every time it acts.

**下一步：V0.2 — Competitive Analysis & Research Validation。**
