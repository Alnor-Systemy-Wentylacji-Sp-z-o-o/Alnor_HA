// Add model-specific instructions and optional images here.
// Image paths are relative to the integration's frontend directory.
const BINDING_GUIDES = {
  "VMS-02C05": {
    name: "HRQ-SENS-CO2 — czujnik natynkowy",
    confirmation: "Bramka rozpoczęła wiązanie. Potwierdź wiązanie poprzez pojedyncze wciśnięcie przycisku na czujniku.",
    confirmationImage: "images/5 - CO2_natynkowy.gif",
    confirmationImageAlt: "Potwierdzenie wiązania przyciskiem na czujniku CO₂",
    confirmationHint: "Poprawne zakończenie procesu wiązania zostanie zasygnalizowane przez pięciokrotne mignięcie diody na zielono.",
    instructions: [
      {
        text: "Wprowadź czujnik w tryb wiązania. W tym celu przejdź do pozycji „Comfort”, a następnie przytrzymaj przycisk przez około 5 sekund. Prawidłowe uruchomienie trybu wiązania zostanie zasygnalizowane naprzemiennym miganiem diody na zielono i czerwono.",
        image: "images/3 - CO2-natynkowy.gif",
        alt: "Wprowadzanie natynkowego czujnika CO₂ w tryb wiązania",
      },
    ],
  },
  "VMD-02RPS66-2": {
    name: "Rekuperator",
    instructions: [
      {
        text: "Wyłącz rekuperator z zasilania, a następnie włącz ponownie.",
        image: "images/2 - Reku-off.gif",
        alt: "Wyłączenie i ponowne włączenie zasilania rekuperatora",
      },
      {
        text: "Dioda na rekuperatorze powinna świecić stałym zielonym światłem.",
        image: "images/1 - Reku-z-diodą.gif",
        alt: "Zielona dioda sygnalizująca tryb wiązania rekuperatora",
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
    confirmationImageAlt: `Potwierdzenie wiązania przyciskiem na czujniku ${name}`,
    instructions: template.instructions.map(item => ({
      ...item,
      image: preparationImage,
      alt: `Wprowadzanie czujnika ${name} w tryb wiązania`,
    })),
  };
}
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));

class AlnorBindingPanel extends HTMLElement {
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
        if (!this.gateway) this.message = "Nie znaleziono wskazanej bramki. Wybierz bramkę z listy.";
      } else {
        this.gateway = this.gateway || this.gateways[0]?.id;
      }
      this.loaded = true;
    } catch (error) { this.message = `Nie udało się pobrać urządzeń: ${error.message || error}`; }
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
    if (!this.freeUids().includes(this.uid)) { this.message = "Wybrany UID jest już zajęty. Wybierz inny."; this.step = 2; this.render(); return; }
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
        : "Wysłano polecenie wiązania. Poczekaj na wynik bramki.";
    } catch (error) { this.bindingAttempt = null; this.message = `Nie udało się rozpocząć wiązania: ${error.message || error}`; }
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
      this.step = 2; this.message = "Przerwano wiązanie. Możesz wybrać UID i spróbować ponownie.";
    } catch (error) { this.message = `Nie udało się przerwać wiązania: ${error.message || error}`; }
    finally { this.busy = false; this.render(); }
  }
  render() {
    if (!this._hass) return;
    const guide = BINDING_GUIDES[this.model];
    const confirming = this.step === 4 && Boolean(guide.confirmation);
    const result = this.step === this.resultStep();
    const steps = ["Model", "Docelowy UID", "Przygotowanie", ...(guide.confirmation ? ["Potwierdzenie"] : []), "Wiązanie"];
    const titles = ["Wybierz urządzenie", "Wybierz docelowy UID", "Przygotuj urządzenie", ...(guide.confirmation ? ["Potwierdź wiązanie na czujniku"] : []), "Próba powiązania"];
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
    const gatewayStatusLabel = ({idle:"Bezczynna",outgoing_waiting:"Oczekiwanie na urządzenie",incoming_waiting:"Przychodzące żądanie wiązania",outgoing_success:"Wiązanie zakończone",incoming_success:"Wiązanie zakończone",no_response:"Brak odpowiedzi urządzenia",incompatible:"Niekompatybilne urządzenie",device_list_full:"Lista urządzeń jest pełna",invalid_uid:"Nieprawidłowy UID",aborted:"Przerwano",unknown:"Status nieznany",unavailable:"Bramka niedostępna"})[gatewayStatus] || (gatewayStatus?.startsWith("failed_") ? `Wiązanie nieudane (${gatewayStatus.slice(7)})` : "Status niedostępny lub nierozpoznany");
    this.shadowRoot.innerHTML = `
      <style>
        :host{display:block;color:var(--primary-text-color);background:var(--primary-background-color);min-height:100vh;font:16px system-ui}
        main{max-width:760px;margin:auto;padding:28px 20px}header{display:flex;align-items:center;gap:16px}h1{font-size:26px}h2{font-size:22px}
        .steps{display:flex;gap:8px;flex-wrap:wrap;margin:24px 0}.steps span{padding:8px 12px;border-radius:20px;background:var(--secondary-background-color)}.steps .active{background:var(--primary-color);color:var(--text-primary-color,#fff)}
        article{background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:16px;padding:28px}label{display:block;margin:20px 0 8px}select{box-sizing:border-box;width:100%;padding:12px;background:var(--card-background-color);color:inherit;border:1px solid var(--divider-color);border-radius:8px;font:inherit}
        button{padding:12px 18px;border:0;border-radius:8px;cursor:pointer;font:inherit;background:var(--secondary-background-color);color:inherit}button.primary{background:var(--primary-color);color:var(--text-primary-color,#fff)}button:disabled{opacity:.45;cursor:default}footer{display:flex;gap:12px;justify-content:flex-end;margin-top:28px}li{margin:18px 0;line-height:1.6}img{max-width:100%;max-height:360px;border-radius:10px}.notice{line-height:1.6;padding:14px;background:var(--secondary-background-color);border-radius:8px}figcaption{font-size:14px}
        ol.unnumbered{list-style:none;padding-left:0}
        progress{display:block;width:100%;height:14px;accent-color:var(--primary-color)}
      </style><main><header><button id="menu" aria-label="Otwórz menu">☰</button><h1>Powiąż urządzenie</h1></header>
      <nav class="steps" aria-label="Etapy wiązania">${steps.map((name,i) => `<span class="${this.step === i+1 ? "active" : ""}" ${this.step === i+1 ? 'aria-current="step"' : ''}>${i+1}. ${name}</span>`).join("")}</nav>
      <aside class="notice" role="status" aria-live="polite" aria-label="Aktualny status wiązania bramki" style="margin-bottom:20px">
        <strong>Stan zgłaszany przez bramkę: ${escapeHtml(gatewayStatusLabel)}</strong>
        <div>Odczyt HA: <code>${escapeHtml(gatewayStatus || "brak odczytu")}</code></div>
        <small>Ostatni status odebrany z wybranej bramki, bez oczekiwania na koniec odliczania. Może dotyczyć poprzedniej próby wiązania.</small>
      </aside>
      <article><h2>${titles[this.step-1]}</h2>
      ${this.step === 1 ? `<label for="gateway">Bramka BRDG</label><select id="gateway">${this.gateways.map(d => `<option value="${escapeHtml(d.id)}" ${d.id===this.gateway?'selected':''}>${escapeHtml(d.name_by_user || d.name)}</option>`).join("")}</select><label for="model">Model wiązanego urządzenia</label><select id="model">${Object.entries(BINDING_GUIDES).map(([key,g])=>`<option value="${key}" ${key === this.model ? "selected" : ""}>${escapeHtml(g.name)}</option>`).join("")}</select><p class="notice">Wybierz model urządzenia, które chcesz powiązać.</p>` : `<p><strong>${escapeHtml(guide.name)}</strong>${this.uid ? ` · UID ${escapeHtml(this.uid)}` : ""}</p>`}
      ${this.step === 2 ? `<label for="uid">Wolny UID</label><select id="uid"><option value="">Wybierz UID</option>${ids.map(id=>`<option value="${escapeHtml(id)}" ${id===this.uid?'selected':''}>${escapeHtml(id)}</option>`).join("")}</select><p class="notice">Lista zawiera tylko wolne adresy. Urządzenia usunięte z HA nadal zajmują UID w bramce.</p>` : ""}
      ${this.step === 3 ? `<ol class="${guide.confirmation ? 'unnumbered' : ''}">${guide.instructions.map(item=>`<li><p class="notice">${escapeHtml(item.text)}</p>${item.image ? `<figure><img src="/alnor_frontend_static/${escapeHtml(item.image)}" alt="${escapeHtml(item.alt || item.text)}">${item.caption ? `<figcaption>${escapeHtml(item.caption)}</figcaption>` : ""}</figure>` : ""}</li>`).join("")}</ol><p class="notice">${guide.confirmation ? "Po wprowadzeniu czujnika w tryb wiązania kliknij „Zrobione”, aby rozpocząć proces wiązania po stronie bramki." : "Kiedy dioda świeci stałym zielonym światłem, kliknij Dalej, aby rozpocząć próbę powiązania."}</p>` : ""}
      ${confirming ? `<p class="notice">${escapeHtml(guide.confirmation)}</p>${guide.confirmationImage ? `<figure><img src="/alnor_frontend_static/${escapeHtml(guide.confirmationImage)}" alt="${escapeHtml(guide.confirmationImageAlt || guide.confirmation)}"></figure>` : ""}${guide.confirmationHint ? `<p class="notice">${escapeHtml(guide.confirmationHint)}</p>` : ""}` : ""}
      ${waiting ? `<div class="notice"><p>Trwa próba wiązania. Sukces zostanie pokazany od razu po odebraniu potwierdzenia z bramki. Pozostałe wyniki po 30 sekundach.</p><p><strong>Pozostało: ${remaining} s</strong></p><progress aria-label="Czas oczekiwania na wynik wiązania" max="30" value="${30 - remaining}"></progress></div>` : finished ? `<p class="notice">${success ? `Urządzenie zostało powiązane z UID ${escapeHtml(this.uid)}. Konfiguracja jest zakończona.` : "Próba wiązania nie zakończyła się sukcesem. Możesz spróbować ponownie."}</p>` : this.message ? `<p class="notice" role="status">${escapeHtml(this.message)}</p>` : ""}
      ${blocked ? `<p class="notice" role="alert">Wyłącz rekuperator z trybu parowania lub wyłącz zasilanie rekuperatora</p>` : ""}
      ${!ready && this.step < 4 ? `<p class="notice">${this.loading ? "Wczytywanie bramek…" : "Brak dostępnych encji wiązania. Sprawdź połączenie z bramką i czy encje są włączone."}</p>` : ""}
      <footer>${this.step > 1 && this.step < 4 ? `<button id="back" ${disabled}>Wstecz</button>` : ""}${this.step < 4 ? `<button class="primary" id="next" ${this.busy || blocked || !ready || (this.step===2 && !ids.includes(this.uid)) ? "disabled" : ""}>${this.busy ? "Wysyłanie…" : this.step===3 ? (guide.confirmation ? "Zrobione" : "Dalej — powiąż urządzenie") : "Dalej"}</button>` : finished ? (success ? `<button id="new-device" ${disabled}>Powiąż kolejne urządzenie</button><button class="primary" id="done" ${disabled}>Zakończ</button>` : `<button id="return" ${disabled}>Spróbuj ponownie</button>`) : ` ${confirming ? `<button class="primary" id="confirm" ${disabled}>Zrobione — sprawdź wiązanie</button>` : ""}<button id="abort" ${this.busy || !this.available("abort_binding") ? "disabled" : ""}>Przerwij wiązanie</button>`}</footer></article></main>`;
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
