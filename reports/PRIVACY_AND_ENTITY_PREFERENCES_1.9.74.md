# Ochrona danych firmware i ustawienia encji — 1.9.74

## Zmiany

- Pełny adres własnego manifestu nie jest publikowany w stanie encji update.
  Pole `manifest_url` ma wartość `**REDACTED**` albo `null`. Adres pozostaje
  w konfiguracji i jest przekazywany bez zmian do pobierania danych.
- Błędy manifestu są zastępowane kodem `manifest_fetch_failed`. Logi nie
  zawierają źródłowego adresu ani tekstu wyjątku. Poprawne daty i numery
  wersji pozostają dostępne.
- Publiczne metadane wydania są ograniczone do zatwierdzonego linku i opisu
  firmware 53. Linki, notatki i niepoprawne daty z własnego źródła mogą
  zawierać dane prywatne, dlatego nie trafiają do stanów HA. Rozpoznawanie
  numeru najnowszej wersji nadal działa.
- Adresy w postępie i historii instalacji są ukrywane. Błąd instalacji
  nie przekazuje surowego wyjątku do komunikatu/tracebacku. Strukturalne
  kody Modbus, rejestr i status pobierania pozostają w diagnostyce.
- Usunięto narzucanie disabled/hidden przy każdym setup dla diagnostyki
  metody sterowania. Domyślne wyłączenie i ukrycie nadal obowiązują przy
  pierwszym utworzeniu encji. Późniejsze decyzje użytkownika są zachowywane;
  wewnętrzny odczyt CF nadal działa.

## Weryfikacja

- 48 testów HA OK w lokalnym, jawnie oznaczonym pomocniczym trybie Windows.
- Nowe przypadki używają rzeczywistych stanów HA, usług update, rejestru encji
  i przeładowań; odpowiedzi sprzętu są kontrolowane w testach.
- Sprawdzono URL z loginem/hasłem, tokenem w ścieżce i nietypowym parametrze,
  fragment oraz token poza URL w tekście wyjątku. Dane nie występują w stanach,
  logach, historii postępu ani standardowym tracebacku zgłoszonego błędu.
- Cztery kombinacje włączenia/wyłączenia i pokazania/ukrycia diagnostyki
  zachowują ustawienia po dwóch przeładowaniach. Sprawdzono również domyślne
  flagi nowej encji i działanie wewnętrznego odczytu metody sterowania.
- 88 dotychczasowych testów biblioteki i adaptera oraz 7 kontraktów cyklu życia
  frontendu: OK. Pokrycie kreatora konfiguracji nadal 100% instrukcji/rozgałęzień.
- Oficjalny kod hassfest lokalnie: 0 błędów i 0 ostrzeżeń.
- Obie paczki ZIP: poprawny układ, CRC, wersje i zgodność z bieżącymi źródłami.

Nowa wersja wymaga kolejnego przebiegu Linux CI po pushu. Nie wykonywano
komend na fizycznej bramce ani publikacji wydania w tej sesji.
