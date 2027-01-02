# -*- coding: utf-8 -*-
"""Lista zamian nazw w pliku CSV (mods/configs/curdebron/nazwy_czolgow.csv).

Plik jest źródłem prawdy: edytowalny w Excelu/Notatniku, do wymiany między graczami.
Kolumny: Oryginalna nazwa;Nowa nazwa;Uwagi. Zapis: UTF-8 z BOM, średnik. Odczyt przyjmuje też
przecinek/tabulator oraz kodowania zapisywane przez Excela (UTF-16, Windows-1250).
Bez importów z gry, żeby dało się testować poza klientem (Python 2.7 i 3)."""
import os
import logging

LOG = logging.getLogger('Curdebron')
HEADER = [u'Oryginalna nazwa', u'Nowa nazwa', u'Uwagi']


def decode(data):
    if data[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return data.decode('utf-16')
    try:
        return data.decode('utf-8-sig')
    except UnicodeDecodeError:
        return data.decode('cp1250', 'replace')


def _delimiter(text):
    first = text.lstrip().split(u'\n', 1)[0]
    return max(u';\t,', key=first.count)


def _cells(text, delim):
    """Parser CSV (moduł csv z Pythona 2 nie obsługuje unicode)."""
    rows, row, cell, quoted, i = [], [], [], False, 0
    while i < len(text):
        c = text[i]
        if quoted:
            if c != u'"':
                cell.append(c)
            elif text[i + 1:i + 2] == u'"':
                cell.append(c)
                i += 1
            else:
                quoted = False
        elif c == u'"' and not u''.join(cell).strip():
            quoted, cell = True, []
        elif c == delim:
            row.append(u''.join(cell).strip())
            cell = []
        elif c == u'\n':
            row.append(u''.join(cell).strip())
            rows.append(row)
            row, cell = [], []
        else:
            cell.append(c)
        i += 1
    row.append(u''.join(cell).strip())
    rows.append(row)
    return rows


def parse(data):
    """bajty pliku -> [[stara, nowa, uwagi...], ...]; wiersze bez nowej nazwy zostają (niedokończone)."""
    text = decode(data).replace(u'\r\n', u'\n').replace(u'\r', u'\n')
    rows = []
    for n, row in enumerate(_cells(text, _delimiter(text))):
        if not any(row):
            continue
        if not rows and row[0].lower() == HEADER[0].lower():
            continue
        row += [u''] * (3 - len(row))
        for old in row[0].split(u'|'):
            rows.append([old.strip()] + row[1:])
    return rows


def dump(rows):
    def quote(cell):
        if any(c in cell for c in u';"\n'):
            return u'"' + cell.replace(u'"', u'""') + u'"'
        return cell
    lines = [u';'.join(quote(c) for c in row) for row in [HEADER] + rows]
    return b'\xef\xbb\xbf' + u'\r\n'.join(lines + [u'']).encode('utf-8')


def toLines(rows):
    """wiersze -> linie menu 'stara | inna stara = nowa' (jedna na nową nazwę)."""
    order, groups = [], {}
    for row in rows:
        old, new = row[0], row[1]
        if not old or not new:
            continue
        if new not in groups:
            groups[new] = []
            order.append(new)
        if old not in groups[new]:
            groups[new].append(old)
    return [u' | '.join(groups[n]) + u' = ' + n for n in order]


def fromLines(lines):
    """linie menu -> [(stara, nowa), ...]"""
    result = []
    for line in lines:
        olds, sep, new = line.rpartition(u'=')
        new = new.strip()
        for old in olds.split(u'|'):
            if sep and old.strip() and new:
                result.append((old.strip(), new))
    return result


def _merge(rows, base, new):
    """Nanosi na wiersze tylko to, co zmieniono w menu (base -> new); reszta i uwagi zostają."""
    before, after = dict(base), dict(new)
    gone = set(before) - set(after)
    rows = [r for r in rows if r[0] not in gone]
    for old, name in new:
        if before.get(old) == after[old]:
            continue
        found = [r for r in rows if r[0] == old]
        for r in found:
            r[1] = after[old]
        if not found:
            rows.append([old, after[old], u''])
    return rows


class NamesFile(object):

    def __init__(self, path):
        self.path = path
        self.rows = []
        self.loaded = False
        self._stamp = None
        self._pending = []
        self._warned = False

    def exists(self):
        return os.path.isfile(self.path)

    def _fileStamp(self):
        try:
            st = os.stat(self.path)
            return st.st_mtime, st.st_size
        except OSError:
            return None

    def create(self, rows):
        """Pierwszy zapis (pliku jeszcze nie ma)."""
        self.rows = rows
        self.loaded = True
        self._pending.append(([], []))
        self._flush()

    def edit(self, base, new):
        """Zmiana z menu gry; gdy plik jest zablokowany (Excel), zapis ponawia poll()."""
        self._pending.append((base, new))
        self.poll()

    def poll(self):
        """Wczytuje plik, jeśli zmienił się na dysku, i dopisuje zaległe zmiany. -> czy wczytano."""
        stamp = self._fileStamp()
        fresh = False
        if stamp is not None and stamp != self._stamp:
            try:
                with open(self.path, 'rb') as f:
                    self.rows = parse(f.read())
            except Exception:
                self._warn('names csv: read failed, will retry')
                return False
            self._stamp = stamp
            self.loaded = fresh = True
            self._warned = False
        if self._pending:
            self._flush()
        return fresh

    def _flush(self):
        for base, new in self._pending:
            self.rows = _merge(self.rows, base, new)
        try:
            folder = os.path.dirname(self.path)
            if not os.path.isdir(folder):
                os.makedirs(folder)
            with open(self.path, 'wb') as f:
                f.write(dump(self.rows))
        except Exception:
            self._warn('names csv: write failed (file open in Excel?), will retry')
            return
        self._pending = []
        self._stamp = self._fileStamp()
        self._warned = False

    def _warn(self, text):
        if not self._warned:
            LOG.warning(text, exc_info=True)
        self._warned = True
