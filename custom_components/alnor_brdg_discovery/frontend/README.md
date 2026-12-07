# Alnor frontend — 2.0.0

[Polski](https://github.com/Alnor-Systemy-Wentylacji-Sp-z-o-o/Alnor_HA/blob/main/docs/README_PL.md) · [English](https://github.com/Alnor-Systemy-Wentylacji-Sp-z-o-o/Alnor_HA/blob/main/README.md)

The binding wizard, ventilation visualization and optional device/fan dialog
extensions are bundled with Alnor. No separate frontend integration is needed.
One registration serves all active gateway entries. Removing the last active
entry tears down panels and extensions; static assets remain until HA restarts.

## Updating / Aktualizacja

Replace the complete `/config/custom_components/alnor_brdg_discovery/` directory,
including `frontend`. HA installs `pyalnor==0.1.0` from PyPI, not from this ZIP.
Restart HA and refresh browser/app clients. Wymień cały komponent z `frontend`;
HA pobierze bibliotekę pyalnor z PyPI. Zrestartuj HA i odśwież przeglądarkę/aplikację.
Nie usuwaj istniejących wpisów integracji. Instrukcja usunięcia starej dołączonej
kopii biblioteki przy ręcznej aktualizacji jest w głównym README PL/EN.

The sidebar panel is **Alnor**. Administrators can use **Add device / Dodaj
urządzenie** in the visualization or the BRDG Configuration / Konfiguracja card.
The gateway's native Visit / Odwiedź link opens the same gateway-specific wizard.
The binding panel is hidden from the sidebar and requires administrator access.

## Localization / Tłumaczenia

`assets/alnor-localize.js` contains matching `TRANSLATIONS.pl` and `.en` catalogs.
Components import this shared ES module with the release version in its URL.
Use stable semantic keys and identical named placeholders, for example
`binding.remaining` with `{remaining}`. Parameter values are plain text; escape
values before inserting them into HTML. Do not use translated text as a service
argument, selector state, entity ID or stored layout key.

Język pochodzi z `hass.locale.language`, następnie `hass.language`; brak obsługi
języka oznacza angielski. Teksty są wybierane przy renderowaniu, więc zmiana
języka zachowuje krok kreatora, UID, odliczanie i wpisany czas. Komunikaty
operacji przechowują klucz i parametry, aby również zmieniały język. Własne
nazwy użytkownika i identyfikatory protokołu pozostają bez zmian. Wspólne
atrybuty aktualizacji firmware korzystają z języka serwera HA, a nie przeglądarki.

Model-specific guide data and image paths are in `assets/alnor-binding-panel.js`.
Images/GIFs live in `assets/images/`. Store instruction/alt/caption translation
keys in guide data; add the same key and placeholders to both catalogs. Keep
the preparation and confirmation image of each sensor separate.

## Architecture and compatibility

The frontend uses HA entities, registries and actions. It contains no gateway
transport and does not import pyalnor. Panel URLs, entity identifiers and saved
layout keys are independent of language.

Own panels use `panel_custom.async_register_panel`. Optional device-card and
native fan-dialog extensions still depend on HA's DOM structure and preserve
native controls if unsupported. They are custom behavior, not an approved Core
extension API. There is no separate integration to install for these features.

## Tests

From the repository root:

```sh
python -I scripts/test-frontend.py
node custom_components/alnor_brdg_discovery/frontend/tests/test-localization.cjs
node scripts/test-binding.cjs
node scripts/test-ventilation.cjs
```

Install browser-test dependencies with `npm --prefix custom_components/alnor_brdg_discovery/frontend install
--ignore-scripts`, install the matching Playwright browser, and run
`npm --prefix custom_components/alnor_brdg_discovery/frontend run test:browser`. `PLAYWRIGHT_CHANNEL=msedge` can select
an installed Edge browser; `PLAYWRIGHT_MODULE` optionally points to Playwright.
The localization browser test loads the actual production ES modules and their
relative import. Other browser contracts use scoped bundles with the same shared
localizer, since their HA doubles are injected as classic scripts.

Tests cover catalog keys/placeholders, all binding-guide steps, PL/EN and
fallback, locale switching without resetting state, GIF alt text, error escaping,
mode controls and live teardown. HA integration tests and physical hardware
checks remain separate. Build the distributable from the root with
`python -I scripts/build-integration.py --release-tag v2.0.0`.
