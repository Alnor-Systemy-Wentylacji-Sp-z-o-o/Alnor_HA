// Shared teardown for already-loaded browser modules. Removing a module URL
// from HA does not undo code which has executed in an open tab.
(() => {
  const key = Symbol.for("alnor.frontendLifecycle");
  if (window[key]) {
    window[key].activate();
  } else {
    const handlers = new Map();
    window[key] = {
      active: true,
      generation: 1,
      register(name, install, uninstall) {
        if (!this.active) return;
        handlers.get(name)?.();
        handlers.set(name, uninstall);
        install();
      },
      connect(api) {
        if (!this.active || !api?.connection?.subscribeEvents) return;
        this.lastApi = api;
        const connection = api.connection;
        const generation = this.generation;
        if (this.connection === connection) return;
        this.unsubscribe?.();
        this.unsubscribe = null;
        this.connection = connection;
        Promise.resolve(connection.subscribeEvents(() => this.shutdown(), "alnor_frontend_unload"))
          .then(unsubscribe => {
            if (this.active && this.generation === generation && this.connection === connection) this.unsubscribe = unsubscribe;
            else unsubscribe();
          }).catch(() => {
            if (this.generation === generation && this.connection === connection) this.connection = null;
          });
      },
      shutdown() {
        if (!this.active) return;
        this.active = false;
        for (const uninstall of handlers.values()) {
          try { uninstall(); } catch (error) { console.error("Alnor frontend cleanup", error); }
        }
        handlers.clear();
        this.unsubscribe?.();
        this.unsubscribe = null;
        this.connection = null;
      },
      activate() {
        if (this.active) return;
        this.active = true;
        this.generation += 1;
        this.connect(this.lastApi);
      },
    };
  }
  window.dispatchEvent(new Event("alnor-frontend-ready"));
})();
