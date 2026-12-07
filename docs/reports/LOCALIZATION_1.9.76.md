# Tłumaczenia i dokumentacja — 1.9.76

Data: 2026-12-04.

## Zakres

- Wspólny słownik PL/EN: 169 zgodnych kluczy w
  `frontend/assets/alnor-localize.js`. Parametry nazwane mają ten sam zestaw
  w obu językach. Panele i rozszerzenia importują rzeczywisty moduł ES.
- Język: locale użytkownika HA, potem `hass.language`, z fallbackiem EN.
  Obsługiwane są także warianty regionalne. Komunikaty przechowują klucz
  i parametry, aby zmiana języka nie wymagała powtórzenia operacji.
- Tłumaczenia obejmują wizualizację, czujniki, błędy, tryby, potwierdzenie resetu
  filtra, komunikaty edytora układu, wszystkie kroki kreatora, GIF alt text,
  odliczanie, statusy, opisy i przyciski karty konfiguracji oraz pasek wentylacji.
- Przełączenie języka zachowuje krok, UID, odliczanie i wpisany czas.
  Modele/enum w komunikacji i własne nazwy użytkownika nie są zmieniane.
  Domyślna nazwa rekuperatora jest tłumaczona tylko w widoku panelu.
- Nazwa pozycji bocznej jest neutralna: Alnor. Natywne tłumaczenia encji/akcji
  nadal należą do mechanizmu HA; angielskie etykiety modeli zostały poprawione.
- Postęp firmware i zatwierdzone informacje o wydaniu używają języka serwera,
  ponieważ stan encji jest wspólny dla klientów. Interfejs callback pyalnor nie
  zmienił się. Prywatne źródła/metadane pozostają ukryte, URL-e redagowane.
- Zaktualizowano README PL/EN, dokumentację frontendu i dystrybucji. Usunięto
  nieaktualne twierdzenia o braku obsługi update i pięciominutowym odczycie
  procentowego Boost. Opisano CF, realne ograniczenia sieci, usuwanie i Timed Low.

## Weryfikacja

- 70 scenariuszy HA: OK. Kreator: 100% instrukcji i rozgałęzień.
  HA 2026.10.4 / Python 3.14.10; pomocniczy tryb Windows NONCANONICAL.
- 88 dotychczasowych testów biblioteki i adapterów: OK.
- 7 kontraktów cyklu życia frontendu: OK.
- Node: zgodność katalogu i placeholderów, istniejące testy kreatora i wizualizacji: OK.
- Edge headless: wszystkie kroki i modele kreatora w EN, PL/EN i fallback,
  rzeczywiste importy modułów, GIF alt text, brak utraty stanu, timery, błędy,
  pasek wentylacji, aktualizacja istniejącej karty konfiguracji i ochrona HTML.
- Nowe testy HA obejmują język serwera, informacje o wydaniu, redakcję URL
  w trakcie instalacji i zachowanie technicznych kodów/parametrów.
- Oficjalny kod hassfest lokalnie: 0 błędów i ostrzeżeń. Oba układy ZIP
  zweryfikowane pod względem CRC, wersji i zgodności ze źródłami; paczka
  zawiera także słownik i aktualną dokumentację frontendu.

Testy używają kontrolowanych odpowiedzi sprzętu i uproszczonych elementów HA
w przeglądarce. Nie wykonywano operacji na fizycznej bramce ani publikacji
wydania. Kolejny Linux CI powinien zostać uruchomiony po wysłaniu zmian.
