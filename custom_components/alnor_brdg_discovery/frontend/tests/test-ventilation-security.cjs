// Render the actual component in a browser: user strings must stay text.
const assert = require('node:assert/strict');
const path = require('node:path');
const localizedSource = require('./localized-source.cjs');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
(async () => {
  const browser = await chromium.launch({headless:true, ...(process.env.PLAYWRIGHT_CHANNEL ? {channel:process.env.PLAYWRIGHT_CHANNEL} : {})});
  try {
    const page = await browser.newPage();
    await page.route('**/*', route => route.abort());
    await page.setContent('<body></body>');
    await page.addScriptTag({content:localizedSource(path.join(__dirname, '../assets/alnor-ventilation-panel.js'))});
    const result = await page.evaluate(() => {
      const attack = '<img src="invalid:" onerror="window.__alnor_xss=true">';
      const optionAttack = '</option></select>' + attack;
      const id = 'unit" data-injected="true';
      const panel = document.createElement('alnor-ventilation-panel');
      document.body.append(panel);
      panel._loaded = true;
      panel._selectedDeviceId = id;
      panel._devices = [{id, name_by_user:attack, model:attack}, {id:'second',name:optionAttack,model:'Rekuperator'}];
      panel._entityByKey = {actual_mode:'sensor.actual', indoor_temperature:'sensor.temp'};
      panel._hass = {language: "pl",states:{'sensor.actual':{state:attack}, 'sensor.temp':{state:attack,attributes:{unit_of_measurement:attack}}}};
      panel._timedDraft().message = attack;
      panel._render();
      const root = panel.shadowRoot;
      const output = {
        header:root.querySelector('.head').textContent,
        options:[...root.querySelectorAll('#device-select option')].map(option => [option.value, option.textContent]),
        status:root.querySelector('.timed-controls [role="status"]').textContent,
        executable:root.querySelectorAll('[onerror], [data-injected], script').length,
        attack,
        optionAttack,
        id,
      };
      panel.remove();
      return output;
    });
    assert.equal(result.executable, 0);
    assert.equal(await page.evaluate(() => window.__alnor_xss), undefined);
    assert.ok(result.header.includes(result.attack));
    assert.deepEqual(result.options, [[result.id,result.attack],['second',result.optionAttack]]);
    assert.equal(result.status, result.attack);
    console.log('Ventilation security: names, models, option IDs, state text and errors are rendered as text');
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
