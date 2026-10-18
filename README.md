# 浏览器迁移 · Edge / Chrome / Firefox

Windows 上自用的 Python 3.11 + Tkinter 桌面工具，当前版本 **0.3.0**。支持 Edge ↔ Chrome、Edge ↔ Firefox、Chrome ↔ Firefox。主书签栏先比较，再按你的选择更新目标；Cookie 沿用单向合并规则。Firefox 本版支持收藏夹和 Cookie，历史及地址与联系方式暂不支持；Edge ↔ Chrome 支持收藏夹、历史、Cookie、地址与联系方式。已移除密码迁移。

## 快速开始

1. 双击 `setup.cmd`。它会在项目根目录创建 `.venv`，按 `requirements.txt` 初始化环境并检查浏览器配置。运行只依赖标准库，Tkinter 随 Windows 版 Python 安装，不通过 pip 安装。
2. 双击 `start.cmd` 打开窗口。
3. 点击 **扩展设置**。它会为当前 Windows 用户注册 Native Messaging 通信（不需要管理员），并打开两边扩展页面。
4. 在扩展页面开启开发人员模式，点击“加载解压缩的扩展”，分别加载：
   - Edge：项目下的 `extensions\edge`
   - Chrome：项目下的 `extensions\chrome`
   - Firefox（140+）：打开 `about:debugging` → “此 Firefox” → “临时载入附加组件”，选择 `extensions\firefox\manifest.json`。
   请在要迁移的用户配置中加载对应扩展，**不要交叉加载各浏览器目录**。如果选用其他用户配置，也需要在该配置中加载扩展。
5. 左侧下拉框选择 **导出浏览器**，右侧选择 **导入浏览器**，分别选择下方配置、数据和收藏夹模式，点击 **开始迁移**。同一种浏览器不能互传；涉及 Firefox 时历史、地址选项禁用。默认先比较主书签栏，选择整栏基准、逐项例外，检查预览后点击 **执行迁移**。
6. 工具关闭浏览器前会突出提示保存未完成的工作。保存后点击 **已保存，强制关闭并继续**，直接结束当前 Windows 会话内双方浏览器的所有配置窗口及后台进程；取消不会结束进程。完成备份和离线阶段后重新打开所选配置。
7. 按提示完成书签比较或扩展连接，工具最后逐项显示结果。

主窗口右上角可勾选 **窗口置顶**，浏览器打开连接页时仍能看到迁移窗口。步骤弹窗、书签栏选择、比较、预览和结果窗口内也有同一开关，主窗口暂时无法操作时可直接在弹窗中取消置顶；所有窗口同步更新，程序会记住选择。关闭浏览器等步骤的提示框显示在主窗口中央。浏览器仍按现有方式打开，Firefox 扩展连接仍需在浏览器界面中完成。

“扩展设置”只注册通信并提供加载目录，不会自动安装扩展。若 Chrome 的开发人员模式受组织策略限制，需要先解决该限制，Cookie 和收藏夹迁移才能工作。Edge ↔ Chrome 只选择历史或自动填充时不需要扩展。

从旧版升级后，请重新点击 **扩展设置** 注册 Firefox 通道，并在 Edge / Chrome 扩展页面点击 **重新加载**，使用 0.3.0 代码。原有 Edge / Chrome 扩展 ID 保持兼容；涉及 Firefox 时会检查双方扩展是否支持本版协议。

Firefox 的临时扩展在浏览器重启后会失效。每次需要 Firefox 连接时，工具提示所选配置路径和扩展文件：重新加载临时扩展，点击扩展图标打开连接页，复制桌面工具中的连接参数并粘贴到页面，点击 **连接当前任务**，再回工具点击继续。请保持连接页打开；连接超时可按提示重试或取消。不要把参数粘贴到网页或其他配置的扩展中。参数不包含认证密钥。此版本不自动签名或永久安装 Firefox 扩展。

为确保连接正确配置，首次打开 Firefox 连接前也会先提示保存并关闭已有 Firefox，再隔离启动所选配置。“扩展设置”遇到已经运行的 Firefox 时仅提供加载指引，请在对应配置手动打开 `about:debugging`。

## 第二版的书签栏操作

- 默认采用本次来源的层级、名称和顺序。例如 Edge → Chrome，确认后直接更新 Chrome 主书签栏。
- 对比窗口显示两边树形结构及单边存在、名称、网址、目录和顺序差异。选择某一项后，可采用来源、采用目标或跟随基准；顺序按所在文件夹整组选取。
- 采用来源可能删除目标独有条目。若要保留，在该项选择 **采用目标**；另一侧独有条目按原相对顺序追加到对应文件夹末尾。保留子项需要同时保留其父文件夹。
- 选择文件夹版本会重新设置其子树默认值并清除已有子项例外，再允许你重新选择子项。应用前可打开 **预览目标结果**，核对新增、修改、移动和删除数量。
- 首次比较仅标注“仅来源存在／仅目标存在”；有本工具上轮映射后才标注已删除。无法唯一匹配的重复网址或同名文件夹保持独立，不自动去重。
- 存在多个本地／账号书签栏时，先选择双方参与比较的书签栏。本轮只修改目标所选书签栏及其子树，其他收藏目录保留。
- 浏览器同步或手动编辑使确认后的快照变化时，本轮书签写入停止，请重新比较。操作中遇到失败会报告部分结果，成功后才更新比较基线。
- **导入到来源专用目录（备份方式）** 保留第一版的全收藏夹导入行为，作为另一种可选模式；默认模式不会额外生成该目录。

主窗口的 **关闭两边浏览器** 仅处理左右下拉框选中的两种浏览器，同样先提示保存并确认后强制结束。程序使用 Windows 原生进程检查，不依赖 `tasklist`，不关闭 WebView2。未完全退出时停止后续写入并允许重试。

## 双向迁移的规则

这是一轮一轮的单向合并，不是实时双向同步。方向切换后，冲突规则也跟随本次来源切换。

| 数据 | 行为 |
| --- | --- |
| 收藏夹 | 默认比较后直接更新目标主书签栏，可确认删除或逐项保留；条目参与反向比较。可选的专用目录模式沿用第一版：创建 `Edge 收藏夹` 或 `Chrome 收藏夹`，保留目标原有收藏，不传播删除，并排除导入副本的反向循环。 |
| 历史记录 | 从本机数据库读取，包括已经同步到本机的记录，不调用云端接口。保留原始访问时间、访问类型和可映射的来源/打开关系。按 URL、微秒时间和访问类型去重。目标独有访问保留。 |
| Cookie | 普通和分区 Cookie 通过浏览器 API 迁移，保留会话/过期时间、HostOnly、Secure、HttpOnly、SameSite 和分区键。相同域、路径、名称和分区的 Cookie 以本次来源为准，不复制来源 `storeId`。 |
| 自动填充 | 合并姓名、地址、电话、邮箱及地址结构字段，内容相同去重，内容不同分别保留。已缓存的账户地址转换为目标本地地址。包含不支持的非空字段的地址会整条跳过并计入失败；银行卡、增强自动填充的证件、同步元数据和普通输入框历史不迁移。 |

上述历史和自动填充规则仅适用于 Edge ↔ Chrome。涉及 Firefox 时有以下边界：

- 收藏夹比较使用 Firefox 书签工具栏；其他书签、书签菜单和移动书签根保留。专用目录模式也支持导入这些根。Firefox 分隔线无法写入 Edge / Chrome：比较模式需要将对应分隔线选择为“采用目标”后执行；专用目录模式跳过并计入失败，报告部分完成。Firefox 目标中已有分隔线可选择保留。
- Cookie 仅迁移 Firefox 默认非隐私存储，不合并容器或第一方隔离 Cookie。可兼容的分区键保留；Chromium 中 `hasCrossSiteAncestor=true` 的分区不能无损写入 Firefox，跳过并计入失败。Firefox 分区写入 Chromium 使用共同的顶层站点键及 `hasCrossSiteAncestor=false`。API 拒绝或属性无法保持的记录报告失败；不会降级为普通 Cookie。

Cookie 写入成功不保证网站继续登录，网站可能还依赖设备凭据、localStorage、IndexedDB、sessionStorage 或再次验证。切换浏览器也可能触发网站的登录检查。浏览器原有的“关闭时清除数据”等设置仍会生效；会话 Cookie 的后续寿命由目标浏览器决定。

收藏夹和历史的统计单位不同：收藏夹包含目录和网址节点，历史“新增”按访问记录计数，“更新”按已有网址的统计更新计数。

## 备份与恢复

每轮迁移在写入前备份所选项目的目标本地文件，位于 `runtime\backups\日期-标识\`。数据库使用 SQLite Backup API 获取一致快照，包含已提交的 WAL 数据，不简单复制数据库主文件。

收藏夹备份覆盖本地、账号存储及加密副本（包括本机 Chrome 使用的 `AccountBookmarks`、`EncryptedAccountBookmarks2`），按原始字节备份与恢复，不解密或改写内部格式。

Firefox 收藏夹备份 `places.sqlite`，同样使用 SQLite Backup API。备份恢复限制为目标浏览器对应文件，不复制其他浏览器的数据库。Firefox 收藏夹与历史共用 `places.sqlite`，恢复该文件也会撤回备份之后的相关历史变化；恢复提示会明确说明。

新迁移不再读取或备份密码文件，也不再生成密码 CSV。旧版备份仍可恢复；若其中包含 `Login Data`、`Login Data For Account`、`logins.json` 或 `key4.db`，恢复前会明确提示这些文件也会回退。旧版工具临时目录中的残留 CSV 仍在下次迁移时清理，工具目录外的文件保留。

- 备份及临时目录限制为当前 Windows 用户访问。Cookie 快照另外使用当前用户 DPAPI 加密，必须由同一 Windows 用户恢复。
- 点击 **恢复备份**，选择包含 `manifest.json` 的目录。工具验证文件哈希和数据库完整性；先保存工作，确认强制关闭浏览器，再另存当前相关文件并恢复备份。
- 恢复收藏夹会一起恢复该轮之前的专用目录映射，以及与目标配置相关的主书签栏比较状态。恢复第一版备份时清除无法恢复的后续主书签栏基线；重新比较仍可使用。Cookie 恢复只撤回该轮涉及的 Cookie，尽量保留独立 Cookie；已过期的旧 Cookie 不会复活。
- 本地文件恢复与浏览器 API 阶段不是一个整体事务。若扩展阶段失败，结果明确标记“部分完成”，可以重新恢复该备份。
- 恢复可能撤回备份之后对相关本地文件的修改。已同步到微软/Google 账号或服务器的变化不保证撤销。

`runtime\last-result.json` 保存最近一轮结果。文件和窗口日志不包含密码、Cookie 值、地址内容或网址列表；结果会包含配置路径和计数。原始历史与地址备份仍属于个人数据，请妥善保管。

书签比较窗口和命令行确认步骤会显示书签名称与网址。`runtime\bookmark-state\` 保存双方配置配对的节点映射和上轮书签快照，目录限制为当前 Windows 用户访问；它不属于结果日志。

## 命令行

始终使用项目虚拟环境：

```powershell
.\.venv\Scripts\python.exe -m browser_transfer check
.\.venv\Scripts\python.exe -m browser_transfer setup
.\.venv\Scripts\python.exe -m browser_transfer gui

# Edge → Chrome
.\.venv\Scripts\python.exe -m browser_transfer migrate --from Edge --to Chrome

# Chrome → Edge，只迁移收藏夹和历史
.\.venv\Scripts\python.exe -m browser_transfer migrate --from Chrome --to Edge --items bookmarks history

# Firefox → Edge，默认只选择支持的收藏夹和 Cookie
.\.venv\Scripts\python.exe -m browser_transfer migrate --from Firefox --to Edge

# Chrome → Firefox，仅迁移收藏夹；配置可用目录名或完整路径指定
.\.venv\Scripts\python.exe -m browser_transfer migrate --from Chrome --to Firefox --items bookmarks --target-profile "C:\Users\用户名\AppData\Roaming\Mozilla\Firefox\Profiles\配置目录"

# 沿用第一版专用目录备份方式
.\.venv\Scripts\python.exe -m browser_transfer migrate --items bookmarks --bookmarks-mode archive

# 指定双方配置
.\.venv\Scripts\python.exe -m browser_transfer migrate --from Edge --to Chrome --source-profile Default --target-profile "Profile 1"

.\.venv\Scripts\python.exe -m browser_transfer restore "E:\路径\runtime\backups\备份目录"
.\.venv\Scripts\python.exe -m browser_transfer uninstall
```

`setup` 注册当前用户的三种浏览器本机通信；`uninstall` 只移除本工具注册的通道并保留备份，浏览器扩展需要手动卸载。省略配置时使用发现的默认配置；Firefox 来源省略 `--to` 时默认 Edge。未指定 `--items` 时按双方能力选择；显式选择 Firefox 不支持的数据会在启动浏览器前报错。命令行关闭浏览器也必须先保存工作并输入 `f` 确认强制结束；Firefox 扩展连接和书签比较仍有人工步骤，不能当作无人值守任务。退出码 0 表示本次选中项目完成；2 表示部分完成、跳过或取消；1 表示启动/操作错误。

## 测试与验证范围

0.3.0 按用户要求未新增或运行测试，也未进行真实浏览器验收；仅构建扩展并静态检查代码与生成文件。下方是项目现有检查命令和前版验证记录，不能作为本版通过验证的声明。请自行验收四个 Firefox 方向、重复迁移、冲突、重载、备份恢复及强制关闭确认／取消，并核对 Edge ↔ Chrome 原有行为。

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -v
node tests\test_extensions.js
node tests\test_bookmark_bars.js
.\.venv\Scripts\python.exe -X utf8 tools\gui_smoke.py

# 使用一次性真实浏览器配置和虚构网址验收书签 API
node tools\browser_bar_acceptance.js
```

Python 测试仅使用临时模拟配置，覆盖双向重复迁移、主书签栏差异和例外、删除与基线恢复、关闭与强制操作的授权分离、CLI、数据库锁和回滚、地址合并、DPAPI，以及真实 Native Messaging 子进程与 Windows 命名管道。JavaScript 测试用内存浏览器 API 验证写入、顺序、并发编辑保护、删除范围、Cookie 和大消息。Node 仅用于开发测试，不是运行依赖。

第二版已在本机 Edge、Chrome 一次性配置中通过真实书签 API 的双向写入、改名、删除、保留例外、重复执行和中文验收。验收脚本仅在 `runtime\acceptance\` 创建测试配置，在测试配置内开启扩展开发者模式及调试通信，结束后关闭本次测试进程并清理这些目录。日常配置的完整迁移尚需由你实际使用时核对历史时间、地址和选定网站的登录。

历史与地址存储属于浏览器内部格式。运行时检查必需表/列、目标必填字段和完整性；不支持的结构会停止对应项目，不整体覆盖数据库。不承诺未来浏览器版本全部兼容。当前设计以本机 Edge 155 / Chrome 154 的现代 Chromium 格式为目标，Edge 真实结构仍需在退出后进行运行时校验。

不迁移密码、银行卡、通行密钥、网站本地存储、扩展自身配置或标签页。同步设置和浏览器安全策略保持不变，源数据不被直接写入；浏览器正常启动本身可能更新其运行状态。

更多实现说明见 [架构说明](docs/architecture.md)。
