# Reflex — Claude Code 工作说明

## 开工先读
1. `progress.md`：Dashboard → Roadmap 下一个 `[ ]` / `[/]` → Logs 最近 3 条（New Chat Pickup Protocol）
2. 当前主线：Roadmap §4 预测执行（主攻 browser use）。设计草案 `docs/DESIGN_PREDICTIVE.md`，P1–P10 **待 Haichuan 拍板**，定稿前不要开始写实现
3. 旧的重放层设计与决策：`docs/DESIGN_SKILL_REPLAY.md`（D1–D89）

## 规则
- **回复**：中文、精简，要点即可。
- **分工**：架构、模块边界、格式、benchmark 设计由 Haichuan 拍板。Claude 给选项 + 推荐，等确认后再动手。样板、局部实现、debug、测试由 Claude 做，Haichuan 审。
- **进度**：每一步都更新 `progress.md`（Logs 倒序追加 → Dashboard → Roadmap 勾选 → 有方向性决定就填 Decisions）。
- **提交**：先改 progress，再 commit + push；progress 的改动和对应代码放在同一个提交里。测试、commit、push 由 Claude 直接执行，不要让 Haichuan 复制命令。
- **不要忘**：D39 方案 B（编译时由 Claude 把表外快捷键映射成元素动作，重放验证后转正）留给后续，见 Roadmap §3。

## 环境
- Windows，Python venv：`.venv\Scripts\python`；包名 `reflex-replay` / `import reflex_replay`
- 离线测试：`.venv\Scripts\python -m pytest -q`
- 真机实跑会操作桌面（Notepad / Explorer / Edge / Office 等）：先告诉 Haichuan 再跑，不要碰他正在用的窗口
- `runs/`、`sandbox/` 不进 git；不要打印或提交 API key
- MCP：`claude mcp add reflex -- D:\Reflex\.venv\Scripts\reflex-mcp.exe`（README「Use it from Claude (MCP)」）
