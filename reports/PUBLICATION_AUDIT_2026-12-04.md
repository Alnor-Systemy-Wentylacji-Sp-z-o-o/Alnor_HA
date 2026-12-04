# Audyt gotowości publikacyjnej Alnor 1.9.69

Data: 2026-12-04. Zakres: kod integracji, biblioteka pyalnor, frontend, konfiguracja,
encje i rejestry, akcje, aktualizacje firmware, diagnostyka, testy, wydawanie i dokumentacja.

**Werdykt: obecna wersja wymaga dalszych prac przed publicznym wydaniem.**
Najpilniejsze są bezpieczne renderowanie nazw urządzeń, rzeczywiste testy HA,
sprzątanie frontendu i przygotowanie dystrybucji. Wynik 100% dotyczy biblioteki
protokołu, nie całej integracji.

## 1. Aktualna droga publikacji

Oficjalny komunikat HA z 1 grudnia 2026 wskazuje Marketplace jako drogę dla nowych
integracji. Nowe integracje do Core są wybierane przez zespół HA; nie jest to już
zwykła kolejka nowych PR. Producent może osobno rozważyć Works with Home Assistant.
Publikacja w Marketplace nie oznacza certyfikacji ani przyjęcia do Core.

Źródła:
- [Zmiana procesu przyjmowania integracji](https://contributors.home-assistant.io/blog/2026/12/01/new-integrations-go-to-the-marketplace/).
- [Program producentów](https://works-with.home-assistant.io/).

Dokumentacja Marketplace zawiera jeszcze ogólne odniesienie do rozmowy o Core.
W sprawie sposobu przyjmowania nowych integracji rozstrzygający dla tego audytu
jest nowszy, jednoznaczny komunikat z 1 grudnia. Nie wysłano zgłoszenia ani zapytania.

## 2. Najważniejsze ustalenia

### A1 — Bezpieczne renderowanie nazw urządzeń: poprawić przed publikacją

W [panelu wizualizacji](C:/Users/michal.kowalczyk/Documents/GitHub/Alnor_HA/frontend/assets/alnor-ventilation-panel.js:593)
nazwa i model jednostki trafiają bez kodowania do `innerHTML`. To samo dotyczy nazw
w liście wyboru rekuperatora, linia 600. Funkcja `escape()` już istnieje i jest
prawidłowo używana w kafelkach czujników, ale pominięto ją w tych miejscach.

**Potwierdzenie:** w lokalnej przeglądarce Edge, na rzeczywistym kodzie panelu,
nazwa zawierająca element `img` z handlerem błędu wykonała ten handler. Test zmieniał
wyłącznie flagę w pustej stronie testowej; nie łączył się z HA ani bramką.
Możliwość ataku zależy od tego, kto może dostarczyć lub zmienić nazwę urządzenia.
To potwierdzony problem renderowania, nie dowód zdalnego ataku na bramkę.

Praca: kodować wszystkie dane wstawiane do HTML/atrybutów albo tworzyć tekst przez
`textContent`; sprawdzić też komunikaty błędów i pozostałe dynamiczne interpolacje.
Dodać regresję dla nazwy samego rekuperatora, także w selektorze.

### A2 — Brak testów uruchomionych w rzeczywistym środowisku HA

[Runner](C:/Users/michal.kowalczyk/Documents/GitHub/Alnor_HA/scripts/test-library.py:8)
uruchamia unittest biblioteki i adaptera. Część testów adaptera wykonuje wybrane
metody wyciągnięte przez AST; testy frontendu używają uproszczonych elementów HA.
To użyteczne regresje, ale nie sprawdzają kompletnego ładowania integracji przez HA.
W użytym środowisku nie ma zainstalowanych `homeassistant`, `pytest`, Ruff ani mypy.

Praca: testy na wspieranej wersji HA z `MockConfigEntry` i właściwymi fixtures:
pełne user/manual/discovery/options/reconfigure flow, odzyskiwanie po błędach,
duplikaty i unique ID, setup/unload/reload, rejestry, akcje i firmware. Dla Core
reguła Bronze wymaga pełnego pokrycia config flow; >95% całości to dalszy poziom
Silver. Nie należy przenosić wyniku pokrycia pyalnor na adapter HA.
[Wymagania config-flow-test-coverage](https://contributors.home-assistant.io/core/quality-scale/config-flow-test-coverage/).

### A3 — Niekompletne metadane i konfiguracja dystrybucji

[Manifest](C:/Users/michal.kowalczyk/Documents/GitHub/Alnor_HA/manifest.json:1)
ma pustą listę `codeowners`, nie ma `documentation` ani `issue_tracker`.
W repozytorium nie ma `hacs.json`; główne CI nie uruchamia hassfest ani HACS action.
Własny `scripts/validate.py` nie zastępuje tych walidatorów.

Praca dla Marketplace: opiekun, dokumentacja HTTPS, issue tracker, hacs.json,
ustalenie minimalnej wersji HA i spójnych tagów wydań, oba oficjalne walidatory.
Obecny układ plików w katalogu głównym można rozważyć z `content_in_root`;
alternatywą jest `custom_components/alnor_brdg_discovery/`. Ręcznie przygotowany
ZIP sam w sobie nie konfiguruje instalacji/aktualizacji z katalogu Marketplace.

Źródła:
- [Układ repozytorium i wymagane pliki](https://contributors.home-assistant.io/marketplace/reference/repository-structure/).
- [Walidacja publikacji](https://contributors.home-assistant.io/marketplace/guides/integrations/).

Przy ewentualnym przenoszeniu do Core manifest wymaga osobnego dostosowania:
`version` jest polem wersji custom, a zależność pyalnor musi wskazywać wydaną paczkę.
Nie należy usuwać wersji z obecnej dystrybucji custom.

### A4 — Biblioteka wydzielona logicznie, ale nadal dołączona do integracji

Kod importuje `.pyalnor`, np.
[koordynator](C:/Users/michal.kowalczyk/Documents/GitHub/Alnor_HA/coordinator.py:66),
a manifest nie deklaruje wersjonowanej zależności. MIT i budowanie wheel/sdist są
przygotowane. Publikacji konkretnej wersji na PyPI ani publicznych uprawnień repozytorium
nie potwierdzono w tym audycie; nie są potrzebne żadne hasła do samego przeglądu kodu.

Praca dla ścieżki Core: wydanie pyalnor z publicznego CI, tag odpowiadający wersji,
przypięcie `pyalnor==...`, importy z zainstalowanej paczki i usunięcie kopii dołączonej.
Aktualny [workflow publikacji](C:/Users/michal.kowalczyk/Documents/GitHub/Alnor_HA/.github/workflows/publish-library.yml:4)
sprawdza wersję wpisaną ręcznie, ale nie wymaga zgodności z tagiem wydania.
W metadanych biblioteki warto dodać linki do źródła i zgłoszeń oraz opiekuna.

Marketplace nie należy utożsamiać z Core: samo dołączenie własnego kodu biblioteki
nie jest tu przedstawiane jako automatyczny zakaz publikacji custom integracji.
[Dependency transparency dla Core](https://contributors.home-assistant.io/core/quality-scale/dependency-transparency/).

### A5 — Własny panel jest dopuszczalnym kierunkiem; podmiana natywnych widoków wymaga osobnej decyzji

Rejestracja własnego panelu przez `panel_custom.async_register_panel` ma oficjalny
precedens w KNX. **Nie ma podstaw, aby wymagać od Alnor osobnej integracji tylko
dlatego, że dostarcza własną wizualizację.**

Natomiast
[alnor-device-config.js](C:/Users/michal.kowalczyk/Documents/GitHub/Alnor_HA/frontend/assets/alnor-device-config.js:4)
oraz [alnor-fan-controls.js](C:/Users/michal.kowalczyk/Documents/GitHub/Alnor_HA/frontend/assets/alnor-fan-controls.js:143)
nadpisują `prototype.updated` natywnych elementów i ingerują w ich shadow DOM.
To zależność od szczegółów implementacyjnych HA. Nie jest odpowiednikiem samej
rejestracji panelu KNX i nie ma w projekcie potwierdzenia akceptacji takiej podmiany
przez opiekunów HA. Wyłącznik tych skryptów nie stanowi takiej akceptacji.

Praca: utrzymać własny panel i uzgodnić stabilny/natywny sposób wejścia do niego;
dla Core osobno zaproponować zmiany natywnego frontendu lub uzgodniony punkt rozszerzenia.
Nie trzeba z tego powodu rozdzielać produktu na dwie integracje.
[Precedens KNX](https://github.com/home-assistant/core/blob/dev/homeassistant/components/knx/websocket.py).

### A6 — Sprzątanie frontendu nie jest podłączone do głównego unload

[async_setup](C:/Users/michal.kowalczyk/Documents/GitHub/Alnor_HA/__init__.py:38)
rejestruje panele i moduły globalnie. Istnieje
[async_unload_frontend](C:/Users/michal.kowalczyk/Documents/GitHub/Alnor_HA/frontend/__init__.py:57),
ale główne [async_unload_entry](C:/Users/michal.kowalczyk/Documents/GitHub/Alnor_HA/__init__.py:541)
sprząta wyłącznie platformy i koordynator. Panele/moduły pozostają zarejestrowane
po usunięciu ostatniej bramki. Skrypty nie przywracają też podmienionych prototypów.

Praca: sprzątanie przy usunięciu ostatniej aktywnej instancji, bez usuwania UI
innym bramkom; przetestować to przez faktyczną ścieżkę config entry. Statyczny
route ma osobne ograniczenie HA, opisane już w kodzie; nie należy mylić go z panelami.

### A7 — Tłumaczenia backendu nie obejmują całego interfejsu

PL/EN JSON mają zgodne klucze i ostatnie nazwy Czuwanie/Standby. Jednak wizualizacja,
kreator i rozszerzenia JS zawierają polskie teksty na stałe. Przełączenie języka HA
nie przetłumaczy ich na angielski. Są też polskie opisy modeli w angielskich danych
i komunikaty postępu pochodzące z biblioteki.

Praca: mechanizm lokalizacji frontendu i pełne PL/EN UI. W Core teksty backendu
pochodzą z `strings.json`, a publikacja custom korzysta z dostarczonych translations.
[Teksty widoczne użytkownikowi](https://contributors.home-assistant.io/core/development/checklist/).

## 3. Pozostałe prace techniczne i dokumentacyjne

| Obszar | Dowód w obecnym kodzie | Dalsza praca |
| --- | --- | --- |
| Interwał odczytu | [config_flow.py](C:/Users/michal.kowalczyk/Documents/GitHub/Alnor_HA/config_flow.py:342) pozwala zmieniać scan_interval; quality_scale oznacza appropriate-polling jako done | Dla Core usunąć to pole z formularza i ustalić właściwy domyślny interwał; reguła HA wskazuje konfigurację przez automatykę dla wyjątkowych potrzeb. [Reguła](https://contributors.home-assistant.io/core/quality-scale/appropriate-polling/). |
| Identyfikacja bramki | [scanner.py](C:/Users/michal.kowalczyk/Documents/GitHub/Alnor_HA/scanner.py:129) korzysta z wnętrza cache DHCP oraz Linux `/proc/net/arp`; nawet ręczne dodanie wymaga rozpoznania MAC | Sprawdzić działanie bez ARP/cache, w kontenerze i przez VLAN/routing. Nie przedstawiać manual IP jako pewnego obejścia. Oddzielić ograniczenia sprzętu od ograniczeń skanera. |
| Czas skanowania | [config_flow.py](C:/Users/michal.kowalczyk/Documents/GitHub/Alnor_HA/config_flow.py:95) czeka na skan; skaner najpierw sekwencyjnie weryfikuje klientów DHCP z retry | Zmierzyć przypadek nieodpowiadających hostów; zapewnić postęp/przejście do ręcznego dodawania i testy przerwania. |
| Rejestr encji | [__init__.py](C:/Users/michal.kowalczyk/Documents/GitHub/Alnor_HA/__init__.py:401) przy każdym setup ukrywa/wyłącza metodę sterowania, jeśli aktualnie jest włączona | Oddzielić domyślne ukrycie i jednorazową migrację od późniejszego świadomego wyboru użytkownika. Nie zmieniać seryjnie jego wyborów podczas każdego reload. |
| Nastawy CF | [coordinator.py](C:/Users/michal.kowalczyk/Documents/GitHub/Alnor_HA/coordinator.py:736) zapamiętuje odczyty do przeładowania; tag 135 ogranicza zapis, ale jest odczytywany przy inicjalizacji | Opisać spójność z zewnętrznym sterownikiem. Zweryfikować zmianę limitu/CF poza HA, błędy pierwszego odczytu i zachowanie wszystkich 10 nastaw na rzeczywistych jednostkach. |
| Timed Low | [devices.py](C:/Users/michal.kowalczyk/Documents/GitHub/Alnor_HA/pyalnor/devices.py:168) i panel nadal mają TODO o jednostce, zakres 1–255; Medium/High 1–1080 minut | Rozstrzygnąć dokumentację dla wspieranych wersji VMD i potwierdzić Low na sprzęcie. Nie deklarować wszystkich trybów czasowych jako jednakowo zakończonych. |
| Dane źródła firmware | [update.py](C:/Users/michal.kowalczyk/Documents/GitHub/Alnor_HA/update.py:151) publikuje pełny URL i tekst błędu jako atrybuty encji | Jeśli URL zawiera poświadczenia/token, może je ujawnić w stanie encji. Ograniczyć/oczyszczać te atrybuty; redakcja pobieranej diagnostyki nie zabezpiecza automatycznie atrybutów encji. |
| Dokumentacja | README nadal wymienia wilgotność zewnętrzną i wtórną nagrzewnicę oraz stare etykiety, README_PL zawiera wiele historycznych sekcji | Przepisać opis do finalnego zachowania, opisać CF, buforowanie, ukryte encje, aktualizacje ręczne, wymagania sieciowe i usuwanie urządzeń. |
| Licencja | MIT jest w `pyalnor/LICENSE`; brak głównego LICENSE dla reszty projektu | Ustalić i udokumentować licencję integracji i frontendu oraz zakres praw do materiałów graficznych. Licencja samej biblioteki nie opisuje automatycznie całego repozytorium. |
| Brands i jakość | Lokalne pliki brand istnieją, lecz `quality_scale.yaml` zawiera stany done niepotwierdzone oficjalnymi walidatorami | Dla Marketplace uwzględnić lokalne brands; dla przyszłego Core potwierdzić właściwą ścieżkę brands. Status done powinien mieć dowód, nie być deklaracją przyznanego poziomu HA. |
| Rozmiar | ZIP 1.9.69: 76 711 262 bajty; GIF-y źródłowe: 70 794 391 bajtów | Zmniejszyć rozdzielczość/liczbę klatek/rozmiar animacji i usunąć nieużywane duplikaty. To rekomendacja wydajnościowa, nie stwierdzenie przekroczenia konkretnego limitu HA. |

## 4. Co już jest przygotowane

- Samodzielna biblioteka, MIT, publiczne API i wyjątki, wheel oraz sdist.
- Asynchroniczny transport z serializacją skrzynki tagów, obsługą ACK5, timeoutów
  i weryfikacją zapisów. Zmiana trybu nie uruchamia samoczynnie aktualizacji firmware.
- MAC/RF jako stabilne tożsamości, runtime_data, native fan/select/number/sensor/update,
  tłumaczone akcje i błędy, kontrola wartości i redagowana diagnostyka.
- Ręczne uruchamianie firmware, odczyt faktycznej wersji, kontrola CF i limitu
  przed zapisem, testy zgodności komend trybów i 45-sekundowego oczekiwania na feedback.
- Własne panele przez publiczny helper HA, fallback do natywnych kontrolek i testy UI.

To są pozytywne ustalenia kodowe. Nie oznaczają formalnego przyznania Bronze,
certyfikacji ani potwierdzenia każdej funkcji na wszystkich wersjach sprzętu.

## 5. Weryfikacja wykonana w tym audycie

| Kontrola | Wynik |
| --- | --- |
| Python syntax, JSON, zgodność kluczy tłumaczeń | OK |
| Biblioteka + testy adaptera | 88 testów OK: 61 biblioteki + 27 adaptera |
| Pokrycie biblioteki | 840/840 instrukcji i 266/266 rozgałęzień; 100%, brak wykluczeń produkcyjnych |
| Cykl życia samego modułu frontend | 5 testów OK; mocki API HA, nie pełne HA |
| Regresje firmware i trybów czasowych/feedback | OK |
| Testy JS wizualizacji i wiązania | OK |
| Testy przeglądarkowe paska fan i strony urządzenia | OK, Edge headless, uproszczone elementy HA |
| Dodatkowy test renderowania nazwy jednostki | Potwierdzona możliwość wykonania handlera z nazwy |
| hassfest, HACS action, Ruff, mypy | Nieuruchomione; brak potwierdzenia zgodności |
| Pełna instalacja w aktualnym HA oraz HA beta | Nieprzeprowadzona w tym audycie |
| Fizyczna bramka i VMD standard/CF, wszystkie czujniki | Nieprzeprowadzone w tym audycie |
| Stan publicznego repo, właściciel PyPI, CI, zaakceptowane brands/CLA | Niepotwierdzone |

Weryfikacja była lokalna i nie wysyłała komend do rzeczywistych urządzeń.
Audyt dodaje raport; nie zmienia zachowania wersji 1.9.69 ani nie publikuje paczki.

## 6. Zalecana kolejność dalszych prac

1. Naprawić kodowanie danych w HTML i sprzątanie po usunięciu ostatniej bramki.
2. Uruchomić rzeczywiste testy HA, w pierwszej kolejności pełny config flow i unload.
3. Przygotować manifest, hacs.json, wydania i oficjalne walidatory dla Marketplace.
4. Ujednolicić PL/EN frontendu i dokumentację; uporządkować licencję całego projektu.
5. Zakończyć wydanie pyalnor z tagiem i publicznym CI, podłączyć paczkę do integracji.
6. Potwierdzić macierz sprzętową: VMD standard/CF, wszystkie nastawy i czasy,
   przerwane odczyty, restart BRDG, zmiana IP/UID, wiele bramek i ręczny firmware.
7. Opublikować dopracowaną integrację w Marketplace; jako producent rozważyć
   osobno program partnerski. Rozwiązanie natywnego frontendu i ewentualne wejście
   do Core wymagają uzgodnienia z zespołem HA.
