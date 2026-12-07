# Pokrycie testami biblioteki pyalnor

Pomiar: 2026-12-03; pyalnor 0.1.0.dev6; integracja 1.9.65; Python 3.12; coverage.py 7.17.1.

## Wynik

- 61 testów samodzielnej biblioteki: wszystkie przeszły.
- 840/840 wykonywalnych linii: **100%**.
- 266/266 rozgałęzień: **100%**.
- 0 pominiętych linii i rozgałęzień; brak wykluczeń w kodzie produkcyjnym.
- Dodatkowo 27 testów adaptera HA: wszystkie przeszły (88 testów łącznie).
- Ten sam wynik 100% potwierdzono na zainstalowanym wheel poza repozytorium, testami dostarczonymi w sdist.

Zakres pomiaru: wszystkie 11 głównych modułów biblioteki. Testy, ich pomocnicze skrypty i kod integracji HA nie są wliczane do mianownika.

| Moduł | Linie | Rozgałęzienia | Wynik łączny |
| --- | ---: | ---: | ---: |
| __init__.py | 11/11 | 0/0 | 100% |
| const.py | 36/36 | 0/0 | 100% |
| decoding.py | 2/2 | 0/0 | 100% |
| devices.py | 258/258 | 76/76 | 100% |
| discovery.py | 14/14 | 0/0 | 100% |
| exceptions.py | 20/20 | 0/0 | 100% |
| firmware_manifest.py | 172/172 | 88/88 | 100% |
| firmware_update.py | 81/81 | 32/32 | 100% |
| modbus_client.py | 190/190 | 64/64 | 100% |
| modbus_probe.py | 32/32 | 4/4 | 100% |
| modes.py | 24/24 | 2/2 | 100% |

## Zakres nowych scenariuszy

- TCP: brak odpowiedzi, przerwanie nagłówka/treści, nieprawidłowa długość i funkcja, obcy UID, niezgodne potwierdzenia FC06/FC16, jawne wyjątki Modbus.
- RF: realne lokalne transakcje skrzynki po tagu, opóźniona/identyczna odpowiedź, przeterminowany status sukcesu, błąd i timeout zapisu, serializacja względem zwykłego odczytu.
- Cykl życia: anulowanie, zwolnienie blokad, kolejne operacje po błędzie, błędy zamykania połączenia, zachowanie pierwotnej przyczyny wyjątku.
- Urządzenia: opcjonalne bloki wszystkich rodzin, błędne wartości, ustawienia procentowe i ich weryfikacja, granice parametrów, zwykłe i czasowe biegi oraz mapowanie informacji zwrotnej.
- Firmware: warianty JSON/HTML/nazwy plików, awarie HEAD/GET, limit strumienia i kodowanie znaków, postęp pobierania, rozłączenie podczas restartu i odrzucenie odczytu potwierdzającego.

Drobne zmiany produkcyjne: usunięto niemożliwy pusty sukces `readexactly(n>=1)` oraz zbędne sprawdzenia długości skrzynki po odczycie sprawdzającym dokładnie 10 rejestrów. Uporządkowano kolejność walidacji FC16 i dodano odrzucenie niecałkowitych wartości przed otwarciem połączenia. Nie użyto wykluczeń pokrycia ani atrap wymuszających niemożliwy pusty sukces strumienia.

Poprzedni pomiar: 79,8% linii, 63,4% rozgałęzień, wynik łączny 76,0%, 28 testów. Obecny wynik oznacza wykonanie wszystkich linii i rozgałęzień w testach, nie dowód braku wszystkich możliwych usterek ani sprawdzenie fizycznego sprzętu.

## Powtórzenie

Z głównego katalogu repozytorium:

```powershell
.venv-library/Scripts/python.exe -I -m pip install coverage
.venv-library/Scripts/python.exe scripts/measure-library-coverage.py
```

Raport HTML: `htmlcov/library/index.html`; JSON: `htmlcov/library/coverage.json`.
Skrypt kończy się błędem, jeśli istnieją niepokryte linie lub rozgałęzienia. CI integracji uruchamia ten pomiar. Samodzielny projekt ma opcję instalacji `.[test]`, konfigurację coverage w pyproject i próg 100% we własnym CI.

Weryfikacja dodatkowa: budowanie wheel/sdist, izolowany import, testy aktualizacji, trybów czasowych i informacji zwrotnej HA oraz walidacja składni/tłumaczeń przeszły. Nie wykonywano testów z fizyczną bramką.
