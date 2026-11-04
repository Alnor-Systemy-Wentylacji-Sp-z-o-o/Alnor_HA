# Alnor Frontend — opcjonalny interfejs HA

Samodzielny komponent custom `alnor_frontend`, wersja 0.1.0. Współpracuje
z integracją urządzeń `alnor_brdg_discovery` od 1.9.54. Główna integracja
udostępnia natywne encje i akcje HA; ten projekt dostarcza dodatkowy wygląd.
Można go przenieść do osobnego repozytorium wraz z testami i workflow CI.

## Instalacja / migracja z wersji 1.9.53 i starszych

1. Zaktualizuj główną integrację w `/config/custom_components/alnor_brdg_discovery/`.
2. Skopiuj **cały katalog** `frontend/custom_components/alnor_frontend` z tego
   repozytorium do `/config/custom_components/alnor_frontend/` — obok głównej
   integracji, z zachowaniem własnego manifestu i katalogu `frontend/images`.
3. Uruchom ponownie Home Assistant.
4. Otwórz **Ustawienia → Urządzenia i usługi → Dodaj integrację → Alnor Frontend**.
   Wymagana jest wcześniej dodana przynajmniej jedna bramka Alnor.
5. W formularzu wybierz, czy rozszerzać stronę urządzenia i okno Wentylacja.
6. Odśwież przeglądarkę / aplikację HA, aby usunąć skrypty poprzedniej wersji.

Dodaj ten komponent **raz**, niezależnie od liczby bramek. Nie twórz ponownie
bramek ani sparowanych urządzeń. Samo skopiowanie plików nie włącza frontendu.
Starszy katalog zasobów i `frontend.py` wewnątrz głównej integracji nie są już
używane; nie trzeba zmieniać żadnych wpisów urządzeń ani plików `.storage`.

Bez instalacji komponentu główna integracja nadal działa przez natywne encje,
wybór modelu/UID i przyciski wiązania oraz akcje HA. Dodatkowy wygląd jest opcjonalny.

## Funkcje

- **Alnor wentylacja** w menu bocznym: grafika rekuperatora, odczyty,
  sterowanie, tryby czasowe, czujniki i edycja układu.
- Kreator `/alnor-binding`, dostępny tylko administratorom: dotychczasowe
  procedury wszystkich modeli, GIF-y, UID, potwierdzenie czujnika, status bramki
  i odliczanie. Dostępny także z linku **Dodaj urządzenie** w wizualizacji.
- Po włączeniu rozszerzeń: karta konfiguracji bramki z przyciskiem
  **Dodaj urządzenie** i siedem przycisków w oknie Wentylacja.
- Przy wyłączonych rozszerzeniach: oba panele działają, natywna strona urządzenia
  i okno encji nie są modyfikowane. Wybór zmienia się przez usunięcie i ponowne
  dodanie **tylko Alnor Frontend**, następnie odświeżenie przeglądarki.

Adres wizualizacji `/alnor-ventilation` i klucze ustawień układu w przeglądarce
pozostały takie same. Zasoby mają teraz adres `/alnor_frontend_static/`.
Instrukcje i obrazy edytuje się w `custom_components/alnor_frontend/frontend/`.
Dotychczasowe PNG/GIF-y przeniesiono wraz z panelami.

## Granica między projektami

Ten komponent korzysta ze stanów encji, rejestrów urządzeń/encji oraz akcji HA.
Nie importuje modułów Pythona głównej integracji ani `pyalnor`. Nie otwiera
połączeń z bramką, nie odczytuje rejestrów i nie przejmuje odzyskiwania połączenia.
Zgodność z encjami sprawdza po platformie i identyfikatorach integracji.
Wszystkie zapisy nadal obsługuje główna integracja.

Rejestracja paneli i lokalnych zasobów jest wyłącznie tutaj. Główna integracja
nie ładuje tego projektu, nie zawiera kodu zmiany DOM ani adresów do jego paneli.
Po publikacji biblioteki główny projekt może przechodzić do Core niezależnie
od tego opcjonalnego komponentu custom.

Rozszerzenia `alnor-device-config.js` i `alnor-fan-controls.js` zmieniają
wewnętrzne elementy HA. Pozostają wyłącznie w tym opcjonalnym projekcie i nie są
kandydatem do Core. Jeśli nie można rozpoznać encji lub struktury okna,
pozostają natywne kontrolki. Mogą wymagać aktualizacji po zmianach frontendu HA.

## Wyłączenie / usunięcie

Usuń pozycję **Alnor Frontend** w Urządzeniach i usługach. Usuwa to rejestrację
paneli i skryptów, bez wyłączania głównej integracji i urządzeń.
Odśwież otwarte przeglądarki/aplikacje — załadowany JavaScript pozostaje w ich
pamięci do przeładowania. Po usunięciu plików i restarcie HA nie są też serwowane
statyczne zasoby. HA nie udostępnia API do wyrejestrowania statycznej trasy w locie.

## Testy

Z katalogu tego projektu:

```sh
python scripts/test.py
npm install --ignore-scripts
npm test
npx playwright install chromium
npm run test:browser
```

Testy Pythona sprawdzają cykl życia i decyzje config flow na atrapach API HA;
pełne testy w środowisku HA są kolejnym etapem prac. Testy Node sprawdzają
procedury wiązania i dane wizualizacji. Testy Playwright sprawdzają siedem
przycisków i stronę konfiguracji w prawdziwej przeglądarce z minimalnymi
komponentami HA. Nie zastępują sprawdzenia na działającym serwerze HA.
`PLAYWRIGHT_CHANNEL=msedge` pozwala użyć zainstalowanego Edge;
`PLAYWRIGHT_MODULE` opcjonalnie wskazuje lokalny moduł Playwright.

Oficjalne punkty odniesienia:
- https://www.home-assistant.io/integrations/panel_custom/
- https://contributors.home-assistant.io/frontend/custom-ui/panel/

## Paczka instalacyjna

`python scripts/build.py` tworzy `dist/alnor_frontend-0.1.0.zip`, zawierający
katalog `custom_components/alnor_frontend` i tę instrukcję. Po rozpakowaniu
skopiuj znajdujący się w nim katalog `alnor_frontend` do `/config/custom_components/`,
następnie wykonaj restart i dodanie integracji opisane wyżej. Paczka nie zawiera
biblioteki ani głównej integracji urządzeń.
