# -*- coding: utf-8 -*-
"""WoT modpack by Curdebron: własna pozycja w menu modów, nazwy czołgów i Comic Sans na żywo.

- Nazwy: podmiana tekstów I18nComponent.userString / shortString (wspólne dla garażu i bitwy).
- Comic Sans: widok Gameface wstrzykiwany w widoki garażu (net.openwg.gameface), CSS + JS.
- Ustawienia: ModsSettingsAPI (lub most Aslaina), zmiany działają bez restartu gry.
Kod zgodny składniowo z Pythonem 2.7 (klient WoT) i 3 (test składni przy buildzie)."""
import json
import logging

LOG = logging.getLogger('Curdebron')
LINKAGE = 'curdebron_modpack'
ALIAS = 'CurdView'
BASE = 'coui://gui/gameface/mods/curdebron/'

try:
    from gui.mods.curdebron_defaults import NAMES as DEFAULT_NAMES, NAMES_VER
except Exception:
    DEFAULT_NAMES, NAMES_VER = u'', '0'
# nowa lista domyślna w paczce = nowy klucz w menu (stare zapisane zamiany nie przykrywają nowych)
NAMES_KEY = 'names_' + NAMES_VER

state = {'names_on': True, 'names': DEFAULT_NAMES, 'comic': True}
_names = {}
_origProps = {}
_views = {}
_api = [None]
_hookedViewImpl = [None]


def _u(s):
    if isinstance(s, bytes):
        return s.decode('utf-8', 'replace')
    return s


def _parseNames(text):
    """'Pz. Neu=Pz. Goy; Breaker=Łamacz' -> {stara: nowa} (klucze i wartości jako unicode i utf-8)."""
    result = {}
    for part in _u(text or u'').replace(u'\n', u';').split(u';'):
        if u'=' not in part:
            continue
        old, new = part.split(u'=', 1)
        old, new = old.strip(), new.strip()
        if old and new:
            result[old] = new
            result[old.encode('utf-8')] = new.encode('utf-8')
    return result


# ---------- nazwy czołgów ----------

def _wrapGetter(fget):
    def getter(self):
        value = fget(self)
        if state['names_on'] and _names:
            try:
                return _names.get(value, value)
            except TypeError:
                return value
        return value
    return getter


def _hookNames():
    from items.components import shared_components
    cls = shared_components.I18nComponent
    for attr in ('userString', 'shortString'):
        if attr in _origProps:
            continue
        prop = cls.__dict__.get(attr)
        if not isinstance(prop, property):
            LOG.warning('I18nComponent.%s not a property, names off', attr)
            continue
        _origProps[attr] = prop
        setattr(cls, attr, property(_wrapGetter(prop.fget)))


def _unhookNames():
    try:
        from items.components import shared_components
        for attr, prop in _origProps.items():
            setattr(shared_components.I18nComponent, attr, prop)
    except Exception:
        LOG.exception('unhook names failed')
    _origProps.clear()


# ---------- Comic Sans (Gameface) ----------

def _layoutID():
    try:
        from gui.impl.gen import R
        node = getattr(R, 'mods', None)
        for key in ('curdebron', 'views', ALIAS):
            node = node.dyn(key) if node is not None else None
        return node() if node is not None else -1
    except Exception:
        return -1


def _vehicleNames():
    names = set()
    try:
        from helpers import dependency
        from skeletons.gui.shared import IItemsCache
        from gui.shared.utils.requesters import REQ_CRITERIA
        items = dependency.instance(IItemsCache).items
        for v in items.getVehicles(REQ_CRITERIA.INVENTORY).values():
            names.add(_u(v.userName))
            names.add(_u(v.shortUserName))
    except Exception:
        LOG.exception('vehicle names failed')
    return json.dumps(sorted(n for n in names if n))


def _makeView(parent):
    from frameworks.wulf import ViewModel
    from gui.impl.pub.view_component import ViewComponent
    from openwg_gameface import gf_mod_inject

    class CurdViewModel(ViewModel):
        def __init__(self):
            super(CurdViewModel, self).__init__(properties=2, commands=0)

        def _initialize(self):
            super(CurdViewModel, self)._initialize()
            self._addBoolProperty('comic', state['comic'])
            self._addStringProperty('namesJson', '[]')
            gf_mod_inject(self, ALIAS, styles=[BASE + 'CurdView.css'], modules=[BASE + 'CurdView.js'])

    class CurdView(ViewComponent):
        def __init__(self, owner):
            self._owner = owner
            super(CurdView, self).__init__(layoutID=_layoutID(), model=CurdViewModel)

        def _onLoading(self, *args, **kwargs):
            super(CurdView, self)._onLoading(*args, **kwargs)
            self.push()

        def push(self):
            try:
                with self.getViewModel().transaction() as m:
                    m._setBool(0, state['comic'])
                    m._setString(1, _vehicleNames() if state['comic'] else '[]')
            except Exception:
                LOG.exception('push failed')

        def _finalize(self):
            _views.pop(id(self._owner), None)
            self._owner = None
            super(CurdView, self)._finalize()

    return CurdView(parent)


def _isHangar(view):
    try:
        from gui.impl.gen import R
        ids = [R.views.mono.hangar.main()]
        for pkg in ('comp7', 'comp7_light', 'frontline', 'last_stand', 'fun_random', 'battle_royale'):
            node = getattr(R.views, pkg, None)
            if node is not None:
                try:
                    ids.append(node.mono.lobby.hangar())
                except Exception:
                    pass
        return view.layoutID in ids
    except Exception:
        return False


def _tryInject(view):
    layoutID = _layoutID()
    if layoutID < 0 or view.layoutID == layoutID or id(view) in _views or not _isHangar(view):
        return
    try:
        child = _makeView(view)
        view.setChildView(layoutID, child)
        _views[id(view)] = child
        LOG.info('CurdView injected into %r', view)
    except Exception:
        LOG.exception('inject failed')


def _hookViews():
    from gui.impl.pub.view_impl import ViewImpl
    orig = ViewImpl._onLoaded

    def _onLoaded(self, *args, **kwargs):
        result = orig(self, *args, **kwargs)
        try:
            _tryInject(self)
        except Exception:
            LOG.exception('inject hook failed')
        return result

    ViewImpl._onLoaded = _onLoaded
    _hookedViewImpl[0] = (ViewImpl, orig)


def _pushAll():
    for view in list(_views.values()):
        try:
            view.push()
        except Exception:
            pass


# ---------- menu modów ----------

def _settingsApi():
    if _api[0] is None:
        for module in ('gui.aslainMenu', 'gui.modsSettingsApi'):
            try:
                _api[0] = __import__(module, globals(), locals(), ['g_modsSettingsApi']).g_modsSettingsApi
                break
            except Exception:
                continue
    return _api[0]


def _template():
    return {
        'modDisplayName': u'WoT modpack by Curdebron',
        'enabled': True,
        'column1': [
            {'type': 'CheckBox', 'text': u'Własne nazwy czołgów', 'value': state['names_on'], 'varName': 'names_on'},
            {'type': 'TextInput', 'text': u'Zamiany (stara=nowa; kolejna=...)', 'value': state['names'],
             'varName': NAMES_KEY, 'width': 380},
            {'type': 'Label', 'text': u'Nazwy odświeżają się po ponownym otwarciu ekranu (np. zmiana czołgu, bitwa).'},
        ],
        'column2': [
            {'type': 'CheckBox', 'text': u'Comic Sans dla nazw czołgów (garaż)', 'value': state['comic'], 'varName': 'comic'},
        ],
    }


def _apply():
    _names.clear()
    _names.update(_parseNames(state['names']))
    _pushAll()


def _onSettingsChanged(linkage, newSettings):
    if linkage != LINKAGE or not isinstance(newSettings, dict):
        return
    for key in ('names_on', 'comic'):
        if key in newSettings:
            state[key] = newSettings[key]
    if NAMES_KEY in newSettings:
        state['names'] = newSettings[NAMES_KEY]
    _apply()


def _registerMenu():
    api = _settingsApi()
    if api is None:
        LOG.info('no mods settings menu, defaults used')
        return
    saved = api.setModTemplate(LINKAGE, _template(), _onSettingsChanged)
    if isinstance(saved, dict):
        _onSettingsChanged(LINKAGE, saved)


def _step(name, func):
    try:
        func()
    except Exception:
        LOG.exception('%s failed', name)


def init():
    _apply()
    _step('names', _hookNames)
    _step('views', _hookViews)
    _step('menu', _registerMenu)
    LOG.info('Curdebron init OK')


def fini():
    _unhookNames()
    if _hookedViewImpl[0]:
        cls, orig = _hookedViewImpl[0]
        cls._onLoaded = orig
    _views.clear()
