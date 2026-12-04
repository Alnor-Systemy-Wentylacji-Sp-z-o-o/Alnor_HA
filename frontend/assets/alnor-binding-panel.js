import {localize} from "./alnor-localize.js?v=1.9.76";

// Add model-specific instructions and optional images here.
// Image paths are relative to the integration's frontend directory.
const BINDING_GUIDES = {
  "VMS-02C05": {
    name: "guide.co2_surface",
    confirmation: "guide.confirmation",
    confirmationImage: "images/5 - CO2_natynkowy.gif",
    confirmationImageAlt: "guide.confirmation_alt",
    confirmationHint: "guide.success_hint",
    instructions: [
      {
        text: "guide.sensor_preparation",
        image: "images/3 - CO2-natynkowy.gif",
        alt: "guide.co2_preparation_alt",
      },
    ],
  },
  "VMD-02RPS66-2": {
    name: "ventilation.unit",
    instructions: [
      {
        text: "guide.unit_power",
        image: "images/2 - Reku-off.gif",
        alt: "guide.unit_power_alt",
      },
      {
        text: "guide.unit_led",
        image: "images/1 - Reku-z-diodą.gif",
        alt: "guide.unit_led_alt",
      },
    ],
  },
};
// These sensors use the same preparation and confirmation procedure.
for (const [model, name, preparationImage, confirmationImage] of [
  ["VMI-02MC02", "HRQ-SENS-I-CO2", "images/3 - CO2-podtynkowy.gif", "images/5 - CO2_podtynkowy.gif"],
  ["VMS-02HB04", "HRQ-SENS-RH", "images/4 - RH_natynkowy.gif", "images/6 - RH_natynkowy.gif"],
]) {
  const template = BINDING_GUIDES["VMS-02C05"];
  BINDING_GUIDES[model] = {
    ...template,
    name,
    confirmationImage,
    confirmationImageAlt: {key: "guide.sensor_confirmation_alt", params: {model: name}},
    instructions: template.instructions.map(item => ({
      ...item,
      image: preparationImage,
      alt: {key: "guide.sensor_preparation_alt", params: {model: name}},
    })),
  };
}
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));

class AlnorBindingPanel extends HTMLElement {
  _t(key, params) { return localize(this._hass, key, params); }

  constructor() {
    super();
    this.attachShadow({mode: "open"});
    this.step = 1;
    this.model = "VMD-02RPS66-2";
    this.uid = "";
    this.gateways = [];
    this.entities = [];
    this.message = "";
  }
  set hass(value) {
    this._hass = value;
    if (!this.loaded && !this.loading) this.load();
    this.render();
  }
  connectedCallback() { this.scheduleResult(); }
  disconnectedCallback() { clearTimeout(this.resultTimer); }
  resultStep() { return BINDING_GUIDES[this.model].confirmation ? 5 : 4; }
  updateBindingResult() {
    const attempt = this.bindingAttempt;
    if (!attempt || attempt.gateway !== this.gateway || this.step < 3) return;
    const status = this.state("binding_status");
    if (!status) return;
    const successful = ["outgoing_success", "incoming_success"].includes(status.state);
    if (!successful && !["unknown", "unavailable"].includes(status.state)) attempt.sawNonSuccess = true;
    // A success left over from the previous attempt must not finish this one.
    if (successful && (attempt.sawNonSuccess || status.state !== attempt.initialState ||
        (status.last_changed && status.last_changed !== attempt.initialChanged))) attempt.success = true;
    if (attempt.success && this.step === this.resultStep()) {
      this.resultDeadline = 0;
      clearTimeout(this.resultTimer);
    }
  }
  confirmDevice() {
    if (this.busy || this.step !== 4 || !BINDING_GUIDES[this.model].confirmation) return;
    this.step = 5;
    this.resultDeadline = Date.now() + 30000;
    this.message = "";
    this.scheduleResult();
    this.render();
  }
  waitingForResult() {
    this.updateBindingResult();
    return this.step === this.resultStep() && Date.now() < (this.resultDeadline || 0);
  }
  scheduleResult() {
    clearTimeout(this.resultTimer);
    if (this.waitingForResult()) {
      this.resultTimer = setTimeout(() => {
        this.render();
        this.scheduleResult();
      }, Math.min(1000, Math.max(0, this.resultDeadline - Date.now())));
    }
  }
  async load() {
    this.loading = true;
    try {
      const [devices, entities] = await Promise.all([
        this._hass.callWS({type: "config/device_registry/list"}),
        this._hass.callWS({type: "config/entity_registry/list"}),
      ]);
      this.gateways = devices.filter(d => (d.identifiers || []).some(([domain, id]) => domain === "alnor_brdg_discovery" && id.startsWith("brdg_")));
      this.entities = entities;
      this.devices = devices;
      const requestedGateway = new URLSearchParams(window.location.search).get("gateway");
      if (requestedGateway) {
        this.gateway = this.gateways.find(d => (d.identifiers || []).some(
          ([domain, id]) => domain === "alnor_brdg_discovery" && id === `brdg_${requestedGateway}`
        ))?.id;
        if (!this.gateway) this.message = {key: "binding.gateway_missing"};
      } else {
        this.gateway = this.gateway || this.gateways[0]?.id;
      }
      this.loaded = true;
    } catch (error) { this.message = {key: "binding.load_failed", params: {error: error.message || error}}; }
    finally { this.loading = false; this.render(); }
  }
  entity(key) {
    return this.entities.find(e => e.device_id === this.gateway && e.platform === "alnor_brdg_discovery" && !e.disabled_by && String(e.unique_id).endsWith(`_hub_${key}`))?.entity_id;
  }
  state(key) { return this._hass?.states[this.entity(key)]; }
  freeUids() { return this.state("binding_uid_select")?.attributes.options || []; }
  sensorBindingBlocked() {
    if (!BINDING_GUIDES[this.model].confirmation) return false;
    const children = new Set((this.devices || []).filter(d => d.via_device_id === this.gateway).map(d => d.id));
    return this.entities.some(e => children.has(e.device_id) && e.platform === "alnor_brdg_discovery" && (
      (String(e.unique_id).endsWith("_error_code") && this._hass.states[e.entity_id]?.state === "254") ||
      (String(e.unique_id).endsWith("_error_description") && this._hass.states[e.entity_id]?.state === "binding_active")
    ));
  }
  available(key) {
    const id = this.entity(key);
    const s = this.state(key);
    // Buttons store the last press time; "unknown" means never pressed.
    return Boolean(s && s.state !== "unavailable" && (id.startsWith("button.") || s.state !== "unknown"));
  }
  bindingFinished() {
    return ["outgoing_success", "incoming_success", "no_response", "incompatible",
      "device_list_full", "invalid_uid", "failed_104", "failed_105", "aborted",
      "failed_201"].includes(this.state("binding_status")?.state);
  }
  async start() {
    if (this.busy || this.step !== 3) return;
    if (this.sensorBindingBlocked()) { this.render(); return; }
    if (!this.freeUids().includes(this.uid)) { this.message = {key: "binding.uid_taken"}; this.step = 2; this.render(); return; }
    this.busy = true;
    this.message = "";
    this.render();
    try {
      const options = this.state("binding_model")?.attributes.options || [];
      const option = options.includes(this.model.toLowerCase()) ? this.model.toLowerCase() : this.model;
      await this._hass.callService("select", "select_option", {entity_id: this.entity("binding_model"), option});
      await this._hass.callService("select", "select_option", {entity_id: this.entity("binding_uid_select"), option: this.uid});
      this.bindingAttempt = {gateway: this.gateway, initialState: this.state("binding_status")?.state,
        initialChanged: this.state("binding_status")?.last_changed, success: false, sawNonSuccess: false};
      await this._hass.callService("button", "press", {entity_id: this.entity("start_binding")});
      this.step = 4;
      this.resultDeadline = BINDING_GUIDES[this.model].confirmation ? 0 : Date.now() + 30000;
      this.scheduleResult();
      this.message = BINDING_GUIDES[this.model].confirmation
        ? ""
        : {key: "binding.sent"};
    } catch (error) { this.bindingAttempt = null; this.message = {key: "binding.start_failed", params: {error: error.message || error}}; }
    finally { this.busy = false; this.render(); }
  }
  async abort() {
    if (this.busy || !this.available("abort_binding")) return;
    this.busy = true; this.render();
    try {
      await this._hass.callService("button", "press", {entity_id: this.entity("abort_binding")});
      clearTimeout(this.resultTimer);
      this.bindingAttempt = null;
      this.resultDeadline = 0;
      this.step = 2; this.message = {key: "binding.aborted"};
    } catch (error) { this.message = {key: "binding.abort_failed", params: {error: error.message || error}}; }
    finally { this.busy = false; this.render(); }
  }
  render() {
    if (!this._hass) return;
    const source = BINDING_GUIDES[this.model];
    const guide = {...source, name: this._t(source.name),
      confirmation: this._t(source.confirmation), confirmationHint: this._t(source.confirmationHint),
      confirmationImageAlt: this._t(source.confirmationImageAlt),
      instructions: source.instructions.map(item => ({...item, text: this._t(item.text), alt: this._t(item.alt), caption: this._t(item.caption)}))};
    const confirming = this.step === 4 && Boolean(guide.confirmation);
    const result = this.step === this.resultStep();
    const steps = [this._t("binding.step_model"), this._t("binding.step_uid"), this._t("binding.step_preparation"), ...(guide.confirmation ? [this._t("binding.step_confirmation")] : []), this._t("binding.step_binding")];
    const titles = [this._t("binding.select_device"), this._t("binding.select_target"), this._t("binding.prepare"), ...(guide.confirmation ? [this._t("binding.confirm_title")] : []), this._t("binding.attempt")];
    const ids = this.freeUids();
    const ready = ["binding_model", "binding_uid_select", "start_binding"].every(key => this.available(key));
    const blocked = this.step < 4 && this.sensorBindingBlocked();
    const disabled = this.busy ? "disabled" : "";
    const waiting = this.waitingForResult();
    const remaining = Math.max(0, Math.min(30, Math.ceil(((this.resultDeadline || 0) - Date.now()) / 1000)));
    const currentSuccess = this.bindingAttempt ? this.bindingAttempt.gateway === this.gateway && this.bindingAttempt.success : ["outgoing_success", "incoming_success"].includes(this.state("binding_status")?.state);
    const finished = result && !waiting && (currentSuccess || this.bindingFinished());
    const success = finished && currentSuccess;
    const gatewayStatus = this.state("binding_status")?.state;
    const gatewayStatusLabel = ({idle:this._t("status.idle"),outgoing_waiting:this._t("status.outgoing_waiting"),incoming_waiting:this._t("status.incoming_waiting"),outgoing_success:this._t("status.success"),incoming_success:this._t("status.success"),no_response:this._t("status.no_response"),incompatible:this._t("status.incompatible"),device_list_full:this._t("status.device_list_full"),invalid_uid:this._t("status.invalid_uid"),aborted:this._t("status.aborted"),unknown:this._t("status.unknown"),unavailable:this._t("status.unavailable")})[gatewayStatus] || (gatewayStatus?.startsWith("failed_") ? this._t("status.failed", {code: gatewayStatus.slice(7)}) : this._t("status.unrecognized"));
    this.shadowRoot.innerHTML = `
      <style>
        :host{display:block;color:var(--primary-text-color);background:var(--primary-background-color);min-height:100vh;font:16px system-ui}
        main{max-width:760px;margin:auto;padding:28px 20px}header{display:flex;align-items:center;gap:16px}h1{font-size:26px}h2{font-size:22px}
        .steps{display:flex;gap:8px;flex-wrap:wrap;margin:24px 0}.steps span{padding:8px 12px;border-radius:20px;background:var(--secondary-background-color)}.steps .active{background:var(--primary-color);color:var(--text-primary-color,#fff)}
        article{background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:16px;padding:28px}label{display:block;margin:20px 0 8px}select{box-sizing:border-box;width:100%;padding:12px;background:var(--card-background-color);color:inherit;border:1px solid var(--divider-color);border-radius:8px;font:inherit}
        button{padding:12px 18px;border:0;border-radius:8px;cursor:pointer;font:inherit;background:var(--secondary-background-color);color:inherit}button.primary{background:var(--primary-color);color:var(--text-primary-color,#fff)}button:disabled{opacity:.45;cursor:default}footer{display:flex;gap:12px;justify-content:flex-end;margin-top:28px}li{margin:18px 0;line-height:1.6}img{max-width:100%;max-height:360px;border-radius:10px}.notice{line-height:1.6;padding:14px;background:var(--secondary-background-color);border-radius:8px}figcaption{font-size:14px}
        ol.unnumbered{list-style:none;padding-left:0}
        progress{display:block;width:100%;height:14px;accent-color:var(--primary-color)}
      </style><main><header><button id="menu" aria-label="${this._t("common.menu")}">☰</button><h1>${this._t("binding.title")}</h1></header>
      <nav class="steps" aria-label="${this._t("binding.steps")}">${steps.map((name,i) => `<span class="${this.step === i+1 ? "active" : ""}" ${this.step === i+1 ? 'aria-current="step"' : ''}>${i+1}. ${name}</span>`).join("")}</nav>
      <aside class="notice" role="status" aria-live="polite" aria-label="${this._t("binding.status_aria")}" style="margin-bottom:20px">
        <strong>${this._t("binding.status_prefix")} ${escapeHtml(gatewayStatusLabel)}</strong>
        <div>${this._t("binding.ha_reading")} <code>${escapeHtml(gatewayStatus || this._t("common.no_reading_lower"))}</code></div>
        <small>${this._t("binding.status_note")}</small>
      </aside>
      <article><h2>${titles[this.step-1]}</h2>
      ${this.step === 1 ? `<label for="gateway">${this._t("binding.gateway")}</label><select id="gateway">${this.gateways.map(d => `<option value="${escapeHtml(d.id)}" ${d.id===this.gateway?'selected':''}>${escapeHtml(d.name_by_user || d.name)}</option>`).join("")}</select><label for="model">${this._t("binding.model")}</label><select id="model">${Object.entries(BINDING_GUIDES).map(([key,g])=>`<option value="${key}" ${key === this.model ? "selected" : ""}>${escapeHtml(this._t(g.name))}</option>`).join("")}</select><p class="notice">${this._t("binding.choose_model")}</p>` : `<p><strong>${escapeHtml(guide.name)}</strong>${this.uid ? ` · UID ${escapeHtml(this.uid)}` : ""}</p>`}
      ${this.step === 2 ? `<label for="uid">${this._t("binding.free_uid")}</label><select id="uid"><option value="">${this._t("binding.choose_uid")}</option>${ids.map(id=>`<option value="${escapeHtml(id)}" ${id===this.uid?'selected':''}>${escapeHtml(id)}</option>`).join("")}</select><p class="notice">${this._t("binding.uid_note")}</p>` : ""}
      ${this.step === 3 ? `<ol class="${guide.confirmation ? 'unnumbered' : ''}">${guide.instructions.map(item=>`<li><p class="notice">${escapeHtml(item.text)}</p>${item.image ? `<figure><img src="/alnor_frontend_static/${escapeHtml(item.image)}" alt="${escapeHtml(item.alt || item.text)}">${item.caption ? `<figcaption>${escapeHtml(item.caption)}</figcaption>` : ""}</figure>` : ""}</li>`).join("")}</ol><p class="notice">${guide.confirmation ? this._t("binding.sensor_ready") : this._t("binding.unit_ready")}</p>` : ""}
      ${confirming ? `<p class="notice">${escapeHtml(guide.confirmation)}</p>${guide.confirmationImage ? `<figure><img src="/alnor_frontend_static/${escapeHtml(guide.confirmationImage)}" alt="${escapeHtml(guide.confirmationImageAlt || guide.confirmation)}"></figure>` : ""}${guide.confirmationHint ? `<p class="notice">${escapeHtml(guide.confirmationHint)}</p>` : ""}` : ""}
      ${waiting ? `<div class="notice"><p>${this._t("binding.waiting")}</p><p><strong>${this._t("binding.remaining", {remaining})}</strong></p><progress aria-label="${this._t("binding.progress_aria")}" max="30" value="${30 - remaining}"></progress></div>` : finished ? `<p class="notice">${success ? escapeHtml(this._t("binding.success", {uid: this.uid})) : this._t("binding.failed")}</p>` : this.message ? `<p class="notice" role="status">${escapeHtml(this._t(this.message))}</p>` : ""}
      ${blocked ? `<p class="notice" role="alert">${this._t("binding.sensor_blocked")}</p>` : ""}
      ${!ready && this.step < 4 ? `<p class="notice">${this.loading ? this._t("binding.loading") : this._t("binding.unavailable")}</p>` : ""}
      <footer>${this.step > 1 && this.step < 4 ? `<button id="back" ${disabled}>${this._t("common.back")}</button>` : ""}${this.step < 4 ? `<button class="primary" id="next" ${this.busy || blocked || !ready || (this.step===2 && !ids.includes(this.uid)) ? "disabled" : ""}>${this.busy ? this._t("common.sending") : this.step===3 ? (guide.confirmation ? this._t("common.done") : this._t("binding.next_bind")) : this._t("common.next")}</button>` : finished ? (success ? `<button id="new-device" ${disabled}>${this._t("binding.another")}</button><button class="primary" id="done" ${disabled}>${this._t("binding.finish")}</button>` : `<button id="return" ${disabled}>${this._t("binding.retry")}</button>`) : ` ${confirming ? `<button class="primary" id="confirm" ${disabled}>${this._t("binding.confirm_done")}</button>` : ""}<button id="abort" ${this.busy || !this.available("abort_binding") ? "disabled" : ""}>${this._t("binding.abort")}</button>`}</footer></article></main>`;
    const on = (id, event, handler) => { const el=this.shadowRoot.getElementById(id); if(el) el[event]=handler; };
    on("menu", "onclick", ()=>this.dispatchEvent(new CustomEvent("hass-toggle-menu", {bubbles:true,composed:true})));
    on("gateway", "onchange", e=>{this.gateway=e.target.value;this.uid="";this.render();});
    on("model", "onchange", e=>{this.model=e.target.value;this.render();});
    on("uid", "onchange", e=>{this.uid=e.target.value;this.render();});
    on("back", "onclick", ()=>{this.step--;this.message="";this.render();});
    on("next", "onclick", ()=>{if(this.sensorBindingBlocked())return;if(this.step===3)this.start();else {this.step++;this.message="";this.render();}});
    on("confirm", "onclick", ()=>this.confirmDevice());
    on("abort", "onclick", ()=>this.abort());
    on("new-device", "onclick", ()=>{
      if(this.busy)return;
      clearTimeout(this.resultTimer);
      this.bindingAttempt=null;this.resultDeadline=0;this.step=1;this.uid="";this.message="";this.render();
    });
    on("done", "onclick", ()=>{
      if(this.busy)return;
      window.history.pushState(null, "", `/config/devices/device/${encodeURIComponent(this.gateway)}`);
      window.dispatchEvent(new Event("location-changed"));
    });
    on("return", "onclick", ()=>{if(this.busy)return;this.step=2;this.uid="";this.message="";this.render();});
  }
}
if (!customElements.get("alnor-binding-panel")) customElements.define("alnor-binding-panel", AlnorBindingPanel);
