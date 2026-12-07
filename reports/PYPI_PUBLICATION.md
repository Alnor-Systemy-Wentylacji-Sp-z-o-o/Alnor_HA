# Publikacja pyalnor 0.1.0 na PyPI

Aktualizacja 2026-12-07: `pyalnor==0.1.0` jest już opublikowane na PyPI.
Integracja 2.0.0 korzysta z tej zależności przez `manifest.json`; paczki integracji
nie zawierają kopii biblioteki. Wyniki przełączenia opisuje
[PYPI_DEPENDENCY_2.0.0.md](PYPI_DEPENDENCY_2.0.0.md).
Poniższe kroki zachowano jako instrukcję i zapis przygotowania publikacji.

Stan przygotowania: 2026-12-04. Biblioteka znajduje się w `pyalnor/`, a workflow
w `.github/workflows/publish-library.yml` głównego repozytorium `Alnor_HA`.
Nie trzeba tworzyć osobnego repozytorium. Wersja integracji HA i wersja biblioteki
są niezależne: przygotowana biblioteka to **0.1.0**. Nie wykonano publikacji.

## Co jest przygotowane

- Metadane właściciela/opiekuna: Alnor Systemy Wentylacji Sp. z o.o.; zatwierdzona
  MIT, SPDX, README Markdown, źródła, dokumentacja, zgłoszenia i changelog.
  Nie wpisano zgadywanego adresu e-mail ani nazwy konta PyPI.
- Końcowy numer `0.1.0`, bez `.dev`. Klasyfikacja projektu pozostaje Alpha;
  numer wydania nie oznacza certyfikacji sprzętu ani zamrożenia API 0.x.
- Wheel i sdist, instalacja paczki bez HA oraz testy dostarczone w sdist.
- Workflow testujący zainstalowaną bibliotekę na Pythonie **3.11 i 3.14**,
  wymagający 100% instrukcji/rozgałęzień, Twine strict i kontroli artefaktów.
- Domyślny tryb tylko buduje. Publikacja wymaga ręcznego zaznaczenia `publish`,
  zgodnej wersji, wybrania tagu `pyalnor-v0.1.0` i zgodności tagu z checkoutem.
- Tylko job publikujący dostaje OIDC; wysyła wheel/sdist z tego samego przebiegu,
  bez ich ponownego budowania. Nie używa hasła ani sekretu `PYPI_API_TOKEN`.

Zwykły push, utworzenie tagu i opublikowanie GitHub Release **nie uruchamiają
wysyłania na PyPI**. Tag biblioteki nie pasuje też do wzorców wydań integracji HA.

## 1. Wyślij przygotowany kod i sprawdź bez publikacji

1. Zacommituj zmiany i wykonaj Push przez GitHub Desktop. Workflow musi być
   na domyślnej gałęzi, aby przycisk Run workflow był widoczny.
2. GitHub → Actions → **Publish pyalnor** → **Run workflow**.
3. Wybierz `main`, wpisz `version: 0.1.0` i pozostaw **publish wyłączone**.
4. Po udanym przebiegu pobierz artefakt `pyalnor-0.1.0`:
   `pyalnor-0.1.0-py3-none-any.whl` oraz `pyalnor-0.1.0.tar.gz`.
   Job publish będzie pominięty. Do tej próby konto PyPI nie jest potrzebne.

## 2. Skonfiguruj konto i Trusted Publisher

1. Załóż konto na [pypi.org](https://pypi.org/account/register/), potwierdź e-mail
   i skonfiguruj 2FA. Zachowaj kody odzyskiwania. Nie przesyłaj danych logowania
   ani tokenów w rozmowie. Nie musisz zakładać organizacji PyPI, aby użyć
   repozytorium firmowej organizacji GitHub.
2. Repozytorium GitHub → Settings → Environments → utwórz **pypi**.
   Jeżeli konto/plan pozwala, ustaw uprawnionego recenzenta oraz ograniczenie
   wdrożeń do tagów `pyalnor-v*`. Nie są potrzebne sekrety z hasłem/tokenem.
3. Na [PyPI → Publishing](https://pypi.org/manage/account/publishing/) dodaj
   **pending publisher GitHub** dla nowego projektu:

   | Pole formularza PyPI | Dokładna wartość |
   | --- | --- |
   | PyPI project name | `pyalnor` |
   | Owner | `Alnor-Systemy-Wentylacji-Sp-z-o-o` |
   | Repository name | `Alnor_HA` |
   | Workflow name | `publish-library.yml` |
   | Environment name | `pypi` |

   Owner oznacza właściciela repozytorium GitHub, a nie login PyPI.
   Podaj samą nazwę pliku workflow, nie ścieżkę `.github/workflows/...`.
4. Pending publisher nie rezerwuje nazwy. Odczyt publicznego JSON API PyPI 2026-12-04 zwrócił 404
   dla `pyalnor`, czyli brak widocznego projektu. Nie gwarantuje to możliwości
   rejestracji: PyPI może również blokować nazwy bez publicznego projektu. Jeżeli nazwa należy już do firmy, dodaj publisher do istniejącego
   projektu. Jeżeli jest niedostępna i nie należy do firmy, trzeba najpierw
   wybrać inną nazwę i dostosować metadane/workflow — nie próbować jej nadpisywać.

## 3. Oznacz sprawdzony commit tagiem biblioteki

Po poprawnych testach i wypchnięciu wszystkich plików utwórz tag
**pyalnor-v0.1.0** na sprawdzonym commicie. W terminalu repozytorium:

```sh
git status --short
git tag -a pyalnor-v0.1.0 -m "pyalnor 0.1.0"
git push origin pyalnor-v0.1.0
```

Przed tagowaniem `git status --short` powinien być pusty. Nie używaj tagu
`v0.1.0` integracji i nie przesuwaj istniejącego tagu. Możesz również utworzyć
GitHub Release z nowym tagiem wskazującym sprawdzony commit; samo to nie publikuje
biblioteki na PyPI. Utworzenie tagu/push pozostaje czynnością użytkownika.

## 4. Uruchom właściwe wydanie

1. Actions → **Publish pyalnor** → Run workflow.
2. W polu wyboru gałęzi/tagu wybierz **pyalnor-v0.1.0**.
3. Wpisz `version: 0.1.0` i **zaznacz publish**.
4. Poczekaj na testy obu Pythonów, budowę i weryfikację paczek. Zatwierdź job
   środowiska pypi, jeżeli skonfigurowano wymaganie recenzenta.
5. Po sukcesie sprawdź [stronę projektu](https://pypi.org/project/pyalnor/):
   wersję, firmowe metadane, MIT oraz wheel i sdist. Pierwsze udane użycie
   pending publisher utworzy projekt i zwykłego Trusted Publisher.

Publikacja z `main` z zaznaczonym publish zostanie zablokowana. Wersja wpisana
w formularzu musi odpowiadać `pyproject.toml` i tagowi. Workflow nie pomija
istniejących plików po cichu. PyPI nie pozwala zastąpić opublikowanego pliku;
przy częściowym/niejednoznacznym wyniku najpierw sprawdź stronę projektu.

## Kontrola lokalna i kolejne wydania

Przykład z katalogu głównego (Python 3.11+):

```sh
python -I -m pip install './pyalnor[test]' 'build>=1.2,<2' 'twine>=6.1,<7'
python -I scripts/test-library-release.py
python -I scripts/check-library-release.py --version 0.1.0 --ref refs/heads/main
python -I -m build pyalnor --outdir .cache/pyalnor-release
python -I -m twine check --strict .cache/pyalnor-release/*
python -I scripts/check-library-release.py --dist-dir .cache/pyalnor-release
python -I scripts/check-library-wheel.py --dist-dir .cache/pyalnor-release
python -I scripts/check-library-standalone.py --dist-dir .cache/pyalnor-release
```

Używaj nowego/pustego katalogu wyjściowego. Kontrola wydania odrzuca obce/stare
pliki w katalogu publikacji. Skrypty wheela i sdist czytają wersję z pyproject,
a nie z wpisanego na stałe numeru. Nie wywołują uploadu.

Dla następnego wydania zwiększ wersję w `pyalnor/pyproject.toml`, zaktualizuj
README/API/changelog i domyślną propozycję wersji w workflow. Ponów kontrolę,
utwórz odpowiadający tag i wpisz tę samą wersję w formularzu Actions.

**Po publikacji** dopiero przypniemy `pyalnor==0.1.0` w integracji, zmienimy
importy, usuniemy dołączoną kopię i sprawdzimy instalację z PyPI. Przygotowanie
tego workflow nie przełącza obecnej integracji na nieistniejącą jeszcze paczkę.

## Źródła

- [Metadane projektu PyPI](https://docs.pypi.org/project_metadata/).
- [Pierwsza publikacja przez pending publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/).
- [Użycie Trusted Publishing](https://docs.pypi.org/trusted-publishers/using-a-publisher/).
- [Oficjalny workflow PyPA](https://packaging.python.org/en/latest/guides/publishing-package-distribution-releases-using-github-actions-ci-cd-workflows/).
