# Integracja 2.0.0 z pyalnor z PyPI

Stan: 2026-12-07.

## Zmiana

- `manifest.json` wymaga `pyalnor==0.1.0` i deklaruje logger `pyalnor`.
- Importy korzystają z zainstalowanego pakietu. Zachowano moduły zgodności
  integracji, które eksportują te same klasy i wyjątki.
- Oba ZIP-y pomijają katalog `pyalnor/`. Projekt źródłowy biblioteki pozostaje
  w repozytorium do rozwijania następnych wydań.
- Testy HA używają dokładnie listy plików instalatora. Dodatkowe testy sprawdzają
  wersję, pochodzenie pakietu z site-packages, wspólne API i uruchomienie integracji.
- Dokumentacja i instalacja zależności w CI zostały uaktualnione.

## Weryfikacja

- Pakiet pobrany z PyPI: 0.1.0; kod modułów odpowiada źródłom w repozytorium
  po uwzględnieniu różnic zakończeń linii.
- 88 testów protokołu i adapterów: OK, uruchomionych z biblioteką z site-packages.
- 81 testów HA: OK, bez pominiętych testów. Lokalny przebieg na Windows korzysta
  z opisanych w TESTING_HA.md zabezpieczeń importów Unix; wymagany jest również
  standardowy przebieg Ubuntu w GitHub Actions po wysłaniu zmian.
- Regresje trybów, sprzężenia zwrotnego i aktualizacji firmware: OK.
- Oficjalny hassfest: 0 nieprawidłowych integracji.
- Kontrola składni, JSON i tłumaczeń: OK.
- Kontrola metadanych, wersji, zawartości i obu układów ZIP: OK.

Nie wykonano testów na fizycznej bramce ani instalacji w HA użytkownika.

## Paczka do sprawdzenia na HA

Do ręcznej instalacji: `dist/alnor-2.0.0.zip`.
Do dystrybucji HACS: `dist/alnor_brdg_discovery.zip`.

1. Zrób kopię obecnego katalogu komponentu.
2. Wgraj pełny katalog `custom_components/alnor_brdg_discovery/` z paczki.
3. Przy aktualizacji ręcznej usuń pozostawiony przez poprzednie wersje katalog
   `/config/custom_components/alnor_brdg_discovery/pyalnor/`, jeśli istnieje.
   Nie usuwaj projektu źródłowego `pyalnor/` z repozytorium.
4. Uruchom ponownie HA. Przy pierwszym pobieraniu zależności HA potrzebuje
   dostępu do PyPI; zwykła komunikacja z bramką pozostaje lokalna.
5. Sprawdź odczyty, zmianę biegu, tryb czasowy i przeładowanie integracji.
   Zachowaj istniejący wpis integracji i ustawienia encji.

Zmiany nie zostały automatycznie wysłane do GitHub ani opublikowane jako wydanie.
