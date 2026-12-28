# -*- coding: utf-8 -*-
"""Karuzela 1-6 rzędów (Curdebron).

Gra zna tylko 1 albo 2 rzędy, a liczba 2 jest wpisana w JS garażu (Gameface). Przy starcie
gry czytamy oryginalny bundle garażu z paczek TEJ wersji klienta, podmieniamy w nim „2 rzędy”
na „N rzędów” i zapisujemy jako mods/<wersja>/curdebron.carousel.wotmod. Gra montuje wotmody
tylko przy starcie, więc nowa łatka działa od następnego uruchomienia. Gdy łatka nie pasuje
(po patchu gry), plik jest usuwany i karuzela zostaje oryginalna.

Przełącznik 1/2 w filtrach zostaje natywny: „1” = jeden rząd, „2” = liczba rzędów z menu."""
import os
import re
import zipfile
import logging

LOG = logging.getLogger('Curdebron')
WOTMOD = 'curdebron.carousel.wotmod'
MAX_ROWS = 6
BUNDLE = 'gui/gameface/_dist/production/mono/hangar/main/bundle.js'
META = ('<root>\n    <id>curdebron.carousel</id>\n    <version>1.0.0</version>\n'
        '    <name>Curdebron: karuzela 1-6 rzędów (wygenerowane)</name>\n'
        '    <description>Wygenerowane z plików tej gry przez mod Curdebron. Można usunąć.</description>\n</root>')
# wysokość jednego rzędu (rem) dla rozdzielczości: (media, slot)
_SLOT = (('', 71), ('.mediaMedium ', 78), ('.mediaLarge ', 89), ('.mediaExtraLarge ', 109))

active = [False]
restartNeeded = [False]


def _paths():
    root = os.getcwd()
    with open(os.path.join(root, 'paths.xml'), 'rb') as f:
        text = f.read().decode('utf-8', 'replace')
    mods = None
    for attrs, path in re.findall(r'<Path([^>]*)>\s*\./([^<\s]+)\s*</Path>', text):
        if path.startswith('mods/'):
            mods = os.path.join(root, path)
            break
    pkgs = [os.path.join(root, p) for p in re.findall(r'<Package[^>]*>\s*\./([^<\s]+\.pkg)\s*</Package>', text)]
    return mods, [p for p in pkgs if os.path.basename(p).startswith('gui')]


def _style():
    rules = []
    for rows in range(3, MAX_ROWS + 1):
        for media, slot in _SLOT:
            rules.append('%s.curd-rows-%d{height:%drem !important}' % (media, rows, rows * slot + 7))
    css = ''.join(rules)
    return ('(function(){try{var s=document.createElement("style");s.textContent="%s";'
            '(document.head||document.documentElement).appendChild(s)}catch(e){}})();\n' % css)


def patch(source):
    """-> (tekst po łatce albo None, lista problemów). Każda podmiana musi trafić dokładnie raz."""
    found = re.findall(r'\{carouselRows:(\w+),cardWidth:\w+,visibleSlots:\w+\}=', source)
    if len(found) != 1:
        return None, ['zmienna rzędów: %d trafień' % len(found)]
    R = found[0]
    boxes = re.findall(r'(\w+)\.box\(n,\{deep:!1\}\)', source)
    if len(boxes) != 1:
        return None, ['box: %d trafień' % len(boxes)]
    B = boxes[0]
    rules = [
        ('szerokość kafelka', r'\(2===e\?t\.double:t\.single\)', '(1<e?t.double:t.single)'),
        ('widoczne sloty', r'(\w)&&(\w)\(2!==t\?\{', r'\1&&\2(1===t?{'),
        ('kolumny',
         r'for\(let (\w)=0;\1<(\w)\.length;\1\+=2\)(\w)\.push\(\2\.slice\(\1,\1\+2\)\);'
         r'return 1===\3\.at\(-1\)\?\.length&&\3\.at\(-1\)\?\.push\((\w+)\),\3\},\[(\w)\]\)',
         r'for(let \1=0;\1<\2.length;\1+=%s)\3.push(\2.slice(\1,\1+%s));const cuL=\3.at(-1);'
         r'if(cuL)for(;cuL.length<%s;)cuL.push(\4);return \3},[\5,%s])' % (R, R, R, R)),
        ('elementy', r'totalElements:2===%s\?' % R, 'totalElements:1<%s?' % R),
        ('render', r'return 2===%s\?' % R, 'return 1<%s?' % R),
        ('klawiatura', r'(function\(e,t,a,s,\w\)\{const \w=)2===s;', r'\g<1>1<s;'),
        ('pasek', r'className:(\w+)\(([\w$.]+),2===(\w+)&&([\w$.]+)\),children:',
         r'className:\1(\2,1<\3&&\4,2<\3&&"curd-rows-"+\3),children:'),
        # sortowanie: porównanie najpierw pyta window.__curdSort (CurdView.js), licznik wymusza przesortowanie na żywo
        ('sortowanie',
         r'(function \w+\(e,t,a,s\)\{if\(a\.favorite!==s\.favorite\)return a\.favorite\?-1:1;)(const n=e\[(\w+)\(a\.nationId\)\])',
         r'\1{const cuS=window.__curdSort;if(cuS){const cuV=cuS(a,s,cuX=>e[\3(cuX.nationId)]??0,t);if(cuV)return cuV}}\2'),
        ('sortowanie odśwież', r'(\w+\.primitive\(\(\)=>\{)(const t=\[\.\.\.\w+\.getAll\(\)\],a=e\.requires\.filters\.model\.computes\.nationToIndex\(\);)',
         r'\1(window.__curdSortTick||(window.__curdSortTick=%s.box(0))).get();\2' % B),
    ]
    problems = []
    text = source
    for name, pattern, repl in rules:
        n = len(re.findall(pattern, text))
        if n != 1:
            problems.append('%s: %d trafień' % (name, n))
            continue
        text = re.sub(pattern, repl, text)
    if problems:
        return None, problems
    return '/* curdebron rows */\n' + _style() + text, []


def _fresh(pkgs):
    for pkg in pkgs:
        try:
            zf = zipfile.ZipFile(pkg)
            if BUNDLE in zf.namelist():
                return zf.read(BUNDLE)
        except Exception:
            LOG.exception('rows: %s', pkg)
    return None


def _mounted(path):
    try:
        zf = zipfile.ZipFile(path)
        return zf.read('res/' + BUNDLE)
    except Exception:
        return None


def _write(path, data):
    tmp = path + '.tmp'
    zf = zipfile.ZipFile(tmp, 'w', zipfile.ZIP_STORED)
    entries = {'meta.xml': META.encode('utf-8'), 'res/' + BUNDLE: data}
    dirs = set()
    for name in sorted(entries):
        parts = name.split('/')[:-1]
        for i in range(1, len(parts) + 1):
            folder = '/'.join(parts[:i]) + '/'
            if folder not in dirs:
                dirs.add(folder)
                zf.writestr(zipfile.ZipInfo(folder), '')
        zf.writestr(zipfile.ZipInfo(name), entries[name])
    zf.close()
    try:
        if os.path.exists(path):
            os.remove(path)
        os.rename(tmp, path)
    except Exception:
        _afterExit(tmp, path)


def _afterExit(src, dst):
    """Plik zamontowany przez grę jest zablokowany: podmiana po zamknięciu gry (ukryty PowerShell)."""
    import subprocess

    def q(path):
        return path.replace("'", "''")
    cmd = ('Wait-Process -Id %d -ErrorAction SilentlyContinue; Start-Sleep -Seconds 2; '
           'Move-Item -LiteralPath \'%s\' -Destination \'%s\' -Force' % (os.getpid(), q(src), q(dst)))
    if dst is None:
        cmd = ('Wait-Process -Id %d -ErrorAction SilentlyContinue; Start-Sleep -Seconds 2; '
               'Remove-Item -LiteralPath \'%s\' -Force' % (os.getpid(), q(src)))
    subprocess.Popen(['powershell', '-NoProfile', '-WindowStyle', 'Hidden', '-Command', cmd],
                     creationflags=0x08000000)
    LOG.info('rows: file swap after game exit')


def _remove(path):
    try:
        os.remove(path + '.md5')
    except Exception:
        pass
    if not os.path.exists(path):
        return
    try:
        os.remove(path)
    except Exception:
        _afterExit(path, None)
    restartNeeded[0] = True


def generate(enabled):
    """Raz na start gry. -> czy łatka jest aktywna w tej sesji."""
    mods, pkgs = _paths()
    if not mods:
        LOG.warning('rows: mods folder not found')
        return False
    path = os.path.join(mods, WOTMOD)
    if not enabled:
        _remove(path)
        return False
    if os.path.exists(os.path.join(mods, 'davidex.carousel_bundles.wotmod')):
        LOG.warning('rows: Carousel Refined generated file present, our rows off (remove Carousel Refined)')
        return False
    source = _fresh(pkgs)
    if source is None:
        LOG.warning('rows: hangar bundle not found in packages')
        return False
    text, problems = patch(source.decode('utf-8'))
    if text is None:
        LOG.warning('rows: patch does not fit this client (%s), native rows', '; '.join(problems))
        _remove(path)
        return False
    data = text.encode('utf-8')
    # gra blokuje zamontowany plik (nie da się go czytać), więc porównujemy z sumą zapisaną obok
    import hashlib
    digest = hashlib.md5(data).hexdigest()
    stamp = path + '.md5'
    try:
        with open(stamp, 'rb') as f:
            written = f.read().strip().decode('ascii')
    except Exception:
        written = None
    if os.path.exists(path) and (written == digest or _mounted(path) == data):
        active[0] = True
        LOG.info('rows: patched bundle active (1-%d rows)', MAX_ROWS)
        return True
    _write(path, data)
    try:
        with open(stamp, 'wb') as f:
            f.write(digest.encode('ascii'))
    except Exception:
        LOG.exception('rows: stamp')
    restartNeeded[0] = True
    LOG.info('rows: patched bundle written, works after the next game start')
    return False
