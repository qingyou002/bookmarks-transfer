# 实现说明

## 组成

- `browser_transfer.gui`：Tkinter 主线程只更新窗口，耗时操作在工作线程运行；通过队列发送进度和人工确认请求。模态步骤弹窗及书签选择、比较、预览、结果窗口共享主窗口的置顶变量和切换回调，允许在弹窗内切换；递归更新已打开的子窗口并保存选择。
- `browser_transfer.engine`：同一套流程接受源与目标 Profile，支持 Edge、Chrome、Firefox 六个方向；一次只运行一个任务，取消在步骤边界执行，已发出的浏览器写入和 SQLite 事务允许完成。模型提供双方项目能力，Firefox 本版只支持收藏夹和 Cookie；GUI 和 CLI 共用规则，启动前拒绝不支持项目。密码迁移入口、CSV 转换及官方导入确认流程已移除。
- `browser_transfer.bookmarks`：主书签栏配对、差异、整栏基准与逐项例外，GUI 与 CLI 共用。历史映射按双方配置及栏 ID 对称保存，完整成功后才更新，恢复书签时一起恢复所有与目标相关的状态。
- `browser_transfer.bookmark_dialog`：双树比较、差异选择、计数和最终树预览；多个本地／账号书签栏先选根。`bar` 为默认模式，`archive` 保留第一版专用目录复制。
- `browser_transfer.windows`：发现 Chromium 配置及 Firefox `profiles.ini` 中的相对／绝对配置路径，补充默认 Profiles 目录，按完整路径去重。Firefox 使用 `-profile` 指定配置。Toolhelp32 枚举当前 Windows 会话的精确浏览器进程名；迁移、恢复和手动关闭均先突出提示保存工作，确认后直接强制结束，限定时间内重新扫描残留进程。结束前通过打开的进程句柄再次检查映像和会话，不处理 WebView2。
- `browser_transfer.database`：按列映射进行 SQLite 事务合并，保留目标 schema/meta，不复制来源同步和派生 ID。新访问的 from_visit/opener_visit 两遍重新映射；重复身份不重新插入。
- `browser_transfer.backup`：目标文件快照、哈希校验、当前用户 DPAPI Cookie 快照、本地文件恢复前的再次备份。
- 收藏夹文件备份包含 `Bookmarks`、`AccountBookmarks`、新旧加密文件及各 `.bak`，均按原始字节处理，避免账号根或加密主文件在恢复时遗漏。
- `browser_transfer.bridge`：HKCU Native Messaging 注册，浏览器启动项目 `.venv` 中的 Python；Edge / Chrome 固定扩展 ID 和 Firefox 固定 Gecko ID 连接本机随机命名管道，使用每轮随机 256 位认证密钥。Chromium 清单保留 `allowed_origins`，Mozilla 独立清单使用 `allowed_extensions`。检查和卸载按各自注册路径处理，已有迁移只要求本轮涉及的通道。不开放 HTTP 端口，不使用 pickle 接收消息。
- `extensions/common`：官方 bookmarks/cookies/storage API 的共用实现，通过 `browser` / `chrome` 适配 Promise API；`tools/build_extensions.py` 将共用文件复制到 Edge / Chrome / Firefox 目录。Firefox 单独生成 Gecko 清单与工具栏后台脚本，打开持续连接标签页。修改共用代码后要重新运行构建脚本。应用与扩展版本为 0.3.0。

## 通信

Python 主程序打开所选用户配置的扩展连接页，URL 仅包含本轮标识和配置目录名。连接页没有后台自动采集行为；没有本轮参数时只显示使用提示。

Native host 校验 Chromium 传入的扩展 origin，或 Firefox 传入的本机清单路径与 Gecko ID，再校验连接页的本轮标识。Broker 将该浏览器连接与所选配置配对：Chromium 保留原配置目录名，Firefox 使用完整路径产生的 Profile.key，避免同名目录碰撞。实际配置由各浏览器启动参数选择，用户必须在对应配置加载扩展。

Firefox 临时扩展重启后失效，不能根据固定 Gecko ID 拼接 `moz-extension` URL。首次连接前先确认关闭已有 Firefox，通过 `-no-remote -profile` 隔离启动所选配置，避免复用其他配置的窗口。每次连接由 GUI 主线程提示用户加载临时扩展并粘贴 `session/profile` 参数；扩展工具栏打开自身连接页。参数不包含命名管道地址或认证密钥，未提供参数时不采集数据；连接超时可人工重试或取消。所有扩展连接仍通过 Native Messaging 与认证管道。

每条业务消息最多 64 MiB。Native Messaging 用 UTF-8 JSON 和 4 字节小端长度头，分成 192 KiB 字节块后 Base64 传输，单帧小于浏览器的 1 MiB host → extension 限制。限制块数量、重复块及并发重组数量。原始数据在内存中传递；Cookie 持久备份由 DPAPI 加密。

主书签栏增加 `bookmarks_bar_export` 和 `bookmarks_bar_apply`，不经过旧版副本排除。导出枚举 `folderType=bookmarks-bar`，旧 Chromium 仅兼容明确的 ID 1；Firefox 识别 `toolbar_____`，专用目录导入使用 `unfiled_____`，不猜测其他根。`ping` 的能力标志用于提示重载旧扩展；Firefox 互传要求双方 `crossBrowserVersion=1`。写入只操作选定根的子节点，复用目标 ID，先创建／修改／移动，再删除；各删除子树在删除前重新检查，防止清除确认后新加入或修改的内容。写入前双方快照和扩展内目标快照均校验 SHA-256，完成后读取最终内容验证。

Firefox 分隔线使用独立节点类型，保留时参与快照指纹；普通节点的原指纹格式保持不变。Chromium 不支持创建分隔线，比较阶段要求用户排除对应来源分隔线，专用目录模式跳过并计入失败。Cookie 仅迁移 Firefox 默认非隐私存储；容器、第一方隔离或目标无法保持的分区语义不降级。普通 Cookie 身份保持原协议兼容，非默认 Firefox 存储及第一方隔离身份额外包含其上下文，避免误合并；来源不支持的数量合并进最终统计。Cookie 恢复也按目标能力过滤，避免撤回未尝试写入的不兼容身份。

Firefox 新迁移仅按收藏夹项目备份 `places.sqlite`，使用一致快照；加载清单时检查浏览器对应文件白名单并兼容原 version 1。恢复 places.sqlite 同时影响书签与历史，恢复前明确提示，关联书签映射和比较状态一并恢复。新迁移不再读取或备份密码文件；白名单保留旧版 `Login Data`、`Login Data For Account`、`logins.json`、`key4.db`，用于恢复旧备份及生成恢复前的回滚副本，不解密内容。恢复确认会说明旧备份包含密码文件。迁移前仅清理 `runtime/tmp/run-*` 中旧版工具遗留的平面 CSV / tmp 文件，不处理目录外的用户导出。

本机状态位于 `runtime/bookmark-state/<配对哈希>.json`，包含双向 ID 配对和上轮快照。主书签栏备份在原 version 1 清单增加可选 `bookmark_bar_states`，保存所有关联目标配置的配对；恢复前另存当前文件和状态。结果报告 version 2 增加 `bookmarks_mode` 和默认零值的 `deleted` 计数，窗口继续读取第一版报告。

会话文件和备份目录限制为当前 Windows 用户访问。此工具不对同一用户下已经取得本机执行权限的恶意程序提供独立隔离。

## 地址格式

目标支持现代 `addresses` + `address_type_tokens`。来源也能读取较旧的 `local_addresses` / `contact_info` token 格式。只接受官方稳定的姓名、地址、电话和邮箱 FieldType；内容未知且非空时跳过整个地址，避免静默丢失。账户 record_type 0/1/2/3 转为目标本地 record_type 0，重新生成 GUID，不复制账号标识或同步元数据。

备份 History/Web Data 以及 Firefox SQLite 文件使用 SQLite Backup API，因此不遗漏 committed WAL。运行任务要求两边已完全退出，并在每个数据库事务前和提交前再次检查浏览器进程。数据库操作可能遇到用户在检查后立即重新启动浏览器的竞争，SQLite 锁和事务作为最后一道保护；运行过程中请不要自行启动浏览器，等待工具重新打开。

## 官方依据与参考项目

- [Chrome cookies API](https://developer.chrome.com/docs/extensions/reference/api/cookies)
- [Chrome bookmarks API](https://developer.chrome.com/docs/extensions/reference/api/bookmarks)
- [Chrome Native Messaging](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging)
- [Firefox Native Messaging](https://developer.mozilla.org/en-US/docs/Mozilla/Add-ons/WebExtensions/Native_messaging)
- [Firefox 临时扩展](https://extensionworkshop.com/documentation/develop/temporary-installation-in-firefox/)
- [Firefox Cookie API](https://developer.mozilla.org/en-US/docs/Mozilla/Add-ons/WebExtensions/API/cookies)
- [Edge Native Messaging](https://learn.microsoft.com/en-us/microsoft-edge/extensions/developer-guide/native-messaging)
- [Edge 应用绑定加密](https://learn.microsoft.com/en-us/deployedge/microsoft-edge-policies/applicationboundencryptionenabled)
- [Chromium FieldType 定义](https://github.com/chromium/chromium/blob/main/components/autofill/core/browser/field_types.h)
- [Chromium AutofillProfile RecordType](https://github.com/chromium/chromium/blob/main/components/autofill/core/browser/data_model/addresses/autofill_profile.h)

GitHub 调研涉及 [Chromigrate](https://github.com/Brubbish/Chromigrate)、[Browser Bookmark Tool](https://github.com/mickpletcher/browser-bookmark-tool) 和 [Cookie-Editor](https://github.com/Moustachauve/cookie-editor)。本项目没有复制这些项目的源代码；双向合并、GUI、备份和扩展代码为本项目独立实现。
