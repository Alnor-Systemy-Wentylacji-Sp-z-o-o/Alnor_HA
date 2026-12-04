// Browser contract test for the Alnor more-info extension (requires Playwright).
// Optional PLAYWRIGHT_CHANNEL=msedge uses an installed Edge browser.
const assert = require('node:assert/strict');
const path = require('node:path');
const localizedSource = require('./localized-source.cjs');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

(async () => {
  const browser = await chromium.launch({headless: true, ...(process.env.PLAYWRIGHT_CHANNEL ? {channel: process.env.PLAYWRIGHT_CHANNEL} : {})});
  try {
    const page = await browser.newPage({viewport:{width:720,height:760}});
    await page.setContent(`<style>body{font:16px system-ui;--primary-color:#009ac0;--primary-text-color:#202020;--text-primary-color:#fff;--secondary-background-color:#eee;--error-color:#c00;}more-info-fan{display:block;max-width:420px;margin:auto}</style>`);
    await page.evaluate(() => {
      window.calls = [];
      class MoreInfoFan extends HTMLElement {
        constructor() {
          super(); this.attachShadow({mode:'open'});
          this.shadowRoot.innerHTML = '<style>.controls{display:flex;justify-content:center;padding:16px}h2{text-align:center}</style><h2>Wentylacja — Alnor</h2><div class="controls"><ha-state-control-fan-speed>Native speed</ha-state-control-fan-speed></div><ha-more-info-control-select-container>Native presets</ha-more-info-control-select-container>';
        }
        updated() { this.originalUpdates = (this.originalUpdates || 0) + 1; }
      }
      customElements.define('more-info-fan', MoreInfoFan);
      window.nativeFanUpdated = MoreInfoFan.prototype.updated;
      window.unsubscribed = 0;
      window.host = document.createElement('more-info-fan');
      host.stateObj = {entity_id:'fan.alnor',state:'on',attributes:{preset_mode:'manual',percentage:33}};
      host.hass = {language: "pl",entities:{'fan.alnor':{platform:'alnor_brdg_discovery'}},callService:async (domain, service, data) => {
        calls.push({domain, service, data});
        if (window.fail) throw new Error('Connection failed');
        host.stateObj = {entity_id:data.entity_id,state:data.mode === 'off' ? 'off' : 'on',attributes:{preset_mode:['away','auto','boost'].includes(data.mode) ? data.mode : 'manual',percentage:({off:0,low:33,medium:67,high:100})[data.mode] ?? null}};
        host.updated(new Map());
      }};
      host.hass.connection = {subscribeEvents:async callback => {
        window.unloadFrontend = callback;
        return () => {window.unsubscribed += 1;};
      }};
      document.body.append(host);
    });
    const script = path.join(__dirname, '../assets/alnor-fan-controls.js');
    const lifecycle = path.join(__dirname, '../assets/alnor-frontend-lifecycle.js');
    // On reload, HA may load an extension before the lifecycle module.
    await page.addScriptTag({content:localizedSource(script)});
    await page.addScriptTag({content:localizedSource(lifecycle)});
    await page.evaluate(() => host.updated(new Map()));
    const bar = page.locator('alnor-fan-mode-bar');
    assert.equal(await bar.locator('button').count(), 7);
    assert.equal(await page.locator('ha-state-control-fan-speed').isVisible(), false);
    for (const mode of ['off','away','low','medium','high','auto','boost']) {
      await bar.locator(`[data-mode="${mode}"]`).click();
      assert.equal(await bar.locator(`[data-mode="${mode}"]`).getAttribute('aria-pressed'), 'true');
    }
    const calls = await page.evaluate(() => window.calls);
    assert.deepEqual(calls.map(call=>call.data.mode), ['off','away','low','medium','high','auto','boost']);
    assert.ok(calls.every(call=>call.domain === 'alnor_brdg_discovery' && call.service === 'set_operating_mode' && call.data.entity_id === 'fan.alnor'));
    await page.evaluate(() => {window.fail=true;});
    await bar.locator('[data-mode="low"]').click();
    assert.match(await bar.locator('[role="status"]').textContent(), /Nie udało/);
    assert.equal(await bar.locator('[data-mode="boost"]').getAttribute('aria-pressed'), 'true');
    await page.evaluate(() => {host.stateObj.state='unavailable';host.updated(new Map());});
    assert.equal(await bar.locator('button:disabled').count(), 7);
    // Reusing a dialog for another vendor restores its native controls.
    await page.evaluate(() => {host.stateObj={entity_id:'fan.other',state:'on',attributes:{}};host.updated(new Map());});
    assert.equal(await page.locator('alnor-fan-mode-bar').count(), 0);
    assert.equal(await page.locator('ha-state-control-fan-speed').isVisible(), true);
    assert.equal(await page.locator('ha-more-info-control-select-container').isVisible(), true);
    // Newer HA uses the context API instead of hass; retain support for both.
    await page.evaluate(() => {host._api=host.hass;host.hass=null;host.stateObj={entity_id:'fan.alnor',state:'on',attributes:{preset_mode:'manual',percentage:67,timed_mode:true,remaining_time_minutes:5}};host.updated(new Map());});
    assert.match(await bar.locator('[role="status"]').textContent(), /5 min/);
    // API-only context: determine ownership through WS, never backend UI markers.
    await page.evaluate(() => {
      host._api = {callService:host._api.callService,callWS:async () => ({platform:'alnor_brdg_discovery'})};
      host.locale = {language:'pl'};
      host.updated(new Map());
    });
    await page.waitForFunction(() => !!host.shadowRoot.querySelector('alnor-fan-mode-bar'));
    assert.equal(await bar.locator('button').count(), 7);
    assert.equal(await bar.locator('[data-mode="low"]').textContent(), 'Niski');
    await page.evaluate(() => {host.locale={language:'en'};host.updated(new Map());});
    assert.equal(await bar.locator('[data-mode="low"]').textContent(), 'Low');
    // Loading the extension twice must not duplicate the bar or lifecycle hook.
    await page.addScriptTag({content:localizedSource(script)});
    await page.evaluate(() => host.updated(new Map()));
    assert.equal(await page.locator('alnor-fan-mode-bar').count(), 1);
    if (process.env.ALNOR_TEST_SCREENSHOT) await page.screenshot({path:process.env.ALNOR_TEST_SCREENSHOT});
    await page.evaluate(() => {host.shadowRoot.querySelector('ha-state-control-fan-speed').remove();host.updated(new Map());});
    assert.equal(await page.locator('alnor-fan-mode-bar').count(), 0);
    assert.equal(await page.locator('ha-more-info-control-select-container').isVisible(), true);
    await page.evaluate(() => {
      const native = document.createElement('ha-state-control-fan-speed');
      native.textContent = 'Native speed';
      host.shadowRoot.querySelector('.controls').append(native);
      host.updated(new Map());
    });
    assert.equal(await bar.count(), 1);
    await page.evaluate(() => window.unloadFrontend({}));
    assert.equal(await bar.count(), 0);
    assert.equal(await page.locator('ha-state-control-fan-speed').isVisible(), true);
    assert.equal(await page.locator('ha-more-info-control-select-container').isVisible(), true);
    assert.equal(await page.evaluate(() => customElements.get('more-info-fan').prototype.updated === nativeFanUpdated), true);
    assert.equal(await page.evaluate(() => window.unsubscribed), 1);
    // On reload, HA may load an extension before the lifecycle module.
    await page.addScriptTag({content:localizedSource(script)});
    await page.addScriptTag({content:localizedSource(lifecycle)});
    await page.evaluate(() => host.updated(new Map()));
    await page.waitForFunction(() => !!host.shadowRoot.querySelector('alnor-fan-mode-bar'));
    assert.equal(await bar.locator('button').count(), 7);
    console.log('Fan mode bar: modes, native fallback, live teardown and reactivation passed');
  } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
