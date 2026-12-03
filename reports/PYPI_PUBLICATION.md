# Publikacja pyalnor na PyPI

Biblioteka jest samodzielnym projektem w katalogu `pyalnor`.
Można publikować ją z obecnego repozytorium `Alnor_HA`.
Workflow znajduje się w głównym katalogu `.github/workflows`, dzięki czemu
GitHub Actions wykryje go również bez wydzielania nowego repozytorium.

## Stan przygotowania

- Dodano ręcznie uruchamiany workflow `Publish pyalnor`.
- Buduje wheel i sdist dopiero po przejściu testów, pokrycia 100% i kontroli metadanych.
- Publikacja korzysta z Trusted Publishing; nie wymaga zapisywania tokenu PyPI w repozytorium.
- Wybrano licencję MIT dla biblioteki; dodano `pyalnor/LICENSE` i metadane SPDX.
- Usunięto blokadę `Private :: Do Not Upload`. Publikacja nadal wymaga ręcznego uruchomienia i konfiguracji PyPI.
- Nie opublikowano jeszcze żadnej paczki. Dostępność nazwy `pyalnor` nie jest potwierdzona.

## Jednorazowe przygotowanie

1. Licencja biblioteki: MIT (wybrana). Plik `pyalnor/LICENSE` wskazuje
   Alnor Systemy Wentylacji Sp. z o.o. jako właściciela praw autorskich.
2. Ustalamy numer pierwszego wydania. Obecnie w kodzie jest `0.1.0.dev6`.
   Numer przekazany do workflow musi dokładnie odpowiadać metadanym.
3. Załóż konto na https://pypi.org/account/register/, potwierdź adres e-mail
   i skonfiguruj uwierzytelnianie dwuskładnikowe. Nie przesyłaj haseł ani tokenów w rozmowie.
4. W GitHub repozytorium utwórz environment o nazwie `pypi`
   (Settings → Environments). Można ustawić zatwierdzanie wydania przez uprawnioną osobę.
5. Na https://pypi.org/manage/account/publishing/ dodaj pending publisher GitHub:

   | Pole | Wartość |
   | --- | --- |
   | PyPI project name | `pyalnor` |
   | Owner | `Alnor-Systemy-Wentylacji-Sp-z-o-o` |
   | Repository name | `Alnor_HA` |
   | Workflow name | `publish-library.yml` |
   | Environment name | `pypi` |

   Jeżeli nazwa jest zajęta, najpierw wybierz inną nazwę i dostosuj metadane,
   workflow oraz dokumentację. Pending publisher nie rezerwuje nazwy.
6. Wyślij przygotowane zmiany na GitHub przez GitHub Desktop. Workflow musi być
   obecny na domyślnej gałęzi, aby pojawił się przycisk ręcznego uruchomienia.

## Wydanie

1. GitHub → Actions → Publish pyalnor → Run workflow.
2. Wybierz gałąź zawierającą sprawdzoną wersję i podaj dokładny numer wydania.
3. Zatwierdź job w environment `pypi`, jeśli skonfigurowano takie wymaganie.
4. Sprawdź opublikowany wheel i sdist na stronie projektu PyPI.
5. Dopiero po potwierdzeniu publikacji przełączymy integrację na zależność z PyPI
   oraz zweryfikujemy instalację w Home Assistant. Ten workflow nie zmienia integracji.

Publikacja uruchamia się wyłącznie ręcznie; zwykły push nie wysyła paczki.
Tej samej wersji pliku nie należy próbować nadpisywać — kolejne wydanie wymaga nowego numeru.

Źródła:
- https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/
- https://docs.pypi.org/trusted-publishers/using-a-publisher/
