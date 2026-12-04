# Odporność komunikacji — 1.9.75

Data: 2026-12-04.

## Zmiana IP i przerwy w odczycie

- Odzyskiwanie wyszukuje zapisany MAC. Bieżące ARP ma pierwszeństwo przed
  starym wpisem DHCP, również po próbie połączenia. Inny MAC jest odrzucany.
- Pierwsza próba odzyskania działa także krótko po uruchomieniu HA.
  Równoległe udane próby są łączone; nieudane respektują odstęp ponawiania.
- Zachowany transport utrzymuje tę samą blokadę żądań. Adres wpisu HA jest
  aktualizowany bez zmiany identyfikatorów encji i urządzeń.
- Repairs znika dopiero po poprawnym odczycie danych. Samo znalezienie
  bramki nie oznacza jeszcze odzyskania komunikacji.
- Częściowy odczyt nastaw procentowych zachowuje ostatnie wartości tej samej
  tożsamości RF. Inne urządzenie na tym samym UID ich nie dziedziczy.
- Niepełny odczyt tożsamości RF wstrzymuje usuwanie wpisów rejestru.
  Ponowne odczytanie urządzenia na innym UID zachowuje jego identyfikatory.

## CF

- Tag 145, wewnętrzny limit tagu 135 i nastawy tagów 252–261 są odświeżane
  w tle po 5 minutach, przy najbliższym zwykłym odczycie koordynatora.
- Błąd ponawia odczyt po co najmniej 30 sekundach przy najbliższym odczycie.
  Ostatni pełny zestaw pozostaje w pamięci, ale zapis nastaw jest zablokowany
  do czasu poprawnego odczytu. Zmiana metody sterowania unieważnia stary zestaw.
- Wspólna blokada odczytu/zapisu chroni przed nadpisaniem potwierdzonego zapisu
  przez wcześniejsze odświeżanie. Odzyskanie bramki i zmiana UID unieważniają
  stare zadania odczytu. Zapis sprawdza także generację odzyskania połączenia.
- Przed zapisem ponownie odczytywane są metoda sterowania, limit i metadane
  nastawy. Zmiana metody na procentową blokuje zapis m³/h. Nieudany zapis
  usuwa tymczasową wartość optymistyczną zamiast utrwalać ją bezterminowo.
- Wszystkie operacje CF używają protokołu pytań po numerze tagu RF.
  Nie wprowadzono bezpośrednich adresów BMS z PRS ani konwersji procentów na m³/h.

## Weryfikacja

- 64 scenariusze HA: 63 w pełnym przebiegu oraz dodatkowy scenariusz rejestru
  RF po timeout/zmianie UID. Wszystkie przeszły. Nowy moduł komunikacji
  zawiera 16 przypadków (wliczając parametryzację).
- Kreator konfiguracji: 100% instrukcji i rozgałęzień; nie jest to deklaracja
  100% pokrycia całej integracji.
- 88 testów biblioteki i adapterów oraz 7 kontraktów cyklu życia frontendu: OK.
- Składnia Python, JSON, spójność tłumaczeń i konfiguracji wiązania: OK.
- Oficjalny kod hassfest lokalnie na przygotowanej paczce: 0 błędów
  i 0 ostrzeżeń; integracja poprawna.
- Paczki `dist/alnor-1.9.75.zip` oraz `dist/alnor_brdg_discovery.zip`:
  poprawne CRC, układ, metadane, wersje i zgodność z bieżącymi źródłami.

Lokalne testy HA uruchomiono na HA 2026.10.4 / Python 3.14.10 w pomocniczym,
jawnie oznaczonym trybie Windows. Używają rzeczywistych koordynatorów,
platform, usług i rejestrów HA; sprzęt i wykrywanie są kontrolowane w testach.
Wynik nie zastępuje Linuxowego workflow ani próby DHCP/CF na fizycznej bramce.
Nie wykonano aktualizacji firmware ani publikacji wydania w tej sesji.
