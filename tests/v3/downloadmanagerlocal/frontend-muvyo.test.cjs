/* Compile the production basic settings to check access and visibility without a browser. */
const { test } = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { createRequire } = require('node:module')

const root = path.resolve(__dirname, '../../../plugins.v3/downloadmanagerlocal/frontend')
const local = createRequire(path.join(root, 'package.json'))
const vue = local('vue')
const compiler = local('vue/compiler-sfc')
const read = name => fs.readFileSync(path.join(root, 'src/components', name + '.vue'), 'utf8')
const source = compiler.parse(read('SyncDeletePane')).descriptor.template.content
const basic = source.match(/<section [^>]*data-config-section="basic"[\s\S]*?<\/section>/)[0]
const render = vue.compile(basic)

async function view(enabled, canManage) {
  const form = { sync_delete_mv_enabled: enabled, sync_delete_mv_api_key: 'fixture', sync_delete_servers: [] }
  const app = vue.createSSRApp({
    render,
    setup: () => ({ section: 'basic', form, canManage, controlId: 'sync', servers: [] }),
  })
  for (const tag of ['VRow', 'VCol', 'VSwitch', 'VSelect', 'VTextField', 'MultiSelectSelection']) {
    app.component(tag, { setup: (_, { slots }) => () => vue.h('div', slots.default?.()) })
  }
  return local('vue/server-renderer').renderToString(app)
}

test('MV defaults are off and only the three approved fields are bound', () => {
  const config = read('Config')
  assert.match(config, /sync_delete_mv_enabled: false, sync_delete_mv_host: '', sync_delete_mv_api_key: ''/)
  const fields = [...basic.matchAll(/v-model="form\.(sync_delete_mv_\w+)"/g)].map(match => match[1])
  assert.deepEqual(fields, ['sync_delete_mv_enabled', 'sync_delete_mv_host', 'sync_delete_mv_api_key'])
})

test('only enabled admins see MV connection inputs and cloud delete has a single owner', async () => {
  const off = await view(false, true)
  assert.match(off, /启用 MV 联动/)
  assert.match(off, /删除网盘文件/)
  assert.doesNotMatch(off, /MV 地址|MV API Key|fixture/)
  assert.doesNotMatch(await view(true, false), /MV 地址|MV API Key|fixture/)
  const active = await view(true, true)
  assert.match(active, /启用 MV 联动[\s\S]+dm-form-grid--three[\s\S]+MV 地址[\s\S]+MV API Key/)
  assert.match(active, /type="password"/)
  assert.doesNotMatch(active, /删除网盘文件/)
})
