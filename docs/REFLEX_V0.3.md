# Reflex V0.3 — 定位与技术方案（当前准绳）

> 日期：2026-11-29 · 状态：方案已选定，待 2 周验证
> 历史：V0.1.1（前期讨论档案）→ V0.2（竞品调查）→ **V0.3（本文件，冲突时以此为准）**

---

## 1. 一句话定位

**Reflex：Windows 桌面上开源、模型无关的「技能编译与带检查重放」层。**
AI 第一次探索完成任务 → 编译成带检查点的技能 → 之后本地重放、零模型调用 → 界面对不上时才交回 AI。

- 价值主张：**第二次起，同一工作流快约 10 倍、成本近零、行为可预测。**
- 核心命题不变：*An agent should not need to think every time it acts.*

## 2. 为什么是这个方向（V0.2 结论）

- 混合感知、批量执行、后台操作已有成熟开源实现（Cua Driver、Microsoft HCU、UFO2），官方 Claude API 原生支持 batch action → **不再自建**。
- 录制重放：浏览器有 Stagehand / Browser Use，Mac 有闭源 Codex Record & Replay，研究有 PreAct / GPA → **Windows 桌面开源、模型无关的方案仍空缺**。
- 不怕模型变快：完全不调用模型永远快于调用。

## 3. 用户与交付

| 项 | 决定 |
|---|---|
| 首批用户 | AI Agent 开发者（需要在产品/工作流中自动化 Windows 重复任务） |
| 交付形式 | Python SDK + MCP server（可插入 Claude Code、Codex 等）→ CLI → Desktop（后置） |
| 模型 | Claude first，接口模型无关 |
| 平台 | Windows 11 |
| 模式 | 开源（Apache 2.0 暂定）+ BYOK |

## 4. 范围：做 / 复用 / 暂缓

| 模块 | 方式 |
|---|---|
| 截图、UIA 感知、鼠标键盘、后台操作 | **复用 Cua Driver**（接口预留 HCU） |
| 批量动作、动作前重定位 | 复用（Claude batch action / 驱动） |
| Agent 循环、模型接入 | 少量自写（官方 SDK） |
| `ComputerBackend` 适配层 | 少量自写，隔离驱动依赖 |
| **技能编译** | ✅ 自己做（核心） |
| **带检查的重放引擎** | ✅ 自己做（核心） |
| **失配回退与技能修复** | ✅ 自己做（核心） |
| **技能存储与匹配**（SQLite） | ✅ 自己做 |
| **副作用动作的安全检查** | ✅ 自己做（亮点，补 PreAct 短板） |
| 权限策略 / 紧急停止 | 部分自写 |
| Benchmark（冷 vs 热） | ✅ 自己做 |
| SDK + MCP server | ✅ 自己做 |
| 事件驱动 Runtime、本地视觉模型、Desktop App | ⏸ 暂缓 |

## 5. 架构

```text
Agent / 开发者代码 / MCP 客户端
        │
   Reflex SDK / MCP server
        │
   ┌────┴──────────────┐
   │ Skill Matcher     │── 命中 ──▶ Replay Engine ──逐步校验──▶ 成功
   └────┬──────────────┘                 │ 失配
        │ 未命中                          ▼
        ▼                          Fallback（只交回该步给 Claude）
   Explore（Claude + 驱动）               │ 修复后
        │ 成功                            ▼
        ▼                          Skill Repair（更新技能）
   Skill Compiler ──验证──▶ Skill Store (SQLite)
        │
   ComputerBackend ──▶ Cua Driver（Windows UIA / 后台输入）
```

## 6. 技能格式（草案）

```json
{
  "skill_id": "move_invoices", "version": 3,
  "app_fingerprint": {"process": "explorer.exe"},
  "params": {"src": "path", "dst": "path", "pattern": "str"},
  "steps": [
    {
      "action": "type",
      "target": {"role": "Edit", "name": "Address"},
      "value": "{dst}",
      "pre":  [{"exists": {"role": "Edit", "name": "Address"}}],
      "post": [{"window_title_contains": "{dst}"}],
      "timeout_ms": 3000,
      "side_effect": "none"
    }
  ],
  "stats": {"runs": 12, "success": 11, "last_verified": "2026-12-05"}
}
```

要点：语义目标（UIA）而非坐标；参数化；每步 pre/post 谓词为受控类型（非任意代码）；`side_effect` 分级决定是否需确认。

## 7. 重放算法

1. 匹配技能 → 检查应用指纹与参数。
2. 每步：校验 `pre` → 执行 → 事件/轮询等待 `post`（毫秒级 UIA 检查，不用截图 + 模型）。
3. `pre` 或 `post` 失败 → 只把当前步与状态交给 Claude → 成功后继续重放剩余步骤，并记录修复。
4. 有副作用步骤（发送、删除、提交）：执行前额外核对目标与参数，必要时请求用户确认。
5. 修复累计达阈值 → 重新编译为新版本，验证通过才替换旧版本。

## 8. Benchmark

| 指标 | 说明 |
|---|---|
| 冷启动 vs 热重放耗时 | 核心卖点，目标热重放 ≥10× |
| 模型调用次数 / 成本 | 热重放目标 ≈0 |
| 成功率 | 热重放不低于冷启动 |
| 回退率与修复成功率 | 界面变化（弹窗、窗口移位、参数变化）下的表现 |
| 安全 | 未授权副作用动作 = 0 |

- 基线：Claude 官方 computer use（含 batch action）+ Cua Driver。
- 任务：5–10 个 Windows 重复任务（文件整理、表单填写、表格格式化等），每个跑 冷 ×3、热 ×5，加扰动测试。

## 9. 里程碑

| 阶段 | 时间 | 产出 |
|---|---|---|
| **验证期** | 2 周 | 最小原型 + 3 个任务冷/热对比数据 + 5 位开发者访谈 → go / no-go |
| **简历版** | +2–4 周 | 回退修复、技能存储、5–10 任务 Benchmark、公开 repo、README demo |
| **用户版** | +6–8 周 | `pip install`、MCP server、文档、发布推广、首批外部用户 |

### 验证期计划
- **第 1 周**：配置环境；装 Cua Driver；跑通 Claude + Cua Driver 循环；选 3 个任务记录冷启动数据。
- **第 2 周**：最小录制 → 编译 → 带检查重放；量化加速；同期访谈。
- **Go 条件**：热重放 ≥5× 且成功率不降；至少 2 位受访者表示愿意试用。

## 10. 风险

| 风险 | 对策 |
|---|---|
| Codex Record & Replay 扩展到 Windows / Anthropic 推同类功能 | 模型无关、MCP 可插拔、开源可审计 |
| Cua Driver 变更或不可用 | `ComputerBackend` 适配层，可切 HCU |
| UIA 覆盖不到的应用 | 视觉回退交给 Claude；暂不自建视觉模型 |
| 技能编译有损、重放脆弱（PreAct 已暴露） | 验证后入库、逐步校验、局部回退 |
| 有副作用动作无法"重跑验证" | `side_effect` 分级 + 执行前核对 + 用户确认 |

## 11. 决策记录

| ID | 决策 | 状态 |
|---|---|---|
| ADR-101 | 定位改为技能编译与带检查重放层 | 已确定 |
| ADR-102 | 底层复用 Cua Driver，接口预留 HCU | 已确定 |
| ADR-103 | 交付：Python SDK + MCP server 优先 | 已确定 |
| ADR-104 | 不自建感知/批量/事件驱动 Runtime | 已确定 |
| ADR-105 | 2 周验证期 go/no-go | 已确定 |
| 沿用 | Windows-first、Claude first、BYOK、Apache 2.0 暂定、名称待核查 | V0.1.1 |
