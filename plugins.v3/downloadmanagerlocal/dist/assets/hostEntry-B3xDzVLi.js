import { importShared } from './__federation_fn_import-JrT3xvdd.js';

function isStandardEnvelope(response) {
  if (!response || typeof response !== 'object' || Array.isArray(response)) return false
  const keys = Object.keys(response).sort();
  return keys.length === 3
    && keys[0] === 'data'
    && keys[1] === 'message'
    && keys[2] === 'success'
    && typeof response.success === 'boolean'
    && typeof response.message === 'string'
}

function pluginPath(pluginId, path = '') {
  const normalizedId = String(pluginId || '').trim();
  if (!normalizedId) throw new Error('缺少 MoviePilot 注入的 pluginId')
  const suffix = String(path || '').replace(/^\/+/, '');
  return suffix ? `plugin/${normalizedId}/${suffix}` : `plugin/${normalizedId}`
}

function unwrapResponse(response) {
  if (!isStandardEnvelope(response)) return response
  if (!response.success) {
    const error = new Error(response.message || '请求失败');
    error.name = 'PluginApiError';
    error.payload = response;
    throw error
  }
  return response.data
}
function isApiRequestCancellation(reason) {
  if (!reason || typeof reason !== 'object') return false
  return Boolean(reason.__CANCEL__) || ['ERR_CANCELED', 'CANCELLED', 'HOST_DISPOSED'].includes(reason.code)
    || reason.name === 'AbortError' || reason.name === 'CanceledError'
}
async function postPluginApi(api, pluginId, path, payload = {}, options = {}) {
  if (!api?.post) throw new Error('MoviePilot 插件 API 未就绪')
  const params = new URLSearchParams();
  Object.entries(payload || {}).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') params.set(key, value);
  });
  const query = params.toString();
  const url = `${pluginPath(pluginId, path)}${query ? `?${query}` : ''}`;
  const response = await api.post(url, payload, options);
  return unwrapResponse(response)
}
async function postPluginJsonApi(api, pluginId, path, payload = {}, options = {}) {
  if (!api?.post) throw new Error('MoviePilot 插件 API 未就绪')
  const response = await api.post(pluginPath(pluginId, path), payload, options);
  return unwrapResponse(response)
}
async function getPluginApi(api, pluginId, path, options = {}) {
  if (!api?.get) throw new Error('MoviePilot 插件 API 未就绪')
  const response = await api.get(pluginPath(pluginId, path), options);
  return unwrapResponse(response)
}

const permissionSessions = new WeakMap();

function permissionSession(api) {
  const responses = api.interceptors?.response;
  const key = typeof responses?.use === 'function' ? responses : api;
  let session = permissionSessions.get(key);
  if (!session) {
    session = { entry: null };
    permissionSessions.set(key, session);
    if (typeof responses?.use === 'function') {
      responses.use(value => value, error => {
        if ([401, 403].includes(error?.response?.status)) session.entry = null;
        return Promise.reject(error)
      });
    }
  }
  return session
}

async function getManagementPermission(api, { signal, timeoutMs = 8000, refresh = false } = {}) {
  if (!api?.get) throw new Error('MoviePilot 登录接口未就绪')
  const session = permissionSession(api);
  if (refresh) session.entry = null;
  const controller = new AbortController();
  let timer;
  let rejectWait;
  let entry;
  let ownsEntry = false;
  const interrupted = new Promise((_resolve, reject) => { rejectWait = reject; });
  const cancel = () => {
    const error = new Error('权限核验被中断');
    error.name = 'AbortError';
    rejectWait(error);
    controller.abort();
  };
  try {
    if (signal?.aborted) cancel();
    else signal?.addEventListener('abort', cancel, { once: true });
    timer = setTimeout(() => {
      const error = new Error('权限核验超时，请重新检查。');
      error.name = 'PermissionTimeoutError';
      rejectWait(error);
      controller.abort();
    }, timeoutMs);
    const request = signal?.aborted ? interrupted : api.get('user/current', {
      feedback: 'silent', signal: controller.signal, timeout: timeoutMs,
      transformRequest: [function (data, headers) {
        // Axios此阶段已执行宿主认证拦截器；只比较当前会话，不读取持久登录存储。
        const identity = typeof headers?.get === 'function' ? headers.get('Authorization') : headers?.Authorization || headers?.authorization;
        if (!identity) { session.entry = null; return data }
        const scope = String(this.baseURL || '') + '\n' + String(identity);
        const cached = session.entry;
        if (cached?.scope === scope) {
          entry = cached;
          this.adapter = async config => ({ data: await cached.result, status: 200, statusText: 'OK', headers: {}, config });
        } else {
          let resolve, reject;
          const result = new Promise((yes, no) => { resolve = yes; reject = no; });
          result.catch(() => {});
          entry = { scope, result, resolve, reject };
          session.entry = entry;
          ownsEntry = true;
        }
        return data
      }],
    });
    const user = unwrapResponse(await Promise.race([request, interrupted]));
    if (typeof user?.is_superuser !== 'boolean' || typeof user?.is_active !== 'boolean') {
      throw new Error('当前用户接口未返回明确权限')
    }
    if (ownsEntry) entry.resolve({ is_active: user.is_active, is_superuser: user.is_superuser });
    return { can_manage: user.is_active && user.is_superuser }
  } catch (error) {
    if (ownsEntry) {
      entry.reject(error);
      if (session.entry === entry) session.entry = null;
    }
    throw error
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort', cancel);
  }
}

const formatter = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
});

function formatHistoryTime(value) {
  if (!value) return '—'
  if (/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(String(value))) return String(value)
  const date = new Date(typeof value === 'number' ? value * 1000 : value);
  if (Number.isNaN(date.getTime())) return String(value)
  const parts = Object.fromEntries(formatter.formatToParts(date).map(part => [part.type, part.value]));
  return `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:${parts.minute}:${parts.second}`
}

const {renderList:_renderList$3,Fragment:_Fragment$3,openBlock:_openBlock$6,createElementBlock:_createElementBlock$6,toDisplayString:_toDisplayString$5,createElementVNode:_createElementVNode$4,createCommentVNode:_createCommentVNode$6,renderSlot:_renderSlot$1,createTextVNode:_createTextVNode$5,resolveComponent:_resolveComponent$5,withCtx:_withCtx$4,createVNode:_createVNode$5,withModifiers:_withModifiers$1} = await importShared('vue');


const _hoisted_1$6 = { class: "dm-history-row" };
const _hoisted_2$6 = ["title"];
const _hoisted_3$5 = {
  key: 0,
  class: "dm-history-caption"
};
const _hoisted_4$4 = ["title"];
const _hoisted_5$4 = ["title"];
const _hoisted_6$3 = ["title"];
const _hoisted_7$3 = { class: "dm-history-expanded" };
const _hoisted_8$3 = { class: "dm-history-entry-meta" };

const {computed: computed$3,ref: ref$6,inject: inject$1,onScopeDispose: onScopeDispose$1} = await importShared('vue');


const _sfc_main$6 = {
  __name: 'HistoryRow',
  props: {
  time: [String, Number],
  name: String,
  subtitle: String,
  status: String,
  color: String,
  detailOpen: { type: Boolean, default: undefined },
},
  emits: ['update:detailOpen'],
  setup(__props, { expose: __expose, emit: __emit }) {

const props = __props;
const emit = __emit;
const localExpanded = ref$6(false);
const expanded = computed$3({
  get: () => props.detailOpen ?? localExpanded.value,
  set: value => {
    localExpanded.value = value;
    emit('update:detailOpen', value);
  },
});
const timeText = computed$3(() => formatHistoryTime(props.time));
function handleBack() {
  if (!expanded.value) return false
  expanded.value = false;
  return true
}
__expose({ handleBack });
const unregisterBack = inject$1('dm-history-register-back', null)?.(handleBack);
onScopeDispose$1(() => unregisterBack?.());

return (_ctx, _cache) => {
  const _component_VChip = _resolveComponent$5("VChip");
  const _component_VBtn = _resolveComponent$5("VBtn");
  const _component_VSpacer = _resolveComponent$5("VSpacer");
  const _component_VCardTitle = _resolveComponent$5("VCardTitle");
  const _component_VDivider = _resolveComponent$5("VDivider");
  const _component_VCardText = _resolveComponent$5("VCardText");
  const _component_VCardActions = _resolveComponent$5("VCardActions");
  const _component_VCard = _resolveComponent$5("VCard");
  const _component_VDialog = _resolveComponent$5("VDialog");

  return (_openBlock$6(), _createElementBlock$6("article", _hoisted_1$6, [
    _createElementVNode$4("div", {
      class: "dm-history-summary",
      onClick: _cache[1] || (_cache[1] = $event => (expanded.value = true))
    }, [
      _createElementVNode$4("span", {
        class: "dm-history-time",
        title: timeText.value
      }, [
        (_openBlock$6(true), _createElementBlock$6(_Fragment$3, null, _renderList$3(timeText.value.split(' '), (part, index) => {
          return (_openBlock$6(), _createElementBlock$6("span", { key: index }, _toDisplayString$5(part), 1))
        }), 128))
      ], 8, _hoisted_2$6),
      (__props.subtitle)
        ? (_openBlock$6(), _createElementBlock$6("div", _hoisted_3$5, [
            _createElementVNode$4("strong", {
              class: "dm-history-caption-line",
              title: __props.name
            }, _toDisplayString$5(__props.name || '—'), 9, _hoisted_4$4),
            _createElementVNode$4("span", {
              class: "dm-history-caption-line dm-history-caption-reason",
              title: __props.subtitle
            }, _toDisplayString$5(__props.subtitle), 9, _hoisted_5$4)
          ]))
        : (_openBlock$6(), _createElementBlock$6("strong", {
            key: 1,
            class: "dm-history-name",
            title: __props.name
          }, _toDisplayString$5(__props.name || '—'), 9, _hoisted_6$3)),
      _renderSlot$1(_ctx.$slots, "context"),
      _createVNode$5(_component_VChip, {
        class: "dm-history-status",
        size: "x-small",
        variant: "tonal",
        color: __props.color,
        title: __props.status
      }, {
        default: _withCtx$4(() => [
          _createTextVNode$5(_toDisplayString$5(__props.status || '—'), 1)
        ]),
        _: 1
      }, 8, ["color", "title"]),
      _createVNode$5(_component_VBtn, {
        class: "dm-history-toggle",
        size: "small",
        variant: "text",
        color: "primary",
        "aria-expanded": expanded.value,
        "aria-haspopup": "dialog",
        "aria-label": '查看明细 · ' + (__props.name || '记录'),
        onClick: _cache[0] || (_cache[0] = _withModifiers$1($event => (expanded.value = !expanded.value), ["stop"]))
      }, {
        default: _withCtx$4(() => [...(_cache[5] || (_cache[5] = [
          _createTextVNode$5("明细", -1)
        ]))]),
        _: 1
      }, 8, ["aria-expanded", "aria-label"])
    ]),
    _createVNode$5(_component_VDialog, {
      modelValue: expanded.value,
      "onUpdate:modelValue": _cache[4] || (_cache[4] = $event => ((expanded).value = $event)),
      "max-width": "720",
      scrollable: ""
    }, {
      default: _withCtx$4(() => [
        _createVNode$5(_component_VCard, { class: "dm-history-detail-card dm-ui" }, {
          default: _withCtx$4(() => [
            _createVNode$5(_component_VCardTitle, { class: "dm-history-dialog-title dm-dialog-title" }, {
              default: _withCtx$4(() => [
                _cache[6] || (_cache[6] = _createTextVNode$5("记录明细", -1)),
                _createVNode$5(_component_VSpacer),
                _createVNode$5(_component_VBtn, {
                  icon: "mdi-close",
                  size: "small",
                  variant: "text",
                  title: "关闭记录明细",
                  "aria-label": "关闭记录明细",
                  onClick: _cache[2] || (_cache[2] = $event => (expanded.value = false))
                })
              ]),
              _: 1
            }),
            _createVNode$5(_component_VDivider),
            _createVNode$5(_component_VCardText, { class: "dm-history-dialog-body dm-dialog-body pa-0" }, {
              default: _withCtx$4(() => [
                _createElementVNode$4("div", _hoisted_7$3, [
                  _createElementVNode$4("strong", null, _toDisplayString$5(__props.name || '—'), 1),
                  _createElementVNode$4("div", _hoisted_8$3, _toDisplayString$5(timeText.value) + " · " + _toDisplayString$5(__props.status || '—'), 1),
                  _renderSlot$1(_ctx.$slots, "default")
                ])
              ]),
              _: 3
            }),
            _createVNode$5(_component_VDivider),
            _createVNode$5(_component_VCardActions, { class: "dm-dialog-actions" }, {
              default: _withCtx$4(() => [
                _renderSlot$1(_ctx.$slots, "detail-actions"),
                _createVNode$5(_component_VSpacer),
                _createVNode$5(_component_VBtn, {
                  variant: "text",
                  onClick: _cache[3] || (_cache[3] = $event => (expanded.value = false))
                }, {
                  default: _withCtx$4(() => [...(_cache[7] || (_cache[7] = [
                    _createTextVNode$5("关闭", -1)
                  ]))]),
                  _: 1
                })
              ]),
              _: 3
            })
          ]),
          _: 3
        })
      ]),
      _: 3
    }, 8, ["modelValue"])
  ]))
}
}

};

const {onScopeDispose,reactive} = await importShared('vue');

const HISTORY_PAGE_SIZE = 15;
const HISTORY_ROW_HEIGHT = 58;
const normalizePageSize = value => Math.max(1, Math.min(50, Math.floor(Number(value) || HISTORY_PAGE_SIZE)));
const calculateHistoryPageSize = height => normalizePageSize(Math.max(1, Math.floor(height / HISTORY_ROW_HEIGHT)));
const historyPageCount = (total, pageSize = HISTORY_PAGE_SIZE) => Math.max(1, Math.ceil(total / normalizePageSize(pageSize)));

function useHistoryPagination() {
  const state = reactive({ page: 1, pageSize: HISTORY_PAGE_SIZE, total: 0, data: null, loading: false, error: '', scrollRevision: 0 });
  let active;
  let activePageSize;
  let lastRead;
  let retryRequest;
  let retrying = false;

  function cancel() {
    const previous = active;
    active = undefined;
    previous?.abort();
    state.loading = false;
    retryRequest = undefined;
    retrying = false;
    lastRead = undefined;
  }

  function reset() {
    cancel();
    Object.assign(state, { page: 1, total: 0, data: null, error: '' });
    state.scrollRevision++;
  }

  async function load(read, { page = state.page, scroll = false, pageSize = state.pageSize, retry = false } = {}) {
    active?.abort();
    const request = new AbortController();
    active = request;
    const nextSize = normalizePageSize(pageSize);
    activePageSize = nextSize;
    lastRead = read;
    retryRequest = undefined;
    retrying = retry;
    state.loading = true;
    state.error = '';
    const owns = () => active === request;
    let nextPage = page;
    try {
      let response = await read(nextPage, request.signal, nextSize);
      if (!owns()) return
      while (nextPage > historyPageCount(response?.total || 0, nextSize)) {
        nextPage = historyPageCount(response?.total || 0, nextSize);
        response = await read(nextPage, request.signal, nextSize);
        if (!owns()) return
      }
      const shouldScroll = scroll || nextPage !== state.page;
      Object.assign(state, { data: response, page: nextPage, pageSize: nextSize, total: response?.total || 0 });
      if (shouldScroll) state.scrollRevision++;
      return response
    } catch (cause) {
      if (owns() && !isApiRequestCancellation(cause)) {
        state.error = cause?.message || '读取记录失败';
        retryRequest = () => load(read, { page, scroll, pageSize: nextSize, retry: true });
      }
    } finally {
      if (owns()) {
        active = undefined;
        retrying = false;
        state.loading = false;
      }
    }
  }

  function changePageSize(value) {
    // An error banner changes the measured height without changing the user's page.
    if (state.error || retrying) return
    const pageSize = normalizePageSize(value);
    if (pageSize === state.pageSize && (!state.loading || activePageSize === pageSize)) return
    if (lastRead) return load(lastRead, { page: state.page, scroll: true, pageSize })
    if (!state.data) state.pageSize = pageSize;
  }

  onScopeDispose(cancel);
  return { state, load, cancel, reset, changePageSize, retry: () => retryRequest?.() }
}

const {toDisplayString:_toDisplayString$4,openBlock:_openBlock$5,createElementBlock:_createElementBlock$5,createCommentVNode:_createCommentVNode$5,createElementVNode:_createElementVNode$3,renderSlot:_renderSlot,resolveComponent:_resolveComponent$4,vShow:_vShow,createVNode:_createVNode$4,withDirectives:_withDirectives,createTextVNode:_createTextVNode$4,withCtx:_withCtx$3,createBlock:_createBlock$3,normalizeClass:_normalizeClass$2} = await importShared('vue');


const _hoisted_1$5 = {
  key: 0,
  class: "dm-page-heading dm-history-heading"
};
const _hoisted_2$5 = {
  key: 0,
  class: "dm-eyebrow"
};
const _hoisted_3$4 = {
  key: 1,
  class: "d-flex align-center justify-space-between ga-2"
};
const _hoisted_4$3 = { key: 2 };
const _hoisted_5$3 = { key: 3 };
const _hoisted_6$2 = {
  key: 1,
  class: "dm-history-tools"
};
const _hoisted_7$2 = {
  key: 2,
  class: "dm-history-summary-area"
};
const _hoisted_8$2 = { class: "dm-history-progress-slot" };
const _hoisted_9$2 = { class: "d-flex align-center justify-space-between ga-2" };
const _hoisted_10$2 = {
  key: 4,
  class: "dm-history-headrow"
};
const _hoisted_11$2 = ["aria-label", "aria-busy"];
const _hoisted_12$2 = { class: "dm-history-pagination" };
const _hoisted_13$2 = {
  class: "dm-history-count dm-history-range",
  "aria-live": "polite"
};
const _hoisted_14$2 = { class: "dm-history-count dm-history-page-size" };
const _hoisted_15$2 = ["aria-label"];
const _hoisted_16$2 = {
  class: "dm-history-count",
  "aria-live": "polite"
};
const {computed: computed$2,ref: ref$5,watch: watch$5,onMounted,onBeforeUnmount: onBeforeUnmount$3,nextTick,provide} = await importShared('vue');


const _sfc_main$5 = {
  __name: 'HistoryPanel',
  props: {
  pagination: { type: Object, required: true },
  label: { type: String, required: true },
  title: { type: String, default: '' },
  subtitle: { type: String, default: '' },
  eyebrow: { type: String, default: '活动记录' },
  canView: { type: Boolean, default: true },
},
  emits: ['page', 'retry', 'page-size'],
  setup(__props, { expose: __expose, emit: __emit }) {

const props = __props;
const emit = __emit;
const panel = ref$5(null);
const body = ref$5(null);
const desktop = ref$5(false);
const backHandlers = new Set();
provide('dm-history-register-back', handler => {
  backHandlers.add(handler);
  return () => backHandlers.delete(handler)
});
function handleBack() {
  return [...backHandlers].reverse().some(handler => handler())
}
__expose({ handleBack });
const pageSize = computed$2(() => props.pagination.pageSize || HISTORY_PAGE_SIZE);
const pages = computed$2(() => historyPageCount(props.pagination.total, pageSize.value));
const range = computed$2(() => {
  const { page, total } = props.pagination;
  if (pages.value === 1) return `共 ${total} 条`
  return `第 ${(page - 1) * pageSize.value + 1}–${Math.min(page * pageSize.value, total)} 条，共 ${total} 条`
});
watch$5(() => props.pagination.scrollRevision, () => {
  if (body.value) body.value.scrollTop = 0;
}, { flush: 'post' });
let observer;
let disposed = false;
let requestedSize;
function recalculatePageSize() {
  if (disposed || !panel.value?.clientWidth || !body.value?.clientHeight) return
  desktop.value = panel.value.clientWidth > 760 && (!window.innerWidth || window.innerWidth > 760);
  if (props.pagination.error) return
  const nextSize = desktop.value ? calculateHistoryPageSize(body.value.clientHeight) : HISTORY_PAGE_SIZE;
  if (nextSize === requestedSize && (props.pagination.loading || pageSize.value === nextSize)) return
  requestedSize = nextSize;
  if (nextSize !== pageSize.value || props.pagination.loading) emit('page-size', nextSize);
}
onMounted(() => {
  void nextTick(recalculatePageSize);
  if (typeof ResizeObserver === 'function') {
    observer = new ResizeObserver(() => { void nextTick(recalculatePageSize); });
    if (panel.value) observer.observe(panel.value);
    if (body.value) observer.observe(body.value);
  }
  window.addEventListener?.('resize', recalculatePageSize);
});
onBeforeUnmount$3(() => {
  disposed = true;
  observer?.disconnect();
  window.removeEventListener?.('resize', recalculatePageSize);
});
watch$5(() => props.pagination.data, () => { void nextTick(recalculatePageSize); }, { flush: 'post' });

return (_ctx, _cache) => {
  const _component_VProgressLinear = _resolveComponent$4("VProgressLinear");
  const _component_VBtn = _resolveComponent$4("VBtn");
  const _component_VAlert = _resolveComponent$4("VAlert");
  const _component_VPagination = _resolveComponent$4("VPagination");

  return (_openBlock$5(), _createElementBlock$5("section", {
    ref_key: "panel",
    ref: panel,
    class: _normalizeClass$2(["dm-history-panel dm-history-surface", { 'dm-history-panel--desktop': desktop.value }])
  }, [
    (__props.title)
      ? (_openBlock$5(), _createElementBlock$5("header", _hoisted_1$5, [
          (__props.eyebrow)
            ? (_openBlock$5(), _createElementBlock$5("div", _hoisted_2$5, _toDisplayString$4(__props.eyebrow), 1))
            : _createCommentVNode$5("", true),
          (_ctx.$slots['heading-actions'])
            ? (_openBlock$5(), _createElementBlock$5("div", _hoisted_3$4, [
                _createElementVNode$3("h2", null, _toDisplayString$4(__props.title), 1),
                _renderSlot(_ctx.$slots, "heading-actions")
              ]))
            : (_openBlock$5(), _createElementBlock$5("h2", _hoisted_4$3, _toDisplayString$4(__props.title), 1)),
          (__props.subtitle)
            ? (_openBlock$5(), _createElementBlock$5("p", _hoisted_5$3, _toDisplayString$4(__props.subtitle), 1))
            : _createCommentVNode$5("", true)
        ]))
      : _createCommentVNode$5("", true),
    (_ctx.$slots.tools)
      ? (_openBlock$5(), _createElementBlock$5("div", _hoisted_6$2, [
          _renderSlot(_ctx.$slots, "tools")
        ]))
      : _createCommentVNode$5("", true),
    (_ctx.$slots.summary)
      ? (_openBlock$5(), _createElementBlock$5("div", _hoisted_7$2, [
          _renderSlot(_ctx.$slots, "summary")
        ]))
      : _createCommentVNode$5("", true),
    _createElementVNode$3("div", _hoisted_8$2, [
      _withDirectives(_createVNode$4(_component_VProgressLinear, {
        indeterminate: "",
        color: "primary",
        height: "2",
        "aria-label": "正在读取记录"
      }, null, 512), [
        [_vShow, __props.pagination.loading]
      ])
    ]),
    (__props.pagination.error)
      ? (_openBlock$5(), _createBlock$3(_component_VAlert, {
          key: 3,
          type: "error",
          variant: "tonal",
          density: "compact",
          class: "mb-3"
        }, {
          default: _withCtx$3(() => [
            _createElementVNode$3("div", _hoisted_9$2, [
              _createElementVNode$3("span", null, _toDisplayString$4(__props.pagination.error), 1),
              _createVNode$4(_component_VBtn, {
                size: "small",
                variant: "text",
                onClick: _cache[0] || (_cache[0] = $event => (emit('retry')))
              }, {
                default: _withCtx$3(() => [...(_cache[4] || (_cache[4] = [
                  _createTextVNode$4("重试", -1)
                ]))]),
                _: 1
              })
            ])
          ]),
          _: 1
        }))
      : _createCommentVNode$5("", true),
    (__props.canView && (__props.pagination.loading || __props.pagination.total > 0))
      ? (_openBlock$5(), _createElementBlock$5("div", _hoisted_10$2, [
          _renderSlot(_ctx.$slots, "columns", {}, () => [
            _cache[5] || (_cache[5] = _createElementVNode$3("span", null, "记录时间", -1)),
            _cache[6] || (_cache[6] = _createElementVNode$3("span", null, "任务 / 摘要", -1)),
            _cache[7] || (_cache[7] = _createElementVNode$3("span", { class: "dm-history-status-heading" }, "状态", -1)),
            _cache[8] || (_cache[8] = _createElementVNode$3("span", null, null, -1))
          ])
        ]))
      : _createCommentVNode$5("", true),
    _createElementVNode$3("div", {
      ref_key: "body",
      ref: body,
      class: "dm-history-scroll",
      role: "region",
      "aria-label": __props.label,
      tabindex: "0",
      "aria-busy": __props.pagination.loading
    }, [
      _renderSlot(_ctx.$slots, "default")
    ], 8, _hoisted_11$2),
    _createElementVNode$3("footer", _hoisted_12$2, [
      _createElementVNode$3("span", _hoisted_13$2, _toDisplayString$4(range.value), 1),
      (pages.value > 1)
        ? (_openBlock$5(), _createBlock$3(_component_VPagination, {
            key: 0,
            class: "dm-history-pages",
            "model-value": __props.pagination.page,
            length: pages.value,
            "total-visible": 5,
            density: "compact",
            "aria-label": __props.label + '分页',
            "previous-aria-label": "上一页",
            "next-aria-label": "下一页",
            "onUpdate:modelValue": _cache[1] || (_cache[1] = $event => (emit('page', $event)))
          }, null, 8, ["model-value", "length", "aria-label"]))
        : _createCommentVNode$5("", true),
      _createElementVNode$3("span", _hoisted_14$2, _toDisplayString$4(pageSize.value) + " 条 / 页", 1),
      _createElementVNode$3("nav", {
        class: "dm-history-mobile-pages",
        "aria-label": __props.label + '分页'
      }, [
        _createVNode$4(_component_VBtn, {
          icon: "mdi-chevron-left",
          variant: "text",
          size: "small",
          title: "上一页",
          "aria-label": "上一页",
          disabled: __props.pagination.page <= 1,
          onClick: _cache[2] || (_cache[2] = $event => (emit('page', __props.pagination.page - 1)))
        }, null, 8, ["disabled"]),
        _createElementVNode$3("span", _hoisted_16$2, "第 " + _toDisplayString$4(__props.pagination.page) + " / " + _toDisplayString$4(pages.value) + " 页 · 共 " + _toDisplayString$4(__props.pagination.total) + " 条", 1),
        _createVNode$4(_component_VBtn, {
          icon: "mdi-chevron-right",
          variant: "text",
          size: "small",
          title: "下一页",
          "aria-label": "下一页",
          disabled: __props.pagination.page >= pages.value,
          onClick: _cache[3] || (_cache[3] = $event => (emit('page', __props.pagination.page + 1)))
        }, null, 8, ["disabled"])
      ], 8, _hoisted_15$2)
    ])
  ], 2))
}
}

};

const {toDisplayString:_toDisplayString$3,unref:_unref$2,openBlock:_openBlock$4,createElementBlock:_createElementBlock$4,createCommentVNode:_createCommentVNode$4,createTextVNode:_createTextVNode$3,renderList:_renderList$2,Fragment:_Fragment$2,createElementVNode:_createElementVNode$2} = await importShared('vue');


const _hoisted_1$4 = { class: "dm-sync-details dm-history-detail" };
const _hoisted_2$4 = {
  key: 0,
  class: "dm-history-entry-meta"
};
const _hoisted_3$3 = { key: 0 };
const _hoisted_4$2 = {
  key: 1,
  class: "dm-history-entry-meta"
};
const _hoisted_5$2 = { class: "dm-history-facts mt-2" };

const _sfc_main$4 = {
  __name: 'SyncDeleteDetails',
  props: { job: { type: Object, required: true } },
  setup(__props) {


const labels = { pending: '待执行', deleted: '已删除', absent: '已不存在', removed: '已移除', paused: '保留并暂停' };
const label = state => labels[state] || state;
const dateText = formatHistoryTime;

return (_ctx, _cache) => {
  return (_openBlock$4(), _createElementBlock$4("div", _hoisted_1$4, [
    (__props.job.resolution)
      ? (_openBlock$4(), _createElementBlock$4("div", _hoisted_2$4, [
          _createTextVNode$3(_toDisplayString$3(__props.job.resolution.actor) + " · " + _toDisplayString$3(_unref$2(dateText)(__props.job.resolution.resolved_at)), 1),
          (__props.job.resolution.reason && __props.job.resolution.reason !== '用户忽略')
            ? (_openBlock$4(), _createElementBlock$4("span", _hoisted_3$3, " · " + _toDisplayString$3(__props.job.resolution.reason), 1))
            : _createCommentVNode$4("", true)
        ]))
      : _createCommentVNode$4("", true),
    (__props.job.state === 'skipped' && (__props.job.skip_reason || __props.job.plan?.skip_reason))
      ? (_openBlock$4(), _createElementBlock$4("div", _hoisted_4$2, "无需处理原因：" + _toDisplayString$3(__props.job.skip_reason || __props.job.plan?.skip_reason), 1))
      : _createCommentVNode$4("", true),
    _createElementVNode$2("dl", _hoisted_5$2, [
      (_openBlock$4(true), _createElementBlock$4(_Fragment$2, null, _renderList$2(__props.job.event?.paths || [], (path, index) => {
        return (_openBlock$4(), _createElementBlock$4(_Fragment$2, {
          key: `source:${index}`
        }, [
          _cache[1] || (_cache[1] = _createElementVNode$2("dt", null, "事件路径", -1)),
          _createElementVNode$2("dd", null, _toDisplayString$3(path), 1),
          (__props.job.event?.original_paths?.[index] && __props.job.event.original_paths[index] !== path)
            ? (_openBlock$4(), _createElementBlock$4(_Fragment$2, { key: 0 }, [
                _cache[0] || (_cache[0] = _createElementVNode$2("dt", null, "历史源路径", -1)),
                _createElementVNode$2("dd", null, _toDisplayString$3(__props.job.event.original_paths[index]) + " → " + _toDisplayString$3(path), 1)
              ], 64))
            : _createCommentVNode$4("", true)
        ], 64))
      }), 128)),
      (_openBlock$4(true), _createElementBlock$4(_Fragment$2, null, _renderList$2([...(__props.job.plan?.cloud_files || []), ...(__props.job.plan?.source_files || [])], (file) => {
        return (_openBlock$4(), _createElementBlock$4(_Fragment$2, {
          key: `${file.storage}:${file.path}`
        }, [
          _createElementVNode$2("dt", null, _toDisplayString$3(file.storage || '文件'), 1),
          _createElementVNode$2("dd", null, _toDisplayString$3(label(file.status)) + " · " + _toDisplayString$3(file.path), 1)
        ], 64))
      }), 128)),
      (_openBlock$4(true), _createElementBlock$4(_Fragment$2, null, _renderList$2(__props.job.plan?.tasks || [], (task) => {
        return (_openBlock$4(), _createElementBlock$4(_Fragment$2, {
          key: `${task.downloader}:${task.id}`
        }, [
          _createElementVNode$2("dt", null, _toDisplayString$3(task.downloader), 1),
          _createElementVNode$2("dd", null, _toDisplayString$3(label(task.status)) + " · " + _toDisplayString$3(task.id), 1)
        ], 64))
      }), 128)),
      _cache[3] || (_cache[3] = _createElementVNode$2("dt", null, "整理记录", -1)),
      _createElementVNode$2("dd", null, "已处理 " + _toDisplayString$3(__props.job.records_done?.length || 0) + " / " + _toDisplayString$3(__props.job.plan?.records?.length || 0), 1),
      (__props.job.plan?.download_records?.length)
        ? (_openBlock$4(), _createElementBlock$4(_Fragment$2, { key: 0 }, [
            _cache[2] || (_cache[2] = _createElementVNode$2("dt", null, "旧下载记录", -1)),
            _createElementVNode$2("dd", null, "已标记 " + _toDisplayString$3(__props.job.download_records_done?.length || 0) + " / " + _toDisplayString$3(__props.job.plan.download_records.length), 1)
          ], 64))
        : _createCommentVNode$4("", true)
    ])
  ]))
}
}

};

const {toDisplayString:_toDisplayString$2,createTextVNode:_createTextVNode$2,resolveComponent:_resolveComponent$3,withCtx:_withCtx$2,createVNode:_createVNode$3,openBlock:_openBlock$3,createElementBlock:_createElementBlock$3,createCommentVNode:_createCommentVNode$3} = await importShared('vue');


const _hoisted_1$3 = { class: "dm-select-selection" };
const _hoisted_2$3 = ["aria-label"];
const _hoisted_3$2 = ["aria-label"];


const _sfc_main$3 = {
  __name: 'MultiSelectSelection',
  props: {
  item: { type: Object, required: true },
  index: { type: Number, required: true },
  total: { type: Number, required: true },
},
  setup(__props) {



return (_ctx, _cache) => {
  const _component_VChip = _resolveComponent$3("VChip");

  return (_openBlock$3(), _createElementBlock$3("span", _hoisted_1$3, [
    _createVNode$3(_component_VChip, {
      class: "dm-select-chip",
      size: "small",
      variant: "tonal",
      title: __props.item.title
    }, {
      default: _withCtx$2(() => [
        _createTextVNode$2(_toDisplayString$2(__props.item.title), 1)
      ]),
      _: 1
    }, 8, ["title"]),
    (__props.index === 0 && __props.total > 1)
      ? (_openBlock$3(), _createElementBlock$3("span", {
          key: 0,
          class: "dm-select-more dm-select-more--narrow",
          "aria-label": `另有 ${__props.total - 1} 项已选`
        }, "+" + _toDisplayString$2(__props.total - 1), 9, _hoisted_2$3))
      : _createCommentVNode$3("", true),
    (__props.index === 2 && __props.total > 3)
      ? (_openBlock$3(), _createElementBlock$3("span", {
          key: 1,
          class: "dm-select-more dm-select-more--wide",
          "aria-label": `另有 ${__props.total - 3} 项已选`
        }, "+" + _toDisplayString$2(__props.total - 3), 9, _hoisted_3$2))
      : _createCommentVNode$3("", true)
  ]))
}
}

};

const _export_sfc = (sfc, props) => {
  const target = sfc.__vccOpts || sfc;
  for (const [key, val] of props) {
    target[key] = val;
  }
  return target;
};

const {unref:_unref$1,toDisplayString:_toDisplayString$1,openBlock:_openBlock$2,createElementBlock:_createElementBlock$2,createCommentVNode:_createCommentVNode$2,resolveComponent:_resolveComponent$2,createVNode:_createVNode$2,createTextVNode:_createTextVNode$1,withCtx:_withCtx$1,createBlock:_createBlock$2,createElementVNode:_createElementVNode$1,Fragment:_Fragment$1,normalizeClass:_normalizeClass$1,renderList:_renderList$1,withModifiers:_withModifiers,resolveDynamicComponent:_resolveDynamicComponent$1,mergeProps:_mergeProps$1,createSlots:_createSlots$1} = await importShared('vue');


const _hoisted_1$2 = {
  key: 0,
  class: "dm-history-enabled"
};
const _hoisted_2$2 = {
  key: 0,
  "data-config-section": "basic"
};
const _hoisted_3$1 = { class: "dm-switch-group" };
const _hoisted_4$1 = { class: "dm-switch-row" };
const _hoisted_5$1 = ["id"];
const _hoisted_6$1 = { class: "dm-switch-row" };
const _hoisted_7$1 = ["id"];
const _hoisted_8$1 = { class: "dm-switch-row" };
const _hoisted_9$1 = ["id"];
const _hoisted_10$1 = { class: "dm-switch-group" };
const _hoisted_11$1 = {
  key: 0,
  class: "dm-switch-row"
};
const _hoisted_12$1 = ["id"];
const _hoisted_13$1 = { class: "dm-switch-row" };
const _hoisted_14$1 = ["id"];
const _hoisted_15$1 = { class: "dm-switch-row" };
const _hoisted_16$1 = ["id"];
const _hoisted_17$1 = { class: "dm-switch-row" };
const _hoisted_18$1 = ["id"];
const _hoisted_19$1 = {
  key: 1,
  "data-config-section": "filter"
};
const _hoisted_20$1 = { class: "dm-sync-group-head" };
const _hoisted_21$1 = { class: "dm-sync-group-title" };
const _hoisted_22$1 = { class: "dm-sync-count" };
const _hoisted_23$1 = {
  key: 0,
  class: "dm-sync-empty"
};
const _hoisted_24$1 = {
  key: 1,
  class: "dm-sync-mapping-list"
};
const _hoisted_25$1 = ["open"];
const _hoisted_26$1 = ["onClick"];
const _hoisted_27$1 = { class: "dm-sync-index" };
const _hoisted_28$1 = { class: "dm-sync-mapping-label" };
const _hoisted_29$1 = ["title"];
const _hoisted_30$1 = ["title"];
const _hoisted_31$1 = {
  key: 0,
  class: "dm-sync-mapping-editor"
};
const _hoisted_32$1 = { class: "dm-sync-editor-footer" };
const _hoisted_33$1 = {
  open: "",
  class: "my-4 dm-sync-scope"
};
const _hoisted_34$1 = { key: 0 };
const _hoisted_35$1 = {
  key: 1,
  class: "text-warning"
};
const _hoisted_36$1 = { class: "dm-sync-scope-body" };
const _hoisted_37$1 = {
  key: 0,
  class: "dm-history-empty"
};
const _hoisted_38$1 = {
  key: 1,
  class: "text-medium-emphasis"
};
const _hoisted_39$1 = {
  key: 2,
  class: "mt-3"
};
const _hoisted_40$1 = {
  key: 0,
  class: "text-caption text-medium-emphasis"
};
const _hoisted_41$1 = {
  key: 1,
  class: "text-caption text-medium-emphasis"
};
const _hoisted_42$1 = {
  key: 2,
  class: "text-caption text-medium-emphasis"
};
const _hoisted_43$1 = { class: "dm-sync-actions dm-history-actions" };
const _hoisted_44$1 = { class: "font-weight-medium mb-3" };
const _hoisted_45$1 = { key: 0 };
const _hoisted_46 = { key: 1 };
const _hoisted_47 = { class: "font-weight-medium mb-3" };
const {computed: computed$1,onBeforeUnmount: onBeforeUnmount$2,ref: ref$4,watch: watch$4,useId: useId$1} = await importShared('vue');


const _sfc_main$2 = {
  __name: 'SyncDeletePane',
  props: {
  api: { type: [Object, Function], default: null },
  pluginId: { type: String, required: true },
  form: { type: Object, default: null },
  mode: { type: String, default: 'history' },
  section: { type: String, default: 'basic' },
  canManage: { type: Boolean, default: false },
  initialPendingOnly: { type: Boolean, default: false },
  showRefresh: { type: Boolean, default: true },
},
  setup(__props, { expose: __expose }) {

const props = __props;
const servers = ref$4([]);
const controlId = useId$1();
const history = useHistoryPagination();
const historyPanel = ref$4(null);
const rows = computed$1(() => history.state.data?.items || []);
const dismissibleCount = computed$1(() => history.state.data?.dismissible_count || 0);
const enabled = computed$1(() => Boolean(history.state.data?.enabled));
const loading = ref$4(false);
const error = ref$4('');
const notice = ref$4('');
const retryId = ref$4('');
const pendingOnly = ref$4(Boolean(props.initialPendingOnly));
const actionDialog = ref$4(false);
const ignoreDialog = ref$4(false);
const ignoreJob = ref$4(null);
const dismissAllDialog = ref$4(false);
const actionKind = ref$4('');
const actionJob = ref$4(null);
const actionError = ref$4('');
const expandedMappings = ref$4({});
const mappingRows = value => String(value || '').split('\n').filter(line => line.trim()).map(line => line.split('#'));
const cloudMappings = computed$1(() => mappingRows(props.form?.sync_delete_cloud_paths));
const localMappings = computed$1(() => mappingRows(props.form?.sync_delete_local_paths));
const mappingGroups = computed$1(() => [
  { field: 'sync_delete_local_paths', title: '本地媒体库', icon: 'mdi-folder-outline', columns: 2, rows: localMappings.value,
    inputs: [{ column: 0, label: 'Emby 媒体目录' }, { column: 1, label: 'MP 本地媒体目录' }] },
  { field: 'sync_delete_cloud_paths', title: 'STRM 媒体库', icon: 'mdi-cloud-outline', columns: 4, rows: cloudMappings.value,
    inputs: [{ column: 0, label: 'Emby STRM 目录' }, { column: 1, label: 'MP STRM 目录' },
      { column: 3, label: '本地整理目录（可选）' }, { column: 2, label: '网盘目录' }] },
]);
const sourceRoots = computed$1(() => String(props.form?.sync_delete_source_paths || '').split('\n').map(line => line.trim()).filter(Boolean));
const mappingTitle = row => String(row[0] || '').trim().split(/[\\/]/).filter(Boolean).at(-1) || '新映射';
function toggleMapping(field, index) {
  expandedMappings.value = { ...expandedMappings.value, [field]: expandedMappings.value[field] === index ? -1 : index };
}
function editMapping(field, index, column, value) {
  if (!props.canManage) return
  const rows = mappingRows(props.form[field]);
  rows[index] ||= Array(field === 'sync_delete_cloud_paths' ? 4 : 2).fill('');
  rows[index][column] = String(value || '').replace(/[\r\n]/g, '');
  props.form[field] = rows.map(row => row.join('#')).join('\n');
}
function addMapping(field, columns) {
  if (!props.canManage) return
  const rows = mappingRows(props.form[field]);
  rows.push(Array(columns).fill(''));
  props.form[field] = rows.map(row => row.join('#')).join('\n');
  expandedMappings.value = { ...expandedMappings.value, [field]: rows.length - 1 };
}
function removeMapping(field, index) {
  if (!props.canManage) return
  const rows = mappingRows(props.form[field]);
  props.form[field] = rows.filter((_, i) => i !== index).map(row => row.join('#')).join('\n');
  const opened = expandedMappings.value[field] ?? -1;
  expandedMappings.value = { ...expandedMappings.value, [field]: opened === index ? -1 : opened > index ? opened - 1 : opened };
}
let revision = 0;
let loadRevision = 0;
let retryRevision = 0;
let disposed = false;
const labels = { retry_wait: '自动重试等待', queued: '等待执行', running: '处理中', failed: '待处理', completed: '完成', skipped: '无需处理', dismissed: '已忽略', pending: '待执行', deleted: '已删除', absent: '已不存在', removed: '已移除', paused: '保留并暂停' };
const label = state => labels[state] || state;
const color = state => ['completed', 'skipped'].includes(state) ? 'success' : state === 'failed' ? 'warning' : state === 'dismissed' ? 'default' : 'info';
const dateText = formatHistoryTime;
const current = (ticket, id) => !disposed && revision === ticket && props.pluginId === id;

async function load() {
  if (props.mode === 'history') return loadHistory()
  const ticket = revision;
  const request = ++loadRevision;
  const id = props.pluginId;
  const owns = () => current(ticket, id) && request === loadRevision;
  loading.value = true;
  error.value = '';
  try {
    const result = await getPluginApi(props.api, id, 'sync_delete/options', { feedback: 'silent' });
    if (owns()) servers.value = result?.servers || [];
  } catch (cause) {
    if (owns() && !isApiRequestCancellation(cause)) error.value = cause?.message || '读取失败，请重试';
  } finally {
    if (owns()) loading.value = false;
  }
}

function loadHistory(page, scroll = false) {
  const { api, pluginId } = props;
  const pending = pendingOnly.value;
  return history.load((index, signal, pageSize) => getPluginApi(api, pluginId,
    `sync_delete/history?page=${index}&page_size=${pageSize}&pending_only=${pending}`,
    { signal, feedback: 'silent' }), { page, scroll })
}

async function retry(job) {
  if (!props.canManage || !enabled.value || retryId.value || job.review?.retry_allowed === false) return false
  const ticket = revision;
  const request = ++retryRevision;
  const id = props.pluginId;
  const owns = () => current(ticket, id) && request === retryRevision;
  retryId.value = job.id;
  error.value = '';
  notice.value = '';
  try {
    const result = await postPluginJsonApi(props.api, id, 'sync_delete/retry', { job_id: job.id }, { feedback: 'silent' });
    if (owns() && result?.accepted) {
      notice.value = '已加入执行队列，请刷新查看实际结果。';
      await load();
      return owns()
    }
    if (owns()) error.value = '重试未受理，请刷新记录后再试。';
  } catch (cause) {
    if (owns() && !isApiRequestCancellation(cause)) error.value = cause?.message || '重试未受理';
  } finally {
    if (owns()) retryId.value = '';
  }
  return false
}

function filterHistory() {
  history.reset();
  void loadHistory(1, true);
}

function requestAction(kind, job) {
  if (!props.canManage || retryId.value) return
  if (!enabled.value || job.review?.retry_allowed === false) return
  actionKind.value = kind;
  actionJob.value = job;
  actionError.value = '';
  actionDialog.value = true;
}

async function confirmAction() {
  const job = actionJob.value;
  if (!props.canManage || !job || retryId.value) return
  const ticket = revision, id = props.pluginId;
  const accepted = await retry(job);
  if (current(ticket, id) && accepted) actionDialog.value = false;
  else if (current(ticket, id)) actionError.value = error.value || '重试未受理';
}

async function confirmDismissAll() {
  const snapshot = history.state.data?.dismissible_revisions || {};
  if (!props.canManage || !Object.keys(snapshot).length || retryId.value) return
  const ticket = revision, id = props.pluginId;
  const request = ++retryRevision;
  const owns = () => current(ticket, id) && request === retryRevision;
  retryId.value = 'dismiss-all';
  actionError.value = '';
  try {
    const result = await postPluginJsonApi(props.api, id, 'sync_delete/dismiss_all',
      { expected_revisions: snapshot }, { feedback: 'silent' });
    if (!owns()) return
    notice.value = '已忽略 ' + (result?.dismissed || 0) + ' 条；' + (result?.skipped || 0) + ' 条仍需核验。';
    dismissAllDialog.value = false;
    await load();
  } catch (cause) {
    if (owns() && !isApiRequestCancellation(cause)) actionError.value = cause?.message || '批量忽略失败，请刷新后重试';
  } finally {
    if (owns()) retryId.value = '';
  }
}

function requestIgnore(job) {
  if (!props.canManage || retryId.value || !job.review?.dismiss_allowed) return
  ignoreJob.value = job;
  actionError.value = '';
  ignoreDialog.value = true;
}

async function confirmIgnore() {
  const job = ignoreJob.value;
  if (!props.canManage || !job || retryId.value || !job.review?.dismiss_allowed) return
  const ticket = revision, id = props.pluginId;
  const request = ++retryRevision;
  const owns = () => current(ticket, id) && request === retryRevision;
  retryId.value = job.id;
  actionKind.value = 'ignore';
  error.value = '';
  notice.value = '';
  try {
    const result = await postPluginJsonApi(props.api, id, 'sync_delete/dismiss', {
      job_id: job.id, expected_revision: job.review.revision,
    }, { feedback: 'silent' });
    if (owns()) {
      if (result?.state !== 'dismissed') throw new Error('忽略未确认，请刷新记录')
      notice.value = '已忽略，历史记录保留。';
      ignoreDialog.value = false;
      ignoreJob.value = null;
      await load();
    }
  } catch (cause) {
    if (owns() && !isApiRequestCancellation(cause)) {
      error.value = cause?.message || '忽略失败，请刷新后重试';
      actionError.value = error.value;
    }
  } finally { if (owns()) retryId.value = ''; }
}

watch$4(() => [props.pluginId, props.mode, props.api], () => {
  revision++;
  history.reset();
  servers.value = [];
  expandedMappings.value = {};
  notice.value = '';
  retryId.value = '';
  pendingOnly.value = Boolean(props.initialPendingOnly);
  actionDialog.value = false;
  ignoreDialog.value = false;
  ignoreJob.value = null;
  dismissAllDialog.value = false;
  actionJob.value = null;
  actionError.value = '';
  load();
}, { immediate: true, flush: 'sync' });
onBeforeUnmount$2(() => { disposed = true; revision++; });
watch$4(() => props.initialPendingOnly, value => {
  pendingOnly.value = Boolean(value);
  if (props.mode === 'history') filterHistory();
});
function handleBack() {
  if (historyPanel.value?.handleBack?.() === true) return true
  if (ignoreDialog.value && !retryId.value) { ignoreDialog.value = false; ignoreJob.value = null; return true }
  if (dismissAllDialog.value && !retryId.value) { dismissAllDialog.value = false; return true }
  if (actionDialog.value && !retryId.value) { actionDialog.value = false; return true }
  return false
}
__expose({ refresh: load, refreshing: computed$1(() => loading.value || history.state.loading), busy: computed$1(() => Boolean(retryId.value)), handleBack });

return (_ctx, _cache) => {
  const _component_VSwitch = _resolveComponent$2("VSwitch");
  const _component_VBtn = _resolveComponent$2("VBtn");
  const _component_VAlert = _resolveComponent$2("VAlert");
  const _component_VSelect = _resolveComponent$2("VSelect");
  const _component_VCol = _resolveComponent$2("VCol");
  const _component_VTextField = _resolveComponent$2("VTextField");
  const _component_VRow = _resolveComponent$2("VRow");
  const _component_VIcon = _resolveComponent$2("VIcon");
  const _component_VTextarea = _resolveComponent$2("VTextarea");
  const _component_VSpacer = _resolveComponent$2("VSpacer");
  const _component_VCardTitle = _resolveComponent$2("VCardTitle");
  const _component_VDivider = _resolveComponent$2("VDivider");
  const _component_VCardText = _resolveComponent$2("VCardText");
  const _component_VCardActions = _resolveComponent$2("VCardActions");
  const _component_VCard = _resolveComponent$2("VCard");
  const _component_VDialog = _resolveComponent$2("VDialog");

  return (_openBlock$2(), _createBlock$2(_resolveDynamicComponent$1(__props.mode === 'history' ? _sfc_main$5 : 'div'), _mergeProps$1({
    ref_key: "historyPanel",
    ref: historyPanel,
    class: "dm-sync"
  }, __props.mode === 'history' ? { pagination: _unref$1(history).state, canView: __props.canManage, label: '同步删除记录', title: __props.showRefresh ? '' : '同步删除', subtitle: `共 ${_unref$1(history).state.total} 条记录` } : {}, {
    onPage: _cache[24] || (_cache[24] = $event => (loadHistory($event, true))),
    onRetry: _unref$1(history).retry,
    onPageSize: _unref$1(history).changePageSize
  }), _createSlots$1({
    default: _withCtx$1(() => [
      (__props.mode !== 'history' && error.value)
        ? (_openBlock$2(), _createBlock$2(_component_VAlert, {
            key: 0,
            type: "warning",
            variant: "tonal",
            density: "compact",
            class: "mb-3"
          }, {
            default: _withCtx$1(() => [
              _createTextVNode$1(_toDisplayString$1(error.value), 1)
            ]),
            _: 1
          }))
        : _createCommentVNode$2("", true),
      (__props.mode !== 'history' && notice.value)
        ? (_openBlock$2(), _createBlock$2(_component_VAlert, {
            key: 1,
            type: "info",
            variant: "tonal",
            density: "compact",
            class: "mb-3"
          }, {
            default: _withCtx$1(() => [
              _createTextVNode$1(_toDisplayString$1(notice.value), 1)
            ]),
            _: 1
          }))
        : _createCommentVNode$2("", true),
      (__props.mode === 'config' && __props.form)
        ? (_openBlock$2(), _createElementBlock$2(_Fragment$1, { key: 2 }, [
            (__props.section === 'basic')
              ? (_openBlock$2(), _createElementBlock$2("section", _hoisted_2$2, [
                  _cache[25] || (_cache[25] = _createElementVNode$1("div", { class: "dm-form-section-heading" }, [
                    _createElementVNode$1("h3", { class: "dm-section-title" }, "基础设置")
                  ], -1)),
                  _createElementVNode$1("div", _hoisted_3$1, [
                    _createElementVNode$1("div", _hoisted_4$1, [
                      _createElementVNode$1("span", {
                        id: `${_unref$1(controlId)}-enabled`
                      }, "启用同步删除", 8, _hoisted_5$1),
                      _createVNode$2(_component_VSwitch, {
                        disabled: !__props.canManage,
                        modelValue: __props.form.sync_delete_enabled,
                        "onUpdate:modelValue": _cache[2] || (_cache[2] = $event => ((__props.form.sync_delete_enabled) = $event)),
                        "aria-labelledby": `${_unref$1(controlId)}-enabled`,
                        color: "success",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ]),
                    _createElementVNode$1("div", _hoisted_6$1, [
                      _createElementVNode$1("span", {
                        id: `${_unref$1(controlId)}-notify`
                      }, "发送结果通知", 8, _hoisted_7$1),
                      _createVNode$2(_component_VSwitch, {
                        disabled: !__props.canManage,
                        modelValue: __props.form.sync_delete_notify,
                        "onUpdate:modelValue": _cache[3] || (_cache[3] = $event => ((__props.form.sync_delete_notify) = $event)),
                        "aria-labelledby": `${_unref$1(controlId)}-notify`,
                        color: "success",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ]),
                    _createElementVNode$1("div", _hoisted_8$1, [
                      _createElementVNode$1("span", {
                        id: `${_unref$1(controlId)}-mv`
                      }, "启用 MV 联动", 8, _hoisted_9$1),
                      _createVNode$2(_component_VSwitch, {
                        disabled: !__props.canManage,
                        modelValue: __props.form.sync_delete_mv_enabled,
                        "onUpdate:modelValue": _cache[4] || (_cache[4] = $event => ((__props.form.sync_delete_mv_enabled) = $event)),
                        "aria-labelledby": `${_unref$1(controlId)}-mv`,
                        color: "success",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ])
                  ]),
                  _createVNode$2(_component_VRow, {
                    class: _normalizeClass$1(["dm-form-grid", __props.form.sync_delete_mv_enabled && __props.canManage ? 'dm-form-grid--three' : 'dm-form-grid--one'])
                  }, {
                    default: _withCtx$1(() => [
                      _createVNode$2(_component_VCol, {
                        cols: "12",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx$1(() => [
                          _createVNode$2(_component_VSelect, {
                            disabled: !__props.canManage,
                            modelValue: __props.form.sync_delete_servers,
                            "onUpdate:modelValue": _cache[5] || (_cache[5] = $event => ((__props.form.sync_delete_servers) = $event)),
                            items: servers.value,
                            multiple: "",
                            clearable: "",
                            class: "dm-multiselect",
                            label: "Emby 服务器",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, {
                            selection: _withCtx$1(({ item, index }) => [
                              (index < 3)
                                ? (_openBlock$2(), _createBlock$2(_sfc_main$3, {
                                    key: 0,
                                    item: item,
                                    index: index,
                                    total: __props.form.sync_delete_servers.length
                                  }, null, 8, ["item", "index", "total"]))
                                : _createCommentVNode$2("", true)
                            ]),
                            _: 1
                          }, 8, ["disabled", "modelValue", "items"])
                        ]),
                        _: 1
                      }),
                      (__props.form.sync_delete_mv_enabled && __props.canManage)
                        ? (_openBlock$2(), _createElementBlock$2(_Fragment$1, { key: 0 }, [
                            _createVNode$2(_component_VCol, {
                              cols: "12",
                              class: "dm-form-field"
                            }, {
                              default: _withCtx$1(() => [
                                _createVNode$2(_component_VTextField, {
                                  modelValue: __props.form.sync_delete_mv_host,
                                  "onUpdate:modelValue": _cache[6] || (_cache[6] = $event => ((__props.form.sync_delete_mv_host) = $event)),
                                  label: "MV 地址",
                                  placeholder: "留空复用 MP 媒体服务器地址",
                                  density: "compact",
                                  variant: "outlined",
                                  "hide-details": ""
                                }, null, 8, ["modelValue"])
                              ]),
                              _: 1
                            }),
                            _createVNode$2(_component_VCol, {
                              cols: "12",
                              class: "dm-form-field"
                            }, {
                              default: _withCtx$1(() => [
                                _createVNode$2(_component_VTextField, {
                                  modelValue: __props.form.sync_delete_mv_api_key,
                                  "onUpdate:modelValue": _cache[7] || (_cache[7] = $event => ((__props.form.sync_delete_mv_api_key) = $event)),
                                  label: "MV API Key",
                                  type: "password",
                                  autocomplete: "new-password",
                                  placeholder: "留空复用 MP 媒体服务器密钥",
                                  density: "compact",
                                  variant: "outlined",
                                  "hide-details": ""
                                }, null, 8, ["modelValue"])
                              ]),
                              _: 1
                            })
                          ], 64))
                        : _createCommentVNode$2("", true)
                    ]),
                    _: 1
                  }, 8, ["class"]),
                  _cache[26] || (_cache[26] = _createElementVNode$1("div", { class: "dm-form-section-heading mt-4" }, [
                    _createElementVNode$1("h3", { class: "dm-section-title" }, "删除对象与动作")
                  ], -1)),
                  _createElementVNode$1("div", _hoisted_10$1, [
                    (!__props.form.sync_delete_mv_enabled)
                      ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_11$1, [
                          _createElementVNode$1("span", {
                            id: `${_unref$1(controlId)}-cloud`
                          }, "删除网盘文件", 8, _hoisted_12$1),
                          _createVNode$2(_component_VSwitch, {
                            disabled: !__props.canManage,
                            modelValue: __props.form.sync_delete_cloud,
                            "onUpdate:modelValue": _cache[8] || (_cache[8] = $event => ((__props.form.sync_delete_cloud) = $event)),
                            "aria-labelledby": `${_unref$1(controlId)}-cloud`,
                            color: "error",
                            density: "compact",
                            inset: "",
                            "hide-details": ""
                          }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                        ]))
                      : _createCommentVNode$2("", true),
                    _createElementVNode$1("div", _hoisted_13$1, [
                      _createElementVNode$1("span", {
                        id: `${_unref$1(controlId)}-source`
                      }, "删除下载源文件", 8, _hoisted_14$1),
                      _createVNode$2(_component_VSwitch, {
                        disabled: !__props.canManage,
                        modelValue: __props.form.sync_delete_source,
                        "onUpdate:modelValue": _cache[9] || (_cache[9] = $event => ((__props.form.sync_delete_source) = $event)),
                        "aria-labelledby": `${_unref$1(controlId)}-source`,
                        color: "error",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ]),
                    _createElementVNode$1("div", _hoisted_15$1, [
                      _createElementVNode$1("span", {
                        id: `${_unref$1(controlId)}-torrents`
                      }, "移除源种、转种和辅种", 8, _hoisted_16$1),
                      _createVNode$2(_component_VSwitch, {
                        disabled: !__props.canManage,
                        modelValue: __props.form.sync_delete_torrents,
                        "onUpdate:modelValue": _cache[10] || (_cache[10] = $event => ((__props.form.sync_delete_torrents) = $event)),
                        "aria-labelledby": `${_unref$1(controlId)}-torrents`,
                        color: "error",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ]),
                    _createElementVNode$1("div", _hoisted_17$1, [
                      _createElementVNode$1("span", {
                        id: `${_unref$1(controlId)}-records`
                      }, "清理整理记录", 8, _hoisted_18$1),
                      _createVNode$2(_component_VSwitch, {
                        disabled: !__props.canManage,
                        modelValue: __props.form.sync_delete_records,
                        "onUpdate:modelValue": _cache[11] || (_cache[11] = $event => ((__props.form.sync_delete_records) = $event)),
                        "aria-labelledby": `${_unref$1(controlId)}-records`,
                        color: "error",
                        density: "compact",
                        inset: "",
                        "hide-details": ""
                      }, null, 8, ["disabled", "modelValue", "aria-labelledby"])
                    ])
                  ])
                ]))
              : _createCommentVNode$2("", true),
            (__props.section === 'filter')
              ? (_openBlock$2(), _createElementBlock$2("section", _hoisted_19$1, [
                  _cache[31] || (_cache[31] = _createElementVNode$1("div", { class: "dm-form-section-heading" }, [
                    _createElementVNode$1("h3", { class: "dm-section-title" }, "路径映射")
                  ], -1)),
                  (_openBlock$2(true), _createElementBlock$2(_Fragment$1, null, _renderList$1(mappingGroups.value, (group) => {
                    return (_openBlock$2(), _createElementBlock$2("section", {
                      key: group.field,
                      class: "dm-sync-group"
                    }, [
                      _createElementVNode$1("div", _hoisted_20$1, [
                        _createElementVNode$1("div", _hoisted_21$1, [
                          _createVNode$2(_component_VIcon, {
                            icon: group.icon,
                            size: "19"
                          }, null, 8, ["icon"]),
                          _createElementVNode$1("h3", null, _toDisplayString$1(group.title), 1),
                          _createElementVNode$1("span", _hoisted_22$1, _toDisplayString$1(group.rows.length), 1)
                        ]),
                        _createVNode$2(_component_VBtn, {
                          disabled: !__props.canManage,
                          size: "small",
                          variant: "text",
                          color: "primary",
                          "prepend-icon": "mdi-plus",
                          "aria-label": `添加${group.title}映射`,
                          onClick: $event => (addMapping(group.field, group.columns))
                        }, {
                          default: _withCtx$1(() => [...(_cache[27] || (_cache[27] = [
                            _createTextVNode$1("添加映射", -1)
                          ]))]),
                          _: 1
                        }, 8, ["disabled", "aria-label", "onClick"])
                      ]),
                      (!group.rows.length)
                        ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_23$1, "尚未配置" + _toDisplayString$1(group.title) + "映射", 1))
                        : (_openBlock$2(), _createElementBlock$2("div", _hoisted_24$1, [
                            (_openBlock$2(true), _createElementBlock$2(_Fragment$1, null, _renderList$1(group.rows, (row, index) => {
                              return (_openBlock$2(), _createElementBlock$2("details", {
                                key: index,
                                class: "dm-sync-mapping",
                                open: expandedMappings.value[group.field] === index
                              }, [
                                _createElementVNode$1("summary", {
                                  class: "dm-sync-mapping-summary",
                                  onClick: _withModifiers($event => (toggleMapping(group.field, index)), ["prevent"])
                                }, [
                                  _createElementVNode$1("span", _hoisted_27$1, _toDisplayString$1(String(index + 1).padStart(2, '0')), 1),
                                  _createElementVNode$1("span", _hoisted_28$1, [
                                    _createElementVNode$1("strong", {
                                      title: mappingTitle(row)
                                    }, _toDisplayString$1(mappingTitle(row)), 9, _hoisted_29$1),
                                    _createElementVNode$1("span", {
                                      title: row[0]
                                    }, _toDisplayString$1(row[0] || '填写目录，建立路径对应关系'), 9, _hoisted_30$1)
                                  ]),
                                  _createVNode$2(_component_VIcon, {
                                    class: "dm-sync-chevron",
                                    icon: "mdi-chevron-down",
                                    size: "20"
                                  })
                                ], 8, _hoisted_26$1),
                                (expandedMappings.value[group.field] === index)
                                  ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_31$1, [
                                      (_openBlock$2(true), _createElementBlock$2(_Fragment$1, null, _renderList$1(group.inputs, (input) => {
                                        return (_openBlock$2(), _createBlock$2(_component_VTextarea, {
                                          disabled: !__props.canManage,
                                          key: input.column,
                                          "model-value": row[input.column] || '',
                                          label: input.label,
                                          class: "dm-sync-directory",
                                          rows: "2",
                                          "auto-grow": "",
                                          density: "compact",
                                          variant: "outlined",
                                          "hide-details": "",
                                          spellcheck: "false",
                                          "onUpdate:modelValue": $event => (editMapping(group.field, index, input.column, $event))
                                        }, null, 8, ["disabled", "model-value", "label", "onUpdate:modelValue"]))
                                      }), 128)),
                                      _createElementVNode$1("div", _hoisted_32$1, [
                                        _createVNode$2(_component_VBtn, {
                                          disabled: !__props.canManage,
                                          size: "small",
                                          variant: "text",
                                          color: "error",
                                          "prepend-icon": "mdi-delete-outline",
                                          onClick: $event => (removeMapping(group.field, index))
                                        }, {
                                          default: _withCtx$1(() => [...(_cache[28] || (_cache[28] = [
                                            _createTextVNode$1("移除映射", -1)
                                          ]))]),
                                          _: 1
                                        }, 8, ["disabled", "onClick"])
                                      ])
                                    ]))
                                  : _createCommentVNode$2("", true)
                              ], 8, _hoisted_25$1))
                            }), 128))
                          ]))
                    ]))
                  }), 128)),
                  _createElementVNode$1("details", _hoisted_33$1, [
                    _createElementVNode$1("summary", null, [
                      _cache[29] || (_cache[29] = _createTextVNode$1("允许删除范围", -1)),
                      (sourceRoots.value.length)
                        ? (_openBlock$2(), _createElementBlock$2("span", _hoisted_34$1, "（" + _toDisplayString$1(sourceRoots.value.length) + " 个源目录）", 1))
                        : (__props.form.sync_delete_source || __props.form.sync_delete_torrents)
                          ? (_openBlock$2(), _createElementBlock$2("span", _hoisted_35$1, "（请填写源目录）"))
                          : _createCommentVNode$2("", true),
                      _createVNode$2(_component_VIcon, {
                        class: "dm-sync-chevron",
                        icon: "mdi-chevron-down",
                        size: "20"
                      })
                    ]),
                    _createElementVNode$1("div", _hoisted_36$1, [
                      _createVNode$2(_component_VAlert, {
                        type: "warning",
                        variant: "tonal",
                        density: "compact"
                      }, {
                        default: _withCtx$1(() => [...(_cache[30] || (_cache[30] = [
                          _createTextVNode$1("删除动作仅在允许范围内生效，保护目录与仍被新下载引用的文件保留。", -1)
                        ]))]),
                        _: 1
                      }),
                      _createVNode$2(_component_VTextarea, {
                        disabled: !__props.canManage,
                        modelValue: __props.form.sync_delete_source_paths,
                        "onUpdate:modelValue": _cache[12] || (_cache[12] = $event => ((__props.form.sync_delete_source_paths) = $event)),
                        label: "允许删除的下载源目录",
                        rows: "3",
                        "auto-grow": "",
                        density: "compact",
                        variant: "outlined",
                        "hide-details": "",
                        placeholder: "每行一个 MP 容器内下载目录"
                      }, null, 8, ["disabled", "modelValue"]),
                      _createVNode$2(_component_VTextarea, {
                        disabled: !__props.canManage,
                        modelValue: __props.form.sync_delete_source_aliases,
                        "onUpdate:modelValue": _cache[13] || (_cache[13] = $event => ((__props.form.sync_delete_source_aliases) = $event)),
                        label: "历史源路径映射",
                        rows: "3",
                        "auto-grow": "",
                        density: "compact",
                        variant: "outlined",
                        "hide-details": "",
                        placeholder: "每行一条：历史目录#当前 MP 容器目录"
                      }, null, 8, ["disabled", "modelValue"]),
                      _createVNode$2(_component_VTextarea, {
                        disabled: !__props.canManage,
                        modelValue: __props.form.sync_delete_exclude_paths,
                        "onUpdate:modelValue": _cache[14] || (_cache[14] = $event => ((__props.form.sync_delete_exclude_paths) = $event)),
                        label: "保护目录",
                        rows: "2",
                        density: "compact",
                        variant: "outlined",
                        "hide-details": "",
                        placeholder: "每行一个路径"
                      }, null, 8, ["disabled", "modelValue"])
                    ])
                  ])
                ]))
              : _createCommentVNode$2("", true)
          ], 64))
        : (_openBlock$2(), _createElementBlock$2(_Fragment$1, { key: 3 }, [
            (_unref$1(history).state.data && !rows.value.length)
              ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_37$1, _toDisplayString$1(pendingOnly.value ? '暂无待处理记录，可关闭筛选查看全部记录。' : '暂无同步删除记录'), 1))
              : _createCommentVNode$2("", true),
            (_openBlock$2(true), _createElementBlock$2(_Fragment$1, null, _renderList$1(rows.value, (job) => {
              return (_openBlock$2(), _createBlock$2(_sfc_main$6, {
                key: props.pluginId + ':' + job.id,
                "data-sync-record": job.id,
                time: _unref$1(dateText)(job.updated_at),
                name: job.event?.name || job.event?.paths?.[0] || '媒体删除',
                subtitle: job.error || job.mv_result || job.skip_reason || job.plan?.skip_reason || job.event?.paths?.[0] || '',
                status: label(job.state),
                color: color(job.state)
              }, {
                default: _withCtx$1(() => [
                  (job.error)
                    ? (_openBlock$2(), _createElementBlock$2("div", {
                        key: 0,
                        class: _normalizeClass$1(job.state === 'dismissed' ? 'text-medium-emphasis' : 'text-warning')
                      }, _toDisplayString$1(job.state === 'dismissed' ? '原失败原因：' : '') + _toDisplayString$1(job.error), 3))
                    : _createCommentVNode$2("", true),
                  (job.state === 'skipped')
                    ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_38$1, _toDisplayString$1(job.skip_reason || job.plan?.skip_reason), 1))
                    : _createCommentVNode$2("", true),
                  _createVNode$2(_sfc_main$4, {
                    "data-sync-detail": job.id,
                    job: job
                  }, null, 8, ["data-sync-detail", "job"]),
                  (job.state === 'failed')
                    ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_39$1, [
                        (job.review?.retry_reason)
                          ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_40$1, "无法重试：" + _toDisplayString$1(job.review.retry_reason), 1))
                          : _createCommentVNode$2("", true),
                        (job.review?.dismiss_reason)
                          ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_41$1, _toDisplayString$1(job.review.dismiss_reason), 1))
                          : _createCommentVNode$2("", true),
                        (job.review?.dismiss_allowed)
                          ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_42$1, "忽略后不再提醒，历史保留。"))
                          : _createCommentVNode$2("", true),
                        _createElementVNode$1("div", _hoisted_43$1, [
                          _createVNode$2(_component_VBtn, {
                            color: "warning",
                            variant: "tonal",
                            size: "small",
                            title: "按原有范围重新核验，确认后继续重试",
                            loading: retryId.value === job.id && actionKind.value === 'retry',
                            disabled: !props.canManage || !enabled.value || Boolean(retryId.value) || job.review?.retry_allowed === false,
                            onClick: $event => (requestAction('retry', job))
                          }, {
                            default: _withCtx$1(() => [...(_cache[32] || (_cache[32] = [
                              _createTextVNode$1("核验重试", -1)
                            ]))]),
                            _: 1
                          }, 8, ["loading", "disabled", "onClick"]),
                          (job.review?.dismiss_allowed)
                            ? (_openBlock$2(), _createBlock$2(_component_VBtn, {
                                key: 0,
                                variant: "text",
                                size: "small",
                                title: "忽略本条失败记录，不再提醒，历史保留",
                                loading: retryId.value === job.id && actionKind.value === 'ignore',
                                disabled: !props.canManage || Boolean(retryId.value),
                                onClick: $event => (requestIgnore(job))
                              }, {
                                default: _withCtx$1(() => [...(_cache[33] || (_cache[33] = [
                                  _createTextVNode$1("忽略记录", -1)
                                ]))]),
                                _: 1
                              }, 8, ["loading", "disabled", "onClick"]))
                            : _createCommentVNode$2("", true)
                        ])
                      ]))
                    : _createCommentVNode$2("", true)
                ]),
                _: 2
              }, 1032, ["data-sync-record", "time", "name", "subtitle", "status", "color"]))
            }), 128)),
            _createVNode$2(_component_VDialog, {
              modelValue: actionDialog.value,
              "onUpdate:modelValue": _cache[17] || (_cache[17] = $event => ((actionDialog).value = $event)),
              "max-width": "560",
              scrollable: "",
              persistent: Boolean(retryId.value)
            }, {
              default: _withCtx$1(() => [
                _createVNode$2(_component_VCard, { class: "dm-ui" }, {
                  default: _withCtx$1(() => [
                    _createVNode$2(_component_VCardTitle, { class: "dm-dialog-title dm-dialog-heading" }, {
                      default: _withCtx$1(() => [
                        _cache[34] || (_cache[34] = _createTextVNode$1("确认重新执行", -1)),
                        _createVNode$2(_component_VSpacer),
                        _createVNode$2(_component_VBtn, {
                          icon: "mdi-close",
                          variant: "text",
                          size: "small",
                          "aria-label": "关闭",
                          disabled: Boolean(retryId.value),
                          onClick: _cache[15] || (_cache[15] = $event => (actionDialog.value = false))
                        }, null, 8, ["disabled"])
                      ]),
                      _: 1
                    }),
                    _createVNode$2(_component_VDivider),
                    _createVNode$2(_component_VCardText, { class: "dm-dialog-body" }, {
                      default: _withCtx$1(() => [
                        _createElementVNode$1("div", _hoisted_44$1, _toDisplayString$1(actionJob.value?.event?.name || '媒体删除'), 1),
                        (actionJob.value?.event?.channel === 'muvyo')
                          ? (_openBlock$2(), _createElementBlock$2("div", _hoisted_45$1, "将核验新版和旧资源归属，确认后清理旧资源。已发出的删除请求只回读结果。"))
                          : (_openBlock$2(), _createElementBlock$2("div", _hoisted_46, "将按这条记录原有范围重新核验，并可能继续删除文件、移除种子或清理记录。请先确认关联明细及失败原因已经处理。")),
                        (actionError.value)
                          ? (_openBlock$2(), _createBlock$2(_component_VAlert, {
                              key: 2,
                              type: "warning",
                              variant: "tonal",
                              density: "compact",
                              class: "mt-3"
                            }, {
                              default: _withCtx$1(() => [
                                _createTextVNode$1(_toDisplayString$1(actionError.value), 1)
                              ]),
                              _: 1
                            }))
                          : _createCommentVNode$2("", true)
                      ]),
                      _: 1
                    }),
                    _createVNode$2(_component_VDivider),
                    _createVNode$2(_component_VCardActions, { class: "dm-dialog-actions" }, {
                      default: _withCtx$1(() => [
                        _createVNode$2(_component_VSpacer),
                        _createVNode$2(_component_VBtn, {
                          variant: "text",
                          disabled: Boolean(retryId.value),
                          onClick: _cache[16] || (_cache[16] = $event => (actionDialog.value = false))
                        }, {
                          default: _withCtx$1(() => [...(_cache[35] || (_cache[35] = [
                            _createTextVNode$1("取消", -1)
                          ]))]),
                          _: 1
                        }, 8, ["disabled"]),
                        _createVNode$2(_component_VBtn, {
                          color: "error",
                          variant: "flat",
                          loading: Boolean(retryId.value),
                          disabled: !props.canManage || Boolean(retryId.value),
                          onClick: confirmAction
                        }, {
                          default: _withCtx$1(() => [...(_cache[36] || (_cache[36] = [
                            _createTextVNode$1("确认重试", -1)
                          ]))]),
                          _: 1
                        }, 8, ["loading", "disabled"])
                      ]),
                      _: 1
                    })
                  ]),
                  _: 1
                })
              ]),
              _: 1
            }, 8, ["modelValue", "persistent"])
          ], 64)),
      _createVNode$2(_component_VDialog, {
        modelValue: ignoreDialog.value,
        "onUpdate:modelValue": _cache[20] || (_cache[20] = $event => ((ignoreDialog).value = $event)),
        "max-width": "520",
        scrollable: "",
        persistent: Boolean(retryId.value)
      }, {
        default: _withCtx$1(() => [
          _createVNode$2(_component_VCard, { class: "dm-ui" }, {
            default: _withCtx$1(() => [
              _createVNode$2(_component_VCardTitle, { class: "dm-dialog-title" }, {
                default: _withCtx$1(() => [
                  _cache[37] || (_cache[37] = _createTextVNode$1("确认忽略记录", -1)),
                  _createVNode$2(_component_VSpacer),
                  _createVNode$2(_component_VBtn, {
                    icon: "mdi-close",
                    variant: "text",
                    size: "small",
                    "aria-label": "关闭",
                    disabled: Boolean(retryId.value),
                    onClick: _cache[18] || (_cache[18] = $event => {ignoreDialog.value = false; ignoreJob.value = null;})
                  }, null, 8, ["disabled"])
                ]),
                _: 1
              }),
              _createVNode$2(_component_VDivider),
              _createVNode$2(_component_VCardText, { class: "dm-dialog-body" }, {
                default: _withCtx$1(() => [
                  _createElementVNode$1("div", _hoisted_47, _toDisplayString$1(ignoreJob.value?.event?.name || '媒体删除'), 1),
                  _cache[38] || (_cache[38] = _createElementVNode$1("div", null, "忽略后不再提醒，历史记录保留；不会删除文件或种子。", -1)),
                  (ignoreJob.value?.error)
                    ? (_openBlock$2(), _createBlock$2(_component_VAlert, {
                        key: 0,
                        type: "warning",
                        variant: "tonal",
                        density: "compact",
                        class: "mt-3"
                      }, {
                        default: _withCtx$1(() => [
                          _createTextVNode$1(_toDisplayString$1(ignoreJob.value.error), 1)
                        ]),
                        _: 1
                      }))
                    : _createCommentVNode$2("", true),
                  (ignoreJob.value?.review?.dismiss_reason)
                    ? (_openBlock$2(), _createBlock$2(_component_VAlert, {
                        key: 1,
                        type: "info",
                        variant: "tonal",
                        density: "compact",
                        class: "mt-3"
                      }, {
                        default: _withCtx$1(() => [
                          _createTextVNode$1(_toDisplayString$1(ignoreJob.value.review.dismiss_reason), 1)
                        ]),
                        _: 1
                      }))
                    : _createCommentVNode$2("", true),
                  (actionError.value)
                    ? (_openBlock$2(), _createBlock$2(_component_VAlert, {
                        key: 2,
                        type: "warning",
                        variant: "tonal",
                        density: "compact",
                        class: "mt-3"
                      }, {
                        default: _withCtx$1(() => [
                          _createTextVNode$1(_toDisplayString$1(actionError.value), 1)
                        ]),
                        _: 1
                      }))
                    : _createCommentVNode$2("", true)
                ]),
                _: 1
              }),
              _createVNode$2(_component_VDivider),
              _createVNode$2(_component_VCardActions, { class: "dm-dialog-actions" }, {
                default: _withCtx$1(() => [
                  _createVNode$2(_component_VSpacer),
                  _createVNode$2(_component_VBtn, {
                    variant: "text",
                    disabled: Boolean(retryId.value),
                    onClick: _cache[19] || (_cache[19] = $event => {ignoreDialog.value = false; ignoreJob.value = null;})
                  }, {
                    default: _withCtx$1(() => [...(_cache[39] || (_cache[39] = [
                      _createTextVNode$1("取消", -1)
                    ]))]),
                    _: 1
                  }, 8, ["disabled"]),
                  _createVNode$2(_component_VBtn, {
                    color: "warning",
                    variant: "tonal",
                    loading: retryId.value === ignoreJob.value?.id && actionKind.value === 'ignore',
                    disabled: !props.canManage || Boolean(retryId.value),
                    onClick: confirmIgnore
                  }, {
                    default: _withCtx$1(() => [...(_cache[40] || (_cache[40] = [
                      _createTextVNode$1("确认忽略记录", -1)
                    ]))]),
                    _: 1
                  }, 8, ["loading", "disabled"])
                ]),
                _: 1
              })
            ]),
            _: 1
          })
        ]),
        _: 1
      }, 8, ["modelValue", "persistent"]),
      _createVNode$2(_component_VDialog, {
        modelValue: dismissAllDialog.value,
        "onUpdate:modelValue": _cache[23] || (_cache[23] = $event => ((dismissAllDialog).value = $event)),
        "max-width": "520",
        scrollable: "",
        persistent: Boolean(retryId.value)
      }, {
        default: _withCtx$1(() => [
          _createVNode$2(_component_VCard, { class: "dm-ui" }, {
            default: _withCtx$1(() => [
              _createVNode$2(_component_VCardTitle, { class: "dm-dialog-title" }, {
                default: _withCtx$1(() => [
                  _cache[41] || (_cache[41] = _createTextVNode$1("忽略可忽略项", -1)),
                  _createVNode$2(_component_VSpacer),
                  _createVNode$2(_component_VBtn, {
                    icon: "mdi-close",
                    variant: "text",
                    size: "small",
                    "aria-label": "关闭",
                    disabled: Boolean(retryId.value),
                    onClick: _cache[21] || (_cache[21] = $event => (dismissAllDialog.value = false))
                  }, null, 8, ["disabled"])
                ]),
                _: 1
              }),
              _createVNode$2(_component_VDivider),
              _createVNode$2(_component_VCardText, { class: "dm-dialog-body" }, {
                default: _withCtx$1(() => [
                  _createElementVNode$1("div", null, "将忽略当前 " + _toDisplayString$1(dismissibleCount.value) + " 条符合安全条件的记录。", 1),
                  _cache[42] || (_cache[42] = _createElementVNode$1("div", { class: "mt-3" }, "仅关闭提醒与待处理标记，不删除任何文件或种子；已有执行计划或保护标记的记录会保留。", -1)),
                  (actionError.value)
                    ? (_openBlock$2(), _createBlock$2(_component_VAlert, {
                        key: 0,
                        type: "warning",
                        variant: "tonal",
                        density: "compact",
                        class: "mt-3"
                      }, {
                        default: _withCtx$1(() => [
                          _createTextVNode$1(_toDisplayString$1(actionError.value), 1)
                        ]),
                        _: 1
                      }))
                    : _createCommentVNode$2("", true)
                ]),
                _: 1
              }),
              _createVNode$2(_component_VDivider),
              _createVNode$2(_component_VCardActions, { class: "dm-dialog-actions" }, {
                default: _withCtx$1(() => [
                  _createVNode$2(_component_VSpacer),
                  _createVNode$2(_component_VBtn, {
                    variant: "text",
                    disabled: Boolean(retryId.value),
                    onClick: _cache[22] || (_cache[22] = $event => (dismissAllDialog.value = false))
                  }, {
                    default: _withCtx$1(() => [...(_cache[43] || (_cache[43] = [
                      _createTextVNode$1("取消", -1)
                    ]))]),
                    _: 1
                  }, 8, ["disabled"]),
                  _createVNode$2(_component_VBtn, {
                    variant: "tonal",
                    loading: retryId.value === 'dismiss-all',
                    disabled: !__props.canManage || !dismissibleCount.value || Boolean(retryId.value),
                    onClick: confirmDismissAll
                  }, {
                    default: _withCtx$1(() => [
                      _createTextVNode$1("确认忽略 " + _toDisplayString$1(dismissibleCount.value) + " 条", 1)
                    ]),
                    _: 1
                  }, 8, ["loading", "disabled"])
                ]),
                _: 1
              })
            ]),
            _: 1
          })
        ]),
        _: 1
      }, 8, ["modelValue", "persistent"])
    ]),
    _: 2
  }, [
    (__props.mode === 'history')
      ? {
          name: "tools",
          fn: _withCtx$1(() => [
            (_unref$1(history).state.data)
              ? (_openBlock$2(), _createElementBlock$2("span", _hoisted_1$2, _toDisplayString$1(enabled.value ? '同步删除已启用' : '同步删除未启用'), 1))
              : _createCommentVNode$2("", true),
            _createVNode$2(_component_VSwitch, {
              modelValue: pendingOnly.value,
              "onUpdate:modelValue": [
                _cache[0] || (_cache[0] = $event => ((pendingOnly).value = $event)),
                filterHistory
              ],
              label: "仅待处理",
              density: "compact",
              "hide-details": "",
              inset: ""
            }, null, 8, ["modelValue"]),
            (__props.canManage && dismissibleCount.value)
              ? (_openBlock$2(), _createBlock$2(_component_VBtn, {
                  key: 1,
                  size: "small",
                  variant: "text",
                  disabled: Boolean(retryId.value) || _unref$1(history).state.loading,
                  title: "仅关闭符合安全条件的失败提醒",
                  onClick: _cache[1] || (_cache[1] = $event => {actionError.value = ''; dismissAllDialog.value = true;})
                }, {
                  default: _withCtx$1(() => [
                    _createTextVNode$1("一键忽略可忽略项（" + _toDisplayString$1(dismissibleCount.value) + "）", 1)
                  ]),
                  _: 1
                }, 8, ["disabled"]))
              : _createCommentVNode$2("", true),
            (__props.showRefresh)
              ? (_openBlock$2(), _createBlock$2(_component_VBtn, {
                  key: 2,
                  size: "small",
                  variant: "text",
                  icon: "mdi-refresh",
                  title: "刷新同步删除记录",
                  loading: _unref$1(history).state.loading,
                  "aria-label": "刷新同步删除记录",
                  onClick: load
                }, null, 8, ["loading"]))
              : _createCommentVNode$2("", true)
          ]),
          key: "0"
        }
      : undefined,
    (__props.mode === 'history')
      ? {
          name: "summary",
          fn: _withCtx$1(() => [
            (error.value)
              ? (_openBlock$2(), _createBlock$2(_component_VAlert, {
                  key: 0,
                  type: "warning",
                  variant: "tonal",
                  density: "compact",
                  class: "mb-3"
                }, {
                  default: _withCtx$1(() => [
                    _createTextVNode$1(_toDisplayString$1(error.value), 1)
                  ]),
                  _: 1
                }))
              : _createCommentVNode$2("", true),
            (notice.value)
              ? (_openBlock$2(), _createBlock$2(_component_VAlert, {
                  key: 1,
                  type: "info",
                  variant: "tonal",
                  density: "compact",
                  class: "mb-3"
                }, {
                  default: _withCtx$1(() => [
                    _createTextVNode$1(_toDisplayString$1(notice.value), 1)
                  ]),
                  _: 1
                }))
              : _createCommentVNode$2("", true)
          ]),
          key: "1"
        }
      : undefined
  ]), 1040, ["onRetry", "onPageSize"]))
}
}

};
const SyncDeletePane = /*#__PURE__*/_export_sfc(_sfc_main$2, [['__scopeId',"data-v-871f8c70"]]);

const {resolveComponent:_resolveComponent$1,createVNode:_createVNode$1,openBlock:_openBlock$1,createBlock:_createBlock$1,createCommentVNode:_createCommentVNode$1,createElementBlock:_createElementBlock$1} = await importShared('vue');


const _hoisted_1$1 = { class: "dm-auto-cron" };
const _hoisted_2$1 = {
  key: 0,
  class: "dm-auto-cron-time"
};

const {ref: ref$3,watch: watch$3} = await importShared('vue');


const _sfc_main$1 = {
  __name: 'AutoDeleteCron',
  props: { modelValue: { type: String, default: '' }, disabled: Boolean },
  emits: ['update:modelValue'],
  setup(__props, { emit: __emit }) {

const props = __props;
const emit = __emit;
const preset = ref$3('custom');
const minute = ref$3(0);
const hour = ref$3(3);
const day = ref$3(0);
const choices = [{ title: '每天指定时间', value: 'daily' }, { title: '每小时', value: 'hourly' }, { title: '每周', value: 'weekly' }, { title: '自定义表达式', value: 'custom' }];
function publish() {
  if (preset.value === 'custom') return
  const min = Math.max(0, Math.min(59, Number(minute.value) || 0));
  const h = Math.max(0, Math.min(23, Number(hour.value) || 0));
  emit('update:modelValue', preset.value === 'hourly' ? `${min} * * * *` : preset.value === 'daily' ? `${min} ${h} * * *` : `${min} ${h} * * ${day.value}`);
}
watch$3(() => props.modelValue, value => {
  const fields = String(value || '').trim().split(/\s+/);
  if (fields.length !== 5 || !/^\d+$/.test(fields[0]) || fields[2] !== '*' || fields[3] !== '*') { preset.value = 'custom'; return }
  minute.value = Number(fields[0]);
  if (fields[1] === '*' && fields[4] === '*') preset.value = 'hourly';
  else if (/^\d+$/.test(fields[1])) { hour.value = Number(fields[1]); preset.value = fields[4] === '*' ? 'daily' : /^\d$/.test(fields[4]) ? 'weekly' : 'custom'; if (preset.value === 'weekly') day.value = Number(fields[4]); }
  else preset.value = 'custom';
}, { immediate: true });

return (_ctx, _cache) => {
  const _component_VSelect = _resolveComponent$1("VSelect");
  const _component_VTextField = _resolveComponent$1("VTextField");

  return (_openBlock$1(), _createElementBlock$1("div", _hoisted_1$1, [
    _createVNode$1(_component_VSelect, {
      modelValue: preset.value,
      "onUpdate:modelValue": [
        _cache[0] || (_cache[0] = $event => ((preset).value = $event)),
        publish
      ],
      disabled: __props.disabled,
      items: choices,
      label: "周期预设",
      variant: "outlined",
      density: "compact",
      "hide-details": ""
    }, null, 8, ["modelValue", "disabled"]),
    (preset.value !== 'custom')
      ? (_openBlock$1(), _createElementBlock$1("div", _hoisted_2$1, [
          (preset.value === 'weekly')
            ? (_openBlock$1(), _createBlock$1(_component_VSelect, {
                key: 0,
                modelValue: day.value,
                "onUpdate:modelValue": [
                  _cache[1] || (_cache[1] = $event => ((day).value = $event)),
                  publish
                ],
                disabled: __props.disabled,
                items: ['周一','周二','周三','周四','周五','周六','周日'].map((title, value) => ({title,value})),
                label: "星期",
                variant: "outlined",
                density: "compact",
                "hide-details": ""
              }, null, 8, ["modelValue", "disabled", "items"]))
            : _createCommentVNode$1("", true),
          (preset.value !== 'hourly')
            ? (_openBlock$1(), _createBlock$1(_component_VTextField, {
                key: 1,
                modelValue: hour.value,
                "onUpdate:modelValue": [
                  _cache[2] || (_cache[2] = $event => ((hour).value = $event)),
                  publish
                ],
                modelModifiers: { number: true },
                disabled: __props.disabled,
                type: "number",
                min: "0",
                max: "23",
                label: "时",
                variant: "outlined",
                density: "compact",
                "hide-details": ""
              }, null, 8, ["modelValue", "disabled"]))
            : _createCommentVNode$1("", true),
          _createVNode$1(_component_VTextField, {
            modelValue: minute.value,
            "onUpdate:modelValue": [
              _cache[3] || (_cache[3] = $event => ((minute).value = $event)),
              publish
            ],
            modelModifiers: { number: true },
            disabled: __props.disabled,
            type: "number",
            min: "0",
            max: "59",
            label: "分",
            variant: "outlined",
            density: "compact",
            "hide-details": ""
          }, null, 8, ["modelValue", "disabled"])
        ]))
      : _createCommentVNode$1("", true),
    _createVNode$1(_component_VTextField, {
      "model-value": __props.modelValue,
      disabled: __props.disabled,
      label: "Cron 表达式",
      density: "compact",
      variant: "outlined",
      placeholder: "0 3 * * *",
      "hide-details": "",
      "onUpdate:modelValue": _cache[4] || (_cache[4] = $event => (emit('update:modelValue', $event)))
    }, null, 8, ["model-value", "disabled"])
  ]))
}
}

};
const AutoDeleteCron = /*#__PURE__*/_export_sfc(_sfc_main$1, [['__scopeId',"data-v-5d551d8b"]]);

const {unref:_unref,createTextVNode:_createTextVNode,resolveComponent:_resolveComponent,withCtx:_withCtx,openBlock:_openBlock,createBlock:_createBlock,createCommentVNode:_createCommentVNode,createVNode:_createVNode,createElementVNode:_createElementVNode,toDisplayString:_toDisplayString,renderList:_renderList,Fragment:_Fragment,createElementBlock:_createElementBlock,mergeProps:_mergeProps,normalizeClass:_normalizeClass,resolveDynamicComponent:_resolveDynamicComponent,createSlots:_createSlots} = await importShared('vue');


const _hoisted_1 = {
  class: "dm-action-pair",
  role: "group",
  "aria-label": "自动删除运行操作"
};
const _hoisted_2 = { class: "text-caption text-medium-emphasis mb-3" };
const _hoisted_3 = {
  key: 1,
  class: "text-caption text-medium-emphasis mb-3"
};
const _hoisted_4 = { class: "dm-history-tools dm-auto-history-filters" };
const _hoisted_5 = {
  key: 0,
  class: "dm-form-section-heading"
};
const _hoisted_6 = { class: "dm-section-heading" };
const _hoisted_7 = {
  class: "dm-heading-actions",
  role: "group",
  "aria-label": "自动删除运行操作"
};
const _hoisted_8 = {
  key: 1,
  class: "text-caption mb-3",
  role: "status"
};
const _hoisted_9 = {
  key: 0,
  "data-config-section": "basic"
};
const _hoisted_10 = { class: "dm-switch-group" };
const _hoisted_11 = { class: "dm-switch-row" };
const _hoisted_12 = ["id"];
const _hoisted_13 = { class: "dm-switch-row" };
const _hoisted_14 = ["id"];
const _hoisted_15 = {
  key: 1,
  "data-config-section": "advanced"
};
const _hoisted_16 = {
  key: 0,
  class: "text-caption text-medium-emphasis mb-3"
};
const _hoisted_17 = {
  key: 1,
  class: "dm-auto-empty"
};
const _hoisted_18 = { class: "dm-auto-confirm-list" };
const _hoisted_19 = { class: "dm-auto-confirm-name" };
const _hoisted_20 = { class: "dm-auto-toolbar" };
const _hoisted_21 = {
  key: 2,
  "data-config-section": "filter"
};
const _hoisted_22 = { class: "dm-form-section-heading" };
const _hoisted_23 = {
  class: "dm-heading-actions",
  role: "group",
  "aria-label": "自动删除规则操作"
};
const _hoisted_24 = {
  key: 0,
  class: "dm-auto-empty"
};
const _hoisted_25 = { class: "dm-switch-group" };
const _hoisted_26 = { class: "dm-switch-row" };
const _hoisted_27 = ["id"];
const _hoisted_28 = { class: "dm-switch-row" };
const _hoisted_29 = ["id"];
const _hoisted_30 = { class: "dm-auto-toolbar mt-3" };
const _hoisted_31 = { class: "dm-auto-toolbar mt-3" };
const _hoisted_32 = {
  key: 3,
  class: "text-caption my-3"
};
const _hoisted_33 = { key: 4 };
const _hoisted_34 = { class: "text-caption" };
const _hoisted_35 = {
  key: 0,
  class: "text-caption text-warning"
};
const _hoisted_36 = {
  key: 1,
  class: "text-caption text-warning"
};
const _hoisted_37 = {
  key: 2,
  "data-execution-history": "",
  class: "dm-history-surface"
};
const _hoisted_38 = {
  key: 0,
  class: "dm-history-empty"
};
const _hoisted_39 = { key: 1 };
const _hoisted_40 = { class: "dm-history-facts" };
const _hoisted_41 = { key: 0 };
const _hoisted_42 = { class: "text-error" };
const _hoisted_43 = { class: "dm-history-actions" };
const _hoisted_44 = {
  key: 0,
  class: "dm-action-pair",
  role: "group",
  "aria-label": "暂停保护处置"
};
const _hoisted_45 = { class: "text-caption ml-8 mb-2" };
const {ref: ref$2,computed,watch: watch$2,onBeforeUnmount: onBeforeUnmount$1,useId} = await importShared('vue');

const sourcePathMessage = '请填写「允许删除的下载目录」。选择删除下载数据时，至少需要一个 MP 容器内的下载目录。';
const ruleIdMessage = '无法生成规则编号，未添加规则';

const _sfc_main = {
  __name: 'AutoDeletePane',
  props: {
  api: { type: [Object, Function], default: null }, pluginId: { type: String, required: true }, canManage: Boolean,
  mode: { type: String, default: 'history' }, section: { type: String, default: 'basic' },
  active: { type: Boolean, default: true },
  downloaderRequest: { type: Object, default: null },
  showRefresh: { type: Boolean, default: true },
},
  emits: ['saved'],
  setup(__props, { expose: __expose, emit: __emit }) {

const props = __props;
const emit = __emit;
const controlId = useId();
const settings = ref$2(null);
const revision = ref$2(0);
const saved = ref$2('');
const downloaders = ref$2([]);
const downloadersReady = ref$2(false);
const status = ref$2({});
const history = useHistoryPagination();
const historyPanel = ref$2(null);
const records = computed(() => history.state.data?.items || []);
const filterState = ref$2('');
const filterRule = ref$2('');
const filterDownloader = ref$2('');
const previewResult = ref$2(null);
const busy = ref$2('');
const refreshing = ref$2(false);
const message = ref$2('');
const error = ref$2('');
const confirmRule = ref$2(null);
const confirmJobs = ref$2([]);
const confirmPage = ref$2(1);
const confirmTotal = ref$2(0);
const confirmEvidence = ref$2({});
const selectedJobs = ref$2([]);
const acceptHistory = ref$2(false);
const deletingRule = ref$2(null);
let context = 0;
let loadRevision = 0;
let disposed = false;
let timer = null;
let polling = false;
const dirty = computed(() => settings.value && JSON.stringify(settings.value) !== saved.value);
const scanning = computed(() => ['running', 'accepted'].includes(status.value.state) || Boolean(status.value.once_pending));
const runDisabledReason = computed(() => !props.canManage ? '当前登录身份没有管理权限'
  : busy.value || scanning.value ? '任务正在运行，请等待当前轮次结束'
  : dirty.value ? '自动删除设置有未保存修改，请先保存配置'
  : !status.value.active ? '自动删除尚未启用或配置未就绪' : '');
function removeRule() {
  if (!props.canManage || busy.value || !deletingRule.value) return
  settings.value.rules = settings.value.rules.filter(rule => rule.id !== deletingRule.value.id);
  deletingRule.value = null;
}
const needsSourcePaths = computed(() => settings.value?.rules.some(rule => rule.enabled && rule.action === 'data'));
const missingSourcePaths = computed(() => needsSourcePaths.value && !settings.value.source_paths.length);
const regexFields = [
  ['name_include', '种子名称包含正则'], ['name_exclude', '种子名称排除正则'],
  ['path_include', '保存路径包含正则'], ['path_exclude', '保存路径排除正则'],
  ['tracker_include', 'Tracker 包含正则'], ['tracker_exclude', 'Tracker 排除正则'],
  ['tag_include', '标签包含正则'], ['tag_exclude', '标签排除正则'],
  ['tracker_error', 'Tracker 状态/报错正则'], ['category', '分类正则'],
];
const numberFields = [['ratio_min', '最小分享率', ''], ['ratio_max', '最大分享率', ''],
  ['size_gib_min', '最小体积', 'GiB'], ['size_gib_max', '最大体积', 'GiB'],
  ['seed_hours_min', '最少做种', '小时'], ['added_hours_min', '最少添加', '小时'], ['upload_kib_max', '最大上传', 'KiB/s']];
const stateItems = [{ title: '全部结果', value: '' }, { title: '已暂停', value: 'paused' }, { title: '等待正式处理', value: 'approved' },
  { title: '待复核', value: 'review' }, { title: '已移除种子', value: 'removed' }, { title: '已删除种子及数据', value: 'deleted' }, { title: '已解除保护', value: 'released' }];
const protectedStates = new Set(['paused', 'review', 'approved']);
const getApi = path => getPluginApi(props.api, props.pluginId, path, { feedback: 'silent' });
const postApi = (path, body = {}) => postPluginJsonApi(props.api, props.pluginId, path, body, { feedback: 'silent' });
function copy(value) { return JSON.parse(JSON.stringify(value)) }
const timeText = formatHistoryTime;
function stateText(value) { return stateItems.find(item => item.value === value)?.title || ({ prepared: '准备中', removing: '移除中', deleting: '删除文件中', absent: '原任务已不存在' })[value] || value }
function recordColor(value) { return value === 'review' ? 'warning' : ['removed', 'deleted', 'released', 'absent'].includes(value) ? 'success' : 'info' }
function owns(revisionAtStart) { return !disposed && revisionAtStart === context }
function formatError(reason) {
  const payload = reason?.payload ?? reason?.response?.data;
  const issues = Array.isArray(payload?.data) ? payload.data : payload?.detail;
  if (Array.isArray(issues)) {
    const messages = issues.map(issue => {
      const message = issue?.message || issue?.msg;
      if (!message) return ''
      const path = (issue.location || issue.loc || []).filter(part => !['body', 'settings'].includes(part)).join('.');
      const detail = message.replace(/^Value error,\s*/i, '');
      return path ? `${path}：${detail}` : detail
    }).filter(Boolean);
    if (messages.length) return messages.join('；')
  }
  return (typeof issues === 'string' && issues) || payload?.message || reason?.message || '请求失败'
}

async function load({ all = false } = {}) {
  const current = context;
  const request = ++loadRevision;
  refreshing.value = true;
  const tasks = [getApi('auto_delete/status').then(value => {
    if (owns(current) && request === loadRevision) status.value = value;
  })];
  if (props.mode === 'history') tasks.push(loadHistory());
  if (all) {
    tasks.push(getApi('auto_delete/config').then(value => {
      if (!owns(current) || dirty.value || request !== loadRevision && settings.value) return
      settings.value = copy(value.settings);
      saved.value = JSON.stringify(settings.value);
      revision.value = value.revision;
    }));
    tasks.push((props.downloaderRequest || getApi('downloaders')).then(value => {
      if (owns(current)) {
        downloaders.value = (value || []).filter(item => ['qbittorrent', 'transmission'].includes(item.type));
        downloadersReady.value = true;
      }
    }));
  }
  const results = await Promise.allSettled(tasks);
  if (!owns(current) || request !== loadRevision) return
  refreshing.value = false;
  const failed = results.find(item => item.status === 'rejected' && !isApiRequestCancellation(item.reason));
  if (failed) error.value = formatError(failed.reason);
}

function loadHistory(page, scroll = false) {
  const { api, pluginId } = props;
  const filters = { state: filterState.value, rule_id: filterRule.value, downloader: filterDownloader.value };
  return history.load((index, signal, pageSize) => {
    const query = new URLSearchParams({ ...filters, page: String(index), page_size: String(pageSize) });
    return getPluginApi(api, pluginId, `auto_delete/history?${query}`, { signal, feedback: 'silent' })
  }, { page, scroll })
}

async function action(name, callback) {
  if (busy.value || !props.canManage) return false
  const current = context;
  busy.value = name;
  error.value = '';
  message.value = '';
  try {
    await callback(current);
    if (owns(current)) await load();
    return owns(current)
  } catch (reason) {
    if (owns(current) && !isApiRequestCancellation(reason)) {
      error.value = formatError(reason);
      if (reason?.payload?.data?.items?.length) await load();
    }
    return false
  } finally { if (owns(current)) busy.value = ''; }
}

function createRuleId() {
  const usedIds = new Set(settings.value.rules.map(rule => rule.id));
  const bytes = new Uint8Array(16);
  for (let attempt = 0; attempt < 5; attempt++) {
    try { globalThis.crypto.getRandomValues(bytes); } catch { return null }
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    const id = Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
    if (!usedIds.has(id)) return id
  }
  return null
}
function appendRule(makeRule) {
  const id = createRuleId();
  if (!id) { error.value = ruleIdMessage; return }
  settings.value.rules.push(makeRule(id));
  if (error.value === ruleIdMessage) error.value = '';
}
function newRule(id) {
  return { id, name: '新规则', revision: 1, enabled: false, mode: 'debug', action: 'torrent',
    downloaders: [], ignore_case: true, consecutive: 2, conditions: Object.fromEntries([...regexFields.map(([key]) => [key, '']), ...numberFields.map(([key]) => [key, null])]) }
}
function addRule() { appendRule(newRule); }
function duplicate(rule) {
  appendRule(id => ({ ...copy(rule), id, name: `${rule.name} 副本`, revision: 1, mode: 'debug', enabled: false }));
}
function numberValue(rule, key, value) {
  rule.conditions[key] = value === '' || value === null ? null : Number(value);
}
function setPaths(key, value) { settings.value[key] = String(value || '').split('\n').map(item => item.trim()).filter(Boolean); }
function checkedDraft() {
  if (missingSourcePaths.value) throw new Error(sourcePathMessage)
  for (const rule of settings.value.rules) {
    for (const [key, label] of numberFields) {
      const value = rule.conditions[key];
      if (value !== null && value !== undefined && (!Number.isFinite(value) || value < 0)) throw new Error(`${rule.name}：${label} 必须是非负数或留空`)
    }
  }
  return copy(settings.value)
}
function publishSettings(response) {
  settings.value = copy(response.settings);
  revision.value = response.revision;
  saved.value = JSON.stringify(settings.value);
  emit('saved', { ...Object.fromEntries(Object.entries(settings.value).map(([key, value]) => ['auto_delete_' + key, copy(value)])), auto_delete_config_revision: response.revision });
}
async function save() {
  const expected = revision.value;
  return action('save', async current => {
    const draft = checkedDraft();
    const response = await postApi('auto_delete/config', { expected_revision: expected, settings: draft });
    if (!owns(current)) return
    if (JSON.stringify(settings.value) === JSON.stringify(draft)) publishSettings(response);
    else {
      revision.value = response.revision;
      saved.value = JSON.stringify(response.settings);
      emit('saved', { ...Object.fromEntries(Object.entries(response.settings).map(([key, value]) => ['auto_delete_' + key, copy(value)])), auto_delete_config_revision: response.revision });
    }
    previewResult.value = null;
    message.value = '设置已保存。修改关键条件后，相关规则自动回到暂停调试。';
  })
}
async function preview(rule = null) {
  await action('preview', async current => {
    const draft = checkedDraft();
    const previewDraft = rule ? { ...draft, rules: draft.rules.filter(item => item.id === rule.id) } : draft;
    const response = await postApi('auto_delete/preview', { settings: previewDraft });
    if (owns(current) && JSON.stringify(settings.value) === JSON.stringify(draft)) previewResult.value = response;
  });
}
async function run() {
  if (!status.value.active || dirty.value || scanning.value) return
  await action('run', async current => { const response = await postApi('auto_delete/run'); if (owns(current)) message.value = response.message || '扫描已受理，请查看自动删除记录。'; });
}
async function stop() {
  await action('stop', async current => {
    const response = await postApi('auto_delete/stop');
    if (!owns(current)) return
    revision.value = response.revision;
    if (!dirty.value) {
      settings.value = copy(response.settings);
      saved.value = JSON.stringify(settings.value);
      emit('saved', { ...Object.fromEntries(Object.entries(settings.value).map(([key, value]) => ['auto_delete_' + key, copy(value)])), auto_delete_config_revision: response.revision });
    }
    message.value = '自动删除已停止，原有暂停保护继续保留。';
  });
}
async function beginConfirm(rule) {
  if (dirty.value) { error.value = '请先保存规则，再确认当前生效配置。'; return }
  await action('confirm-load', async current => {
    const response = await getApi(`auto_delete/history?page=1&page_size=100&state=paused,review&rule_id=${encodeURIComponent(rule.id)}`);
    if (!owns(current)) return
    confirmRule.value = rule;
    confirmPage.value = 1;
    confirmTotal.value = response.total || 0;
    confirmJobs.value = (response.items || []).filter(item => ['paused', 'approved'].includes(item.stage) && !item.interfered && !item.files?.some(file => file.deleted));
    confirmEvidence.value = Object.fromEntries(confirmJobs.value.map(item => [item.id, item.evidence_fingerprint]));
    selectedJobs.value = [];
    acceptHistory.value = false;
  });
}
async function loadConfirmPage(value) {
  confirmPage.value = value;
  const ruleId = confirmRule.value?.id;
  if (!ruleId) return
  await action('confirm-load', async current => {
    const response = await getApi(`auto_delete/history?page=${value}&page_size=100&state=paused,review&rule_id=${encodeURIComponent(ruleId)}`);
    if (!owns(current) || confirmRule.value?.id !== ruleId || confirmPage.value !== value) return
    confirmTotal.value = response.total || 0;
    confirmJobs.value = (response.items || []).filter(item => ['paused', 'approved'].includes(item.stage) && !item.interfered && !item.files?.some(file => file.deleted));
    confirmEvidence.value = { ...confirmEvidence.value, ...Object.fromEntries(confirmJobs.value.map(item => [item.id, item.evidence_fingerprint])) };
  });
}
async function activate() {
  const body = { expected_revision: revision.value, rule_id: confirmRule.value.id, job_ids: [...selectedJobs.value],
    evidence_versions: Object.fromEntries(selectedJobs.value.map(id => [id, confirmEvidence.value[id]])),
    accept_history: acceptHistory.value };
  await action('activate', async current => {
    const response = await postApi('auto_delete/activate', body);
    if (owns(current)) { publishSettings(response); confirmRule.value = null; message.value = '规则正式启用。所选暂停任务等下一轮或手动运行处理。'; }
  });
}
async function release(record, restore) {
  await action('release', async current => {
    await postApi('auto_delete/release', { job_ids: [record.id], restore });
    if (owns(current)) message.value = restore ? '已按原运行状态处理恢复；原本暂停的任务保持暂停。' : '已解除本任务保护，任务继续保持原状态。';
  });
}
watch$2(() => [props.pluginId, props.api, props.mode], async () => {
  context++;
  status.value = {};
  downloaders.value = [];
  downloadersReady.value = false;
  settings.value = null;
  previewResult.value = null;
  error.value = '';
  busy.value = '';
  confirmRule.value = null;
  deletingRule.value = null;
  history.reset();
  filterState.value = '';
  filterRule.value = '';
  filterDownloader.value = '';
  await load({ all: true });
}, { immediate: true, flush: 'sync' });
watch$2(() => [filterState.value, filterRule.value, filterDownloader.value], () => {
  if (props.mode !== 'history') return
  history.reset();
  void loadHistory(1, true);
});
watch$2(() => props.active, active => { if (!active && !busy.value) { confirmRule.value = null; deletingRule.value = null; } });
watch$2(settings, () => {
  previewResult.value = null;
  if (error.value === sourcePathMessage && !missingSourcePaths.value) error.value = '';
}, { deep: true });
timer = setInterval(async () => {
  if (disposed || !props.active || busy.value || polling || history.state.loading || document.visibilityState !== 'visible') return
  polling = true;
  try { await load(); } finally { polling = false; }
}, 30000);
onBeforeUnmount$1(() => { disposed = true; context++; clearInterval(timer); });
function handleBack() {
  if (historyPanel.value?.handleBack?.() === true) return true
  if (!busy.value && deletingRule.value) { deletingRule.value = null; return true }
  if (!busy.value && confirmRule.value) { confirmRule.value = null; return true }
  return false
}
__expose({ refresh: () => load(), refreshing: computed(() => refreshing.value || history.state.loading), save, dirty, busy, error, missingSourcePaths, handleBack });

return (_ctx, _cache) => {
  const _component_VBtn = _resolveComponent("VBtn");
  const _component_VAlert = _resolveComponent("VAlert");
  const _component_VProgressLinear = _resolveComponent("VProgressLinear");
  const _component_VSelect = _resolveComponent("VSelect");
  const _component_VCard = _resolveComponent("VCard");
  const _component_VMenu = _resolveComponent("VMenu");
  const _component_VSwitch = _resolveComponent("VSwitch");
  const _component_VCol = _resolveComponent("VCol");
  const _component_VTextField = _resolveComponent("VTextField");
  const _component_VRow = _resolveComponent("VRow");
  const _component_VTextarea = _resolveComponent("VTextarea");
  const _component_VChip = _resolveComponent("VChip");
  const _component_VExpansionPanelTitle = _resolveComponent("VExpansionPanelTitle");
  const _component_VExpansionPanelText = _resolveComponent("VExpansionPanelText");
  const _component_VExpansionPanel = _resolveComponent("VExpansionPanel");
  const _component_VExpansionPanels = _resolveComponent("VExpansionPanels");
  const _component_VSpacer = _resolveComponent("VSpacer");
  const _component_VCardTitle = _resolveComponent("VCardTitle");
  const _component_VDivider = _resolveComponent("VDivider");
  const _component_VCheckbox = _resolveComponent("VCheckbox");
  const _component_VPagination = _resolveComponent("VPagination");
  const _component_VCardText = _resolveComponent("VCardText");
  const _component_VCardActions = _resolveComponent("VCardActions");
  const _component_VDialog = _resolveComponent("VDialog");

  return (_openBlock(), _createBlock(_resolveDynamicComponent(__props.mode === 'history' ? _sfc_main$5 : 'section'), _mergeProps({
    ref_key: "historyPanel",
    ref: historyPanel,
    class: "dm-auto-delete"
  }, __props.mode === 'history' ? { pagination: _unref(history).state, canView: __props.canManage, label: '自动删除记录', title: '自动删除', subtitle: `共 ${_unref(history).state.total} 条记录` } : {}, {
    onPage: _cache[22] || (_cache[22] = $event => (loadHistory($event, true))),
    onRetry: _unref(history).retry,
    onPageSize: _unref(history).changePageSize
  }), _createSlots({
    default: _withCtx(() => [
      (__props.mode !== 'history')
        ? (_openBlock(), _createElementBlock(_Fragment, { key: 0 }, [
            (__props.section === 'basic')
              ? (_openBlock(), _createElementBlock("div", _hoisted_5, [
                  _createElementVNode("div", _hoisted_6, [
                    _cache[28] || (_cache[28] = _createElementVNode("h3", { class: "dm-section-title" }, "基础设置", -1)),
                    (settings.value?.schedule_type === 'cron')
                      ? (_openBlock(), _createBlock(_component_VMenu, {
                          key: 0,
                          "close-on-content-click": false
                        }, {
                          activator: _withCtx(({ props: helpProps }) => [
                            _createVNode(_component_VBtn, _mergeProps(helpProps, {
                              variant: "text",
                              size: "small",
                              title: "Cron 五段说明",
                              "aria-label": "Cron 五段说明"
                            }), {
                              default: _withCtx(() => [...(_cache[26] || (_cache[26] = [
                                _createTextVNode("?", -1)
                              ]))]),
                              _: 1
                            }, 16)
                          ]),
                          default: _withCtx(() => [
                            _createVNode(_component_VCard, {
                              class: "dm-help-content pa-3",
                              "max-width": "360"
                            }, {
                              default: _withCtx(() => [...(_cache[27] || (_cache[27] = [
                                _createTextVNode("五段依次为分、时、日、月、周。按上海时间执行，周一为 0；例如 0 3 * * * 表示每天 03:00。", -1)
                              ]))]),
                              _: 1
                            })
                          ]),
                          _: 1
                        }))
                      : _createCommentVNode("", true)
                  ]),
                  _createElementVNode("div", _hoisted_7, [
                    _createVNode(_component_VBtn, {
                      disabled: !__props.canManage || !status.value.active || scanning.value || Boolean(busy.value) || dirty.value,
                      loading: busy.value === 'run',
                      size: "small",
                      color: "primary",
                      variant: "tonal",
                      "prepend-icon": "mdi-play-outline",
                      title: "按已保存配置扫描一轮，不改变定时安排",
                      onClick: run
                    }, {
                      default: _withCtx(() => [...(_cache[29] || (_cache[29] = [
                        _createTextVNode("运行一次", -1)
                      ]))]),
                      _: 1
                    }, 8, ["disabled", "loading"]),
                    (scanning.value)
                      ? (_openBlock(), _createBlock(_component_VBtn, {
                          key: 0,
                          disabled: !__props.canManage || !status.value.enabled || Boolean(busy.value),
                          loading: busy.value === 'stop',
                          size: "small",
                          color: "warning",
                          variant: "tonal",
                          "prepend-icon": "mdi-stop",
                          title: "停用自动删除并停止后续处置，保留现有暂停保护",
                          onClick: stop
                        }, {
                          default: _withCtx(() => [...(_cache[30] || (_cache[30] = [
                            _createTextVNode("停止运行", -1)
                          ]))]),
                          _: 1
                        }, 8, ["disabled", "loading"]))
                      : _createCommentVNode("", true)
                  ])
                ]))
              : _createCommentVNode("", true),
            (__props.section === 'basic' && runDisabledReason.value)
              ? (_openBlock(), _createElementBlock("p", _hoisted_8, _toDisplayString(runDisabledReason.value), 1))
              : _createCommentVNode("", true),
            (['running','accepted'].includes(status.value.state) || status.value.once_pending)
              ? (_openBlock(), _createBlock(_component_VAlert, {
                  key: 2,
                  type: "info",
                  density: "compact",
                  variant: "tonal",
                  class: "mb-3"
                }, {
                  default: _withCtx(() => [
                    _createTextVNode("扫描" + _toDisplayString(status.value.once_pending ? '等待执行' : '正在进行') + " · " + _toDisplayString(status.value.stage) + " · 任务 " + _toDisplayString(status.value.run_id), 1)
                  ]),
                  _: 1
                }))
              : _createCommentVNode("", true),
            (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(status.value.errors || [], (item) => {
              return (_openBlock(), _createBlock(_component_VAlert, {
                key: item,
                type: "warning",
                density: "compact",
                variant: "tonal",
                class: "mb-2"
              }, {
                default: _withCtx(() => [
                  _createTextVNode(_toDisplayString(item), 1)
                ]),
                _: 2
              }, 1024))
            }), 128)),
            (error.value || status.value.error)
              ? (_openBlock(), _createBlock(_component_VAlert, {
                  key: 3,
                  type: "error",
                  variant: "tonal",
                  density: "compact",
                  class: "mb-3"
                }, {
                  default: _withCtx(() => [
                    _createTextVNode(_toDisplayString(error.value || status.value.error), 1)
                  ]),
                  _: 1
                }))
              : _createCommentVNode("", true),
            (message.value)
              ? (_openBlock(), _createBlock(_component_VAlert, {
                  key: 4,
                  type: "info",
                  variant: "tonal",
                  density: "compact",
                  class: "mb-3"
                }, {
                  default: _withCtx(() => [
                    _createTextVNode(_toDisplayString(message.value), 1)
                  ]),
                  _: 1
                }))
              : _createCommentVNode("", true),
            (!settings.value && !error.value)
              ? (_openBlock(), _createBlock(_component_VProgressLinear, {
                  key: 5,
                  color: "primary",
                  indeterminate: "",
                  class: "mb-3"
                }))
              : _createCommentVNode("", true)
          ], 64))
        : _createCommentVNode("", true),
      (__props.mode === 'config' && settings.value)
        ? (_openBlock(), _createElementBlock(_Fragment, { key: 1 }, [
            (__props.section === 'basic')
              ? (_openBlock(), _createElementBlock("section", _hoisted_9, [
                  _createElementVNode("div", _hoisted_10, [
                    _createElementVNode("div", _hoisted_11, [
                      _createElementVNode("span", {
                        id: `${_unref(controlId)}-enabled`
                      }, "启用自动删除", 8, _hoisted_12),
                      _createVNode(_component_VSwitch, {
                        modelValue: settings.value.enabled,
                        "onUpdate:modelValue": _cache[4] || (_cache[4] = $event => ((settings.value.enabled) = $event)),
                        disabled: !__props.canManage,
                        "aria-labelledby": `${_unref(controlId)}-enabled`,
                        density: "compact",
                        "hide-details": "",
                        color: "success",
                        inset: ""
                      }, null, 8, ["modelValue", "disabled", "aria-labelledby"])
                    ]),
                    _createElementVNode("div", _hoisted_13, [
                      _createElementVNode("span", {
                        id: `${_unref(controlId)}-notify`
                      }, "发送结果通知", 8, _hoisted_14),
                      _createVNode(_component_VSwitch, {
                        modelValue: settings.value.notify,
                        "onUpdate:modelValue": _cache[5] || (_cache[5] = $event => ((settings.value.notify) = $event)),
                        disabled: !__props.canManage,
                        "aria-labelledby": `${_unref(controlId)}-notify`,
                        density: "compact",
                        "hide-details": "",
                        color: "success",
                        inset: ""
                      }, null, 8, ["modelValue", "disabled", "aria-labelledby"])
                    ])
                  ]),
                  _createVNode(_component_VRow, { class: "dm-form-grid" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VSelect, {
                            modelValue: settings.value.schedule_type,
                            "onUpdate:modelValue": _cache[6] || (_cache[6] = $event => ((settings.value.schedule_type) = $event)),
                            disabled: !__props.canManage,
                            label: "运行方式",
                            items: [{title:'固定间隔',value:'interval'},{title:'Cron 定时',value:'cron'}],
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["modelValue", "disabled"])
                        ]),
                        _: 1
                      }),
                      (settings.value.schedule_type === 'interval')
                        ? (_openBlock(), _createBlock(_component_VCol, {
                            key: 0,
                            cols: "12",
                            md: "6",
                            class: "dm-form-field"
                          }, {
                            default: _withCtx(() => [
                              _createVNode(_component_VTextField, {
                                modelValue: settings.value.interval_minutes,
                                "onUpdate:modelValue": _cache[7] || (_cache[7] = $event => ((settings.value.interval_minutes) = $event)),
                                modelModifiers: { number: true },
                                disabled: !__props.canManage,
                                label: "扫描间隔",
                                suffix: "分钟",
                                type: "number",
                                min: "1",
                                density: "compact",
                                variant: "outlined",
                                "hide-details": ""
                              }, null, 8, ["modelValue", "disabled"])
                            ]),
                            _: 1
                          }))
                        : (_openBlock(), _createBlock(_component_VCol, {
                            key: 1,
                            cols: "12",
                            md: "6",
                            class: "dm-form-field"
                          }, {
                            default: _withCtx(() => [
                              _createVNode(AutoDeleteCron, {
                                modelValue: settings.value.cron,
                                "onUpdate:modelValue": _cache[8] || (_cache[8] = $event => ((settings.value.cron) = $event)),
                                disabled: !__props.canManage
                              }, null, 8, ["modelValue", "disabled"])
                            ]),
                            _: 1
                          }))
                    ]),
                    _: 1
                  })
                ]))
              : _createCommentVNode("", true),
            (__props.section === 'advanced')
              ? (_openBlock(), _createElementBlock("section", _hoisted_15, [
                  _cache[33] || (_cache[33] = _createElementVNode("div", { class: "dm-form-section-heading" }, [
                    _createElementVNode("h3", { class: "dm-section-title" }, "执行限额与采样")
                  ], -1)),
                  _createVNode(_component_VRow, { class: "dm-form-grid" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            modelValue: settings.value.max_tasks,
                            "onUpdate:modelValue": _cache[9] || (_cache[9] = $event => ((settings.value.max_tasks) = $event)),
                            modelModifiers: { number: true },
                            disabled: !__props.canManage,
                            label: "单轮上限",
                            title: "每轮最多处置任务",
                            suffix: "个任务",
                            type: "number",
                            min: "1",
                            max: "1000",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["modelValue", "disabled"])
                        ]),
                        _: 1
                      }),
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            modelValue: settings.value.sample_minutes,
                            "onUpdate:modelValue": _cache[10] || (_cache[10] = $event => ((settings.value.sample_minutes) = $event)),
                            modelModifiers: { number: true },
                            disabled: !__props.canManage || settings.value.schedule_type === 'interval',
                            label: "采样间隔",
                            title: "有效采样间隔",
                            suffix: "分钟",
                            type: "number",
                            min: "1",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["modelValue", "disabled"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  }),
                  _cache[34] || (_cache[34] = _createElementVNode("div", { class: "dm-form-section-heading mt-4" }, [
                    _createElementVNode("h3", { class: "dm-section-title" }, "删除数据范围")
                  ], -1)),
                  _createVNode(_component_VAlert, {
                    type: "warning",
                    variant: "tonal",
                    density: "compact",
                    class: "mb-3"
                  }, {
                    default: _withCtx(() => [...(_cache[31] || (_cache[31] = [
                      _createTextVNode("只有选择「删除种子及下载数据」的规则会删除文件。允许目录、路径映射或规则关键条件变化后，需要重新调试确认。", -1)
                    ]))]),
                    _: 1
                  }),
                  _createVNode(_component_VRow, { class: "dm-form-grid" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextarea, {
                            "model-value": settings.value.source_paths.join('\n'),
                            "onUpdate:modelValue": _cache[11] || (_cache[11] = $event => (setPaths('source_paths', $event))),
                            disabled: !__props.canManage,
                            label: "允许删除的下载目录",
                            placeholder: "每行一个 MP 容器内绝对目录",
                            required: needsSourcePaths.value,
                            "error-messages": missingSourcePaths.value ? sourcePathMessage : '',
                            rows: "3",
                            "auto-grow": "",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": "auto"
                          }, null, 8, ["model-value", "disabled", "required", "error-messages"])
                        ]),
                        _: 1
                      }),
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextarea, {
                            "model-value": settings.value.exclude_paths.join('\n'),
                            "onUpdate:modelValue": _cache[12] || (_cache[12] = $event => (setPaths('exclude_paths', $event))),
                            disabled: !__props.canManage,
                            label: "保护目录",
                            placeholder: "每行一个目录",
                            rows: "3",
                            "auto-grow": "",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["model-value", "disabled"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  }),
                  _cache[35] || (_cache[35] = _createElementVNode("div", { class: "dm-form-section-heading mt-4" }, [
                    _createElementVNode("h3", { class: "dm-section-title" }, "调试证据与正式确认")
                  ], -1)),
                  (Object.keys(status.value.capabilities || {}).length)
                    ? (_openBlock(), _createElementBlock("div", _hoisted_16, [
                        (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(status.value.capabilities, (capability, name) => {
                          return (_openBlock(), _createElementBlock("div", { key: name }, _toDisplayString(name) + " · 做种时间 " + _toDisplayString(capability.seed_seconds === null ? '尚未确认' : capability.seed_seconds ? '可用' : '部分缺失') + " · 分类 " + _toDisplayString(capability.category === null ? '尚未确认' : capability.category ? '可用' : '不可用或部分缺失') + " · Tracker " + _toDisplayString(capability.trackers === null ? '尚未查询' : capability.trackers ? '可用' : '不可用或部分缺失'), 1))
                        }), 128))
                      ]))
                    : _createCommentVNode("", true),
                  (!settings.value.rules.length)
                    ? (_openBlock(), _createElementBlock("div", _hoisted_17, "暂无规则"))
                    : _createCommentVNode("", true),
                  _createElementVNode("div", _hoisted_18, [
                    (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(settings.value.rules, (rule) => {
                      return (_openBlock(), _createElementBlock("section", {
                        key: rule.id,
                        class: "dm-auto-confirm-row"
                      }, [
                        _createElementVNode("div", _hoisted_19, [
                          _createElementVNode("strong", null, _toDisplayString(rule.name), 1),
                          _createVNode(_component_VChip, {
                            size: "x-small",
                            variant: "tonal",
                            color: rule.mode === 'delete' ? 'warning' : 'info'
                          }, {
                            default: _withCtx(() => [
                              _createTextVNode(_toDisplayString(rule.enabled ? rule.mode === 'delete' ? '正式删种' : '暂停调试' : '停用'), 1)
                            ]),
                            _: 2
                          }, 1032, ["color"])
                        ]),
                        _createElementVNode("div", _hoisted_20, [
                          _createElementVNode("div", {
                            class: _normalizeClass({ 'dm-action-pair': rule.mode === 'delete' }),
                            role: "group",
                            "aria-label": "自动删除规则确认"
                          }, [
                            (rule.mode === 'delete')
                              ? (_openBlock(), _createBlock(_component_VBtn, {
                                  key: 0,
                                  disabled: !__props.canManage || Boolean(busy.value),
                                  color: "info",
                                  variant: "tonal",
                                  size: "small",
                                  title: "切回暂停调试，保存后生效",
                                  onClick: $event => (rule.mode = 'debug')
                                }, {
                                  default: _withCtx(() => [...(_cache[32] || (_cache[32] = [
                                    _createTextVNode("暂停调试", -1)
                                  ]))]),
                                  _: 1
                                }, 8, ["disabled", "onClick"]))
                              : _createCommentVNode("", true),
                            _createVNode(_component_VBtn, {
                              disabled: !__props.canManage || !rule.enabled || dirty.value || Boolean(busy.value),
                              color: "warning",
                              variant: "tonal",
                              size: "small",
                              title: rule.mode === 'delete' ? '核对并确认暂停任务清单' : '核对命中依据后确认正式启用',
                              onClick: $event => (beginConfirm(rule))
                            }, {
                              default: _withCtx(() => [
                                _createTextVNode(_toDisplayString(rule.mode === 'delete' ? '确认清单' : '正式启用'), 1)
                              ]),
                              _: 2
                            }, 1032, ["disabled", "title", "onClick"])
                          ], 2)
                        ])
                      ]))
                    }), 128))
                  ]),
                  _cache[36] || (_cache[36] = _createElementVNode("div", { class: "dm-form-section-heading mt-4" }, [
                    _createElementVNode("h3", { class: "dm-section-title" }, "记录保留")
                  ], -1)),
                  _createVNode(_component_VRow, { class: "dm-form-grid dm-form-grid--single-number" }, {
                    default: _withCtx(() => [
                      _createVNode(_component_VCol, {
                        cols: "12",
                        md: "6",
                        class: "dm-form-field"
                      }, {
                        default: _withCtx(() => [
                          _createVNode(_component_VTextField, {
                            modelValue: settings.value.history_days,
                            "onUpdate:modelValue": _cache[13] || (_cache[13] = $event => ((settings.value.history_days) = $event)),
                            modelModifiers: { number: true },
                            disabled: !__props.canManage,
                            label: "记录保留",
                            suffix: "天",
                            type: "number",
                            min: "1",
                            density: "compact",
                            variant: "outlined",
                            "hide-details": ""
                          }, null, 8, ["modelValue", "disabled"])
                        ]),
                        _: 1
                      })
                    ]),
                    _: 1
                  })
                ]))
              : _createCommentVNode("", true),
            (__props.section === 'filter')
              ? (_openBlock(), _createElementBlock("section", _hoisted_21, [
                  _createElementVNode("div", _hoisted_22, [
                    _cache[38] || (_cache[38] = _createElementVNode("h3", { class: "dm-section-title" }, "删种规则", -1)),
                    _createElementVNode("div", _hoisted_23, [
                      _createVNode(_component_VBtn, {
                        disabled: !__props.canManage,
                        size: "small",
                        color: "primary",
                        variant: "tonal",
                        "prepend-icon": "mdi-plus",
                        onClick: addRule
                      }, {
                        default: _withCtx(() => [...(_cache[37] || (_cache[37] = [
                          _createTextVNode("添加规则", -1)
                        ]))]),
                        _: 1
                      }, 8, ["disabled"])
                    ])
                  ]),
                  (!settings.value.rules.length)
                    ? (_openBlock(), _createElementBlock("div", _hoisted_24, "暂无规则"))
                    : _createCommentVNode("", true),
                  _createVNode(_component_VExpansionPanels, { multiple: "" }, {
                    default: _withCtx(() => [
                      (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(settings.value.rules, (rule, index) => {
                        return (_openBlock(), _createBlock(_component_VExpansionPanel, {
                          key: rule.id
                        }, {
                          default: _withCtx(() => [
                            _createVNode(_component_VExpansionPanelTitle, null, {
                              default: _withCtx(() => [
                                _createTextVNode(_toDisplayString(rule.name) + " ", 1),
                                _createVNode(_component_VChip, {
                                  size: "x-small",
                                  class: "ml-2",
                                  color: rule.mode === 'delete' ? 'warning' : 'info'
                                }, {
                                  default: _withCtx(() => [
                                    _createTextVNode(_toDisplayString(rule.enabled ? rule.mode === 'delete' ? '正式删种' : '暂停调试' : '停用'), 1)
                                  ]),
                                  _: 2
                                }, 1032, ["color"])
                              ]),
                              _: 2
                            }, 1024),
                            _createVNode(_component_VExpansionPanelText, null, {
                              default: _withCtx(() => [
                                _createElementVNode("div", _hoisted_25, [
                                  _createElementVNode("div", _hoisted_26, [
                                    _createElementVNode("span", {
                                      id: `${_unref(controlId)}-${rule.id}-enabled`
                                    }, "启用规则", 8, _hoisted_27),
                                    _createVNode(_component_VSwitch, {
                                      modelValue: rule.enabled,
                                      "onUpdate:modelValue": $event => ((rule.enabled) = $event),
                                      disabled: !__props.canManage,
                                      "aria-labelledby": `${_unref(controlId)}-${rule.id}-enabled`,
                                      density: "compact",
                                      "hide-details": "",
                                      color: "success",
                                      inset: ""
                                    }, null, 8, ["modelValue", "onUpdate:modelValue", "disabled", "aria-labelledby"])
                                  ]),
                                  _createElementVNode("div", _hoisted_28, [
                                    _createElementVNode("span", {
                                      id: `${_unref(controlId)}-${rule.id}-case`
                                    }, "忽略大小写", 8, _hoisted_29),
                                    _createVNode(_component_VSwitch, {
                                      modelValue: rule.ignore_case,
                                      "onUpdate:modelValue": $event => ((rule.ignore_case) = $event),
                                      disabled: !__props.canManage,
                                      "aria-labelledby": `${_unref(controlId)}-${rule.id}-case`,
                                      density: "compact",
                                      "hide-details": "",
                                      color: "success",
                                      inset: ""
                                    }, null, 8, ["modelValue", "onUpdate:modelValue", "disabled", "aria-labelledby"])
                                  ])
                                ]),
                                _createVNode(_component_VRow, { class: "dm-form-grid" }, {
                                  default: _withCtx(() => [
                                    _createVNode(_component_VCol, {
                                      cols: "12",
                                      md: "6",
                                      class: "dm-form-field"
                                    }, {
                                      default: _withCtx(() => [
                                        _createVNode(_component_VTextField, {
                                          modelValue: rule.name,
                                          "onUpdate:modelValue": $event => ((rule.name) = $event),
                                          disabled: !__props.canManage,
                                          label: "规则名称",
                                          density: "compact",
                                          variant: "outlined",
                                          "hide-details": ""
                                        }, null, 8, ["modelValue", "onUpdate:modelValue", "disabled"])
                                      ]),
                                      _: 2
                                    }, 1024),
                                    _createVNode(_component_VCol, {
                                      cols: "12",
                                      md: "6",
                                      class: "dm-form-field"
                                    }, {
                                      default: _withCtx(() => [
                                        _createVNode(_component_VSelect, {
                                          modelValue: rule.downloaders,
                                          "onUpdate:modelValue": $event => ((rule.downloaders) = $event),
                                          disabled: !__props.canManage || !downloadersReady.value,
                                          label: "作用下载器",
                                          placeholder: "可选一个或多个",
                                          items: downloaders.value,
                                          multiple: "",
                                          clearable: "",
                                          class: "dm-multiselect",
                                          density: "compact",
                                          variant: "outlined",
                                          "hide-details": ""
                                        }, {
                                          selection: _withCtx(({ item, index }) => [
                                            (index < 3)
                                              ? (_openBlock(), _createBlock(_sfc_main$3, {
                                                  key: 0,
                                                  item: item,
                                                  index: index,
                                                  total: rule.downloaders.length
                                                }, null, 8, ["item", "index", "total"]))
                                              : _createCommentVNode("", true)
                                          ]),
                                          _: 2
                                        }, 1032, ["modelValue", "onUpdate:modelValue", "disabled", "items"])
                                      ]),
                                      _: 2
                                    }, 1024)
                                  ]),
                                  _: 2
                                }, 1024),
                                _cache[43] || (_cache[43] = _createElementVNode("div", { class: "dm-section-title mt-4" }, "正则条件 · 排除优先", -1)),
                                _createVNode(_component_VRow, { class: "dm-form-grid" }, {
                                  default: _withCtx(() => [
                                    (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(regexFields.slice(0, -2), ([key, label]) => {
                                      return (_openBlock(), _createBlock(_component_VCol, {
                                        key: key,
                                        cols: "12",
                                        md: "6",
                                        class: "dm-form-field"
                                      }, {
                                        default: _withCtx(() => [
                                          _createVNode(_component_VTextField, {
                                            modelValue: rule.conditions[key],
                                            "onUpdate:modelValue": $event => ((rule.conditions[key]) = $event),
                                            disabled: !__props.canManage,
                                            label: label,
                                            density: "compact",
                                            variant: "outlined",
                                            "hide-details": ""
                                          }, null, 8, ["modelValue", "onUpdate:modelValue", "disabled", "label"])
                                        ]),
                                        _: 2
                                      }, 1024))
                                    }), 128))
                                  ]),
                                  _: 2
                                }, 1024),
                                (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(regexFields.slice(-2), ([key, label]) => {
                                  return (_openBlock(), _createBlock(_component_VRow, {
                                    key: key,
                                    class: "dm-form-grid dm-form-grid--one"
                                  }, {
                                    default: _withCtx(() => [
                                      _createVNode(_component_VCol, {
                                        cols: "12",
                                        class: "dm-form-field"
                                      }, {
                                        default: _withCtx(() => [
                                          _createVNode(_component_VTextField, {
                                            modelValue: rule.conditions[key],
                                            "onUpdate:modelValue": $event => ((rule.conditions[key]) = $event),
                                            disabled: !__props.canManage,
                                            label: label,
                                            density: "compact",
                                            variant: "outlined",
                                            "hide-details": ""
                                          }, null, 8, ["modelValue", "onUpdate:modelValue", "disabled", "label"])
                                        ]),
                                        _: 2
                                      }, 1024)
                                    ]),
                                    _: 2
                                  }, 1024))
                                }), 128)),
                                _cache[44] || (_cache[44] = _createElementVNode("div", { class: "dm-section-title mt-4" }, "数值条件", -1)),
                                _createVNode(_component_VRow, { class: "dm-form-grid" }, {
                                  default: _withCtx(() => [
                                    (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(numberFields.slice(0, -1), ([key, label, suffix]) => {
                                      return (_openBlock(), _createBlock(_component_VCol, {
                                        key: key,
                                        cols: "12",
                                        md: "6",
                                        class: "dm-form-field"
                                      }, {
                                        default: _withCtx(() => [
                                          _createVNode(_component_VTextField, {
                                            "model-value": rule.conditions[key],
                                            "onUpdate:modelValue": $event => (numberValue(rule, key, $event)),
                                            disabled: !__props.canManage,
                                            label: label,
                                            suffix: suffix,
                                            placeholder: "留空不限",
                                            type: "number",
                                            min: "0",
                                            step: "any",
                                            density: "compact",
                                            variant: "outlined",
                                            "hide-details": ""
                                          }, null, 8, ["model-value", "onUpdate:modelValue", "disabled", "label", "suffix"])
                                        ]),
                                        _: 2
                                      }, 1024))
                                    }), 128))
                                  ]),
                                  _: 2
                                }, 1024),
                                _createVNode(_component_VRow, { class: "dm-form-grid dm-form-grid--single-number" }, {
                                  default: _withCtx(() => [
                                    _createVNode(_component_VCol, {
                                      cols: "12",
                                      class: "dm-form-field"
                                    }, {
                                      default: _withCtx(() => [
                                        _createVNode(_component_VTextField, {
                                          "model-value": rule.conditions.upload_kib_max,
                                          "onUpdate:modelValue": $event => (numberValue(rule, 'upload_kib_max', $event)),
                                          disabled: !__props.canManage,
                                          label: "最大上传",
                                          suffix: "KiB/s",
                                          placeholder: "留空不限",
                                          type: "number",
                                          min: "0",
                                          step: "any",
                                          density: "compact",
                                          variant: "outlined",
                                          "hide-details": ""
                                        }, null, 8, ["model-value", "onUpdate:modelValue", "disabled"])
                                      ]),
                                      _: 2
                                    }, 1024)
                                  ]),
                                  _: 2
                                }, 1024),
                                _cache[45] || (_cache[45] = _createElementVNode("div", { class: "dm-section-title mt-4" }, "连续采样", -1)),
                                _createVNode(_component_VRow, { class: "dm-form-grid dm-form-grid--single-number" }, {
                                  default: _withCtx(() => [
                                    _createVNode(_component_VCol, {
                                      cols: "12",
                                      class: "dm-form-field"
                                    }, {
                                      default: _withCtx(() => [
                                        _createVNode(_component_VTextField, {
                                          modelValue: rule.consecutive,
                                          "onUpdate:modelValue": $event => ((rule.consecutive) = $event),
                                          modelModifiers: { number: true },
                                          disabled: !__props.canManage,
                                          label: "连续采样",
                                          title: "连续有效采样次数",
                                          suffix: "次",
                                          type: "number",
                                          min: "1",
                                          max: "20",
                                          density: "compact",
                                          variant: "outlined",
                                          "hide-details": ""
                                        }, null, 8, ["modelValue", "onUpdate:modelValue", "disabled"])
                                      ]),
                                      _: 2
                                    }, 1024)
                                  ]),
                                  _: 2
                                }, 1024),
                                _cache[46] || (_cache[46] = _createElementVNode("div", { class: "dm-section-title mt-4" }, "删除动作", -1)),
                                _createVNode(_component_VRow, { class: "dm-form-grid dm-form-grid--one" }, {
                                  default: _withCtx(() => [
                                    _createVNode(_component_VCol, {
                                      cols: "12",
                                      class: "dm-form-field"
                                    }, {
                                      default: _withCtx(() => [
                                        _createVNode(_component_VSelect, {
                                          modelValue: rule.action,
                                          "onUpdate:modelValue": $event => ((rule.action) = $event),
                                          disabled: !__props.canManage,
                                          label: "删除动作",
                                          title: "正式删除动作",
                                          items: [{title:'仅删种，保留数据',value:'torrent'},{title:'删除种子及下载数据',value:'data'}],
                                          density: "compact",
                                          variant: "outlined",
                                          "error-messages": rule.enabled && rule.action === 'data' && missingSourcePaths.value ? sourcePathMessage : '',
                                          "hide-details": "auto"
                                        }, null, 8, ["modelValue", "onUpdate:modelValue", "disabled", "error-messages"])
                                      ]),
                                      _: 2
                                    }, 1024)
                                  ]),
                                  _: 2
                                }, 1024),
                                _createElementVNode("div", _hoisted_30, [
                                  _createVNode(_component_VBtn, {
                                    disabled: !__props.canManage || Boolean(busy.value),
                                    loading: busy.value === 'preview',
                                    size: "small",
                                    color: "primary",
                                    variant: "tonal",
                                    "prepend-icon": "mdi-magnify",
                                    title: "只预览本条规则命中，不暂停或删除任务",
                                    onClick: $event => (preview(rule))
                                  }, {
                                    default: _withCtx(() => [...(_cache[39] || (_cache[39] = [
                                      _createTextVNode("预览命中", -1)
                                    ]))]),
                                    _: 1
                                  }, 8, ["disabled", "loading", "onClick"])
                                ]),
                                _createElementVNode("div", _hoisted_31, [
                                  _createVNode(_component_VBtn, {
                                    disabled: !__props.canManage,
                                    size: "small",
                                    variant: "text",
                                    onClick: $event => (duplicate(rule))
                                  }, {
                                    default: _withCtx(() => [...(_cache[40] || (_cache[40] = [
                                      _createTextVNode("复制规则", -1)
                                    ]))]),
                                    _: 1
                                  }, 8, ["disabled", "onClick"]),
                                  _createVNode(_component_VBtn, {
                                    disabled: !__props.canManage || index === 0,
                                    size: "small",
                                    variant: "text",
                                    onClick: $event => ([settings.value.rules[index - 1], settings.value.rules[index]] = [rule, settings.value.rules[index - 1]])
                                  }, {
                                    default: _withCtx(() => [...(_cache[41] || (_cache[41] = [
                                      _createTextVNode("上移规则", -1)
                                    ]))]),
                                    _: 1
                                  }, 8, ["disabled", "onClick"]),
                                  _createVNode(_component_VBtn, {
                                    disabled: !__props.canManage || Boolean(busy.value),
                                    size: "small",
                                    color: "error",
                                    variant: "text",
                                    onClick: $event => (deletingRule.value = rule)
                                  }, {
                                    default: _withCtx(() => [...(_cache[42] || (_cache[42] = [
                                      _createTextVNode("删除规则", -1)
                                    ]))]),
                                    _: 1
                                  }, 8, ["disabled", "onClick"])
                                ])
                              ]),
                              _: 2
                            }, 1024)
                          ]),
                          _: 2
                        }, 1024))
                      }), 128))
                    ]),
                    _: 1
                  })
                ]))
              : _createCommentVNode("", true),
            (dirty.value)
              ? (_openBlock(), _createElementBlock("p", _hoisted_32, "有未保存的修改"))
              : _createCommentVNode("", true),
            (__props.section === 'filter')
              ? (_openBlock(), _createElementBlock("section", _hoisted_33, [
                  (previewResult.value)
                    ? (_openBlock(), _createBlock(_component_VAlert, {
                        key: 0,
                        type: "info",
                        variant: "tonal",
                        density: "compact",
                        class: "mb-3"
                      }, {
                        default: _withCtx(() => [
                          _createTextVNode("预览 · 扫描 " + _toDisplayString(previewResult.value.summary?.scanned || 0) + "，匹配 " + _toDisplayString(previewResult.value.matches_total || 0) + "。" + _toDisplayString(previewResult.value.truncated ? '显示前 500 个候选。' : ''), 1)
                        ]),
                        _: 1
                      }))
                    : _createCommentVNode("", true),
                  (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(previewResult.value?.errors || [], (item) => {
                    return (_openBlock(), _createBlock(_component_VAlert, {
                      key: item,
                      type: "warning",
                      variant: "tonal",
                      density: "compact",
                      class: "mb-2"
                    }, {
                      default: _withCtx(() => [
                        _createTextVNode(_toDisplayString(item), 1)
                      ]),
                      _: 2
                    }, 1024))
                  }), 128)),
                  (_openBlock(true), _createElementBlock(_Fragment, null, _renderList((previewResult.value?.matches || []).filter(row => row.rules.some(rule => rule.status !== 'no_match')), (item) => {
                    return (_openBlock(), _createElementBlock("div", {
                      key: item.snapshot.downloader + item.snapshot.hash,
                      class: "dm-auto-preview mb-2"
                    }, [
                      _createElementVNode("strong", null, _toDisplayString(item.snapshot.downloader) + " · " + _toDisplayString(item.snapshot.name), 1),
                      _createElementVNode("div", _hoisted_34, _toDisplayString(item.snapshot.save_path) + " · 添加 " + _toDisplayString(_unref(timeText)(item.snapshot.added_at)), 1),
                      (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(item.rules.filter(rule => rule.status !== 'no_match'), (rule) => {
                        return (_openBlock(), _createElementBlock("div", {
                          key: rule.rule_id,
                          class: "text-caption mt-1"
                        }, _toDisplayString(rule.rule_name) + " · " + _toDisplayString(rule.status === 'match' ? '条件匹配' : '无法判断') + " · 有效采样 " + _toDisplayString(item.samples[rule.rule_id] || 0) + "/" + _toDisplayString(item.required_samples[rule.rule_id] || 1) + "：" + _toDisplayString(rule.reasons.join('；')), 1))
                      }), 128)),
                      (item.protected)
                        ? (_openBlock(), _createElementBlock("div", _hoisted_35, "任务已有保护，正式规则不会越过它。"))
                        : _createCommentVNode("", true),
                      (item.limit_interference?.length)
                        ? (_openBlock(), _createElementBlock("div", _hoisted_36, "受本插件上传限速影响，低速规则跳过自动处置。"))
                        : _createCommentVNode("", true)
                    ]))
                  }), 128))
                ]))
              : _createCommentVNode("", true)
          ], 64))
        : _createCommentVNode("", true),
      (__props.mode === 'history')
        ? (_openBlock(), _createElementBlock("section", _hoisted_37, [
            (_unref(history).state.data && !records.value.length)
              ? (_openBlock(), _createElementBlock("div", _hoisted_38, "暂无自动删除记录"))
              : (_openBlock(), _createElementBlock("div", _hoisted_39, [
                  (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(records.value, (record) => {
                    return (_openBlock(), _createBlock(_sfc_main$6, {
                      key: props.pluginId + ':' + record.id,
                      time: _unref(timeText)(record.created_at),
                      name: record.name || record.torrent_hash,
                      subtitle: [record.rule_name, record.downloader, record.error].filter(Boolean).join(' · '),
                      status: stateText(record.state),
                      color: recordColor(record.state)
                    }, {
                      default: _withCtx(() => [
                        _createElementVNode("dl", _hoisted_40, [
                          _cache[48] || (_cache[48] = _createElementVNode("dt", null, "规则", -1)),
                          _createElementVNode("dd", null, _toDisplayString(record.rule_name || '—'), 1),
                          _cache[49] || (_cache[49] = _createElementVNode("dt", null, "下载器", -1)),
                          _createElementVNode("dd", null, _toDisplayString(record.downloader || '—'), 1),
                          _cache[50] || (_cache[50] = _createElementVNode("dt", null, "命中依据", -1)),
                          _createElementVNode("dd", null, [
                            (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(record.evidence || [], (reason) => {
                              return (_openBlock(), _createElementBlock("div", { key: reason }, _toDisplayString(reason), 1))
                            }), 128)),
                            (!record.evidence?.length)
                              ? (_openBlock(), _createElementBlock("span", _hoisted_41, "未记录"))
                              : _createCommentVNode("", true)
                          ]),
                          _cache[51] || (_cache[51] = _createElementVNode("dt", null, "采样时间", -1)),
                          _createElementVNode("dd", null, _toDisplayString(_unref(timeText)(record.created_at)), 1),
                          _cache[52] || (_cache[52] = _createElementVNode("dt", null, "种子 hash", -1)),
                          _createElementVNode("dd", null, _toDisplayString(record.torrent_hash || '—'), 1),
                          _cache[53] || (_cache[53] = _createElementVNode("dt", null, "保存路径", -1)),
                          _createElementVNode("dd", null, _toDisplayString(record.snapshot?.save_path || '—'), 1),
                          (record.error)
                            ? (_openBlock(), _createElementBlock(_Fragment, { key: 0 }, [
                                _cache[47] || (_cache[47] = _createElementVNode("dt", null, "原因", -1)),
                                _createElementVNode("dd", _hoisted_42, _toDisplayString(record.error), 1)
                              ], 64))
                            : _createCommentVNode("", true)
                        ]),
                        _createElementVNode("div", _hoisted_43, [
                          (_unref(protectedStates).has(record.state))
                            ? (_openBlock(), _createElementBlock("div", _hoisted_44, [
                                _createVNode(_component_VBtn, {
                                  disabled: !__props.canManage || Boolean(busy.value),
                                  size: "small",
                                  color: "warning",
                                  variant: "tonal",
                                  onClick: $event => (release(record, false))
                                }, {
                                  default: _withCtx(() => [...(_cache[54] || (_cache[54] = [
                                    _createTextVNode("解除保护", -1)
                                  ]))]),
                                  _: 1
                                }, 8, ["disabled", "onClick"]),
                                _createVNode(_component_VBtn, {
                                  disabled: !__props.canManage || Boolean(busy.value),
                                  size: "small",
                                  color: "primary",
                                  variant: "tonal",
                                  title: "解除保护并恢复暂停前状态",
                                  onClick: $event => (release(record, true))
                                }, {
                                  default: _withCtx(() => [...(_cache[55] || (_cache[55] = [
                                    _createTextVNode("恢复状态", -1)
                                  ]))]),
                                  _: 1
                                }, 8, ["disabled", "onClick"])
                              ]))
                            : _createCommentVNode("", true)
                        ])
                      ]),
                      _: 2
                    }, 1032, ["time", "name", "subtitle", "status", "color"]))
                  }), 128))
                ]))
          ]))
        : _createCommentVNode("", true),
      _createVNode(_component_VDialog, {
        "model-value": Boolean(confirmRule.value),
        "onUpdate:modelValue": _cache[18] || (_cache[18] = value => { if (!value && !busy.value) confirmRule.value = null; }),
        persistent: Boolean(busy.value),
        "max-width": "720",
        scrollable: ""
      }, {
        default: _withCtx(() => [
          _createVNode(_component_VCard, { class: "dm-ui" }, {
            default: _withCtx(() => [
              _createVNode(_component_VCardTitle, { class: "dm-dialog-title dm-dialog-heading" }, {
                default: _withCtx(() => [
                  _createTextVNode("确认正式启用 · " + _toDisplayString(confirmRule.value?.name), 1),
                  _createVNode(_component_VSpacer),
                  _createVNode(_component_VBtn, {
                    icon: "mdi-close",
                    variant: "text",
                    size: "small",
                    "aria-label": "关闭",
                    disabled: Boolean(busy.value),
                    onClick: _cache[14] || (_cache[14] = $event => (confirmRule.value = null))
                  }, null, 8, ["disabled"])
                ]),
                _: 1
              }),
              _createVNode(_component_VDivider),
              _createVNode(_component_VCardText, { class: "dm-dialog-body" }, {
                default: _withCtx(() => [
                  (error.value)
                    ? (_openBlock(), _createBlock(_component_VAlert, {
                        key: 0,
                        type: "error",
                        variant: "tonal",
                        density: "compact",
                        class: "mb-3"
                      }, {
                        default: _withCtx(() => [
                          _createTextVNode(_toDisplayString(error.value), 1)
                        ]),
                        _: 1
                      }))
                    : _createCommentVNode("", true),
                  _createElementVNode("p", null, "确认已保存规则后，未来命中任务会自动执行 " + _toDisplayString(confirmRule.value?.action === 'data' ? '删除种子及下载数据' : '仅删种、保留数据') + "。此按钮只保存确认，实际处置等下一个周期或手动运行。", 1),
                  _cache[57] || (_cache[57] = _createElementVNode("p", { class: "text-caption" }, "已有暂停任务可单独勾选。未选任务继续受保护；勾选表示接受暂停前的指标，不把当前零上传速度作为低速依据。", -1)),
                  (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(confirmJobs.value, (record) => {
                    return (_openBlock(), _createElementBlock("div", {
                      key: record.id
                    }, [
                      _createVNode(_component_VCheckbox, {
                        modelValue: selectedJobs.value,
                        "onUpdate:modelValue": _cache[15] || (_cache[15] = $event => ((selectedJobs).value = $event)),
                        value: record.id,
                        label: `${record.name} · ${_unref(timeText)(record.created_at)}`,
                        "hide-details": ""
                      }, null, 8, ["modelValue", "value", "label"]),
                      _createElementVNode("div", _hoisted_45, _toDisplayString(record.evidence.join('；')), 1)
                    ]))
                  }), 128)),
                  (confirmTotal.value > 100)
                    ? (_openBlock(), _createBlock(_component_VPagination, {
                        key: 1,
                        "model-value": confirmPage.value,
                        length: Math.ceil(confirmTotal.value / 100),
                        disabled: Boolean(busy.value),
                        density: "compact",
                        "onUpdate:modelValue": loadConfirmPage
                      }, null, 8, ["model-value", "length", "disabled"]))
                    : _createCommentVNode("", true),
                  (selectedJobs.value.length)
                    ? (_openBlock(), _createBlock(_component_VCheckbox, {
                        key: 2,
                        modelValue: acceptHistory.value,
                        "onUpdate:modelValue": _cache[16] || (_cache[16] = $event => ((acceptHistory).value = $event)),
                        label: "我已核对所选任务的暂停前采样证据，并接受这批历史命中依据"
                      }, null, 8, ["modelValue"]))
                    : _createCommentVNode("", true),
                  (!confirmJobs.value.length)
                    ? (_openBlock(), _createBlock(_component_VAlert, {
                        key: 3,
                        type: "info",
                        variant: "tonal",
                        density: "compact"
                      }, {
                        default: _withCtx(() => [...(_cache[56] || (_cache[56] = [
                          _createTextVNode("本页没有可选暂停任务；只启用后续规则。零命中不等于已有实际命中样本。", -1)
                        ]))]),
                        _: 1
                      }))
                    : _createCommentVNode("", true)
                ]),
                _: 1
              }),
              _createVNode(_component_VDivider),
              _createVNode(_component_VCardActions, { class: "dm-dialog-actions" }, {
                default: _withCtx(() => [
                  _createVNode(_component_VSpacer),
                  _createVNode(_component_VBtn, {
                    variant: "text",
                    disabled: Boolean(busy.value),
                    onClick: _cache[17] || (_cache[17] = $event => (confirmRule.value = null))
                  }, {
                    default: _withCtx(() => [...(_cache[58] || (_cache[58] = [
                      _createTextVNode("取消", -1)
                    ]))]),
                    _: 1
                  }, 8, ["disabled"]),
                  _createVNode(_component_VBtn, {
                    disabled: !__props.canManage || Boolean(busy.value) || (selectedJobs.value.length > 0 && !acceptHistory.value),
                    color: "warning",
                    variant: "flat",
                    onClick: activate
                  }, {
                    default: _withCtx(() => [...(_cache[59] || (_cache[59] = [
                      _createTextVNode("确认正式启用", -1)
                    ]))]),
                    _: 1
                  }, 8, ["disabled"])
                ]),
                _: 1
              })
            ]),
            _: 1
          })
        ]),
        _: 1
      }, 8, ["model-value", "persistent"]),
      _createVNode(_component_VDialog, {
        "model-value": Boolean(deletingRule.value),
        "onUpdate:modelValue": _cache[21] || (_cache[21] = $event => (!$event && (deletingRule.value = null))),
        "max-width": "560",
        scrollable: ""
      }, {
        default: _withCtx(() => [
          _createVNode(_component_VCard, { class: "dm-ui" }, {
            default: _withCtx(() => [
              _createVNode(_component_VCardTitle, { class: "dm-dialog-title dm-dialog-heading" }, {
                default: _withCtx(() => [
                  _cache[60] || (_cache[60] = _createTextVNode("确认删除规则", -1)),
                  _createVNode(_component_VSpacer),
                  _createVNode(_component_VBtn, {
                    icon: "mdi-close",
                    variant: "text",
                    size: "small",
                    "aria-label": "关闭",
                    onClick: _cache[19] || (_cache[19] = $event => (deletingRule.value = null))
                  })
                ]),
                _: 1
              }),
              _createVNode(_component_VDivider),
              _createVNode(_component_VCardText, { class: "dm-dialog-body" }, {
                default: _withCtx(() => [
                  _createTextVNode("将从草稿移除「" + _toDisplayString(deletingRule.value?.name) + "」，保存配置后生效；不会删除种子、下载数据或既有历史。保存前重新加载可撤销草稿修改，保存后需重新创建规则。", 1)
                ]),
                _: 1
              }),
              _createVNode(_component_VDivider),
              _createVNode(_component_VCardActions, { class: "dm-dialog-actions" }, {
                default: _withCtx(() => [
                  _createVNode(_component_VSpacer),
                  _createVNode(_component_VBtn, {
                    variant: "text",
                    onClick: _cache[20] || (_cache[20] = $event => (deletingRule.value = null))
                  }, {
                    default: _withCtx(() => [...(_cache[61] || (_cache[61] = [
                      _createTextVNode("取消", -1)
                    ]))]),
                    _: 1
                  }),
                  _createVNode(_component_VBtn, {
                    color: "error",
                    variant: "flat",
                    disabled: !__props.canManage || Boolean(busy.value),
                    onClick: removeRule
                  }, {
                    default: _withCtx(() => [...(_cache[62] || (_cache[62] = [
                      _createTextVNode("删除规则", -1)
                    ]))]),
                    _: 1
                  }, 8, ["disabled"])
                ]),
                _: 1
              })
            ]),
            _: 1
          })
        ]),
        _: 1
      }, 8, ["model-value"])
    ]),
    _: 2
  }, [
    (__props.mode === 'history')
      ? {
          name: "tools",
          fn: _withCtx(() => [
            (__props.showRefresh)
              ? (_openBlock(), _createBlock(_component_VBtn, {
                  key: 0,
                  size: "small",
                  variant: "text",
                  "prepend-icon": "mdi-refresh",
                  loading: refreshing.value,
                  onClick: _cache[0] || (_cache[0] = $event => (load()))
                }, {
                  default: _withCtx(() => [...(_cache[23] || (_cache[23] = [
                    _createTextVNode("刷新", -1)
                  ]))]),
                  _: 1
                }, 8, ["loading"]))
              : _createCommentVNode("", true),
            _createElementVNode("div", _hoisted_1, [
              _createVNode(_component_VBtn, {
                disabled: !__props.canManage || !status.value.active || scanning.value || Boolean(busy.value) || dirty.value,
                loading: busy.value === 'run',
                size: "small",
                color: "primary",
                variant: "tonal",
                "prepend-icon": "mdi-play-outline",
                title: "按已保存配置扫描一轮，不改变定时安排",
                onClick: run
              }, {
                default: _withCtx(() => [...(_cache[24] || (_cache[24] = [
                  _createTextVNode("运行一次", -1)
                ]))]),
                _: 1
              }, 8, ["disabled", "loading"]),
              _createVNode(_component_VBtn, {
                disabled: !__props.canManage || !status.value.enabled || Boolean(busy.value),
                loading: busy.value === 'stop',
                size: "small",
                color: "warning",
                variant: "tonal",
                "prepend-icon": "mdi-stop",
                title: "停用自动删除并停止后续处置，保留现有暂停保护",
                onClick: stop
              }, {
                default: _withCtx(() => [...(_cache[25] || (_cache[25] = [
                  _createTextVNode("停止运行", -1)
                ]))]),
                _: 1
              }, 8, ["disabled", "loading"])
            ])
          ]),
          key: "0"
        }
      : undefined,
    (__props.mode === 'history')
      ? {
          name: "summary",
          fn: _withCtx(() => [
            _createElementVNode("div", _hoisted_2, _toDisplayString(status.value.debug_rules || 0) + " 条调试 / " + _toDisplayString(status.value.delete_rules || 0) + " 条正式规则 · 最近扫描 " + _toDisplayString(_unref(timeText)(status.value.last_scan)) + " · 下次运行 " + _toDisplayString(_unref(timeText)(status.value.next_run)) + " · 保护 " + _toDisplayString(status.value.protected || 0) + " · 待复核 " + _toDisplayString(status.value.pending || 0), 1),
            (['running','accepted'].includes(status.value.state) || status.value.once_pending)
              ? (_openBlock(), _createBlock(_component_VAlert, {
                  key: 0,
                  type: "info",
                  density: "compact",
                  variant: "tonal",
                  class: "mb-3"
                }, {
                  default: _withCtx(() => [
                    _createTextVNode("扫描" + _toDisplayString(status.value.once_pending ? '等待执行' : '正在进行') + " · " + _toDisplayString(status.value.stage) + " · 任务 " + _toDisplayString(status.value.run_id), 1)
                  ]),
                  _: 1
                }))
              : _createCommentVNode("", true),
            (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(status.value.errors || [], (item) => {
              return (_openBlock(), _createBlock(_component_VAlert, {
                key: item,
                type: "warning",
                density: "compact",
                variant: "tonal",
                class: "mb-2"
              }, {
                default: _withCtx(() => [
                  _createTextVNode(_toDisplayString(item), 1)
                ]),
                _: 2
              }, 1024))
            }), 128)),
            (Object.keys(status.value.capabilities || {}).length)
              ? (_openBlock(), _createElementBlock("div", _hoisted_3, [
                  (_openBlock(true), _createElementBlock(_Fragment, null, _renderList(status.value.capabilities, (capability, name) => {
                    return (_openBlock(), _createElementBlock("div", { key: name }, _toDisplayString(name) + " · 做种时间 " + _toDisplayString(capability.seed_seconds === null ? '尚未确认' : capability.seed_seconds ? '可用' : '部分缺失') + " · 分类 " + _toDisplayString(capability.category === null ? '尚未确认' : capability.category ? '可用' : '不可用或部分缺失') + " · Tracker " + _toDisplayString(capability.trackers === null ? '尚未查询' : capability.trackers ? '可用' : '不可用或部分缺失'), 1))
                  }), 128))
                ]))
              : _createCommentVNode("", true),
            (error.value || status.value.error)
              ? (_openBlock(), _createBlock(_component_VAlert, {
                  key: 2,
                  type: "error",
                  variant: "tonal",
                  density: "compact",
                  class: "mb-3"
                }, {
                  default: _withCtx(() => [
                    _createTextVNode(_toDisplayString(error.value || status.value.error), 1)
                  ]),
                  _: 1
                }))
              : _createCommentVNode("", true),
            (message.value)
              ? (_openBlock(), _createBlock(_component_VAlert, {
                  key: 3,
                  type: "info",
                  variant: "tonal",
                  density: "compact",
                  class: "mb-3"
                }, {
                  default: _withCtx(() => [
                    _createTextVNode(_toDisplayString(message.value), 1)
                  ]),
                  _: 1
                }))
              : _createCommentVNode("", true),
            (!settings.value && !error.value)
              ? (_openBlock(), _createBlock(_component_VProgressLinear, {
                  key: 4,
                  color: "primary",
                  indeterminate: "",
                  height: "2",
                  class: "mb-3"
                }))
              : _createCommentVNode("", true),
            _createElementVNode("div", _hoisted_4, [
              _createVNode(_component_VSelect, {
                modelValue: filterState.value,
                "onUpdate:modelValue": _cache[1] || (_cache[1] = $event => ((filterState).value = $event)),
                items: stateItems,
                density: "compact",
                variant: "outlined",
                "hide-details": "",
                label: "结果",
                class: "dm-auto-filter"
              }, null, 8, ["modelValue"]),
              _createVNode(_component_VSelect, {
                modelValue: filterRule.value,
                "onUpdate:modelValue": _cache[2] || (_cache[2] = $event => ((filterRule).value = $event)),
                items: [{title:'全部规则',value:''}, ...(settings.value?.rules || []).map(rule => ({title:rule.name,value:rule.id}))],
                density: "compact",
                variant: "outlined",
                "hide-details": "",
                label: "规则",
                class: "dm-auto-filter"
              }, null, 8, ["modelValue", "items"]),
              _createVNode(_component_VSelect, {
                modelValue: filterDownloader.value,
                "onUpdate:modelValue": _cache[3] || (_cache[3] = $event => ((filterDownloader).value = $event)),
                items: [{title:'全部下载器',value:''}, ...downloaders.value],
                density: "compact",
                variant: "outlined",
                "hide-details": "",
                label: "下载器",
                class: "dm-auto-filter"
              }, null, 8, ["modelValue", "items"])
            ])
          ]),
          key: "1"
        }
      : undefined
  ]), 1040, ["onRetry", "onPageSize"]))
}
}

};
const AutoDeletePane = /*#__PURE__*/_export_sfc(_sfc_main, [['__scopeId',"data-v-e880dc19"]]);

const enabled = { label: '已启用', color: 'default' };
const attention = { label: '需关注', color: 'warning' };
const statuses = {
  draft: { label: '待保存', color: 'warning' },
  disabled: { label: '未启用', color: 'default' },
  ready: enabled,
  idle: enabled,
  running: enabled,
  stopping: { label: '停止中', color: 'warning' },
  blocked: { label: '配置未就绪', color: 'warning' },
  attention,
  error: { label: '状态异常', color: 'error' },
};

function moduleOverviewStatus(state, pending = 0) {
  const status = Object.hasOwn(statuses, state) ? statuses[state] : null;
  return status === enabled && pending > 0 ? attention : status
}

// Page and Config share this chunk. The host switch event can discard arguments.
let pendingSettings;

function requestModuleSettings(pluginId, module) {
  if (!['transfer', 'seed', 'tag'].includes(module)) return false
  pendingSettings = { pluginId, module, expiresAt: Date.now() + 10_000 };
  return true
}

function takeModuleSettingsRequest(pluginId) {
  if (pendingSettings?.pluginId !== pluginId) return null
  const { module, expiresAt } = pendingSettings;
  pendingSettings = undefined;
  return Date.now() <= expiresAt ? module : null
}

function requestTransferSettings(pluginId) {
  requestModuleSettings(pluginId, 'transfer');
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
  const active = ref$1(true);
  let revision = 0;
  let removeBack;
  const resolve = () => resolvePluginHost(props, injected);
  const clearBack = () => { removeBack?.(); removeBack = undefined; };
  const bindBack = () => {
    clearBack();
    const sdk = resolve().sdk;
    if (active.value && options.onBack && sdk?.supports('navigation.back') && sdk.navigation?.onBack) {
      removeBack = sdk.navigation.onBack(() => {
        if (!active.value) return false
        try {
          const result = options.onBack();
          if (result && typeof result.then === 'function') {
            return Promise.resolve(result).then(value => active.value && value === true, () => false)
          }
          return active.value && result === true
        } catch {
          return false
        }
      });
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
    name: 'DownloadCenterHostEntry',
    inheritAttrs: false,
    props: { ...Component.props, hostSdk: { type: Object, default: null } },
    emits: ['close', 'switch', 'save', 'layout'],
    setup(props, { attrs, emit }) {
      const child = ref(null);
      const host = usePluginHost(props, { onBack: () => child.value?.handleBack?.() ?? false });
      const identity = ref(0);
      const client = shallowRef(null);
      watch(() => [host.sdk, host.api, host.pluginId, host.active], () => {
        const owner = host.capture();
        identity.value += 1;
        // Reject a late result before business state or chained requests can use it.
        client.value = owner.api && new Proxy(owner.api, {
          get(target, key) {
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
        onClose: () => closeContainer ? host.close(() => emit('close')) : emit('close'),
        onSwitch: (...args) => emit('switch', ...args),
        onSave: (...args) => emit('save', ...args),
        onLayout: (...args) => emit('layout', ...args),
      }) : null
    },
  })
}

export { AutoDeletePane as A, SyncDeletePane as S, _sfc_main$3 as _, getManagementPermission as a, _export_sfc as b, createHostEntry as c, _sfc_main$5 as d, _sfc_main$6 as e, formatHistoryTime as f, getPluginApi as g, requestModuleSettings as h, isApiRequestCancellation as i, postPluginApi as j, moduleOverviewStatus as m, postPluginJsonApi as p, requestTransferSettings as r, takeModuleSettingsRequest as t, useHistoryPagination as u };
