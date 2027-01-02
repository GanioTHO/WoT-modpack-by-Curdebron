"""Buduje instalator: czyta mods/*/mod.json, generuje installer/generated.iss + build/CREDITS.txt, kompiluje ISCC."""
import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import unicodedata
import zipfile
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


BAD_TEXT = re.compile(r'\{#|[\r\n\x00"]')
PATH_FIELDS = ("funkcje_plik", "usun_przy_odinstalowaniu", "wspolne", "z_systemu", "wotmod_id")


def check_text(where, value):
    if BAD_TEXT.search(value):
        sys.exit(f"BŁĄD: {where} – niedozwolone znaki ({{#, cudzysłów, nowa linia)")


def check_path(where, value, allow_const=False):
    check_text(where, value)
    v = value.replace("/", "\\")
    if ".." in v.split("\\") or ":" in v or v.startswith("\\") or ";" in v or "'" in v:
        sys.exit(f"BŁĄD: {where} – niedozwolona ścieżka: {value}")
    if "{" in v and not (allow_const and re.fullmatch(r"\{fonts\}\\[\w.-]+", v)):
        sys.exit(f"BŁĄD: {where} – stałe Inno niedozwolone: {value}")


def validate_mod(name, m):
    """mod.json trafia do .iss: odrzuca wstrzyknięcia ({#...}, nowe linie, cudzysłowy) i ścieżki poza grą."""
    def walk(where, v):
        if isinstance(v, str):
            check_text(where, v)
        elif isinstance(v, list):
            for i, x in enumerate(v):
                walk(f"{where}[{i}]", x)
        elif isinstance(v, dict):
            for k, x in v.items():
                check_text(where, str(k))
                walk(f"{where}.{k}", x)
    for k, v in m.items():
        if k != "zamiany":  # zamiany idą do Pythona przez repr(), nie do .iss
            walk(f"{name}/mod.json:{k}", v)
    for k in ("funkcje_plik", "wotmod_id"):
        if m.get(k):
            check_path(f"{name}:{k}", m[k])
    for x in m.get("usun_przy_odinstalowaniu", []) + m.get("wspolne", []):
        check_path(f"{name}:usun/wspolne", x)
    for src, tgt, sub in m.get("z_systemu", []):
        check_path(f"{name}:z_systemu", src, allow_const=True)
        if tgt not in ("mods", "res_mods"):
            sys.exit(f"BŁĄD: {name}:z_systemu – cel musi być mods lub res_mods")
        check_path(f"{name}:z_systemu", sub)
    for sub in m.get("podkomponenty", []):
        if not re.fullmatch(r"[a-z0-9_]+", str(sub.get("id", ""))):
            sys.exit(f"BŁĄD: {name}:podkomponenty – id tylko [a-z0-9_]")
    if m.get("kategoria") and "\\" in m["kategoria"]:
        sys.exit(f"BŁĄD: {name}:kategoria – bez ukośników")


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
    if not re.fullmatch(r"\d+(\.\d+){1,3}", cfg["game"]) or not re.fullmatch(r"\d+\.\d+\.\d+", cfg["v"]) \
            or not re.fullmatch(r"\w+", cfg["name"]):
        sys.exit("BŁĄD: version.txt – name [A-Za-z0-9_], game X.Y.Z[.W], v X.Y.Z")
    return cfg


def read_mo(data):
    e = "<" if struct.unpack("<I", data[:4])[0] == 0x950412DE else ">"
    n, oo, to = struct.unpack(e + "3I", data[8:20])
    out = []
    for i in range(n):
        kl, ko = struct.unpack(e + "2I", data[oo + 8 * i:oo + 8 * i + 8])
        vl, vo = struct.unpack(e + "2I", data[to + 8 * i:to + 8 * i + 8])
        out.append((data[ko:ko + kl], data[vo:vo + vl]))
    return out


def write_mo(entries):
    entries = sorted(entries)
    n = len(entries)
    pos = 28 + 16 * n
    ktab, vtab, blob = [], [], b""
    for k, _ in entries:
        ktab.append((len(k), pos + len(blob)))
        blob += k + b"\0"
    for _, v in entries:
        vtab.append((len(v), pos + len(blob)))
        blob += v + b"\0"
    head = struct.pack("<7I", 0x950412DE, 0, n, 28, 28 + 8 * n, 0, pos)
    return head + b"".join(struct.pack("<2I", *x) for x in ktab + vtab) + blob


def build_mo_patch(d, m):
    """Podmienia teksty (msgstr == klucz z 'zamiany') w plikach .mo z mods/<id>/zrodlo_mo/."""
    srcs = sorted((d / "zrodlo_mo").glob("*.mo"))
    if not srcs:
        print(f"OSTRZEŻENIE: {d.name} – brak plików .mo w zrodlo_mo/, pomijam")
        return False
    repl = {k.encode("utf-8"): v.encode("utf-8") for k, v in m.get("zamiany", {}).items()}
    found, out_dir = set(), BUILD / "mods" / d.name / "text" / "lc_messages"
    shutil.rmtree(BUILD / "mods" / d.name, ignore_errors=True)
    for f in srcs:
        entries, changed = read_mo(f.read_bytes()), False
        for i, (k, v) in enumerate(entries):
            if v in repl:
                entries[i] = (k, repl[v])
                found.add(v)
                changed = True
        if changed:
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / f.name).write_bytes(write_mo(entries))
    for k in repl:
        print(f"  {d.name}: '{k.decode()}' -> " + ("OK" if k in found else "NIE ZNALEZIONO w .mo"))
    if not found:
        print(f"OSTRZEŻENIE: {d.name} – nic nie podmieniono, pomijam")
        return False
    return True


def build_wotmod(d, m):
    """mods/<id>/src -> build/mods/<id>/<wotmod_id>.wotmod (bez kompresji). .py kompiluje Python 2.7 (env PY2)."""
    import py_compile
    work = BUILD / "wotmod" / d.name
    shutil.rmtree(work, ignore_errors=True)
    shutil.copytree(d / "src", work)
    pairs = []
    for k, v in m.get("zamiany", {}).items():
        pairs.append(f"{k}={v}")
    defaults = work / "res/scripts/client/gui/mods/curdebron_defaults.py"
    import hashlib
    joined = "; ".join(pairs)
    ver = hashlib.md5(joined.encode("utf-8")).hexdigest()[:6]
    defaults.write_text("# -*- coding: utf-8 -*-\nNAMES = u" + repr(joined) + "\nNAMES_VER = '" + ver + "'\n",
                        encoding="utf-8")
    py2 = os.environ.get("PY2")
    for py in list(work.rglob("*.py")):
        py_compile.compile(str(py), doraise=True)  # test składni (Python 3)
        if py2:
            rel = py.relative_to(work).as_posix()
            subprocess.run([py2, "-c", "import py_compile,sys; py_compile.compile(sys.argv[1], dfile=sys.argv[2], doraise=True)",
                            str(py), rel], check=True)
            py.unlink()
    for c in work.rglob("__pycache__"):
        shutil.rmtree(c)
    if not py2:
        print(f"OSTRZEŻENIE: {d.name} – brak PY2, .wotmod ma pliki .py (tylko do testu)")
    out = BUILD / "mods" / d.name
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    with zipfile.ZipFile(out / f"{m['wotmod_id']}.wotmod", "w", zipfile.ZIP_STORED) as z:
        for f in sorted(work.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(work).as_posix())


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
        validate_mod(d.name, m)
        if d.name != slug(d.name) and any(c in d.name for c in "'\"{};"):
            sys.exit(f"BŁĄD: niedozwolona nazwa folderu moda: {d.name}")
        if m.get("zgoda_autora") is not True:
            print(f"OSTRZEŻENIE: {d.name} – brak zgody autora na dystrybucję, pomijam")
            continue
        if m.get("typ") == "wotmod":
            build_wotmod(d, m)
            m["src"] = f"..\\build\\mods\\{d.name}"
        elif m.get("typ") == "mo_patch":
            if not build_mo_patch(d, m):
                continue
            m["src"] = f"..\\build\\mods\\{d.name}"
        elif not any(p.is_file() and p.name != "mod.json" for p in d.rglob("*")):
            print(f"OSTRZEŻENIE: {d.name} – brak plików moda, pomijam")
            continue
        else:
            m["src"] = f"..\\mods\\{d.name}"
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

    comps, files, desc, undel, features = [], [], [], [], []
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
            subs = m.get("podkomponenty", [])
            if subs:
                # mod podzielony na funkcje: każda to osobny checkbox, pliki moda idą, gdy zaznaczona dowolna
                comp_of = {}
                for sub in subs:
                    sname = f'{name}_{sub["id"]}'
                    comp_of[sub["id"]] = sname
                    stypes = ["custom"] + (["full"] if (e[3] if excl else True) else [])
                    if sub.get("domyslny"):
                        stypes.insert(0, "minimal")
                    comps.append(f'Name: "{sname}"; Description: "{iss(sub["nazwa"])}"; Types: {" ".join(stypes)}{flags}')
                    desc.append((sub["nazwa"], f'{sub["opis"]}  (Autor: {m["autor"]})'))
                    for src, tgt, subdir in sub.get("z_systemu", []):
                        files.append(
                            f'Source: "{src}"; DestDir: "{{app}}\\{tgt}\\{{code:GameVer}}\\{subdir}"; Components: {sname}; '
                            "Flags: external skipifsourcedoesntexist ignoreversion"
                        )
                features.append((m["funkcje_plik"], comp_of))
                name = " or ".join(comp_of.values())
            else:
                comps.append(f'Name: "{name}"; Description: "{iss(m["nazwa"])}"; Types: {" ".join(types)}{flags}')
            dest = "{app}\\" + m["target"] + "\\{code:GameVer}"
            # pliki "wspolne" (np. Gameface z Aslaina): instaluj tylko, gdy w grze nie ma już takiego moda
            for src, tgt, sub in m.get("z_systemu", []):  # pliki z Windowsa (np. font), nie z paczki
                files.append(
                    f'Source: "{src}"; DestDir: "{{app}}\\{tgt}\\{{code:GameVer}}\\{sub}"; Components: {name}; '
                    "Flags: external skipifsourcedoesntexist ignoreversion"
                )
            shared = [(f.name, pre) for f in (MODS / m["dir"]).glob("*") for pre in m.get("wspolne", [])
                      if f.is_file() and f.name.lower().startswith(pre.lower())]
            excl = ",".join(["mod.json"] + [n for n, _ in shared])
            files.append(
                f'Source: "{m["src"]}\\*"; Excludes: "{excl}"; DestDir: "{dest}"; '
                f'Components: {name}; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist'
            )
            for fname, pre in shared:
                files.append(
                    f'Source: "..\\mods\\{m["dir"]}\\{fname}"; DestDir: "{dest}"; Components: {name}; '
                    f"Flags: ignoreversion; Check: NotPresent('{m['target']}', '{pre}')"
                )
            if not subs:
                desc.append((m["nazwa"], f'{m["opis"]}  (Autor: {m["autor"]})'))
            for extra in m.get("usun_przy_odinstalowaniu", []):  # pliki tworzone przez mod w grze
                undel.append(f"  DeleteFile(ExpandConstant('{{app}}\\{m['target']}\\') + Ver + '\\{pas(extra)}');")

    code = ["function ModDescription(const Caption: String): String;", "begin", "  Result := '';"]
    for cap, text in desc:
        code.append(f"  if Caption = '{pas(cap)}' then Result := '{pas(text)}';")
    code.append("end;")

    feat = []
    for path, comp_of in features:
        parts = " + ', ' + ".join(
            f"'\"{fid}\": ' + BoolToJson(WizardIsComponentSelected('{c}'))" for fid, c in comp_of.items())
        feat.append(f"  S := '{{' + {parts} + '}}';")
        feat.append(f"  ForceDirectories(ExtractFileDir(ExpandConstant('{{app}}\\{path}')));")
        feat.append(f"  SaveStringToFile(ExpandConstant('{{app}}\\{path}'), S, False);")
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
        "{ pliki tworzone przez mody w grze; tylko przy ręcznym odinstalowaniu, nie przy aktualizacji paczki }",
        "procedure DeleteModExtras(const Ver: String);", "begin", *undel, "end;", "",
        "{ które funkcje modów zaznaczono w instalatorze -> plik JSON czytany przez mod w grze }",
        "function BoolToJson(B: Boolean): String;", "begin", "  if B then Result := 'true' else Result := 'false';", "end;", "",
        "procedure WriteModFeatures;", "var S: String;", "begin", *feat, "end;", "",
    ]
    (INSTALLER / "generated.iss").write_text("\n".join(out), encoding="utf-8-sig")

    credits = [f"{cfg['name']} v{cfg['v']} (WoT {cfg['game']}) – autorzy modów", ""]
    for m in sorted(mods, key=lambda x: x["nazwa"].lower()):
        credits.append(f"{m['nazwa']} – {m['autor']} – {m['zrodlo']}")
        credits += [f"  biblioteka: {lib}" for lib in m.get("biblioteki", [])]
    BUILD.mkdir(exist_ok=True)
    (BUILD / "CREDITS.txt").write_text("\n".join(credits) + "\n", encoding="utf-8-sig")


def find_iscc(arg):
    cands = [arg, os.environ.get("ISCC"), shutil.which("ISCC"), shutil.which("iscc")]
    for pf in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if pf:
            cands.append(str(Path(pf) / "Inno Setup 6" / "ISCC.exe"))
    return next((c for c in cands if c and Path(c).exists()), None)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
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
