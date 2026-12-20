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
async function getPluginApi(api, pluginId, path, params = {}) {
  if (!api?.get) throw new Error('MoviePilot 插件 API 未就绪')
  try {
    return unwrapResponse(await api.get(pluginApiPath(pluginId, path), { params }))
  } catch (error) {
    throw normalizeApiError(error)
  }
}

/**
 * 调用当前插件实例的 POST 接口，并通过 injected client 自动携带 bearer。
 */
async function postPluginApi(api, pluginId, path, payload = {}) {
  if (!api?.post) throw new Error('MoviePilot 插件 API 未就绪')
  try {
    return unwrapResponse(await api.post(pluginApiPath(pluginId, path), payload))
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
        // Reject a late result before business state or chained requests can use it.
        client.value = owner.api && new Proxy(owner.api, {
          get(target, key) {
            if (key === Symbol.for('agentrank:api-cache-source')) return target
            const method = Reflect.get(target, key);
            if (typeof method !== 'function') return method
            return async (...args) => {
              if (!owner.current()) throw Object.assign(new Error('页面已退出'), {code:'HOST_DISPOSED'})
              const result = await method.apply(target, args);
              if (!owner.current()) throw Object.assign(new Error('页面已退出'), {code:'HOST_DISPOSED'})
              return result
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

export { _export_sfc as _, isPluginHostSDK as a, createHostEntry as c, getPluginApi as g, isApiRequestCancellation as i, postPluginApi as p, savePluginConfig as s, unwrapResponse as u };
