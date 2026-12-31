import { importShared } from './__federation_fn_import-JrT3xvdd.js';

function toPosterThumbnail(url) {
  const value = String(url || '').trim();
  if (!value) return ''

  const thumbnail = value.replace(/\/(?:original|w500)\//, '/w200/');
  if (/^https?:\/\/[^/]*doubanio\.com\//i.test(thumbnail)) {
    return `api/v1/system/img/0?imgurl=${encodeURIComponent(thumbnail)}&cache=true`
  }
  return thumbnail
}

const SLOW_REQUEST_MS = 1500;

function timeoutError(path, timeoutMs) {
  const error = new Error(`请求超时（${Math.ceil(timeoutMs / 1000)} 秒）：${path}`);
  error.code = 'PLUGIN_API_TIMEOUT';
  return error
}

async function getWithTimeout(api, url, path, timeoutMs, options = {}) {
  const requestOptions = { ...options };
  if (!timeoutMs) return api.get(url, requestOptions)

  const controller = typeof AbortController === 'function' ? new AbortController() : null;
  const callerSignal = requestOptions.signal;
  let relayAbort;
  if (controller) {
    requestOptions.signal = controller.signal;
    if (callerSignal) {
      relayAbort = () => controller.abort();
      if (callerSignal.aborted) relayAbort();
      else callerSignal.addEventListener('abort', relayAbort, { once: true });
    }
  }
  let timeoutId;
  const request = Promise.resolve().then(() => api.get(url, requestOptions));
  const timeout = new Promise((_, reject) => {
    timeoutId = setTimeout(() => {
      const error = timeoutError(path, timeoutMs);
      reject(error);
      controller?.abort();
    }, timeoutMs);
  });

  try {
    return await Promise.race([request, timeout])
  } finally {
    clearTimeout(timeoutId);
    if (relayAbort) callerSignal.removeEventListener('abort', relayAbort);
  }
}

function pluginPath(pluginId, path = '') {
  const normalizedId = String(pluginId || '').trim();
  if (!normalizedId) throw new Error('缺少 MoviePilot 注入的 pluginId')
  const suffix = String(path || '').replace(/^\/+/, '');
  return suffix ? `plugin/${normalizedId}/${suffix}` : `plugin/${normalizedId}`
}

async function getPluginApi(api, pluginId, path, options = {}) {
  if (!api?.get) throw new Error('缺少 MoviePilot 注入的 api.get')
  const timeoutMs = Math.max(0, Number(options.timeoutMs) || 0);
  const requestOptions = { ...options };
  delete requestOptions.timeoutMs;
  const startedAt = Date.now();
  try {
    const response = await getWithTimeout(api, pluginPath(pluginId, path), path, timeoutMs, requestOptions);
    return response
  } finally {
    const elapsedMs = Date.now() - startedAt;
    if (timeoutMs && elapsedMs >= SLOW_REQUEST_MS) {
      console.warn(`[DoubanCenter] GET ${path} ${elapsedMs}ms`);
    }
  }
}

async function postPluginApi(api, pluginId, path, payload = {}) {
  if (!api?.post) throw new Error('缺少 MoviePilot 注入的 api.post')
  return await api.post(pluginPath(pluginId, path), payload)
}

async function getPluginConfig(api, pluginId) {
  if (!api?.get) throw new Error('缺少 MoviePilot 配置 API')
  const response = await api.get(pluginPath(pluginId));
  if (response?.success === false) throw new Error(response?.message || '插件配置读取失败')
  return response?.data ?? response
}

async function savePluginConfig(api, pluginId, payload = {}) {
  if (!api?.put) throw new Error('缺少 MoviePilot 配置 API')
  const response = await api.put(pluginPath(pluginId), payload);
  if (response?.success === false) throw new Error(response?.message || '插件配置保存失败')
  return response?.data ?? response
}

async function openNativeSubscription(nativeSubscribe, media) {
  const result = await nativeSubscribe(media);
  if (result?.success !== true) {
    throw Object.assign(new Error(result?.message || '未能打开 MP 原生订阅窗口'), { code: result?.code })
  }
  return result
}

function isApiRequestCancellation(error) {
  return Boolean(error && typeof error === 'object' && (error.__CANCEL__ || ['ERR_CANCELED', 'CANCELLED', 'HOST_DISPOSED'].includes(error.code) || error.name === 'AbortError' || error.name === 'CanceledError'))
}

const {getCurrentInstance,nextTick,onActivated: onActivated$1,onBeforeUnmount: onBeforeUnmount$1,onDeactivated: onDeactivated$1,onScopeDispose,watch: watch$1} = await importShared('vue');


// 请求归属覆盖实例切换、路由离开、KeepAlive 失活和卸载。
function useRequestScope(owner, onInvalidate = () => {}, onResume = () => {}) {
  let active = true;
  let available = true;
  let disposed = false;
  let navigation = 0;
  let epoch = 0;
  const timers = new Map();
  function invalidate() {
    epoch += 1;
    for (const [timer, finish] of timers) {
      clearTimeout(timer);
      finish(false);
    }
    timers.clear();
    onInvalidate();
  }
  function pause() { active = false; invalidate(); }
  function resume() {
    if (available && !disposed) {
      const wasInactive = !active;
      active = true;
      if (instance && wasInactive) onResume();
    }
  }
  function deactivate() { available = false; pause(); }
  const keys = () => { const value = owner(); return Array.isArray(value) ? value : [value] };
  function capture() {
    const generation = epoch;
    const identity = keys();
    return () => active && generation === epoch && identity.every((value, index) => value === keys()[index])
  }
  function wait(ms) {
    if (!active) return Promise.resolve(false)
    return new Promise(resolve => {
      const timer = setTimeout(() => { timers.delete(timer); resolve(true); }, ms);
      timers.set(timer, resolve);
    })
  }
  function later(callback, ms) {
    const current = capture();
    void wait(ms).then(finished => { if (finished && current()) callback(); });
  }
  watch$1(owner, () => { invalidate(); if (instance && active) onResume(); }, { flush: 'sync' });
  const instance = getCurrentInstance();
  const cleanups = [];
  if (instance) {
    onBeforeUnmount$1(deactivate);
    onDeactivated$1(deactivate);
    onActivated$1(() => { available = true; resume(); });
    // 使用宿主已有 router 的公开守卫，避免引入第二份 vue-router。
    const router = instance.proxy?.$router;
    if (router?.beforeEach) cleanups.push(router.beforeEach((to, from) => {
      if (to.path !== from.path) { navigation += 1; pause(); }
    }));
    if (router?.afterEach) cleanups.push(router.afterEach(async () => {
      const currentNavigation = navigation;
      // 导航结束后等待卸载/失活钩子；仍显示的复用组件和取消导航才能恢复。
      await nextTick();
      if (currentNavigation === navigation) resume();
    }));
  }
  onScopeDispose(() => {
    disposed = true;
    deactivate();
    for (const cleanup of cleanups) cleanup?.();
  });
  return { capture, invalidate, pause, resume, wait, later, isActive: () => active }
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

const {inject,onActivated,onBeforeUnmount,onDeactivated,ref,watch} = await importShared('vue');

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
  const active = ref(true);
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
  watch(() => [resolve().sdk, resolve().api, resolve().pluginId], () => {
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

export { _export_sfc as _, usePluginHost as a, getPluginConfig as b, getPluginApi as g, isApiRequestCancellation as i, openNativeSubscription as o, postPluginApi as p, savePluginConfig as s, toPosterThumbnail as t, useRequestScope as u };
