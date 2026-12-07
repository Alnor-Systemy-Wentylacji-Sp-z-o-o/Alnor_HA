# Alnor 1.9.65 — odczyt tagu 145

Zgłoszony błąd: Modbus exception 5, Unit ID 2, FC03, skrzynka odpowiedzi 40901,
10 rejestrów. Odczyt po tagu próbował najpierw pobrać poprzednią zawartość skrzynki.
ACK na tym etapie kończył operację przed wysłaniem tagu. ACK podczas późniejszego
oczekiwania również natychmiast kończył próbę.

Poprawka traktuje kod 5 jako brak gotowego wyniku w tej konkretnej operacji:

1. Jeżeli nie ma poprzedniej odpowiedzi, nadal wysyła numer tagu do skrzynki żądań.
2. Wysyła tag tylko raz i odpytuje skrzynkę odpowiedzi w ramach tego samego limitu czasu.
3. ACK nie zeruje odliczania; trwały brak odpowiedzi kończy się jawnym timeoutem.
4. Pozostałe wyjątki, np. 2 (nieprawidłowy adres), są nadal zgłaszane.

Nadal używana jest metoda odczytu po tagu (dla metody sterowania: tag 145).
Nie zastosowano bezpośrednich adresów BMS ustawień z PRS.

Test lokalnego serwera TCP odtwarza identyczny wyjątek na poprzednim kodzie.
Na poprawionym kodzie test przechodzi i potwierdza jedno wysłanie tagu, oczekiwanie,
odczyt poprawnej odpowiedzi, timeout oraz zwolnienie blokady po błędzie.
Nie wykonano próby na rzeczywistej bramce użytkownika.
