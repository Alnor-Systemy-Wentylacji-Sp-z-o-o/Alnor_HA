# Grafiki marki — 1.9.73

Usunięto wszystkie siedem ostrzeżeń `brand_images` zgłoszonych w 1.9.72.

| Plik | Rozmiar |
| --- | --- |
| `brand/icon.png` | 256×256 px |
| `brand/icon@2x.png` | 512×512 px |
| `brand/logo.png` | 256×128 px |
| `brand/logo@2x.png` | 512×256 px |

Ikona @2x zachowuje oryginalny obraz. Z logo wycięto wyłącznie przezroczyste
górne i dolne marginesy; wszystkie widoczne piksele mieszczą się w zachowanym
obszarze. Wersje podstawowe pomniejszono proporcjonalnie. Zachowano kolory
i przezroczystość.

Cztery identyczne warianty `dark_*` usunięto. Home Assistant korzysta wówczas
z odpowiednich obrazów podstawowych przez swój mechanizm zastępczy.

Oficjalny kod hassfest, ten sam commit co w poprzednim etapie,
sprawdził przygotowany payload: **1 integracja, 0 niepoprawnych integracji,
0 błędów i 0 ostrzeżeń**. Nie wyłączono żadnego walidatora.
Podgląd logo sprawdzono wizualnie, a układ i zawartość obu paczek kontroluje
`scripts/check-distribution.py`. Sprawdzono także wymiary PNG w paczce HACS.

Wersja manifestu, frontendu i paczek: **1.9.73**. Zdalny przebieg GitHub
Actions dla tej wersji pozostaje do wykonania po pushu. Nie publikowano wydania.
