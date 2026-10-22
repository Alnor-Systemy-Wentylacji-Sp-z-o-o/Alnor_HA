// Regression checks using HA state fixtures; no running HA required.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
let Panel;
const nodes = {};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../frontend/alnor-binding-panel.js'), 'utf8'), {
  HTMLElement: class {
    attachShadow() { this.shadowRoot = {innerHTML: '', getElementById: id => nodes[id] ||= {}}; }
  },
  customElements: {get() {}, define(name, cls) { Panel = cls; }},
});
(async () => {
  const panel = new Panel();
  panel.gateway = 'gateway';
  const keys = ['abort_binding', 'start_binding', 'binding_model', 'binding_uid_select', 'binding_status'];
  panel.entities = keys.map((key, i) => ({device_id: 'gateway', platform: 'alnor_brdg_discovery', unique_id: `mac_hub_${key}`, entity_id: `${i < 2 ? 'button' : i < 4 ? 'select' : 'sensor'}.${key}`}));
  const calls = [];
  panel._hass = {states: Object.fromEntries(panel.entities.map(e => [e.entity_id, {state: 'unknown', attributes: {options: ['8']}}])), callService: async (...args) => calls.push(args)};
  assert.equal(panel.available('abort_binding'), true);
  assert.equal(panel.available('start_binding'), true);
  assert.equal(panel.available('binding_model'), false);
  panel._hass.states['button.abort_binding'].state = 'unavailable';
  assert.equal(panel.available('abort_binding'), false);
  await panel.abort();
  assert.equal(calls.length, 0);
  panel._hass.states['button.abort_binding'].state = 'unknown';
  panel.step = 4;
  await panel.abort();
  assert.equal(calls.length, 1);
  assert.equal(calls[0][2].entity_id, 'button.abort_binding');
  assert.equal(panel.step, 2);
  for (const state of ['no_response', 'outgoing_success', 'failed_104', 'aborted']) {
    panel.step = 4;
    panel.message = 'Wysłano polecenie wiązania. Poczekaj na wynik bramki.';
    panel._hass.states['sensor.binding_status'].state = state;
    panel.render();
    assert.match(panel.shadowRoot.innerHTML, /id="return"/);
    assert.doesNotMatch(panel.shadowRoot.innerHTML, /Poczekaj na wynik/);
    nodes.return.onclick();
    assert.equal(panel.step, 2);
    assert.equal(calls.length, 1);
  }
  panel.step = 4;
  panel._hass.states['sensor.binding_status'].state = 'outgoing_waiting';
  panel.render();
  assert.match(panel.shadowRoot.innerHTML, /id="abort" >Przerwij wiązanie/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML, /id="return"/);
  console.log('OK: never-pressed buttons, unavailable abort, terminal outcomes, return without commands, active abort');
})().catch(error => { console.error(error); process.exitCode = 1; });
