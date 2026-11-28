import test from 'node:test'
import assert from 'node:assert/strict'
test('SDK和Web回包保留业务语义，取消保持可识别且不重发', async () => {
  for (const body of [{answer:1},{success:true,message:'',data:{answer:1}}]) {
    assert.deepEqual(await getPluginApi({get:async()=>body},'Clone','overview'),{answer:1})
  }
  await assert.rejects(getPluginApi({get:async()=>({success:false,message:'denied',data:null})},'Clone','overview'),/denied/)
  const reason={code:'HOST_DISPOSED'}
  await assert.rejects(postPluginApi({post:async()=>{throw reason}},'Clone','run'),error=>error===reason)
})
test('Blob原样导出，页面失效后的下载结果不能触发保存', async () => {
  const blob=new Blob(['zip bytes'],{type:'application/zip'})
  let clicks=0, created=0, revoked=0
  const doc=globalThis.document, create=URL.createObjectURL, revoke=URL.revokeObjectURL
  globalThis.document={createElement:()=>({click(){clicks++},remove(){}}),body:{appendChild(){}}}
  URL.createObjectURL=value=>{assert.equal(value,blob);created++;return 'blob:test'}
  URL.revokeObjectURL=()=>{revoked++}
  try {
    const api={get:async(_path,options)=>{assert.equal(options.responseType,'blob');return blob}}
    await downloadBackup(api,'Clone','id','archive')
    assert.equal(clicks,1);assert.equal(created,1)
    await new Promise(resolve => setTimeout(resolve, 1050))
    assert.equal(revoked,1)
    await downloadBackup(api,'Clone','id','archive',()=>false)
    assert.equal(clicks,1)
  } finally {globalThis.document=doc;URL.createObjectURL=create;URL.revokeObjectURL=revoke}
})
import {
  downloadBackup,
  getPluginApi,
  getPluginConfig,
  pluginApiPath,
  postPluginApi,
  savePluginConfig,
} from '../../../plugins.v3/backupcenter/frontend/src/components/api.js'

test('构造自定义备份中心实例路径', () => {
  assert.equal(pluginApiPath('BackupCenterClone', 'overview'), 'plugin/BackupCenterClone/overview')
  assert.equal(pluginApiPath('BackupCenterClone', ''), 'plugin/BackupCenterClone')
})

test('所有备份中心 API 使用注入的实例 ID', async () => {
  const calls = []
  const api = {
    get: async (path) => {
      calls.push(['get', path])
      return { success: true, message: '', data: { ok: true } }
    },
    post: async (path) => {
      calls.push(['post', path])
      return { success: true, message: '', data: { ok: true } }
    },
    put: async (path) => {
      calls.push(['put', path])
      return { success: true, message: '', data: { ok: true } }
    },
  }

  await getPluginApi(api, 'BackupCenterClone', 'overview')
  await getPluginConfig(api, 'BackupCenterClone')
  await postPluginApi(api, 'BackupCenterClone', 'run')
  await savePluginConfig(api, 'BackupCenterClone', {})

  assert.deepEqual(calls.map(([, path]) => path), [
    'plugin/BackupCenterClone/overview',
    'plugin/BackupCenterClone/config',
    'plugin/BackupCenterClone/run',
    'plugin/BackupCenterClone',
  ])
})
