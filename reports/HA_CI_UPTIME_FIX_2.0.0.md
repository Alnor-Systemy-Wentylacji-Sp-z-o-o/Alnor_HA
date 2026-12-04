# Naprawa testów HA zależnych od uptime — 2.0.0

Data: 2026-12-04. Wersja przygotowywanej integracji pozostaje 2.0.0.

## Dowód z GitHub Actions

Przekazany junit.xml z przebiegu dla commita
6814361aae1dccae79bbef5edc1f202c1fadcd00 zawiera 70 testów: 68 zaliczonych,
2 nieudane, bez błędów uruchomienia. Oba błędy dotyczą
`test_custom_source_metadata_never_leaks[False/True]`: funkcja pobrania manifestu
nie została wywołana. Przekazane coverage-config-flow.xml potwierdza już wtedy
100% instrukcji (136/136) i rozgałęzień (42/42) kreatora.

## Przyczyna i poprawka

Znacznik ostatniej próby manifestu był inicjalizowany liczbą 0.0. Odejmowanie
go od zegara monotonicznego sprawiało, że świeżo uruchomiony host mógł nie
wykonać pierwszego pobrania, dopóki zegar nie przekroczył 6 godzin. Świeży
runner Linux ujawnił błąd; dłuższy uptime lokalnego Windows go maskował.

Brak próby jest teraz oznaczony None, a 0.0 pozostaje poprawnym czasem próby.
Pierwsze pobranie oraz pierwsze pobranie po zmianie/włączeniu źródła następuje
przy najbliższym odczycie niezależnie od uptime. Kolejne próby zachowują odstęp
6 godzin po sukcesie oraz 15 minut po błędzie. Nie zmieniono instalowania firmware.

## Weryfikacja

- Przed poprawką wymuszenie zegara 0/60 sekund odtwarzało błąd: cztery przypadki
  nieudane; przy 100000 sekund oba warianty testu przechodziły.
- Po poprawce 78 testów HA OK, config flow 100% instrukcji/rozgałęzień.
- Testy prywatności zachowano i rozszerzono o 0/60/100000 sekund. Dodano testy
  granic interwałów, przejścia z błędu do zwykłego interwału oraz opcji źródła.
- 88 testów biblioteki/adapterów i kontrola polityki instalacji firmware: OK.
- Składnia Python, JSON, tłumaczenia i konfiguracja wiązania: OK.

Lokalny przebieg HA używał HA 2026.10.4 / Python 3.14.10 w pomocniczym trybie
Windows NONCANONICAL. Nie zastępuje nowego przebiegu Ubuntu w GitHub Actions.
Nie obniżono progu pokrycia, nie pominięto testów ani nie zmieniono ich na
oczekiwanie błędu. Nie wykonano operacji na fizycznej bramce.

Po Commit i Push poprawki należy sprawdzić nowy przebieg test-ha.yml.
Re-run starego przebiegu nadal sprawdza jego stary commit.
