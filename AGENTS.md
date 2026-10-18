# AGENTS.md

## 协作方式

- 先检查与当前任务相关的代码、文档和工作区改动，再做最小且完整的实现；不要覆盖用户已有改动。
- 对可逆、明确的工作直接推进。只有缺少的信息会实质影响结果时才提问；把进度、关键选择和限制简洁地告诉用户。
- 尊重用户明确的范围和偏好。不要顺手扩展产品范围、改写无关文件或增加依赖。
- 除非用户要求测试或验证，不新增或运行测试。被要求验证时，优先运行与改动直接相关的现有检查，并报告实际结果。
- 完成代码改动后，说明改了什么、原因、验证情况，以及尚存的重要限制。

## 项目概况


- 这是 Windows 上的 Python 3.11+、Tkinter 浏览器资料迁移工具；运行时只使用 Python 标准库。
- 当前完整支持 Edge 与 Chrome。两者名称、配置发现、进程管理、Native Messaging、扩展构建和数据格式存在跨模块约束。增加浏览器支持时，应先检查并完整处理这些接入点；不要只增加一个浏览器选项，也不要假设 Firefox 使用 Chromium 的配置、数据库或扩展行为。
- `browser_transfer/engine.py` 编排迁移；`gui.py` 与 `cli.py` 是两种入口；`models.py` 定义配置与结果；`windows.py` 负责 Windows 配置发现和进程操作；`bridge.py` 负责本机扩展通信；`database.py` 负责 SQLite 合并；`backup.py` 负责备份与恢复；`bookmarks.py` 和 `bookmark_dialog.py` 负责书签比较。
- `extensions/common/` 是扩展共用实现；修改后使用 `python tools/build_extensions.py` 生成 `extensions/edge/` 和 `extensions/chrome/` 中的浏览器版本，并检查生成内容是否与源代码一致。
- 项目行为和数据边界以 `README.md` 为用户文档；模块职责、协议和数据约束见 `docs/architecture.md`。仅在任务涉及这些内容时阅读或更新它们。

## 数据与安全约束

- 浏览器配置包含个人数据。优先只读源配置；按现有流程关闭浏览器、备份目标，再修改目标数据。数据库写入必须保留事务、结构检查和并发保护。
- 不记录或输出密码、Cookie 值、地址内容或网址清单；错误消息和日志只包含完成诊断所需的非敏感信息。
- 不解密浏览器密码数据库，不绕过浏览器安全策略，不把账号同步元数据或浏览器内部派生标识复制到目标。
- 扩展通信继续使用现有 Native Messaging 与认证管道设计；不要引入开放 HTTP 端口或不安全的反序列化机制。
- 迁移行为应明确区分成功、部分完成、跳过、失败和取消；不能把部分写入报告成完整成功。

## 实现约定

- Tkinter 控件只在 GUI 主线程访问。耗时工作放在工作线程，通过既有队列或事件机制更新界面。
- 保持 GUI 与 CLI 共用迁移规则；将数据转换和迁移决策放在业务模块，不复制到界面代码。
- 维持双向迁移、重复运行安全和目标数据保留规则。涉及书签、数据库 schema、备份格式、扩展协议或迁移状态时，检查对应的恢复与兼容路径。
- 避免不必要的第三方依赖；确需新增时，先说明运行时影响并更新依赖和用户文档。
- 面向用户的界面和文档使用简洁中文；技术名词、浏览器 API 名称和命令保持准确。

## 常用检查命令

用户要求测试或验证时，根据改动范围选择相关命令：

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -v
node tests\test_extensions.js
node tests\test_bookmark_bars.js
.\.venv\Scripts\python.exe -X utf8 tools\gui_smoke.py
```

涉及扩展构建时，另运行：

```powershell
.\.venv\Scripts\python.exe tools\build_extensions.py
```

真实浏览器验收脚本会启动隔离配置并操作浏览器，仅在用户明确要求真实浏览器验证时运行。
