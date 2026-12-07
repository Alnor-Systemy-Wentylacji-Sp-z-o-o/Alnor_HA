# Alnor 1.9.62

- Zwiększono odstępy w podsumowaniu i formularzu trybu czasowego.
- Kartę pomiarów VMD nazwano „Dane rekuperatora”.
- Usunięto sensory wilgotności zewnętrznej i zapotrzebowania nagrzewnicy wtórnej;
  istniejące wpisy rejestru dla tych sensorów są usuwane podczas uruchomienia integracji.
- Obroty wentylatorów są zwykłymi pomiarami. Włączane są wpisy wyłączone dawniej
  domyślnie przez integrację; celowe wyłączenie przez użytkownika jest zachowane.
- Konfiguracja: nawiew/wywiew kolejno dla biegu niskiego, średniego, wysokiego,
  Boost i czuwania. Reset licznika filtra jest ostatni. Czuwanie ma ikonę power-standby.
- Jednostka nastaw zależy od odczytanego tagu 145 (Fan Steering method).
  Dla wartości 1, 2 i 4 nastawy używają m³/h, dla 0 i 3 pozostają procentowe.
  Zatrzymanie wentylatorów i zerowy odczyt przepływu nie zmieniają typu nastaw.
- Nastawy CF korzystają z tagów 252–261 oraz ich zakresów i rozdzielczości.
  Tag 135 (Absolute maximum flow) jest odczytywany informacyjnie, bez zapisu.
  Zapis CF wymaga kontrolnego odczytu tego samego tagu i nie zapisuje procentowego odpowiednika.
- Źródło: PRS VMD Platform rev35, sekcje 2.4.2, 2.4.10 i tabela ustawień;
  kodowanie skrzynki RF: Remote Access rev22, Appendix A.

## Pierwsze uruchomienie i weryfikacja sprzętowa

Po instalacji zrestartuj HA i odśwież przeglądarkę (Ctrl+F5).
Odczyt metody sterowania i nastaw CF odbywa się w tle. Poszczególne odczyty RF
mogą trwać kilkanaście sekund; nastawy pozostają niedostępne do ustalenia
właściwej jednostki i zakresu. Nieudane odczyty są ponawiane przy kolejnych odświeżeniach.
Nastawy są zapamiętywane na czas działania integracji; zmiana konfiguracji CF
w zewnętrznym narzędziu wymaga przeładowania integracji, aby ponownie odczytać metadane.

Testy lokalne obejmują kodowanie, granice, zapis i odczyt kontrolny oraz routing
adaptera HA i widoki przeglądarki. Nie zastępują próby z rzeczywistym CF:
sprawdź jednostkę m³/h, odczytaną nastawę i odczyt po zmianie jednej nastawy.
Na jednostce standardowej sprawdź zachowanie istniejących procentowych nastaw.
