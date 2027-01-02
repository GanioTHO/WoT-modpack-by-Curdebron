# WoT Modpack (Inno Setup 6 + Python)
- `mods/<id>/` = pliki moda + `mod.json` (meta, target mods|res_mods, grupa, default, zgoda autora); `build.py` generuje sekcje do `installer/modpack.iss` i kompiluje ISCC.exe.
- Wersja paczki tylko w `version.txt`; wynik `dist/MojModpack_<wersja_gry>_v<n>.exe` + `CREDITS.txt`. Dodanie moda = nowy folder, bez edycji .iss.
- `.github/workflows/build.yml`: GitHub Actions (Windows) buduje .exe przy każdym pushu na main; artefakt „instalator”.
- Mody `"typ": "wotmod"` (np. `mods/curdebron/src`) build.py pakuje do .wotmod; .py kompiluje Python 2.7 z env PY2 (w CI choco python2).
- Lista zamian nazw: `mods/configs/curdebron/nazwy_czolgow.csv` w folderze gry (`curdebron_names.py`, testy `python tests/test_names.py`); CSV jest źródłem prawdy, pola menu to jego kopia. Własnych nazw użytkownika nie dodawać do repo.
