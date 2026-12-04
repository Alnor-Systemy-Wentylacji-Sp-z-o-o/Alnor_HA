import {localize} from "./alnor-localize.js?v=1.9.76";

// Alnor-only extension of HA's fan more-info dialog. Never encode presets as
// percentages: all buttons use the same real VMD mode command as native controls.
(() => {
  const MODES = [
    ["off", "mode.off"], ["away", "mode.away"], ["low", "mode.low"],
    ["medium", "mode.medium"], ["high", "mode.high"], ["auto", "mode.auto"], ["boost", "mode.boost"],
  ];

  class AlnorFanModeBar extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({mode: "open"});
    }

    _t(key, params) { return localize(this._hass || this._api, key, params); }

    setState(state, api, hass = api) {
      this._hass = hass;
      if (this._state?.entity_id !== state.entity_id) {
        this._pending = null;
        this._error = "";
      }
      this._state = state;
      this._api = api;
      this.render();
    }

    selectedMode() {
      if (this._pending) return this._pending.mode;
      const state = this._state;
      if (!state || ["unknown", "unavailable"].includes(state.state)) return null;
      if (state.state === "off") return "off";
      const preset = state.attributes.preset_mode;
      if (["away", "auto", "boost"].includes(preset)) return preset;
      const percentage = state.attributes.percentage;
      return ({33: "low", 67: "medium", 100: "high"})[percentage] || null;
    }

    async selectMode(mode) {
      if (this._pending || !this._api?.callService || !this._state ||
          this._state.state === "unavailable" || !MODES.some(([value]) => value === mode)) return;
      const request = {entity: this._state.entity_id, mode};
      this._pending = request;
      this._error = "";
      this.render();
      try {
        await this._api.callService("alnor_brdg_discovery", "set_operating_mode", {
          entity_id: request.entity, mode,
        });
      } catch (_) {
        if (this._pending === request) this._error = "fan.failed";
      } finally {
        if (this._pending === request) { this._pending = null; this.render(); }
      }
    }

    render() {
      if (!this._state) return;
      const selected = this.selectedMode();
      const disabled = this._pending || this._state.state === "unavailable" || !this._api?.callService;
      this.shadowRoot.innerHTML = `
        <style>
          :host { display:block; width:min(280px,100%); color:var(--primary-text-color); }
          .bar { display:flex; flex-direction:column; gap:4px; padding:6px; border-radius:30px; background:var(--secondary-background-color); }
          button { width:100%; min-height:46px; border:0; border-radius:24px; background:transparent; color:inherit; font:inherit; font-weight:600; cursor:pointer; }
          button[aria-pressed="true"] { background:var(--primary-color); color:var(--text-primary-color,#fff); }
          button:hover:not(:disabled) { box-shadow:inset 0 0 0 2px var(--primary-color); }
          button:focus-visible { outline:2px solid var(--primary-color); outline-offset:2px; }
          button:disabled { cursor:default; opacity:.6; }
          .status { font-size:13px; text-align:center; margin-top:12px; }
          .error { color:var(--error-color); }
        </style>
        <div class="bar" role="group" aria-label="${this._t("ventilation.mode_aria")}">
          ${MODES.map(([value, label]) => `<button type="button" data-mode="${value}" aria-pressed="${selected === value}" ${disabled ? "disabled" : ""}>${this._t(label)}</button>`).join("")}
        </div>
        <div class="status" role="status"></div>`;
      const status = this.shadowRoot.querySelector(".status");
      const remaining = this._state.attributes.remaining_time_minutes;
      const timed = this._state.attributes.timed_mode && !this._pending;
      status.textContent = this._t(this._error) || (timed ? (remaining != null ? this._t("timer.fan_remaining", {remaining}) : this._t("timer.fan_status")) : "");
      status.classList.toggle("error", Boolean(this._error));
      this.shadowRoot.querySelectorAll("[data-mode]").forEach(button => {
        button.onclick = () => this.selectMode(button.dataset.mode);
      });
    }
  }

  if (!customElements.get("alnor-fan-mode-bar")) customElements.define("alnor-fan-mode-bar", AlnorFanModeBar);

  function restore(root) {
    root.querySelector("alnor-fan-mode-bar")?.remove();
    root.querySelectorAll("[data-alnor-fan-replaced]").forEach(node => node.removeAttribute("data-alnor-fan-replaced"));
    root.querySelector("style[data-alnor-fan-style]")?.remove();
  }

  let lifecycle;
  let generation;
  const hosts = new Set();
  const registryMarker = Symbol.for("alnor.fanRegistryEntry");
  function sync(host) {
    const root = host.shadowRoot;
    if (!root) return;
    if (!lifecycle?.active || lifecycle.generation !== generation) return;
    lifecycle.connect(host.hass || host._api);
    for (const item of hosts) if (!item.isConnected) hosts.delete(item);
    hosts.add(host);
    const state = host.stateObj;
    const api = host.hass?.callService ? host.hass : host._api;
    // Ownership comes from HA's entity registry, not a UI marker in backend state.
    const registry = host.hass?.entities || host._api?.entities;
    let entry = registry?.[state?.entity_id];
    if (!entry && state?.entity_id?.startsWith("fan.") && api?.callWS) {
      let lookup = host[registryMarker];
      if (lookup?.entity !== state.entity_id || lookup?.api !== api) {
        lookup = {entity: state.entity_id, api};
        host[registryMarker] = lookup;
        // New HA dialogs expose an API context without hass.entities.
        // Keep native controls until registry ownership has been verified.
        Promise.resolve(api.callWS({type: "config/entity_registry/get", entity_id: lookup.entity}))
          .then(value => {
            if (host[registryMarker] !== lookup) return;
            lookup.entry = value;
            if (host.isConnected) sync(host);
          }).catch(() => {}); // Missing permissions/entry: preserve native controls.
      }
      entry = lookup.entry;
    }
    const owned = entry?.platform === "alnor_brdg_discovery";
    const controls = root.querySelector(".controls");
    const native = controls?.querySelector("ha-state-control-fan-speed, ha-state-control-toggle");
    if (!state?.entity_id?.startsWith("fan.") || !owned ||
        !api?.callService || !native) { restore(root); return; }

    let bar = root.querySelector("alnor-fan-mode-bar");
    if (!bar) {
      bar = document.createElement("alnor-fan-mode-bar");
      controls.append(bar);
    }
    // Populate working controls before hiding anything supplied by HA.
    // Recent dialogs may provide the locale separately from their API context.
    bar.setState(state, api, {
      locale: host.locale || host.hass?.locale || api.locale,
      language: host.hass?.language || api.language,
    });
    if (!root.querySelector("style[data-alnor-fan-style]")) {
      const style = document.createElement("style");
      style.dataset.alnorFanStyle = "true";
      style.textContent = '[data-alnor-fan-replaced] { display:none !important; }';
      root.append(style);
    }
    for (const child of controls.children) {
      if (child !== bar) child.setAttribute("data-alnor-fan-replaced", "");
    }
    root.querySelector("ha-more-info-control-select-container")?.setAttribute("data-alnor-fan-replaced", "");
  }

  const attach = () => {
  lifecycle = window[Symbol.for("alnor.frontendLifecycle")];
  generation = lifecycle.generation;
  customElements.whenDefined("more-info-fan").then(() => {
    if (!lifecycle.active || lifecycle.generation !== generation) return;
    const prototype = customElements.get("more-info-fan").prototype;
    const marker = Symbol.for("alnor.fanModeBar");
    if (prototype[marker]) return;
    const original = prototype.updated;
    const updated = function (changes) {
      original?.call(this, changes);
      try { sync(this); }
      catch (error) {
        if (this.shadowRoot) restore(this.shadowRoot);
        console.warn("Alnor: retained native ventilation controls", error);
      }
    };
    lifecycle.register("fan-controls", () => {
      prototype[marker] = updated;
      prototype.updated = updated;
    }, () => {
      if (prototype.updated === updated) prototype.updated = original;
      if (prototype[marker] === updated) delete prototype[marker];
      for (const host of hosts) if (host.shadowRoot) restore(host.shadowRoot);
      hosts.clear();
    });
  });
  };
  if (window[Symbol.for("alnor.frontendLifecycle")]?.active) attach();
  else window.addEventListener("alnor-frontend-ready", attach, {once: true});
})();
