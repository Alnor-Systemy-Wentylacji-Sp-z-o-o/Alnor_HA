# Jedna integracja z interfejsem

Kreator, wizualizacja i siedem przycisków ponownie ładują się automatycznie
z integracją Alnor. Przy aktualizacji kopiuj również cały katalog `frontend`
(z plikami `__init__.py`, `const.py` i podkatalogiem `assets`) oraz `pyalnor`.
Zrestartuj HA i odśwież przeglądarkę/aplikację. Nie dodawaj osobnej integracji
Alnor Frontend. Szczegóły: [frontend/README.md](frontend/README.md).

# Integracja Alnor dla Home Assistant

Ta wersja komunikuje się lokalnie z bramką Alnor BRDG przez Modbus TCP i tworzy natywne encje Home Assistant dla urządzeń RF podłączonych do bramki.

## Instalacja

Repozytorium jest przygotowywane do dystrybucji przez Marketplace/HACS.
Do publicznej instalacji potrzebne są publiczne repozytorium i opublikowane
wydanie GitHub z dołączoną paczką.

W Marketplace/HACS dodaj repozytorium niestandardowe typu **Integracja**:

https://github.com/Alnor-Systemy-Wentylacji-Sp-z-o-o/Alnor_HA

Zainstaluj **Alnor**, uruchom HA ponownie i wybierz
**Ustawienia → Urządzenia i usługi → Dodaj integrację → Alnor**.
Następnie wybierz bramkę z listy albo wpisz jej adres ręcznie.

Przy instalacji ręcznej pobierz `alnor-<wersja>.zip` z wydania GitHub i rozpakuj
w `/config/`. Archiwum zawiera `custom_components/alnor_brdg_discovery/`,
wraz z `frontend` i `pyalnor`. Zrestartuj HA i dodaj integrację **Alnor**.

Osobna paczka `alnor_brdg_discovery.zip` jest przeznaczona dla instalatora
Marketplace/HACS. Pliki w jej głównym katalogu należą do
`/config/custom_components/alnor_brdg_discovery/`.

## Identyfikacja

- BRDG jest identyfikowana po stałym adresie MAC.
- Adres IP jest tylko bieżącym adresem komunikacyjnym.
- Każde urządzenie RF jest identyfikowane po unikalnym adresie RF.
- UID jest wyłącznie aktualnym adresem urządzenia wewnątrz danej BRDG.

Jeżeli ten sam adres RF pojawi się pod innym UID, integracja zachowuje tę samą tożsamość urządzenia i przełącza komunikację na nowy UID. Stary, niepowiązany wpis jest usuwany z rejestru urządzeń i encji.

## Usuwanie urządzenia RF z Home Assistant

Wybierz **Usuń** w menu urządzenia RF. Integracja zapamięta jego adres RF dla tej bramki, dzięki czemu restart, ponowne skanowanie i zmiana UID nie dodadzą go ponownie. Powiązanie w BRDG pozostaje bez zmian, a UID nadal jest zajęty. Urządzenie usunięte przed wersją 1.9.12 trzeba po aktualizacji usunąć jeszcze raz, aby zapamiętać ten wybór.

## Wiele bramek

Każda fizyczna BRDG tworzy osobny wpis integracji. Lista konfiguratora pokazuje model, adres IP oraz MAC. Po zmianie adresu DHCP integracja automatycznie szuka zapisanej bramki po MAC, potwierdza ją na porcie 502 i aktualizuje adres bez tworzenia nowych encji.

## Nowości w wersji 1.8.0

- pełne tłumaczenia polskie i angielskie encji, wyjątków oraz komunikatów Repairs;
- `icons.json` zamiast ikon wpisywanych bezpośrednio w kodzie encji;
- diagnostyka z ukrywaniem adresów IP, MAC i RF;
- reconfigure flow z kontrolą zgodności MAC;
- opcje interwału odpytywania i odzyskiwania adresu;
- automatyczne problemy w panelu **Naprawy**;
- automatyczne usuwanie nieaktualnych urządzeń RF;
- naprawiona obsługa zatrzymywania zadań przy wyładowaniu integracji;
- panel Alnor identyfikuje encje po stabilnych `unique_id`, a nie po polskich nazwach;
- dodana natywna encja `fan`;
- techniczne encje diagnostyczne są domyślnie wyłączone.

## Ograniczenia

To integracja niestandardowa przygotowywana do Marketplace/HACS. Publikacja
w tym katalogu, przyjęcie do Core i certyfikacja Works with Home Assistant
to osobne procesy. Bieżące przygotowanie wydań opisuje `DISTRIBUTION.md`.
W dalszych pracach pozostają między innymi:

- wydanie biblioteki `pyalnor` na PyPI i podłączenie zależności w ścieżce do Core;
- publiczne repozytorium, wydania i weryfikacja Marketplace/HACS;
- pełne PL/EN interfejsu oraz aktualizacja pozostałej dokumentacji;
- mDNS emitowany przez firmware BRDG;
- review, testy sprzętowe i certyfikacja programu Works with Home Assistant.

Pełny opis funkcji, encji, automatyzacji i rozwiązywania problemów znajduje się w `README.md`.


## Status firmware BRDG

Integracja odczytuje numer firmware BRDG z rejestru `40004` (Unit ID 1).
Od 1.9.40, bez własnego źródła aktualizacji, integracja zna wersję 53 dla BRDG-02EM23
i jej adres `http://su-cloud-production-fw.storage.googleapis.com/0001c848/53/firmware.bin`.
Wersje poniżej 53 są oznaczane jako wymagające aktualizacji; wersja 53 lub wyższa
nie jest oznaczana do aktualizacji do 53. Nieznany odczyt nie oznacza starszego firmware.
Od 1.9.41 encja w Diagnostyce pozwala zainstalować znaną wersję 53 na starszej bramce BRDG-02EM23. Otwórz encję dostępności aktualizacji i wybierz instalację. Bramka musi mieć dostęp do Internetu.
Adres HTTP trafia do 46001–46081, a 46000=1 uruchamia aktualizację Ethernet. Postęp pochodzi z 46082; sukces wymaga odczytu wersji 53 z 40004. Pobranie pliku nie jest jeszcze zakończeniem instalacji. Własne źródła innych wersji pozostają informacyjne.
Protokół: Remote Access rev. 22, strony 59–61. Implementacja sprawdzona testami z symulowaną bramką; wymaga testu instalacji na sprzęcie.

## Automatyczne sprawdzanie najnowszej wersji firmware

Wersja 1.9.1 nie wymaga ręcznego wpisywania numeru najnowszego firmware. W opcjach integracji należy jednorazowo podać publiczny adres manifestu, np. pliku hostowanego na serwerze Alnor albo jako plik `raw` w publicznym repozytorium GitHub. Integracja pobiera manifest przy uruchomieniu, potem co 6 godzin, a po błędzie ponawia próbę po 15 minutach. Awaria serwera aktualizacji nie zatrzymuje lokalnego sterowania wentylacją; zachowywana jest ostatnia poprawnie pobrana wersja.

Źródło może wskazywać bezpośrednio plik `brdg_02em23_v53.bin`, stały adres przekierowujący do najnowszego pliku, stronę katalogu zawierającą kolejne pliki `.bin`, prosty plik tekstowy z numerem lub JSON pokazany w `firmware_manifest.example.json`. Dla pliku binarnego wersją jest liczba po `v`, czyli `53`. Przy liście katalogu wybierany jest plik z najwyższym numerem. Sam plik `.bin` nie jest pobierany przez integrację podczas sprawdzania wersji.
## Ustawienia Boost nawiewu i wywiewu

Dla każdej obsługiwanej centrali VMD integracja tworzy dwie encje typu `number`:

- **Nawiew w trybie Boost** — Setting Tag `149`;
- **Wywiew w trybie Boost** — Setting Tag `150`.

Zakres obu ustawień wynosi `0–100%`, a krok `0,5%`. Integracja odczytuje ustawienia przez uniwersalny blok `409xx`, zapisuje wartość przed wysłaniem taga, kontroluje status wysłania i wykonuje odczyt potwierdzający. Odczyty okresowe są lokalnie buforowane przez 5 minut, aby nie generować zbędnego ruchu radiowego; po zmianie wartość jest sprawdzana natychmiast.


## Zachowanie ustawień Boost

Nawiew Boost (tag 149) i wywiew Boost (tag 150) są polami procentowymi 0–100% z rozdzielczością 0,5%. Integracja odczytuje obie wartości jednokrotnie po pierwszym udostępnieniu VMD, zachowuje je w koordynatorze, a każdą późniejszą zmianę potwierdza odczytem zmienionego taga. Zapis wykorzystuje ten sam atomowy blok FC16 co program serwisowy Alnor: rejestry 40949–40952 otrzymują w jednym żądaniu `[tag, 0, wartość RAW, 0]`.

## Kreator wiązania

Administrator otwiera **Ustawienia → Urządzenia i usługi → Alnor → urządzenie Alnor BRDG**, a następnie przycisk **Dodaj urządzenie** w karcie konfiguracji. Kreator wybiera tę bramkę automatycznie. Dostępne są procedury dla rekuperatora oraz natynkowego czujnika HRQ-SENS-CO2. Kreator nie zajmuje miejsca w menu bocznym.

Instrukcje znajdują się w `BINDING_GUIDES` w `frontend/assets/alnor-binding-panel.js`. Każdy krok ma pole `text` oraz opcjonalne `image`, `alt` i `caption`. Przykład: `{ text: "Sprawdź diodę", image: "images/binding/rekuperator-led.jpg", alt: "Zielona dioda rekuperatora", caption: "Dioda świeci światłem stałym" }`. Obraz należy umieścić w podanej lokalizacji wewnątrz folderu frontend.
# Siedem trybów w oknie Wentylacja (1.9.39)

Okno encji „Wentylacja” otwierane z sekcji Klimat zawiera pasek siedmiu
przycisków: Wyłączony, Away, Niski, Średni, Wysoki, Auto i Boost.
Przyciski zachowują podtrzymanie wybranego trybu przez około 45 sekund,
do wcześniejszego potwierdzenia przez rekuperator. Biegi czasowe pokazują
odpowiednią prędkość i opis z pozostałym czasem.

Jest to rozszerzenie interfejsu custom integracji, działające tylko dla encji
Alnor. Korzysta ze struktury okna HA; przy nierozpoznanej strukturze pozostawia
standardowe kontrolki. Po aktualizacji wymagany jest restart HA i odświeżenie
przeglądarki/aplikacji. Układ głównej strony Klimat pozostaje bez zmian.

Test przeglądarkowy: `node scripts/test-fan-controls.cjs` (wymaga Playwright;
opcjonalnie `PLAYWRIGHT_CHANNEL=msedge` dla zainstalowanego Edge).

# Tryby czasowe VMD (1.9.33)

Panel „Alnor wentylacja” zawiera sekcję „Tryb czasowy”: wybierz bieg,
wpisz czas i kliknij „Uruchom bieg czasowy”. Dostępna jest też akcja HA
`alnor_brdg_discovery.set_timed_mode`, kierowana na encję `fan` rekuperatora,
z parametrami `mode` (`low`, `medium`, `high`) oraz `duration` (liczba całkowita).

Dla Medium i High czas podaje się w minutach, od 1 do 1080 (18 godzin).
Dla Low wartość 1–255 trafia bez przeliczenia do rejestru 41501.
**Jednostka Low wymaga potwierdzenia**: instrukcja Alnor v1024 opisuje przy
41501 procenty/UINT8, natomiast przy 41502–41503 minuty/UINT16.
TODO: potwierdzić jednostkę i zakres Low na VMD przed opisaniem go jako minuty.
Źródło: https://www.alnor.com.pl/assets/files/instrukcje-obslugi/Instrukcja-modbus-PremAIR-PL-EN.pdf

Od wersji 1.9.35 integracja uruchamia tryb czasowy przez zapis wyłącznie czasu
do 41501/41502/41503. Sam zapis uruchamia odpowiedni bieg czasowy zgodnie
z instrukcją. Usunięto następujący po nim zwykły zapis do 41500, który może
anulować tryb czasowy. Panel używa akcji `alnor_brdg_discovery.set_timed_speed`
z docelową encją wyboru trybu; wcześniejsza akcja dla `fan` pozostaje dostępna.
Panel pokazuje stan faktyczny z 41000 (11/12/13) oraz istniejący licznik 41004.
Poza trybem czasowym licznik w panelu jest oznaczony jako nieaktywny.
Zwykłe polecenia ręczne oraz Away/Auto/Boost nadal zapisują tylko 41500.

# Akcje, tłumaczenia i diagnostyka — 1.9.55

Akcje `set_operating_mode`, `set_timed_mode` i `set_timed_speed` zachowały nazwy
i parametry. Rejestrowane są teraz przy konfiguracji integracji, niezależnie od
załadowania konkretnej bramki. Nazwy, opisy, pola, etykiety wyboru i błędy akcji
mają tłumaczenia PL/EN.

Bieg czasowy można uruchamiać na encji `fan` przez `set_timed_mode` albo na encji
wyboru trybu przez `set_timed_speed`. Przy wskazaniu urządzenia/obszaru ta druga
akcja pomija selektor bypassu i inne selektory. Jawne wskazanie błędnej encji jest
odrzucane przed zapisem. Czas musi być całkowity: Low 1–255 (wartość surowa,
jednostka niepotwierdzona), Medium/High 1–1080 minut. Dotychczasowa kolejność
zapisów i podtrzymanie ręcznej zmiany biegu przez 45 sekund pozostają.

Diagnostyka ukrywa również tytuły wpisów, URL-e, treści błędów i historii
aktualizacji oraz identyfikatory w kluczach cache. Zachowuje odrębne anonimowe
wiersze map RF–UID, wartości techniczne i liczbowe szczegóły błędów aktualizacji
w `firmware_update_error`. Działa też po nieudanej konfiguracji bez zmiany stanu.
Pełne testy w środowisku Home Assistant pozostają następnym etapem.


## Testy Home Assistant / Home Assistant tests

Środowisko, zakres i polecenia uruchomienia: [TESTING_HA.md](TESTING_HA.md).
Test environment, scope and commands: [TESTING_HA.md](TESTING_HA.md).

## Dystrybucja i licencja

Przygotowanie wydań: [DISTRIBUTION.md](DISTRIBUTION.md). Kod integracji i frontendu: MIT ([LICENSE](LICENSE)). Grafiki i materiały Alnor: [ASSETS_LICENSE.md](ASSETS_LICENSE.md).
