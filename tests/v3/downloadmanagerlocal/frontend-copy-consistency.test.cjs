const { test } = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { createRequire } = require('node:module')

const frontend = path.resolve(__dirname, '../../../plugins.v3/downloadmanagerlocal/frontend')
const requireFrontend = createRequire(path.join(frontend, 'package.json'))
const compiler = requireFrontend('vue/compiler-sfc')
const templateCompiler = requireFrontend('@vue/compiler-dom')
const componentRoot = path.join(frontend, 'src/components')
const sourceOf = name => fs.readFileSync(path.join(componentRoot, name), 'utf8')

test('IYUU post-seed defaults and field hint retain the processed media protection tag', () => {
  assert.match(sourceOf('Config.vue'), /iyuu_labelsafterseed:\s*'已整理,🌱铺种'/)
  assert.match(sourceOf('Config.vue'), /v-model="form\.iyuu_labelsafterseed"[^>]*placeholder="已整理,🌱铺种"/)
  const entry = fs.readFileSync(path.join(frontend, '../__init__.py'), 'utf8')
  assert.match(entry, /_iyuu_labelsafterseed:\s*str\s*=\s*"已整理,🌱铺种"/)
  const defaults = fs.readFileSync(path.join(frontend, '../utils/config.py'), 'utf8')
  assert.match(defaults, /"iyuu_labelsafterseed":\s*"已整理,🌱铺种"/)
})

function attributes(node) {
  return Object.fromEntries(node.props.filter(property => property.type === 6)
    .map(property => [property.name, property.value?.content ?? true]))
}

function elements(name) {
  const descriptor = compiler.parse(sourceOf(name)).descriptor
  const tree = templateCompiler.parse(descriptor.template.content)
  const result = []
  function visit(node, parent) {
    if (node.type === 1) result.push({ node, parent, attributes: attributes(node) })
    for (const child of node.children || []) visit(child, node)
  }
  visit(tree)
  return result
}

test('paired operation copy no longer embeds instructions in long or mismatched button labels', () => {
  const automatic = sourceOf('AutoDeletePane.vue')
  assert.doesNotMatch(automatic, /立即运行一次|一键停止|切回暂停调试 · 保存后生效|确认并正式启用|恢复原状态/)
  assert.equal((automatic.match(/>运行一次<\/VBtn>/g) || []).length, 2)
  assert.equal((automatic.match(/>停止运行<\/VBtn>/g) || []).length, 2)
  for (const label of ['暂停调试', '确认清单', '正式启用', '复制规则', '上移规则', '删除规则', '解除保护', '恢复状态']) {
    assert.equal(Array.from(label).length, 4)
    assert(automatic.includes(label))
  }
  assert(!automatic.includes('>查看依据</VBtn>'))
  assert(automatic.includes('<dt>命中依据</dt>'))
  assert(automatic.includes('保存后生效'))
  assert.match(sourceOf('Config.vue'), /'隐藏凭据' : '编辑凭据'/)
  assert.doesNotMatch(sourceOf('Config.vue'), /编辑接口与凭据|扫描待补标签|应用全部可用建议<\/VBtn>/)
  assert.doesNotMatch(sourceOf('SyncDeletePane.vue'), />核验后重试<\/VBtn>|>忽略<\/VBtn>|移除此映射/)
})

test('record actions name their objects and distinguish original-name recovery from archive recovery', () => {
  const page = sourceOf('Page.vue')
  assert.equal((page.match(/>命名补刀<\/VBtn>/g) || []).length, 2)
  assert.equal((page.match(/>删除记录<\/VBtn>/g) || []).length, 2)
  assert(page.includes('>恢复原名</VBtn>'))
  assert(page.includes('>恢复记录</VBtn>'))
  assert.doesNotMatch(page, />(?:补刀|恢复|删除)<\/VBtn>/)
})

test('shared title and equal-width action rules retain native button heights and host styling', () => {
  const shared = sourceOf('form-layout.css')
  assert.match(shared, /\.dm-section-title\s*\{[^}]*font-size:\s*14px/)
  assert.match(shared, /\.dm-action-pair\s*\{[^}]*grid-template-columns:\s*repeat\(2,\s*minmax\(0,\s*1fr\)\)/)
  assert.match(shared, /\.dm-action-pair\s*>\s*\.v-btn\s*\{[^}]*min-width:/)
  for (const name of ['Config.vue', 'Page.vue', 'AutoDeletePane.vue', 'SyncDeletePane.vue']) {
    const source = sourceOf(name)
    assert(source.includes("import './form-layout.css'"))
    assert.doesNotMatch(source, /^\.dm-(?:auto-)?section-title\s*\{/m)
  }
  assert.doesNotMatch(shared, /\.dm-action-(?:pair|group)[^{}]*\.v-btn\s*\{[^}]*(?:height|block-size|border-radius)\s*:/)
})

test('teleported dialogs retain the shared theme scope, wrapping titles and scrollable bodies', () => {
  for (const name of ['Config.vue', 'AutoDeletePane.vue', 'SyncDeletePane.vue', 'UploadLimitPane.vue', 'TagToolsPane.vue', 'Page.vue']) {
    const dialogs = elements(name).filter(item => item.node.tag === 'VDialog')
    assert(dialogs.length > 0)
    for (const dialog of dialogs) {
      assert.equal(dialog.attributes.scrollable, true)
      const card = dialog.node.children.find(child => child.type === 1 && child.tag === 'VCard')
      assert(card)
      assert.match(attributes(card).class, /\bdm-ui\b/)
    }
  }
  const shared = sourceOf('ui-standard-2.css')
  assert.match(shared, /\.dm-dialog-title\s*\{[^}]*white-space:\s*normal/)
  assert.match(shared, /\.dm-dialog-body\s*\{[^}]*overflow-wrap:\s*anywhere/)
  assert.match(shared, /\.dm-dialog-actions\s*>\s*\.v-btn\s*\{[^}]*min-width:\s*7em/)
  const lists = elements('TagToolsPane.vue').filter(item => item.node.tag === 'VList' && item.attributes.class === 'dm-cleanup-preview-list')
  assert.equal(lists.length, 2)
  assert(lists.every(item => item.parent.tag === 'VCardText'))
})
