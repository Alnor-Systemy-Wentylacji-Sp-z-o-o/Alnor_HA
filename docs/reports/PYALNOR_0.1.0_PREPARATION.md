# Przygotowanie publikacji pyalnor 0.1.0

Data: 2026-12-04. Nie wykonano publikacji, pushu ani tworzenia tagu.

## Zmiany

- Numer biblioteki: 0.1.0 (pierwsze wydanie publiczne; klasyfikacja Alpha).
  Kod protokołu, publiczne API i wyjątki nie zmieniły zachowania.
- Firmowy autor/opiekun, MIT/SPDX, README Markdown, wymagania Python/aiohttp,
  linki do repozytorium, API, zgłoszeń i changelogu. Bez zgadywanego e-maila.
- Ręczny workflow Publish pyalnor: domyślnie buduje bez publikacji. Testuje
  zainstalowaną bibliotekę na Linux/Python 3.11 i 3.14, wymaga pełnego pokrycia,
  weryfikuje metadane i tag, Twine strict oraz wheel i testy z sdist.
- Do publikacji wymagane są jednocześnie publish=true, zgodny numer oraz tag
  pyalnor-v0.1.0 wskazujący checkout. Uprawnienie id-token jest tylko w jobie
  publikacji, w środowisku pypi. Pobiera wyłącznie artefakt z tego przebiegu.
- Skrypty artefaktów czytają wersję z pyproject.toml; nie używają dev6 na sztywno.
  Kontrola publikacji odrzuca stare lub dodatkowe pliki w katalogu wydania.
- Instrukcja konta, pending publisher, tagowania i obu trybów Actions:
  `reports/PYPI_PUBLICATION.md`.

## Weryfikacja lokalna

- Zbudowano `pyalnor-0.1.0-py3-none-any.whl` i `pyalnor-0.1.0.tar.gz` w
  `.cache/pypi/0.1.0/`. Wykorzystano build 1.6.1, setuptools 84.2.1,
  wheel 0.48.0 i Twine 6.2.0; lokalny build używał --no-isolation z już
  zainstalowanymi wymaganiami. CI używa standardowego izolowanego builda.
- `twine check --strict`: obie paczki OK.
- Zgodność z metadanymi źródłowymi i import API bez HA: OK.
- Końcowy wheel instalowany w katalogu tymczasowym i testowany testami z sdist:
  61 testów OK na Pythonie 3.12 i 3.14; 840/840 instrukcji i 266/266 rozgałęzień,
  100%. Nie wykluczono produkcyjnych gałęzi.
- 7 testów blokad wydania: zgodność wersji/tagu/commitu, brak autora/licencji,
  niewłaściwe URL-e, stare artefakty i rozbieżne metadane: OK.
- YAML i warunki workflow: ręczny trigger, domyślny brak publikacji i ograniczone
  OIDC: OK. Składnia skryptów Python i diff: OK.
- API `https://pypi.org/pypi/pyalnor/json` zwróciło HTTP 404. Brak publicznego
  projektu nie rezerwuje nazwy i nie dowodzi, że PyPI pozwoli ją zarejestrować.

Nie uruchomiono GitHub Actions ani lokalnej macierzy Python 3.11. Docelowy
przebieg Ubuntu 3.11/3.14 należy uruchomić po pushu w trybie publish=false.
Nie kontaktowano się ze sprzętem i nie użyto danych logowania PyPI.
Obecna integracja nadal używa dołączonej biblioteki; jej przełączenie na PyPI
nastąpi dopiero po potwierdzonym opublikowaniu wydania.
