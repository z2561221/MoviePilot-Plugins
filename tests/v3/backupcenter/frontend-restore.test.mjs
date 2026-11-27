import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import vm from 'node:vm'
import { usePluginHost } from '../../../plugins.v3/backupcenter/frontend/src/host.js'
import { isRequestCancellation } from '../../../plugins.v3/backupcenter/frontend/src/components/api.js'
function sdkWith(api, extra = {}) {
  return { apiVersion:1, hostVersion:'test', context:{pluginId:'SdkBackup'}, capabilities:['api'],
    supports:()=>false, api, ...extra }
}
test('SDK确认必须明确同意，取消、拒绝及实例变化都不能删除备份', async () => {
  for (const choice of [false, undefined, 'yes', 'reject', 'switch', true]) {
    const confirmation=deferred()
    let confirms=0
    const sdk=sdkWith({get:async()=>({})}, {supports:cap=>cap==='ui.confirm',
      ui:{confirm:()=>{confirms++;return confirmation.promise}}})
    const page=fixture(null,{hostSdk:sdk})
    try {
      const action=page.deleteBackup('lab')
      if(choice==='reject') confirmation.reject(Object.assign(new Error('denied'),{code:'PERMISSION_DENIED'}))
      else if(choice==='switch') {
        page.props.hostSdk=sdkWith({get:async()=>({})},{context:{pluginId:'Other'}})
        confirmation.resolve(true)
      } else confirmation.resolve(choice)
      await action
      assert.equal(confirms,1)
      assert.equal(page.posts.length,choice===true?1:0)
      if(choice===true) assert.equal(page.posts[0].pluginId,'SdkBackup')
    } finally {page.unmount()}
  }
})
test('有效SDK切换使原恢复预览失效，不能复用旧实例确认', async () => {
  const page=fixture(null,{hostSdk:sdkWith({get(){}})})
  try {
    const action=page.prepareRestore('backup-A')
    page.requests[0].resolve(preview('backup-A'))
    await action
    page.props.hostSdk=sdkWith({get(){}},{context:{pluginId:'Other'}})
    await page.restoreLogical()
    assert.equal(page.posts.length,0)
    assert.equal(page.restoreDialog.value,false)
  } finally {page.unmount()}
})

const frontend = new URL('../../../plugins.v3/backupcenter/frontend/', import.meta.url)
const vue = createRequire(new URL('package.json', frontend))('vue')
const source = readFileSync(new URL('src/components/Page.vue', frontend), 'utf8')
  .split('<script setup>')[1].split('</script>')[0].replace(/^import .*$/gm, '')

function deferred() {
  let resolve, reject
  const promise = new Promise((yes, no) => { resolve = yes; reject = no })
  return { promise, resolve, reject }
}

function preview(backupId) {
  return {
    online_restore_allowed: true,
    manifest: { backup_id: backupId, scope: { plugin_settings: true } },
  }
}

function fixture(postResult = null, overrides = {}) {
  const requests = [], posts = [], unmount = []
  const props = vue.shallowReactive({ api: {}, pluginId: 'BackupCenter', ...overrides })
  const scope = vue.effectScope()
  const context = vm.createContext({
    ...vue, console, usePluginHost, isRequestCancellation,
    defineProps: () => props, defineEmits: () => () => {},
    onMounted: () => {}, onBeforeUnmount: fn => unmount.push(fn),
    getPluginApi: (_api, _pluginId, path) => {
      if (!path.endsWith('/preview')) return Promise.resolve({})
      const pending = deferred()
      requests.push({ ...pending, path })
      return pending.promise
    },
    postPluginApi: async (_api, pluginId, path, payload) => {
      posts.push({ pluginId, path, payload })
      return postResult || { emergency_backup_id: 'lab-only' }
    },
  })
  const renderer = vue.createRenderer({
    createElement: () => ({}), createText: () => ({}), createComment: () => ({}),
    insert() {}, remove() {}, setText() {}, setElementText() {}, patchProp() {},
    parentNode: () => null, nextSibling: () => null,
  })
  const app = renderer.createApp({ setup() {
  scope.run(() => vm.runInContext(`${source}\nglobalThis.state = {
    prepareRestore, restoreLogical, preview, selectedBackupId, restoreDialog,
    restoreForm, actionLoading, feedback, restorePluginOptions, deleteBackup,
  }`, context))
    return () => null
  } })
  app.mount({})
  return {
    ...context.state, props, requests, posts,
    unmount() { app.unmount(); unmount.forEach(fn => fn()); scope.stop() },
  }
}

test('an earlier preview cannot open a confirmation for the pending selection', async () => {
  const page = fixture()
  const first = page.prepareRestore('backup-A')
  const second = page.prepareRestore('backup-B')
  page.requests[0].resolve(preview('backup-A'))
  await first
  assert.equal(page.preview.value, null)
  assert.equal(page.restoreDialog.value, false)
  assert.equal(page.actionLoading.value, 'preview:backup-B')
  await page.restoreLogical()
  assert.equal(page.posts.length, 0)
  page.requests[1].resolve(preview('backup-B'))
  await second
  assert.equal(page.preview.value.manifest.backup_id, 'backup-B')
  page.unmount()
})

test('late success or failure cannot replace a newer preview or its form', async () => {
  for (const fail of [false, true]) {
    const page = fixture()
    const first = page.prepareRestore('backup-A')
    const second = page.prepareRestore('backup-B')
    page.requests[1].resolve(preview('backup-B'))
    await second
    page.restoreForm.pluginIds = ['LabPlugin']
    page.restoreForm.selection.pluginSettings = true
    if (fail) page.requests[0].reject(new Error('old request failed'))
    else page.requests[0].resolve(preview('backup-A'))
    await first
    assert.equal(page.preview.value.manifest.backup_id, 'backup-B')
    assert.equal(page.restoreForm.selection.pluginSettings, true)
    assert.equal(page.feedback.show, false)
    await page.restoreLogical()
    assert.equal(page.posts[0].payload.backup_id, 'backup-B')
    page.unmount()
  }
})

test('changing the backup, plugin instance or API invalidates an accepted preview', async () => {
  for (const change of [
    page => { page.selectedBackupId.value = 'backup-B' },
    page => { page.props.pluginId = 'BackupCenterClone' },
    page => { page.props.api = {} },
  ]) {
    const page = fixture()
    const pending = page.prepareRestore('backup-A')
    page.requests[0].resolve(preview('backup-A'))
    await pending
    page.restoreForm.pluginIds = ['LabPlugin']
    page.restoreForm.selection.pluginSettings = true
    change(page)
    assert.equal(page.preview.value, null)
    assert.equal(page.restoreDialog.value, false)
    await page.restoreLogical()
    assert.equal(page.posts.length, 0)
    page.unmount()
  }
})

test('unmounted preview callbacks cannot reopen the restore dialog', async () => {
  const page = fixture()
  const pending = page.prepareRestore('backup-A')
  page.unmount()
  page.requests[0].resolve(preview('backup-A'))
  await pending
  assert.equal(page.preview.value, null)
  assert.equal(page.restoreDialog.value, false)
  await page.restoreLogical()
  assert.equal(page.posts.length, 0)
})

test('a mismatched manifest is rejected before confirmation', async () => {
  const page = fixture()
  const pending = page.prepareRestore('backup-A')
  page.requests[0].resolve(preview('backup-B'))
  await pending
  assert.equal(page.preview.value, null)
  assert.equal(page.restoreDialog.value, false)
  assert.equal(page.feedback.color, 'error')
  page.unmount()
})

test('an in-flight restore cannot submit twice or start another preview', async () => {
  const response = deferred()
  const page = fixture(response.promise)
  const pending = page.prepareRestore('backup-A')
  page.requests[0].resolve(preview('backup-A'))
  await pending
  page.restoreForm.pluginIds = ['LabPlugin']
  page.restoreForm.selection.pluginSettings = true
  const restoring = page.restoreLogical()
  await page.restoreLogical()
  await page.prepareRestore('backup-B')
  assert.equal(page.posts.length, 1)
  assert.equal(page.requests.length, 1)
  assert.equal(page.posts[0].payload.backup_id, 'backup-A')
  response.resolve({ emergency_backup_id: 'lab-only' })
  await restoring
  page.unmount()
})


test('legacy backup hides the backup family but keeps other restore targets', async () => {
  const page = fixture()
  const loading = page.prepareRestore('backup-old')
  page.requests[0].resolve({ ...preview('backup-old'), excluded_plugin_ids: ['BackupSibling'],
    manifest: { backup_id: 'backup-old', scope: { plugin_settings: true }, selected_plugin_ids: ['BackupSibling', 'Other'] } })
  await loading
  assert.deepEqual(Array.from(page.restorePluginOptions.value, item => item.value), ['Other'])
  page.unmount()
})
