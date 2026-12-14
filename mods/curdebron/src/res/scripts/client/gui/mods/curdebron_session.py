# -*- coding: utf-8 -*-
"""Statystyki sesji liczone lokalnie z wyników bitew (bez internetu).
WN8 z tabeli oczekiwanych wartości dołączonej przy buildzie (curdebron_wn8exp.py); brak tabeli = brak WN8."""
import json
import numbers
import time
import logging

LOG = logging.getLogger('Curdebron')
RANDOM = 1  # ARENA_BONUS_TYPE.REGULAR

try:
    from gui.mods.curdebron_wn8exp import EXP
except Exception:
    EXP = {}

_battles = []
_seen = set()
_listeners = []
_start = [None]


def _num(d, key):
    try:
        return float(d.get(key) or 0)
    except Exception:
        return 0.0


def wn8(rows):
    """rows: [(intCD, dmg, spot, frag, def, win)] -> WN8 albo None, gdy brak oczekiwanych wartości."""
    t = [0.0] * 5
    e = [0.0] * 5
    for cd, dmg, spot, frag, dfn, win in rows:
        x = EXP.get(cd)
        if not x:
            continue
        for i, v in enumerate((dmg, spot, frag, dfn, win * 100.0)):
            t[i] += v
            e[i] += x[i]
    if not e[0]:
        return None
    r = [t[i] / e[i] if e[i] else 0.0 for i in range(5)]
    dmg = max(0.0, (r[0] - 0.22) / 0.78)
    frag = max(0.0, min(dmg + 0.2, (r[2] - 0.12) / 0.88))
    spot = max(0.0, min(dmg + 0.1, (r[1] - 0.38) / 0.62))
    dfn = max(0.0, min(dmg + 0.1, (r[3] - 0.10) / 0.90))
    win = max(0.0, (r[4] - 0.71) / 0.29)
    return int(round(980 * dmg + 210 * dmg * frag + 155 * frag * spot + 75 * dfn * frag + 145 * min(1.8, win)))


def _onResults(*args):
    try:
        results = args[-1] if args else None
        if not isinstance(results, dict):
            return
        common = results.get('common', {})
        arena = results.get('arenaUniqueID')
        if arena in _seen or common.get('bonusType') != RANDOM:
            return
        personal = results.get('personal', {})
        for cd, p in personal.items():
            if not isinstance(cd, numbers.Integral) or not isinstance(p, dict):
                continue
            _seen.add(arena)
            win = 1 if p.get('team') == common.get('winnerTeam') else 0
            _battles.append({
                'cd': cd, 'win': win,
                'dmg': _num(p, 'damageDealt'),
                'ast': _num(p, 'damageAssistedRadio') + _num(p, 'damageAssistedTrack') + _num(p, 'damageAssistedStun'),
                'frag': _num(p, 'kills'), 'spot': _num(p, 'spotted'), 'def': _num(p, 'droppedCapturePoints'),
                'alive': 1 if p.get('deathReason', -1) == -1 else 0,
            })
            if _start[0] is None:
                _start[0] = time.localtime()
            break
        for fn in list(_listeners):
            fn()
    except Exception:
        LOG.exception('session results failed')


def summary():
    """JSON dla panelu w garażu ('' gdy jeszcze nie było bitwy losowej)."""
    n = len(_battles)
    if not n:
        return json.dumps({'n': 0})
    s = lambda k: sum(b[k] for b in _battles)
    rows = [(b['cd'], b['dmg'], b['spot'], b['frag'], b['def'], b['win']) for b in _battles]
    last = _battles[-1]
    return json.dumps({
        'n': n, 'wr': 100.0 * s('win') / n, 'dmg': s('dmg') / n, 'ast': s('ast') / n,
        'frag': s('frag') / n, 'surv': 100.0 * s('alive') / n,
        'wn8': wn8(rows), 'lastWn8': wn8(rows[-1:]),
        'start': time.strftime('%H:%M', _start[0]),
        'hist': [[int(b['dmg']), b['win']] for b in _battles[-16:]],
        'lastDmg': int(last['dmg']),
    })


def onChange(fn):
    if fn not in _listeners:
        _listeners.append(fn)


def hook():
    from PlayerEvents import g_playerEvents
    g_playerEvents.onBattleResultsReceived += _onResults


def unhook():
    try:
        from PlayerEvents import g_playerEvents
        g_playerEvents.onBattleResultsReceived -= _onResults
    except Exception:
        pass
