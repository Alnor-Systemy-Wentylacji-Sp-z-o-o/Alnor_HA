const escapeHtml = value => String(value ?? "").replace(/[&<>"']/g, char => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;", "'":"&#39;"}[char]));

const ENTITY_KEYS = {
  actualMode: "actual_mode",
  requestedMode: "requested_mode",
  bypassMode: "requested_bypass_mode",
  resetFilter: "reset_filter",
  indoorTemp: "indoor_temperature",
  outdoorTemp: "outdoor_temperature",
  supplyTemp: "supply_temperature",
  exhaustTemp: "exhaust_temperature",
  supplyFan: "supply_fan",
  exhaustFan: "exhaust_fan",
  supplyFlow: "supply_flow",
  exhaustFlow: "exhaust_flow",
  bypassPosition: "bypass_position",
  filterDays: "filter_days",
  co2: "co2",
  indoorHumidity: "indoor_humidity",
  fan: "fan",
  timerRemaining: "timer_remaining",
  errorCode: "error_code",
  errorDescription: "error_description",
  preheater: "preheater_demand",
  defrost: "defrost",
  rfError: "rf_status",
  fault: "fault_status",
};

const MODE_LABELS = {
  off: "Wyłączony",
  away: "Czuwanie",
  low: "Niski",
  medium: "Średni",
  high: "Wysoki",
  auto: "Auto",
  boost: "Boost",
  low_temporary: "Niski czasowy",
  medium_temporary: "Średni czasowy",
  high_temporary: "Wysoki czasowy",
  unrecognized: "Nierozpoznany",
};

const BYPASS_LABELS = {
  closed: "Zamknięty",
  open: "Otwarty",
  auto: "Auto",
};

const ERROR_LABELS = {
  none: "Brak błędu",
  unspecified: "Błąd nieokreślony",
  emergency_stop: "Zatrzymanie awaryjne",
  supply_fan: "Błąd wentylatora nawiewnego",
  sensor_x22: "Błąd czujnika X22",
  sensor_x23: "Błąd czujnika X23",
  sensor_x21: "Błąd czujnika X21",
  sensor_x20: "Błąd czujnika X20",
  fan_2: "Błąd wentylatora 2",
  binding_active: "Trwa wiązanie",
  identify_active: "Trwa identyfikacja",
  unrecognized: "Nierozpoznany błąd",
};

// Same enum as sensor.py; the numeric diagnostic entity is disabled by default.
const ERROR_CODES = { none: 0, unspecified: 1, emergency_stop: 2, supply_fan: 3,
  sensor_x22: 4, sensor_x23: 5, sensor_x21: 6, sensor_x20: 7, fan_2: 8,
  binding_active: 254, identify_active: 255 };

const MODEL_PROFILES = {
  maistair: {
    label: "MaistAir",
    image: "maistair.png",
    layout: {
      outdoor: { x: 71.5, y: 24.7 },
      supply: { x: 28.3, y: 87.3 },
      exhaust: { x: 70.1, y: 56.2 },
      indoor: { x: 26.3, y: 9.9 },
      mode: { x: 93.0, y: 8.1 },
      bypass: { x: 94.3, y: 92.7 },
    },
  },
  ministair: {
    label: "MinistAir",
    image: "ministair.png",
    layout: {
      outdoor: { x: 41.0, y: 11.6 },
      supply: { x: 33.1, y: 30.6 },
      exhaust: { x: 60.6, y: 9.1 },
      indoor: { x: 66.2, y: 34.3 },
      mode: { x: 92.2, y: 7.6 },
      bypass: { x: 71.1, y: 82.9 },
    },
  },
  slimair: {
    label: "SlimAir",
    image: "slimair.png",
    layout: {
      outdoor: { x: 7.6, y: 73.9 },
      supply: { x: 93.4, y: 26.9 },
      exhaust: { x: 7.3, y: 25.0 },
      indoor: { x: 93.4, y: 75.6 },
      mode: { x: 92.7, y: 8.0 },
      bypass: { x: 94.8, y: 93.5 },
    },
  },
  boxair: {
    label: "BoxAir",
    image: "boxair.png",
    layout: {
      outdoor: { x: 8.3, y: 25.9 },
      supply: { x: 92.4, y: 21.3 },
      exhaust: { x: 8.0, y: 80.2 },
      indoor: { x: 92.4, y: 76.2 },
      mode: { x: 91.7, y: 44.0 },
      bypass: { x: 91.7, y: 54.8 },
    },
  },
  flatair: {
    label: "FlatAir",
    image: "flatair.png",
    layout: {
      outdoor: { x: 12.8, y: 18.6 },
      supply: { x: 90.2, y: 77.8 },
      exhaust: { x: 12.4, y: 77.2 },
      indoor: { x: 90.6, y: 17.9 },
      mode: { x: 90.9, y: 44.9 },
      bypass: { x: 90.9, y: 55.4 },
    },
  },
  premair: {
    label: "PremAir",
    image: "premair.png",
    layout: {
      outdoor: { x: 68.0, y: 26.9 },
      supply: { x: 49.5, y: 29.1 },
      exhaust: { x: 30.9, y: 30.2 },
      indoor: { x: 50.1, y: 9.2 },
      mode: { x: 90.6, y: 8.9 },
      bypass: { x: 91.7, y: 90.5 },
    },
  },
};

class AlnorVentilationPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._loaded = false;
    this._devices = [];
    this._selectedDeviceId = null;
    this._entityByKey = {};
    this._editMode = false;
    this._selectedModel = "slimair";
    this._layout = this._defaultLayout();
    this._selectedLayoutKey = "outdoor";
    this._layoutMessage = "";
    this._showResetConfirm = false;
    this._timedDrafts = {};
  }

  set hass(value) {
    this._hass = value;
    if (!this._loaded) this._loadRegistry();
    else this._render();
  }

  set narrow(value) { this._narrow = value; }
  set route(value) { this._route = value; }
  set panel(value) { this._panel = value; }

  connectedCallback() {
    clearInterval(this._registryTimer);
    this._registryTimer = setInterval(() => this._loadRegistry(), 15000);
    if (this._hass) this._loadRegistry();
  }

  disconnectedCallback() {
    clearInterval(this._registryTimer);
  }

  _sensorCards(device) {
    if (!device?.via_device_id) return "";
    const models = ["HRQ-SENS-I-CO2", "HRQ-SENS-CO2", "HRQ-SENS-RH", "VMI-02MC02", "VMS-02C05", "VMS-02HB04"];
    const labels = { co2: "CO₂", humidity: "Wilgotność", temperature: "Temperatura", dew_point: "Punkt rosy", ventilation_demand: "Zapotrzebowanie na wentylację" };
    const escape = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
    const sensors = (this._allDevices || []).filter((item) => item.manufacturer === "Alnor" && item.via_device_id === device.via_device_id && models.includes(item.model));
    if (!sensors.length) return "";
    return `<section class="sensor-section" aria-label="Czujniki"><h2>Czujniki</h2><div class="sensor-grid">${sensors.map((sensor) => {
      const entities = (this._allEntities || []).filter((entity) => entity.device_id === sensor.id && entity.platform === "alnor_brdg_discovery" && entity.entity_id.startsWith("sensor.") && !entity.disabled_by && !entity.hidden_by && !entity.entity_category);
      const rows = entities.map((entity) => {
        const state = this._hass.states[entity.entity_id];
        const key = Object.keys(labels).find((key) => String(entity.unique_id).endsWith(`_${key}`));
        const label = entity.name || labels[key] || entity.original_name || state?.attributes.friendly_name || "Pomiar";
        const value = !state || ["unknown", "unavailable"].includes(state.state) ? "Brak odczytu" : `${state.state}${state.attributes.unit_of_measurement ? ` ${state.attributes.unit_of_measurement}` : ""}`;
        return `<div class="row"><span>${escapeHtml(label)}</span><span class="value">${escapeHtml(value)}</span></div>`;
      }).join("");
      return `<article class="card section sensor-card"><h3>${escapeHtml(sensor.name_by_user || sensor.name || sensor.model)}</h3><div class="sensor-model">${escapeHtml(sensor.model)}</div>${rows || '<p>Brak aktywnych pomiarów.</p>'}</article>`;
    }).join("")}</div></section>`;
  }

  _storagePrefix() {
    return `alnor_vmd_visual_${this._selectedDeviceId || "default"}`;
  }

  _modelStorageKey() {
    return `${this._storagePrefix()}_model_v1`;
  }

  _layoutStorageKey(model = this._selectedModel) {
    return `${this._storagePrefix()}_layout_${model}_v4`;
  }

  _loadSelectedModel() {
    try {
      const model = localStorage.getItem(this._modelStorageKey());
      return MODEL_PROFILES[model] ? model : "slimair";
    } catch (_) {
      return "slimair";
    }
  }

  _saveSelectedModel() {
    try { localStorage.setItem(this._modelStorageKey(), this._selectedModel); } catch (_) {}
  }

  _defaultLayout(model = this._selectedModel) {
    const profile = MODEL_PROFILES[model] || MODEL_PROFILES.slimair;
    return JSON.parse(JSON.stringify(profile.layout));
  }

  _loadLayout(model = this._selectedModel) {
    try {
      const raw = localStorage.getItem(this._layoutStorageKey(model));
      return raw ? { ...this._defaultLayout(model), ...JSON.parse(raw) } : this._defaultLayout(model);
    } catch (_) {
      return this._defaultLayout(model);
    }
  }

  _saveLayout() {
    try { localStorage.setItem(this._layoutStorageKey(), JSON.stringify(this._layout)); } catch (_) {}
  }

  _resetLayout() {
    this._layout = this._defaultLayout();
    this._saveLayout();
    this._render();
  }

  _layoutStyle(key) {
    const pos = this._layout[key] || this._defaultLayout()[key];
    return `left:${pos.x}%;top:${pos.y}%;`;
  }

  _layoutJson() {
    return JSON.stringify(this._layout, null, 2);
  }

  _refreshLayoutEditor() {
    if (!this._editMode) return;
    const key = this._selectedLayoutKey || "outdoor";
    const pos = this._layout[key] || { x: 0, y: 0 };
    const selected = this.shadowRoot.querySelector('[data-selected-element]');
    const xField = this.shadowRoot.querySelector('[data-coordinate-x]');
    const yField = this.shadowRoot.querySelector('[data-coordinate-y]');
    const jsonField = this.shadowRoot.querySelector('[data-layout-json]');
    const message = this.shadowRoot.querySelector('[data-layout-message]');
    if (selected) selected.textContent = key;
    if (xField) xField.value = Number(pos.x).toFixed(1);
    if (yField) yField.value = Number(pos.y).toFixed(1);
    if (jsonField) jsonField.value = this._layoutJson();
    if (message) message.textContent = this._layoutMessage || "";
  }

  async _copyLayout() {
    const text = this._layoutJson();
    try {
      await navigator.clipboard.writeText(text);
      this._layoutMessage = "Skopiowano współrzędne do schowka.";
    } catch (_) {
      const field = this.shadowRoot.querySelector('[data-layout-json]');
      if (field) { field.focus(); field.select(); }
      this._layoutMessage = "Zaznaczono tekst — skopiuj go ręcznie.";
    }
    this._refreshLayoutEditor();
  }

  _importLayout() {
    const field = this.shadowRoot.querySelector('[data-layout-json]');
    if (!field) return;
    try {
      const parsed = JSON.parse(field.value);
      const required = ["outdoor", "supply", "exhaust", "indoor", "mode", "bypass"];
      const next = this._defaultLayout();
      for (const key of required) {
        if (!parsed[key] || !Number.isFinite(Number(parsed[key].x)) || !Number.isFinite(Number(parsed[key].y))) {
          throw new Error(`Brak poprawnych współrzędnych dla: ${key}`);
        }
        next[key] = {
          x: Math.max(2, Math.min(98, Math.round(Number(parsed[key].x) * 10) / 10)),
          y: Math.max(3, Math.min(97, Math.round(Number(parsed[key].y) * 10) / 10)),
        };
      }
      this._layout = next;
      this._layoutMessage = "Układ zaimportowany. Kliknij „Zapisz układ”, aby go zachować.";
      this._render();
    } catch (err) {
      this._layoutMessage = `Nie udało się zaimportować: ${err.message || err}`;
      this._refreshLayoutEditor();
    }
  }

  _enableDragging() {
    const visual = this.shadowRoot.querySelector('.visual');
    if (!visual || !this._editMode) return;
    this.shadowRoot.querySelectorAll('.tag[data-layout-key]').forEach((tag) => {
      tag.onpointerdown = (ev) => {
        ev.preventDefault();
        tag.setPointerCapture(ev.pointerId);
        const key = tag.dataset.layoutKey;
        this._selectedLayoutKey = key;
        this._layoutMessage = "";
        this._refreshLayoutEditor();
        const move = (e) => {
          const rect = visual.getBoundingClientRect();
          let x = ((e.clientX - rect.left) / rect.width) * 100;
          let y = ((e.clientY - rect.top) / rect.height) * 100;
          x = Math.max(2, Math.min(98, x));
          y = Math.max(3, Math.min(97, y));
          this._layout[key] = { x: Math.round(x * 10) / 10, y: Math.round(y * 10) / 10 };
          tag.style.left = `${this._layout[key].x}%`;
          tag.style.top = `${this._layout[key].y}%`;
          this._refreshLayoutEditor();
        };
        const up = () => {
          tag.removeEventListener('pointermove', move);
          tag.removeEventListener('pointerup', up);
          tag.removeEventListener('pointercancel', up);
        };
        tag.addEventListener('pointermove', move);
        tag.addEventListener('pointerup', up);
        tag.addEventListener('pointercancel', up);
      };
    });
  }

  async _loadRegistry() {
    if (!this._hass || this._loading) return;
    this._loading = true;
    try {
      const [devices, entities] = await Promise.all([
        this._hass.callWS({ type: "config/device_registry/list" }),
        this._hass.callWS({ type: "config/entity_registry/list" }),
      ]);
      this._allDevices = devices;
      this._devices = devices.filter((d) =>
        d.manufacturer === "Alnor" && (String(d.model || "").startsWith("VMD-") || ["Rekuperator", "Rekuperator prod. do 2022"].includes(d.model))
      );
      this._allEntities = entities;
      const previousDevice = this._selectedDeviceId;
      this._selectedDeviceId = this._devices.some((d) => d.id === previousDevice) ? previousDevice : this._devices[0]?.id || null;
      this._buildEntityMap(!this._loaded || previousDevice !== this._selectedDeviceId);
      this._error = null;
      this._loaded = true;
    } catch (err) {
      this._error = String(err);
    } finally {
      this._loading = false;
      this._render();
    }
  }

  _buildEntityMap(resetLayout = true) {
    this._entityByKey = {};
    if (!this._selectedDeviceId) return;
    if (resetLayout) {
      this._editMode = false;
      this._selectedModel = this._loadSelectedModel();
      this._layout = this._loadLayout();
    }
    const keys = Object.values(ENTITY_KEYS).sort((a, b) => b.length - a.length);
    for (const ent of this._allEntities || []) {
      if (ent.device_id !== this._selectedDeviceId) continue;
      const uniqueId = String(ent.unique_id || "");
      const key = keys.find((candidate) => uniqueId.endsWith(`_${candidate}`));
      if (key) this._entityByKey[key] = ent.entity_id;
    }
  }

  _changeModel(model) {
    if (!MODEL_PROFILES[model]) return;
    this._selectedModel = model;
    this._saveSelectedModel();
    this._layout = this._loadLayout(model);
    this._editMode = false;
    this._render();
  }

  _entity(key) { return this._entityByKey[key]; }
  _state(name) {
    const id = this._entity(name);
    return id ? this._hass.states[id] : undefined;
  }
  _display(name, fallback = "—") {
    const st = this._state(name);
    if (!st || ["unknown", "unavailable"].includes(st.state)) return fallback;
    const unit = st.attributes.unit_of_measurement || "";
    return escapeHtml(`${st.state}${unit ? ` ${unit}` : ""}`);
  }

  _validState(name) {
    const st = this._state(name)?.state;
    return st && !["unknown", "unavailable", "none", ""].includes(String(st).toLowerCase()) ? st : null;
  }

  _displayedMode() {
    const requested = this._validState(ENTITY_KEYS.requestedMode);
    const actual = this._validState(ENTITY_KEYS.actualMode);
    // Timed commands do not write 41500; its cached requested mode may be stale.
    if (["low_temporary", "medium_temporary", "high_temporary"].includes(actual)) return actual;
    return requested || actual || null;
  }

  _timedDraft() {
    return this._timedDrafts[this._selectedDeviceId] ||= {mode: "medium", duration: "30", message: "", busy: false};
  }

  async _startTimedMode() {
    const draft = this._timedDraft();
    const entity = this._entity(ENTITY_KEYS.requestedMode);
    if (draft.busy || !entity || [undefined, "unknown", "unavailable"].includes(this._hass.states[entity]?.state)) return;
    const duration = Number(draft.duration);
    const max = draft.mode === "low" ? 255 : 1080;
    if (!["low", "medium", "high"].includes(draft.mode) || !Number.isInteger(duration) || duration < 1 || duration > max) {
      draft.message = `Wpisz liczbę całkowitą od 1 do ${max}.`; this._render(); return;
    }
    draft.busy = true; draft.message = ""; this._render();
    try {
      await this._hass.callService("alnor_brdg_discovery", "set_timed_speed", {entity_id: entity, mode: draft.mode, duration});
      draft.message = "Wysłano polecenie. Sprawdź aktualny tryb i pozostały czas odczytane z rekuperatora.";
    } catch (_) {
      draft.message = "Nie udało się wykonać całego polecenia. Sprawdź stan rekuperatora — zapis czasu mógł już zostać wykonany.";
    } finally { draft.busy = false; this._render(); }
  }

  _displayMapped(key, labels, fallback = "—") {
    const state = this._validState(key);
    return escapeHtml(state ? (labels[state] || state) : fallback);
  }

  _fanDisplay(fanKey, flowKey) {
    const fan = Number(this._state(fanKey)?.state);
    const flow = Number(this._state(flowKey)?.state);
    if (Number.isFinite(fan) && fan > 0 && Number.isFinite(flow) && flow > 0) {
      return this._display(flowKey);
    }
    return this._display(fanKey);
  }

  _errorPresentation() {
    const raw = this._state(ENTITY_KEYS.errorCode)?.state;
    const description = this._state(ENTITY_KEYS.errorDescription)?.state;
    const fault = this._state(ENTITY_KEYS.fault)?.state === "on";
    const code = /^\d+$/.test(String(raw)) ? Number(raw) : ERROR_CODES[description];
    if (code === 0 && !fault) return { text: "0 - brak błędów", css: "ok" };
    if (code !== undefined && code !== 0) {
      const key = Object.keys(ERROR_CODES).find(key => ERROR_CODES[key] === code);
      return { text: `${code} — ${ERROR_LABELS[key] || "Nierozpoznany błąd"}`, css: "alarm" };
    }
    if (fault || description === "unrecognized") return { text: "Błąd — szczegóły niedostępne", css: "alarm" };
    return { text: "Brak odczytu", css: "" };
  }

  async _selectOption(entityId, option) {
    if (!entityId) return;
    await this._hass.callService("select", "select_option", { entity_id: entityId, option });
  }

  async _press(entityId) {
    if (!entityId) return;
    await this._hass.callService("button", "press", { entity_id: entityId });
  }

  _render() {
    if (!this.shadowRoot || !this._hass) return;
    const device = this._devices.find((d) => d.id === this._selectedDeviceId);
    const profile = MODEL_PROFILES[this._selectedModel] || MODEL_PROFILES.slimair;
    const modeId = this._entity(ENTITY_KEYS.requestedMode);
    const bypassId = this._entity(ENTITY_KEYS.bypassMode);
    const displayedMode = this._displayedMode();
    const highlightedMode = ({low_temporary:"low", medium_temporary:"medium", high_temporary:"high"})[displayedMode] || displayedMode;
    const timed = this._timedDraft();
    const actualMode = this._validState(ENTITY_KEYS.actualMode);
    const isTimed = ["low_temporary", "medium_temporary", "high_temporary"].includes(actualMode);
    const remaining = this._validState(ENTITY_KEYS.timerRemaining);
    const activeTimer = isTimed && remaining !== null && Number.isFinite(Number(remaining)) && Number(remaining) > 0;
    const timedAvailable = modeId && ![undefined, "unknown", "unavailable"].includes(this._state(ENTITY_KEYS.requestedMode)?.state);
    const resetId = this._entity(ENTITY_KEYS.resetFilter);
    const rfError = this._state(ENTITY_KEYS.rfError)?.state === "on";
    const defrostActive = this._state(ENTITY_KEYS.defrost)?.state === "on";
    const error = this._errorPresentation();

    this.shadowRoot.innerHTML = `
      <style>
        :host { display:block; min-height:100%; background:var(--primary-background-color); color:var(--primary-text-color); }
        * { box-sizing:border-box; }
        .page { max-width:1450px; margin:0 auto; padding:24px; }
        .mobile-nav { display:none; }
        .head { display:flex; align-items:flex-start; justify-content:space-between; gap:16px; margin-bottom:16px; }
        .head-actions { display:flex; gap:8px; align-items:flex-end; flex-wrap:wrap; justify-content:flex-end; }
        .selector-group { display:flex; flex-direction:column; gap:5px; min-width:180px; }
        .selector-group label { font-size:12px; color:var(--secondary-text-color); }
        h1 { margin:0; font-size:28px; }
        select { background:var(--card-background-color); color:var(--primary-text-color); border:1px solid var(--divider-color); padding:10px 14px; border-radius:10px; min-height:42px; }
        .grid { display:grid; grid-template-columns:minmax(0,2fr) minmax(300px,1fr); gap:18px; }
        .visual-column { min-width:0; display:flex; flex-direction:column; gap:12px; }
        .card { background:var(--card-background-color); border-radius:18px; box-shadow:var(--ha-card-box-shadow); overflow:hidden; }
        .visual { position:relative; min-height:520px; aspect-ratio:8 / 5; background:var(--card-background-color); }
        .visual.editing { outline:2px dashed var(--primary-color); outline-offset:-8px; background-image:linear-gradient(rgba(255,255,255,.035) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.035) 1px,transparent 1px); background-size:25px 25px; }
        .visual img { position:absolute; inset:0; width:100%; height:100%; object-fit:contain; display:block; pointer-events:none; }
        .tag { position:absolute; transform:translate(-50%,-50%); padding:7px 10px; border-radius:9px; background:rgba(7,12,17,.82); color:#fff; font-weight:700; white-space:nowrap; border:1px solid rgba(255,255,255,.14); backdrop-filter:blur(5px); }
        .tag.editable { cursor:grab; user-select:none; touch-action:none; box-shadow:0 0 0 2px var(--primary-color); }
        .tag.editable:active { cursor:grabbing; }
        .tag small { display:block; color:#a9c3d3; font-size:11px; font-weight:500; }
        .side { display:flex; flex-direction:column; gap:18px; }
        .section { padding:18px; }
        .section h2 { margin:0 0 14px; font-size:19px; }
        .sensor-section { margin-top:24px; }
        .sensor-section > h2 { font-size:21px; margin:0 0 14px; }
        .sensor-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,270px),1fr)); gap:18px; }
        .sensor-card { min-width:0; }
        .sensor-card h3 { margin:0 0 6px; font-size:18px; overflow-wrap:anywhere; }
        .sensor-model { color:var(--secondary-text-color); font-size:12px; margin-bottom:12px; }
        .sensor-card .row { overflow-wrap:anywhere; }
        .modes { display:grid; grid-template-columns:repeat(3,1fr); gap:9px; }
        button, .action-button { border:0; border-radius:11px; padding:12px 10px; cursor:pointer; background:var(--secondary-background-color); color:var(--primary-text-color); font-weight:650; }
        .action-button { display:inline-flex; align-items:center; text-decoration:none; line-height:normal; }
        .head-actions button, .head-actions .action-button { font:650 13px var(--ha-font-family-body, Roboto, sans-serif); }
        button:hover, .action-button:hover { filter:brightness(1.08); } button.active { background:var(--primary-color); color:var(--text-primary-color); }
        .row { display:flex; align-items:center; justify-content:space-between; gap:12px; padding:9px 0; border-bottom:1px solid var(--divider-color); }
        .row:last-child { border-bottom:0; }
        .value { font-weight:700; text-align:right; }
        .value.timed-active { background:var(--primary-color); color:var(--text-primary-color,#fff); padding:5px 9px; border-radius:8px; }
        .alarm { color:var(--error-color); } .ok { color:var(--success-color); }
        .bypass-controls { display:grid; grid-template-columns:repeat(3,1fr); gap:9px; }
        .timed-summary { margin-bottom:20px; }
        .timed-summary .row { padding:12px 0; min-height:24px; }
        .timed-controls { display:grid; gap:10px; }
        .timed-controls label { display:block; margin-top:8px; line-height:1.5; }
        .timed-controls input { box-sizing:border-box; width:100%; padding:10px; border:1px solid var(--divider-color); border-radius:8px; background:var(--card-background-color); color:var(--primary-text-color); font:inherit; }
        .timed-controls p { margin:0; font-size:13px; }
        button:disabled { opacity:.5; cursor:default; }
        .reset { width:100%; margin-top:12px; background:var(--warning-color); color:#111; }
        .modal-backdrop { position:fixed; inset:0; z-index:1000; display:grid; place-items:center; padding:20px; background:rgba(0,0,0,.62); }
        .confirm-modal { width:min(420px,100%); padding:22px; border-radius:16px; background:var(--card-background-color); color:var(--primary-text-color); border:1px solid var(--divider-color); box-shadow:0 18px 55px rgba(0,0,0,.45); }
        .confirm-modal h2 { margin:0 0 10px; font-size:21px; }
        .confirm-modal p { margin:0 0 20px; color:var(--secondary-text-color); }
        .confirm-actions { display:grid; grid-template-columns:1fr 1fr; gap:12px; }
        .confirm-actions .yes { background:var(--warning-color); color:#111; }
        .confirm-actions .no { background:var(--secondary-background-color); }
        .empty { padding:50px; text-align:center; }
        .layout-editor { padding:16px; }
        .layout-editor h2 { margin:0 0 12px; font-size:18px; }
        .coordinate-summary { display:grid; grid-template-columns:minmax(120px,1fr) 110px 110px; gap:10px; align-items:end; margin-bottom:12px; }
        .coordinate-box { display:flex; flex-direction:column; gap:5px; }
        .coordinate-box label { font-size:12px; color:var(--secondary-text-color); }
        .coordinate-box input, .layout-editor textarea { width:100%; border:1px solid var(--divider-color); border-radius:9px; background:var(--secondary-background-color); color:var(--primary-text-color); padding:9px 10px; font:inherit; }
        .layout-editor textarea { min-height:180px; resize:vertical; font-family:ui-monospace,SFMono-Regular,Consolas,monospace; font-size:12px; }
        .editor-actions { display:flex; flex-wrap:wrap; gap:8px; margin-top:10px; }
        .editor-message { min-height:20px; margin-top:8px; color:var(--secondary-text-color); font-size:13px; }
        @media (max-width:900px) {
          .mobile-nav { position:sticky; top:0; z-index:50; display:flex; align-items:center; gap:8px; margin:-12px -12px 12px; padding:calc(8px + env(safe-area-inset-top)) 10px 8px; background:var(--app-header-background-color, var(--card-background-color)); border-bottom:1px solid var(--divider-color); box-shadow:0 2px 8px rgba(0,0,0,.25); }
          .mobile-nav button { width:44px; height:44px; padding:0; display:grid; place-items:center; border-radius:50%; font-size:25px; background:transparent; }
          .mobile-nav .mobile-title { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:17px; font-weight:700; }
          .grid { grid-template-columns:1fr; }
          .visual { min-height:390px; aspect-ratio:auto; }
          .page { padding:12px; }
          .head h1 { font-size:22px; }
          .head { flex-direction:column; }
          .head-actions { width:100%; justify-content:flex-start; align-items:stretch; }
          .selector-group { flex:1 1 170px; }
          .coordinate-summary { grid-template-columns:1fr 1fr; }
          .coordinate-summary .selected-element { grid-column:1 / -1; }
        }
      </style>
      <div class="page">
        <div class="mobile-nav">
          <button type="button" data-mobile-menu aria-label="Otwórz menu">☰</button>
          <button type="button" data-mobile-back aria-label="Wróć">←</button>
          <div class="mobile-title">Alnor wentylacja</div>
        </div>
        <div class="head">
          <div><h1>Alnor — wizualizacja rekuperatora</h1><div>${device ? escapeHtml(`${device.name_by_user || device.name} • ${device.model}`) : ""}</div></div>
          <div class="head-actions">
            ${this._hass.user?.is_admin ? '<a class="action-button" href="/alnor-binding">Dodaj urządzenie</a>' : ''}
            <div class="selector-group">
              <label for="model-select">Model rekuperatora</label>
              <select id="model-select" class="model">${Object.entries(MODEL_PROFILES).map(([key, item]) => `<option value="${key}" ${key===this._selectedModel?'selected':''}>${item.label}</option>`).join('')}</select>
            </div>
            ${this._devices.length > 1 ? `<div class="selector-group"><label for="device-select">Rekuperator</label><select id="device-select" class="device">${this._devices.map(d => `<option value="${escapeHtml(d.id)}" ${d.id===this._selectedDeviceId?'selected':''}>${escapeHtml(d.name_by_user || d.name)}</option>`).join('')}</select></div>` : ''}
            ${this._editMode ? `<button data-save-layout>Zapisz układ</button><button data-reset-layout>Przywróć układ modelu</button>` : `<button data-edit-layout>Edytuj układ</button>`}
          </div>
        </div>
        ${this._showResetConfirm ? `
        <div class="modal-backdrop" data-reset-modal role="dialog" aria-modal="true" aria-labelledby="filter-reset-title">
          <div class="confirm-modal">
            <h2 id="filter-reset-title">Reset licznika filtrów</h2>
            <p>Czy chcesz zresetować licznik filtrów?</p>
            <div class="confirm-actions">
              <button type="button" class="yes" data-reset-yes>Tak</button>
              <button type="button" class="no" data-reset-no>Nie</button>
            </div>
          </div>
        </div>` : ''}
        ${this._error ? `<div class="card empty">Błąd: ${this._error}</div>` : !device ? `<div class="card empty">Nie znaleziono rekuperatora w integracji Alnor.</div>` : `
        <div class="grid">
          <div class="visual-column">
          <div class="card visual ${this._editMode ? 'editing' : ''}">
            <img src="/alnor_frontend_static/images/${profile.image}?v=1.8.0" alt="${profile.label}">
            <div class="tag outdoor ${this._editMode ? 'editable' : ''}" data-layout-key="outdoor" style="${this._layoutStyle('outdoor')}"><small>Zewnętrzna</small>${this._display(ENTITY_KEYS.outdoorTemp)}</div>
            <div class="tag supply ${this._editMode ? 'editable' : ''}" data-layout-key="supply" style="${this._layoutStyle('supply')}"><small>Nawiew</small>${this._display(ENTITY_KEYS.supplyTemp)}</div>
            <div class="tag exhaust ${this._editMode ? 'editable' : ''}" data-layout-key="exhaust" style="${this._layoutStyle('exhaust')}"><small>Wywiew</small>${this._display(ENTITY_KEYS.exhaustTemp)}</div>
            <div class="tag indoor ${this._editMode ? 'editable' : ''}" data-layout-key="indoor" style="${this._layoutStyle('indoor')}"><small>Wewnętrzna</small>${this._display(ENTITY_KEYS.indoorTemp)}</div>
            <div class="tag mode ${this._editMode ? 'editable' : ''}" data-layout-key="mode" style="${this._layoutStyle('mode')}"><small>Aktualny tryb</small>${this._displayMapped(ENTITY_KEYS.actualMode, MODE_LABELS)}</div>
            <div class="tag bypass ${this._editMode ? 'editable' : ''}" data-layout-key="bypass" style="${this._layoutStyle('bypass')}"><small>Bypass</small>${this._display(ENTITY_KEYS.bypassPosition)}</div>
          </div>
          </div>
          <div class="side">
            <div class="card section"><h2>Tryb pracy</h2><div class="modes">${["off","away","low","medium","high","auto","boost"].map(mode => `<button data-mode="${mode}" class="${highlightedMode===mode?'active':''}">${MODE_LABELS[mode]}</button>`).join('')}</div></div>
            <div class="card section">
              <h2>Stan jednostki</h2>
              <div class="row"><span>Nawiew</span><span class="value">${this._fanDisplay(ENTITY_KEYS.supplyFan, ENTITY_KEYS.supplyFlow)}</span></div>
              <div class="row"><span>Wywiew</span><span class="value">${this._fanDisplay(ENTITY_KEYS.exhaustFan, ENTITY_KEYS.exhaustFlow)}</span></div>
              <div class="row"><span>Nagrzewnica wstępna</span><span class="value">${this._display(ENTITY_KEYS.preheater, "Niedostępna")}</span></div>
              <div class="row"><span>Odszranianie</span><span class="value ${defrostActive?'alarm':''}">${defrostActive?'AKTYWNE':'Nieaktywne'}</span></div>
              <div class="row"><span>CO₂</span><span class="value">${this._display(ENTITY_KEYS.co2)}</span></div>
              <div class="row"><span>Wilgotność wewnętrzna</span><span class="value">${this._display(ENTITY_KEYS.indoorHumidity, "Brak odczytu")}</span></div>
              <div class="row"><span>Filtr</span><span class="value">${this._display(ENTITY_KEYS.filterDays)}</span></div>
              <div class="row"><span>Kod błędu</span><span class="value ${error.css}">${error.text}</span></div>
              <div class="row"><span>Komunikacja RF</span><span class="value ${rfError?'alarm':'ok'}">${rfError?'Błąd':'OK'}</span></div>
              <button class="reset" data-reset>Reset licznika filtra</button>
            </div>
            <div class="card section"><h2>Bypass</h2><div class="bypass-controls">${["closed","open","auto"].map(mode => `<button data-bypass="${mode}" class="${this._state(ENTITY_KEYS.bypassMode)?.state===mode?'active':''}">${BYPASS_LABELS[mode]}</button>`).join('')}</div></div>
            <div class="card section"><h2>Tryb czasowy</h2>
              <div class="timed-summary"><div class="row"><span>Aktualny tryb</span><span class="value ${isTimed ? 'timed-active' : ''}">${this._displayMapped(ENTITY_KEYS.actualMode, MODE_LABELS)}</span></div>
              <div class="row"><span>Pozostały czas</span><span class="value ${activeTimer ? 'timed-active' : ''}">${isTimed ? this._display(ENTITY_KEYS.timerRemaining, "Brak odczytu") : "Nieaktywny"}</span></div></div>
              <div class="timed-controls">
                <label for="timed-mode">Bieg czasowy</label><select id="timed-mode" ${timed.busy ? "disabled" : ""}>${["low", "medium", "high"].map(mode => `<option value="${mode}" ${timed.mode === mode ? "selected" : ""}>${MODE_LABELS[mode]}</option>`).join("")}</select>
                <label for="timed-duration">${timed.mode === "low" ? "Czas — wartość rejestru (1–255)" : "Czas w minutach (1–1080)"}</label>
                <input id="timed-duration" type="number" min="1" max="${timed.mode === "low" ? 255 : 1080}" step="1" ${timed.busy ? "disabled" : ""}>
                ${timed.mode === "low" ? '<p>Jednostka czasu biegu niskiego wymaga potwierdzenia. Wartość jest wysyłana bez przeliczenia.</p>' : ''}
                <button data-timed-start ${timed.busy || !timedAvailable ? "disabled" : ""}>${timed.busy ? "Wysyłanie…" : "Uruchom bieg czasowy"}</button>
                ${!timedAvailable ? '<p>Sterowanie trybem rekuperatora jest niedostępne. Sprawdź połączenie i czy encja wyboru trybu jest włączona.</p>' : ''}
                <p role="status">${escapeHtml(timed.message)}</p>
              </div>
            </div>
          </div>
        </div>${this._sensorCards(device)}`}
      </div>`;

    const mobileMenu = this.shadowRoot.querySelector('[data-mobile-menu]');
    if (mobileMenu) mobileMenu.onclick = () => this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true }));
    const mobileBack = this.shadowRoot.querySelector('[data-mobile-back]');
    if (mobileBack) mobileBack.onclick = () => {
      if (window.history.length > 1) window.history.back();
      else { window.history.pushState(null, "", "/lovelace"); window.dispatchEvent(new Event("location-changed")); }
    };

    const modelSelect = this.shadowRoot.querySelector('select.model');
    if (modelSelect) modelSelect.onchange = (ev) => this._changeModel(ev.target.value);
    const edit = this.shadowRoot.querySelector('[data-edit-layout]');
    if (edit) edit.onclick = () => { this._editMode = true; this._render(); };
    const save = this.shadowRoot.querySelector('[data-save-layout]');
    if (save) save.onclick = () => { this._saveLayout(); this._editMode = false; this._render(); };
    const resetLayout = this.shadowRoot.querySelector('[data-reset-layout]');
    if (resetLayout) resetLayout.onclick = () => this._resetLayout();
    this._enableDragging();

    const deviceSelect = this.shadowRoot.querySelector('select.device');
    if (deviceSelect) deviceSelect.onchange = (ev) => { this._selectedDeviceId = ev.target.value; this._buildEntityMap(); this._render(); };
    this.shadowRoot.querySelectorAll('[data-mode]').forEach((el) => el.onclick = () => this._selectOption(modeId, el.dataset.mode));
    const timedMode = this.shadowRoot.querySelector('#timed-mode');
    if (timedMode) timedMode.onchange = ev => { timed.mode = ev.target.value; timed.message = ""; this._render(); };
    const timedDuration = this.shadowRoot.querySelector('#timed-duration');
    if (timedDuration) { timedDuration.value = timed.duration; timedDuration.oninput = ev => { timed.duration = ev.target.value; }; }
    const timedStart = this.shadowRoot.querySelector('[data-timed-start]');
    if (timedStart) timedStart.onclick = () => this._startTimedMode();
    this.shadowRoot.querySelectorAll('[data-bypass]').forEach((el) => el.onclick = () => this._selectOption(bypassId, el.dataset.bypass));
    const reset = this.shadowRoot.querySelector('[data-reset]');
    if (reset) reset.onclick = () => { this._showResetConfirm = true; this._render(); };
    const resetNo = this.shadowRoot.querySelector('[data-reset-no]');
    if (resetNo) resetNo.onclick = () => { this._showResetConfirm = false; this._render(); };
    const resetModal = this.shadowRoot.querySelector('[data-reset-modal]');
    if (resetModal) resetModal.onclick = (ev) => {
      if (ev.target === resetModal) { this._showResetConfirm = false; this._render(); }
    };
    const resetYes = this.shadowRoot.querySelector('[data-reset-yes]');
    if (resetYes) resetYes.onclick = async () => {
      this._showResetConfirm = false;
      this._render();
      await this._press(resetId);
    };
  }
}

if (!customElements.get("alnor-ventilation-panel")) {
  customElements.define("alnor-ventilation-panel", AlnorVentilationPanel);
}
