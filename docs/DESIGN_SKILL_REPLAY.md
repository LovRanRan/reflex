# Reflex — 技能格式 + 重放算法设计（Week 2）

> 状态：🟢 v1（D1–D13），实现前缺口已全部定；口头检查待补 · Owner：Haichuan（决策）· Claude（整理）
> 依据：`docs/REFLEX_V0.3.md` §6–7（草案）；冷启动基线 v2（`progress.md` Experiments）
> 范围：Week 2 最小版（录制 → 编译 → 带检查重放，失败即停）。回退修复、SQLite 存储属简历版，只记接口。

---

## 0. 问题清单（一次一题）

| # | 问题 | 状态 |
|---|---|---|
| Q1 | 一「步」的粒度 | ✅ 一个原始动作 = 一步 |
| Q2 | 目标定位：坐标 → UIA 元素 | ✅ 分级查找，唯一命中 |
| Q3 | 参数化：哪些值变成参数 | ✅ 调用方声明，只替换打字值 |
| Q4 | pre/post 检查的种类 | ✅ 模板 + 串联规则 + 任务判定兜底 |
| Q5 | 等待与超时 | ✅ 固定默认值 + 记录实际等待，简历版改为学习 |
| Q6 | 起始状态 / 应用指纹 | ✅ launch 改写 + 调用方备环境 + 指纹检查 |
| Q7 | 失败时怎么办（Week 2） | ✅ 不重试、不撤销、停下并出报告 |
| Q8 | 副作用分级 | ✅ 3 级 + 手标 + 不可逆步额外检查 + 文件检查 |
| Q9 | 技能存哪、怎么命名 | ✅ 每技能一个 JSON，带版本号，进 git |

## 1. 技能格式

### 1.1 步粒度（Q1）
- 一个原始动作 = 一步（点击 / 打字 / 按键各一步）；T1 约 5–6 步。
- 录制时丢掉不改变界面的动作：截图、失败后的重试（默认，待 Haichuan 确认）。
- 时间成本：每步多一次 UIA 检查。参考 hello 实验（快照 42 元素 / 96 ms），6 步 ≈ 0.6 s，相对冷启动 80–130 s 可忽略；状态已满足的检查立即返回。

### 1.2 目标定位（Q2）
- 录制：每次点击前按坐标取 UIA 元素，存 AutomationId、名字、类型、所在窗口、父元素路径；坐标也存，仅供 debug。
- 重放按级查找，每级必须**唯一命中**才采用（D13 修订：Cua Driver 无 AutomationId，去掉原第 1 级）：
  1. 名字 + 类型 + 所在窗口
  2. 类型 + 父元素路径
- 全部失败或命中多个 → 停（不退回坐标点击，原则 2「绝不盲点」）。
- 升级路径：若实测常认不出，简历版改为多属性打分（方案 B）。

### 1.3 参数化（Q3）
- 调用方在任务定义里声明参数：`params={"path": ..., "text": ...}`。
- 替换范围：打字值 + 目标名字（label，含父路径中的名字）（D14）。
- 编译器在录到的**打字内容**里查找参数值，替换为 `{参数名}`；不调用模型。
- Week 2 限制：点按钮输入的值不参数化（T3 只换保存路径，算式固定）；步数固定（T2 固定 3 个文件）。
- 升级路径：
  - 简历版：点按钮输入改写为键盘输入 → T3 算式可参数化。
  - 简历版后期 / 用户版：`for_each` 循环步骤 → 文件数可变。
  - 用户版：未传参数时可选让 Claude 标注（方案 B）；方案 A 保留为默认零模型路径。

### 1.4 检查（Q4）
- 受控检查类型（不允许任意代码）：`exists` / `gone` / `focused`（暂缓，D13） / `value_contains` / `value_equals`（D15） / `window_title_contains` / `file_exists` / `file_absent`（后两者 D8 加入） / `folder_open`（D17）。
- pre：按动作类型自动生成（点击 → `exists(目标)`；打字 → 编译时在前面插入一次「点击目标」，再打字）。
- D13 修订：Cua Driver 查不到焦点，`focused` 暂不实现；打字是否进对了框由 `value_contains` 兜底。
- 等待实现：用 Cua Driver 自带 `verify_state`（带超时轮询）。
- post 串联规则：第 i 步的 post = 第 i+1 步的 pre（下一步要用的东西出现 = 本步成功）；打字步另加 `value_contains`。
- 结束：全部步骤后跑任务判定（Week 2 复用 `bench.py` 的 checker）。
- 顺带解决基线问题：不再固定等待，等到下一个目标出现才继续。

### 1.5 等待与超时（Q5）
- 轮询：每 100 ms 检查一次 post（单次 UIA 读取约 0.1 s，更快无意义）。
- Week 2 默认超时（Claude 拟定，Haichuan 授权）：
  - 点击 / 打字 / 按键：3 s
  - 本步 post 目标在新窗口（对话框弹出）：5 s——基线显示 Notepad 另存为对话框偏慢
  - 启动应用：10 s
- 每步记录实际等待时间（写入重放日志），作 Experiments / README 数据。
- 升级路径（简历版）：超时 = 历史实际最长 × 3，上下限 [1 s, 15 s]；前几次用宽松 10 s。

### 1.5b 执行通道（D21）
- 有目标元素（click、set_value）→ Cua 后台，不抢鼠标键盘。
- 纯键盘（key、type_text）→ 窗口置前 + 真键盘 / 粘贴。
- launch 后立即把新窗口置前（只换焦点），避免任务中途切焦点打断临时 UI（如改名框）。
- 补充：紧接键盘步骤的点击要**移动键盘焦点** → 前台真点击，坐标取元素**当前**中心（重放时实时读取，非录制坐标）。后台 UIA 点击只「选中」不移焦点（Explorer 焦点留在左侧文件夹树）。

### 1.6 起始状态（Q6）
- 打开应用：编译时把录到的开始菜单/搜索操作改写成一步 `launch <exe>`（稳定、快；与录制过程不完全一致）。
- 起始状态由调用方准备（Week 2 复用 `bench.py` 的 `setup()`）。
- 技能开头检查应用指纹：进程名 + 主窗口存在；不符即停。

### 1.7 存储与命名（Q9）
- Week 2：`skills/<skill_id>.v<版本>.json`，一个技能一个文件，进 git；SQLite 留简历版（做匹配时）。
- 修复后生成新版本，旧版本保留。
- 调用方直接指定 `skill_id`，不做自动匹配。
- 失败报告、截图写入 `runs/`（已 gitignore）。

### 1.8 完整示例：T1（`skills/notepad_save.v1.json`，UIA 字段为示意）

```json
{
  "skill_id": "notepad_save", "version": 1,
  "app_fingerprint": {"process": "notepad.exe"},
  "params": {"text": "str", "path": "path"},
  "confirm": "ask",
  "steps": [
    {"action": "launch", "value": "notepad.exe", "timeout_ms": 10000, "side_effect": "none",
     "post": [{"exists": {"role": "Document", "window": "Notepad"}}]},
    {"action": "type", "target": {"role": "Document", "name": "Text editor", "window": "Notepad"},
     "value": "{text}", "timeout_ms": 3000, "side_effect": "reversible",
     "pre":  [{"exists": "@target"}],
     "post": [{"value_contains": ["@target", "{text}"]}]},
    {"action": "key", "value": "ctrl+s", "timeout_ms": 5000, "side_effect": "none",
     "post": [{"exists": {"role": "Edit", "name": "File name:", "window": "Save as"}}]},
    {"action": "type", "target": {"role": "Edit", "name": "File name:", "window": "Save as"},
     "value": "{path}", "timeout_ms": 3000, "side_effect": "reversible",
     "pre":  [{"exists": "@target"}],
     "post": [{"value_contains": ["@target", "{path}"]}]},
    {"action": "key", "value": "enter", "timeout_ms": 5000, "side_effect": "irreversible",
     "pre":  [{"value_contains": [{"role": "Edit", "name": "File name:"}, "{path}"]}],
     "post": [{"file_exists": "{path}"}, {"gone": {"window": "Save as"}}]}
  ],
  "stats": {"runs": 0, "success": 0, "last_verified": null}
}
```
- `target` 只存查找所需属性；`@target` 指本步目标。录制坐标存于同目录调试文件，不进技能。

## 2. 录制 → 编译

**录制**（改造冷启动循环）
1. 每次点击前：按坐标取 UIA 元素（上溯到可点击祖先），记录 Q2 的属性。
2. 每次打字/按键前：记录当前焦点元素。
3. 写入 `trace.jsonl`（现有 trace 只有动作 + 坐标，无 UIA 信息）。

**编译**
1. 丢弃：`screenshot`、`wait`、失败后的重试。
2. 打开应用的动作（如 `super+r` → `notepad\n`）改写为 `launch <exe>`。
3. 打字值中出现的参数值 → `{参数名}`。
4. 按动作类型生成 pre；按串联规则生成 post；打字步加 `value_contains`。
5. 套默认超时；标注 `side_effect`（Week 2 手标）。
6. 输出 `skills/<id>.v1.json`；重放一次并通过任务判定才算编译成功。

## 3. 重放算法

```text
replay(skill, params, confirm):
  检查 params 齐全；检查 app_fingerprint（launch 步除外）
  for step in skill.steps:
      值代入 {参数}
      target = 分级查找(step.target)          # 唯一命中，否则失败
      等待 pre 成立（≤ timeout，每 100 ms）    # 否则失败
      if step.side_effect == irreversible and confirm == ask:
          询问用户；拒绝 → 停
      执行 step.action（打字走剪贴板，与冷启动一致）
      等待 post 成立（≤ timeout，每 100 ms）   # 否则失败
      记录本步实际等待时间
  跑任务判定 → 成功 / 失败
  失败 → 停在原处，写失败报告到 runs/
```

## 4. 失败与边界

### 4.1 失败处理（Q7，Week 2）
- 超时 = 失败，不额外重试（超时本身已在等待）。
- 不撤销已执行步骤，界面停在失败处；恢复干净环境由调用方重跑 `setup()`。
- 输出失败报告：步号、未通过的检查、目标命中数（0 / 多个）、截图 1 张、当时 UIA 结构。
- 简历版 Fallback 直接以失败报告为输入，只把当前步交给 Claude。
### 4.2 副作用（Q8）
- 3 级：`none`（开菜单、切焦点）/ `reversible`（打字、改名）/ `irreversible`（覆盖保存、删除、发送）。
- Week 2 在技能文件中手动标注；自动识别留简历版。
- `irreversible` 步执行前额外检查目标与参数（如保存前 `value_contains(文件名框, {path})`）。
- 确认开关 `confirm: ask | auto`：面向用户默认 `ask`；bench 用 `auto`（无人值守）。
- 保存 / 移动类最后一步用 `file_exists` / `file_absent` 作 post，任务判定作最终兜底。

- 术语：「回退」= 交回 AI，不是撤销操作（已同步 `progress.md` 原则 2）。

## 5. 缺口 / 待定

**Week 2 实现前要解决**
- [x] 现有冷启动 trace 无 UIA 信息 + 轨迹含错误操作 → 带录制器每任务重跑 3 次（约 $1.1），选最干净一次（步数最少、无重试）编译，Haichuan 再审（D10）。
- [x] 重放执行层 → Cua Driver UIA 直接操作（后台、不抢鼠标）；元素不支持 invoke 时点其**当前**中心点（重放时实时查得，非录制坐标）（D11）。
- [x] 参数替换规则（D12）：整段或子串均替换；多次出现全部替换；互相包含先替换长的；两参数值相同 → 编译报错；声明了但未出现 → 警告并移除该参数。

**冒烟发现（2026-11-30，待定）**
- [x] 打字改为 `set_value` 直接写值（D15）；不支持时退回「先点再粘贴」；文字末尾 `\n` 编译为「写值 + 回车」两步。
- [x] `set_value` 覆盖原值 → 打字步 post 改用 `value_equals`（D15）。
- [ ] 复杂窗口快照 0.3–0.4 s（另存为 96 元素），每步检查成本高于 D1 估计。
- [ ] launch 改写需识别「开始菜单搜索」和「Win+R」两种打开方式。

**Sonnet 录制发现（2026-11-30）**
- [x] 参数出现在目标名字里（T2 `ListItem 'scan_001.pdf'`）→ 目标名字也按 D12 规则替换（D14）。
- [ ] 点中元素过细已实证（`Edit '名称'` 在 ListItem 内、`Text` 在 SplitButton 内）→ 编译时上溯到 ListItem / Button 类祖先；父路径需带名字。
- [x] 界面语言：不改系统语言（D14）。同机稳定；跨语言鲁棒性留简历版（`uiautomation` AutomationId + 扰动测试）。
- [ ] 轨迹全脏（9/9 都有重试/重输）→ Week 2 人工清理；长期需自动清理（如编译后逐步删减、重放验证结果不变）。
- [ ] 计算器接受键盘输入 → T3 算式可参数化（提前于简历版计划）。

**编译发现（2026-11-30）**
- [ ] 冷启动 `_paste` 把 `\n` 粘成字符 → 基线被拖慢（测试框架缺陷），是否修复 + 重跑基线 v3？
- [ ] 动态名字的输入框（Explorer 改名框）无法再定位 → 退回 `type_text`；简历版可用父 ListItem 定位。
- [ ] 运行时值（T3 的 4053）需「读屏取值」步骤，否则算式不能参数化。
- [ ] `set_value` 目标的父路径只有自身（录制时 `typed_into` 未记路径）→ 录制器可补。

**重放发现（2026-11-30）**
- [ ] 后台按键可能「不报错但没生效」（T2 地址栏回车）或「不报错但做错」（Ctrl+A 变成字母 a）→ 只有逐步检查能拦住；必要性两次实证。

- [ ] 按键步没有 pre 检查：T2 第 3 次改名框被取消后，回车把选中的 PDF 用 Chrome 打开了（无害但越界）→ 回车/F2 这类步需要 pre（如「改名框存在」）。

**实现中验证**

- [ ] 每步检查的实际耗时需在 Week 2 实测（复杂窗口如 Explorer 的 UIA 树可能远大于计算器）。
- [x] 作用于焦点的动作（打字、快捷键）可能无目标元素 → 打字前插入点击 + `value_contains`（D13，原 `focused` 方案取消）。
- [ ] 坐标取到的元素可能过细（如按钮内的文字子元素），需上溯到可点击祖先——实现时验证。
- [x] 最后一步没有「下一步」→ 加入 `file_exists` / `file_absent` 受控检查（D8）。
- [ ] 应用自带的状态记忆（如 Notepad 会话恢复）指纹查不出 → 只能由调用方 setup 关闭/清理。
- [ ] 编译器需识别「哪几步属于打开应用」才能改写为 `launch`——识别规则实现时定。

## 6. 决策记录

| # | 决策 | Haichuan 原话 | 理由 |
|---|---|---|---|
| D1 | 一个原始动作 = 一步 | 「精确一点比较好」 | 失败能定位到具体动作；检查开销毫秒级 |
| D2 | 目标定位用分级查找（方案 C），唯一命中，失败即停 | 「那就C」 | 简单、可解释、不盲点；B 留作升级 |
| D3 | 参数由调用方声明，编译器替换打字值（方案 A） | 「好的」 | 确定、零模型；后续扩展都建在 `{参数名}` 格式上 |
| D4 | post 用模板 + 串联规则（方案 C），结束跑任务判定 | 「C」 | 全自动；以 UI 状态代替固定等待 |
| D5 | Week 2 固定超时 + 记录实际等待；简历版改为从重放学习（方案 C） | 「C 秒数按照你觉得最合适的来」 | 先跑通并攒数据；冷启动轨迹无法得出就绪时间 |
| D6 | 打开应用改写为 `launch`；调用方备环境；开头查指纹，不符即停 | 「同意」 | 绕开开始菜单的不确定性；从中途接续留到以后 |
| D7 | 失败即停：不重试、不撤销、出失败报告；「回退」定义为交回 AI | 「按照你的来」 | 很多操作不可撤销；报告复用为 Fallback 输入 |
| D8 | 副作用 3 级、Week 2 手标；不可逆步额外检查 + `confirm` 开关；新增文件检查 | 「按照你的来」 | 手标最准；bench 需无人值守 |
| D9 | 每技能一个带版本号的 JSON，进 git；调用方指定 skill_id；SQLite 留简历版 | 「确认」 | 可读、可 diff；匹配尚不需要 |
| D10 | 带录制器每任务重跑冷启动 3 次，选最干净一次编译 + 人工审 | 「B」 | 单次轨迹波动大，人工清理易错 |
| D11 | 重放执行用 Cua Driver，invoke 不支持时点元素当前中心 | 「B」 | 原则 3；后台运行是 demo 卖点；不盲点 |
| D12 | 参数替换规则：全部替换、长者优先、同值报错、未出现则警告移除 | 「可以」 | 有歧义不猜 |
| D13 | 只用 Cua Driver：去掉 AutomationId 级与 `focused` 检查；打字前先点目标；等待用 `verify_state` | 「A」 | Cua Driver 无 AutomationId/焦点；单一接口写得快；`uiautomation` 补强留简历版 |
| D14 | 参数替换扩展到目标名字；不改系统语言 | 「A」 | T2 目标名就是文件名；改语言会让已有基线与录制作废 |
| D15 | 打字编译为 `set_value`（覆盖写值，可后台），post 用 `value_equals`；不支持时退回点击 + 粘贴；`\n` → 写值 + 回车 | 「B」 | 不靠焦点、避免拼接错误；Cua Driver 原生支持 |
| D16 | 后台按键/打字被拒 → 自动切前台（窗口置前 + 真键盘）；记录 fg 步数 | 「a」 | 新版 Notepad 后台 Ctrl+S 被拒（保存藏在未展开菜单）；通用、改动小；全后台（快捷键→菜单点击）留简历版 |
| D17 | 编译规则：Explorer 地址栏跳转 →`launch explorer.exe <路径>`；post 用 `folder_open` | 「A」 | 后台回车被文件列表吃掉、不报错；改写后全后台、一步到位 |
| D18 | 带修饰键的组合键一律前台发送；单键仍走后台 | 「A」 | 后台组合键会静默丢修饰键（T2 改名成 ainvoice_01.pdf.pdf）；宁可前台也不静默出错 |
| D19 | F2（点击 ListItem 后）→ post 等改名框出现；查找支持名字/路径通配 | 「同意」（随 D21 确认） | 无 post 的按键步 = 盲等 0 秒，T2 时序竞争 |
| D20 | 窗口级打字（`type_text`，无目标元素）一律前台粘贴；`set_value` 仍后台 | 「同意」（并入 D21） | 窗口级打字依赖焦点，只有前台可靠；后台文字进了文件列表而非改名框 |
| D21 | **有目标元素的动作 → 后台；纯键盘动作（按键、窗口级打字）→ 一律前台**（合并 D16/D18/D20） | 「同意」 | 键盘依赖焦点，Cua 看不到也控制不了；T2 后台键盘 4 种失效，元素级动作 0 失效 |
