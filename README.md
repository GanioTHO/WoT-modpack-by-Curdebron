# Curdebron Modpack (World of Tanks EU)

## Dla znajomych: instalacja
1. Pobierz `CurdebronModpack_<wersja_gry>_v<n>.exe` i uruchom.
2. Windows może pokazać **SmartScreen** („System Windows ochronił ten komputer”), bo plik nie jest podpisany. Kliknij **Więcej informacji → Uruchom mimo to**.
3. Instalator sam znajdzie folder gry i jej wersję (w razie potrzeby wskaż go ręcznie).
4. Wybierz preset (Pełna / Minimalna / Własna) albo zaznacz mody ręcznie. Opis moda pojawia się pod listą po kliknięciu.
5. Przy kolejnej instalacji wybór jest zapamiętany, a stare pliki paczki usuwane automatycznie.

Zmiana modów: wpisz w wyszukiwarce Windows „WoT modpack by Curdebron”. Odinstalowanie: „Odinstaluj WoT modpack by Curdebron” albo Ustawienia → Aplikacje. Opcja „Wyczyść cache gry” usuwa cache z %APPDATA%\Wargaming.net\WorldOfTanks (ustawienia zostają). Instalator nic nie pobiera i nie wysyła.

## Dla mnie

### Wymagania
Python 3.8+ i [Inno Setup 6](https://jrsoftware.org/isdl.php). Build: `python build.py` (opcje: `--iscc <ścieżka>`, `--no-compile`). Wynik w `dist\`.

### Dodanie moda
1. Utwórz `mods\<id_moda>\` i wrzuć tam pliki moda w strukturze, jaka ma trafić do `mods\<wersja>\` albo `res_mods\<wersja>\`.
2. Dodaj `mod.json`:
```json
{
  "nazwa": "Nazwa w menu",
  "opis": "Opis po polsku",
  "kategoria": "Celowniki",
  "autor": "Autor",
  "zrodlo": "https://link-do-moda",
  "zgoda_autora": true,
  "target": "mods",
  "grupa": null,
  "domyslny": false
}
```
- `target`: `mods` (pliki .wotmod) lub `res_mods`.
- `grupa`: np. `"celownik"`, wtedy w menu można wybrać tylko jeden mod z tej grupy.
- `domyslny`: mod trafia do presetu Minimalna (Pełna = wszystko, z grupy tylko mod domyślny).
- Bez `"zgoda_autora": true` mod jest pomijany z ostrzeżeniem. Dodawaj tylko mody zgodne z fair play Wargamingu.
3. `python build.py`. CREDITS.txt generuje się sam.

### Mod „Własne nazwy czołgów” (`mods/nazwy_czolgow`)
Nazwy są w `zamiany` w mod.json. build.py podmienia je w plikach `.mo` z `mods/nazwy_czolgow/zrodlo_mo/` (skopiuj tam `*_vehicles.mo` z `<gra>\res\text\lc_messages\`). Pliki są w języku Twojego klienta, więc znajomi z innym językiem klienta dostaną nazwy w Twoim języku. Po patchu skopiuj świeże .mo.

### Aktualizacja po patchu
1. Skopiuj świeże `*_vehicles.mo` do `mods/nazwy_czolgow/zrodlo_mo/`.
1. Sprawdź, które mody mają nowe wersje (strony autorów), i podmień ich pliki w `mods\<id>\`.
2. W `version.txt` ustaw `game=` na nową wersję i podbij `v=`.
3. `python build.py` i rozdaj nowy .exe. Instalator sam znajdzie nowy folder wersji (z `paths.xml` gry).

### Aktualizacja Carousel Refined
Pobierz nowy zip z modland, podmień 3 pliki `.wotmod` w `mods/carousel_refined/` (usuń stare wersje), zmień numer w `nazwa` w mod.json, podbij `v=` i zrób push. GitHub zbuduje nowy instalator.

### Razem z Aslainem
Najpierw instaluj Aslaina, potem tę paczkę (Aslain przy instalacji czyści folder modów). Paczka nie rusza modów Aslaina: wspólne pliki z listy `wspolne` w mod.json (np. Gameface, ModsSettingsAPI) instaluje tylko wtedy, gdy w grze jeszcze ich nie ma. Nie zaznaczaj „Wyczyść WSZYSTKIE mody”, bo to usuwa też Aslaina. Odznaczony mod znika przy następnej instalacji.
