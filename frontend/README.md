# Frontend w jednej integracji Alnor — 1.9.57

Kreator wiązania, wizualizacja i zmiany strony urządzenia/okna Wentylacja
uruchamiają się automatycznie z integracją **Alnor**. Nie instaluje się
ani nie dodaje osobnej integracji Alnor Frontend.

## Aktualizacja

Zaktualizuj pliki `/config/custom_components/alnor_brdg_discovery/`, w tym **cały
katalog `frontend`** z plikami `__init__.py`, `const.py` i `assets`. Zachowaj
również bibliotekę `pyalnor`. Zrestartuj HA i odśwież przeglądarkę/aplikację.
Istniejące bramki i urządzenia pozostają w swoich wpisach.

Jeśli wcześniej zainstalowano osobny komponent Alnor Frontend z wersji 1.9.54,
usuń tylko jego wpis i pliki `/config/custom_components/alnor_frontend/`, potem
zrestartuj HA. Ta uwaga dotyczy wyłącznie instalacji tamtego osobnego komponentu.

W urządzeniu BRDG karta **Konfiguracja → Dodaj urządzenie** ponownie otwiera
kreator. Panel **Alnor wentylacja** jest dostępny w pasku bocznym. Kreator
pozostaje ukryty w pasku bocznym i wymaga administratora.

## Struktura kodu

- `__init__.py`: adapter rejestracji paneli i skryptów HA.
- `const.py`: wersja i przestrzeń nazw zasobów.
- `assets/`: panele, rozszerzenia strony urządzenia/okna wentylacji, PNG i GIF-y.
- `tests/`, `scripts/`: testy cyklu życia i interfejsu.

Kod interfejsu jest wydzielony od protokołu i sterowania. Komunikuje się przez
encje, rejestry i akcje HA. Nie łączy się bezpośrednio z bramką ani nie importuje
biblioteki protokołu. Jedna rejestracja interfejsu obsługuje wszystkie bramki.

Własny panel jest możliwym kierunkiem do Core — oficjalne KNX korzysta z tego
mechanizmu. Od 1.9.57 używamy `panel_custom.async_register_panel`. Natywny link
BRDG prowadzi do kreatora niezależnie od rozszerzeń DOM. Konkretna implementacja
nadal wymaga akceptacji HA. Podmiany strony urządzenia i okna Wentylacja pozostają
rozszerzeniami custom zależnymi od struktury HA; nie są odpowiednikiem natywnych
rozszerzeń ZHA/Z-Wave. Porównanie i źródła: `reports/FRONTEND_PRECEDENTS.md`.

Adresy paneli i klucze zapisanego układu nie zmieniły się. Zasoby są pod
`/alnor_frontend_static/`. Instrukcje kreatora edytuje się w
`assets/alnor-binding-panel.js`, obrazy w `assets/images`.

## Testy i paczka

Z głównego katalogu repozytorium:

```sh
python scripts/test-frontend.py
node scripts/test-binding.cjs
node scripts/test-ventilation.cjs
python scripts/build-integration.py
```

Testy przeglądarkowe: `npm --prefix frontend install --ignore-scripts`,
`npx --prefix frontend playwright install chromium`, następnie
`npm --prefix frontend run test:browser`. `PLAYWRIGHT_CHANNEL=msedge` pozwala
użyć zainstalowanego Edge. Testy wykorzystują minimalne elementy HA;
pełne testy uruchomionej integracji pozostają osobnym etapem.

## Cykl życia interfejsu

Interfejs jest rejestrowany po pomyślnym dodaniu pierwszej bramki. Usunięcie
lub wyładowanie ostatniej bramki usuwa panele i adresy dodatkowych skryptów,
a otwarte widoki przywracają natywne kontrolki HA. Kolejna bramka ponownie
uruchamia rozszerzenia. Współdzielona ścieżka statycznych plików pozostaje
do restartu HA, ponieważ HA nie udostępnia API do jej wyrejestrowania.
