<script setup>
import './form-layout.css'
import './ui-standard-2.css'
import { reactive, ref, computed, watch, onMounted, onBeforeUnmount, useId } from 'vue'
import { getPluginApi, postPluginJsonApi, isApiRequestCancellation, getManagementPermission } from './api'
import SyncDeletePane from './SyncDeletePane.vue'
import AutoDeletePane from './AutoDeletePane.vue'
import UploadLimitPane from './UploadLimitPane.vue'
import SpeedMonitorPane from './SpeedMonitorPane.vue'
import TagToolsPane from './TagToolsPane.vue'
import MultiSelectSelection from './MultiSelectSelection.vue'
import { moduleOverviewStatus } from './overviewStatus'
import { takeModuleSettingsRequest } from './transferSettings'

const props = defineProps({
  hostSdk: { type: Object, default: null },
  api: { type: [Object, Function], default: null },
  initialConfig: { type: Object, default: () => ({}) },
  pluginId: { type: String, default: 'DownloadManagerLocal' },
  sourcePluginId: { type: String, default: 'DownloadManagerLocal' },
  show_switch: { type: Boolean, default: true },
})

const canManage = ref(false)
const permissionError = ref('')
const permissionStatus = ref('loading')


const emit = defineEmits(['close', 'switch', 'layout'])
const controlId = useId()
const resourceLoading = ref(false)
const refreshingOverview = ref(false)
let overviewRequest = 0
const getApi = (path, options = {}) => getPluginApi(props.api, props.pluginId, path, options)
const postJsonApi = (path, payload = {}, options = {}) => postPluginJsonApi(props.api, props.pluginId, path, payload, options)

const form = reactive({})
const editingPiecesCredentials = ref(false)
const piecesGuideExpanded = ref(false)
const showIYUUToken = ref(false)
const iyuuTokenInput = computed({
  get: () => canManage.value ? form.iyuu_token : '',
  set: value => { if (canManage.value) form.iyuu_token = value },
})
const saving = ref(false)
const configHydrationLoading = ref(false)
const configHydrationError = ref('')
const iyuuSubmitting = ref(false)
const iyuuMessage = ref('')
const iyuuProblem = ref(false)
const savedIYUUDraft = ref({})
const transferStatus = ref(null)
const savedTransferDraft = ref(null)
const transferSubmitting = ref(false)
const transferStatusLoading = ref(false)
const transferMessage = ref('')
const transferProblem = ref(false)
let transferStatusRequest = 0
let transferStatusTimer = null
const saveNotice = ref('')
const saveProblem = ref(false)
const savedDraft = ref({})
let resourceVersion = 0
let configMounted = false
const activeMain = ref('overview')
const activeSub = ref('overview')
const downloaderItems = ref([])
const downloaderRequest = ref(null)
const siteItems = ref([])
const overview = ref(null)
const autoDeletePane = ref(null)
const autoDeleteVisited = ref(false)
const syncDeleteVisited = ref(false)
const reviewDialog = ref(false)
const reviewPane = ref(null)
const uploadPane = ref(null)
const monitorPane = ref(null)
const tagPane = ref(null)
const uploadVisited = ref(false)
const monitorVisited = ref(false)
const tagVisited = ref(false)
const paneRevision = ref(0)
let configDraftRevision = 0
let configDisposed = false
let configHydrationController = null

function cancelConfigHydration() {
  configHydrationController?.abort()
  configHydrationController = null
}

function configRequestScope() {
  const revision = configDraftRevision
  const pluginId = props.pluginId
  const api = props.api
  return () => !configDisposed && !configHydrationController?.signal.aborted && revision === configDraftRevision
    && pluginId === props.pluginId && api === props.api
}

function resetConfigRequests() {
  cancelConfigHydration()
  configHydrationLoading.value = false
  configHydrationError.value = ''
  stopTransferStatusPolling()
  transferStatusRequest++
  transferStatus.value = null
  savedTransferDraft.value = null
  transferSubmitting.value = false
  transferStatusLoading.value = false
  transferMessage.value = ''
  transferProblem.value = false
  editingPiecesCredentials.value = false
  piecesGuideExpanded.value = false
  showIYUUToken.value = false
  refreshingOverview.value = false
  overviewRequest += 1
  saving.value = false
  iyuuSubmitting.value = false
  iyuuMessage.value = ''
  iyuuProblem.value = false
  saveNotice.value = ''
  reviewDialog.value = false
  paneRevision.value++
}

async function refreshOverview() {
  const owns = configRequestScope()
  const request = ++overviewRequest
  refreshingOverview.value = true
  try {
    const response = await getApi('overview')
    if (owns() && request === overviewRequest && (response?.code === 0 || response?.cards)) overview.value = response
  } finally {
    if (owns() && request === overviewRequest) refreshingOverview.value = false
  }
}

function closeReview() {
  reviewDialog.value = false
  void refreshOverview().catch(() => {})
}

async function loadConfigResources() {
  const { api, pluginId } = props
  const version = ++resourceVersion
  const owns = () => !configDisposed && api === props.api && pluginId === props.pluginId && version === resourceVersion
  const overviewTicket = ++overviewRequest
  resourceLoading.value = true
  const requests = []
  for (const [path, target] of [['downloaders', downloaderItems], ['sites', siteItems], ['overview', overview]]) {
    const pending = getApi(path, { feedback: 'silent' })
    if (path === 'downloaders') downloaderRequest.value = pending
    requests.push(pending.then(value => {
      if (owns() && value && (path !== 'overview' || overviewTicket === overviewRequest)) target.value = value
    }).catch(error => {
      if (owns() && !isApiRequestCancellation(error)) console.error('读取配置页数据失败', path, error)
    }))
  }
  await Promise.allSettled(requests)
  if (owns()) resourceLoading.value = false
}
onMounted(() => {
  const settingsModule = takeModuleSettingsRequest(props.pluginId)
  if (settingsModule) selectMain(settingsModule)
  emit('layout', { maxWidth: '76rem' })
  configMounted = true
  loadConfigResources()
  void hydrateStoredConfig()
})

const defaults = {
  sync_delete_mv_enabled: false, sync_delete_mv_host: '', sync_delete_mv_api_key: '',
  sync_delete_enabled: false, sync_delete_servers: [], sync_delete_local_paths: '',
  sync_delete_cloud_paths: '', sync_delete_storage: '115网盘Plus', sync_delete_source_paths: '',
  sync_delete_source_aliases: '',
  sync_delete_exclude_paths: '', sync_delete_source: true, sync_delete_torrents: true,
  sync_delete_cloud: true, sync_delete_records: true, sync_delete_force_cloud: false,
  sync_delete_notify: true, sync_delete_library_deleted: false,
  enabled: false, transfer_enabled: true, delay_minutes: 25, onlyonce: false, notify: false,
  transfer_fallback_enabled: true, transfer_fallback_interval_minutes: 60,
  fromdownloader: '', todownloader: '', frompath: '', topath: '',
  fromtorrentpath: '', nopaths: '', nolabels: '', includelabels: '', includecategory: '',
  transferemptylabel: false, add_torrent_tags: '⏩转种',
  deletesource: false, deleteduplicate: false,
  remainoldcat: false, remainoldtag: false,
  rename_enabled: true,
  rename_movie_format: '[ {{ title }}{% if year %} ({{ year }}){% endif %} ] - {{original_name}}',
  rename_tv_format: '[ {{ title }}{% if year %} ({{ year }}){% endif %}{% if season_episode %} - {{season_episode}}{% endif %} ] - {{original_name}}',
  rename_exclude_dirs: '',
  tag_enabled: true, tag_siteprefix: '🏠', tag_tracker_mappings_str: '',
  tag_official_enabled: false, tag_official_prefix: '🏅',
  tag_official_mappings: [
    '观众:Audies|ADE|ADWeb|ADAudio|ADeBook|ADMusic', '憨憨:HHWEB', '青蛙:FROG|FROGE|FROGWeb|CatEDU',
    '我堡:OurBits|OurTV', '猫站:PTerWEB|PTer|PTerMV|PTerTV', '高清杜比:QHstudIo|Dream', '朋友:FRDS',
    '猪猪:PigoWeb|PigoHD|PigoNF|PigoAD', 'Sunny:Sunny', '馒头:MTeam|MWEB',
  ].join('\n'),
  iyuu_enabled: false, iyuu_notify: true, iyuu_cron: '', iyuu_onlyonce: false,
  iyuu_token: '', iyuu_downloaders: [], iyuu_auto_downloader: '',
  pieces_site_keys: '',
  pieces_torrent_paths: '', reseed_max_additions: 20,
  iyuu_sites: [], iyuu_nolabels: '', iyuu_nopaths: '',
  iyuu_size: 0, iyuu_auto_category: false,
  iyuu_labelsafterseed: '已整理,🌱铺种', iyuu_categoryafterseed: '',
  iyuu_clearcache: false, iyuu_clear_failures: false,
  iyuu_retry_failed: true, iyuu_retry_hours: 24, iyuu_second_retry_days: 3,
  iyuu_permanent_retry_days: 7, iyuu_fourth_retry_days: 30,
  seed_autostart: true, seed_skipverify: false,
  seed_check_interval: 60, seed_max_wait_minutes: 120,
  speed_monitor_enabled: false, speed_monitor_downloaders: [], speed_monitor_mode: 'auto',
  speed_monitor_exclude_categories: '',
  speed_monitor_tolerance: 1.5, speed_monitor_min_samples: 5,
  speed_monitor_interval_seconds: 30, speed_monitor_grace_minutes: 10,
  speed_monitor_consecutive_abnormal_samples: 2,
  speed_monitor_manual_speed_bps: {}, speed_monitor_floor_speed_bps: {},
  speed_monitor_notify: true,
  upload_limit_enabled: false, upload_limit_downloaders: [],
  upload_limit_downloader_limits_kib: {}, upload_limit_site_rules: {},
  upload_limit_grace_minutes: 30,
}

const transferConfigKeys = [
  'enabled', 'transfer_enabled', 'notify', 'onlyonce', 'delay_minutes',
  'transfer_fallback_enabled', 'transfer_fallback_interval_minutes',
  'fromdownloader', 'todownloader', 'frompath', 'topath', 'fromtorrentpath',
  'deletesource', 'deleteduplicate', 'nolabels', 'includelabels', 'includecategory',
  'nopaths', 'transferemptylabel', 'add_torrent_tags', 'remainoldcat', 'remainoldtag',
  ...Object.keys(defaults).filter(key => /^(rename_|tag_|seed_)/.test(key)),
]
const transferDraftDirty = computed(() => savedTransferDraft.value !== null
  && transferConfigKeys.some(key => JSON.stringify(form[key]) !== JSON.stringify(savedTransferDraft.value[key])))
const transferBusy = computed(() => ['queued', 'running', 'stopping'].includes(transferStatus.value?.state))
const transferRunDisabledReason = computed(() => {
  if (!canManage.value) return '需要管理员权限'
  if (saving.value) return '正在保存配置'
  if (transferSubmitting.value || transferBusy.value) return '转移任务已在受理或运行中'
  if (transferStatusLoading.value || savedTransferDraft.value === null || !transferStatus.value) return '等待核验已保存配置与运行状态'
  if (transferDraftDirty.value) return '转移相关设置有未保存修改，请先保存配置'
  if (!transferStatus.value.ready) return transferStatus.value.message || '已保存配置尚不可运行'
  return ''
})
function stopTransferStatusPolling() {
  if (transferStatusTimer !== null) clearInterval(transferStatusTimer)
  transferStatusTimer = null
}

function syncTransferStatusPolling() {
  stopTransferStatusPolling()
  if (!configDisposed && activeMain.value === 'transfer' && activeSub.value === 'basic' && transferBusy.value) {
    transferStatusTimer = setInterval(() => { void loadTransferStatus() }, 2000)
  }
}

function validTransferStatus(value) {
  return value && ['idle', 'queued', 'running', 'stopping', 'stopped', 'failed', 'disabled', 'blocked'].includes(value.state)
    && typeof value.ready === 'boolean' && typeof value.plugin_enabled === 'boolean'
    && typeof value.transfer_enabled === 'boolean' && typeof value.task_id === 'string' && typeof value.message === 'string'
}

async function loadTransferStatus(includeConfig = false) {
  if (transferSubmitting.value || transferStatusLoading.value) return
  const owns = configRequestScope()
  const request = ++transferStatusRequest
  transferStatusLoading.value = true
  try {
    const [status, stored] = await Promise.all([
      getApi('transfer/status', { feedback: 'silent' }),
      includeConfig ? readStoredConfig() : Promise.resolve(null),
    ])
    if (!owns() || request !== transferStatusRequest) return
    if (!validTransferStatus(status)) throw new Error('转移状态返回格式无效')
    transferStatus.value = status
    if (stored) savedTransferDraft.value = configurationDraft(stored)
    transferMessage.value = status.message
    transferProblem.value = status.state === 'failed'
  } catch (error) {
    if (!owns() || request !== transferStatusRequest || isApiRequestCancellation(error)) return
    transferStatus.value = null
    transferMessage.value = '无法核验转移运行状态，请重新检查'
    transferProblem.value = true
  } finally {
    if (owns() && request === transferStatusRequest) {
      transferStatusLoading.value = false
      syncTransferStatusPolling()
    }
  }
}

async function runTransferOnce() {
  if (transferRunDisabledReason.value) return
  const owns = configRequestScope()
  const { api, pluginId } = props
  const request = ++transferStatusRequest
  stopTransferStatusPolling()
  transferSubmitting.value = true
  transferMessage.value = ''
  transferProblem.value = false
  try {
    const status = await postPluginJsonApi(api, pluginId, 'transfer/run', {}, { feedback: 'silent' })
    if (!owns() || request !== transferStatusRequest) return
    if (!validTransferStatus(status)) throw new Error('宿主未返回明确的任务受理状态')
    transferStatus.value = status
    transferMessage.value = status.message
  } catch (error) {
    if (!owns() || request !== transferStatusRequest || isApiRequestCancellation(error)) return
    transferProblem.value = true
    transferMessage.value = error?.response?.data?.detail || error?.message || '单次任务受理未确认，请检查运行状态'
  } finally {
    if (owns() && request === transferStatusRequest) {
      transferSubmitting.value = false
      syncTransferStatusPolling()
    }
  }
}

watch([activeMain, activeSub], () => {
  stopTransferStatusPolling()
  if (activeMain.value === 'transfer' && activeSub.value === 'basic') void loadTransferStatus(true)
}, { flush: 'post' })
onBeforeUnmount(() => { transferStatusRequest++; stopTransferStatusPolling() })

const mainTabs = [
  { key: 'overview', title: '运行总览', icon: 'mdi-view-dashboard-outline', desc: '查看下载中心各模块的完整运行链路。' },
  { key: 'monitor', title: '速度监控', icon: 'mdi-speedometer', desc: '按下载器建立稳健基准，识别未在预计时间内完成的下载任务。' },
  { key: 'transfer', title: '转移做种', icon: 'mdi-transfer', desc: '监听下载完成事件，延迟后自动转移做种到目标下载器。' },
  { key: 'iyuu', title: 'IYUU 辅种', icon: 'mdi-seed-plus', desc: '优先通过 IYUU 匹配，Pieces 按已配置站点补查缺口。' },
  { key: 'rename', title: '命名补刀', icon: 'mdi-rename-box', desc: '转移后自动根据 TMDB 信息命名种子，并支持失败补刀。' },
  { key: 'tag', title: '站点标签', icon: 'mdi-tag-multiple', desc: '转移后自动根据 tracker 域名打站点标签。' },
  { key: 'seed', title: '做种校验', icon: 'mdi-check-circle-outline', desc: '统一控制跳过校验和自动开始做种，按需触发。' },
  { key: 'sync_delete', title: '同步删除', icon: 'mdi-delete-outline', desc: '接收 神医助手深度删除通知，同步清理媒体、源文件和本插件关联种子。' },
  { key: 'auto_delete', title: '自动删除', icon: 'mdi-delete-clock-outline', desc: '按规则先暂停调试，确认后自动删种；支持一个或多个下载器。' },
  { key: 'upload', title: '上传限速', icon: 'mdi-upload-network-outline', desc: '设置下载器全局上传上限，并按需限制指定站点的合计上传速度。' },
]
const navigationGroups = [
  { title: '', keys: ['overview'] },
  { title: '自动化链路', keys: ['transfer', 'rename', 'tag', 'seed', 'iyuu'] },
  { title: '速率调控', keys: ['monitor', 'upload'] },
  { title: '清理维护', keys: ['sync_delete', 'auto_delete'] },
].map(group => ({ ...group, items: group.keys.map(key => mainTabs.find(item => item.key === key)) }))
const moduleSettings = {
  transfer: 'transfer_enabled', iyuu: 'iyuu_enabled', rename: 'rename_enabled',
  tag: 'tag_enabled', seed: 'seed_autostart', monitor: 'speed_monitor_enabled',
  upload: 'upload_limit_enabled', sync_delete: 'sync_delete_enabled', auto_delete: 'auto_delete_enabled',
}
const overviewModules = computed(() => navigationGroups.flatMap(group => group.items)
  .filter(item => item.key !== 'overview').map(item => {
    const runtime = overview.value?.modules?.find(module => module.key === item.key)
    const setting = moduleSettings[item.key]
    const configured = item.key === 'seed' || Boolean(form[setting] || (item.key === 'tag' && form.tag_official_enabled))
    const prefixes = item.key === 'monitor' ? ['speed_monitor_']
      : item.key === 'upload' ? ['upload_limit_'] : item.key === 'iyuu' ? ['iyuu_', 'pieces_', 'reseed_'] : [item.key + '_']
    const keys = item.key === 'transfer' ? transferConfigKeys : Object.keys(form).filter(key => prefixes.some(prefix => key.startsWith(prefix)))
    const draftChanged = form.enabled !== savedDraft.value.enabled || keys.some(key => JSON.stringify(form[key]) !== JSON.stringify(savedDraft.value[key]))
      || (item.key === 'auto_delete' && autoDeletePane.value?.dirty)
      || (item.key === 'upload' && uploadPane.value?.dirty)
    const pending = Number(runtime?.pending || 0)
    const state = draftChanged ? 'draft' : runtime?.state || (form.enabled && configured ? 'ready' : 'disabled')
    const status = moduleOverviewStatus(state, pending)
    return { ...item, status, pending,
      detail: draftChanged ? '配置草稿待保存，运行状态以已生效配置为准。' : runtime?.detail || item.desc }
  }))
const subTabs = {
  auto_delete: [
    { key: 'auto_delete_basic', title: '基础设置', icon: 'mdi-tune-variant' },
    { key: 'auto_delete_filter', title: '删种规则', icon: 'mdi-filter-variant' },
    { key: 'auto_delete_advanced', title: '高级选项', icon: 'mdi-tune' },
  ],
  sync_delete: [
    { key: 'sync_delete_basic', title: '基础设置', icon: 'mdi-tune-variant' },
    { key: 'sync_delete_filter', title: '路径映射', icon: 'mdi-filter-variant' },
  ],
  overview: [{ key: 'overview', title: '运行总览', icon: 'mdi-view-dashboard-outline' }],
  upload: [
    { key: 'upload_basic', title: '基础设置', icon: 'mdi-tune-variant' },
    { key: 'upload_filter', title: '站点策略', icon: 'mdi-filter-variant' },
    { key: 'upload_status', title: '运行状态', icon: 'mdi-pulse' },
  ],
  monitor: [
    { key: 'monitor_basic', title: '基础设置', icon: 'mdi-tune-variant' },
    { key: 'monitor_filter', title: '条件筛选', icon: 'mdi-filter-variant' },
    { key: 'monitor_status', title: '运行状态', icon: 'mdi-pulse' },
  ],
  transfer: [
    { key: 'basic', title: '基础设置', icon: 'mdi-tune-variant' },
    { key: 'filter', title: '条件筛选', icon: 'mdi-filter-variant' },
    { key: 'advanced', title: '高级选项', icon: 'mdi-tune' },
  ],
  iyuu: [
    { key: 'iyuu_basic', title: '基础设置', icon: 'mdi-tune-variant' },
    { key: 'iyuu_filter', title: '条件筛选', icon: 'mdi-filter-variant' },
    { key: 'iyuu_advanced', title: '高级选项', icon: 'mdi-tune' },
  ],
  rename: [
    { key: 'rename_basic', title: '基础设置', icon: 'mdi-tune-variant' },
    { key: 'rename_filter', title: '条件筛选', icon: 'mdi-filter-variant' },
  ],
  tag: [
    { key: 'tag_basic', title: '基础设置', icon: 'mdi-tune-variant' },
    { key: 'tag_repair', title: '补全标签', icon: 'mdi-tag-plus-outline' },
    { key: 'tag_advanced', title: '标签清理', icon: 'mdi-tag-remove-outline' },
  ],
  seed: [
    { key: 'seed_basic', title: '基础设置', icon: 'mdi-tune-variant' },
  ],
}

const currentSubs = computed(() => subTabs[activeMain.value] || [])
const showSubtabs = computed(() => currentSubs.value.length > 1)
const selectedToDownloaderType = computed(() => {
  const selected = downloaderItems.value.find(item => item.value === form.todownloader)
  return selected?.type || ''
})
const runtimeSteps = [
  { title: '速度监控', detail: '基准 / 异常识别' },
  { title: '转移做种', detail: '事件触发 / 延迟执行' },
  { title: '命名 / 标签 / 校验', detail: '入库后处理' },
  { title: 'IYUU 辅种', detail: '匹配优先 / Pieces 补缺' },
]
const syncDeletePending = computed(() => Number(overview.value?.modules?.find(item => item.key === 'sync_delete')?.pending || 0))
function configurationDraft(value) {
  const draft = JSON.parse(JSON.stringify({ ...defaults, ...value }))
  draft.iyuu_second_retry_days = Math.max(Number(draft.iyuu_second_retry_days), Math.ceil(Number(draft.iyuu_retry_hours) / 24))
  draft.iyuu_permanent_retry_days = Math.max(Number(draft.iyuu_permanent_retry_days), draft.iyuu_second_retry_days)
  draft.iyuu_fourth_retry_days = Math.max(Number(draft.iyuu_fourth_retry_days), draft.iyuu_permanent_retry_days)
  delete draft.pieces_sites
  delete draft.pieces_enabled
  delete draft.reseed_mode
  delete draft.speed_monitor_notification_type
  delete draft.speed_monitor_notify_type
  if (typeof draft.speed_monitor_notify !== 'boolean') draft.speed_monitor_notify = defaults.speed_monitor_notify
  for (const key of ['sync_delete_servers', 'speed_monitor_downloaders', 'upload_limit_downloaders']) draft[key] ??= []
  for (const key of ['speed_monitor_manual_speed_bps', 'speed_monitor_floor_speed_bps', 'upload_limit_downloader_limits_kib', 'upload_limit_site_rules']) draft[key] ??= {}
  draft.pieces_site_keys ??= ''
  return draft
}
watch(() => props.initialConfig, v => {
  if (configMounted) {
    // Late host hydration must retain edited fields and pending pane saves.
    if (saving.value || iyuuSubmitting.value) return
    cancelConfigHydration()
    const next = configurationDraft(v)
    for (const key of new Set([...Object.keys(form), ...Object.keys(next)])) {
      if (JSON.stringify(form[key]) !== JSON.stringify(savedDraft.value[key])) continue
      if (key in next) form[key] = next[key]
      else delete form[key]
    }
    savedDraft.value = JSON.parse(JSON.stringify(next))
    savedIYUUDraft.value = JSON.parse(JSON.stringify(next))
    stopTransferStatusPolling()
    transferStatusRequest++
    transferStatusLoading.value = false
    transferStatus.value = null
    savedTransferDraft.value = null
    void hydrateStoredConfig()
    if (activeMain.value === 'transfer' && activeSub.value === 'basic') void loadTransferStatus(true)
    return
  }
  configDraftRevision++
  resetConfigRequests()
  Object.keys(form).forEach(k => delete form[k])
  Object.assign(form, configurationDraft(v))
  savedDraft.value = JSON.parse(JSON.stringify(form))
  savedIYUUDraft.value = JSON.parse(JSON.stringify(form))
  if (configMounted) {
    void hydrateStoredConfig()
    if (activeMain.value === 'transfer' && activeSub.value === 'basic') void loadTransferStatus(true)
  }
}, { immediate: true, deep: true, flush: 'sync' })
watch(() => [props.pluginId, props.api], () => {
  configDraftRevision++
  resetConfigRequests()
  overview.value = null
  downloaderItems.value = []
  siteItems.value = []
  if (configMounted) {
    loadConfigResources()
    void hydrateStoredConfig()
    if (activeMain.value === 'transfer' && activeSub.value === 'basic') void loadTransferStatus(true)
  }
}, { flush: 'sync' })

function buildConfigPayload(stored, draft) {
  const payload = { ...stored }
  // The host replaces the whole config. Keep live values for untouched fields,
  // including settings already persisted by the auto-delete and site-rule editors.
  for (const [key, value] of Object.entries(draft)) {
    if (key.startsWith('auto_delete_') || key === 'upload_limit_site_rules') continue
    if (JSON.stringify(value) !== JSON.stringify(savedDraft.value[key]) || (!(key in stored) && key in defaults)) {
      payload[key] = value
    }
  }
  payload.iyuu_clearcache = Boolean(draft.iyuu_clearcache)
  payload.iyuu_clear_failures = Boolean(draft.iyuu_clear_failures)
  const normalized = configurationDraft(payload)
  for (const key of ['iyuu_retry_hours', 'iyuu_second_retry_days', 'iyuu_permanent_retry_days', 'iyuu_fourth_retry_days']) {
    payload[key] = normalized[key]
  }
  delete payload.pieces_sites
  delete payload.pieces_enabled
  delete payload.reseed_mode
  delete payload.speed_monitor_notification_type
  delete payload.speed_monitor_notify_type
  if (typeof payload.speed_monitor_notify !== 'boolean') payload.speed_monitor_notify = defaults.speed_monitor_notify
  const mappings = value => String(value || '').split('\n').filter(line => line.split('#').some(part => part.trim())).join('\n')
  return {
    ...payload,
    sync_delete_force_cloud: false,
    sync_delete_library_deleted: false,
    sync_delete_local_paths: mappings(payload.sync_delete_local_paths),
    sync_delete_cloud_paths: mappings(payload.sync_delete_cloud_paths),
    sync_delete_source_aliases: mappings(payload.sync_delete_source_aliases),
  }
}

async function readStoredConfig(options = {}) {
  const stored = await getApi('', { feedback: 'silent', ...options })
  if (!stored || typeof stored !== 'object' || Array.isArray(stored)) throw new Error('无法读取当前配置')
  return stored
}

async function hydrateStoredConfig() {
  if (!props.api?.get || !props.hostSdk && typeof props.initialConfig?.enabled === 'boolean') {
    configHydrationLoading.value = false
    configHydrationError.value = ''
    return
  }
  cancelConfigHydration()
  const controller = new AbortController()
  configHydrationController = controller
  const owns = configRequestScope()
  const baseline = JSON.parse(JSON.stringify(savedDraft.value))
  configHydrationLoading.value = true
  configHydrationError.value = ''
  try {
    const stored = await readStoredConfig({ signal: controller.signal })
    if (!owns() || controller.signal.aborted || configHydrationController !== controller || !Object.keys(stored).length) return
    const next = configurationDraft(stored)
    for (const key of new Set([...Object.keys(form), ...Object.keys(next)])) {
      if (JSON.stringify(form[key]) !== JSON.stringify(baseline[key])) continue
      if (key in next) form[key] = next[key]
      else delete form[key]
    }
    savedDraft.value = next
    savedIYUUDraft.value = next
  } catch (error) {
    if (!owns() || controller.signal.aborted || isApiRequestCancellation(error)) return
    configHydrationError.value = '配置读取失败，请重试确认后再保存。'
  } finally {
    if (configHydrationController === controller) {
      configHydrationController = null
      configHydrationLoading.value = false
    }
  }
}

const iyuuDraftDirty = computed(() => Object.keys(form).some(key => (key === 'enabled' || key === 'reseed_max_additions' || /^(iyuu_|pieces_)/.test(key))
  && JSON.stringify(form[key]) !== JSON.stringify(savedIYUUDraft.value[key])))
const iyuuRunDisabledReason = computed(() => {
  if (!canManage.value) return '需要管理员权限'
  if (saving.value || iyuuSubmitting.value || autoDeletePane.value?.busy) return '正在保存配置或处理任务'
  if (iyuuDraftDirty.value) return '辅种相关设置有未保存修改，请先保存配置'
  if (!form.enabled || !form.iyuu_enabled) return '请先启用插件和 IYUU 辅种'
  if (!String(form.iyuu_token || '').trim()) return '请先填写 IYUU Token'
  if (!Array.isArray(form.iyuu_downloaders) || !form.iyuu_downloaders.length) return '请先选择辅种下载器'
  return ''
})
async function runIYUUOnce() {
  if (iyuuRunDisabledReason.value) return
  cancelConfigHydration()
  const owns = configRequestScope()
  const { api, pluginId } = props
  iyuuSubmitting.value = true
  iyuuMessage.value = ''
  iyuuProblem.value = false
  let accepted = false
  try {
    const [stored, task] = await Promise.all([readStoredConfig(), getPluginApi(api, pluginId, 'reseed/status', { feedback: 'silent' })])
    if (!owns() || !canManage.value) return
    if (!stored.enabled || !stored.iyuu_enabled || !String(stored.iyuu_token || '').trim()
      || !Array.isArray(stored.iyuu_downloaders) || !stored.iyuu_downloaders.length) throw new Error('已保存配置尚未启用 IYUU 辅种、缺少 Token 或辅种下载器')
    if (stored.iyuu_onlyonce || stored.onlyonce || ['queued', 'running', 'cancelling'].includes(task?.status)) throw new Error('已有任务等待执行或正在运行，请稍后再试')
    const result = await postPluginJsonApi(api, pluginId, 'reseed/run', {}, { feedback: 'silent' })
    if (!owns()) return
    if (!result?.task_id || !['queued', 'running'].includes(result.status)) throw new Error(result?.message || '宿主未确认运行请求，请检查状态后重试')
    accepted = true
    iyuuMessage.value = '已请求运行一轮 IYUU 辅种'
    void refreshOverview().catch(() => {})
  } catch (error) {
    if (!owns() || isApiRequestCancellation(error)) return
    iyuuProblem.value = true
    iyuuMessage.value = accepted ? '运行请求已受理，未能回读最新状态，请查看辅种记录。'
      : error?.message || '运行请求未确认，请检查状态后重试'
  } finally {
    if (owns()) iyuuSubmitting.value = false
  }
}

async function flushUploadSiteRulesSave() {
  await uploadPane.value?.flushPendingSave?.()
}

async function switchToDetails() {
  if (saving.value || uploadPane.value?.busy || tagPane.value?.busy) return
  const owns = configRequestScope()
  try {
    await flushUploadSiteRulesSave()
    if (owns()) emit('switch')
  } catch {
    if (owns()) {
      saveProblem.value = true
      saveNotice.value = '站点策略未确认保存，暂不能查看详情。'
    }
  }
}

async function closeConfig() {
  if (saving.value || uploadPane.value?.busy || tagPane.value?.busy) return
  const owns = configRequestScope()
  try {
    await flushUploadSiteRulesSave()
    if (owns()) emit('close')
  } catch {
    if (owns()) { saveProblem.value = true; saveNotice.value = '站点策略未确认保存，请重试后关闭。' }
  }
}

async function saveConfig() {
  if (configHydrationLoading.value || configHydrationError.value) return
  if (!canManage.value || saving.value || iyuuSubmitting.value || autoDeletePane.value?.busy || tagPane.value?.busy || uploadPane.value?.busy) return
  const retryValues = [form.iyuu_retry_hours, form.iyuu_second_retry_days, form.iyuu_permanent_retry_days, form.iyuu_fourth_retry_days].map(Number)
  const retryHours = retryValues.map((value, index) => index === 0 ? value : value * 24)
  const invalidRetry = retryValues.some((value, index) => !Number.isInteger(value) || value < 1 || value > (index === 0 ? 8760 : 365))
  if (invalidRetry || retryHours.some((value, index) => index > 0 && value < retryHours[index - 1])) {
    saveProblem.value = true
    saveNotice.value = invalidRetry ? '重试间隔须为整数，小时为 1–8760，天数为 1–365' : '四档重试间隔须依次不减'
    selectMain('iyuu')
    activeSub.value = 'iyuu_advanced'
    return
  }
  cancelConfigHydration()
  stopTransferStatusPolling()
  transferStatusRequest++
  transferStatusLoading.value = false
  const owns = configRequestScope()
  const draft = JSON.parse(JSON.stringify(form))
  saving.value = true
  saveNotice.value = ''
  saveProblem.value = false
  let autoSaved = false
  let written = false
  try {
    if (autoDeletePane.value?.dirty) {
      if (!await autoDeletePane.value.save()) {
        if (!owns()) return
        if (autoDeletePane.value?.missingSourcePaths) {
          selectMain('auto_delete')
          activeSub.value = 'auto_delete_advanced'
        }
        throw new Error(autoDeletePane.value?.error || '自动删除设置未保存')
      }
      autoSaved = true
    }
    await flushUploadSiteRulesSave()
    if (!owns()) return

    const stored = await readStoredConfig()
    if (!owns() || !canManage.value) return
    const edited = 'pieces_sites' in stored || 'pieces_enabled' in stored
      || ['iyuu_clearcache', 'iyuu_clear_failures'].some(key => Boolean(stored[key]) !== Boolean(draft[key]))
      || Object.keys(draft).some(key => !key.startsWith('auto_delete_')
      && key !== 'upload_limit_site_rules' && JSON.stringify(draft[key]) !== JSON.stringify(savedDraft.value[key]))
    const payload = edited ? buildConfigPayload(stored, draft) : stored
    const changed = Object.keys(payload).some(key => JSON.stringify(payload[key]) !== JSON.stringify(stored[key]))
    if (changed) {
      const result = await props.api.put(`plugin/${props.pluginId}`, payload, { feedback: 'silent' })
      if (result?.success !== true) throw new Error(result?.message || '宿主未确认保存')
    }
    if (!owns()) return
    written = true
    if (form.pieces_site_keys === draft.pieces_site_keys) editingPiecesCredentials.value = false
    // A confirmed one-shot must not be submitted again if readback fails.
    for (const key of ['onlyonce', 'iyuu_onlyonce', 'iyuu_clearcache', 'iyuu_clear_failures']) {
      if (payload[key] && form[key] === draft[key]) form[key] = false
      if (payload[key]) draft[key] = false
    }
    // Keep untouched draft values as the comparison base when readback fails.
    // Live values merged into the PUT were not edits made by this page.
    savedDraft.value = JSON.parse(JSON.stringify(draft))
    savedIYUUDraft.value = JSON.parse(JSON.stringify(draft))
    savedTransferDraft.value = JSON.parse(JSON.stringify(draft))
    const latest = changed ? await readStoredConfig() : stored
    if (!owns()) return
    const refreshed = configurationDraft(latest)
    for (const key of ['iyuu_clearcache', 'iyuu_clear_failures']) {
      if (payload[key]) refreshed[key] = false
    }
    for (const key of new Set([...Object.keys(draft), ...Object.keys(refreshed)])) {
      if (JSON.stringify(form[key]) !== JSON.stringify(draft[key])) continue
      if (key in refreshed) form[key] = refreshed[key]
      else delete form[key]
    }
    savedDraft.value = JSON.parse(JSON.stringify(refreshed))
    savedIYUUDraft.value = configurationDraft(refreshed)
    savedTransferDraft.value = configurationDraft(latest)
    void loadTransferStatus()
    const pendingDraft = autoDeletePane.value?.dirty || Object.keys(form).some(key => !key.startsWith('auto_delete_')
      && JSON.stringify(form[key]) !== JSON.stringify(savedDraft.value[key]))
    saveNotice.value = pendingDraft ? '配置已保存，还有新修改待保存' : '配置已保存'
    void refreshOverview().catch(() => {})
  } catch (error) {
    if (!owns()) return
    saveProblem.value = true
    const reason = draft.pieces_site_keys ? '保存未确认，请检查配置后重试。' : error?.message || '保存未确认，请检查后重试。'
    saveNotice.value = written ? '配置已保存，未能回读最新状态。'
      : autoSaved ? `自动删除设置已保存，其他配置未确认：${reason}` : reason
  } finally {
    if (owns()) saving.value = false
  }
}

watch(() => autoDeletePane.value?.error, (current, previous) => {
  if (!current && previous && saveProblem.value && saveNotice.value === previous) saveNotice.value = ''
})

function selectMain(key) {
  piecesGuideExpanded.value = false
  if (activeMain.value === key) return
  if (key === 'upload') uploadVisited.value = true
  if (key === 'monitor') monitorVisited.value = true
  if (key === 'tag') tagVisited.value = true
  if (key === 'auto_delete') autoDeleteVisited.value = true
  if (key === 'sync_delete') syncDeleteVisited.value = true
  activeMain.value = key
  activeSub.value = subTabs[key]?.[0]?.key || ''
}

watch([activeSub, canManage], () => { editingPiecesCredentials.value = false; showIYUUToken.value = false }, { flush: 'sync' })

let permissionsRevision = 0
let permissionController = null
async function loadPermissions(refresh = false) {
  const revision = ++permissionsRevision
  permissionController?.abort()
  const controller = new AbortController()
  permissionController = controller
  const api = props.api
  const id = props.pluginId
  const current = () => !configDisposed && revision === permissionsRevision && api === props.api && id === props.pluginId
  canManage.value = false
  permissionError.value = ''
  permissionStatus.value = 'loading'
  try {
    const value = await getManagementPermission(api, { signal: controller.signal, refresh: refresh === true })
    if (!current()) return
    if (typeof value?.can_manage !== 'boolean') throw new Error('权限接口未返回明确结果')
    canManage.value = value.can_manage
    permissionStatus.value = value.can_manage ? 'granted' : 'denied'
  } catch (reason) {
    if (!current()) return
    permissionStatus.value = 'error'
    permissionError.value = reason?.name === 'PermissionTimeoutError' ? '权限核验超时，请重新检查。' : isApiRequestCancellation(reason) ? '权限核验被中断，请重新检查。' : '当前登录身份核验失败，请重新检查。'
  } finally {
    if (permissionController === controller) permissionController = null
  }
}
watch(() => [props.api, props.pluginId], loadPermissions, { immediate: true, flush: 'sync' })
onBeforeUnmount(() => {
  permissionController?.abort()
  configDisposed = true
  configDraftRevision++
  cancelConfigHydration()
})
function handleBack() {
  if (uploadPane.value?.handleBack?.() === true || tagPane.value?.handleBack?.() === true
    || reviewPane.value?.handleBack?.() === true || autoDeletePane.value?.handleBack?.() === true) return true
  if (saving.value || uploadPane.value?.busy || tagPane.value?.busy) return true
  for (const dialog of [reviewDialog]) {
    if (dialog.value) { dialog.value = false; return true }
  }
  const owns = configRequestScope()
  return flushUploadSiteRulesSave().then(() => owns() ? false : true).catch(() => {
    if (owns()) {
      saveProblem.value = true
      saveNotice.value = '站点策略未确认保存，请重试后再返回。'
    }
    return true
  })
}
defineExpose({ handleBack, refresh: loadConfigResources })
</script>
<template>
  <div class="dm-config dm-ui">
    <div class="dm-card">
    <VAlert v-if="permissionStatus === 'denied' || permissionStatus === 'error'" :type="permissionStatus === 'error' ? 'warning' : 'info'" variant="tonal" density="compact" :data-permission-status="permissionStatus">
      {{ permissionStatus === 'denied' ? '当前登录身份没有管理权限，页面为只读模式。' : permissionError }}
      <VBtn size="small" variant="text" class="ml-2" @click="loadPermissions(true)">重新检查</VBtn>
    </VAlert>
    <VAlert v-if="configHydrationError" type="warning" variant="tonal" density="compact" data-config-hydration-error>
      {{ configHydrationError }}
      <VBtn size="small" variant="text" class="ml-2" :loading="configHydrationLoading" :disabled="configHydrationLoading" @click="hydrateStoredConfig">重试读取</VBtn>
    </VAlert>
      <VToolbar density="comfortable" height="64" class="dm-toolbar" :inert="saving">
        <VIcon icon="mdi-download" class="dm-toolbar-brand ms-3 me-2" />
        <div class="dm-toolbar-title">下载中心</div>
        <VSpacer />
          <div class="dm-toolbar-actions">
            <div class="dm-toolbar-switch">
              <span :id="`${controlId}-plugin-enabled`">启用插件</span>
              <VSwitch :disabled="!canManage" v-model="form.enabled" :aria-labelledby="`${controlId}-plugin-enabled`" color="success" density="compact" hide-details inset />
            </div>
            <VBtn v-if="props.show_switch" icon="mdi-chart-box-outline" variant="text" size="40" title="查看详情" aria-label="查看详情" :disabled="configHydrationLoading" @click="switchToDetails" />
          </div>
      </VToolbar>
      <VDivider />
      <div class="dm-progress-slot"><VProgressLinear v-show="resourceLoading || refreshingOverview" indeterminate color="primary" height="2" aria-label="正在刷新配置数据" /></div>
      <div class="dm-body" :inert="saving">
        <nav class="dm-nav">
          <VList density="compact" nav class="dm-nav-list py-2">
            <div v-for="group in navigationGroups" :key="group.title" class="dm-nav-group">
              <div v-if="group.title" class="dm-nav-group-title">{{ group.title }}</div>
              <VListItem v-for="item in group.items" :key="item.key" :active="activeMain === item.key"
                color="primary" rounded="lg" class="dm-nav-item" @click="selectMain(item.key)">
                <template #prepend><VIcon :icon="item.icon" /></template>
                <VListItemTitle>{{ item.title }}</VListItemTitle>
              </VListItem>
            </div>
          </VList>
        </nav>
        <section class="dm-content">
          <div v-if="showSubtabs" class="dm-subtabs" role="group" aria-label="子标签">
            <button v-for="sub in currentSubs" :key="sub.key" type="button"
              class="dm-subtab" :class="{ 'dm-subtab--active': activeSub === sub.key }" :aria-pressed="activeSub === sub.key" @click="piecesGuideExpanded = false; activeSub = sub.key">
              <VIcon :icon="sub.icon" size="18" class="mr-1" />{{ sub.title }}
            </button>
          </div>
          <VDivider v-if="showSubtabs" />
          <div class="dm-window" :class="{ 'dm-window--overview': activeMain === 'overview' }">
            <header class="dm-page-heading dm-config-heading">
              <div class="dm-eyebrow">{{ activeMain === 'overview' ? '自动化架构' : '模块配置' }}</div>
              <h2>{{ mainTabs.find(item => item.key === activeMain)?.title }}</h2>
              <p>{{ activeMain === 'overview' ? '从下载到清理，用一条链路把运行状态看清。' : mainTabs.find(item => item.key === activeMain)?.desc }}</p>
            </header>
            <div v-if="activeSub === 'overview'" class="dm-pane dm-pane--overview">
              <section class="dm-overview-section dm-sample-card">
                <div class="dm-card-head"><h3>运行链路</h3><span class="dm-eyebrow">事件驱动链路</span></div>
                <div class="dm-pipeline" aria-label="核心运行链路">
                  <template v-for="(step, index) in runtimeSteps" :key="step.title">
                    <div class="dm-pipeline-node"><span class="dm-node-number">{{ String(index + 1).padStart(2, '0') }}</span><div><strong class="dm-pipeline-step">{{ step.title }}</strong><small>{{ step.detail }}</small></div></div>
                    <VIcon v-if="index < runtimeSteps.length - 1" class="dm-pipeline-arrow" icon="mdi-chevron-right" size="16" />
                  </template>
                </div>
                <div class="dm-pipeline-branches">旁路调控：上传限速按需调控 · 清理维护：同步删除核验范围 / 自动删除先调试后确认</div>
              </section>
              <div class="dm-module-grid" aria-label="模块状态与配置入口">
                <article v-for="item in overviewModules" :key="item.key" class="dm-module-card dm-sample-card dm-status-surface" :data-tone="item.status?.color" :data-module="item.key">
                  <div class="dm-module-link" role="button" tabindex="0" :aria-label="'配置' + item.title" @click="selectMain(item.key)" @keydown.enter="selectMain(item.key)" @keydown.space.prevent="selectMain(item.key)">
                    <div class="dm-module-head"><span class="dm-module-title"><span class="dm-module-icon"><VIcon :icon="item.icon" size="17" /></span><h3>{{ item.title }}</h3></span><VChip v-if="item.status" class="dm-module-status" size="x-small" variant="tonal" :color="item.status.color">{{ item.status.label }}</VChip></div>
                    <p class="dm-module-description" :title="item.detail">{{ item.detail }}</p>
                  </div>
                  <footer class="dm-module-foot">
                    <VBtn v-if="item.key === 'sync_delete' && syncDeletePending" class="dm-module-review" size="small" variant="text" color="warning" data-review-module="sync_delete" @click="reviewDialog = true">待处理 {{ syncDeletePending }} 项 · 查看</VBtn>
                    <span v-else-if="item.pending" class="dm-module-pending">待处理 {{ item.pending }} 项</span>
                    <span v-else>{{ item.status?.label }}</span>
                    <VIcon icon="mdi-chevron-right" size="16" aria-hidden="true" />
                  </footer>
                </article>
              </div>
            </div>

            <!-- ═══ 转移做种 · 基础设置 ═══ -->
            <div v-if="activeSub === 'basic'" class="dm-pane dm-section-card">
              <div class="dm-form-section-heading dm-transfer-heading">
                <div class="dm-section-title">基础设置</div>
                <VBtn size="small" variant="tonal" color="primary" prepend-icon="mdi-play-outline"
                  :loading="transferSubmitting" :disabled="Boolean(transferRunDisabledReason)"
                  :title="transferRunDisabledReason || '按已保存配置运行一轮转移做种'" @click="runTransferOnce">运行一次</VBtn>
              </div>
              <div v-if="transferDraftDirty || transferProblem" class="dm-transfer-status-row" role="status" aria-live="polite">
                <span v-if="transferDraftDirty" class="dm-transfer-draft-state">草稿未保存</span>
                <VBtn v-if="transferProblem" size="small" variant="text" :loading="transferStatusLoading"
                  :disabled="transferSubmitting" @click="loadTransferStatus(true)">重新检查</VBtn>
              </div>
              <p v-if="transferDraftDirty" class="dm-transfer-feedback">转移相关设置有未保存修改，请先保存配置。</p>
              <p v-else-if="transferRunDisabledReason" class="dm-transfer-feedback" role="status">{{ transferRunDisabledReason }}</p>
              <p v-if="transferMessage" class="dm-transfer-feedback" :class="{ 'text-error': transferProblem }">{{ transferMessage }}</p>
              <div class="dm-switch-group">
                <div class="dm-switch-row"><span :id="`${controlId}-transfer`">启用转移做种</span><VSwitch :disabled="!canManage" v-model="form.transfer_enabled" :aria-labelledby="`${controlId}-transfer`" color="success" density="compact" inset hide-details /></div>
                <div class="dm-switch-row"><span :id="`${controlId}-notify`">发送结果通知</span><VSwitch :disabled="!canManage" v-model="form.notify" :aria-labelledby="`${controlId}-notify`" color="success" density="compact" inset hide-details /></div>
              </div>
              <VRow class="dm-form-grid">
                <VCol cols="12" md="6" class="dm-form-field">
                  <VSelect :disabled="!canManage" v-model="form.fromdownloader" label="源下载器" density="compact" variant="outlined" hide-details
                    :items="downloaderItems" />
                </VCol>
                <VCol cols="12" md="6" class="dm-form-field">
                  <VSelect :disabled="!canManage" v-model="form.todownloader" label="目标下载器" density="compact" variant="outlined" hide-details
                    :items="downloaderItems" />
                </VCol>
              </VRow>
              <VAlert
                v-if="form.todownloader && selectedToDownloaderType === 'transmission'"
                type="warning"
                variant="tonal"
                density="compact"
                class="mt-2"
              >
                Transmission 当前不支持种子重命名，命名补刀与恢复原名不会生效；转移做种、IYUU 辅种和做种校验不受影响。
              </VAlert>
              <VRow class="mt-2 dm-form-grid">
                <VCol cols="12" md="6" class="dm-form-field">
                  <VTextField :disabled="!canManage" v-model="form.frompath" label="源数据文件根路径" density="compact" variant="outlined" hide-details />
                </VCol>
                <VCol cols="12" md="6" class="dm-form-field">
                  <VTextField :disabled="!canManage" v-model="form.topath" label="目标数据文件根路径" density="compact" variant="outlined" hide-details />
                </VCol>
              </VRow>
              <VRow class="dm-form-grid dm-form-grid--single-number">
                <VCol cols="12" class="dm-form-field">
                  <VTextField :disabled="!canManage" v-model.number="form.delay_minutes" label="延迟时间" suffix="分钟" type="number" density="compact" variant="outlined" hide-details />
                </VCol>
              </VRow>
            </div>

            <!-- ═══ 转移做种 · 筛选条件 ═══ -->
            <div v-if="activeSub === 'filter'" class="dm-pane dm-section-card">
              <div class="dm-form-section-heading"><div class="dm-section-title">条件筛选</div></div>
              <div class="dm-switch-group">
                <div class="dm-switch-row"><span :id="`${controlId}-emptylabel`">转移无标签种子</span><VSwitch :disabled="!canManage" v-model="form.transferemptylabel" :aria-labelledby="`${controlId}-emptylabel`" color="success" density="compact" inset hide-details /></div>
              </div>
              <VRow class="dm-form-grid">
                <VCol cols="12" md="6" class="dm-form-field">
                  <VTextField :disabled="!canManage" v-model="form.includelabels" label="包含标签" placeholder="逗号分隔" density="compact" variant="outlined" hide-details />
                </VCol>
                <VCol cols="12" md="6" class="dm-form-field">
                  <VTextField :disabled="!canManage" v-model="form.nolabels" label="排除标签" placeholder="逗号分隔" density="compact" variant="outlined" hide-details />
                </VCol>
              </VRow>
              <VRow class="dm-form-grid dm-form-grid--one">
                <VCol cols="12" class="dm-form-field">
                  <VTextField :disabled="!canManage" v-model="form.includecategory" label="包含分类" placeholder="逗号分隔" density="compact" variant="outlined" hide-details />
                </VCol>
              </VRow>
              <VRow class="mt-2 dm-form-grid dm-form-grid--one">
                <VCol cols="12" class="dm-form-field">
                  <VTextarea :disabled="!canManage" v-model="form.nopaths" label="排除目录" placeholder="每行一个" density="compact" variant="outlined" hide-details rows="3" />
                </VCol>
              </VRow>
            </div>

            <!-- ═══ 转移做种 · 高级选项 ═══ -->
            <div v-if="activeSub === 'advanced'" class="dm-pane dm-section-card">
              <div class="dm-form-section-heading"><div class="dm-section-title">兜底调度</div></div>
              <div class="dm-switch-group">
                <div class="dm-switch-row"><span :id="`${controlId}-fallback`">启用转移做种兜底服务</span><VSwitch :disabled="!canManage" v-model="form.transfer_fallback_enabled" :aria-labelledby="`${controlId}-fallback`" color="success" density="compact" inset hide-details /></div>
              </div>
              <VRow class="dm-form-grid dm-form-grid--single-number">
                <VCol cols="12" class="dm-form-field"><VTextField v-model.number="form.transfer_fallback_interval_minutes" label="兜底间隔" suffix="分钟" type="number" min="1" density="compact" variant="outlined" hide-details :disabled="!canManage || !form.transfer_fallback_enabled" /></VCol>
              </VRow>
              <div class="dm-form-section-heading mt-4"><div class="dm-section-title">种子获取</div></div>
              <VRow class="dm-form-grid dm-form-grid--one">
                <VCol cols="12" class="dm-form-field"><VTextField :disabled="!canManage" v-model="form.fromtorrentpath" label="源种子文件路径" placeholder="BT_backup（可留空）" density="compact" variant="outlined" hide-details /></VCol>
              </VRow>
              <div class="dm-form-section-heading mt-4"><div class="dm-section-title">目标后处理</div></div>
              <div class="dm-switch-group">
                <div class="dm-switch-row"><span :id="`${controlId}-oldcat`">保留原分类</span><VSwitch :disabled="!canManage" v-model="form.remainoldcat" :aria-labelledby="`${controlId}-oldcat`" color="success" density="compact" inset hide-details /></div>
                <div class="dm-switch-row"><span :id="`${controlId}-oldtag`">保留原标签</span><VSwitch :disabled="!canManage" v-model="form.remainoldtag" :aria-labelledby="`${controlId}-oldtag`" color="success" density="compact" inset hide-details /></div>
              </div>
              <VRow class="dm-form-grid dm-form-grid--one">
                <VCol cols="12" class="dm-form-field"><VTextField :disabled="!canManage" v-model="form.add_torrent_tags" label="添加标签" placeholder="逗号分隔" density="compact" variant="outlined" hide-details /></VCol>
              </VRow>
              <div class="dm-form-section-heading mt-4"><div class="dm-section-title">源端清理</div></div>
              <div class="dm-switch-group">
                <div class="dm-switch-row"><span :id="`${controlId}-deletesource`">删除源种子</span><VSwitch :disabled="!canManage" v-model="form.deletesource" :aria-labelledby="`${controlId}-deletesource`" color="error" density="compact" inset hide-details /></div>
                <div class="dm-switch-row"><span :id="`${controlId}-deleteduplicate`">删除重复种子</span><VSwitch :disabled="!canManage" v-model="form.deleteduplicate" :aria-labelledby="`${controlId}-deleteduplicate`" color="error" density="compact" inset hide-details /></div>
              </div>
            </div>

            <!-- ═══ IYUU辅种 · 基础设置 ═══ -->
            <div v-if="activeSub === 'iyuu_basic'" class="dm-pane dm-section-card">
              <div class="dm-form-section-heading">
                <div class="dm-section-title">基础设置</div>
                <VBtn size="small" variant="tonal" color="primary" prepend-icon="mdi-play-outline"
                  :loading="iyuuSubmitting" :disabled="Boolean(iyuuRunDisabledReason)"
                  :title="iyuuRunDisabledReason || '按已保存配置安排一轮 IYUU 辅种'" @click="runIYUUOnce">运行一次</VBtn>
              </div>
              <p v-if="iyuuDraftDirty" class="text-caption mb-3">辅种相关设置有未保存修改，请先保存配置。</p>
              <p v-else-if="iyuuRunDisabledReason" class="text-caption mb-3" role="status">{{ iyuuRunDisabledReason }}</p>
              <p v-if="iyuuMessage" class="text-caption mb-3" :class="{ 'text-error': iyuuProblem }">{{ iyuuMessage }}</p>
              <div class="dm-switch-group">
                <div class="dm-switch-row"><span :id="`${controlId}-iyuu`">启用 IYUU 辅种</span><VSwitch :disabled="!canManage" v-model="form.iyuu_enabled" :aria-labelledby="`${controlId}-iyuu`" color="success" density="compact" inset hide-details /></div>
                <div class="dm-switch-row"><span :id="`${controlId}-iyuu-notify`">发送结果通知</span><VSwitch :disabled="!canManage" v-model="form.iyuu_notify" :aria-labelledby="`${controlId}-iyuu-notify`" color="success" density="compact" inset hide-details /></div>
              </div>
              <VRow class="dm-form-grid dm-form-grid--one">
                <VCol cols="12" class="dm-form-field">
                  <VTextField v-model="iyuuTokenInput" :disabled="!canManage" :type="showIYUUToken && canManage ? 'text' : 'password'"
                    label="IYUU Token" placeholder="iyuu.cn Token" density="compact" variant="outlined" hide-details autocomplete="off" spellcheck="false">
                    <template #append-inner><VBtn v-if="canManage" size="small" variant="text" :icon="showIYUUToken ? 'mdi-eye-off-outline' : 'mdi-eye-outline'"
                      :title="showIYUUToken ? '隐藏 IYUU Token' : '显示 IYUU Token'" :aria-label="showIYUUToken ? '隐藏 IYUU Token' : '显示 IYUU Token'"
                      :aria-pressed="showIYUUToken" @click="showIYUUToken = !showIYUUToken" /></template>
                  </VTextField>
                </VCol>
              </VRow>
              <VRow class="dm-form-grid">
                <VCol cols="12" md="6" class="dm-form-field"><VSelect :disabled="!canManage" v-model="form.iyuu_downloaders" label="辅种下载器" density="compact" variant="outlined" hide-details
                  :items="downloaderItems" multiple clearable class="dm-multiselect">
                  <template #selection="{ item, index }"><MultiSelectSelection v-if="index < 3" :item="item" :index="index" :total="form.iyuu_downloaders.length" /></template>
                </VSelect></VCol>
                <VCol cols="12" md="6" class="dm-form-field"><VSelect :disabled="!canManage" v-model="form.iyuu_auto_downloader" label="主辅分离下载器" placeholder="可留空" density="compact" variant="outlined" hide-details
                  :items="downloaderItems" clearable /></VCol>
              </VRow>
              <VRow class="dm-form-grid dm-form-grid--one">
                <VCol cols="12" class="dm-form-field">
                  <VCronField :disabled="!canManage" v-model="form.iyuu_cron" label="执行周期" placeholder="0 */6 * * *" density="compact" variant="outlined" hide-details />
                </VCol>
              </VRow>
              <VRow class="dm-form-grid dm-form-grid--one">
                <VCol cols="12" class="dm-form-field"><VTextarea :disabled="!canManage" v-model="form.pieces_torrent_paths" label="Transmission 种子目录" rows="2" density="compact" variant="outlined" hide-details
                  placeholder="每行一个：下载器名称=/MP 内可读目录" /></VCol>
              </VRow>
              <div class="dm-section-heading mt-4"><div class="dm-section-title">辅种补查</div>
                <VMenu v-model="piecesGuideExpanded" :close-on-content-click="false"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" variant="text" size="small" title="辅种补查格式" aria-label="辅种补查格式">?</VBtn></template>
                  <VCard class="dm-help-content pa-3" max-width="420">
                    <ul class="dm-pieces-guide pl-4">
                      <li>每行一站，英文冒号和逗号。格式为 <code>站名:/查询路径,Passkey[,间隔秒]</code>。</li>
                      <li>站名与 MP 一致，查询路径以 <code>/</code> 开头。例 <code>青蛙:/api/pieces-hash,你的Passkey</code>。</li>
                      <li><code>fxo_</code> 令牌须有 <code>crossseed</code> 查询和下载权限，间隔默认 1 秒。</li>
                      <li>随 IYUU 运行，仅补查已配置站点的匹配缺口。</li>
                    </ul>
                  </VCard>
                </VMenu>
              </div>
              <VRow class="mt-2 dm-form-grid dm-form-grid--one">
                <VCol cols="12" class="dm-form-field">
                  <VBtn size="small" variant="tonal" :disabled="!canManage" :aria-expanded="editingPiecesCredentials && canManage"
                    :title="editingPiecesCredentials && canManage ? '隐藏辅种补查接口与凭据' : '编辑辅种补查接口与凭据'"
                    @click="editingPiecesCredentials = !editingPiecesCredentials">{{ editingPiecesCredentials && canManage ? '隐藏凭据' : '编辑凭据' }}</VBtn>
                  <VTextarea :disabled="!canManage" v-if="editingPiecesCredentials && canManage" v-model="form.pieces_site_keys" label="辅种补查配置" density="compact" variant="outlined"
                    class="mt-2" rows="4" auto-grow hide-details autocomplete="off" spellcheck="false"
                    placeholder="青蛙:/api/pieces-hash,你的Passkey&#10;憨憨:/nexusapi/pieces-hash,你的Passkey" />
                </VCol>
              </VRow>
            </div>

            <!-- ═══ IYUU辅种 · 筛选条件 ═══ -->
            <div v-if="activeSub === 'iyuu_filter'" class="dm-pane dm-section-card">
              <div class="dm-form-section-heading"><div class="dm-section-title">条件筛选</div></div>
              <VRow class="mb-2 dm-form-grid dm-form-grid--one">
                <VCol cols="12" class="dm-form-field"><VSelect :disabled="!canManage" v-model="form.iyuu_sites" label="IYUU 匹配站点" density="compact" variant="outlined" hide-details
                  :items="siteItems" placeholder="全部站点" multiple clearable class="dm-multiselect">
                  <template #selection="{ item, index }"><MultiSelectSelection v-if="index < 3" :item="item" :index="index" :total="form.iyuu_sites.length" /></template>
                </VSelect></VCol>
              </VRow>
              <VRow class="dm-form-grid">
                <VCol cols="12" md="6" class="dm-form-field">
                  <VTextField :disabled="!canManage" v-model="form.iyuu_nolabels" label="排除标签" placeholder="逗号分隔" density="compact" variant="outlined" hide-details />
                </VCol>
                <VCol cols="12" md="6" class="dm-form-field">
                  <VTextField :disabled="!canManage" v-model.number="form.iyuu_size" label="最小体积" suffix="GB" type="number" min="0" density="compact" variant="outlined" hide-details />
                </VCol>
              </VRow>
              <VRow class="mt-2 dm-form-grid dm-form-grid--one">
                <VCol cols="12" class="dm-form-field">
                  <VTextarea :disabled="!canManage" v-model="form.iyuu_nopaths" label="排除目录" placeholder="每行一个" density="compact" variant="outlined" hide-details rows="3" />
                </VCol>
              </VRow>
            </div>

            <!-- ═══ IYUU辅种 · 高级选项 ═══ -->
            <div v-if="activeSub === 'iyuu_advanced'" class="dm-pane dm-section-card">
              <div class="dm-form-section-heading"><div class="dm-section-title">执行限额</div></div>
              <VRow class="dm-form-grid dm-form-grid--single-number">
                <VCol cols="12" class="dm-form-field"><VTextField :disabled="!canManage" v-model.number="form.reseed_max_additions" label="每轮最多新增任务" type="number" min="1" max="1000" density="compact" variant="outlined" hide-details /></VCol>
              </VRow>
              <div class="dm-form-section-heading mt-4"><div class="dm-section-title">失败重试</div>
                <VMenu :close-on-content-click="false"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" variant="text" size="small" title="失败重试说明" aria-label="失败重试说明">?</VBtn></template>
                  <VCard class="dm-help-content pa-3" max-width="420">按四档间隔依次等待，到期后随扫描重试。资源连续 5 次失效，停止重试；临时故障持续，沿用第 4 档；站点认证失败，等待配置更新。清除失败记录后可重新尝试。</VCard>
                </VMenu>
              </div>
              <div class="dm-switch-group"><div class="dm-switch-row"><span :id="`${controlId}-iyuu-retry`">自动重试</span><VSwitch :disabled="!canManage" v-model="form.iyuu_retry_failed" :aria-labelledby="`${controlId}-iyuu-retry`" color="success" density="compact" inset hide-details /></div></div>
              <VRow class="mt-2 dm-form-grid dm-form-grid--four">
                <VCol cols="12" sm="6" md="3" class="dm-form-field">
                  <VTextField v-model.number="form.iyuu_retry_hours" label="第1次失败" suffix="小时" type="number" min="1" max="8760"
                    :disabled="!canManage || !form.iyuu_retry_failed" density="compact" variant="outlined" hide-details />
                </VCol>
                <VCol cols="12" sm="6" md="3" class="dm-form-field">
                  <VTextField v-model.number="form.iyuu_second_retry_days" label="第2次失败" suffix="天" type="number" min="1" max="365"
                    :disabled="!canManage || !form.iyuu_retry_failed" density="compact" variant="outlined" hide-details />
                </VCol>
                <VCol cols="12" sm="6" md="3" class="dm-form-field">
                  <VTextField v-model.number="form.iyuu_permanent_retry_days" label="第3次失败" suffix="天" type="number" min="1" max="365"
                    :disabled="!canManage || !form.iyuu_retry_failed" density="compact" variant="outlined" hide-details />
                </VCol>
                <VCol cols="12" sm="6" md="3" class="dm-form-field">
                  <VTextField v-model.number="form.iyuu_fourth_retry_days" label="第4次失败" suffix="天" type="number" min="1" max="365"
                    :disabled="!canManage || !form.iyuu_retry_failed" density="compact" variant="outlined" hide-details />
                </VCol>
              </VRow>
              <div class="dm-form-section-heading mt-4"><div class="dm-section-title">分类与标签后处理</div></div>
              <div class="dm-switch-group">
                <div class="dm-switch-row"><span :id="`${controlId}-iyuu-category`">复用分类 · qBittorrent</span><VSwitch :disabled="!canManage" v-model="form.iyuu_auto_category" :aria-labelledby="`${controlId}-iyuu-category`" color="success" density="compact" inset hide-details /></div>
              </div>
              <VRow class="dm-form-grid">
                <VCol cols="12" md="6" class="dm-form-field"><VTextField :disabled="!canManage" v-model="form.iyuu_categoryafterseed" label="辅种后增加分类" placeholder="默认 / 兜底分类" density="compact" variant="outlined" hide-details /></VCol>
                <VCol cols="12" md="6" class="dm-form-field"><VTextField :disabled="!canManage" v-model="form.iyuu_labelsafterseed" label="辅种后增加标签" placeholder="已整理,🌱铺种" density="compact" variant="outlined" hide-details /></VCol>
              </VRow>
              <div class="dm-form-section-heading mt-4"><div class="dm-section-title">缓存维护</div>
                <VMenu :close-on-content-click="false"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" variant="text" size="small" title="缓存维护说明" aria-label="缓存维护说明">?</VBtn></template>
                  <VCard class="dm-help-content pa-3" max-width="420">保存时执行一次。清除失败记录保留成功记录，允许失败任务重新尝试。清除全部缓存同时清除成功与失败缓存。</VCard>
                </VMenu>
              </div>
              <div class="dm-switch-group">
                <div class="dm-switch-row"><span :id="`${controlId}-iyuu-failures`">清除失败记录</span><VSwitch :disabled="!canManage || saving" v-model="form.iyuu_clear_failures" :aria-labelledby="`${controlId}-iyuu-failures`" color="success" density="compact" inset hide-details /></div>
                <div class="dm-switch-row"><span :id="`${controlId}-iyuu-cache`">清除全部缓存</span><VSwitch :disabled="!canManage || saving" v-model="form.iyuu_clearcache" :aria-labelledby="`${controlId}-iyuu-cache`" color="success" density="compact" inset hide-details /></div>
              </div>
            </div>

            <!-- ═══ 种子重命名 · 命名格式 ═══ -->
            <div v-if="activeSub === 'rename_basic'" class="dm-pane dm-section-card">
              <div class="dm-form-section-heading">
              <div class="dm-section-heading"><div class="dm-section-title">基础设置</div>
                  <VMenu :close-on-content-click="false"><template #activator="{ props: helpProps }"><VBtn v-bind="helpProps" variant="text" size="small" title="命名变量" aria-label="命名变量">?</VBtn></template>
                    <VCard class="dm-help-content pa-3" max-width="420"><div v-pre>Jinja2 变量：{{ title }}、{{ year }}、{{ original_name }}；剧集另有 {{ season_episode }}。条件片段使用 {% if year %}…{% endif %}。</div></VCard>
                  </VMenu>
                </div>
              </div>
              <div class="dm-switch-group"><div class="dm-switch-row"><span :id="`${controlId}-rename`">启用重命名</span><VSwitch :disabled="!canManage" v-model="form.rename_enabled" :aria-labelledby="`${controlId}-rename`" color="success" density="compact" inset hide-details /></div></div>
              <VRow class="mt-2 dm-form-grid dm-form-grid--one">
                <VCol cols="12" class="dm-form-field">
                  <VTextarea :disabled="!canManage" v-model="form.rename_movie_format" label="电影命名" placeholder="Jinja2 模板" density="compact" variant="outlined" hide-details rows="2" />
                </VCol>
              </VRow>
              <VRow class="mt-2 dm-form-grid dm-form-grid--one">
                <VCol cols="12" class="dm-form-field">
                  <VTextarea :disabled="!canManage" v-model="form.rename_tv_format" label="剧集命名" placeholder="Jinja2 模板" density="compact" variant="outlined" hide-details rows="2" />
                </VCol>
              </VRow>
            </div>

            <div v-if="activeSub === 'rename_filter'" class="dm-pane dm-section-card">
              <div class="dm-form-section-heading"><div class="dm-section-title">条件筛选</div></div>
              <VTextarea :disabled="!canManage" v-model="form.rename_exclude_dirs" label="排除目录" placeholder="每行一个" density="compact" variant="outlined" hide-details rows="2" />
            </div>

            <UploadLimitPane v-if="uploadVisited" v-show="activeMain === 'upload'" ref="uploadPane"
              :form="form" :api="props.api" :plugin-id="props.pluginId" :can-manage="canManage" :downloader-items="downloaderItems"
              :saved-config="savedDraft" :config-hydration-ready="!configHydrationLoading && !configHydrationError"
              :overview="overview" :active-main="activeMain" :active-sub="activeSub" :draft-revision="paneRevision"
              :refresh-overview="refreshOverview" @overview="overview = $event" />
            <SpeedMonitorPane v-if="monitorVisited" v-show="activeMain === 'monitor'" ref="monitorPane"
              :form="form" :api="props.api" :plugin-id="props.pluginId" :can-manage="canManage" :downloader-items="downloaderItems"
              :overview="overview" :active-main="activeMain" :active-sub="activeSub" :draft-revision="paneRevision"
              :refresh-overview="refreshOverview" @overview="overview = $event" />
            <TagToolsPane v-if="tagVisited" v-show="activeMain === 'tag'" ref="tagPane"
              :form="form" :api="props.api" :plugin-id="props.pluginId" :can-manage="canManage" :downloader-items="downloaderItems"
              :overview="overview" :active-main="activeMain" :active-sub="activeSub" :draft-revision="paneRevision"
              :refresh-overview="refreshOverview" @overview="overview = $event" />
            <div v-if="syncDeleteVisited" v-show="activeMain === 'sync_delete' && activeSub.startsWith('sync_delete_')" class="dm-pane dm-section-card">
              <SyncDeletePane :can-manage="canManage" :api="props.api" :plugin-id="props.pluginId" :form="form" mode="config"
                :section="activeMain === 'sync_delete' ? activeSub.slice('sync_delete_'.length) : ''" />
            </div>
            <div v-if="autoDeleteVisited" v-show="activeMain === 'auto_delete' && activeSub.startsWith('auto_delete_')" class="dm-pane dm-section-card">
              <AutoDeletePane :downloader-request="downloaderRequest" ref="autoDeletePane" :can-manage="canManage" :api="props.api" :plugin-id="props.pluginId" mode="config"
                :section="activeMain === 'auto_delete' ? activeSub.slice('auto_delete_'.length) : ''" :active="activeMain === 'auto_delete' && activeSub.startsWith('auto_delete_')"
                @saved="values => { Object.assign(form, values); refreshOverview() }" />
            </div>

            <!-- ═══ 做种校验 v3.0.15 · 基础设置 ═══ -->
            <div v-if="activeSub === 'seed_basic'" class="dm-pane dm-section-card">
              <div class="dm-form-section-heading">
              <div class="dm-section-title">基础设置</div>
              </div>
              <div class="dm-switch-group">
                <div class="dm-switch-row"><span :id="`${controlId}-seed`">启用自动开始做种</span><VSwitch :disabled="!canManage" v-model="form.seed_autostart" :aria-labelledby="`${controlId}-seed`" color="success" density="compact" inset hide-details /></div>
                <div class="dm-switch-row"><span :id="`${controlId}-skipverify`">跳过校验 · qBittorrent</span><VSwitch :disabled="!canManage" v-model="form.seed_skipverify" :aria-labelledby="`${controlId}-skipverify`" color="success" density="compact" inset hide-details /></div>
              </div>
              <VRow class="mt-2 dm-form-grid">
                <VCol cols="12" md="6" class="dm-form-field">
                  <VTextField :disabled="!canManage" v-model.number="form.seed_check_interval" label="检查间隔" suffix="秒" placeholder="建议 60" type="number" density="compact" variant="outlined" hide-details />
                </VCol>
                <VCol cols="12" md="6" class="dm-form-field">
                  <VTextField :disabled="!canManage" v-model.number="form.seed_max_wait_minutes" label="最大等待" suffix="分钟" type="number" density="compact" variant="outlined" hide-details />
                </VCol>
              </VRow>
            </div>

          </div>
        </section>
      </div>
      <VDivider />
      <VCardActions class="dm-actions">
        <span v-if="saveNotice" role="status" class="text-caption dm-save-notice" :class="saveProblem ? 'text-warning' : 'text-success'">{{ saveNotice }}</span>
        <div class="dm-save-buttons dm-action-pair" role="group" aria-label="配置保存操作">
          <VBtn variant="text" :disabled="saving || Boolean(uploadPane?.busy || tagPane?.busy)" @click="closeConfig">关闭</VBtn>
          <VBtn :loading="saving" :disabled="saving || configHydrationLoading || Boolean(configHydrationError) || !canManage || Boolean(autoDeletePane?.busy || tagPane?.busy || uploadPane?.busy)" color="primary" variant="flat" prepend-icon="mdi-content-save-outline" @click="saveConfig">保存配置</VBtn>
        </div>
      </VCardActions>
    </div>

    <VDialog v-model="reviewDialog" max-width="960" scrollable :persistent="Boolean(reviewPane?.busy)" @update:model-value="!$event && closeReview()">
      <VCard v-if="reviewDialog" class="dm-review-dialog dm-ui">
        <VCardTitle class="dm-review-title dm-dialog-title">同步删除 · 待处理详情<VBtn icon="mdi-close" size="small" variant="text" title="关闭待处理详情" :disabled="Boolean(reviewPane?.busy)" aria-label="关闭待处理详情" @click="closeReview" /></VCardTitle>
        <VDivider />
        <VCardText class="dm-review-content dm-dialog-body"><SyncDeletePane ref="reviewPane" :api="props.api" :plugin-id="props.pluginId" :can-manage="canManage" :initial-pending-only="true" /></VCardText>
      </VCard>
    </VDialog>
  </div>
</template>
