# Integracja Alnor dla Home Assistant

![Alnor](../custom_components/alnor_brdg_discovery/brand/logo.png)

[English](../README.md) · Wersja **2.0.0**

Integracja komunikuje się lokalnie z BRDG-02EM23 przez Modbus TCP. Udostępnia
natywne encje, wizualizację wentylacji i kreator wiązania RF w jednym komponencie.

Kod integracji, frontend, tłumaczenia i grafiki znajdują się w
`custom_components/alnor_brdg_discovery/`. Projekt biblioteki jest w `pyalnor/`,
testy w `tests/`, narzędzia w `scripts/`, a dokumentacja i raporty w `docs/`.
Polecenia deweloperskie wykonuj z głównego katalogu repozytorium.
[Spis dokumentacji](README.md).
Nie wymaga instalacji osobnej integracji frontendu.

## Wymagania i modele

- HA 2026.7 lub nowszy to zadeklarowane minimum instalacji. Automatyczne testy HA
  używają obecnie HA 2026.10.4 / Python 3.14; nie potwierdza to każdej wersji HA.
- BRDG-02EM23 dostępna z HA na porcie TCP 502.
- Wyszukiwanie i odzyskiwanie MAC wymaga widoczności DHCP/ARP, najlepiej wspólnej
  sieci lokalnej warstwy drugiej. Ręczne wpisanie IP również wymaga rozpoznania
  MAC i nie omija tego ograniczenia. VLAN z routingiem/kontener może wymagać
  zmian sieci. Zalecana jest rezerwacja adresu DHCP.

| Model wewnętrzny | Nazwa użytkowa |
| --- | --- |
| VMD-02RPS66 | Rekuperator prod. do 2022 |
| VMD-02RPS66-2 | Rekuperator |
| VMI-02MC02 | HRQ-SENS-I-CO2 |
| VMS-02C05 | HRQ-SENS-CO2 |
| VMS-02HB04 | HRQ-SENS-RH |

Odczyty zależą od modelu i firmware. Zoning board nie jest oferowany do wiązania.
Nieobsługiwanym produktom integracja nie przypisuje zgadywanej mapy rejestrów.

## Instalacja i aktualizacja

To integracja niestandardowa przygotowana do Marketplace/HACS. Zielone
walidatory nie oznaczają wpisania do katalogu, przyjęcia do Core ani certyfikacji
Works with Home Assistant.

W Marketplace/HACS dodaj repozytorium niestandardowe typu **Integracja**:

https://github.com/Alnor-Systemy-Wentylacji-Sp-z-o-o/Alnor_HA

Zainstaluj **Alnor**, zrestartuj HA i wybierz **Ustawienia → Urządzenia i usługi →
Dodaj integrację → Alnor**. Wybierz bramkę albo wpisz jej adres ręcznie.
Bramki już skonfigurowane są pomijane na liście wykrywania.

Ręcznie rozpakuj paczkę wydania `alnor-2.0.0.zip` do `/config/`. Zawiera ona
`custom_components/alnor_brdg_discovery/`. Paczka `alnor_brdg_discovery.zip`
zaczyna się od `manifest.json` i należy bezpośrednio do
`/config/custom_components/alnor_brdg_discovery/`.

Przy aktualizacji wymień cały komponent wraz z **frontend**, zrestartuj HA
oraz odśwież przeglądarkę/aplikację. Zachowaj istniejące wpisy bramek.
Manifest przypina **pyalnor==0.1.0**. HA instaluje bibliotekę jako zewnętrzną
zależność z PyPI; ZIP nie zawiera już jej kopii. Pierwsza instalacja wymaga
łączności HA z PyPI, a późniejsze sterowanie wentylacją pozostaje lokalne.

Przy ręcznej aktualizacji starszej paczki usuń tylko nieużywany podkatalog
`/config/custom_components/alnor_brdg_discovery/pyalnor/`. Nie usuwaj wpisu
integracji ani konfiguracji HA. Główny katalog `pyalnor/` w repozytorium GitHub
pozostaje projektem źródłowym do rozwijania biblioteki.

## Język i otwieranie interfejsu

Wizualizacja jest pod **Alnor** w pasku bocznym. Administrator otwiera kreator
przez **Dodaj urządzenie** w wizualizacji lub **urządzenie BRDG → Konfiguracja →
Dodaj urządzenie**. Natywny link Odwiedź również prowadzi do kreatora tej bramki.
Kreator nie ma osobnej pozycji w pasku i wymaga uprawnień administratora.

Wizualizacja, kreator, opisy GIF-ów, statusy, błędy i rozszerzony pasek wentylacji
korzystają z języka użytkownika HA (`hass.locale.language`, następnie
`hass.language`). Obsługiwane są PL i EN; pozostałe języki używają angielskiego.
Zmiana języka zachowuje krok, UID, odliczanie, wpisany czas i układ. Własne nazwy
urządzeń, kody modeli, surowe stany diagnostyczne i wartości pomiarów nie są
tłumaczone. Wspólny postęp aktualizacji firmware i zatwierdzone informacje o
wydaniu używają **języka serwera HA**, ponieważ atrybuty encji są wspólne dla
użytkowników. Natywne nazwy encji i akcji tłumaczy standardowo HA.

Słownik frontendu: `custom_components/alnor_brdg_discovery/frontend/assets/alnor-localize.js`. Ścieżki obrazów modeli:
`custom_components/alnor_brdg_discovery/frontend/assets/alnor-binding-panel.js`. GIF-y: `custom_components/alnor_brdg_discovery/frontend/assets/images/`.
Aktualizując interfejs, kopiuj cały katalog frontend.

## Wiązanie urządzenia

Kreator prowadzi obecny Rekuperator i trzy wymienione czujniki. Starszy VMD jest
obsługiwany przez backend, ale kreator nie dodaje niepotwierdzonej procedury
jego przygotowania.

1. Wybierz bramkę i model.
2. Wybierz wolny docelowy UID. To adres nowego urządzenia; nie zmienia UID
   urządzenia już powiązanego.
3. Wykonaj instrukcję z GIF-em. Rekuperator wyłącz i włącz z zasilania; poczekaj
   na stałą zieloną diodę. Na czujniku przejdź do Comfort i przytrzymaj przycisk
   około 5 sekund, do naprzemiennego migania zielono/czerwono. Zrobione uruchamia
   polecenie bramki.
4. Dla czujników potwierdź wiązanie pojedynczym wciśnięciem przycisku na czujniku,
   następnie wybierz Zrobione — sprawdź wiązanie. Pięć zielonych mignięć oznacza
   poprawne zakończenie.
5. Wynik pokazuje odliczanie i pasek. Nowy sukces kończy oczekiwanie od razu;
   pozostałe wyniki są pokazywane po 30 sekundach. Stary sukces z poprzedniej
   próby nie jest uznawany za potwierdzenie nowej.

Każdy krok pokazuje ostatni status bramki, który może dotyczyć wcześniejszej
próby. Dodawanie czujnika jest zablokowane, gdy rekuperator zgłasza tryb wiązania:
wyłącz ten tryb lub zasilanie rekuperatora. Przerwij działa, gdy dostępna jest
jego encja przycisku. Po sukcesie można zakończyć lub powiązać kolejne urządzenie;
kreator nie cofa do zmiany zajętego UID.

## Sterowanie i dane

Natywna encja `fan` obsługuje wyłączenie, trzy biegi ręczne i tryby Czuwanie
(`away`), Auto oraz Boost. Poziomy 33/67/100% natywnego sterowania wybierają bieg,
a nie procent nastawy wysterowania. Rozszerzony pasek pokazuje siedem trybów.
Żądany tryb jest podtrzymywany optymistycznie do 45 sekund w oczekiwaniu na
odczyt; faktyczna odpowiedź urządzenia pozostaje rozstrzygająca.

Wizualizacja zawiera tryby pracy, stan jednostki, bypass, tryb czasowy oraz kafelki
czujników z tej samej bramki. Wilgotność wewnętrzna pochodzi z czujnika
rekuperatora. Wilgotność zewnętrzna i zapotrzebowanie nagrzewnicy wtórnej nie są
udostępniane. Obroty wentylatorów należą do danych rekuperatora i są domyślnie
włączone. Część diagnostyki jest domyślnie wyłączona, a metoda sterowania także
ukryta. Wybory włączenia/ukrycia użytkownika są zachowywane po przeładowaniu.

Dla danego wentylatora grafika pokazuje m³/h, gdy wysterowanie i odczyt przepływu
są dodatnie; w przeciwnym razie pokazuje %. Nie jest to sposób wykrywania CF.
Brak odczytu nie jest zastępowany zerem. Potwierdzony kod 0 to **0 - brak błędów**.

### CF i nastawy biegów

Te same encje number przełączają jednostkę między % i m³/h zgodnie z tagiem 145
(metody przepływowe 1, 2 i 4). Nastawy przepływu korzystają z tagów RF 252–261.
Wewnętrzny tag 135 Absolute maximum flow ogranicza maksymalny zapis i nie jest
osobnym kontrolerem w UI. Zakres i krok wynikają również z metadanych nastawy.

Metoda, limit i CF odświeżają się w tle co 5 minut przy najbliższym zwykłym
odczycie. Po błędzie kolejna próba jest po minimum 30 sekundach przy najbliższym
odczycie. Ostatni pełny zestaw zostaje w pamięci, ale niekompletny odczyt blokuje
zapis nastaw do czasu poprawnego odczytu. Zmiana metody unieważnia stary zestaw.
Przed zapisem ponownie sprawdzane są metoda, limit i metadane. Odczyt i zapis są
serializowane, aby starsze odświeżanie nie nadpisało potwierdzonego zapisu.

Zwykłe nastawy procentowe są odczytywane ze zwykłymi danymi. Procentowy Boost
(tagi 149/150) jest odczytywany przy inicjalizacji, ponawiany przy braku odczytu,
odświeżany po odzyskaniu/przeładowaniu i potwierdzany po zapisie. Nie jest
odświeżany co 5 minut jako synchronizacja z innym sterownikiem.

### Tryby czasowe

Wybierz Niski, Średni lub Wysoki i czas. Średni/Wysoki przyjmują 1–1080 minut.
**Niski czasowy przyjmuje obecnie surową wartość 1–255, a jego jednostka czasu
wymaga potwierdzenia na sprzęcie/w dokumentacji.** Interfejs informuje o tym i
nie zgaduje przelicznika. Pozostały czas używa istniejącego odczytu 41004; tryby
czasowe z 41000 są opisane i podświetlane. Czuwanie/Auto/Boost pozostają osobne.
Zwykła zmiana trybu może zakończyć czasowe nadpisanie.

## Akcje i automatyzacje

Standardowe akcje fan/select/number/button/update pozostają dostępne. W
**Narzędzia deweloperskie → Akcje** są także:

| Akcja | Cel | Dane |
| --- | --- | --- |
| `alnor_brdg_discovery.set_operating_mode` | Wentylator Alnor | `mode`: off, away, low, medium, high, auto, boost |
| `alnor_brdg_discovery.set_timed_mode` | Wentylator Alnor | `mode`: low/medium/high; `duration`: liczba całkowita |
| `alnor_brdg_discovery.set_timed_speed` | Select żądanego trybu pracy | Te same dane; działa również bez encji fan |

Przykład (podmień identyfikator encji na własny):

```yaml
action: alnor_brdg_discovery.set_timed_mode
target:
  entity_id: fan.twoj_rekuperator
data:
  mode: medium
  duration: 30
```

Wartości enum i identyfikatory akcji nie zależą od języka interfejsu.

## Opcje, komunikacja i diagnostyka

Koło zębate obok wpisu bramki w **Ustawienia → Urządzenia i usługi → Alnor**
otwiera opcje: odczyt 10–300 s (domyślnie 30), błędy przed odzyskiwaniem 1–10
(domyślnie 3), odstęp odzyskiwania 30–600 s (domyślnie 60) oraz opcjonalny URL
manifestu firmware. **Rekonfiguruj** zmienia IP/port po potwierdzeniu tego samego MAC.

Bramka ma tożsamość MAC, a urządzenia RF — adres RF, niezależny od UID.
Odzyskiwanie preferuje aktualny ARP przed starym DHCP i zachowuje identyfikatory.
Naprawy znikają dopiero po poprawnym odczycie, nie po samym znalezieniu adresu.
Niepełny odczyt tożsamości wstrzymuje usuwanie wpisów rejestru. Przy awarii dane
mogą być niedostępne; stary odczyt nie jest przedstawiany jako nowy sukces.

Diagnostykę pobierzesz z menu urządzenia. Sprawdź również **Ustawienia → System →
Dzienniki** oraz **Naprawy**. Eksport ukrywa identyfikatory sieci/RF. Własne URL-e
źródeł firmware i dowolne błędy manifestu nie trafiają do atrybutów update;
URL-e w postępie są redagowane. Udostępniając logi, chroń swoją konfigurację.

## Firmware BRDG

Zainstalowana wersja jest odczytywana z bramki. Zatwierdzonym wydaniem wbudowanym
jest 53. **Sam odczyt wersji nigdy nie uruchamia aktualizacji.** Na starszej BRDG
otwórz encję update i świadomie wybierz Aktualizuj. Akcja instaluje tylko
zatwierdzone wydanie. Bramka potrzebuje dostępu do produkcyjnego adresu HTTP
w Internecie i uruchomi się ponownie. Nie wykonuje się obniżenia nowszej wersji.
Zakończenie wymaga faktycznego odczytu wersji; przejściowy status pobierania nie
jest samodzielnym potwierdzeniem sukcesu ani porażki.

Opcjonalny manifest HTTP(S) jest sprawdzany na starcie, następnie po 6 godzinach
przy odczycie; po błędzie próba jest po 15 minutach. Ostatnia poprawna informacja
pozostaje. Inne wydania są informacyjne, nie zezwalają na instalację dowolnego
firmware. Prywatne linki i opisy nie są odzwierciedlane w stanach HA.

## Usuwanie i ograniczenia

Usuń urządzenie RF w jego menu, aby trwale ukryć je w HA dla danej bramki.
Restart, odświeżenie i zmiana UID go nie przywrócą. **Nie usuwa to powiązania
w BRDG** — UID pozostaje zajęty. Bramkę usuwa się przez jej wpis integracji.
Usunięcie ostatniego aktywnego wpisu sprząta panele i rozszerzenia; pozostałe
bramki nadal działają po usunięciu jednej z kilku. Po usunięciu plików zrestartuj HA.

mDNS wymaga, aby firmware rozgłaszał `_alnor-brdg._tcp.local.`. Rozszerzenia
strony urządzenia i natywnego okna wentylacji zależą od struktury DOM HA i
pozostawiają natywne kontrolki przy braku obsługi. Nie są zatwierdzonym API Core.
Pełna próba na rzeczywistych modelach/firmware i sieciach routowanych pozostaje
osobna od testów automatycznych.

Kod ma licencję MIT; grafiki mają osobne warunki w [ASSETS_LICENSE.md](../custom_components/alnor_brdg_discovery/ASSETS_LICENSE.md).
Pakowanie, testy i zakres UI opisują [DISTRIBUTION.md](DISTRIBUTION.md),
[TESTING_HA.md](TESTING_HA.md) oraz [frontend/README.md](../custom_components/alnor_brdg_discovery/frontend/README.md).
