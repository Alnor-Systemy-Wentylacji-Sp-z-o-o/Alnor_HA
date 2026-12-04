import {localize} from "./alnor-localize.js?v=1.9.76";

// Custom-integration UI extension. Native button entities cannot navigate.
// If HA changes its device-page structure, leave the native controls intact.
(() => {
const attach = () => {
const lifecycle = window[Symbol.for("alnor.frontendLifecycle")];
const generation = lifecycle.generation;
customElements.whenDefined("ha-config-device-page").then(() => {
  if (!lifecycle.active || lifecycle.generation !== generation) return;
  const prototype = customElements.get("ha-config-device-page").prototype;
  const marker = Symbol.for("alnor.deviceConfig");
  if (prototype[marker]) return;
  const original = prototype.updated;
  const hosts = new Set();
  const sortedEntries = new WeakMap();
  const updated = function (changes) {
    original?.call(this, changes);
    if (!lifecycle.active || lifecycle.generation !== generation) return;
    lifecycle.connect(this.hass);
    for (const host of hosts) if (!host.isConnected) hosts.delete(host);
    hosts.add(this);
    const root = this.shadowRoot;
    if (!root) return;
    // HA styles its card hosts with display:block, overriding the browser's
    // default [hidden] rule. Scope an explicit override to replaced cards only.
    if (!root.querySelector("style[data-alnor-config-style]")) {
      const style = document.createElement("style");
      style.dataset.alnorConfigStyle = "true";
      style.textContent = 'ha-device-entities-card[data-alnor-config-replaced="true"] { display: none !important; }';
      root.append(style);
    }
    const device = this.hass?.devices?.[this.deviceId];
    const identity = device?.identifiers?.find(([domain, id]) =>
      domain === "alnor_brdg_discovery" && id.startsWith("brdg_"))?.[1];
    const isVmd = device?.identifiers?.some(([domain, id]) =>
      domain === "alnor_brdg_discovery" && id.startsWith("rf_")) &&
      /rekuperator|VMD/i.test(device.model || "");
    const speedOrder = ["low_supply", "low_exhaust",
      "medium_supply", "medium_exhaust", "high_supply", "high_exhaust",
      "boost_supply", "boost_exhaust", "standby_supply", "standby_exhaust", "reset_filter"];
    for (const card of root.querySelectorAll("ha-device-entities-card")) {
      const existing = card.nextElementSibling?.dataset.alnorConfig === "true"
        ? card.nextElementSibling : null;
      const entries = card.entities || [];
      const resolve = entry => typeof entry === "string" ? this.hass.entities?.[entry] : entry;
      if (isVmd && entries.length && entries.every(entry =>
        resolve(entry)?.platform === "alnor_brdg_discovery")) {
        const sensors = entries.every(entry => {
          const item = resolve(entry);
          return item?.entity_id?.startsWith("sensor.") && !item.entity_category;
        });
        if (sensors) {
          if (!card.dataset.alnorOriginalHeader) card.dataset.alnorOriginalHeader = card.header;
          card.header = localize(this.hass, "ventilation.data");
        }
        const rank = entry => {
          const item = resolve(entry);
          const index = speedOrder.findIndex(key => item?.unique_id?.endsWith(`_${key}`));
          return index < 0 ? 100 : index;
        };
        const sorted = [...entries].sort((a, b) => rank(a) - rank(b));
        // Reset-filter is always last, even when other settings are added.
        const reset = sorted.findIndex(entry => resolve(entry)?.unique_id?.endsWith("_reset_filter"));
        if (reset >= 0) sorted.push(...sorted.splice(reset, 1));
        if (sorted.some((entry, index) => entry !== entries[index])) {
          const previous = sortedEntries.get(card);
          sortedEntries.set(card, {original: previous?.applied === entries ? previous.original : entries, applied: sorted});
          card.entities = sorted;
        }
      } else if (card.dataset.alnorOriginalHeader) {
        if (card.header === "Dane rekuperatora") card.header = card.dataset.alnorOriginalHeader;
        delete card.dataset.alnorOriginalHeader;
      }
      const isConfig = entries.length && entries.every(entry => {
        const item = typeof entry === "string" ? this.hass.entities?.[entry] : entry;
        return item?.platform === "alnor_brdg_discovery" && item.entity_category === "config";
      });
      if (!identity || !isConfig || !this.hass.user?.is_admin) {
        if (existing) existing.remove();
        if (card.dataset.alnorConfigReplaced) {
          delete card.dataset.alnorConfigReplaced;
          card.hidden = false;
        }
        continue;
      }
      const replacement = existing || document.createElement("ha-card");
      replacement.dataset.alnorConfig = "true";
      replacement.header = card.header;
      if (!existing) {
        const content = document.createElement("div");
        content.style.cssText = "padding:16px 24px 24px";
        const text = document.createElement("p");
        text.textContent = localize(this.hass, "binding.description");
        const link = document.createElement("a");
        link.textContent = localize(this.hass, "common.add_device");
        link.style.cssText = "display:inline-block;padding:12px 16px;border-radius:8px;background:var(--primary-color);color:var(--text-primary-color,#fff);text-decoration:none";
        link.addEventListener("click", event => {
          if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
          event.preventDefault();
          history.pushState(null, "", link.getAttribute("href"));
          window.dispatchEvent(new Event("location-changed"));
        });
        content.append(text, link);
        replacement.append(content);
        card.after(replacement);
      }
      replacement.querySelector("p").textContent = localize(this.hass, "binding.description");
      replacement.querySelector("a").textContent = localize(this.hass, "common.add_device");
      replacement.querySelector("a").href = `/alnor-binding?gateway=${encodeURIComponent(identity.slice(5))}`;
      card.hidden = true;
      card.dataset.alnorConfigReplaced = "true";
    }
  };
  lifecycle.register("device-config", () => {
    prototype[marker] = updated;
    prototype.updated = updated;
  }, () => {
    if (prototype.updated === updated) prototype.updated = original;
    if (prototype[marker] === updated) delete prototype[marker];
    for (const host of hosts) {
      const root = host.shadowRoot;
      if (!root) continue;
      root.querySelectorAll('[data-alnor-config="true"], style[data-alnor-config-style]').forEach(node => node.remove());
      for (const card of root.querySelectorAll("ha-device-entities-card")) {
        if (card.dataset.alnorConfigReplaced) {
          card.hidden = false;
          delete card.dataset.alnorConfigReplaced;
        }
        if (card.dataset.alnorOriginalHeader) {
          if (card.header === "Dane rekuperatora") card.header = card.dataset.alnorOriginalHeader;
          delete card.dataset.alnorOriginalHeader;
        }
        const entries = sortedEntries.get(card);
        if (entries && card.entities === entries.applied) card.entities = entries.original;
      }
    }
    hosts.clear();
  });
});
};
if (window[Symbol.for("alnor.frontendLifecycle")]?.active) attach();
else window.addEventListener("alnor-frontend-ready", attach, {once: true});
})();
