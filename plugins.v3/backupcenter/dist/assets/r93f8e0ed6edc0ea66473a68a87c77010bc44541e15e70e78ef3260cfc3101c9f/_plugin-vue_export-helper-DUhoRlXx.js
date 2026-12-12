import { importShared } from './__federation_fn_import-JrT3xvdd.js';

const MAX_NATIVE_FILE_BYTES = 15 * 1024 * 1024;

function fileBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const data = String(reader.result || '');
      const comma = data.indexOf(',');
      if (comma < 0) reject(new Error('文件读取失败'));
      else resolve(data.slice(comma + 1));
    };
    reader.onerror = () => reject(new Error('文件读取失败'));
    reader.onabort = () => reject(Object.assign(new Error('已取消'), { code: 'CANCELLED' }));
    reader.readAsDataURL(blob);
  })
}

/** Native sharing returns an actual completion/cancellation; Web only starts a download. */
async function deliverFile(blob, fileName, sdk, isCurrent = () => true) {
  if (!isCurrent()) return 'stale'
  const safeName = String(fileName || 'export.bin').replace(/[<>:"/\\|?*\u0000-\u001f]/g, '_');
  if (sdk?.supports('native.device') && sdk.native?.device) {
    const device = sdk.native.device;
    if (typeof device.share !== 'function') throw new Error('当前客户端不支持文件分享，请使用网页下载')
    if (blob.size > MAX_NATIVE_FILE_BYTES) {
      throw new Error('文件超过当前 App 的 15 MiB 分享上限，请在网页下载；原文件不会被删除')
    }
    if (typeof device.getCapabilities === 'function') {
      const capabilities = await device.getCapabilities();
      if (!isCurrent()) return 'stale'
      if (!capabilities?.capabilities?.includes('device.share')) {
        throw new Error('当前客户端不支持文件分享，请使用网页下载')
      }
    }
    const base64 = await fileBase64(blob);
    if (!isCurrent()) return 'stale'
    const result = await device.share({ base64, fileName: safeName, mimeType: blob.type || 'application/octet-stream' });
    if (!isCurrent()) return 'stale'
    if (result?.cancelled === true || result?.completed === false) return 'cancelled'
    if (result?.completed !== true) throw new Error('未收到文件分享完成回执，请核对保存结果')
    return 'shared'
  }
  const href = URL.createObjectURL(blob);
  try {
    const anchor = document.createElement('a');
    anchor.href = href;
    anchor.download = safeName;
    document.body.appendChild(anchor);
    try { anchor.click(); } finally { anchor.remove(); }
  } finally {
    setTimeout(() => URL.revokeObjectURL(href), 1000);
  }
  return 'downloaded'
}

function isRequestCancellation(error) {
  return Boolean(error && (error.__CANCEL__ || ['ERR_CANCELED', 'CANCELLED', 'HOST_DISPOSED'].includes(error.code)
    || error.name === 'AbortError' || error.name === 'CanceledError'))
}

const RESPONSE_ENVELOPE_KEYS = ['data', 'message', 'success'];

function resolvePluginId(pluginId, fallback = 'BackupCenter') {
  const value = String(pluginId || '').trim();
  return value || fallback
}

function pluginApiPath(pluginId, path) {
  const suffix = String(path || '');
  return `plugin/${encodeURIComponent(resolvePluginId(pluginId))}${suffix ? `/${suffix}` : ''}`
}

function isResponseEnvelope(response) {
  if (!response || typeof response !== 'object' || Array.isArray(response)) return false
  const keys = Object.keys(response).sort();
  return keys.length === RESPONSE_ENVELOPE_KEYS.length
    && keys.every((key, index) => key === RESPONSE_ENVELOPE_KEYS[index])
}

function readEnvelopeData(response, fallback = '备份中心请求失败') {
  if (!isResponseEnvelope(response)) return response
  if (!response.success) {
    throw new Error(response.message || fallback)
  }
  return response.data
}

function normalizeApiError(error, fallback = '备份中心请求失败') {
  if (isRequestCancellation(error)) return error
  const payload = error?.payload || error?.response?.data;
  return new Error(payload?.message || error?.message || fallback)
}

async function getPluginApi(api, pluginId, path) {
  if (!api?.get) throw new Error('MoviePilot 插件 API 未就绪')
  try {
    const response = await api.get(pluginApiPath(pluginId, path), {
      feedback: 'silent',
    });
    return readEnvelopeData(response)
  } catch (error) {
    throw normalizeApiError(error)
  }
}

async function getPluginConfig(api, pluginId) {
  if (!api?.get) throw new Error('MoviePilot 配置 API 未就绪')
  try {
    const response = await api.get(pluginApiPath(pluginId, 'config'), {
      feedback: 'silent',
    });
    return readEnvelopeData(response, '备份中心配置读取失败')
  } catch (error) {
    throw normalizeApiError(error, '备份中心配置读取失败')
  }
}

async function postPluginApi(api, pluginId, path, payload = {}) {
  if (!api?.post) throw new Error('MoviePilot 插件 API 未就绪')
  try {
    const response = await api.post(pluginApiPath(pluginId, path), payload, {
      feedback: 'silent',
    });
    return readEnvelopeData(response)
  } catch (error) {
    throw normalizeApiError(error)
  }
}

async function savePluginConfig(api, pluginId, payload = {}) {
  if (!api?.put) throw new Error('MoviePilot 配置 API 未就绪')
  try {
    const response = await api.put(pluginApiPath(pluginId, ''), payload, {
      feedback: 'silent',
    });
    return readEnvelopeData(response, '备份中心配置保存失败')
  } catch (error) {
    throw normalizeApiError(error, '备份中心配置保存失败')
  }
}

async function downloadBackup(api, pluginId, backupId, downloadName = '', isCurrent = () => true, sdk = null) {
  if (!api?.get) throw new Error('MoviePilot 插件 API 未就绪')
  try {
    const response = await api.get(pluginApiPath(pluginId, `backups/${backupId}/export`), {
      responseType: 'blob',
      feedback: 'silent',
    });
    if (!isCurrent()) return
    const blob = response instanceof Blob ? response : new Blob([response]);
    const safeName = String(downloadName || '')
      .replace(/[<>:"/\\|?*\u0000-\u001f]/g, ' ')
      .replace(/\s+/g, ' ')
      .trim();
    return await deliverFile(blob, `${safeName || `BackupCenter-${backupId}`}.zip`, sdk, isCurrent)
  } catch (error) {
    throw normalizeApiError(error, '备份包下载失败')
  }
}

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
  return {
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
    async confirm(message, fallback) {
      const sdk = resolve().sdk;
      if (sdk?.supports('ui.confirm') && typeof sdk.ui?.confirm === 'function') {
        return (await sdk.ui.confirm({ title: '确认操作', content: message, type: 'warn' })) === true
      }
      return fallback(message) === true
    },
    close(fallback) {
      const sdk = resolve().sdk;
      if (sdk?.supports('navigation.close') && sdk.navigation?.close) return sdk.navigation.close()
      return fallback()
    },
  }
}

const _export_sfc = (sfc, props) => {
  const target = sfc.__vccOpts || sfc;
  for (const [key, val] of props) {
    target[key] = val;
  }
  return target;
};

export { _export_sfc as _, getPluginApi as a, downloadBackup as d, getPluginConfig as g, isRequestCancellation as i, postPluginApi as p, savePluginConfig as s, usePluginHost as u };
