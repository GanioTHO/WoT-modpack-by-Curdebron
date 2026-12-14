# WoT Modpack (Inno Setup 6 + Python)
- `mods/<id>/` = pliki moda + `mod.json` (meta, target mods|res_mods, grupa, default, zgoda autora); `build.py` generuje sekcje do `installer/modpack.iss` i kompiluje ISCC.exe.
- Wersja paczki tylko w `version.txt`; wynik `dist/MojModpack_<wersja_gry>_v<n>.exe` + `CREDITS.txt`. Dodanie moda = nowy folder, bez edycji .iss.
- `.github/workflows/build.yml`: GitHub Actions (Windows) buduje .exe przy każdym pushu na main; artefakt „instalator”.
