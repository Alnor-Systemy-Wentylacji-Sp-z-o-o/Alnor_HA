// Exercise the real panel with Home Assistant registry/state fixtures.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const localizedSource = require('./localized-source.cjs');
let Panel;
let refresh;
vm.runInNewContext(localizedSource(path.join(__dirname, '../assets/alnor-ventilation-panel.js')), {
  HTMLElement: class { attachShadow() {} },
  customElements: { get() {}, define(name, cls) { Panel = cls; } },
  setInterval(fn) { refresh = fn; return 1; },
  clearInterval() { refresh = null; },
});
(async () => {
  const panel = new Panel();
  const unit = { id: 'unit', manufacturer: 'Alnor', model: 'Rekuperator', via_device_id: 'bridge' };
  const sensor = { id: 'co2', manufacturer: 'Alnor', model: 'HRQ-SENS-CO2', name_by_user: '<Salon>', via_device_id: 'bridge' };
  let devices = [unit, sensor, { ...sensor, id: 'other', name_by_user: 'OTHER BRIDGE', via_device_id: 'otherBridge' }];
  const entity = { device_id: 'co2', platform: 'alnor_brdg_discovery', entity_id: 'sensor.co2', unique_id: 'rf_123_co2' };
  let entities = [entity, { ...entity, entity_id: 'sensor.disabled', disabled_by: 'user' }, { ...entity, entity_id: 'sensor.diagnostic', entity_category: 'diagnostic' }];
  panel._render = () => {};
  panel._loadSelectedModel = () => 'slimair';
  panel._loadLayout = () => ({});
  panel._hass = {language: "pl",
    states: { 'sensor.co2': { state: '571', attributes: { unit_of_measurement: 'ppm' } } },
    callWS: async ({ type }) => type.includes('device_registry') ? devices : entities,
  };
  await panel._loadRegistry();
  let html = panel._sensorCards(unit);
  assert.match(html, /571 ppm/);
  assert.match(html, /&lt;Salon&gt;/);
  assert.doesNotMatch(html, /OTHER BRIDGE|Brak odczytu/);
  assert.equal(panel._sensorCards({}), '');
  panel._hass.states['sensor.co2'].state = 'unavailable';
  assert.match(panel._sensorCards(unit), /Brak odczytu/);
  panel._hass.states['sensor.co2'].state = '800';
  assert.match(panel._sensorCards(unit), /800 ppm/);
  devices.push({ ...sensor, id: 'rh', model: 'HRQ-SENS-RH', name_by_user: 'Łazienka' });
  entities.push({ ...entity, device_id: 'rh', entity_id: 'sensor.rh', unique_id: 'rf_456_humidity' });
  panel._hass.states['sensor.rh'] = { state: '54', attributes: { unit_of_measurement: '%' } };
  panel._editMode = true;
  panel._layout = { unsaved: true };
  await panel._loadRegistry();
  assert.match(panel._sensorCards(unit), /Wilgotność.*54 %/);
  assert.equal(panel._editMode, true);
  assert.equal(panel._layout.unsaved, true);
  devices = [unit];
  await panel._loadRegistry();
  assert.equal(panel._sensorCards(unit), '');
  const savedHass = panel._hass;
  panel._hass = null;
  panel.connectedCallback();
  assert.equal(typeof refresh, 'function');
  panel.disconnectedCallback();
  assert.equal(refresh, null);
  panel._hass = savedHass;
  panel._entityByKey = {error_code:'sensor.error', error_description:'sensor.description', fault_status:'binary_sensor.fault'};
  const states = panel._hass.states;
  states['sensor.description'] = {state:'emergency_stop'};
  assert.equal(panel._errorPresentation().text, '2 — Zatrzymanie awaryjne');
  assert.equal(panel._errorPresentation().css, 'alarm');
  states['sensor.error'] = {state:'unavailable'};
  assert.equal(panel._errorPresentation().text, '2 — Zatrzymanie awaryjne');
  states['sensor.description'].state = 'none';
  assert.equal(panel._errorPresentation().text, '0 - brak błędów');
  assert.equal(panel._errorPresentation().css, 'ok');
  states['sensor.description'].state = 'unavailable';
  assert.equal(panel._errorPresentation().text, 'Brak odczytu');
  assert.equal(panel._errorPresentation().css, '');
  states['binary_sensor.fault'] = {state:'on'};
  assert.equal(panel._errorPresentation().css, 'alarm');
  states['sensor.error'].state = '8';
  assert.equal(panel._errorPresentation().text, '8 — Błąd wentylatora 2');
  states['sensor.error'].state = '99';
  assert.equal(panel._errorPresentation().text, '99 — Nierozpoznany błąd');
  states['sensor.error'].state = '0';
  states['binary_sensor.fault'].state = 'off';
  assert.equal(panel._errorPresentation().text, '0 - brak błędów');
  // Both airflow entities are found through the real registry mapping.
  panel._selectedDeviceId = 'unit';
  panel._allEntities = ['supply_fan', 'exhaust_fan', 'supply_flow', 'exhaust_flow'].map(key => ({device_id:'unit', unique_id:`rf_123_${key}`, entity_id:`sensor.${key}`}));
  panel._buildEntityMap(false);
  states['sensor.supply_fan'] = {state:'60', attributes:{unit_of_measurement:'%'}};
  states['sensor.exhaust_fan'] = {state:'55', attributes:{unit_of_measurement:'%'}};
  states['sensor.supply_flow'] = {state:'0', attributes:{unit_of_measurement:'m³/h'}};
  states['sensor.exhaust_flow'] = {state:'0', attributes:{unit_of_measurement:'m³/h'}};
  assert.equal(panel._fanDisplay('supply_fan', 'supply_flow'), '60 %');
  assert.equal(panel._fanDisplay('exhaust_fan', 'exhaust_flow'), '55 %');
  states['sensor.supply_flow'].state = '210';
  states['sensor.exhaust_flow'].state = '195';
  assert.equal(panel._fanDisplay('supply_fan', 'supply_flow'), '210 m³/h');
  assert.equal(panel._fanDisplay('exhaust_fan', 'exhaust_flow'), '195 m³/h');
  for (const value of ['0', 'unknown', 'unavailable', '-1', 'NaN', 'Infinity']) {
    states['sensor.supply_flow'].state = value;
    assert.equal(panel._fanDisplay('supply_fan', 'supply_flow'), '60 %');
    assert.equal(panel._fanDisplay('exhaust_fan', 'exhaust_flow'), '195 m³/h');
  }
  delete states['sensor.supply_flow'];
  assert.equal(panel._fanDisplay('supply_fan', 'supply_flow'), '60 %');
  states['sensor.exhaust_fan'].state = '0';
  assert.equal(panel._fanDisplay('exhaust_fan', 'exhaust_flow'), '0 %');
  states['sensor.exhaust_fan'].state = 'unavailable';
  assert.equal(panel._fanDisplay('exhaust_fan', 'exhaust_flow'), '—');
  panel._entityByKey = {fan:'fan.unit', actual_mode:'sensor.actual', requested_mode:'select.requested', timer_remaining:'sensor.remaining'};
  // Timed control must work even when the separate fan entity is disabled.
  delete states['fan.unit'];
  states['sensor.actual'] = {state:'medium_temporary'};
  states['select.requested'] = {state:'medium'};
  states['sensor.remaining'] = {state:'12', attributes:{unit_of_measurement:'min'}};
  assert.equal(panel._displayedMode(), 'medium_temporary');
  states['select.requested'].state = 'auto';
  assert.equal(panel._displayedMode(), 'medium_temporary');
  const commands = [];
  panel._hass.callService = async (...args) => commands.push(args);
  const draft = panel._timedDraft();
  draft.mode = 'medium'; draft.duration = '30';
  await panel._startTimedMode();
  assert.equal(commands[0][0], 'alnor_brdg_discovery');
  assert.equal(commands[0][1], 'set_timed_speed');
  assert.equal(commands[0][2].entity_id, 'select.requested');
  assert.equal(commands[0][2].duration, 30);
  for (const value of ['0', '1.5', '1081', 'NaN']) {
    draft.duration = value; await panel._startTimedMode();
  }
  draft.mode = 'low'; draft.duration = '256'; await panel._startTimedMode();
  assert.equal(commands.length, 1);
  draft.duration = '30';
  panel._hass.callService = async () => {throw new Error('failure');};
  await panel._startTimedMode();
  assert.equal(draft.busy, false);
  assert.match(panel._t(draft.message), /Nie udało/);
  // Exercise the rendered controls and preserve special-mode highlighting.
  panel._devices = [unit];
  panel._editMode = false;
  panel.shadowRoot = {innerHTML:'', querySelector:()=>null, querySelectorAll:()=>[]};
  Panel.prototype._render.call(panel);
  assert.doesNotMatch(panel.shadowRoot.innerHTML, /data-timed-start disabled/);
  assert.match(panel.shadowRoot.innerHTML, /12 min/);
  assert.match(panel.shadowRoot.innerHTML, /Średni czasowy/);
  assert.match(panel.shadowRoot.innerHTML, /data-mode="medium" class="active"/);
  assert.match(panel.shadowRoot.innerHTML, /class="value timed-active">12 min/);
  for (const [actual, base, label] of [['low_temporary','low','Niski czasowy'], ['medium_temporary','medium','Średni czasowy'], ['high_temporary','high','Wysoki czasowy']]) {
    states['sensor.actual'].state = actual;
    states['select.requested'].state = 'auto'; // Cached request must not hide timed feedback.
    Panel.prototype._render.call(panel);
    assert.ok(panel.shadowRoot.innerHTML.includes(`data-mode="${base}" class="active"`));
    assert.ok(panel.shadowRoot.innerHTML.includes(`class="value timed-active">${label}`));
    assert.doesNotMatch(panel.shadowRoot.innerHTML, /data-mode="auto" class="active"/);
  }
  states['sensor.remaining'].state = 'unavailable';
  Panel.prototype._render.call(panel);
  assert.doesNotMatch(panel.shadowRoot.innerHTML, /class="value timed-active">Brak odczytu/);
  states['sensor.remaining'].state = '12';
  for (const mode of ['away', 'auto', 'boost', 'high']) {
    states['select.requested'].state = mode;
    states['sensor.actual'].state = mode;
    Panel.prototype._render.call(panel);
    assert.ok(panel.shadowRoot.innerHTML.includes(`data-mode="${mode}" class="active"`));
    assert.match(panel.shadowRoot.innerHTML, /Nieaktywny/);
    assert.doesNotMatch(panel.shadowRoot.innerHTML, /class="value timed-active"/);
  }
  states['select.requested'].state = 'unavailable';
  Panel.prototype._render.call(panel);
  assert.match(panel.shadowRoot.innerHTML, /data-timed-start disabled/);
  assert.match(panel.shadowRoot.innerHTML, /Sterowanie trybem rekuperatora jest niedostępne/);
  console.log('Ventilation sensors, errors, airflow and timed controls: passed');
})().catch(err => { console.error(err); process.exitCode = 1; });
