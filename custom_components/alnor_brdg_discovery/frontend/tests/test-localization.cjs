// Catalog parity and runtime fallback. Browser rendering is checked separately.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assets = path.join(__dirname, '../assets');
const source = fs.readFileSync(path.join(assets, 'alnor-localize.js'), 'utf8').replace(/^export /gm, '');
const {TRANSLATIONS, localize, language} = vm.runInNewContext(`${source}\n({TRANSLATIONS, localize, language});`);
assert.deepEqual(Object.keys(TRANSLATIONS.pl).sort(), Object.keys(TRANSLATIONS.en).sort());
for (const [key, polish] of Object.entries(TRANSLATIONS.pl)) {
  const english = TRANSLATIONS.en[key];
  assert.ok(polish.trim() && english.trim(), key);
  const placeholders = text => [...text.matchAll(/\{([a-z_]+)\}/g)].map(match => match[1]).sort();
  assert.deepEqual(placeholders(polish), placeholders(english), key);
}
for (const filename of ['alnor-binding-panel.js', 'alnor-ventilation-panel.js', 'alnor-device-config.js', 'alnor-fan-controls.js']) {
  const component = fs.readFileSync(path.join(assets, filename), 'utf8');
  for (const match of component.matchAll(/(?:_t\(|localize\(this\.hass, |key: )"([a-z_]+\.[a-z_]+)"/g)) {
    assert.ok(Object.hasOwn(TRANSLATIONS.en, match[1]), `${filename}: ${match[1]}`);
  }
}
assert.equal(language({locale:{language:'pl-PL'},language:'en'}), 'pl');
assert.equal(language({locale:{language:'en-GB'},language:'pl'}), 'en');
assert.equal(language({language:'pl_PL'}), 'pl');
assert.equal(language({locale:{language:'de'}}), 'en');
assert.equal(language(undefined), 'en');
assert.equal(localize({language:'en'}, {key:'binding.remaining',params:{remaining:17}}), 'Remaining: 17 s');
assert.equal(localize({language:'pl'}, 'status.failed', {code:104}), 'Wiązanie nieudane (104)');
assert.equal(localize({language:'en'}, 'guide.sensor_preparation_alt', {model:'HRQ-SENS-RH'}), 'Putting the HRQ-SENS-RH sensor into binding mode');
assert.equal(localize({language:'en'}, ''), '');
console.log(`Localization catalog: ${Object.keys(TRANSLATIONS.en).length} PL/EN keys, placeholders and fallback passed`);
