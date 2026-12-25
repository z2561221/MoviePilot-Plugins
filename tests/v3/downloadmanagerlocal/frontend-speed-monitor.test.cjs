const { test } = require('node:test')
const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const path = require('node:path')

const source = readFileSync(path.resolve(__dirname,
  '../../../plugins.v3/downloadmanagerlocal/frontend/src/components/Config.vue'), 'utf8')
const defaults = source.match(/const defaults = \{[\s\S]*?\n\}/)[0]
const setup = name => source.match(new RegExp(`function ${name}\\([^\\n]+\\n[\\s\\S]*?\\n\\}`))[0]
const { configurationDraft, buildConfigPayload } = new Function('savedDraft', `
  ${defaults}
  ${setup('configurationDraft')}
  ${setup('buildConfigPayload')}
  return { configurationDraft, buildConfigPayload }
`)({ value: {} })

test('legacy speed categories hydrate as enabled and save only the Boolean switch', () => {
  for (const stored of [
    { speed_monitor_notification_type: 'Manual' },
    { speed_monitor_notify_type: 'Download' },
    { speed_monitor_notification_type: '', speed_monitor_notify: null },
    { speed_monitor_notification_type: 'Plugin', speed_monitor_notify: false },
  ]) {
    const expected = stored.speed_monitor_notify ?? true
    const draft = configurationDraft(stored)
    const saved = buildConfigPayload(stored, draft)
    for (const config of [draft, saved]) {
      assert.equal(config.speed_monitor_notify, expected)
      assert(!Object.hasOwn(config, 'speed_monitor_notification_type'))
      assert(!Object.hasOwn(config, 'speed_monitor_notify_type'))
    }
  }
})
