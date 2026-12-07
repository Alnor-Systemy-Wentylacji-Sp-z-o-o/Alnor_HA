# Przygotowanie dystrybucji Alnor

## Metadane i układ

Opiekun w manifeście: `@Alnor-Systemy-Wentylacji-Sp-z-o-o`, wskazany przez Alnor.
To wpis manifestu custom integracji, nie plik GitHub `CODEOWNERS`, który do
automatycznego przydzielania recenzji wymaga kont użytkowników albo zespołów.
Nie oznacza przyznania poziomu jakości HA ani certyfikacji.

Kod znajduje się w `custom_components/alnor_brdg_discovery/`. `hacs.json` deklaruje
`content_in_root: false` i `zip_release: true`. Instalator pobiera załącznik
`alnor_brdg_discovery.zip` z wybranego wydania GitHub. Nie instaluje plików
testowych i środowisk z repozytorium. Frontend pozostaje częścią integracji,
a zależność `pyalnor==0.1.0` jest instalowana z PyPI.

Deklarowane minimum pozostaje zgodne z wcześniejszym README: HA 2026.7.0.
Automatyczne testy funkcjonalne są przypięte do HA 2026.10.4; nie deklarujemy
tym samym przetestowania każdej wersji od minimum. W razie zmiany minimum
należy zaktualizować równocześnie `hacs.json` i wymagania w README.

## Budowanie i kontrola

Z katalogu repozytorium:

```sh
python -I scripts/build-integration.py
python -I scripts/check-distribution.py
```

Powstają dwie paczki z identyczną zawartością integracji:

| Plik | Przeznaczenie | Główny katalog archiwum |
| --- | --- | --- |
| `dist/alnor-<wersja>.zip` | Ręczne rozpakowanie w `/config/` | `custom_components/alnor_brdg_discovery/` |
| `dist/alnor_brdg_discovery.zip` | Załącznik dla Marketplace/HACS | `manifest.json`, `__init__.py`, pozostałe pliki integracji |

Nie zamieniaj tych plików ani nie zmieniaj nazwy paczki dla instalatora.
`hacs.json.filename` musi odpowiadać nazwie załącznika wydania.

W 1.9.72 techniczne wartości encji `select` modelu wiązania są zapisane małymi
literami, zgodnie z wymaganiami kluczy tłumaczeń HA, np. `vms-02c05`.
Nazwy widoczne w UI i zapisany wybór bramki pozostają zachowane; kreator
obsługuje nowy format. Jeśli automatyzacja podaje model bezpośrednio w
`select.select_option`, zmień jej `option` z `VMS-02C05` na `vms-02c05`
(analogicznie dla innych modeli). Identyfikatory encji nie zmieniają się.

Przy budowaniu z tagu:

```sh
python -I scripts/build-integration.py --release-tag 2.0.0
```

Skrypt odrzuca tag inny niż wersja w manifeście, również przy dopuszczonym
prefiksie `v`. Kontrola paczek sprawdza ich układ, zgodność z bieżącymi
plikami, zgodność wersji backendu i frontendu oraz brak środowisk i testów.

## GitHub Actions

- **Validate integration**: dotychczasowe testy biblioteki, adaptera i JS.
- **Home Assistant integration tests**: rzeczywiste testy konfiguracji i cyklu życia HA.
- **Publication validators / Official hassfest**: oficjalny obraz
  `ghcr.io/home-assistant/hassfest`, ten sam co w akcji HA; sprawdza dokładnie
  pakowaną integrację w katalogu o nazwie zgodnej z domeną.
- **Publication validators / Official HACS validation**: `hacs/action`,
  bez ignorowanych kontroli i bez publikowania komentarzy w PR.
- **Build integration packages**: buduje obie paczki na żądanie albo po pushu
  tagu wersji i zapisuje je jako artefakt `alnor-integration-packages`.
  Nie publikuje samodzielnie wydania, nie wysyła nic na PyPI.

Sprawdzenie lokalne nie zastępuje obu oficjalnych wyników na GitHubie.
Walidator HACS weryfikuje także ustawienia repozytorium i dostępność wydania.
Ich brak pozostaje błędem do usunięcia; workflow nie ukrywa takich wyników.

## Co trzeba ustawić na GitHubie przed publicznym wydaniem

1. Repozytorium musi być publiczne. W tej sesji publiczny odczyt API zwrócił
   404, więc publiczna dostępność nie jest potwierdzona. Nie zmieniano widoczności.
2. Włącz **Issues**, ustaw opis i tematy, np. `home-assistant`, `hacs`,
   `alnor`, `ventilation`, `modbus`.
3. Przykładowy opis: `Local Home Assistant integration for Alnor BRDG ventilation gateways and RF sensors.`
4. Wyślij zmiany. Sprawdź **Publication validators** i testy HA w **Actions**.
5. Zbuduj paczki. Utwórz wydanie GitHub z tagiem takim samym jak wersja
   manifestu i dołącz `alnor_brdg_discovery.zip`; dla instalacji ręcznej
   dołącz również `alnor-<wersja>.zip`. Sam tag i artefakt Actions nie są wydaniem.
6. Po utworzeniu wydania uruchom ponownie walidatory. Dopiero wtedy sprawdź
   instalację i aktualizację przez dodanie repozytorium do Marketplace/HACS.
7. Osobno zgłoś repozytorium do katalogu, gdy pozostałe prace publikacyjne
   będą zakończone. Przygotowanie tych plików nie zgłasza integracji automatycznie.

Nie wykonano commit, push, zmiany ustawień repozytorium ani publikacji wydania
w ramach przygotowania tego etapu.

## Licencje

Kod integracji i frontendu jest objęty MIT, zatwierdzonym przez Alnor.
`pyalnor/LICENSE` zachowuje osobną kopię licencji biblioteki. Grafiki i materiały
produktowe są opisane osobno w `ASSETS_LICENSE.md`.

## Źródła wymagań

- [Integracje custom](https://contributors.home-assistant.io/marketplace/guides/integrations/)
- [Układ repozytorium](https://contributors.home-assistant.io/marketplace/reference/repository-structure/)
- [hacs.json](https://contributors.home-assistant.io/marketplace/reference/hacs-json/)
- [Walidacja](https://contributors.home-assistant.io/marketplace/reference/validation/)
- [Wydania i paczki ZIP](https://contributors.home-assistant.io/marketplace/guides/releases/)

## Ochrona danych firmware i ustawienia encji od 1.9.74

Pełny adres własnego manifestu pozostaje w opcjach integracji i jest używany
do pobierania danych. W stanie encji `update` pole `manifest_url` jest ukryte
w całości, a `manifest_error` zawiera wyłącznie `manifest_fetch_failed` albo
`null`. Pełne błędy manifestu nie są logowane. Numery wersji i poprawne daty
pozostają dostępne. W stanie publikowane są tylko zatwierdzone publiczne
linki i opisy wydania 53; dowolne linki/opisy z własnego manifestu pozostają
wewnętrzne, ponieważ mogą zawierać podpisy i tokeny.

Adresy w postępie instalacji są ukrywane. Błąd instalacji udostępnia komunikat
ogólny; techniczne kody Modbus pozostają w pobieranej diagnostyce, bez
przekazywania prywatnej treści wyjątku do komunikatu lub tracebacku.

Diagnostyka metody sterowania nadal jest domyślnie wyłączona i ukryta przy
pierwszym utworzeniu. Późniejsze decyzje użytkownika o włączeniu/wyłączeniu
i pokazaniu/ukryciu są zachowywane po przeładowaniu. Wewnętrzne odczyty CF
nie zależą od widoczności tej encji.

## Odporność komunikacji od 1.9.75

Po błędach odczytu integracja szuka bramki po jej zapisanym MAC. Aktualny
wpis ARP ma pierwszeństwo przed zapamiętanym DHCP; wykryta inna tożsamość
nie zostaje zaakceptowana. Naprawa komunikacji nie zmienia identyfikatorów HA.
Komunikat Repairs znika dopiero po poprawnym odczycie danych, a nie po samym
znalezieniu adresu. Brak odczytu nie jest przedstawiany jako nowy poprawny stan.

Metoda sterowania (tag 145), Absolute maximum flow (tag 135) i nastawy CF
(tagi 252–261) są odświeżane w tle co 5 minut przy najbliższym zwykłym
odczycie koordynatora. Po błędzie kolejna próba następuje po co najmniej
30 sekundach, również przy najbliższym odczycie. Ostatni kompletny zestaw
pozostaje w pamięci, ale niekompletna próba blokuje zapis nastaw do czasu
poprawnego odczytu. Zmiana metody sterowania unieważnia stary zestaw nastaw.
Przed zapisem m³/h integracja ponownie sprawdza aktualny sposób sterowania,
limit maksymalnego przepływu i metadane danego tagu. Limit pozostaje wewnętrzny.

## Język interfejsu od 1.9.76

Wspólny słownik `custom_components/alnor_brdg_discovery/frontend/assets/alnor-localize.js` jest importowany przez panele
oraz rozszerzenia urządzenia i wentylacji. Cały katalog assets musi trafić do
paczki. PL i EN mają zgodne klucze i nazwane parametry; inne języki używają EN.
Język przeglądarki pochodzi z HA locale. Postęp/notes firmware w stanie encji
używają języka serwera HA. Nazwa panelu bocznego jest neutralna: Alnor.

`npm --prefix custom_components/alnor_brdg_discovery/frontend test` obejmuje test słownika oraz regresje kreatora i
wizualizacji. `npm --prefix custom_components/alnor_brdg_discovery/frontend run test:browser` dodaje rzeczywiste importy
ES modules, przełączanie języka, opisy GIF-ów, bezpieczeństwo renderowania i
rozszerzenia natywnych kart. Szczegóły: `custom_components/alnor_brdg_discovery/frontend/README.md`.

## Pierwsze oficjalne wydanie integracji: 2.0.0

Numer integracji to 2.0.0, tag GitHub: `v2.0.0`, paczka ręczna:
`alnor-2.0.0.zip`. HACS/Marketplace używa `alnor_brdg_discovery.zip`.
Wydanie zawiera dotychczasowe funkcje i poprawki z linii testowej 1.9.x.
Biblioteka pyalnor ma niezależny numer 0.1.0 i tag `pyalnor-v0.1.0`;
wydanie biblioteki nie zmienia numeru integracji ani odwrotnie.
Przyjęcie do katalogu Marketplace/Core i certyfikacja HA pozostają osobne.

Przygotowanie paczek nie tworzy tagów, GitHub Release ani publikacji PyPI.
Historyczne wydania testowe można oznaczyć jako Pre-release w GitHub osobno.

## Zewnętrzna zależność pyalnor w 2.0.0

Manifest wymaga `pyalnor==0.1.0` i rejestruje logger `pyalnor`. Importy backendu
korzystają z zainstalowanego pakietu. Cienkie moduły zgodności nadal eksportują
te same klasy wyjątków i funkcje, bez własnej implementacji protokołu.

`pyalnor/` pozostaje projektem źródłowym w repozytorium, ale builder nie kopiuje
go do żadnego ZIP. Kontrola dystrybucji odrzuca jego obecność i wymaga zgodnego
pinu. HA pobiera zależność przy instalacji; potrzebuje wtedy dostępu do PyPI.
Przy ręcznej aktualizacji starego komponentu usuń jego nieużywany podkatalog
`/config/custom_components/alnor_brdg_discovery/pyalnor/`, nie projekt w GitHub
ani wpisy konfiguracji HA. Restart zachowuje identyfikatory urządzeń i encji.

Runner HA kopiuje dokładnie listę plików publikowanego instalatora, bez źródeł
biblioteki. tests/requirements-ha.txt instaluje tę samą wersję z PyPI. Testy
potwierdzają pochodzenie kodu przez metadane dystrybucji i brak lokalnego fallbacku.
Testy adapterów importują pakiet przed dodaniem repozytorium do sys.path, aby
lokalny projekt nie przesłaniał wydania PyPI. Niezależne testy projektu biblioteki
oraz budowanie jego kolejnych wydań pozostają osobnym procesem.
