# Metadane i dystrybucja — 1.9.72

## Przygotowane pliki

- Manifest: opiekun `@Alnor-Systemy-Wentylacji-Sp-z-o-o`, dokumentacja,
  issue tracker, kategorie, łączność Modbus, posortowane zależności z `http`.
  Konto wskazał użytkownik; jest organizacją GitHub. Nie tworzono pliku
  GitHub CODEOWNERS z organizacją zamiast użytkownika/zespołu.
- `hacs.json`: zawartość w katalogu głównym, instalacja załącznika ZIP,
  nazwa `alnor_brdg_discovery.zip`, dotychczasowe minimum HA 2026.7.0.
- MIT dla kodu integracji i frontendu, zatwierdzone przez użytkownika;
  osobna informacja o materiałach wizualnych Alnor.
- Dwie paczki z tego samego zestawu plików, kontrola wersji i tagu,
  odrzucanie niepoprawnego tagu przed budowaniem oraz kontrola zawartości ZIP.
- Oficjalny obraz hassfest i HACS Action w workflow `Publication validators`.
  Brak ignorowanych kontroli, brak komentarzy wysyłanych do PR.
- Workflow budowania artefaktów do przeglądu, bez automatycznej publikacji.
- Aktualne główne wersje narzędzi GitHub Actions, zweryfikowane przez publiczne
  API GitHuba: checkout v7, setup-python v7, setup-node v7,
  upload-artifact v7, download-artifact v8.

## Poprawki wynikające z walidacji

Dodano deklarację konfiguracji wyłącznie przez config entries oraz zależność
`http`. Klucze tłumaczeń modeli zmieniono na małe litery. Encja select publikuje
teraz np. `vms-02c05`, a koordynator nadal zapisuje dotychczasowy identyfikator
`VMS-02C05`. Zapisane opcje, nazwy widoczne w UI i unique ID pozostają zachowane.
Nowy test HA przełącza wszystkie modele przez rzeczywistą usługę select.
Kreator rozpoznaje nowy i poprzedni format opcji.

Automatyzacje wywołujące bezpośrednio `select.select_option` dla modelu wiązania
muszą używać opcji pisanych małymi literami. Zmiana jest opisana w changelogu
i instrukcji dystrybucji.

## Wykonana weryfikacja

| Kontrola | Wynik |
| --- | --- |
| Oficjalny kod hassfest, bez zmian w walidatorach | 1 integracja, 0 niepoprawnych integracji, 0 błędów |
| Ostrzeżenia hassfest | 7 ostrzeżeń brand_images: rozmiary i identyczne warianty PNG |
| Testy HA na lokalnym Windowsie w jawnym trybie pomocniczym | 41 OK |
| Pokrycie kreatora | 136/136 instrukcji, 42/42 rozgałęzień; 100% |
| Biblioteka i adapter | 88 OK |
| Dotychczasowy cykl życia frontendu | 7 OK |
| JS kreatora, w tym oba formaty modelu | OK |
| Oba ZIP-y: CRC, układ, wersje i zgodność z plikami źródłowymi | OK |
| Tag niezgodny z manifestem | Odrzucony przed budowaniem |
| Składnia i zgodność kluczy tłumaczeń | OK |

Lokalny hassfest uruchomiono na oficjalnych źródłach Core z commitu
`dd2c6bce9863661d1b5efbd1f3c42b6fde3dcab1` oraz osobnym środowisku
HA 2026.12.0. Nie zastępuje to wykonania przygotowanego obrazu Docker w CI.
Środowisko testów funkcjonalnych pozostaje przypięte do HA 2026.10.4.

## Pozostaje do potwierdzenia

- Nowy przebieg `Publication validators` na GitHubie, w tym oficjalny HACS
  Action. Lokalnie nie ma Dockera; nie ogłaszamy zdalnego wyniku HACS.
- Publiczna dostępność repozytorium: anonimowe API zwróciło 404. Nie zmieniano
  widoczności ani ustawień repozytorium. Opis, topics, Issues i wydanie
  z właściwym załącznikiem wymagają potwierdzenia na GitHubie.
- Rozmiary i zbędne duplikaty grafik marki — ostrzeżenia są ujawnione,
  pozostają do etapu brands. Nie wyłączono tego walidatora.
- Pełne PL/EN interfejsu, pozostałe poprawki z audytu i wydanie pyalnor są
  dalszymi etapami; ten raport nie stwierdza pełnej gotowości publikacyjnej.

Nie wykonano commit, push, publikacji wydania ani zgłoszenia do katalogu.
Instrukcje i źródła wymagań: [DISTRIBUTION.md](../DISTRIBUTION.md).
