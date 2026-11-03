# pyalnor — pierwszy etap wydzielenia biblioteki

Samodzielny klient asynchroniczny, bez zależności od Home Assistant i bez
zewnętrznych zależności wykonawczych. Wersja robocza: `0.1.0.dev0`.

## Zakres

- Modbus TCP: odczyt FC03, zapis FC06/FC16, wyjątki z kontekstem rejestrów.
- Atomowy odczyt/zapis ustawień RF po tagu i serializacja komunikacji.
- Rozpoznawanie modelu BRDG przez Modbus.
- Procedura aktualizacji firmware z URL i potwierdzenie wersji po restarcie.
- Interpretacja rzeczywistego trybu VMD i potwierdzanie zmiany biegu.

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

To etap pierwszy, nie kompletna warstwa urządzeń. Do biblioteki nadal trzeba
przenieść interpretację map rejestrów i operacje urządzeń z `coordinator.py`
oraz niezależną od HA część obsługi źródeł firmware. Odkrywanie poprzez HA,
rejestry encji, konfiguracja i tłumaczenia należą do integracji.

Przed publikacją trzeba potwierdzić nazwę na PyPI, wybrać licencję zgodną z
Apache 2.0, określić opiekuna i publiczne repozytorium z issue trackerem,
rozszerzyć testy oraz uruchomić automatyczne wydawanie oznaczonych wersji.
Klasyfikator `Private :: Do Not Upload` celowo blokuje publikację tej wersji
roboczej na PyPI. Nie deklarujemy licencji ani właściciela bez ich ustalenia.
