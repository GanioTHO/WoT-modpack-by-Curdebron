# -*- coding: utf-8 -*-
"""Testy listy nazw w CSV (Python 2.7 i 3): python tests/test_names.py"""
import io
import os
import shutil
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '../mods/curdebron/src/res/scripts/client/gui/mods'))
import curdebron_names as cn

ROWS = [[u'Šelma', u'Żółw; "A"', u'uwaga'], [u'B', u'Танк', u''], [u'C', u'', u'później']]


class Names(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.f = cn.NamesFile(os.path.join(self.dir, 'configs', 'n.csv'))

    def tearDown(self):
        shutil.rmtree(self.dir)

    def put(self, text, enc='utf-8'):
        with io.open(self.f.path, 'wb') as f:
            f.write(text.encode(enc))

    def test_roundtrip(self):
        self.assertEqual(cn.parse(cn.dump(ROWS)), ROWS)

    def test_excel_formats(self):
        for delim, enc in ((u';', 'cp1250'), (u',', 'utf-8'), (u'\t', 'utf-16')):
            text = u'Oryginalna nazwa;Nowa nazwa\r\nŠelma;Łoś\r\n\r\nA | B;Ż\r\n'.replace(u';', delim)
            self.assertEqual(cn.parse(text.encode(enc)),
                             [[u'Šelma', u'Łoś', u''], [u'A', u'Ż', u''], [u'B', u'Ż', u'']])

    def test_menu_edit_keeps_rest(self):
        self.f.create([list(r) for r in ROWS])
        base = cn.fromLines(cn.toLines(self.f.rows))
        # w międzyczasie ktoś dopisał wiersz w pliku
        self.put(cn.dump(ROWS + [[u'D', u'E', u'z pliku']]).decode('utf-8'))
        self.f.edit(base, [(u'Šelma', u'Nowa'), (u'F', u'G')])
        self.assertEqual(cn.parse(io.open(self.f.path, 'rb').read()),
                         [[u'Šelma', u'Nowa', u'uwaga'], [u'C', u'', u'później'], [u'D', u'E', u'z pliku'], [u'F', u'G', u'']])
        self.assertFalse(self.f.poll())

    def test_locked_file_retries(self):
        self.f.create([])
        path, self.f.path = self.f.path, self.dir  # zapis do folderu = błąd jak przy blokadzie
        self.f._stamp = self.f._fileStamp()
        self.f.edit([], [(u'A', u'B')])
        self.assertEqual(self.f.rows, [[u'A', u'B', u'']])
        self.f.path, self.f._stamp = path, None
        self.f.poll()
        self.assertEqual(cn.parse(io.open(path, 'rb').read()), [[u'A', u'B', u'']])


if __name__ == '__main__':
    unittest.main()
