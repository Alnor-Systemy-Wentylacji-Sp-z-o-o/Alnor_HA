# pyalnor — pierwszy etap wydzielenia biblioteki

Samodzielny klient asynchroniczny, bez zależności od Home Assistant.
Wersja robocza: `0.1.0.dev2`. Obsługa źródeł firmware korzysta z `aiohttp`.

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
python -I -m pip install .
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
python -I -m build
```

Pakowane są wyłącznie moduły `pyalnor`, bez integracji HA, paneli i grafik.
Opcja `-I` chroni narzędzia pakujące przed integracyjnym plikiem `select.py`,
który w katalogu roboczym może przesłonić standardowy moduł Pythona.
Testy biblioteki używają lokalnego serwera TCP oraz symulowanych odpowiedzi;
nie komunikują się z fizyczną bramką. Testy firmware importują rzeczywisty
moduł biblioteki, bez wycinania jego funkcji przez AST.

## Przed publikacją i zgłoszeniem do Core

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
