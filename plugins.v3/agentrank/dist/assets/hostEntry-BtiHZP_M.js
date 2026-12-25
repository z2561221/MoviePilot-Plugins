import { importShared } from './__federation_fn_import-JrT3xvdd.js';

/**
 * 将后端稳定响应解包为 data，并保留机器错误码。
 */
function isResponseEnvelope(payload) {
  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) return false
  const keys = Object.keys(payload);
  return (
    keys.length === 3 &&
    keys.every(key => ['success', 'message', 'data'].includes(key)) &&
    ['success', 'message', 'data'].every(key =>
      Object.prototype.hasOwnProperty.call(payload, key),
    )
  )
}

function unwrapResponse(response) {
  const payload = response;
  if (!isResponseEnvelope(payload)) return payload
  if (payload && typeof payload === 'object' && payload.success === false) {
    const error = new Error(payload.message || 'Agent榜单请求失败');
    error.code = 'request_failed';
    throw error
  }
  return payload.data
}

/**
 * 提取 FastAPI 字符串、对象或字段校验数组中的可读错误。
 */
function extractFastApiDetail(detail) {
  const item = Array.isArray(detail)
    ? detail.find(value => value && typeof value === 'object')
    : detail;
  if (typeof item === 'string') return { message: item, code: '' }
  if (!item || typeof item !== 'object') return { message: '', code: '' }
  const message = String(item.message || item.msg || '').trim();
  const location = Array.isArray(item.loc)
    ? item.loc.map(value => String(value)).filter(Boolean).join('.')
    : '';
  return {
    message: location && message ? `${location}: ${message}` : message,
    code: String(item.code || item.type || '').trim(),
  }
}

/**
 * 统一提取 Axios/FastAPI/普通异常中的可读错误。
 */
function normalizeApiError(error, fallback = 'Agent榜单请求失败') {
  if (isApiRequestCancellation(error)) return error
  const envelope = error?.response?.data;
  const detail = envelope?.data?.detail ?? envelope?.detail;
  const fastApiDetail = extractFastApiDetail(detail);
  const headers = error?.response?.headers || {};
  const machineCode =
    headers['x-agentrank-error-code'] ||
    headers['X-AgentRank-Error-Code'] ||
    '';
  const normalized = new Error(
    envelope?.message || fastApiDetail.message || error?.message || fallback,
  );
  normalized.code = machineCode || fastApiDetail.code || error?.code || 'request_failed';
  return normalized
}

function pluginApiPath(pluginId, path = '') {
  const instanceId = String(pluginId || '').trim();
  if (!instanceId) throw new Error('MoviePilot 插件实例 ID 未就绪')
  const endpoint = String(path || '').replace(/^\/+/, '');
  const basePath = `plugin/${encodeURIComponent(instanceId)}`;
  return endpoint ? `${basePath}/${endpoint}` : basePath
}

/**
 * 调用当前插件实例的 GET 接口，并通过 injected client 自动携带 bearer。
 */
async function getPluginApi(api, pluginId, path, params = {}, options = {}) {
  if (!api?.get) throw new Error('MoviePilot 插件 API 未就绪')
  try {
    return unwrapResponse(await api.get(pluginApiPath(pluginId, path), { ...options, params }))
  } catch (error) {
    throw normalizeApiError(error)
  }
}

/**
 * 调用当前插件实例的 POST 接口，并通过 injected client 自动携带 bearer。
 */
async function postPluginApi(api, pluginId, path, payload = {}, options = {}) {
  if (!api?.post) throw new Error('MoviePilot 插件 API 未就绪')
  try {
    return unwrapResponse(await api.post(pluginApiPath(pluginId, path), payload, options))
  } catch (error) {
    throw normalizeApiError(error)
  }
}

/**
 * 通过 MoviePilot 核心配置接口保存并重新加载当前插件实例。
 */
async function savePluginConfig(api, pluginId, payload = {}) {
  if (!api?.put) throw new Error('MoviePilot 配置 API 未就绪')
  try {
    return unwrapResponse(await api.put(pluginApiPath(pluginId), payload))
  } catch (error) {
    throw normalizeApiError(error, '插件配置保存失败')
  }
}

/** 取消是正常控制流，保留宿主原始标记供状态层和页面共同判断。 */
function isApiRequestCancellation(error) {
  return Boolean(error && typeof error === 'object' && (error.__CANCEL__ || ['ERR_CANCELED', 'CANCELLED', 'HOST_DISPOSED'].includes(error.code) || error.name === 'AbortError' || error.name === 'CanceledError'))
}

const OPTIONS_CACHE_TTL_MS = 5 * 60 * 1000;
const PROFILE_CACHE_TTL_MS = 60 * 1000;
const cacheByApi = new WeakMap();
const fallbackCacheByPlugin = new Map();

function boardNeedsRefreshAfterRun(board, progress) {
  return Boolean(
    progress?.run_id
    && !progress.active
    && board?.run_id !== progress.run_id,
  )
}

function createSharedCache() {
  return {
    options: null,
    optionsUpdatedAt: 0,
    optionsRequest: null,
    profiles: new Map(),
  }
}

function sharedCacheFor(api, pluginId) {
  api = api?.[Symbol.for('agentrank:api-cache-source')] || api;
  const instanceId = String(pluginId || '').trim();
  if (!api || !['object', 'function'].includes(typeof api)) {
    if (!fallbackCacheByPlugin.has(instanceId)) {
      fallbackCacheByPlugin.set(instanceId, createSharedCache());
    }
    return fallbackCacheByPlugin.get(instanceId)
  }
  if (!cacheByApi.has(api)) cacheByApi.set(api, new Map());
  const scopedCaches = cacheByApi.get(api);
  if (!scopedCaches.has(instanceId)) scopedCaches.set(instanceId, createSharedCache());
  return scopedCaches.get(instanceId)
}

function isFresh(updatedAt, ttl) {
  return updatedAt > 0 && Date.now() - updatedAt < ttl
}

function emptyBoard(profileId, username = '') {
  return {
    profile_id: profileId,
    username,
    run_id: '',
    status: 'idle',
    recommendations: [],
    generated_at: '',
    revision: 0,
    consumption: null,
    message: '尚未生成榜单',
  }
}

function emptyProfile(profileId, username = '') {
  return {
    profile_id: profileId,
    username,
    summary: '',
    tags: [],
    negative_tags: [],
    playback_count: 0,
    run_id: '',
    generated_at: '',
  }
}

function emptyRunProgress(profileId, username = '') {
  return {
    profile_id: profileId,
    username,
    run_id: '',
    status: 'idle',
    stage: '',
    stage_index: 0,
    stage_total: 7,
    message: '尚未生成榜单',
    active: false,
    agent_active: false,
    revision: 0,
  }
}

function clearRankCache(api, pluginId) {
  const cache = sharedCacheFor(api, pluginId);
  cache.options = null;
  cache.optionsUpdatedAt = 0;
  cache.optionsRequest = null;
  cache.profiles.clear();
}

function createRankCache({
  sharedCache, boardOnly, activeProfileScope, getApi, runOperation, retryForProfile, requireCurrentProfile,
  selectedProfileId, selectedIdentity, identities, ensureSecondaryScope, isDisposed,
  options, overview, board, profile, learningHealth, history, historyMeta, boardHistory, boardHistoryMeta,
}) {
  function invalidateProfileCache(profileId = selectedProfileId.value) {
    if (!profileId) return
    for (const key of [profileId, `board:${profileId}`]) {
      const entry = sharedCache.profiles.get(key);
      if (entry) {
        entry.updatedAt = 0;
        entry.generation += 1;
      }
    }
  }

  async function refreshProfileAfterMutation(profileId = selectedProfileId.value) {
    invalidateProfileCache(profileId);
    if (isDisposed() || selectedProfileId.value !== profileId) return
    await Promise.allSettled([loadProfileData(profileId, { force: true })]);
  }

  function applyOptions(value) {
    options.value = value || options.value;
    const candidates = identities.value.map(identity => identity.profile_id);
    if (!candidates.includes(selectedProfileId.value)) {
      const preferred = options.value.default_profile_id || options.value.config?.default_profile_id;
      selectedProfileId.value = candidates.includes(preferred) ? preferred : candidates[0] || '';
    }
    ensureSecondaryScope(selectedProfileId.value);
    return options.value
  }

  function fetchOptions() {
    if (!sharedCache.optionsRequest) {
      const request = getApi('config/options', { discover: false })
        .then(value => {
          if (sharedCache.optionsRequest !== request) return value
          sharedCache.options = value;
          sharedCache.optionsUpdatedAt = Date.now();
          return value
        })
        .finally(() => {
          if (sharedCache.optionsRequest === request) sharedCache.optionsRequest = null;
        });
      sharedCache.optionsRequest = request;
    }
    return sharedCache.optionsRequest
  }

  async function loadOptions({ force = false } = {}) {
    if (isDisposed()) return null
    const cached = sharedCache.options;
    if (cached) {
      applyOptions(cached);
      if (!force) {
        if (!isFresh(sharedCache.optionsUpdatedAt, OPTIONS_CACHE_TTL_MS)) {
          void runOperation(
            'options',
            async ({ isCurrent }) => {
              const value = await fetchOptions();
              return isCurrent() ? applyOptions(value) : value
            },
            () => loadOptions({ force: true }),
            { globalError: false, throwOnError: false, fallback: cached },
          );
        }
        return cached
      }
    }
    return runOperation(
      'options',
      async ({ isCurrent }) => {
        const value = await fetchOptions();
        return isCurrent() ? applyOptions(value) : value
      },
      () => loadOptions({ force: true }),
      { legacyLoading: cached ? '' : 'options' },
    )
  }

  function profileCacheEntry(profileId) {
    const key = boardOnly ? `board:${profileId}` : profileId;
    if (!sharedCache.profiles.has(key)) {
      sharedCache.profiles.set(key, { value: null, updatedAt: 0, request: null, generation: 0 });
    }
    return sharedCache.profiles.get(key)
  }

  function applyProfileData(data, profileId) {
    const username = selectedIdentity.value?.username || '';
    if (boardOnly) {
      board.value = data || emptyBoard(profileId, username);
      return board.value
    }
    const overviewData = data || { profile_id: profileId, username };
    const recentHistory = Array.isArray(overviewData.history)
      ? overviewData.history
      : overviewData.latest_run ? [overviewData.latest_run] : [];
    overview.value = overviewData;
    board.value = overviewData.board || emptyBoard(profileId, username);
    profile.value = overviewData.profile || emptyProfile(profileId, username);
    learningHealth.value = overviewData.learning_health || null;
    // An overview is a preview. Never replace a requested page with its shorter history.
    if (historyRequested) return overviewData
    history.value = recentHistory;
    historyMeta.value = {
      total: Number(overviewData.history_total ?? recentHistory.length),
      page: 1,
      page_size: 15,
    };
    return overviewData
  }

  function fetchProfileData(profileId, entry) {
    if (!entry.request) {
      const generation = entry.generation;
      const request = getApi(boardOnly ? 'board' : 'overview', { profile_id: profileId })
        .then(value => {
          if (generation !== entry.generation) {
            if (entry.request === request) entry.request = null;
            if (isDisposed() && !entry.request) return null
            return fetchProfileData(profileId, entry)
          }
          entry.value = value;
          entry.updatedAt = Date.now();
          return value
        })
        .finally(() => {
          if (entry.request === request) entry.request = null;
        });
      entry.request = request;
    }
    return entry.request
  }

  async function loadProfileData(profileId = selectedProfileId.value, { force = false } = {}) {
    if (!profileId || isDisposed()) return null
    requireCurrentProfile(profileId);
    ensureSecondaryScope(profileId);
    const entry = profileCacheEntry(profileId);
    const cached = entry.value;
    if (cached) {
      if (!force || !board.value?.run_id) applyProfileData(cached, profileId);
      if (!force) {
        if (!isFresh(entry.updatedAt, PROFILE_CACHE_TTL_MS)) {
          void runOperation(
            'profile',
            async ({ isCurrent }) => {
              const value = await fetchProfileData(profileId, entry);
              if (isCurrent() && selectedProfileId.value === profileId) applyProfileData(value, profileId);
              return value
            },
            retryForProfile(profileId, () => loadProfileData(profileId, { force: true })),
            { globalError: false, throwOnError: false, fallback: cached },
          );
        }
        return cached
      }
    }
    return runOperation(
      'profile',
      async ({ isCurrent }) => {
        const value = await fetchProfileData(profileId, entry);
        if (!isCurrent() || selectedProfileId.value !== profileId) return value
        return applyProfileData(value, profileId)
      },
      retryForProfile(profileId, () => loadProfileData(profileId, { force: true })),
      { legacyLoading: cached ? '' : 'data' },
    )
  }

  let historyRequested = false;
  function resetHistoryRequest() {
    historyRequested = false;
  }

  async function loadHistory(page = 1, pageSize = 15) {
    const targetProfile = activeProfileScope();
    if (!targetProfile) return []
    historyRequested = true;
    return runOperation(
      'history',
      async ({ isCurrent }) => {
        const result = await getApi('run-history', {
          profile_id: targetProfile,
          page,
          page_size: pageSize,
        });
        if (!isCurrent() || selectedProfileId.value !== targetProfile) return result?.items || []
        history.value = result?.items || [];
        historyMeta.value = {
          total: result?.total || 0,
          page: result?.page || page,
          page_size: result?.page_size || pageSize,
        };
        return history.value
      },
      retryForProfile(targetProfile, () => loadHistory(page, pageSize)),
      { globalError: false },
    )
  }

  async function loadBoardHistory(page = 1, pageSize = 10) {
    const targetProfile = activeProfileScope();
    if (!targetProfile) return []
    return runOperation(
      'board-history',
      async ({ isCurrent }) => {
        const result = await getApi('board-history', {
          profile_id: targetProfile,
          page,
          page_size: pageSize,
        });
        if (!isCurrent() || selectedProfileId.value !== targetProfile) return result?.items || []
        boardHistory.value = result?.items || [];
        boardHistoryMeta.value = {
          total: result?.total || 0,
          page: result?.page || page,
          page_size: result?.page_size || pageSize,
          notice: result?.notice || '',
          legacy_fallback: Boolean(result?.legacy_fallback),
        };
        return boardHistory.value
      },
      retryForProfile(targetProfile, () => loadBoardHistory(page, pageSize)),
      { globalError: false },
    )
  }

  return {
    invalidateProfileCache, refreshProfileAfterMutation, loadOptions, loadProfileData,
    loadHistory, loadBoardHistory, resetHistoryRequest,
  }
}

const statusMetaFor = status => ({
  idle: { text: '待生成', color: 'default' },
  running: { text: '运行中', color: 'primary' },
  success: { text: '已完成', color: 'success' },
  sample_insufficient: { text: '样本不足', color: 'warning' },
  candidate_insufficient: { text: '候选不足', color: 'warning' },
  recommendation_incomplete: { text: '榜单不足', color: 'warning' },
  recommendation_degraded: { text: '降级榜单', color: 'warning' },
  agent_failed: { text: 'Agent失败', color: 'error' },
  validation_failed: { text: '校验失败', color: 'error' },
  subscription_partial_failed: { text: '部分订阅失败', color: 'warning' },
  profile_agent_failed: { text: '画像生成失败', color: 'error' },
  profile_validation_failed: { text: '画像校验失败', color: 'error' },
  policy_failed: { text: '策略生成失败', color: 'error' },
  policy_superseded: { text: '策略已过期', color: 'warning' },
  candidate_failed: { text: '候选采集失败', color: 'error' },
  candidate_filter_failed: { text: '候选过滤失败', color: 'error' },
  candidate_snapshot_failed: { text: '候选快照失败', color: 'error' },
  ranking_agent_failed: { text: '排序生成失败', color: 'error' },
  ranking_validation_failed: { text: '排序校验失败', color: 'error' },
  ranking_save_failed: { text: '榜单保存失败', color: 'error' },
  runtime_exception: { text: '运行异常', color: 'error' },
  }[status] || { text: '运行异常', color: 'error' });

function formatTime(value, empty = '—') {
  if (!value) return empty
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '时间未知' : date.toLocaleString()
}

function mediaTypeLabel(value) {
  return ({ movie: '电影', tv: '剧集', anime: '动漫' })[value] || '其他类型'
}

function fitScoreValue(item) {
  const rawScore = item?.fit_score;
  if (rawScore === null || rawScore === undefined || rawScore === '') return null
  if (!['number', 'string'].includes(typeof rawScore) || !String(rawScore).trim()) return null
  const score = Number(rawScore);
  return Number.isFinite(score) && score >= 0 && score <= 100 ? Math.round(score) : null
}

function fitScoreText(item) {
  const score = fitScoreValue(item);
  return score === null ? '—' : `${score}分`
}

function cleanTags(tags) {
  if (!Array.isArray(tags)) return []
  return [...new Set(tags.filter(tag => typeof tag === 'string').map(tag => tag.trim()).filter(Boolean))]
}

const _export_sfc = (sfc, props) => {
  const target = sfc.__vccOpts || sfc;
  for (const [key, val] of props) {
    target[key] = val;
  }
  return target;
};

// 此文件由 build:plugin-sdk 自动生成，请修改 src/sdk/plugin.ts 或 src/types/agentHost.ts。
/** SDK 主版本；不兼容变更使用新的主版本和公开目录。 */
const PLUGIN_HOST_SDK_VERSION = 1;
/** 字符串键可在宿主与独立构建的插件之间共享。 */
const PLUGIN_HOST_SDK_KEY = 'moviepilot:sdk';
/** 识别可消费的 SDK 主版本；旧宿主或未知版本不能被当作 v1 调用。 */
function isPluginHostSDK(value) {
    if (!value || typeof value !== 'object')
        return false;
    const candidate = value;
    return (candidate.apiVersion === PLUGIN_HOST_SDK_VERSION &&
        typeof candidate.hostVersion === 'string' &&
        typeof candidate.supports === 'function' &&
        Array.isArray(candidate.capabilities) &&
        !!candidate.context &&
        typeof candidate.context.pluginId === 'string' &&
        !!candidate.api &&
        typeof candidate.api.get === 'function');
}

const {inject,onActivated,onBeforeUnmount,onDeactivated,ref: ref$1,watch: watch$1} = await importShared('vue');

/** Resolve at call time: SDK api/context are live getters, not a snapshot. */
function resolvePluginHost(props, injected = null) {
  const sdk = isPluginHostSDK(props.hostSdk) ? props.hostSdk
    : isPluginHostSDK(injected) ? injected : null;
  return { sdk, api: sdk ? sdk.api : props.api,
    pluginId: sdk ? sdk.context.pluginId : props.pluginId }
}

function usePluginHost(props, options = {}) {
  const injected = inject(PLUGIN_HOST_SDK_KEY, null);
  const legacySubscribe = inject('moviepilot:nativeSubscribe', null);
  const active = ref$1(true);
  let revision = 0;
  let removeBack;
  const resolve = () => resolvePluginHost(props, injected);
  const clearBack = () => { removeBack?.(); removeBack = undefined; };
  const bindBack = () => {
    clearBack();
    const sdk = resolve().sdk;
    if (active.value && options.onBack && sdk?.supports('navigation.back') && sdk.navigation?.onBack) {
      removeBack = sdk.navigation.onBack(() => active.value && options.onBack() === true);
    }
  };
  watch$1(() => [resolve().sdk, resolve().api, resolve().pluginId], () => {
    revision += 1;
    bindBack();
  }, { immediate: true, flush: 'sync' });
  onDeactivated(() => { active.value = false; revision += 1; clearBack(); });
  onActivated(() => {
    const wasInactive = !active.value;
    active.value = true;
    bindBack();
    if (wasInactive) options.onResume?.();
  });
  onBeforeUnmount(() => { active.value = false; revision += 1; clearBack(); });
  const resolvedProps = new Proxy(props, {
    get(target, key) {
      const selected = resolve();
      if (key === 'api') return selected.api
      if (key === 'pluginId') return selected.pluginId
      if (key === 'hostSdk') return selected.sdk
      if (key === 'nativeSubscribe') {
        if (selected.sdk?.supports('subscription.create') && typeof selected.sdk.subscriptions?.create === 'function') {
          return selected.sdk.subscriptions.create
        }
        return props.nativeSubscribe || legacySubscribe
      }
      return Reflect.get(target, key)
    },
  });
  return {
    props: resolvedProps,
    get nativeSubscribe() { return resolvedProps.nativeSubscribe },
    get sdk() { return resolve().sdk },
    get api() { return resolve().api },
    get pluginId() { return resolve().pluginId },
    get active() { return active.value },
    capture() {
      const owner = resolve();
      const stamp = revision;
      return { ...owner, current: () => {
        const now = resolve();
        return active.value && stamp === revision && owner.sdk === now.sdk
          && owner.api === now.api && owner.pluginId === now.pluginId
      } }
    },
    close(fallback) {
      const sdk = resolve().sdk;
      if (sdk?.supports('navigation.close') && sdk.navigation?.close) return sdk.navigation.close()
      return fallback()
    },
  }
}

const {defineComponent,h,ref,shallowRef,watch} = await importShared('vue');

/** A host identity owns a whole UI instance, including its state caches and timers. */
function createHostEntry(Component, { closeContainer = false } = {}) {
  return defineComponent({
    name: 'AgentRankHostEntry',
    inheritAttrs: false,
    props: { ...Component.props, hostSdk: { type: Object, default: null } },
    emits: ['close', 'switch', 'save', 'layout'],
    setup(props, { attrs, emit }) {
      const child = ref(null);
      const host = usePluginHost(props, { onBack: () => child.value?.handleBack?.() === true });
      const identity = ref(0);
      const client = shallowRef(null);
      watch(() => [host.sdk, host.api, host.pluginId, host.active], () => {
        const owner = host.capture();
        identity.value += 1;
        const checkOwner = () => {
          if (!owner.current()) throw Object.assign(new Error('页面已退出'), { code: 'HOST_DISPOSED' })
        };
        client.value = owner.api && new Proxy(owner.api, {
          get(target, key) {
            if (key === Symbol.for('agentrank:api-cache-source')) return target[key] || target
            const method = Reflect.get(target, key);
            if (typeof method !== 'function') return method
            return async (...args) => {
              checkOwner();
              try {
                return await method.apply(target, args)
              } finally {
                checkOwner();
              }
            }
          },
        });
      }, { immediate: true, flush: 'sync' });
      return () => host.active ? h(Component, {
        ...attrs, ...props, key: identity.value, ref: child,
        api: client.value, pluginId: host.pluginId, hostSdk: host.sdk,
        sourcePluginId: host.sdk?.context.sourcePluginId || props.sourcePluginId,
        nativeSubscribe: host.nativeSubscribe,
        onClose: () => closeContainer ? host.close(() => emit('close')) : emit('close'),
        onSwitch: (...args) => emit('switch', ...args),
        onSave: (...args) => emit('save', ...args),
        onLayout: (...args) => emit('layout', ...args),
      }) : null
    },
  })
}

export { _export_sfc as _, clearRankCache as a, cleanTags as b, createHostEntry as c, statusMetaFor as d, fitScoreText as e, formatTime as f, getPluginApi as g, boardNeedsRefreshAfterRun as h, isApiRequestCancellation as i, isPluginHostSDK as j, emptyBoard as k, sharedCacheFor as l, mediaTypeLabel as m, emptyRunProgress as n, emptyProfile as o, postPluginApi as p, createRankCache as q, savePluginConfig as s, unwrapResponse as u };
