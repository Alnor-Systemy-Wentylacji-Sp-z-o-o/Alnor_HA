// Device-page extension contract in a real browser with minimal HA elements.
const assert = require('node:assert/strict');
const path = require('node:path');
const localizedSource = require('./localized-source.cjs');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
(async () => {
  const browser = await chromium.launch({headless:true,...(process.env.PLAYWRIGHT_CHANNEL ? {channel:process.env.PLAYWRIGHT_CHANNEL} : {})});
  try {
    const page = await browser.newPage();
    await page.route('http://alnor.test/**', route => route.fulfill({body:'<ha-config-device-page></ha-config-device-page>',contentType:'text/html'}));
    await page.goto('http://alnor.test/');
    await page.evaluate(() => {
      class DevicePage extends HTMLElement {
        constructor() {
          super(); this.attachShadow({mode:'open'});
          this.shadowRoot.innerHTML = '<style>ha-device-entities-card{display:block}ha-card{display:block}</style><ha-device-entities-card id="config">Native configuration</ha-device-entities-card><ha-device-entities-card id="diag">Diagnostics</ha-device-entities-card><ha-device-entities-card id="other">Other vendor</ha-device-entities-card>';
        }
        updated() { this.originalUpdates = (this.originalUpdates || 0) + 1; }
      }
      customElements.define('ha-config-device-page', DevicePage);
      window.nativeDeviceUpdated = DevicePage.prototype.updated;
      window.unsubscribed = 0;
      window.host = document.querySelector('ha-config-device-page');
      host.deviceId = 'gateway';
      host.hass = {language: "pl",user:{is_admin:true},devices:{gateway:{identifiers:[['alnor_brdg_discovery','brdg_aabb']]}},
                   entities:{'select.uid':{platform:'alnor_brdg_discovery',entity_category:'config'}}};
      host.hass.connection = {subscribeEvents:async callback => {
        window.unloadFrontend = callback;
        return () => {window.unsubscribed += 1;};
      }};
      host.shadowRoot.getElementById('config').entities = ['select.uid'];
      host.shadowRoot.getElementById('config').header = 'Konfiguracja';
      host.shadowRoot.getElementById('diag').entities = [{platform:'alnor_brdg_discovery',entity_category:'diagnostic'}];
      host.shadowRoot.getElementById('other').entities = [{platform:'other',entity_category:'config'}];
    });
    const script = path.join(__dirname, '../assets/alnor-device-config.js');
    const lifecycle = path.join(__dirname, '../assets/alnor-frontend-lifecycle.js');
    // On reload, HA may load an extension before the lifecycle module.
    await page.addScriptTag({content:localizedSource(script)});
    await page.addScriptTag({content:localizedSource(lifecycle)});
    await page.evaluate(() => host.updated(new Map()));
    const replacement = page.locator('ha-card[data-alnor-config]');
    assert.equal(await replacement.count(), 1);
    assert.match(await replacement.textContent(), /Dodaj rekuperator lub czujniki/);
    assert.equal(await replacement.locator('a').textContent(), 'Dodaj urządzenie');
    await page.evaluate(() => {host.hass.locale={language:'en-GB'};host.updated(new Map());});
    assert.match(await replacement.textContent(), /Add a ventilation unit or sensors/);
    assert.equal(await replacement.locator('a').textContent(), 'Add device');
    assert.equal(await replacement.count(), 1);
    await page.evaluate(() => {host.hass.locale={language:'pl'};host.updated(new Map());});
    assert.equal(await replacement.locator('a').textContent(), 'Dodaj urządzenie');
    assert.equal(await replacement.locator('a').getAttribute('href'), '/alnor-binding?gateway=aabb');
    assert.equal(await page.locator('#config').isVisible(), false);
    assert.equal(await page.locator('#diag').isVisible(), true);
    assert.equal(await page.locator('#other').isVisible(), true);
    await replacement.locator('a').click();
    assert.match(page.url(), /alnor-binding\?gateway=aabb$/);
    await page.addScriptTag({content:localizedSource(script)});
    await page.evaluate(() => host.updated(new Map()));
    assert.equal(await replacement.count(), 1);
    await page.evaluate(() => {host.hass.devices.gateway.identifiers=[['alnor_brdg_discovery','brdg_ccdd']];host.updated(new Map());});
    assert.equal(await replacement.locator('a').getAttribute('href'), '/alnor-binding?gateway=ccdd');
    await page.evaluate(() => {host.hass.user.is_admin=false;host.updated(new Map());});
    assert.equal(await replacement.count(), 0);
    assert.equal(await page.locator('#config').isVisible(), true);
    await page.evaluate(() => {host.hass.user.is_admin=true;host.hass.devices.gateway.identifiers=[['other','device']];host.updated(new Map());});
    assert.equal(await replacement.count(), 0);
    assert.equal(await page.locator('#config').isVisible(), true);
    assert.ok(await page.evaluate(() => host.originalUpdates > 3));
    await page.evaluate(() => {
      host.hass.devices.gateway = {model:'Rekuperator', identifiers:[['alnor_brdg_discovery','rf_1234']]};
      const make = key => ({platform:'alnor_brdg_discovery', entity_category:'config', entity_id:`number.${key}`, unique_id:`rf_1234_${key}`});
      host.shadowRoot.getElementById('config').entities = ['reset_filter','boost_exhaust','low_exhaust','low_supply','boost_supply','standby_exhaust','standby_supply','medium_exhaust','medium_supply','high_exhaust','high_supply'].map(make);
      const data = host.shadowRoot.getElementById('diag');
      data.header = 'Sensory';
      data.entities = [{platform:'alnor_brdg_discovery', entity_id:'sensor.supply_rpm', unique_id:'rf_1234_supply_rpm'}];
      host.updated(new Map());
    });
    assert.equal(await page.evaluate(() => host.shadowRoot.getElementById('diag').header), 'Dane rekuperatora');
    assert.deepEqual(await page.evaluate(() => host.shadowRoot.getElementById('config').entities.map(e=>e.entity_id)),
      ['low_supply','low_exhaust','medium_supply','medium_exhaust','high_supply','high_exhaust','boost_supply','boost_exhaust','standby_supply','standby_exhaust','reset_filter'].map(key=>`number.${key}`));
    await page.evaluate(() => {host.hass.devices.gateway={model:'Other',identifiers:[['other','device']]};host.updated(new Map());});
    assert.equal(await page.evaluate(() => host.shadowRoot.getElementById('diag').header), 'Sensory');
    await page.evaluate(() => {
      host.hass.devices.gateway={identifiers:[['alnor_brdg_discovery','brdg_aabb']]};
      host.updated(new Map());
    });
    assert.equal(await replacement.count(), 1);
    await page.evaluate(() => window.unloadFrontend({}));
    assert.equal(await replacement.count(), 0);
    assert.equal(await page.locator('#config').isVisible(), true);
    assert.equal(await page.evaluate(() => host.shadowRoot.querySelector('[data-alnor-config-style]') === null), true);
    assert.equal(await page.evaluate(() => customElements.get('ha-config-device-page').prototype.updated === nativeDeviceUpdated), true);
    assert.equal(await page.evaluate(() => window.unsubscribed), 1);
    // On reload, HA may load an extension before the lifecycle module.
    await page.addScriptTag({content:localizedSource(script)});
    await page.addScriptTag({content:localizedSource(lifecycle)});
    await page.evaluate(() => host.updated(new Map()));
    assert.equal(await replacement.count(), 1);
    console.log('Device configuration: isolation, live teardown and reactivation passed');
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
