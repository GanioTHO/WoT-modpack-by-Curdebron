"""Buduje instalator: czyta mods/*/mod.json, generuje installer/generated.iss + build/CREDITS.txt, kompiluje ISCC."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODS = ROOT / "mods"
INSTALLER = ROOT / "installer"
BUILD = ROOT / "build"
REQUIRED = ["nazwa", "opis", "kategoria", "autor", "zrodlo", "target"]


def slug(text):
    t = unicodedata.normalize("NFKD", text.replace("ł", "l").replace("Ł", "L"))
    t = re.sub(r"[^A-Za-z0-9]+", "_", t.encode("ascii", "ignore").decode()).strip("_").lower()
    return t or "x"


def iss(text):  # wartość w cudzysłowie w sekcji .iss
    return str(text).replace('"', '""').replace("\n", " ")


def pas(text):  # literał Pascala
    return str(text).replace("'", "''").replace("\n", " ")


def read_config():
    cfg = {}
    for line in (ROOT / "version.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            cfg[k.strip()] = v.strip()
    for k in ("name", "game", "v"):
        if not cfg.get(k):
            sys.exit(f"BŁĄD: brak '{k}' w version.txt")
    return cfg


def load_mods():
    mods = []
    for d in sorted(p for p in MODS.iterdir() if p.is_dir()):
        f = d / "mod.json"
        if not f.exists():
            print(f"OSTRZEŻENIE: {d.name} nie ma mod.json – pomijam")
            continue
        m = json.loads(f.read_text(encoding="utf-8"))
        missing = [k for k in REQUIRED if not m.get(k)]
        if missing:
            sys.exit(f"BŁĄD: {d.name}/mod.json – brak pól: {', '.join(missing)}")
        if m["target"] not in ("mods", "res_mods"):
            sys.exit(f"BŁĄD: {d.name}/mod.json – target musi być 'mods' lub 'res_mods'")
        if m.get("zgoda_autora") is not True:
            print(f"OSTRZEŻENIE: {d.name} – brak zgody autora na dystrybucję, pomijam")
            continue
        if not any(p.is_file() and p.name != "mod.json" for p in d.rglob("*")):
            print(f"OSTRZEŻENIE: {d.name} – brak plików moda, pomijam")
            continue
        m["id"] = slug(d.name)
        m["dir"] = d.name
        mods.append(m)
    if not mods:
        sys.exit("BŁĄD: brak modów do spakowania")
    return mods


def generate(cfg, mods):
    # drzewko: kategoria -> (mody bez grupy, grupy -> mody)
    cats = {}
    for m in mods:
        c = cats.setdefault(m["kategoria"], {"single": [], "groups": {}})
        if m.get("grupa"):
            c["groups"].setdefault(m["grupa"], []).append(m)
        else:
            c["single"].append(m)
    seen = {}
    for cat, c in cats.items():
        for g in c["groups"]:
            if g in seen and seen[g] != cat:
                sys.exit(f"BŁĄD: grupa '{g}' występuje w kategoriach '{seen[g]}' i '{cat}'")
            seen[g] = cat

    comps, files, desc = [], [], []
    for cat in sorted(cats):
        c, cid = cats[cat], "c_" + slug(cat)
        comps.append(f'Name: "{cid}"; Description: "{iss(cat)}"')
        desc.append((cat, f"Kategoria: {cat}"))
        entries = [(m, cid + "\\" + m["id"], False) for m in c["single"]]
        for g in sorted(c["groups"]):
            gid, members = cid + "\\g_" + slug(g), c["groups"][g]
            cap = f"{g.capitalize()} (wybierz jeden)"
            comps.append(f'Name: "{gid}"; Description: "{iss(cap)}"')
            desc.append((cap, "Grupa wykluczająca się: można wybrać tylko jeden mod."))
            full = next((m for m in members if m.get("domyslny")), members[0])
            for m in members:
                entries.append((m, gid + "\\" + m["id"], True, m is full))
        for e in entries:
            m, name, excl = e[0], e[1], e[2]
            types = ["custom"]
            if (e[3] if excl else True):
                types.insert(0, "full")
            if m.get("domyslny"):
                types.insert(0, "minimal")
            flags = "; Flags: exclusive" if excl else ""
            comps.append(f'Name: "{name}"; Description: "{iss(m["nazwa"])}"; Types: {" ".join(types)}{flags}')
            dest = "{app}\\" + m["target"] + "\\{code:GameVer}"
            files.append(
                f'Source: "..\\mods\\{m["dir"]}\\*"; Excludes: "mod.json"; DestDir: "{dest}"; '
                f'Components: {name}; Flags: ignoreversion recursesubdirs createallsubdirs'
            )
            desc.append((m["nazwa"], f'{m["opis"]}  (Autor: {m["autor"]})'))

    code = ["function ModDescription(const Caption: String): String;", "begin", "  Result := '';"]
    for cap, text in desc:
        code.append(f"  if Caption = '{pas(cap)}' then Result := '{pas(text)}';")
    code.append("end;")

    out = [
        "; WYGENEROWANE przez build.py – nie edytuj ręcznie",
        f'#define PackName "{cfg["name"]}"',
        f'#define GameVerBuild "{cfg["game"]}"',
        f'#define PackVer "{cfg["v"]}"',
        "",
        "[Types]",
        'Name: "full"; Description: "Pełna"',
        'Name: "minimal"; Description: "Minimalna"',
        'Name: "custom"; Description: "Własna"; Flags: iscustom',
        "",
        "[Components]", *comps, "",
        "[Files]", *files,
        'Source: "..\\build\\CREDITS.txt"; DestDir: "{app}\\{#PackName}"; Flags: ignoreversion',
        "",
        "[Code]", *code, "",
    ]
    (INSTALLER / "generated.iss").write_text("\n".join(out), encoding="utf-8-sig")

    credits = [f"{cfg['name']} v{cfg['v']} (WoT {cfg['game']}) – autorzy modów", ""]
    for m in sorted(mods, key=lambda x: x["nazwa"].lower()):
        credits.append(f"{m['nazwa']} – {m['autor']} – {m['zrodlo']}")
    BUILD.mkdir(exist_ok=True)
    (BUILD / "CREDITS.txt").write_text("\n".join(credits) + "\n", encoding="utf-8-sig")


def find_iscc(arg):
    cands = [arg, os.environ.get("ISCC"), shutil.which("ISCC"), shutil.which("iscc")]
    for pf in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if pf:
            cands.append(str(Path(pf) / "Inno Setup 6" / "ISCC.exe"))
    return next((c for c in cands if c and Path(c).exists()), None)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--iscc", help="ścieżka do ISCC.exe")
    ap.add_argument("--no-compile", action="store_true", help="tylko wygeneruj .iss i CREDITS.txt")
    a = ap.parse_args()
    cfg, mods = read_config(), load_mods()
    generate(cfg, mods)
    print(f"OK: {len(mods)} modów -> installer/generated.iss, build/CREDITS.txt")
    if a.no_compile:
        return
    iscc = find_iscc(a.iscc)
    if not iscc:
        sys.exit("BŁĄD: nie znaleziono ISCC.exe (zainstaluj Inno Setup 6 albo podaj --iscc)")
    subprocess.run([iscc, str(INSTALLER / "modpack.iss")], check=True)
    print(f"Gotowe: dist/{cfg['name']}_{cfg['game']}_v{cfg['v']}.exe")


if __name__ == "__main__":
    main()
