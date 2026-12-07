# pyalnor — pierwszy etap wydzielenia biblioteki

Samodzielny klient asynchroniczny, bez zależności od Home Assistant.
Wersja robocza: `0.1.0.dev6`. Obsługa źródeł firmware korzysta z `aiohttp`.

## Zakres

- Modbus TCP: odczyt FC03, zapis FC06/FC16, wyjątki z kontekstem rejestrów.
- Atomowy odczyt/zapis ustawień RF po tagu i serializacja komunikacji.
- Rozpoznawanie modelu BRDG przez Modbus.
- Procedura aktualizacji firmware z URL i potwierdzenie wersji po restarcie.
- Interpretacja rzeczywistego trybu VMD i potwierdzanie zmiany biegu.
- `AlnorDeviceApi`: mapy odczytów BRDG, obu modeli VMD, VMI CO2,
  VMS CO2 i RH; izolacja błędów opcjonalnych bloków oraz dekodowanie wartości.
- Operacje wiązania, biegi zwykłe/czasowe, bypass, reset filtra,
  ustawienia prędkości oraz odczyt i zweryfikowany zapis Boost.
- `pyalnor.firmware_manifest`: walidacja URL, model wydania, pobieranie
  informacji przez HTTP oraz interpretacja JSON, tekstu i list katalogów.
  Obsługuje przekierowania oraz rozpoznawanie pliku binarnego po adresie lub
  nagłówku; dla rozpoznanego pliku nie odczytuje jego treści.

`async_fetch_firmware_manifest(session, url)` przyjmuje istniejącą sesję
`aiohttp.ClientSession`. Biblioteka nie tworzy ani nie zamyka sesji wywołującego.
Adapter HA przekazuje sesję z `async_get_clientsession`. Samo sprawdzenie
wersji nie uruchamia aktualizacji urządzenia.

`AlnorDeviceApi(lambda: client)` przyjmuje dostawcę aktualnego klienta, aby
odzyskanie adresu IP nie pozostawiało operacji na starym połączeniu.
Opcjonalne callbacki `write_register` i `write_registers` pozwalają integracji
zachować dotychczasową politykę odzyskiwania połączenia. Biblioteka nie zna HA.

Instalacja lokalna z głównego katalogu projektu:

```sh
python -I -m pip install ./pyalnor
```

Przykład odczytu (nie uruchamia aktualizacji):

```python
import asyncio
from pyalnor import AlnorModbusClient

async def main():
    client = AlnorModbusClient("192.168.0.115")
    result = await client.read_batch([("firmware", 1, 40004, 1)])
    print(result["firmware"][0] & 0xFF)

asyncio.run(main())
```

Klient otwiera i zamyka połączenia dla operacji; współbieżne żądania jednej
instancji są serializowane. Należy współdzielić instancję dla danej bramki.
Biblioteka nie rozpoczyna skanowania ani aktualizacji podczas importu.

## Zgodność obecnej integracji

Integracja tymczasowo importuje dołączony pakiet poprzez dotychczasowe moduły
`modbus_client.py`, `modbus_probe.py`, `firmware_update.py` i `modes.py`.
Moduły te wyłącznie eksportują symbole biblioteki, bez kopii protokołu.
Przy ręcznej instalacji integracji należy kopiować również katalog `pyalnor`.
Manifest nie wymaga nieopublikowanej paczki z PyPI.

Po publikacji należy zastąpić importy zgodności importami `from pyalnor ...`,
dodać przypiętą wersję do `requirements` i usunąć dołączoną kopię z integracji.

## Testy i pakowanie

```sh
python scripts/test-library.py
python scripts/test-firmware-update.py
python -I -m build pyalnor
```

Pakowane są wyłącznie moduły `pyalnor`, bez integracji HA, paneli i grafik.
Opcja `-I` chroni narzędzia pakujące przed integracyjnym plikiem `select.py`,
który w katalogu roboczym może przesłonić standardowy moduł Pythona.
Testy biblioteki używają lokalnego serwera TCP oraz symulowanych odpowiedzi;
nie komunikują się z fizyczną bramką. Testy firmware importują rzeczywisty
moduł biblioteki, bez wycinania jego funkcji przez AST.

## Przed publikacją i zgłoszeniem do Core

### Kontrola granicy — zakończona w 1.9.50

- Biblioteka nie importuje HA ani modułów integracji. Testy pilnują też braku
  importów względnych wychodzących ponad pakiet `pyalnor`.
- Stałe protokołu, identyfikatory produktów, definicje wiązania oraz mapowania
  trybów, błędów i statusów mają jedno źródło w bibliotece. Integracyjne
  `const.py` eksportuje je dla zgodności istniejących importów.
- Biblioteka wykonuje komunikację Modbus i HTTP, test portu TCP oraz
  dekodowanie danych. W integracji nie ma bezpośrednich odczytów rejestrów.
- W HA pozostają konfiguracja, wybór interfejsów/podsieci, korzystanie z
  cache DHCP i lokalnej tablicy ARP, odzyskiwanie IP, trwały cache, rejestry
  urządzeń, nazwy i tłumaczenia oraz prezentacja prędkości jako procentów.
- Callbacki zapisu w koordynatorze celowo delegują do klienta biblioteki:
  zachowują politykę odzyskiwania adresu i tłumaczenie błędów na wyjątki HA.
- Publiczne API i hierarchia wyjątków są opisane w `pyalnor/API.md` (1.9.52).
  Dotychczasowe teksty callbacka postępu aktualizacji pozostają dla zgodności UI.

Ta kontrola nie oznacza jeszcze publikacji ani zakończenia całego etapu
biblioteki. Samodzielny projekt z wydzielonym zestawem testów jest przygotowany w 1.9.51.

Mapy odczytów, operacje urządzeń i obsługa źródeł firmware są już w bibliotece.
Zatwierdzony adres firmware 53, harmonogram sprawdzania i cache pozostają
w integracji jako jej konfiguracja i polityka aktualizacji. Odkrywanie poprzez HA,
rejestry encji, konfiguracja, trwały cache, ukrywanie urządzeń, komunikaty i
tłumaczenia pozostają w integracji. Testy adaptera koordynatora dodatkowo
sprawdzają zachowanie nazw, cache oraz ukrywania usuniętych urządzeń.

Przed publikacją trzeba potwierdzić nazwę na PyPI, wybrać licencję zgodną z
Apache 2.0, określić opiekuna i publiczne repozytorium z issue trackerem,
rozszerzyć testy oraz uruchomić automatyczne wydawanie oznaczonych wersji.
Klasyfikator `Private :: Do Not Upload` celowo blokuje publikację tej wersji
roboczej na PyPI. Nie deklarujemy licencji ani właściciela bez ich ustalenia.

## Samodzielny projekt — 1.9.51

Cały katalog `pyalnor/` można skopiować do osobnego repozytorium. Zawiera
własny `pyproject.toml`, README, changelog, testy, skrypty i workflow CI.
Instrukcje samodzielnej instalacji są w `pyalnor/README.md`.
Testy protokołu znajdują się w `pyalnor/tests`, a testy granicy i adaptera HA
w `tests/adapter`. Skrypt `scripts/test-library.py` uruchamia obie grupy.
CI w `.github/workflows/validate.yml` buduje bibliotekę z katalogu `pyalnor`.
Workflow wewnątrz `pyalnor/.github` jest przeznaczony dla wydzielonego repozytorium.
Nie utworzono jeszcze osobnego zdalnego repozytorium ani wydania PyPI.
Publiczne API i wyjątki uporządkowano w 1.9.52.

## Publiczne API i wyjątki — 1.9.52

Wspólna hierarchia `AlnorError`, jawne eksporty i dokumentacja kontraktu znajdują
się w `pyalnor/API.md`. Zachowano dotychczasowe importy wyjątków oraz obsługę
`ValueError` w adapterze aktualizacji. Komunikaty wyjątków są diagnostyczne;
kod powinien używać typów i pól wyjątków. Testy obejmują anulowanie, walidację
bez połączenia, przyczynę błędu sieci i kontekst odrzucenia Modbus.

## Pokrycie testów — 1.9.53

Samodzielne testy biblioteki pokrywają 100% wykonywalnych linii i rozgałęzień.
Pomiar: `python scripts/measure-library-coverage.py`; skrypt pilnuje progu 100%.
Szczegóły: `reports/COVERAGE_LIBRARY.md`. Wynik sprawdzono też na wheel
zainstalowanym poza repozytorium. Testy sprzętowe są osobnym krokiem.
