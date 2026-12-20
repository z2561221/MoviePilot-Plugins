# 备份中心稳定上下文

## 插件定位

`BackupCenter` 是面向 MoviePilot V3 的原生代际 Vue 联邦插件。宿主通过 `plugins.v3/backupcenter` 与 `package.v3.json` 加载当前 V3-only 实现，不为它建立或改动 V2 条目。当前版本读取源码 `plugin_version`、存在的 `plugin.json` 与 `package.v3.json` 的一致值，沿用已批准的 3.x 版本序列；本上下文不另登记易漂移的当前版号。

插件不修改 MoviePilot 主程序。它负责创建可选加密的校验逻辑备份、校验并导出自说明恢复包，以及执行受限的在线选择性恢复。完整数据库恢复始终要求管理员停机，并由主程序统一管理。

## 入口与页面

- 插件类：`BackupCenter`，配置前缀 `backupcenter_`，宿主最低版本 `>=3.0.0`。
- 渲染模式：`("vue", federation_assets_path(...))`；有效清单选择 `dist/assets/r<revision>`，旧构建或坏清单才回退 `dist/assets`。保留旧内容目录与根入口兼容已缓存页面。
- 联邦暴露：`./Config`、`./Page`、`./AppPage`；不注册独立侧栏入口。`AppPage` 负责把详情页右上角的配置快捷按钮接入配置弹窗。
- Config / Page 通过 `layout` 向宿主申请 `76rem` / `84rem`。同实例刷新保留未保存的配置草稿，运行一次只按已保存配置执行。改口令独立提交；清除口令和删除备份均须明确确认。列表分页与多选折叠只改变呈现，不裁掉可访问的记录或恢复目标。
- 所有业务 API 均声明 `auth: "bear"`，并在控制器内再次要求 `TokenPayload.super_user=true`；浏览器只能通过宿主注入的 `api` 客户端调用。
- 第二阶段支持标准五段 Cron 周期自动备份，默认每周六 03:00，默认保留 5 份自动备份；新安装默认只备份插件设置、`PluginData` 与标准数据目录。每次自动任务把配置范围内的内容与全部已安装插件打成一个包，默认名称为 `自动备份-日期`。
- 详情页只负责手动备份与单份备份恢复；配置页负责周期、周期范围、保留数量和口令设置。备份口令仅在配置页通过独立 Bearer API 设置、更新或清除；普通插件配置保存启用状态、执行时间、周期范围和保留数量。
- 手动备份可明确切换 `MoviePilot / 插件`，所有范围默认不选择。MoviePilot 模式提供系统设置、`app.env`、全部插件设置、Cookie、全部插件 `PluginData`、插件文件和缓存；插件模式每次必须选择一个插件，并提供“配置 / 数据”。手动包默认名称为 `MoviePilot-配置/数据/配置和数据-日期` 或 `插件中文名-配置/数据/配置和数据-日期`。
- 备份口令最低 4 个字符；未设置口令时生成普通 ZIP，设置口令后使用 AES-256-GCM 加密。
- 口令以宿主 `SECRET_KEY` 派生密钥加密后保存在 BackupCenter 自身 `PluginData`，前端只能读取“已设置/未设置”状态，不回显口令。

## 备份链路

### 分层与调用入口

- `__init__.py` 保留生命周期、配置归一化与薄委托；自动任务直接调用 `service/application_service.py` 的 `BackupApplicationService`，不反向调用控制器。`controller/api.py` 保留原 13 条 Bearer 路由、超级用户认证、入参及异常映射、响应模型和 `FileResponse`，不读取磁盘教程或承担操作锁编排。
- `adapter/host.py` 的 `HostAdapter` 统一适配系统配置、插件实例目录与名称、实例配置和标准目录、目标 `PluginData`、宿主数据库恢复点、停止和重载；保留 keyword/positional 旧签名回退、显式 `False` 配置写入检查及旧配置/目录布局。服务决定范围、顺序、补偿与 `reload_required`，适配器不作业务筛选。
- `adapter/frontend_assets.py` 负责磁盘清单与目录安全检查，替代已删除的 `model/frontend_assets.py`；模型只保存无副作用的数据和解析，不向适配器反向重导出。旧 `LEGACY_ASSETS_PATH` 与全部旧 revision 缓存目录继续保留。
- `service/backup_service.py` 保持 `BackupService` 原参数、清单格式和稳定调用入口，按创建上下文准备、负载收集、封装发布三阶段组织。`service/backup_payload.py` 的 `BackupPayloadCollector` 收集配置、公开数据、空目录和一致性 SQLite 快照并生成负载 ZIP；原 `_copy_tree()`、`_zip_payload()` 与目录/配置旧 callable 入口保留。
- `service/backup_catalog.py` 管理目录、清单、索引、保留数量及两份教程的完整读取，不将缺失教程当成有效半份回执。备份的系统配置过滤只排除 `plugin.*`；恢复另排除 `UserInstalledPlugins`，两套规则绝不能合并。

### 操作锁边界

`BackupApplicationService` 使用入口创建并在重复初始化时保留的 `plugin._operation_lock`。手动创建、自动创建及其保留清理、选择性恢复、删除、导出取材共用同一锁；校验、预检和教程读取也在锁内取得一致包内容。创建中的名称查询使用同一 `BackupCreationContext` 已选实例，不在锁外先读另一份插件清单。

`delete_backup` 不能穿过 `create_export_archive` 的「校验 → 读取公开清单 → 临时 ZIP 全部取材完成」窗口；自动保留清理同样互斥。ZIP 生成后即释放锁，`FileResponse` 下载传输不持锁，源包随后被删除不影响已完成临时 ZIP；响应结束仍用后台任务删除临时文件。导出校验、清单读取或写 ZIP 任一阶段失败均不返回残包，并清理已创建的临时 ZIP。底层 `BackupService` 旧 callable 继续保留；直接调用完整操作的旧调用方仍须维持原有调用者锁约定，不另创建第二把锁。

1. 在原操作锁内形成一次新鲜的 `BackupCreationContext`，读取系统配置与真实实例目录、排除同源家族，再按同一选择解析名称。仅查询插件选项时读取 `UserInstalledPlugins`，不读取完整配置。
2. 插件配置通过 `get_config(plugin_id=...)` 读取，`PluginData` 通过公开数据接口导出，标准目录通过 `get_data_path(plugin_id=...)` 定位；旧宿主才回退旧配置/目录。`BackupCenter` 本体和全部同源分身始终从插件范围排除，避免历史备份递归嵌套。
3. 负载 ZIP 内写入私有 manifest、逻辑数据、文件、空目录及 `docs/` 教程副本；保留存在但为空的插件根目录，缺席的目录不伪造为空目录。
4. 未设置口令时保存普通 `payload.zip`；设置口令时使用 scrypt 派生密钥并以流式 AES-256-GCM 保存为 `payload.enc`。两种格式的外层文件都使用 SHA-256 清单校验。
5. 外层生成公开 manifest、恢复教程、核对清单、校验和及离线工具。
6. 在线与离线校验均要求清单包含 `manifest.public.json` 和加密状态对应的 `payload.enc` / `payload.zip`，逐项验证文件存在与哈希。导出 API 在校验通过后生成临时 ZIP，响应完成后删除临时文件。

自动备份与手动备份使用同一种清单格式。自动包和 MoviePilot 手动包可以在恢复时选择“配置”或“数据”，并进一步选择一个或多个已打包插件。单插件手动包恢复时仍可只恢复配置或只恢复数据。

公开列表保持 `package_size` 与原字段；自动保留使用轻量清单，不递归计算体积，仍只处理最旧自动包，保护手动、应急及指定保留包。创建上下文与目录清单不做跨请求缓存。

## 恢复边界

- 在线恢复只允许相同 MoviePilot 主版本。
- 完整数据库、`app.env` 与部署平台环境变量不在线恢复。
- 在线恢复前必须先通过备份包校验，再创建宿主数据库恢复点和新的插件应急备份；任一步失败都不开始恢复写入。
- 恢复插件 ID 必须符合 MoviePilot 类名格式，并且存在于备份私有范围中。
- 在线恢复拒绝 `BackupCenter` 本体与同源分身，避免在请求处理中停止或覆盖当前插件。
- 解密后必须核对公开与私有 manifest 的 ID、版本、范围、插件列表和计数。
- `service/restore_payload.py` 在安全解包和清单一致性校验后，为本次请求建立新的 `RestorePayloadPlan`。系统与插件配置 JSON 各解析一次，选中的 PluginData 行在创建宿主恢复点及停止目标之前验证；配置缺失用 `None` 保留，数据保留文件存在性、目标身份和已验证行，空根对象、显式空配置/数据列表和未包含目标键分别处理。原始数据行字典不跨阶段保留，配置写入后释放对应负载，目录阶段只保留实时补偿快照。
- `service/restore_archive.py` 负责校验、按需解密及安全解包，继续复用 `RestorePayloadReader`，不引入第二套 JSON 解析器。`service/restore_directories.py` 负责目录快照、同卷暂存、`os.replace` 原子发布与失败回退；跨范围目录补偿也先在目标同卷暂存，不假定备份根与目标目录同卷。
- `restore_service.py` 保留 `RestoreService` 门面及继承的旧 Path callable 入口，以门禁、准备恢复点与现场快照、逐范围写入、失败补偿四段组织事务。`RestoreTransaction` 只持有本次现场，失败收尾统一处理 `modified_scopes`、补偿和目标重载，保留已知与未知错误提示差异。`_restore_plugin_data()` 独立调用时仍自行读取快照并补偿；事务内通过本次 `RestorePayloadPlan.data_snapshot` 复用已经读取的快照，不重复取现场，也不缓存到服务实例。只复用本次已解包负载，不能复用上一请求预检或现用数据作为恢复负载。
- 系统设置通过宿主 `SystemConfigOper.set()` 逐项提交；插件配置通过基类 `get_config/update_config` 访问实际实例。它们不承诺跨键全局事务，失败时按 `modified_scopes` 对已开始写入的范围补偿，补偿失败才使用应急备份回退。
- `PluginData` 只通过插件公开的 `get_data/save_data/del_data` 接口读写；恢复前保存全部目标插件快照，任何写入异常都清理半成品并补偿回滚。
- 插件恢复前停止当时处于运行态的目标插件，完成或失败后逐个重载；重载失败项由 `reload_required` 明确返回。
- 恢复预检绑定请求代次、API、实例及备份 ID；选择变化或卸载后旧回包不再打开确认框，提交只使用已核验预检的 ID。
- 重载必须同时刷新动态 API、命令与任务注册，失败进入 `reload_required`。`app.application.plugin.management.refresh_plugin_registrations` 是按宿主 `338687bee8` 验证的精确兼容例外，登记于 `.github/plugin-quality-exceptions.json`，仅允许 `adapter/host.py` 导入指定符号；稳定 SDK 提供等价入口后移除。守护用例为 `test_reload_rebinds_apis_to_restored_instance_and_reports_registration_failure`。
- 插件标准数据目录先复制到同卷临时目录，再逐插件原子替换；多个插件目录之间不承诺全局原子性。
- 外层 SHA-256、AES-GCM、ZIP 危险/重复路径检查、100000 成员与 20 GiB 总展开限制不能省略。目录缺失必须跳过，不能当作空目录清除现场数据。

## 审查修复后的不变量

- 外层校验拒绝清单外文件、重复或自引用路径、符号链接和重解析点；导出只读取已校验文件及校验清单。
- 恢复新增系统配置键前确认宿主支持删除；删除显式失败必须进入补偿失败。补偿失败保留目录快照并回传应急备份标识，成功后清理。
- 操作日志对嵌套结构、JSON 文本、带引号敏感字段和 URL 凭据统一脱敏，历史日志读取同样处理。
- 创建备份沿用入口一次读取的口令快照；对应回归验证任务处理中配置变化不修改已传入的口令。

## 备份包结构

```text
<显示名称>/
  RECOVERY-GUIDE.md
  RECOVERY-CHECKLIST.txt
  manifest.public.json
  payload.zip | payload.enc
  checksums.sha256
  tools/
```

普通负载或解密后的 `payload.zip` 包含 `payload/docs/RECOVERY-GUIDE.md` 和 `payload/docs/RECOVERY-CHECKLIST.txt`。加密包同时携带独立 `tools/decrypt-backup.py`，完全离线时需预先准备 `cryptography` wheel。包外与包内教程均不得包含 Cookie、Token、数据库口令、连接 URL、加密口令或宿主绝对路径。

导出文件名直接使用 `<显示名称>.zip`。内部 `backup_id` 继续保存在 manifest 中作为校验、确认和删除使用的稳定标识，不再拼入用户可见文件名。

## 禁止改动区域

- 数据库整库备份与恢复由 MoviePilot 主程序统一管理；插件只请求宿主创建恢复点，不导出、替换或删除数据库文件。
- 禁止把口令、派生密钥、数据库凭据或敏感配置值写入日志、公开 manifest 或前端持久化状态。
- 禁止把媒体文件、下载内容、外部服务数据库、Docker 卷或插件代码纳入默认范围。
- 在线恢复前必须创建宿主数据库恢复点；插件逻辑恢复失败时不得自行回滚宿主数据库。
- 禁止只修改联邦源码而不重建并提交 `dist/assets` 全部引用资源。
- 未经明确确认，禁止 push、合并、发布或对生产数据库执行真实恢复。

## 验收

- `tests/static/test_backupcenter_service_boundaries.py` 通过 AST 检查模块级、函数内、相对及别名导入，阻止 `model/` 反向依赖与磁盘 I/O、`service/` 直连外部/宿主服务 SDK、`adapter/` 反向依赖和 `controller/` 绕层；最小违规片段负向测试证明守护有效，精确放行公共日志、配置、类型及已登记适配例外。
- `tests/static/test_backupcenter_services.py` 用事件屏障验证导出取材阻塞删除和自动清理，并覆盖校验、清单及 ZIP 阶段失败后的清理和释放锁。`tests/v3/backupcenter/test_api_contract.py` 的锁内名称注入点为 `controller.application._plugin_name_map`，不再向控制器注入宿主查询。
- `Page.vue` 不拆子组件，五个普通动作在组件内共用 `runScopedAction`；请求代次与 loading 所有者分别守护回写和收尾。删除仍先经过 `host.confirm`，导出仍把 `isCurrent` 传到文件交付；`prepareRestore` / `restoreLogical` 保持独立预检状态机。`tests/v3/backupcenter/frontend-ui2.test.mjs` 用真实模板覆盖五动作交叉乱序成功/失败、同动作重入及预检与普通动作的 loading 归属。`api.js` 的 GET 仅合并实现，导出函数签名与独立错误文案保持不变。

从插件仓根目录执行：

Windows 使用 PowerShell 7 和现用 `D:/AIGC/All In Docker/MoviePilot/.venv-test/Scripts/python.exe`。明确设置匹配宿主的 `MOVIEPILOT_BACKEND_PATH`，CONFIG_DIR、TEMP、TMP、字节码和 pytest 输出均归本任务 active archive 批次。静态替身和宿主 V3 测试必须分进程运行，不把两个命名空间混进同一 pytest 会话。

```powershell
$mpPython = 'D:/AIGC/All In Docker/MoviePilot/.venv-test/Scripts/python.exe'
& $mpPython -X utf8 -B -m pytest -p no:cacheprovider --confcutdir=tests/static tests/static/test_backupcenter_services.py -k restore -q
& $mpPython -X utf8 -B -m pytest -p no:cacheprovider --confcutdir=tests/static tests/static/test_backupcenter_service_boundaries.py -q
& $mpPython -X utf8 -B -m pytest -p no:cacheprovider --confcutdir=tests/v3/backupcenter tests/v3/backupcenter/test_api_contract.py -q
& $mpPython -X utf8 -B -m ruff check --no-cache plugins.v3/backupcenter
git diff --check
```

本地运行态闭环为：受影响路径窄测试与必要的前端构建通过 -> 目标插件同步到 MP 本地仓库并按需安装 -> 目标插件 POST reload -> `/api/v1/plugin/history/BackupCenter` 回读版本、history、`installed=true`、布尔 `state` 与 `is_local=true`，并回读受影响 API；state 对照本任务实际开关，不单凭它判断加载健康。未变化的前端源码和产物复用已有证据；文件同步和哈希一致本身不代表运行态已验收。浏览器页面验收默认由用户完成，Codex 仅在明确授权后使用指定浏览器的任务专用新标签页。
