// Load production ES modules and their actual relative import in the browser.
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
(async () => {
  const browser = await chromium.launch({headless:true, ...(process.env.PLAYWRIGHT_CHANNEL ? {channel:process.env.PLAYWRIGHT_CHANNEL} : {})});
  try {
    const page = await browser.newPage();
    await page.route('http://alnor.test/**', route => {
      const name = new URL(route.request().url()).pathname.split('/').pop();
      if (name.endsWith('.js')) return route.fulfill({contentType:'text/javascript',body:fs.readFileSync(path.join(__dirname,'../assets',name),'utf8')});
      return route.fulfill({contentType:'text/html',body:'<body></body>'});
    });
    await page.goto('http://alnor.test/');
    for (const name of ['alnor-binding-panel', 'alnor-ventilation-panel', 'alnor-fan-controls']) {
      await page.addScriptTag({url:`http://alnor.test/${name}.js`,type:'module'});
    }
    await page.evaluate(async () => {
      const devices = [
        {id:'bridge',manufacturer:'Alnor',model:'BRDG-02EM23',name:'Gateway',identifiers:[['alnor_brdg_discovery','brdg_aabb']]},
        {id:'unit',manufacturer:'Alnor',model:'Rekuperator',name_by_user:'User unit',via_device_id:'bridge'},
        {id:'sensor',manufacturer:'Alnor',model:'HRQ-SENS-RH',name_by_user:'User sensor',via_device_id:'bridge'},
      ];
      const keys = ['binding_model','binding_uid_select','start_binding','abort_binding','binding_status'];
      const entities = keys.map(key => ({device_id:'bridge',platform:'alnor_brdg_discovery',unique_id:`mac_hub_${key}`,entity_id:`${key.includes('binding') && ['start_binding','abort_binding'].includes(key) ? 'button' : key === 'binding_status' ? 'sensor' : 'select'}.${key}`}));
      for (const key of ['actual_mode','requested_mode','timer_remaining','error_description']) entities.push({device_id:'unit',platform:'alnor_brdg_discovery',unique_id:`rf_abc_${key}`,entity_id:`sensor.${key}`});
      entities.push({device_id:'sensor',platform:'alnor_brdg_discovery',unique_id:'rf_def_humidity',entity_id:'sensor.humidity'});
      const states = Object.fromEntries(entities.map(entity => [entity.entity_id,{state:'idle',attributes:{options:['8'],unit_of_measurement:''}}]));
      states['sensor.actual_mode'].state='medium_temporary';
      states['sensor.timer_remaining']={state:'12',attributes:{unit_of_measurement:'min'}};
      states['sensor.error_description'].state='none';
      states['sensor.humidity']={state:'54',attributes:{unit_of_measurement:'%'}};
      window.api={language:'pl',locale:{language:'pl'},user:{is_admin:true},states,
        callWS:async ({type})=>type.includes('device_registry')?devices:entities,
        callService:async()=>{throw new Error('test failure');}};
      window.binding=document.createElement('alnor-binding-panel');
      window.visual=document.createElement('alnor-ventilation-panel');
      document.body.append(binding,visual);
      binding.hass=api;visual.hass=api;
      await binding.load();await visual._loadRegistry();
      binding.uid='8';
    });
    await page.waitForFunction(()=>binding.loaded && visual._loaded);
    const inspect = locale => page.evaluate(locale => {
      api.locale={language:locale};binding.hass=api;visual.hass=api;
      return {binding:binding.shadowRoot.textContent,visual:visual.shadowRoot.textContent,step:binding.step,uid:binding.uid};
    },locale);
    let result=await inspect('pl-PL');
    assert.match(result.binding,/Powiąż urządzenie/);
    assert.match(result.visual,/Wilgotność/);
    for (const model of ['VMD-02RPS66-2','VMS-02C05','VMI-02MC02','VMS-02HB04']) {
      for (let step=1;step<=(model==='VMD-02RPS66-2'?4:5);step++) {
        await page.evaluate(({model,step})=>{binding.model=model;binding.step=step;binding.resultDeadline=0;}, {model,step});
        result=await inspect('en-GB');
        assert.match(result.binding,/Bind device/);
        assert.doesNotMatch(result.binding,/Wybierz|Przygotuj|Potwierdź|Wiązanie|Wstecz|Wyłącz/);
        if (step===3) {
          const images=await page.evaluate(()=>[...binding.shadowRoot.querySelectorAll('img')].map(img=>[img.getAttribute('src'),img.alt]));
          assert.ok(images.length);
          assert.ok(images.every(([src,alt])=>src.endsWith('.gif') && alt && !/Wyłączenie|Potwierdzenie|Wprowadzanie/.test(alt)));
          assert.match(result.binding,model==='VMD-02RPS66-2'?/Disconnect the ventilation unit/:/approximately 5 seconds/);
        }
        if (step===4 && model!=='VMD-02RPS66-2') assert.match(result.binding,/LED flashing green five times/);
      }
    }
    await page.evaluate(()=>{
      binding.step=5;binding.resultDeadline=Date.now()+25000;
      binding.message={key:'binding.start_failed',params:{error:'<img onerror="window.attacked=true">'}};
      visual._timedDraft().duration='47';visual._timedDraft().message={key:'timer.failed'};
    });
    result=await inspect('pl');
    assert.match(result.binding,/Pozostało:/);
    const deadline=await page.evaluate(()=>binding.resultDeadline);
    result=await inspect('en');
    assert.match(result.binding,/Remaining:/);
    assert.match(result.visual,/Timed Medium/);
    assert.match(result.visual,/0 - no errors/);
    assert.match(result.visual,/command did not complete/);
    assert.match(result.visual,/Humidity/);
    assert.equal(result.step,5);assert.equal(result.uid,'8');
    assert.equal(await page.evaluate(()=>binding.resultDeadline),deadline);
    assert.equal(await page.evaluate(()=>visual._timedDraft().duration),'47');
    await page.evaluate(()=>{binding.resultDeadline=0;binding.render();});
    assert.match(await page.evaluate(()=>binding.shadowRoot.textContent),/Could not start binding: <img/);
    assert.equal(await page.evaluate(()=>binding.shadowRoot.querySelectorAll('[onerror]').length),0);
    result=await inspect('de');
    assert.match(result.binding,/Bind device/);assert.match(result.visual,/Operating mode/);
    await page.evaluate(async()=>{await visual._selectOption('sensor.requested_mode','high');});
    assert.match(await page.evaluate(()=>visual.shadowRoot.querySelector('[role="alert"]').textContent),/Could not complete the command/);
    result=await inspect('pl');
    assert.match(result.visual,/Nie udało się wykonać polecenia/);
    await page.evaluate(()=>{
      window.bar=document.createElement('alnor-fan-mode-bar');document.body.append(bar);
      bar.setState({entity_id:'fan.unit',state:'on',attributes:{percentage:67,timed_mode:true,remaining_time_minutes:9}},api);
    });
    assert.match(await page.evaluate(()=>bar.shadowRoot.textContent),/pozostało 9 min/);
    await page.evaluate(()=>{api.locale={language:'en'};bar.setState(bar._state,api);});
    assert.match(await page.evaluate(()=>bar.shadowRoot.textContent),/9 min remaining/);
    assert.equal(await page.evaluate(()=>bar.shadowRoot.querySelector('[data-mode="medium"]').textContent),'Medium');
    console.log('Production ES modules: all guide steps, PL/EN switch, fallback, GIF alt text, errors, timers and fan labels passed');
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
