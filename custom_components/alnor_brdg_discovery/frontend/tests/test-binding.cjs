// Regression checks using HA state fixtures; no running HA required.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const localizedSource = require('./localized-source.cjs');
let Panel;
let now = 100000;
let timer;
const nodes = {};
vm.runInNewContext(localizedSource(path.join(__dirname, '../assets/alnor-binding-panel.js')), {
  Date: {now: () => now},
  setTimeout: callback => {timer = callback; return 1;},
  clearTimeout: () => {timer = undefined;},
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
  panel._hass = {language: "pl",states: Object.fromEntries(panel.entities.map(e => [e.entity_id, {state: 'unknown', attributes: {options: ['8']}}])), callService: async (...args) => calls.push(args)};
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
    assert.match(panel.shadowRoot.innerHTML, state === 'outgoing_success' ? /id="done"/ : /id="return"/);
    assert.doesNotMatch(panel.shadowRoot.innerHTML, /Poczekaj na wynik/);
    if (state === 'outgoing_success') nodes['new-device'].onclick();
    else nodes.return.onclick();
    assert.equal(panel.step, state === 'outgoing_success' ? 1 : 2);
    assert.equal(panel.uid, '');
    assert.equal(calls.length, 1);
  }
  panel.step = 4;
  panel._hass.states['sensor.binding_status'].state = 'outgoing_waiting';
  panel.render();
  assert.match(panel.shadowRoot.innerHTML, /id="abort" >Przerwij wiązanie/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML, /id="return"/);
  panel.step = 3;
  panel.uid = '8';
  await panel.start();
  assert.equal(panel.resultDeadline, now + 30000);
  panel._hass.states['sensor.binding_status'].state = 'no_response';
  panel.render();
  assert.match(panel.shadowRoot.innerHTML, /Pozostało: 30 s/);
  assert.match(panel.shadowRoot.innerHTML, /max="30" value="0"/);
  assert.match(panel.shadowRoot.innerHTML, /Brak odpowiedzi urządzenia/);
  assert.match(panel.shadowRoot.innerHTML, /id="abort"/);
  now += 15000;
  timer();
  assert.match(panel.shadowRoot.innerHTML, /Pozostało: 15 s/);
  assert.match(panel.shadowRoot.innerHTML, /max="30" value="15"/);
  panel._hass.states['sensor.binding_status'].state = 'outgoing_success';
  panel.render();
  assert.match(panel.shadowRoot.innerHTML, /Wiązanie zakończone/);
  assert.match(panel.shadowRoot.innerHTML, /Konfiguracja jest zakończona/);
  assert.equal(timer, undefined);
  panel.render();
  assert.match(panel.shadowRoot.innerHTML, /Wiązanie zakończone/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML, /<progress/);
  assert.equal(timer, undefined);
  panel.bindingAttempt = null;
  panel.resultDeadline = now + 30000;
  panel.scheduleResult();
  panel.disconnectedCallback();
  assert.equal(timer, undefined);
  panel.connectedCallback();
  assert.equal(typeof timer, 'function');
  await panel.abort();
  assert.equal(timer, undefined);
  panel.model = 'VMS-02C05';
  panel.step = 3;
  panel.uid = '8';
  panel.render();
  assert.ok(panel.shadowRoot.innerHTML.includes('images/3 - CO2-natynkowy.gif'));
  assert.match(panel.shadowRoot.innerHTML, /Comfort/);
  assert.match(panel.shadowRoot.innerHTML, /5 sekund/);
  const beforeSensor = calls.length;
  await panel.start();
  assert.equal(calls.length, beforeSensor + 3);
  assert.equal(calls[beforeSensor][2].option, 'VMS-02C05');
  assert.equal(panel.step, 4);
  assert.equal(panel.waitingForResult(), false);
  assert.match(panel.shadowRoot.innerHTML, /pojedyncze wciśnięcie/);
  assert.match(panel.shadowRoot.innerHTML, /Stan zgłaszany przez bramkę/);
  assert.match(panel.shadowRoot.innerHTML, /id="confirm"/);
  nodes.confirm.onclick();
  assert.equal(panel.step, 5);
  assert.equal(calls.length, beforeSensor + 3);
  assert.match(panel.shadowRoot.innerHTML, /Pozostało: 30 s/);
  panel.confirmDevice();
  assert.equal(calls.length, beforeSensor + 3);
  now += 30000;
  panel._hass.states['sensor.binding_status'].state = 'incoming_success';
  timer();
  assert.match(panel.shadowRoot.innerHTML, /Wiązanie zakończone/);
  assert.match(panel.shadowRoot.innerHTML, /id="done"/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML, /id="return"/);
  for (const [model, label, preparation, confirmation] of [
    ['VMI-02MC02', 'HRQ-SENS-I-CO2', '3 - CO2-podtynkowy.gif', '5 - CO2_podtynkowy.gif'],
    ['VMS-02HB04', 'HRQ-SENS-RH', '4 - RH_natynkowy.gif', '6 - RH_natynkowy.gif'],
  ]) {
    panel.model = model;
    panel.step = 3;
    panel.uid = '8';
    panel.render();
    assert.match(panel.shadowRoot.innerHTML, new RegExp(label));
    assert.match(panel.shadowRoot.innerHTML, /Comfort/);
    assert.ok(panel.shadowRoot.innerHTML.includes(`images/${preparation}`));
    const count = calls.length;
    await panel.start();
    assert.equal(calls[count][2].option, model);
    assert.equal(calls.length, count + 3);
    assert.equal(panel.step, 4);
    assert.ok(panel.shadowRoot.innerHTML.includes(`images/${confirmation}`));
    panel.confirmDevice();
    assert.equal(panel.step, 5);
    assert.equal(calls.length, count + 3);
    assert.match(panel.shadowRoot.innerHTML, /Pozostało: 30 s/);
    panel._hass.states['sensor.binding_status'].last_changed = String(now);
    now += 30000;
    timer();
    assert.match(panel.shadowRoot.innerHTML, /Wiązanie zakończone/);
  }
  // Current HA select states use lowercase translation keys, while older
  // backends still advertise the protocol model IDs. Both must remain usable.
  panel._hass.states['select.binding_model'].attributes.options = ['vms-02hb04'];
  panel.model = 'VMS-02HB04'; panel.step = 3; panel.uid = '8';
  const lowercaseCalls = calls.length;
  await panel.start();
  assert.equal(calls[lowercaseCalls][2].option, 'vms-02hb04');
  panel.model = 'VMS-02HB04'; panel.step = 1;
  panel.devices = [{id:'vmd',via_device_id:'gateway'}];
  panel.entities.push({device_id:'vmd',platform:'alnor_brdg_discovery',unique_id:'rf_x_error_code',entity_id:'sensor.error'});
  panel._hass.states['sensor.error'] = {state:'254'};
  panel.render();
  assert.equal(panel.sensorBindingBlocked(),true);
  assert.match(panel.shadowRoot.innerHTML,/Wyłącz rekuperator z trybu parowania/);
  assert.match(panel.shadowRoot.innerHTML,/id="next" disabled/);
  const blockedCalls = calls.length;
  nodes.next.onclick(); assert.equal(panel.step,1);
  panel.step=3; await panel.start(); assert.equal(calls.length,blockedCalls);
  panel.model='VMD-02RPS66-2'; assert.equal(panel.sensorBindingBlocked(),false);
  panel.model='VMS-02HB04'; panel.devices[0].via_device_id='other';
  assert.equal(panel.sensorBindingBlocked(),false);
  panel.devices[0].via_device_id='gateway'; panel._hass.states['sensor.error'].state='0';
  assert.equal(panel.sensorBindingBlocked(),false);
  panel.loaded = true;
  const beforeStatusChecks = calls.length;
  for (const model of ['VMD-02RPS66-2', 'VMS-02C05', 'VMI-02MC02', 'VMS-02HB04']) {
    panel.model = model;
    for (let step = 1; step <= panel.resultStep(); step++) {
      panel.step = step;
      panel.bindingAttempt = null;
  panel.resultDeadline = now + 30000;
      for (const state of ['idle', 'outgoing_waiting', 'incoming_success', 'failed_104', 'unavailable']) {
        panel._hass.states['sensor.binding_status'].state = state;
        panel.hass = panel._hass;
        assert.match(panel.shadowRoot.innerHTML, /Aktualny status wiązania bramki/);
        assert.ok(panel.shadowRoot.innerHTML.includes(`<code>${state}</code>`));
      }
    }
  }
  // A stale success cannot shorten a new attempt. A fresh success during
  // sensor confirmation is remembered even if the gateway returns to idle.
  panel.model = 'VMS-02C05'; panel.step = 3; panel.uid = '8';
  panel._hass.states['sensor.binding_status'] = {state:'outgoing_success', last_changed:'old'};
  await panel.start();
  panel.confirmDevice();
  assert.equal(panel.waitingForResult(), true);
  panel._hass.states['sensor.binding_status'].last_changed = 'new';
  panel.hass = panel._hass;
  assert.equal(panel.waitingForResult(), false);
  assert.equal(timer, undefined);
  assert.match(panel.shadowRoot.innerHTML, /Konfiguracja jest zakończona/);
  panel.step = 3;
  await panel.start();
  panel._hass.states['sensor.binding_status'].state = 'incoming_waiting';
  panel.hass = panel._hass;
  panel._hass.states['sensor.binding_status'].state = 'incoming_success';
  panel.hass = panel._hass;
  assert.equal(panel.step, 4);
  panel._hass.states['sensor.binding_status'].state = 'idle';
  panel.hass = panel._hass;
  panel.confirmDevice();
  assert.match(panel.shadowRoot.innerHTML, /Konfiguracja jest zakończona/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML, /<progress/);
  panel.gateway = 'missing';
  panel.render();
  assert.match(panel.shadowRoot.innerHTML, /<code>brak odczytu<\/code>/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML, /<code>unavailable<\/code>/);
  assert.equal(calls.length, beforeStatusChecks + 6);
  console.log('OK: binding flow and live gateway status across all steps and models');
})().catch(error => { console.error(error); process.exitCode = 1; });
