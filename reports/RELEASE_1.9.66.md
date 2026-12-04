# Alnor 1.9.66 — wewnętrzny limit nastaw CF

- Tag 135 (Absolute maximum flow) nadal jest odczytywany wewnętrznie.
- Nie jest publikowany jako encja, atrybut encji ani pole pobieranej diagnostyki.
- Maksimum pola nastawy CF jest mniejszą z wartości: maksimum konkretnego tagu
  nastawy oraz odczytany limit absolutny. To ograniczenie pola, bez osobnej
  prezentacji parametru Absolute maximum flow.
- Zarówno encja Number, jak i metoda zapisu koordynatora odrzucają wartości
  powyżej limitu, także gdy przekroczenie powstałoby po zaokrągleniu do kroku nastawy.
- Dopóki limit nie zostanie poprawnie odczytany, edycja nastaw CF pozostaje zablokowana.
- Sterowanie standardowe w procentach zachowuje dotychczasowe zakresy.

Testy sprawdzają granicę limitu, jego przekroczenie, mniejszy limit samej nastawy,
brak limitu, nieprawidłowe wartości, zaokrąglenie oraz ukrycie wartości w atrybutach
i diagnostyce bez modyfikowania wewnętrznego odczytu.
