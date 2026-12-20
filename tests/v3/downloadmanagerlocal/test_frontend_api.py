"""验证 Vue 联邦 API helper 处理 MoviePilot V3 最终 payload。"""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
API_MODULE = REPO_ROOT / "plugins.v3/downloadmanagerlocal/frontend/src/components/api.js"


def test_v33_frontend_shell_units_and_help_contract() -> None:
    config = (API_MODULE.parent / "Config.vue").read_text(encoding="utf-8")
    page = (API_MODULE.parent / "Page.vue").read_text(encoding="utf-8")
    form = (API_MODULE.parent / "form-layout.css").read_text(encoding="utf-8")
    for source in [config, page]:
        assert 'density="comfortable" height="64" class="dm-toolbar"' in source
        assert 'density="compact" nav' in source
        assert 'class="dm-progress-slot"' in source
    assert "currentSubs.value.length > 1" in config
    assert '<VDivider v-if="showSubtabs"' in config
    def pane(name):
        assert f"<{name} " in config
        return (API_MODULE.parent / f"{name}.vue").read_text(encoding="utf-8")

    upload = pane("UploadLimitPane")
    for source, label, suffix in [(upload, "新种宽限", "分钟"), (upload, "总上限", "KiB/s"),
                                  (pane("SpeedMonitorPane"), "时长倍数", "倍"), (config, "检查间隔", "秒")]:
        assert f'label="{label}" suffix="{suffix}"' in source
    assert "grid-template-columns: minmax(0, 1fr) auto" in form
    assert "border-inline-start: 3px" not in form
    for source, help_name in [(config, "辅种补查格式"), (config, "命名变量"), (pane("TagToolsPane"), "标签映射语法")]:
        assert f'aria-label="{help_name}"' in source
    assert 'aria-label="周期语法"' not in config


def test_page_ignores_stale_history_and_unmounted_errors() -> None:
    """执行实际页面脚本，验证乱序响应和销毁后错误不能回写。"""
    script = r'''
      import assert from 'node:assert/strict';
      import { readFileSync } from 'node:fs';
      const source = readFileSync('plugins.v3/downloadmanagerlocal/frontend/src/components/Page.vue', 'utf8')
        .match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*$/gm, '');
      const pending = [], cleanups = [];
      const props = { pluginId: 'test-instance', api: {} };
      const getApi = (api, id, path) => new Promise((resolve, reject) => pending.push({path, resolve, reject}));
      const build = new Function('ref', 'computed', 'watch', 'onMounted', 'onBeforeUnmount',
        'defineProps', 'defineEmits', 'getPluginApi', 'postPluginApi',
        source + '\nreturn {loadHistory, namingHistory, records, overview, overviewFeatureCards};');
      globalThis.document = { removeEventListener() {} };
      const state = build(value => ({value}), get => ({get value() { return get(); }}), () => {},
        () => {}, fn => cleanups.push(fn), () => props, () => () => {}, getApi, () => {});
      state.overview.value = {cards: {transfer: {today_success: 31, today_fallback: 7, success_total: 227}}};
      assert.equal(state.overviewFeatureCards.value[0].desc, '今日 31 · 兜底 7 · 累计 196');
      state.overview.value = {cards: {iyuu: {today_success: 9, today_fail: 3, success_total: 110, fail_total: 7}}};
      assert.equal(state.overviewFeatureCards.value[1].desc, '成功 9 · 失败 3 · 累计 101');
      state.overview.value = {cards: {iyuu: {today_success: 0, today_fail: 0, success_total: 110, fail_total: 7}}};
      assert.equal(state.overviewFeatureCards.value[1].desc, '成功 0 · 失败 0 · 累计 110');
      const first = state.loadHistory(), second = state.loadHistory();
      pending[1].resolve({items: [{hash: 'page1'}], total: 45}); await second;
      const next = state.loadHistory(2);
      pending[2].resolve({items: [{hash: 'page2'}], total: 45});
      await next;
      pending[0].resolve({items: [{hash: 'old-page1'}], total: 45}); await first;
      assert.equal(state.namingHistory.state.page, 2);
      assert.equal(state.records.value[0].hash, 'page2');
      const last = state.loadHistory();
      for (const cleanup of cleanups) cleanup();
      paginationScope.stop();
      pending[3].reject(new Error('late error')); await last;
      assert.equal(state.namingHistory.state.error, '');
      assert.equal(state.records.value[0].hash, 'page2');
    '''
    result = _run_node(script)
    assert result.returncode == 0, result.stdout + result.stderr


def test_detail_has_six_tabs_and_keeps_diagnostics_off_the_frontend() -> None:
    source = (API_MODULE.parent / "Page.vue").read_text(encoding="utf-8")
    tabs = source.split("const tabs = [", 1)[1].split("]", 1)[0]
    assert tabs.count("{ key:") == 6
    assert "diagnostics" not in source
    assert 'props.show_switch && canManage' in source
    assert ':loading="activeLoading"' in source


def test_overview_uses_one_request_and_rejects_stale_instance_response() -> None:
    """总览单请求复用限速状态，切实例与销毁后仍拒绝旧响应。"""
    script = r'''
      import assert from 'node:assert/strict';
      import {readFileSync} from 'node:fs';
      const source=readFileSync('plugins.v3/downloadmanagerlocal/frontend/src/components/Page.vue','utf8')
        .match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*$/gm,'');
      const pending=[],watchers=[],cleanups=[];
      const props={pluginId:'A',api:{}};
      const request=(api,id,path,options)=>new Promise(resolve=>pending.push({id,path,options,resolve}));
      const build=new Function('ref','computed','watch','onMounted','onBeforeUnmount','defineProps','defineEmits','getPluginApi','postPluginApi',
        source+'\nreturn {loadOverview,overview};');
      globalThis.document={removeEventListener(){}};
      const state=build(value=>({value}),get=>({get value(){return get()}}),(_source,cb)=>watchers.push(cb),
        ()=>{},fn=>cleanups.push(fn),()=>props,()=>()=>{},request,()=>{});
      const first=state.loadOverview();
      assert.equal(pending.length,1);
      assert.equal(pending[0].path,'overview');
      assert.equal(pending[0].options.feedback,'silent');
      pending[0].resolve({code:0,upload_limit:{cycle:9,managed_torrents:100}});await first;
      assert.equal(state.overview.value.upload_limit.cycle,9);
      const stale=state.loadOverview();props.pluginId='B';watchers[0]();
      pending[1].resolve({code:0,upload_limit:{cycle:10}});await stale;
      assert.equal(state.overview.value.upload_limit.cycle,9);
      const last=state.loadOverview();cleanups.forEach(fn=>fn());
      pending[2].resolve({code:0,upload_limit:{cycle:11}});await last;
      assert.equal(state.overview.value.upload_limit.cycle,9);
      assert.equal(pending.length,3);
    '''
    result = _run_node(script)
    assert result.returncode == 0, result.stdout + result.stderr


def _run_node(script: str) -> subprocess.CompletedProcess[str]:
    """用 Node ESM 执行一段 API helper 合同断言。"""
    script = (
        f"import {{isApiRequestCancellation as requestCancelled}} from {API_MODULE.as_uri()!r};\n"
        f"import {{HISTORY_PAGE_SIZE, useHistoryPagination}} from {(API_MODULE.parent / 'historyPagination.js').as_uri()!r};\n"
        f"import {{moduleOverviewStatus}} from {(API_MODULE.parent / 'overviewStatus.js').as_uri()!r};\n"
        f"import {{formatHistoryTime}} from {(API_MODULE.parent / 'historyTime.js').as_uri()!r};\n"
        f"import {{effectScope}} from {(API_MODULE.parents[2] / 'node_modules/vue/dist/vue.runtime.esm-bundler.js').as_uri()!r};\n"
        "const paginationScope = effectScope();\n"
        "globalThis.HISTORY_PAGE_SIZE = HISTORY_PAGE_SIZE;\n"
        "globalThis.useHistoryPagination = () => paginationScope.run(useHistoryPagination);\n"
        "globalThis.isApiRequestCancellation = requestCancelled;\n"
        "globalThis.moduleOverviewStatus = moduleOverviewStatus;\n"
        "globalThis.formatHistoryTime = formatHistoryTime;\n"
        "globalThis.defineExpose = exposed => {\n"
        "  if (typeof exposed.handleBack !== 'function') throw new Error('missing handleBack');\n"
        "};\n"
        "globalThis.getManagementPermission = async () => ({can_manage:true});\n"
        "globalThis.useId = () => 'contract-instance';\n" + script
    )
    return subprocess.run(
        ["node", "--input-type=module", "--eval", script],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def test_frontend_api_strict_envelope_bare_payload_and_network_reject() -> None:
    """严格解包标准 envelope，裸查询和网络失败保持各自合同。"""
    module_url = API_MODULE.as_uri()
    script = f"""
      import assert from 'node:assert/strict'
      import {{ getPluginApi, isApiRequestCancellation }} from {module_url!r}

      const successApi = {{
        get: async path => {{ assert.equal(path, 'plugin/CloneDownloadManager/overview'); return ({{ success: true, message: '', data: {{ code: 0, value: 7 }} }}) }}
      }}
      assert.deepEqual(await getPluginApi(successApi, 'CloneDownloadManager', 'overview'), {{ code: 0, value: 7 }})

      const bareApi = {{
        get: async path => {{ assert.equal(path, 'plugin/CloneDownloadManager/overview'); return ({{ code: 0, cards: {{ transfer: {{ active: false }} }} }}) }}
      }}
      assert.deepEqual(
        await getPluginApi(bareApi, 'CloneDownloadManager', 'overview'),
        {{ code: 0, cards: {{ transfer: {{ active: false }} }} }}
      )

      const customApi = {{
        get: async () => ({{ success: true, message: '', data: {{ code: 0 }}, trace: 'keep' }})
      }}
      assert.deepEqual(
        await getPluginApi(customApi, 'CloneDownloadManager', 'overview'),
        {{ success: true, message: '', data: {{ code: 0 }}, trace: 'keep' }}
      )

      const failureApi = {{
        get: async () => ({{ success: false, message: '业务失败', data: {{ code: 1 }} }})
      }}
      await assert.rejects(() => getPluginApi(failureApi, 'CloneDownloadManager', 'overview'), error => {{
        assert.equal(error.message, '业务失败');assert.equal(error.payload.data.code, 1);return true;
      }})
      for (const reason of [{{__CANCEL__:true}},{{code:'ERR_CANCELED'}},{{name:'AbortError'}},{{name:'CanceledError'}}]) {{
        assert.equal(isApiRequestCancellation(reason),true)
      }}
      assert.equal(isApiRequestCancellation(new Error('network')),false)

      const networkApi = {{ get: async () => {{ throw new Error('network down') }} }}
      await assert.rejects(() => getPluginApi(networkApi, 'CloneDownloadManager', 'overview'), /network down/)
    """

    result = _run_node(script)

    assert result.returncode == 0, result.stdout + result.stderr


def test_page_actions_do_not_write_back_after_instance_change_or_cancellation() -> None:
    """操作在途切实例或被取消时不显示旧结果，也不补发新实例查询。"""
    script = r'''
      import assert from 'node:assert/strict';
      import {readFileSync} from 'node:fs';
      const source=readFileSync('plugins.v3/downloadmanagerlocal/frontend/src/components/Page.vue','utf8')
        .match(/<script setup>([\s\S]*?)<\/script>/)[1].replace(/^import .*$/gm,'');
      for(const action of ['doRecovery','doDelete','doRetryRenames','doRetryRename','restoreArchive','deleteArchive']) {
        for(const cancelled of [false,true]) {
          const pending=[],watchers=[],cleanups=[];
          const props={pluginId:'A',api:{}};
          const request=(...args)=>new Promise((resolve,reject)=>pending.push({args,resolve,reject}));
          const build=new Function('ref','computed','watch','onMounted','onBeforeUnmount','defineProps','defineEmits','getPluginApi','postPluginApi',
            source+'\nreturn {doRecovery,doDelete,doRetryRenames,doRetryRename,restoreArchive,deleteArchive,actionMsg,activeTab,loadPermissions};');
          const state=build(value=>({value}),get=>({get value(){return get()}}),(source,cb)=>watchers.push(cb),
            ()=>{},fn=>cleanups.push(fn),()=>props,()=>()=>{},request,request);
          await state.loadPermissions();
          const work=state[action]('hash');
          if(cancelled)pending[0].reject({code:'ERR_CANCELED',message:'cancelled'});
          else {props.pluginId='B';watchers[0]();pending[0].resolve({code:0,msg:'old result'});}
          await new Promise(resolve=>setImmediate(resolve));
          for(const item of pending.slice(1))item.resolve({items:[],total:0});
          await work;
          assert.equal(state.actionMsg.value,'',action);
          assert.equal(pending.length,1,action+' must not refresh a different instance');
        }
      }
    '''
    result = _run_node(script)
    assert result.returncode == 0, result.stdout + result.stderr


def _run_upload_pane(script):
    """通过配置页实际装载的面板与请求归属组合函数验证异步写入边界。"""
    bootstrap = r'''
      import assert from 'node:assert/strict';
      import {readFileSync} from 'node:fs';
      import {createRequire} from 'node:module';
      import {resolve} from 'node:path';
      const root = resolve('plugins.v3/downloadmanagerlocal/frontend');
      const vue = createRequire(resolve(root, 'package.json'))('vue');
      const read = name => readFileSync(resolve(root, 'src/components', name), 'utf8');
      assert.match(read('Config.vue'), /<UploadLimitPane[^>]*:draft-revision="paneRevision"/s);
      const stripImports = text => text.replace(/^import .*$/gm, '');
      const source = stripImports(read('UploadLimitPane.vue').match(/<script setup>([\s\S]*?)<\/script>/)[1]);
      const scopeSource = stripImports(read('useConfigPane.js')).replace('export function', 'function');
      const tick = () => new Promise(resolve => setImmediate(resolve));
      globalThis.document = {visibilityState:'hidden',removeEventListener(){}};
      function mountUpload(id, form) {
        const props = vue.reactive({form,pluginId:id,api:{},draftRevision:0,canManage:true,
          activeMain:'upload',activeSub:'upload_basic',downloaderItems:[],overview:{},refreshOverview:async()=>{}});
        const scope = vue.effectScope(), pending = [], cleanups = [];
        const request = (api,id,path,body) => new Promise((resolve,reject)=>pending.push({id,path,body,resolve,reject}));
        const useConfigPane = new Function('onScopeDispose','getPluginApi','postPluginJsonApi',scopeSource+';return useConfigPane')(
          vue.onScopeDispose, request, request);
        const bindings = {ref:vue.ref,computed:vue.computed,watch:vue.watch,toRefs:vue.toRefs,useConfigPane,
          useId:()=>id,defineProps:()=>props,defineEmits:()=>()=>{},defineExpose:()=>{},
          onMounted:()=>{},onBeforeUnmount:fn=>cleanups.push(fn),isApiRequestCancellation:requestCancelled,postPluginJsonApi:request};
        const state = scope.run(()=>new Function(...Object.keys(bindings),source+
          ';return {queueUploadSiteRulesSave,reallocateUploadLimits,scanUploadSites,clearUploadSiteRules,uploadClearDialog,uploadMessage,uploadMessageStatus,uploadSiteScanErrors}')(...Object.values(bindings)));
        return {props,state,pending,close(){cleanups.forEach(fn=>fn());scope.stop()}};
      }
    '''
    return _run_node(bootstrap + script)


def test_config_waiting_actions_never_write_to_a_new_instance() -> None:
    """切换实例或替换配置后，等待策略保存的扫描和分配不能在新实例发起。"""
    script = r'''
      for (const action of ['reallocateUploadLimits','scanUploadSites','clearUploadSiteRules']) {
        const {props,state,pending,close}=mountUpload('A',{upload_limit_downloaders:['QB'],upload_limit_site_rules:{keep:{limit_kib:1}}});
        const saved=state.queueUploadSiteRulesSave({site:{limit_kib:2}});
        await tick();
        state.uploadClearDialog.value=true;
        const work=state[action]();
        props.pluginId='B';
        const replacement={upload_limit_downloaders:['TR'],upload_limit_site_rules:{new:{limit_kib:9}}};
        props.form=replacement;props.draftRevision++;
        pending[0].resolve({code:0,rules:{site:{limit_kib:2}}});
        await saved;await new Promise(resolve=>setImmediate(resolve));
        for(const pendingRequest of pending.slice(1))pendingRequest.resolve({code:0,rules:{}});
        await work;
        assert.equal(pending.length,1,action+' must not send a late write');
        assert.equal(props.form.upload_limit_site_rules.new.limit_kib,9,action+' must preserve new draft');
        assert.equal(state.uploadMessage.value,'');
        close();
      }
    '''
    result = _run_upload_pane(script)
    assert result.returncode == 0, result.stdout + result.stderr


def test_upload_site_scan_keeps_structured_partial_errors() -> None:
    """站点扫描的部分失败按下载器保留并展示结构化错误。"""
    script = r'''
      const {state,pending,close}=mountUpload('scan-instance',{
        upload_limit_downloaders:['QB','TR'],upload_limit_site_rules:{}
      });
      const work=state.scanUploadSites();
      await tick();
      assert.equal(pending.length,1);
      assert.equal(pending[0].path,'upload_limit_site_tags');
      const errors=[{downloader:'TR',message:'下载器不可用'}];
      pending[0].resolve({code:2,msg:'部分下载器失败，已保留成功结果',items:[{name:'Example'}],rules:{Example:{limit_kib:0}},errors});
      await work;
      assert.deepEqual(state.uploadSiteScanErrors.value,errors);
      assert.equal(state.uploadMessageStatus.value,'warning');
      close();
    '''
    result = _run_upload_pane(script)
    assert result.returncode == 0, result.stdout + result.stderr


def test_tag_cleanup_partial_scan_uses_warning_state() -> None:
    """实际组件表达式把 code=2 的部分成功显示为警告。"""
    component = API_MODULE.parent / "TagToolsPane.vue"
    script = f"""
      import {{readFileSync}} from 'node:fs';
      import assert from 'node:assert/strict';
      const source=readFileSync({str(component)!r},'utf8');
      const scan=source.slice(source.indexOf('async function scanCleanupTags() {{'));
      const match=[...scan.matchAll(/cleanupStatus\\.value\\s*=\\s*([\\s\\S]*?)\\n\\s*cleanupMessage\\.value\\s*=/g)]
        .find(item=>item[1].includes('response?.code'));
      assert.ok(match,'cleanup status expression must remain in the component');
      const status=new Function('response','errorCount','return (' + match[1] + ')');
      assert.equal(status({{code:2}},1),'warning');
      assert.equal(status({{code:1}},0),'error');
      assert.equal(status({{code:0}},0),'success');
    """
    result = _run_node(script)
    assert result.returncode == 0, result.stdout + result.stderr


def test_frontend_api_forwards_silent_feedback_without_double_unwrap() -> None:
    """轮询可传 silent，helper 不得读取 response.data.data。"""
    module_url = API_MODULE.as_uri()
    script = f"""
      import assert from 'node:assert/strict'
      import {{ getPluginApi }} from {module_url!r}

      let received
      const api = {{
        get: async (_path, options) => {{
          received = options
          return {{ success: true, message: '', data: {{ nested: {{ data: 9 }} }} }}
        }}
      }}
      const result = await getPluginApi(api, 'CloneDownloadManager', 'overview', {{ feedback: 'silent' }})
      assert.deepEqual(received, {{ feedback: 'silent' }})
      assert.deepEqual(result, {{ nested: {{ data: 9 }} }})
    """

    result = _run_node(script)

    assert result.returncode == 0, result.stdout + result.stderr
    source = API_MODULE.read_text(encoding="utf-8")
    assert "response.data.data" not in source


def test_config_save_respects_draft_instance_and_unmount() -> None:
    """执行实际组件，旧成功、旧错误、排队请求不能影响新草稿或实例。"""
    script = r'''
      const rules = limit => ({Site:{limit_kib:limit}});
      const {props,state,pending,close} = mountUpload('first-instance',{upload_limit_site_rules:rules(100)});
      const first = state.queueUploadSiteRulesSave(rules(100));
      await tick();
      const queued = state.queueUploadSiteRulesSave(rules(200));
      props.form = {upload_limit_site_rules: rules(500)};props.draftRevision++;
      pending[0].resolve({code:0,rules:rules(100)});
      await Promise.all([first,queued]);
      assert.equal(props.form.upload_limit_site_rules.Site.limit_kib, 500);
      assert.equal(pending.length, 1);
      const current = state.queueUploadSiteRulesSave(rules(600));
      await tick();pending[1].resolve({code:0,rules:rules(600)});await current;
      assert.equal(props.form.upload_limit_site_rules.Site.limit_kib, 600);
      const oldInstance = state.queueUploadSiteRulesSave(rules(700));await tick();
      const staleQueued = state.queueUploadSiteRulesSave(rules(800));
      props.pluginId = 'second-instance';
      pending[2].reject(new Error('old instance failed'));
      await Promise.all([oldInstance,staleQueued]);
      assert.equal(pending.length, 3);
      assert.equal(state.uploadMessageStatus.value, 'success');
      const disposed = state.queueUploadSiteRulesSave(rules(900));await tick();
      close();
      pending[3].resolve({code:0,rules:rules(900)});await disposed;
      assert.equal(props.form.upload_limit_site_rules.Site.limit_kib, 600);
    '''
    result = _run_upload_pane(script)
    assert result.returncode == 0, result.stdout + result.stderr
