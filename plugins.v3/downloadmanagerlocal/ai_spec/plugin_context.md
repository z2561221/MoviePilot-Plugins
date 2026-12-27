# DownloadManagerLocal 插件上下文

## 插件定位

`DownloadManagerLocal` 是 MoviePilot V3 专用插件，展示名为“下载中心”。当前版本以本 checkout
中的插件源码和市场索引为准；是否已发布须单独核对线上。V3 源码位于 `plugins.v3/downloadmanagerlocal/`，
市场索引为 `package.v3.json`。V2 `3.2.9` 实现保留在 `plugins.v2/downloadmanagerlocal/`，
两代源码不得交叉修改。后端能力聚合为：

- 转移做种：从源下载器复制种子到目标下载器，支持路径映射、删除源任务、删除重复任务和转移后做种校验。
- IYUU 辅种：按配置扫描可辅种任务，查询 IYUU，下载辅种种子，写入缓存与辅种历史。
- 种子重命名：转移或补刀时根据 MoviePilot 识别结果与原始发布名模板重命名。
- 站点标签：按 tracker 映射站点。官种独立开关按目标站和完整制作组后缀判断，在转种、IYUU/Pieces 入种以及预览确认的老种补全中替换角色标签；不以官种标签证明转种或辅种历史。
- 做种校验：转移或辅种后登记队列，后台线程轮询任务状态并按配置自动开始做种。
- 速度监控：按下载器建立稳健速度基准，跟踪活跃下载会话并提供异常处置入口。
- 上传限速：支持 qBittorrent 与 Transmission 下载器全局上传上限；用户可按需填写站点合计上限，正数站点跨下载器共享该额度，空值或 `0` 不写单种限速，并支持新种宽限和停用恢复。
- 同步删除：优先接收神医深度删除，本地库允许 Emby 原生删除兜底，按当前实例的整理记录、下载中心转种/辅种记录和 115 路径映射，逐文件处理网盘、源文件、QB/TR 任务和整理记录。
- 自动删除：QB/TR 多下载器规则、有效采样、暂停调试及服务端正式确认；精确移除任务或在范围/引用核验后删除下载数据，默认关闭。
- 诊断与总览：为 Vue 详情页提供只读诊断、运行总览、重命名历史、同步删除历史和归档记录。

Vue 联邦配置页源码位于 `frontend/src/components/Config.vue`，运行产物位于 `dist/assets/`。前端通过注入的 `api` prop 调用 `bear` 认证插件 API。

## 当前配置与记录界面

- 当前显示名称统一为「IYUU 辅种」「辅种补查」「辅种记录」。Pieces 仍是 IYUU 匹配缺口的补查通道；历史版本说明、`reseed` 技术标识、配置与 `🌱铺种` 标签兼容值保持原值，名称调整不迁移数据。

- `ModuleOverview.vue` 复用原步骤胶囊与箭头样式，以八条链路覆盖十个实际模块；公共链路含命名、标签和校验，各模块状态只使用 overview 已生效投影。
- 配置统一基础设置、条件筛选、高级选项命名；监控和限速保留运行状态页。IYUU 的下载器/站点/体积归筛选，后处理和缓存归高级；重命名排除目录、校验跳过与超时等按职责分开。自动删除匹配条件归筛选，逐规则删除动作、连续有效采样和正式确认归高级，两个区块使用同一草稿。
- `AutoDeletePane.vue` 的执行记录表及普通历史请求限定 `mode=history`；配置中的明确正式确认仍独立读取用户选择的暂停证据，不把该确认清单当普通历史表。
- 自动删除/同步删除配置首次访问才挂载，之后用 v-show 保留草稿。自动删除 active=false 时停止页面轮询、关闭旧确认框；切换实例仍使旧请求失效。
- 配置底部保存先处理未保存的自动删除草稿，检查成功及仍无后续编辑后才发宿主整体配置保存；异步失败不关闭页面或覆盖草稿。
- `frontend-layout.test.cjs` 挂载实际组件和完整模板，检查八条链路/十模块、详情专属记录、分类、往返草稿以及整体保存联动；不等同于浏览器布局验收。

- 详情页与配置页在权限核验中保持静默，管理操作仍禁用；只有明确拒绝或核验失败才显示提示与重试，不以隐藏提示代替权限判断。

## 辅种记录

- 杜比通过宿主首页列表取得本站有效下载票据，下载编号始终固定为 IYUU 目标。列表获取失败或没有有效票据时，记录对应失败原因。查询和下载均经过站点预算及停止代次核验，票据仅在本次请求中使用。下载后按种子的原始 `info_hash` 核验 IYUU 目标，匹配后才入种。
- 标签默认值使用 `🏠` 站点前缀、`🏅` 官种前缀、`⏩转种` 和 `🌱铺种`。显式自定义配置保留。

- 详情页 `ReseedTask.vue` 复用 `HistoryRow.vue` 与共享历史样式；按上海日期显示轮次，仍以 task_id 查询。桌面端单列展示短原因和重试档位，窄屏换行。整轮统计使用 breakdown，联动筛选使用独立计数和 reason_label、retry_tier，不拆解中文摘要；旧版 reason 与 reason_groups 保持兼容。轮次选择、结果筛选和服务端分页仅读本实例存储，不请求站点或下载器。
- 五个详情历史页共用 `HistoryPanel.vue`，记录滚动区和分页条独立占位。 `historyPagination.js` 管理每页 15 条、确认页码、末页回退及过期回包。辅种换页只获取所选轮次的结果页，刷新和现有轮询更新轮次清单。
- 当前轮次沿用 `reseed_task/reseed_result_*`，新轮启动前先归档旧页，成功后才替换当前任务；独立 `reseed_history_index/reseed_history_*` 保留 30 天、含当前最多 100 轮。裁剪只触及新归档和回执键。
- 布尔接口保持兼容，候选通过 ContextVar 附带明确处理阶段与原因。失败、未知提交、正常跳过分别记录；旧模糊结果显示待核实。读取和写入均隐藏认证 URL、Cookie 与 token 等字段。
- 原 pending 和 Pieces 校验队列附带原轮次 ID，后续回执只更新该轮；没有轮次的旧 pending 不猜关联。已添加仅证明提交／后处理，只有真实校验回执才显示校验完成。轮次状态保留执行时结论，结果分类包含后续确认。

## 当前开发边界

本节只说明插件的安全和数据边界，不授予操作权限。V3 插件后端、Vue 配置页、产物和相关测试
按当前任务已批准的范围修改。

- 上传限速默认关闭；MP 运行态验收时不得对真实下载器执行限速写入。
- 不执行真实种子删除、转移或标签清理；同步删除实施测试只使用隔离替身，生产接管需单独回读配置与运行日志。
- V3 `plugin_version`、`plugin.json`、`package.v3.json` 与当前 history 保持一致；具体周期版号按项目预检确定，V2 源码与元数据保持原样。
- 标签补全先扫描预览，执行时回读任务并复核来源；站点标签依 tracker/站点映射，转种标签依已完成转移记录，IYUU 标签依种子 hash 的母种与目标下载器历史。只追加缺失标签，不重命名、不转移/辅种、不清除现有标签；无法确认来源的任务不补转种或 IYUU 标签。
- 转移批次在停止和重新初始化后失效；已创建目标而未收尾的任务以 `stopped_after_add` 记录，保留源任务，下次继续后处理并避免重复添加。
- 推送、合并和发布须取得当前任务的明确授权。历史阶段的许可和临时限制不自动沿用。
- 普通 `stop_service()` 只停止协调 worker，下载器保留最后写入值；只有明确停用上传限速时才按 compare-and-set 恢复。

## 如何阅读阶段记录

以下带日期的记录只描述当时的实现和验证。版号、API 数量、测试数字和部署安排不代表当前状态。
接续时核对目标版本源码、Git 状态和运行证据；不能因为记录更新就推翻既有安全边界，也不能用源码或构建通过代替实际入种或删种验收。

## 2026-11-24 辅助铺种

- 用户确认 IYUU 为主、Pieces 为辅。`service/reseed.py` 负责 SDK 一次性任务、完整来源扫描、分站冷却、分批查询和分页回执；Pieces 只在 IYUU 成功查询后补查缺口，参与站点由 Passkey 行决定，旧 reseed_mode 不再生效。
- `service/pieces.py` 按 `站名:/查询路径,Passkey[,秒数]` 绑定启用的 MP 站点。查询只向该 HTTPS 源和自定义路径发 POST；不内置站点路径或按站名分流。普通凭据随 JSON 提交，开放令牌通过认证头，种子下载仍遵循各自协议。旧无路径行要求用户补写，错误只含行号和原因。配置编辑框默认不挂载明文输入控件。
- `iyuu.submit_verified_torrent` 为公共添加入口，记录 provider 并沿用既有 pending/history。Pieces 目标强制校验，`recheck.py` 保存校验回执，100% 后遵守自动开始开关。
- 总览 `cards.pieces` 仅从该实例的 `pieces_stats` 读取统计，不扫描种子历史或请求站点。提供配置/启用状态与当日成功、当日失败、全时段成功数；界面显示截至昨日累计。确认完成添加后处理才按 pending 的 provider 归属成功，包括恢复路径。明确失败与预览、跳过、未知回执分开。升级前没有来源拆分的 IYUU 汇总不迁移、不扣减。
- 保留受管理员权限保护的 `reseed/status|results|stop`，移除独立 start 路由。模块名称为 IYUU铺种，沿用原开关、Token、下载器、周期和“立即运行一次”；设置页不挂载运行记录组件，也不轮询结果。每轮默认最多新增 20 个任务；后台服务/API仍保留任务进度和分页结果用于非页面调用。
- 该阶段记录 API 总数为 44，当前路由以目标版本声明为准。真实校验结果与源码测试分别记录。

## 铺种查询恢复

- `reseed_scan_progress` 保存当前配置签名和各下载器最后已完成批次的 hash；固定排序使来源增删不依赖旧数组下标。仅正式不限来源扫描消费断点，预览与小范围试验隔离；未完成批次因停止、错误或提交上限保留供下次重查，完整一轮后重置。已完成下载器可跳过，不可达下载器不阻塞其他下载器且不会被标为完成。
- IYUU 查询仅对临时网络、服务端及响应格式错误有限重试，最多三次，等待受持久冷却与停止信号约束；认证和限流不盲重试，失败仍不扇出 Pieces。错误响应不会被当作空命中缓存。`query_retries`、`resumed`、`scan_pending` 为任务状态增量字段，旧状态按默认值兼容。
- 来源快照内已经完整存在的目标直接返回“目标任务已存在”，减少逐候选 RPC；未知目标仍通过原有提交意图、身份核验、未知提交占额和校验链。新增状态均经实例 `get_data/save_data` 管理，不写入配置或源码目录。
- 回归见 `test_reseed_runtime.py`；实际同步、reload 和外部站点成功率以当前任务报告为准，不由单测成功推导。

## 2026-11-17 自动删除与总览

先暂停调试，再确认当前规则与选定旧暂停清单，才允许正式处理。暂停后的零上传速度不作为新的低速样本；手动扫描沿用有效采样间隔，周期不被连点重置。

- `model/auto_delete.py` 声明条件、规则、设置、快照与结果；`service/auto_delete_matcher.py` 纯判断。
- `adapter/auto_delete.py` 读取原生 QB/TR 字段、同条 Tracker 和下载文件清单；缺失保持未知，外显 Tracker 凭据隐藏。
- `service/auto_delete.py` 负责配置修订、确认指纹、周期及 SDK 一次性扫描；`auto_delete_executor.py` 负责暂停、身份复核、删种、单文件删除及明确恢复。
- `storage/auto_delete_jobs.py` 独立详情/索引和保护归属；写入未确认关闭副作用准入，旧未决任务不自动重放。
- 协调层每批读取一次自动删除保护并生成索引，转种/辅种/校验避让，解除不覆盖同步删除保护。
- `service/overview.py` 复用已有诊断与计数，补校验队列、删除索引及标签设置。两处总览覆盖十个模块的生效门禁、运行与待处理状态。
- 自动删除 `config` GET/POST、preview/run/activate/release/stop POST，以及 status/history/job GET，共十条路由；全部认证，POST 管理操作受管理员保护。该阶段整体 API 总数为 38，不作当前计数。

## 2026-11-16 限速额度计算与摘要投影

- service/upload_limit_plan.py 只处理扫描快照的池准备、探测预算计算、需求收敛和额度计划；复用upload_allocator原算法。model/upload_plan.py的阶段结果只持有key、数值及池，不复制任务/服务图，不进入持久化状态。中间需求表由本轮拥有并原地细化，不改输入任务快照及持久记录。
- upload_limiter仍拥有探测计数/last_probe_keys更新，按原下载器顺序写回，保留错误中断时的部分状态边界。扫描context、恢复原值/人工修改判定、停止检查、合批RPC和最终保存边界不变。_build_pools/_build_summary旧私有入口继续兼容。
- service/upload_limit_summary.py只投影当前快照；下载器/站点/全局口径分别保留，单轮累计替代按下载器反复扫描全量任务。未受限任务仍计真实上传速率，宽限及残留记录不混成“已写入额度”；下载器顺序、站点排序、错误状态与字段不变。没有跨轮次缓存或回调协调层。
- 当时对比了同输入的新旧结果，并做了 1k/5k 任务的资源实验。纯计算和投影指标不换算成 NAS 总耗时或 RSS；当时的部署窗口和页面代验安排不再是待办。

## 2026-11-15 扫描与删除规划执行拆分

- model/upload_scan.py 声明单轮 UploadDownloaderContext；service/upload_limit_scan.py 只负责一次读取、全局上限协调和任务分类。宽限、恢复原值、分配与运行摘要复用相同快照，不将上下文写入持久状态。
- service/sync_delete_planner.py 承担只读规划；service/sync_delete_executor.py 按准备、断点复核、暂停避让、文件、种子、记录、完成分阶段；sync_delete 保留事件准入、排队和失败结算。旧函数出口继续兼容，计划版本与任务详情格式保持不变。
- 存储失败立即关闭当前删除执行器准入；后续通知不继续创建新任务详情。只有首次新事件受理前传入new_task语境，并确认queued、ID未索引及写前无详情。详情已确认、索引调用正常返回但独立回读明确未发布时，再核索引/避让引用及详情内容，仅撤回本次新详情并回读。写入或回读结果未知、引用出现、内容变化或补偿未确认时保留现场，不盲重试。任何失败均不准入、不输出受理成功、不凭孤立详情恢复删除。
- 已索引旧任务首次转存前先发布separate/legacy_fallback过渡摘要，再写详情和正式摘要。过渡详情缺失时读取旧记录，存在时读取它；损坏详情不回退。启动仅收敛已索引ID及其实际详情来源，移除过渡标记，不扫删孤立记录。已存在未确认独立详情的旧ID拒绝覆盖；既有独立任务更新、旧任务重试和队列满结算不进入新任务补偿。
- 原严格xfail已改为真正运行队列首次受理用例：20次逐次恢复执行器后的明确索引失败不累计详情。历史生产孤立记录与未知结果的主动清理仍排除；本次事务补偿在原存储优化/修复授权内，不与历史清理混同。
- 回归覆盖2000个历史会话锁回收及等待者强引用；6个拆分前后执行场景的操作、检查和保存快照一致。同输入耗时与 Python 峰值／保留内存是当时的实验结果，不换算 NAS 性能比例。

## 2026-11-15 剩余性能优化及职责拆分

- `service/upload_limit_apply.py` 按下载器与额度合批，最多100个hash/请求，未变化任务不写。QB逻辑零额度仍用1 B/s，TR保留KiB与启用标记。失败块分别记错误，保留待确认意图和原值，不盲目逐项重试；停用检查在块边界执行。
- `storage/sync_delete_jobs.py` 独立保存任务详情，以 sync_delete_job_index 摘要支持排序与准入；新任务或更新的旧任务保存到 sync_delete_job_record_<ID>。旧 sync_delete_jobs 只读兼容并保留，每次删除检查点继续逐任务保存和回读。
- 详情与索引是独立事务：任务未确认不准入队列或输出完成日志；重载时从已索引详情收敛摘要差异，不自动重放任务；正式独立详情缺失不回退陈旧历史，仅上述旧转存过渡允许回退。分页只读取当前页详情；裁剪先发布索引，失败副本保留。
- 存储格式降级须先在停止写入并备份后，由 DeleteJobStore.all() 导出最新完整状态到旧key并撤销新索引，再恢复旧源码。直接恢复源码会使旧版忽略新格式任务，禁止把升级前历史覆盖后来状态。
- `service/coordination.py` 集中共享锁、停止代次和避让索引；转种、辅种、校验直接依赖协调模块。sync_delete 原出口继续兼容。
- 回归：test_job_store.py 与 test_upload_limit_batches.py；实际检查点、恢复、旧清单和通知回归一并保留。未改动的Vue产物复用第一批构建。

## 2026-11-15 第一批性能优化

- 补刀候选筛选每轮只读取一次归档状态；执行每个任务前仍复核归档，管理员中途归档的任务不继续重命名。
- 新增下载事件使用宿主 QB/TR `get_torrents(ids=[hash])`，周期扫描仍读取完整列表。定向查询失败不降级为全量扫描，空结果和 API 错误继续区分。
- 转种、辅种及校验的协调批次把避让快照索引为下载器/hash/创建时间集合；嵌套调用结束恢复外层索引，下一批重新读取，维持新下载不受旧标记影响的语义。
- 详情页总览每次只请求 overview；其中包含的上传限速状态直接用于卡片和明细。后端复用诊断已计算的归档统计，保留切实例、离页和销毁后的旧回包保护。
- 性能及边界回归：`tests/v3/downloadmanagerlocal/test_performance_queries.py`、`test_frontend_api.py`。不调整限速分配和同步删除任务存储，也不减少删除检查点。

## 2026-11-12 Transmission 站点标签保留

- 站点标签是追加操作：TR `set_torrent_tag` 默认整组替换，必须传入目标回读的 `org_tags`；不要重新混入已按 `remainoldtag=false` 排除的源标签。
- 转种、IYUU 与重命名补刀共用 `service/site_tag.py`，站名已存在时继续幂等跳过。接口明确返回 `False` 时不记录成功；兼容旧 qB 宿主成功返回 `None`。
- 回归 `tests/v3/downloadmanagerlocal/test_site_tag.py` 使用宿主真实标签方法与内存 RPC，覆盖保留开关、两类下载器、前缀、幂等及写入失败，不操作真实下载器。

## 2026-11-06 同步删除集成

- `model/sync_delete.py`：配置默认值、路径边界和精简事件；`adapter/sync_delete.py`：历史查询、115 和本地文件身份核验、QB/TR 文件清单与任务控制；`service/sync_delete.py`：关联规划、持久队列、逐目标执行和失败恢复。
- `sync_delete_jobs` 保存当前实例的执行快照与历史；`sync_delete_blocks` 绑定下载器/hash/创建时间，阻止旧任务被校验或辅种重新启动。完成历史最多 1000 条、30 天，未解决记录受单独上限保护。
- 同步删除受理、开始、关联与完成写 INFO 日志，均带任务 ID 和媒体名称；重复事件不重复记受理，人工重试单独标注。完成状态持久化成功后才输出结果，区分已删除、已不存在、移除种子和暂停保留；日志不依赖结果通知开关，不输出 Webhook 原文。守护：`test_sync_delete_logging.py`。
- `deep.delete` 优先，`library.deleted` 仅自动兜底本地映射。旧 `sync_delete_library_deleted` 字段保留用于配置指纹兼容，不能控制受理范围。原生通知只认实际条目路径，STRM、网盘及包含网盘映射的父目录不参与兜底。旧 hash-only 入口必须解析到具体媒体范围。
- 两路通知按服务器、媒体身份、季集和路径范围合并，时间戳允许不同。复用队列的 2 秒等待，仅首次执行前可用神医清单替换原生通知。已开始、失败及重试任务不换源，终态沿用 120 秒去重。启动时从现有任务恢复去重信息，未决任务保留人工核验。守护：`test_sync_delete_event_scope.py`。
- 删除通知全部路径均在已配置映射外时直接忽略，不创建任务或失败历史。按目录边界匹配，不将 `strm-9kg` 视为 `strm` 子目录；已映射路径、映射根和混合版本清单继续交给原有完整规划校验，不截断事件路径。守护：`test_sync_delete_event_scope.py`。
- `/sync_delete/options`、`/sync_delete/history` 返回裸模型；`/sync_delete/preview`、`/sync_delete/retry`、`/sync_delete/dismiss` 返回标准 Response。写入操作验证管理员身份，重试只接受服务端任务 ID。
- 配置页分本地与 STRM 两组，目录使用全宽自动增高输入框，无批量/分列模式切换。网盘处理继续由 `sync_delete_cloud` 独立开关控制，填写或改动目录不会自动启用；三段、四段路径格式及后端关联规则保持兼容。
- 普通通知、手动预览、无记录强删入口从配置页移除；保存时将 `sync_delete_library_deleted`、`sync_delete_force_cloud` 置 false，并丢弃全空映射行。后端旧字段及诊断预览 API 继续兼容。源目录、保护目录收在默认折叠的“高级设置 · 删除范围”，折叠不清空配置或放宽边界。
- 新增宿主兼容例外：`DownloadHistoryOper.get_files_by_hash/get_files_by_fullpath/delete_file_by_fullpath/_stage_update` 和 `TransferHistoryOper.delete`。当前部署 v3.2.4 的查询 SDK 不覆盖下载文件状态及整理记录删除，故在 adapter 内按次创建 Oper，返回普通字典并不缓存 Session；不导入宿主 ORM Model。宿主提供等价稳定 SDK 后移除这些兼容调用。源删除事件保存 DownloadFiles 主键与字段快照，使用继承的 `_stage_update` 短事务只更新旧 ID 的 state，并回读；不调用按路径批量更新入口。宿主基线 `338687bee8ed288644e775e408536a5e556a6252` 已核验该方法，SQLite 集成回归覆盖同路径新行保护。缺少记录快照的历史任务不补抓新行。相关测试验证实体成功后才更新记录。
- 115 自动删除限定已核验的 P115Disk 3.0.3 提供方：直接 `StorageChain.list_files` 的异常返回 None，与空列表区分；不用普通 REST 的空数组判定不存在。从固定网盘根 ID 逐层目录回读，避免路径/文件 ID 缓存命中已移动目标。若提供方语义变化则重新核验。
- 转种、辅种批次和做种校验与同步删除使用实例互斥；IYUU 原有重叠触发跳过逻辑保留。配置修改/停用使旧执行器停止，重载未决任务留待重试，不自动执行删除。
- 核心流程参考神医媒体文件同步删除及 115 STRM 助手的使用方式；实现为下载中心原生模块，不依赖它们的数据空间或执行器。
- 云端映射向后兼容三段，允许第四段指定本地整理目录。仅按明确目录的相对路径桥接本地整理历史，禁止按标题猜测；存在副本时复核大小，副本已移走时要求历史大小与云端匹配。下载源开关控制本地整理副本清理，快照仍记录不存在状态，避免重试时误删新文件。回归入口：`test_sync_delete_local_bridge.py`。
- `sync_delete_cloud=false` 时三段和四段映射均禁止云端读写；第四段只核验本地副本与可信历史大小，映射后的云端路径仅用于关联比较，不伪造云端不存在快照。源文件、种子及记录开关继续独立生效，不等待或确认外部服务的网盘删除结果。守护：`test_sync_delete_cloud_handoff.py`；旧计划仍受配置指纹限制。

### 同周期审查修正

- 多媒体删除的相对文件名按各自关联种子链匹配，不能跨不相关下载任务扩展文件清单。
- 删除下载源和移除种子独立门禁；只移除种子不写下载文件已删除状态。完成后退出无其它保留关系的 IYUU 母种反查，暂停合集及并发新增关系继续保留。
- 旧任务重试前复验全部文件身份、已移除任务是否重建及新增整理引用；执行每个源文件操作前再次检查保留引用。
- 规划格式 `PLAN_VERSION=2` 拒绝重放升级前的旧清单，保留原进度与记录；不能把旧文件范围重新标记为新版本后继续执行。
- `coordinated` 在等待实例锁前捕获停止代次，支持有界等待和停止退出；校验读取回包后复验代次。下载器查询失败保留校验队列。
- 转移配置错误只关闭转移能力；空配置重置旧开关和认证字段。配置初始化复制输入，不回写调用者快照。
- 前端选项、重试请求分别维护归属。配置页排队操作在每次等待后核对原实例，详情页操作离开原页面后停止回写；取消请求不显示成业务失败。
- 守护用例：`tests/v3/downloadmanagerlocal/test_sync_delete_review.py`、`test_sync_delete_requests.py` 与 `test_frontend_api.py`。测试仅使用隔离替身和组件脚本，不执行真实删除。

## 2026-10-04 全局审查修复

- 转种目标查询失败、校验失败或源删除失败时保留 `stopped_after_add`，不会虚报完成。
- `iyuu_pending_postprocess` 保存辅种提交意图及已接收目标；下轮批次先恢复后处理，
  成功前不进入成功缓存。历史先于校验登记，后处理失败仍可同步清理实际目标。
- 恢复原名使用下载器运行服务；做种启动返回失败保留队列，错误次数逐轮持久化。
- 限速停用先确认配置保存成功，再停止协调和恢复原值。
- 保存路径按目录边界映射；配置草稿替换、实例切换与销毁使旧请求失效。
- 故障测试只使用模拟下载器与隔离存储；运行态同步/reload/API 证据单独记录。

## 2026-09-16 归档记录直接补刀

- 归档页桌面表格与手机卡片均按“补刀、恢复、删除”排列；补刀直接调用
  `retry_rename`，不会先调用恢复接口或清零失败次数。
- 单条补刀按重命名服务的实际结果返回成功或失败；重命名失败保留归档状态与原因。
- 操作后刷新归档列表，最后一页清空时回到有效页；请求期间阻止重复补刀和同条恢复、删除。
- 回归使用内存归档和 fake 下载器，不执行真实重命名或标签写入。

## 2026-09-16 IYUU 配置保护

- 当前 V3 宿主把插件配置存入 `plugininstance.config_data`；旧 `systemconfig`
  的 `plugin.<实例ID>` 已不是配置来源。
- IYUU 缓存写回使用当前实例的 `get_config()` / `update_config()`，保留业务设置和
  未知字段；读取异常或返回非字典时拒绝写入，不回退为空配置。
- 初始化显式传入的配置仍优先使用，合并缓存时复制字典，避免修改调用方快照。
- `tests/v3/downloadmanagerlocal/test_iyuu_config.py` 覆盖本体与分身的设置保留、
  读取失败禁止写入和初始化配置保护。

## 2026-08-14 MoviePilot V3 迁移

- 合同基线固定为 MoviePilot V3 commit
  `557cc0e2e3927b15c21de6796107cc037cae59e6`，测试通过
  `MOVIEPILOT_BACKEND_PATH` 指向该工作树。
- 媒体识别先使用宿主 `resolve_media_identity()` 校验完整
  `(media_source, media_id)`；半对、空白、非法来源与字符串 `"0"` 回退为仅按
  `meta/mtype` 识别，不再向通用链传 `tmdbid=`。
- 站点读取集中在 `adapter/moviepilot.py`，通过 V3 `SiteOper` 合并
  `SitesHelper` 模板与数据库凭据；不再读取 `SystemConfigKey.UserSite`。
- 20 条普通 JSON 路由均使用 `auth: "bear"` 和具体 Pydantic 模型。查询返回业务
  模型，操作返回 `schemas.Response[T]`，handler 不手写 envelope。
- Vue 注入客户端返回最终 `{success,message,data}`；`frontend/src/components/api.js`
  检查 `response.success` 后直接读取 `response.data`，轮询与批量请求传
  `feedback: "silent"`。
- 插件包内模块使用相对导入，不依赖源码预先安装到
  `app.plugins.downloadmanagerlocal`。
- V3 聚焦测试位于 `tests/v3/downloadmanagerlocal/`，与 V1/V2 同名包分进程运行；
  所有下载器写操作只使用 fake/mock，不连接真实下载器。

## 2026-08-12 上传限速周期

- 后端核心已拆分为 `model/upload_limit.py`、`adapter/upload_limit.py`、`service/upload_allocator.py`、`service/upload_limiter.py` 和 `service/upload_limit_worker.py`。
- 配置、生命周期、`DownloadAdded` 事件、总览 API 与 Vue 配置页已接入。
- qBittorrent 与 Transmission 均使用 fake client 做读写契约测试，不连接真实下载器。
- Vue 配置页包含基础设置、站点策略和运行状态，并已构建到 `dist/assets/`。
- 一级导航按运行链路将上传限速放在做种校验之后；运行状态中的“当前速率”表示实际上传流量，不是分配额度。
- 扫描站点只追加 `{limit_kib: 0}`，Vue 输入框默认显示为空；空值或 `0` 的站点、未知标签、无标签和多站点标签都不写单种限速，只受下载器全局上限约束。填写正数的站点进入受限池，多个受限站点等权并按实际上传需求共享下载器全局额度。
- 运行状态严格区分实时上传速率、下载器全局上限、站点合计上限和插件写入的站点额度；`allocated_kib` 不是实际吞吐或 Peer 能力证明。停用时状态 API 会清零上一周期的速率、额度和任务摘要。
- 当前周期只做本地 commit 与 MP 本地仓库默认关闭验收，不修改版本或发布元数据。

## 历史基线（2026-07-04）

2026-07-04 标准化收口后，`DownloadManagerLocal` 已按 MoviePilot 插件维护规范完成后端分层与运行态闭环验收，UI 源码和可见行为保持不变。

- 入口层：`__init__.py` 只维护 `_PluginBase` 契约、插件身份、配置生命周期、事件注册、扩展点声明和薄委托；配置页默认模型由 `utils/config.py` 统一构建。
- Controller 层：`controller/api.py` 维护 API route metadata，`controller/handlers.py` 维护 handler 调度和响应 shape。
- Service 层：`service/lifecycle.py`、`events.py`、`transfer.py`、`iyuu.py`、`rename.py`、`archive.py`、`site_tag.py`、`diagnostics.py`、`recheck.py` 等模块承载业务编排。
- Adapter 层：`adapter/moviepilot.py` 集中访问 MoviePilot 下载器、站点、系统配置、HTTP、TorrentHelper、下载历史和外部链接能力。
- SDK 导入：媒体身份使用 `app.sdk.media.resolve_media_identity`，站点模板使用
  `app.sdk.network.SitesHelper`，不再回退到宿主内部媒体或站点目录。
- 内部导入允许清单：仅保留
  `app.application.torrent.download.TorrentHelper`。原因是当前稳定 SDK 尚未导出
  TorrentHelper，插件仍需下载种子内容；2026-08-30 更新后的宿主已将该能力从
  `app.application.torrent` 包根迁入 `download` 子模块，旧的
  `app.services.torrent` 回退路径也已删除。实际运行态复核在同步/reload 阶段完成。
  2026-11-06 在实际 v3.2.4 宿主复核 SDK 仍无等价出口，已登记
  `.github/plugin-quality-exceptions.json`。SDK 提供等价出口后移除此例外；聚焦守护为
  `test_v3_internal_imports_match_symbol_allowlist` 与
  `test_torrent_download_adapter_preserves_host_contract`。
- 宿主数据访问例外（按 MoviePilot V3 `1f3d2b7f` 复核）：
  - 下载历史 hash 查询优先使用 `app.sdk.queries.list_download_history`，返回脱离 ORM 的
    `DownloadHistorySnapshot`；旧 V3 镜像缺少该 SDK 时才回退
    `DownloadHistoryOper.get_by_hash`，回退只为兼容旧宿主，不作为新路径。
  - `DownloadHistoryOper.get_hash_by_fullpath` 仅用于 `DownloadFiles` 的完整路径反查；
    当前稳定查询 SDK 没有文件级路径到 hash 的接口。宿主提供等价文件查询后移除。
  - `SiteOper` 用于读取已配置站点列表、优先级和域名记录；当前没有等价稳定 SDK，
    继续保留，待宿主提供站点查询 SDK 后迁移。
  - IYUU 缓存的 `SystemConfigOper` 例外已移除；当前实例配置统一通过插件基类
    `get_config()` / `update_config()` 读取和保存，不直接访问宿主配置表。
  - `UserOper` 用于读取管理员 Telegram 通知目标；当前没有等价稳定 SDK，继续保留，
    待宿主提供用户通知目标查询出口后迁移。
- 上传限速 Adapter：`adapter/upload_limit.py` 归一化 qBittorrent / Transmission 全局与单种上传设置，并负责读写和恢复。
- Model 层：`model/state.py` 集中维护持久化 key、IYUU 动态 key helper 和 dict 数据读写 helper，保持旧 key 后向兼容。
- 上传限速 Model：`model/upload_limit.py` 固定 schema、30 秒协调周期、下载器和站点状态 DTO。
- Utils 层：只保留无业务状态的解析、脱敏、路径、tracker、种子字段适配和配置默认值工厂等小工具。
- `modules/`：保留为兼容 shim；AST 扫描显示 `modules/*.py` 顶层 class/function 定义数均为 0，不再承载业务决策。
- 文档质量：public class/function/method 中文 docstring 缺口为 0；本轮新增或改动的 private helper 中文 docstring 缺口为 0。

## 2026-07-04 历史 V2 标准完成证据

以下执行账本只对应旧 V2 `3.2.4` 周期，不能作为当前 V3 周期的运行态证据：

- 计划：`docs/plans/2026-07-04-downloadmanagerlocal-plugin-standard-completion-phased-plan.md`
- 账本：`docs/plans/2026-07-04-downloadmanagerlocal-plugin-standard-completion-progress.json`
- 当时的静态测试、编译、MP 同步、reload、history 和 API 回读均属于旧 V2 实例。
- 当前 V3 周期按实际候选内容与目标实例单独验收，历史记录仅在输入未变化时复用。

## API 路由契约

`get_api()` 当前暴露以下路由，均为 Vue 前端调用，`auth` 必须保持 `bear`：

| path | methods | summary | handler |
| --- | --- | --- | --- |
| `/downloaders` | GET | 获取下载器列表 | `api_downloaders` |
| `/rename_history` | GET | 获取重命名历史 | `api_rename_history` |
| `/overview` | GET | 获取下载中心总览 | `api_overview` |
| `/reset_speed_monitor_baseline` | POST | 重置下载速度基准 | `api_reset_speed_monitor_baseline` |
| `/upload_limit_status` | GET | 获取上传限速状态 | `api_upload_limit_status` |
| `/upload_limit_reallocate` | POST | 立即重新分配上传额度 | `api_upload_limit_reallocate` |
| `/upload_limit_site_tags` | POST | 扫描上传限速站点标签 | `api_upload_limit_site_tags` |
| `/upload_limit_site_rules_update` | POST | 立即保存上传限速站点策略 | `api_upload_limit_site_rules_update` |
| `/upload_limit_disable_restore` | POST | 停用上传限速并恢复原值 | `api_upload_limit_disable_restore` |
| `/diagnostics` | GET | 获取诊断信息 | `api_diagnostics` |
| `/retry_renames` | POST | 一键补刀重命名 | `api_retry_renames` |
| `/retry_rename` | POST | 单条补刀重命名 | `api_retry_rename` |
| `/delete_rename_history` | POST | 删除重命名历史记录 | `api_delete_rename_history` |
| `/rename_archive` | GET | 获取补刀归档记录 | `api_rename_archive` |
| `/restore_rename_archive` | POST | 恢复补刀归档记录 | `api_restore_rename_archive` |
| `/delete_rename_archive` | POST | 删除补刀归档记录 | `api_delete_rename_archive` |
| `/recovery_torrent` | POST | 恢复种子原始名称 | `api_recovery_torrent` |
| `/sites` | GET | 获取站点列表（用于辅种站点选择） | `api_sites` |
| `/tag_cleanup_scan` | POST | 扫描下载器标签并清理临时标签 | `api_tag_cleanup_scan` |
| `/tag_cleanup_execute` | POST | 按扫描快照清理标签 | `api_tag_cleanup_execute` |
| `/tag_completion_scan` | POST | 提交可恢复下载器标签的扫描任务 | `api_tag_completion_scan` |
| `/tag_completion_execute` | POST | 提交按扫描快照执行的标签补全任务 | `api_tag_completion_execute` |
| `/tag_completion_task` | GET | 查询补全任务状态与进度 | `api_tag_completion_task` |
| `/tag_completion_result` | GET | 获取补全扫描或执行结果 | `api_tag_completion_result` |
| `/tag_completion_cancel` | POST | 请求停止补全任务 | `api_tag_completion_cancel` |

另有 `/sync_delete/options`、`/sync_delete/history`、`/sync_delete/preview`、
`/sync_delete/retry`、`/sync_delete/dismiss`，详见同步删除章节。各路由声明
bear 认证与响应模型；写入接口另要求管理员权限，操作接口显式返回
`schemas.Response[T]`。Vue helper 仅在顶层字段恰好为
`success/message/data` 且 `success` 为布尔值时解包；裸业务模型及带额外字段的
自定义 payload 原样返回。这样既符合当前 V3 动态路由合同，也兼容旧镜像曾经提供
的自动 envelope。

守护测试：

- `tests/v3/downloadmanagerlocal/test_v3_contract.py`

## 服务与事件

### 上传限速协调 worker

- `service/upload_limit_worker.py` 启用后立即执行一轮，此后每 30 秒协调一次；`DownloadAdded` 事件可提前唤醒。
- `service/upload_limiter.py` 每轮先写下载器全局上限；没有正数站点上限时不接管单种限速，有正数站点上限时再扫描已完成任务、识别新种宽限、聚合站点池、按站点合计上限和实际需求分配，并持久化最新状态。
- 首次启用和首次扫描的存量任务立即纳入管理，不进入宽限；后续新发现的已完成任务按 `max(completed_at, added_at)` 计算宽限。
- 宽限期间不写站点/单种额度，但仍受下载器总上传上限。
- 正数受限站点内部按实时上传和 Peer 信号估算各任务需求，并用轮换探测避免空闲任务长期占用额度；该探测只是单种额度分配的内部实现，不是用户可见的站点优先级，也不能作为真实吞吐能力的证明。
- 站点规则只接受唯一有效的 `{tag_siteprefix}站点名` 标签（默认前缀为 `🏠`）；空值或 `0` 规则、无标签、多个站点标签和未配置站点均不进入受限池，只受下载器全局上限约束。
- 站点硬上限跨所有受管下载器共享，下载器总上限分别独立生效。
- qBittorrent 同步普通与备用上传上限；Transmission 写 Session 上传上限。
- 运行中清空全部站点规则时，按 compare-and-set 恢复此前由插件写入的单种设置，同时继续保持下载器总上传上限。
- MP 或插件离线时下载器保留最后写入值；重新上线后从持久化状态继续协调。
- 运行期间插件分配覆盖单种手工值；若检测到用户后来手工修改，会更新恢复基线，明确停用时保留该新值。

### `DownloadAdded`

- 建立速度监控会话后唤醒速度 worker。
- 无论速度会话是否建立，都尝试唤醒上传限速 worker，以便新完成/新增任务尽快进入下一轮观测。

### `get_service()`

- `TorrentTransferFallback`
  - 条件：`_transfer_active` 且 `_transfer_fallback_enabled`
  - trigger：`interval`
  - func：`_fallback_transfer`
  - kwargs：`{"minutes": _transfer_fallback_interval_minutes}`

- `IYUUAutoSeed`
  - 条件：`_iyuu_enabled`、`_iyuu_cron`、`_iyuu_token`、`_iyuu_downloaders`
  - trigger：`CronTrigger.from_crontab(_iyuu_cron)`
  - func：`iyuu_auto_seed`
  - kwargs：`{}`

### `TransferComplete`

`on_transfer_complete()` 监听 `EventType.TransferComplete`：

- 插件转移功能未激活时直接返回。
- 事件下载器不匹配 `_fromdownloader` 时直接返回。
- 根据 `_delay_minutes` 保存每个 `download_hash` 的最早到期时间；缺少 hash 时按事件到期时间登记，同一种子的重复事件不顺延。
- 每个实例只排定一个最早到期的 date job；回调通过 `_delayed_transfer()` 串行执行，结束后接续其余到期时间，执行期间的新事件也会保留。
- 停止时清空延迟状态；回调携带停止代次，重载前的回调不能恢复新任务。长批次结束后仍执行已到期的接续任务，不受默认 misfire 宽限丢弃。
- 事件驱动和兜底扫描进入共享转移循环后，会按 qB `completion_on` 再次校验完成年龄；不足 `_delay_minutes` 的任务跳过，达到阈值后再转移。
- 手动“立即运行一次”不受自动入口延迟门禁影响；缺少 `completion_on` 时保持原有候选行为。

## 后端模块边界

- `controller/api.py`：API route metadata，保持 path/method/auth/summary 与 Vue 前端契约一致。
- `controller/handlers.py`：API handler 与响应 shape，不写核心业务编排。
- `model/auto_delete_policy.py`：自动删除规则、条件与确认依据的纯数据指纹；扫描、配置和执行层共用，不反向导入业务服务。
- `service/lifecycle.py`：配置初始化、一次性任务和 scheduler 生命周期编排。
- `service/events.py`：`TransferComplete` 事件过滤、延迟计算和 date job 注册。
- `service/transfer.py`：转移做种主流程、兜底扫描、转移后处理和补刀入口。
- `service/iyuu.py`：IYUU 下载器选择、辅种扫描、查询、下载链接解析、种子下载、缓存更新和后处理。
- `service/rename.py`：重命名模板、原始发布名候选、下载历史候选、补刀和单 hash 补刀。
- `service/archive.py`：失败分类、连续失败归档、恢复、删除、列表和统计。
- `service/recheck.py`：做种校验队列、后台线程、状态判断和超时判断。
- `service/reseed_state.py`：辅种实例任务锁与提交名额；IYUU 添加链和后台扫描共享同一锁，不相互导入编排器。
- `adapter/reseed.py`：读取下载器实际文件清单并核对辅种文件布局。
- `service/sync_delete_relations.py`：同步删除关系快照、关联节点展开与精确文件身份；源删除与媒体删除规划共用。
- `service/site_tag.py`：tracker 域名解析、站点标签写入、临时标签回收，以及可预览、可复核的历史标签补全。
- `service/upload_allocator.py`：纯逻辑额度分配、需求估算、站点共享硬上限和单种轮换探测。
- `service/upload_limiter.py`：上传限速扫描、分配、持久化、状态摘要和 compare-and-set 恢复。
- `service/upload_limit_worker.py`：30 秒常驻协调、事件唤醒和只停 worker 的离线保持语义。
- `service/diagnostics.py`：诊断数据构建。
- `modules/*.py`：兼容 shim，只重导出 service 实现；不得新增业务判断。
- `utils/config.py`：配置默认值工厂、启用状态、安全整数、转移/IYUU 活跃判定。
- `adapter/upload_limit.py`：qBittorrent / Transmission 全局与单种上传设置适配，不承载额度业务判断。
- `model/upload_limit.py`：上传限速 DTO、schema 和站点规则归一化。
- `utils/torrent_adapter.py`：qBittorrent 和 Transmission 的 hash、标签、分类、保存路径和大小适配。
- `utils/tag_cleanup.py`：临时标签归属判定和标签类型分类。
- `utils/name_cleaner.py`：发布名清洗、污染名检测和补刀 hash 收集。
- `utils/path.py`、`utils/tracker.py`、`utils/sensitive.py`：无状态工具函数。
- `utils/http.py`：查询、取种与 IYUU helper 共用的限流响应头解析；适配器不为此反调 service。
- `service/speed_actions.py`：识别并处理速度告警事件、二次确认与下载器动作；`speed_notification.py` 只负责通知与轻量回调协议。
- `iyuu_helper.py`：IYUU API 请求与响应解析。

## 持久化数据 key

通过 `_PluginBase.get_data()` / `save_data()` 读写：

- `rename_records`
  - 重命名历史，hash -> record。
  - `api_rename_history()`、`api_recovery_torrent()`、`save_rename_record()`、诊断和补刀逻辑使用。

- `rename_retry_state`
  - 补刀失败状态、归档状态、失败次数和原因。
  - `rename_archive.py` 管理，归档列表和历史过滤依赖该 key。

- `seed_recheck_queue`
  - 类属性 `_seed_recheck_queue_key` 当前值。
  - 做种校验队列，结构为下载器名 -> hash -> item。

- `iyuu_<source_hash>`
  - 某个母种 hash 的 IYUU 辅种历史。

- `iyuu_source_<seed_hash>`
  - 辅种 hash 到母种 hash 的反向映射。

- `upload_limit_state`
  - schema v1 的上传限速运行态，保存管理状态、下载器原始/最后写入设置、内部探测状态、单种原始/最后写入设置、宽限截止时间、失败计数和最近状态摘要；这些字段保持向后兼容，但不构成站点策略配置。

插件配置中还持久化 IYUU 缓存字段：

- `iyuu_permanent_error_caches`
- `iyuu_error_caches`
- `iyuu_success_caches`
- `iyuu_clearcache`

重构时必须保持这些 key 后向兼容，不得迁移或改名，除非先写兼容读取和回归测试。

## 关键配置字段

转移做种：

- `enabled`
- `transfer_enabled`
- `onlyonce`
- `delay_minutes`
- `transfer_fallback_enabled`
- `transfer_fallback_interval_minutes`
- `fromdownloader`
- `todownloader`
- `frompath`
- `topath`
- `fromtorrentpath`
- `deletesource`
- `deleteduplicate`
- `nolabels`
- `includelabels`
- `includecategory`
- `nopaths`
- `transferemptylabel`
- `add_torrent_tags`
- `remainoldcat`
- `remainoldtag`

重命名和标签：

- `rename_enabled`
- `rename_movie_format`
- `rename_tv_format`
- `rename_exclude_dirs`
- `tag_enabled`
- `tag_siteprefix`
- `tag_tracker_mappings_str` 只做未知域名的兜底：MP 原始域名与模板 ID 归属优先于自定义和内置映射。目录按扫描或执行批次读取，不跨批复用；青蛙 `tracker.qingwapt.org -> qingwapt.com` 内置。不能以未配置模板名或旧站名标签确认归属。

IYUU：

- `iyuu_enabled`
- `iyuu_cron`
- `iyuu_onlyonce`
- `iyuu_token`
- `iyuu_downloaders`
- `iyuu_auto_downloader`
- `iyuu_sites`
- `iyuu_nolabels`
- `iyuu_nopaths`
- `iyuu_size`
- `iyuu_auto_category`
- `iyuu_labelsafterseed`
- `iyuu_categoryafterseed`
- `iyuu_clearcache`

做种校验：

- `seed_autostart`
- `seed_skipverify`
- `seed_check_interval`
- `seed_max_wait_minutes`

速度监控：

- `speed_monitor_enabled`
- `speed_monitor_downloaders`
- `speed_monitor_mode`
- `speed_monitor_tolerance`
- `speed_monitor_min_samples`
- `speed_monitor_interval_seconds`
- `speed_monitor_grace_minutes`
- `speed_monitor_consecutive_abnormal_samples`
- `speed_monitor_manual_speed_bps`
- `speed_monitor_floor_speed_bps`
- `speed_monitor_exclude_categories`
- `speed_monitor_notify`：布尔值，默认开启并统一走插件分类。只有旧分类或缺少开关的配置沿用原通知行为；显式关闭优先。

上传限速：

- `upload_limit_enabled`：默认 `false`。
- `upload_limit_downloaders`：用户自定义选择的 qBittorrent / Transmission 实例；未选择的下载器不展示额度也不接管。
- `upload_limit_downloader_limits_kib`：每个受管下载器的正整数总上限，单位 KiB/s。
- `upload_limit_site_rules`：站点名到 `{limit_kib}`；正数表示该站点所有任务共享的合计上限，空值或 `0` 表示该站点不写单种限速，只受下载器全局上限约束。
- `upload_limit_grace_minutes`：站点策略模式的新种宽限，默认 30 分钟，0 表示完成后立即纳入单种分配。
- 扫描站点、清空策略和站点上限编辑会立即串行持久化 `upload_limit_site_rules`，不依赖插件配置页的整体保存；扫描新增站点默认保存为 `0`，前端显示为空。上述操作不直接触发额度重分配，用户点击“立即分配”时会先等待扫描和策略保存完成再执行，后台 worker 仍按 30 秒周期读取最新策略。

## 验证命令

V3 使用已核验的宿主 checkout、工作区共享测试解释器和已安装的 Node.js。执行前将 `MOVIEPILOT_BACKEND_PATH` 设为该宿主的绝对路径：

```powershell
Remove-Item Env:CONFIG_DIR -ErrorAction SilentlyContinue
$env:DB_TYPE = 'sqlite'
$pluginTestPython = 'D:\AIGC\All In Docker\MoviePilot\.venv-test\Scripts\python.exe'

& $pluginTestPython -m pytest tests/v3/downloadmanagerlocal -q
& $pluginTestPython -m compileall -q plugins.v3/downloadmanagerlocal
& $pluginTestPython .github/scripts/check_plugin_versions.py package.v3.json
npm --prefix plugins.v3/downloadmanagerlocal/frontend run build
git diff --check
```

批次完成后使用开发技能 `accept_local.py` 同步与必要本地安装，执行 `POST /api/v1/plugin/reload/DownloadManagerLocal`，再核对 history、installed、overview 和静态资产。浏览器验收由用户完成。

上传限速、重命名、标签、删除与下载器控制测试不得连接真实下载器；使用 pure
allocator、fake qBittorrent / Transmission adapter、fake lifecycle worker 和静态
Vue/API 契约完成验证。运行验收前必须先取得目标 MoviePilot 实例的 V3 版本证据；
文件同步、哈希、reload、history/API 与 Chrome 页面验收分别记录，不能互相替代。

## 已知环境注意事项

- Windows PATH 中的 `python` 指向 Microsoft Store alias，不可用于验证。
- 使用项目已核验的共享测试解释器及宿主 checkout；不以历史 bundled Python 安装记录判断当前环境。
- 直接 `python -m pytest tests/static/...` 会触发根 `tests/conftest.py` 的代际检查而失败；static 测试需使用 `--confcutdir=tests/static`。
- 正式 v1/v2 插件测试仍应遵守 `tests/run.py` 与 `tests/README.md`，不要把 static 测试入口误用于完整插件测试。

## 重构风险

- API 路由 path/method/auth/summary 改动会破坏现有 Vue 前端调用。
- 数据 key 改名会导致用户历史、归档、IYUU 缓存或做种队列丢失。
- `__init__.py` 包装方法删除过早会破坏现有模块对 plugin 对象的调用。
- 私有包装只有在所属仓库、动态调用、宿主注册与回归都确认无消费者后才清理；现用服务回调保留。`modules/`、`api.py` 和 `rename_archive.py` 的历史重导出继续保留兼容职责，不承载新业务。
- IYUU 下载链接和日志脱敏涉及外部站点差异，不能用真实网络调用做单测。
- 做种校验后台线程需要保持退出事件和锁语义，否则可能导致重复 worker 或无法停止。

## 2026-07-04 历史标准化收口记录

以下记录属于旧 V2 `3.2.4` 周期，仅用于追溯，不代表当前 V3 运行态：

- 当时完成后端拆层、docstring、静态守护和 MP 本地仓库验收。
- 当时的源码、索引和运行态 history 均指向 V2 `3.2.4`。
- 当前 V3 源码、索引和运行态必须按本文顶部的当前版本规则单独核验。

## 2026-08-29 V3.3.3 结构修正记录

本周期针对已发布 V3.3.2 的下载中心进行 V3.3.3 结构收紧：

- Vue 联邦 API helper 改为使用宿主注入的 `pluginId`，组件不再固定请求 `DownloadManagerLocal` 路径。
- 下载中心入口和 `IyuuHelper` 的可变队列、缓存、锁、事件和站点摘要改为实例所有，避免多实例相互污染。
- 新增 V3 测试命名空间引导和实例隔离合同；前端联邦产物已由当前源码重新构建。
- 上下文文档、测试路径和 V3.3.3 版本边界统一，未宣称尚未完成的 MP reload 或浏览器验收。

本周期已完成的实验室验证：

```powershell
$env:MOVIEPILOT_BACKEND_PATH = 'D:\AIGC\MoviePilot\.worktrees\agentrank-host-v3'
$nodeDir = 'C:\Users\ZhaoYu\AppData\Local\Logi\LogiPluginService\PluginHosts\node22\node'
$env:Path = "$nodeDir;$env:Path"
& 'D:\AIGC\MoviePilot\.venv-test\Scripts\python.exe' -m pytest --confcutdir=tests -q tests/v3/downloadmanagerlocal
```

- V3 下载中心聚焦测试：`176 passed`。
- 前端 `npm run build`：exit 0，产物为 `dist/assets/remoteEntry.js` 及对应 hash 资源。
- `git diff --check`：exit 0。

残余边界：

- 此历史周期记录未覆盖 MP 同步、目标实例 reload、history/API 与页面验收；当前 V3 reload 使用 POST，历史源码或构建结果不代表当前运行态已验收。
- IYUU 外部站点真实链路仍以目标实例配置和日志为准，实验室测试不替代生产站点实测。
- 未 push、merge 或发布；这些动作仍需用户明确确认。

## 管理权限

所有有副作用的HTTP路由由controller.security.require_admin统一保护，包括会自动清理标签的扫描。permissions接口只返回当前已认证用户的can_manage；前端禁用管理按钮，实际授权仍由服务端逐次检查。后台任务继续通过内部服务运行，不受HTTP依赖影响。

## issue #52 站点下载协议

- 猪猪与好学按规范域名使用宿主站点适配，不使用 IYUU 的旧 NexusPHP 下载模板或详情页回退。猪猪经 PiggoSpider.get_download_url 生成配方，编码配方交给 DownloadChain 的 `_get_torrent_content` 阶段解析，保留下载中心原有通知和错误处理，最终种子 GET 不带 Bearer 或 Cookie。
- IYUU 候选通过 MP 官方域名和已登记别名关联唯一已启用站点。模板决定编号直取、馒头宿主换票或目标详情页路径。详情页仅检查本站下载链接，最多四个候选。真实 torrent 的原始 info hash 必须与 IYUU 目标一致才交给共享提交入口。站点拒绝、限流及上游错误进入站点冷却，目标取种失败沿现有到期重试。
- 好学复用 FluxTorrentSpider：v3.2.6 使用 `_build_download_url`，后续公共 `get_download_url` 存在时优先使用。兼容依据为官方 v3.2.6 `44606a00448361e20f4131323b7c97d27a258b43`，SDK 提供按站内 ID 生成下载入口后移除直接 Spider 兼容调用。仅加载已识别站点的对应模块；旧宿主缺少模块时保持可重试失败，不转到错误网页协议。
- 下载配方的 Base64 前缀与 apikey 查询值均隐藏；换票失败、存取令牌失效、必读公告与限流进入可重试缓存。针对回归见 `tests/v3/downloadmanagerlocal/test_iyuu_native_download.py`，使用 v3.2.6 宿主及 HTTP 替身，不连接真实站点。
- `DownloadChain._get_torrent_content` 为已核验 v3.2.6 的内容阶段兼容调用，返回内容、目录、文件列表及错误；公共 `download_torrent` 会额外发送宿主失败通知，故不使用它。缺少内容阶段时返回可重试错误，不向二进制 helper 传编码配方。宿主提供稳定 SDK 的无通知内容接口后移除此兼容调用，对应真实宿主下载链回归验证 401 时没有额外通知。

## 停止、任务与转种身份维护

- 每个在途入口在查询前固定 `_transfer_stop_generation`，查询/识别返回后及调用后续子操作前复验；一次性回调携带登记代次。不能仅依赖新初始化会清除的 `_event`。
- 初始化失败统一停止已经创建的新资源；单项清理失败仍尝试其他组件；私有调度器退出不等待阻塞中的 RPC。真实在途请求不能强行撤销，已发出的请求仍需回读，不承诺瞬时消失或自动重放。
- 名称/标签使用 `coordinated(read_protection=False)` 共享互斥，不为每个非破坏性操作读取删除保护表。转种、铺种、校验和删除保留默认保护快照；不得为它们关闭保护读取。
- 标签清理重新检查活动标签和管理锚点；TR 单批最多 100 个目标，并在每个写入前响应停止。确认关联集合一次建立，不在每个目标上重复创建全量集合。
- 转种按原始 `info` 字节计算 v1/v2 身份，补 Tracker 不重编码 `info`、不写共享 hash 临时文件；异常内容或不匹配的添加回执不能进入后处理及删源。
- 补标签请求历史保留内容摘要，但不保证历史大结果都保留；只有当前任务和最近有效扫描显示结果可用。损坏的任务/请求数据拒绝覆盖，旧任务不得发布新任务的结果文件。
- 每轮显式 `CONFIG_DIR` 使用新的任务归档子目录。引导尊重该目录，重复使用会保留旧夹具行；不靠改业务或删真实库修测试。
- 回归入口为 `tests/v3/downloadmanagerlocal/test_runtime_audit.py`；运行态、真实 PT/删种、浏览器及纯分页基准分层记录，不用模拟成功替代现场成功。

## 失败缓存自动重试

IYUU 辅种 → 高级选项提供自动到期重试，默认开启：临时失败保留 24 小时，永久失败保留 7 天。每次正式辅种开始时释放到期失败项，随原扫描进度重试，不重置断点、不绕过站点冷却；成功缓存和目标任务查重保留。旧缓存没有时间，首次正式运行时起算，重载不重新计时。关闭开关会暂停自动释放；手动清除缓存会同时清除失败时间。


## 2026-12-06 后端资源优化与排除项

用户明确排除总览摘要优化：`service/diagnostics.py` 的统计缓存及总览响应保持原实现。本条仅作内部维护记录，不增加用户界面提示。

- IYUU 运行缓存使用保持列表/JSON 合同的成员索引，失败时间增量维护；配置替换、清除、到期与淘汰同步索引。
- 辅种结果位置索引只持分组字节，任务与回执修订后重建；普通翻页按需读取详情，原始结果/回执键与缺页失败语义保持。
- 重命名历史新增 `rename_history_page_index` 与 `rename_history_page_<N>` 派生分页副本，原 `rename_records` 始终是真源并保留完整记录。发布前标记索引未就绪，中断回退原记录；启动比较真源指纹，旧代码写入后重新建索引。未引用页在索引发布后才能清理。降级旧源码仍读取真源，不以派生副本覆盖旧历史。
- 转种来源列表读取移出共享操作锁，候选筛选与逐任务执行分离；提交、后处理及删源继续互斥。后台资源先发停止信号，再共用总等待预算；超时后仍保留旧线程引用与代次隔离。
- 标签补全和辅种已接收目标后处理分别有独立服务，入口显式传入适配依赖，不反向导入入口。
- 速度采样在 QB 原生能力可用时发现未完成任务并定向读取已跟踪任务；完成/消失/绑定变化与错误恢复保持。兼容读取仅在归一化前排除明确完成且未跟踪的任务，未知字段保留。旧辅种文件反查仅在本批缓存，结束即释放。

性能数字属于任务合成实验，不能当 NAS 吞吐或 RSS 结论；运行加载和真实业务场景另验。

速度会话的 JSON 数据模型归 `model/speed_monitor.py`，原 service 导出保留同一类身份；取种内容验证与提交编排分离，回执与停止合同保持。
