# Automatyczne testy Home Assistant

Testujemy istniejący kreator, nie tworzymy nowego interfejsu. Testy sprzętowe
producenta i automatyczne testy HA uzupełniają się.

## Środowisko docelowe: Linux

Zestaw jest przypięty do `pytest-homeassistant-custom-component==0.13.375`,
który instaluje **Home Assistant 2026.10.4**, i Pythona 3.14. To konkretna
wersja odniesienia, nie deklaracja przetestowania wszystkich wersji HA.
Aktualizacja HA wymaga aktualizacji zgodnego zestawu zależności oraz ponownego
uruchomienia testów. Wersja frontendu w requirements odpowiada manifestowi HA.

Z głównego katalogu repozytorium na Linuxie:

```sh
python3.14 -m venv .venv-ha
.venv-ha/bin/python -I -m pip install -r tests/requirements-ha.txt
.venv-ha/bin/python -I scripts/test-ha.py -- -v \
  --cov=custom_components.alnor_brdg_discovery.config_flow \
  --cov-branch --cov-report=term-missing --cov-fail-under=100
```

Workflow `.github/workflows/test-ha.yml` wykonuje to na Ubuntu przy push,
pull request oraz ręcznie przez workflow_dispatch. Raport JUnit i XML pokrycia
są dostępne jako artefakt `ha-test-results`. Samo dodanie workflow lokalnie
nie uruchamia GitHub Actions — pliki muszą zostać wysłane do repozytorium.

## Izolacja i zakres

Runner kopiuje bieżącą integrację do tymczasowego `custom_components` pod
`.cache/ha-tests`. Źródła znajdują się w `custom_components/alnor_brdg_discovery/`,
a scenariusze w `tests/ha/`. Katalog główny nie zawiera już `select.py`.
Zależności i katalogi
robocze nie trafiają do paczki integracji.

Wersja 2.0.0 wymaga `pyalnor==0.1.0` z PyPI (również w
`tests/requirements-ha.txt`). Staging korzysta z dokładnej listy plików ZIP,
bez projektu źródłowego biblioteki. `test_external_library.py` potwierdza wersję,
pochodzenie modułu z zainstalowanej dystrybucji, tożsamość wyjątków/API oraz
setup bramki z tym pakietem. Pobieranie zależności następuje przed testami;
w trakcie testów komunikacja z Internetem i urządzeniami pozostaje zablokowana.

Używamy prawdziwego HA: `hass`, `MockConfigEntry`, FlowManager, platformy,
koordynator, rejestry encji i urządzeń oraz rejestrację paneli. Odpowiedzi
sprzętu, skanowanie i zewnętrzne monitorowanie DHCP są kontrolowane w testach.
Połączenia z bramkami i Internetem są zablokowane; lokalna komunikacja pętli
zdarzeń pozostaje dostępna. Żadna próba nie aktualizuje firmware sprzętu.

Scenariusze obejmują:

- skan, wybór i ręczne dodanie, błędy identyfikacji i ponowienie;
- duplikaty oraz równoległe wykrycie tej samej bramki;
- DHCP, zeroconf, potwierdzenie wykrycia i rekonfigurację;
- formularze i walidację opcji, również niepoprawne adresy URL;
- dodanie jednej i dwóch bramek, rzeczywiste tworzenie encji i urządzeń;
- przeładowanie z zachowaniem identyfikatorów, zmianę adresu i portu;
- wyładowanie i usunięcie, sprzątanie frontendu i ponowne dodanie;
- błąd pierwszego odczytu, nieudane wyładowanie i awarię rejestracji UI;
- migrację starszych wpisów i odrzucenie nieobsługiwanej przyszłej wersji;
- rejestrację czujnika RF i powiązanie go z właściwą bramką.

Od wersji 1.9.75 `tests/ha/test_communication.py` obejmuje także zmianę IP
w trakcie pracy, tożsamość MAC przy nieaktualnym DHCP, przerwy w odczycie,
ponawianie i Repairs, okresowe odświeżanie CF, zmianę jednostek bez restartu,
współbieżne odczyty/zapisy oraz aktualne limity przepływu. Odpowiedzi sprzętu
pozostają kontrolowane; te scenariusze nie zastępują próby na fizycznej bramce.

Testy manifestu firmware obejmują zegar monotoniczny równy 0, krótki czas
działania hosta i długi uptime. Pierwsze pobranie nie może zależeć od czasu od
uruchomienia systemu. Testy sprawdzają też odstęp 6 godzin, ponowienie po błędzie
po 15 minutach oraz włączenie/zmianę URL w opcjach. Zmieniany jest wyłącznie
zegar modułu koordynatora; zegar HA/asyncio pozostaje bez zmian.

Próg **100% dotyczy config_flow.py, wraz z rozgałęzieniami**. Nie oznacza
100% pokrycia integracji, testów wszystkich nastaw VMD ani testów przeglądarki
z rzeczywistym frontendem HA. Dotychczasowe testy biblioteki i JS pozostają osobne.

## Pomocnicza kontrola na Windows

HA importuje moduły systemowe Linuxa niedostępne na Windows. Opcja poniżej
pozwala dodatkowo sprawdzić logikę na lokalnym Windowsie:

```powershell
.venv-ha/Scripts/python.exe -I scripts/test-ha.py --windows-import-check -- -v
```

Tryb jest jawnie oznaczony jako **NONCANONICAL**. Dopuszcza wyłącznie importy
`fcntl`/`resource`; próba wykonania ich operacji kończy się błędem. Dostosowuje
też tworzenie lokalnej pary gniazd przez asyncio. Nie podmienia klas HA,
FlowManagera ani kodu integracji i nie zmienia zainstalowanych plików HA.
Wynik tego trybu nie zastępuje uruchomienia Linuxowego workflow.
