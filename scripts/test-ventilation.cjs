// Exercise the real panel with Home Assistant registry/state fixtures.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
let Panel;
let refresh;
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../frontend/alnor-ventilation-panel.js'), 'utf8'), {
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
  panel._hass = {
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
  panel.connectedCallback();
  assert.equal(typeof refresh, 'function');
  panel.disconnectedCallback();
  assert.equal(refresh, null);
  console.log('Ventilation sensor cards: passed');
})().catch(err => { console.error(err); process.exitCode = 1; });
