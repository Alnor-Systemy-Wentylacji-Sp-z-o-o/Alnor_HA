# Oficjalne wzorce frontendu — 2026-11-04

## Znalezione przykłady

| Integracja | Rozwiązanie | Wzorzec dla Alnor |
| --- | --- | --- |
| KNX | Biblioteka `knx-frontend` i rejestracja przez `panel_custom.async_register_panel`, lokalne zasoby przez `StaticPathConfig`. | Własny panel może być częścią oficjalnej integracji. Rejestrujemy kreator i wizualizację tym samym publicznym helperem. |
| ZHA | Natywna strona urządzenia HA ładuje moduły `integration-elements/zha` i dodaje akcje urządzenia. | Dodatkowy przycisk urządzenia można proponować jako zmianę w repozytorium frontend HA. |
| Z-Wave JS | Natywna strona urządzenia ładuje `integration-elements/zwave_js` z akcjami i informacjami; dokumentacja opisuje Configure i pozostałe operacje. | Konfiguracja charakterystyczna dla integracji jest możliwa; powinna być wdrażana jako zaakceptowany element frontendu. |

ZHA i Z-Wave JS nie są przykładami dynamicznej podmiany prototypu strony HA
przez JavaScript dostarczany z custom integracją. Mechanizmy rozszerzenia są
w samym frontendzie Home Assistanta. KNX jest najbliższym wzorcem dla obecnego
panelu Alnor. Przyjęcie konkretnego rozwiązania nadal wymaga przeglądu HA.

## Zastosowane w 1.9.57

- Publiczna rejestracja obu paneli przez `panel_custom.async_register_panel`.
- Standardowe pole `DeviceInfo.configuration_url` prowadzi z BRDG do kreatora
  z prawidłowym identyfikatorem bramki. Działa niezależnie od podmiany karty.
- Kreator nadal jest administracyjny i bez pozycji w pasku bocznym; wizualizacja
  zachowuje swój dotychczasowy adres i dostęp.
- Zachowano jedną integrację i dotychczasowe kontrolki wersji custom.
- Dwa skrypty podmiany DOM pozostają rozszerzeniami custom. Sam przełącznik
  włączający je nie czyni ich rozwiązaniem zaakceptowanym do Core.

Natywny link urządzenia HA jest wyświetlany przez standardowy interfejs
(np. jako Odwiedź). Przycisk Dodaj urządzenie w naszej podmienionej karcie
nadal pochodzi z rozszerzenia custom. Dla analogicznego przycisku natywnego
kierunkiem jest osobna propozycja zmiany frontendowej, wzorowana na ZHA/Z-Wave.

## Źródła pierwotne

- KNX panel i API: https://github.com/home-assistant/core/blob/dev/homeassistant/components/knx/websocket.py
- Zależności KNX: https://github.com/home-assistant/core/blob/dev/homeassistant/components/knx/manifest.json
- ZHA i Z-Wave na natywnej stronie urządzenia: https://github.com/home-assistant/frontend/blob/dev/src/panels/config/devices/ha-config-device-page.ts
- Z-Wave, operacje urządzeń: https://www.home-assistant.io/integrations/zwave_js/
- Rejestracja paneli, również wspierana wersja 2026.7: https://github.com/home-assistant/core/blob/2026.7.0/homeassistant/components/panel_custom/__init__.py

Nie wysłano PR ani zapytania do opiekunów. Nie deklarujemy zgody HA na frontend
Alnor na podstawie istnienia powyższych integracji.
