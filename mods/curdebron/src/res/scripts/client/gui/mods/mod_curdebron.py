# -*- coding: utf-8 -*-
"""WoT modpack by Curdebron: własna pozycja w menu modów, nazwy czołgów i Comic Sans na żywo.

- Lista nazw: mods/configs/curdebron/nazwy_czolgow.csv (curdebron_names), edycja w pliku lub w menu.
- Nazwy: podmiana tekstów I18nComponent.userString / shortString (wspólne dla garażu i bitwy).
- Comic Sans: widok Gameface wstrzykiwany w widoki garażu (net.openwg.gameface), CSS + JS.
- Ustawienia: ModsSettingsAPI (lub most Aslaina), zmiany działają bez restartu gry.
Kod zgodny składniowo z Pythonem 2.7 (klient WoT) i 3 (test składni przy buildzie)."""
import json
import logging
import operator

LOG = logging.getLogger('Curdebron')
LINKAGE = 'curdebron_modpack'
ALIAS = 'CurdView'
BASE = 'coui://gui/gameface/mods/curdebron/'

try:
    from gui.mods.curdebron_defaults import NAMES as DEFAULT_NAMES, NAMES_VER
except Exception:
    DEFAULT_NAMES, NAMES_VER = u'', '0'
NAMES_KEY = 'n' + NAMES_VER + '_'
CSV_NAME = 'nazwy_czolgow.csv'
CSV_POLL = 3.0  # s; co ile sprawdzamy, czy plik CSV zmienił się na dysku
MIN_FIELDS, MAX_FIELDS = 8, 64  # pola zamian w menu; dłuższe listy edytuje się w CSV


state = {'names_on': True, 'lines': [], 'shown': [], 'comic': True, 'comic_battle': True, 'car_on': True, 'car_scale': 70, 'car_rows': 4, 'sort_on': True, 'name_colors': True, 'alerts_off': True, 'sort1': 1, 'sort2': 4, 'sort3': 2}
# funkcje zaznaczone w instalatorze (mods/configs/curdebron/features.json); brak pliku = wszystkie
features = {'names': True, 'comic': True, 'comic_battle': True, 'carousel': True, 'alerts': True}


def _loadFeatures():
    import os
    try:
        with open(os.path.join(os.getcwd(), 'mods', 'configs', 'curdebron', 'features.json'), 'rb') as f:
            data = json.loads(f.read().decode('utf-8'))
        for key in features:
            features[key] = bool(data.get(key, False))
    except Exception:
        LOG.info('features.json missing, all features on')
    for key, flag in (('names', 'names_on'), ('comic', 'comic'), ('comic_battle', 'comic_battle'), ('carousel', 'car_on'), ('alerts', 'alerts_off')):
        if not features[key]:
            state[flag] = False
_names = {}
_origProps = {}
_views = {}
_api = [None]
_hookedViewImpl = [None]


def _u(s):
    if isinstance(s, bytes):
        return s.decode('utf-8', 'replace')
    return s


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


_namesJson = [None]


def _vehicleNames():
    if _namesJson[0] is None or _namesJson[0] == '[]':
        _namesJson[0] = _collectNames()
    return _namesJson[0]


def _collectNames():
    names = set()
    try:
        from helpers import dependency
        from skeletons.gui.shared import IItemsCache
        from gui.shared.utils.requesters import REQ_CRITERIA
        items = dependency.instance(IItemsCache).items
        for v in items.getVehicles(REQ_CRITERIA.EMPTY).values():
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
            super(CurdViewModel, self).__init__(properties=5, commands=0)

        def _initialize(self):
            super(CurdViewModel, self)._initialize()
            self._addBoolProperty('comic', state['comic'])
            self._addStringProperty('namesJson', '[]')
            self._addNumberProperty('carScale', _carScale())
            self._addStringProperty('sortOrder', _sortOrder())
            self._addBoolProperty('nameColors', _nameColors())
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
                    m._setNumber(2, _carScale())
                    m._setString(3, _sortOrder())
                    m._setBool(4, _nameColors())
            except Exception:
                LOG.exception('push failed')

        def _finalize(self):
            _views.pop(id(self._owner), None)
            self._owner = None
            super(CurdView, self)._finalize()

    return CurdView(parent)


# sortowanie karuzeli: klucze rozumiane przez CurdView.js (window.__curdSort)
SORT_KEYS = ['', 'nation', '-level', 'level', 'type', 'premium', 'name']
SORT_LABELS = [u'(nic)', u'Nacja', u'Tier malejąco', u'Tier rosnąco', u'Typ czołgu', u'Premium najpierw', u'Nazwa']


def _nameColors():
    return bool(features['carousel'] and state['name_colors'])


def _sortOrder():
    """'' = sortowanie gry, inaczej np. 'nation,-level,type'."""
    if not (features['carousel'] and state['car_on'] and state['sort_on']):
        return ''
    keys = []
    for k in ('sort1', 'sort2', 'sort3'):
        try:
            key = SORT_KEYS[int(state[k])]
        except Exception:
            key = ''
        if key and key.lstrip('-') not in [x.lstrip('-') for x in keys]:
            keys.append(key)
    return ','.join(keys)






def _carScale():
    """0 = karuzela bez zmian, inaczej skala kafelków w procentach."""
    if not state['car_on']:
        return 0
    try:
        return max(30, min(100, int(state['car_scale'])))
    except Exception:
        return 0




def _tryInject(view):
    layoutID = _layoutID()
    if layoutID < 0 or view.layoutID == layoutID or id(view) in _views:
        return
    # prezentery (części garażu) dzielą dokument z widokiem-rodzicem: wstrzykujemy tylko w korzeń
    try:
        root = view._getRoot() if hasattr(view, '_getRoot') else None
    except Exception:
        root = None
    if root is not None and root is not view:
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


# ---------- Comic Sans w bitwie (Flash / Scaleform) ----------
# Scaleform bierze fonty z gui/flash/fontconfig.xml; mapujemy wszystkie aliasy na systemowy "Comic Sans MS"
# (jak XVM: <font face='...'> używa fontów z Windowsa). Plik trafia do res_mods/<wersja>, działa od następnego startu.
FONT_FACE = 'Comic Sans MS'
FONTCONFIG = 'gui/flash/fontconfig.xml'


def _gameRoot():
    import os
    return os.getcwd()


def _resModsDir():
    import os
    import re
    try:
        with open(os.path.join(_gameRoot(), 'paths.xml'), 'rb') as f:
            m = re.search(br'<Path[^>]*>\s*\./(res_mods/[^<\s]+)\s*</Path>', f.read())
        if m:
            return os.path.join(_gameRoot(), m.group(1).decode('utf-8'))
    except Exception:
        LOG.exception('paths.xml')
    return None


def _patchFontconfig(data):
    import re
    count = [0]

    def repl(m):
        count[0] += 1
        return m.group(1) + FONT_FACE.encode('utf-8') + m.group(3)
    data = re.sub(br'(<to>\s*)([^<]+?)(\s*</to>)', repl, data)
    data = re.sub(br'(\bto\s*=\s*")([^"]+)(")', repl, data)
    data = re.sub(br'(<runtime>\s*)([^<]+?)(\s*</runtime>)', repl, data)
    data = re.sub(br'(\bmap\s+"[^"]+"\s*=\s*")([^"]+)(")', repl, data)
    return data, count[0]


def _serialize(name, section):
    # DataSection -> tekst XML (gdy plik w paczce jest w formacie binarnym)
    children = list(section.items())
    if not children:
        return '<%s>%s</%s>' % (name, section.asString, name)
    return '<%s>%s</%s>' % (name, ''.join(_serialize(k, v) for k, v in children), name)


def _readFontconfig():
    # surowy plik z paczek gry (ResMgr.asBinary zwraca pusty bufor dla sparsowanego XML)
    import zipfile
    from gui.mods import curdebron_rows
    data = None
    try:
        for pkg in curdebron_rows._paths()[1]:
            zf = zipfile.ZipFile(pkg)
            if FONTCONFIG in zf.namelist():
                data = zf.read(FONTCONFIG)
                break
    except Exception:
        LOG.exception('flash font: pkg read')
    if data and not data.startswith(b'\x45\x4e\xa1\x62'):
        return data
    import ResMgr
    section = ResMgr.openSection(FONTCONFIG)
    if section is None:
        return None
    return _serialize('fontconfig.xml', section).encode('utf-8')


def _applyFlashFont():
    import os
    root = _resModsDir()
    if not root:
        return
    target = os.path.join(root, FONTCONFIG)
    marker = target + '.curdebron'
    ours = os.path.exists(marker)
    if not state['comic_battle']:
        if ours:
            for f in (target, marker):
                try:
                    os.remove(f)
                except Exception:
                    pass
            LOG.info('flash font: restored (after restart)')
        return
    if ours:
        return
    if os.path.exists(target):
        LOG.warning('flash font: %s belongs to another mod, left alone', target)
        return
    data = _readFontconfig()
    if not data:
        LOG.warning('flash font: %s not found', FONTCONFIG)
        return
    dump = os.path.join(_gameRoot(), 'mods', 'configs', 'curdebron')
    try:
        if not os.path.isdir(dump):
            os.makedirs(dump)
        with open(os.path.join(dump, 'fontconfig_original.xml'), 'wb') as f:
            f.write(data)
    except Exception:
        LOG.exception('flash font dump')
    patched, n = _patchFontconfig(data)
    if not n:
        LOG.warning('flash font: no font mappings found, nothing changed: %r', data[:300])
        return
    folder = os.path.dirname(target)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with open(target, 'wb') as f:
        f.write(patched)
    with open(marker, 'wb') as f:
        f.write(b'1')
    LOG.info('flash font: %d mappings -> %s (after restart)', n, FONT_FACE)


# ---------- karuzela: liczba rzędów ----------
_providers = []


def _rows():
    try:
        return max(1, min(6, int(state['car_rows'])))
    except Exception:
        return 2


def _applyRows(provider):
    from gui.mods import curdebron_rows
    if not curdebron_rows.active[0] or not state['car_on']:
        return
    native = getattr(provider, '_VehicleFiltersDataProvider__rowCount', None)
    if not native:
        from account_helpers.settings_core import settings_constants
        core = getattr(provider, '_VehicleFiltersDataProvider__settingsCore')
        native = core.options.getSetting(settings_constants.GAME.CAROUSEL_TYPE).getRowCount()
    if int(native) >= 2:
        provider.viewModel.setCarouselRowCount(_rows())


def _hookRows():
    from gui.mods import curdebron_rows
    _step('rows generate', lambda: curdebron_rows.generate(features['carousel']))
    if not curdebron_rows.active[0]:
        return
    import weakref
    from gui.impl.lobby.hangar.presenters.vehicle_filters_presenter import VehicleFiltersDataProvider as P
    attr = '_VehicleFiltersDataProvider__updateCarousel'
    orig = getattr(P, attr)

    def updateCarousel(self, *args, **kwargs):
        result = orig(self, *args, **kwargs)
        try:
            if not any(r() is self for r in _providers):
                _providers.append(weakref.ref(self))
            _applyRows(self)
        except Exception:
            LOG.exception('rows apply')
        return result

    setattr(P, attr, updateCarousel)


def _updateProviders():
    for ref in list(_providers):
        p = ref()
        if p is None:
            _providers.remove(ref)
            continue
        try:
            getattr(p, '_VehicleFiltersDataProvider__updateCarousel')()
        except Exception:
            LOG.exception('rows refresh')


# ---------- karuzela: bez komunikatów o załodze/amunicji ----------
_statPresenters = []


def _hookAlerts():
    import weakref
    from gui.impl.lobby.hangar.presenters.vehicle_statistics_presenter import VehiclesStatisticsPresenter as P
    from gui.shared.gui_items.Vehicle import Vehicle
    hidden = (Vehicle.VEHICLE_STATE.CREW_NOT_FULL, Vehicle.VEHICLE_STATE.AMMO_NOT_FULL,
              Vehicle.VEHICLE_STATE.AMMO_NOT_FULL_EVENTS)
    name = '_VehiclesStatisticsPresenter__getVehicleStatus'
    orig = getattr(P, name)

    def status(vehicle):
        vState, vLvl = orig(vehicle)
        if state['alerts_off'] and vState in hidden:
            return Vehicle.VEHICLE_STATE.UNDAMAGED, Vehicle.VEHICLE_STATE_LEVEL.INFO
        return vState, vLvl

    setattr(P, name, staticmethod(status))
    origLoading = P._onLoading

    def _onLoading(self, *args, **kwargs):
        _statPresenters.append(weakref.ref(self))
        return origLoading(self, *args, **kwargs)

    P._onLoading = _onLoading


def _refreshAlerts():
    for ref in list(_statPresenters):
        p = ref()
        if p is None:
            _statPresenters.remove(ref)
            continue
        try:
            getattr(p, '_VehiclesStatisticsPresenter__fillVehicles')()
        except Exception:
            LOG.exception('alerts refresh')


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


def _csvLabel():
    text = (u'Jedna zamiana na linię: stara | inna stara = nowa. Całą listę edytujesz też w pliku '
            u'mods/configs/curdebron/' + CSV_NAME + u' (Excel, Notatnik), zmiany wczytują się same.')
    if len(state['lines']) > MAX_FIELDS:
        text += u' Menu pokazuje pierwsze %d pozycji, resztę znajdziesz w pliku.' % MAX_FIELDS
    return text


def _template(fields, label=None):
    col1, col2 = [], []
    if features['names']:
        col1 = [
            {'type': 'CheckBox', 'text': u'Własne nazwy czołgów', 'value': state['names_on'], 'varName': 'names_on'},
            {'type': 'Label', 'text': _csvLabel() if label is None else label},
            {'type': 'Label', 'text': u'Nazwy odświeżają się po ponownym otwarciu ekranu (np. zmiana czołgu, bitwa).'},
        ] + [{'type': 'TextInput', 'text': u'', 'value': u'', 'varName': NAMES_KEY + str(i), 'width': 420}
             for i in range(fields)]
    if features['comic']:
        col2.append({'type': 'CheckBox', 'text': u'Comic Sans dla nazw czołgów (garaż, na żywo)',
                     'value': state['comic'], 'varName': 'comic'})
    if features['carousel']:
        col2.append({'type': 'CheckBox', 'text': u'Mniejsza karuzela czołgów (na żywo)', 'value': state['car_on'], 'varName': 'car_on'})
        col2.append({'type': 'Slider', 'text': u'Wielkość kafelków karuzeli (%)', 'minimum': 30, 'maximum': 100,
                     'snapInterval': 5, 'value': state['car_scale'], 'format': '{{value}}%', 'varName': 'car_scale'})
        col2.append({'type': 'Slider', 'text': u'Liczba rzędów karuzeli', 'minimum': 1, 'maximum': 6,
                     'snapInterval': 1, 'value': state['car_rows'], 'format': '{{value}}', 'varName': 'car_rows'})
        col2.append({'type': 'CheckBox', 'text': u'Nazwy na karuzeli: premium złote, drzewkowe białe (na żywo)',
                     'value': state['name_colors'], 'varName': 'name_colors'})
        col2.append({'type': 'CheckBox', 'text': u'Własne sortowanie karuzeli (na żywo)', 'value': state['sort_on'], 'varName': 'sort_on'})
        for i, k in enumerate(('sort1', 'sort2', 'sort3')):
            col2.append({'type': 'Dropdown', 'text': u'Sortuj %d.' % (i + 1), 'options': [{'label': l} for l in SORT_LABELS],
                         'value': state[k], 'varName': k, 'width': 200})
        col2.append({'type': 'Label', 'text': u'Przycisk 1/2 w filtrach karuzeli: 1 = jeden rząd, 2 = liczba z suwaka. '
                                              u'Po pierwszej instalacji i po patchu gry rzędy działają od następnego startu.'})
    if features['alerts']:
        col2.append({'type': 'CheckBox', 'text': u'Ukryj „Załoga niekompletna” i brak amunicji na kafelkach (na żywo)',
                     'value': state['alerts_off'], 'varName': 'alerts_off'})
    if features['comic_battle']:
        col2.append({'type': 'CheckBox', 'text': u'Comic Sans w drzewku technologicznym i bitwie (cały Flash, po restarcie gry)',
                     'value': state['comic_battle'], 'varName': 'comic_battle'})
    return {
        'modDisplayName': u'WoT modpack by Curdebron',
        'enabled': True,
        'column1': col1,
        'column2': col2,
    }


def _apply():
    _names.clear()
    for row in _csv[0].rows if _csv[0] else ():
        old, new = row[0], row[1]
        if old and new:
            _names[old] = new
            _names[old.encode('utf-8')] = new.encode('utf-8')
    _namesJson[0] = None
    _pushAll()


def _onSettingsChanged(linkage, newSettings):
    if linkage != LINKAGE or not isinstance(newSettings, dict):
        return
    for key, feat in (('names_on', 'names'), ('comic', 'comic'), ('comic_battle', 'comic_battle'),
                      ('car_on', 'carousel'), ('car_scale', 'carousel'), ('car_rows', 'carousel'),
                      ('sort_on', 'carousel'), ('name_colors', 'carousel'), ('alerts_off', 'alerts'), ('sort1', 'carousel'), ('sort2', 'carousel'), ('sort3', 'carousel')):
        if key in newSettings and features[feat]:
            state[key] = newSettings[key]
    _lastSettings[0] = dict(newSettings)
    _menuNames(newSettings)
    _apply()
    _step('flash font', _applyFlashFont)
    _step('rows update', _updateProviders)
    _step('alerts refresh', _refreshAlerts)


# ---------- lista nazw: CSV <-> menu ----------
_csv = [None]
_lastSettings = [None]
_menuOpen = [False]
# etykieta z wersji do 1.0.3: po niej odczytujemy ustawienia sprzed CSV, gdy API nie daje dostępu do stanu
OLD_LABEL = u'Jedna zamiana na linię: stara | inna stara = nowa. Puste pola na nowe zamiany są na dole.'


def _menuNames(settings):
    """Pola zmienione w menu -> CSV. Porównujemy z tym, co menu pokazywało, więc reszta listy zostaje."""
    shown = state['shown']
    if not features['names'] or not shown or not _csv[0].loaded:
        return
    from gui.mods import curdebron_names as cn
    lines = [_u(settings.get(NAMES_KEY + str(i), line) or u'') for i, line in enumerate(shown)]
    base, new = cn.fromLines(shown), cn.fromLines(lines)
    state['shown'] = lines
    if new != base:
        _csv[0].edit(base, new)
        state['lines'] = cn.toLines(_csv[0].rows)


def _syncMenu():
    """CSV -> pola menu (nie przy otwartym oknie, bo ono trzyma własną kopię wartości)."""
    api, settings = _api[0], _lastSettings[0]
    count = len(state['shown'])
    if api is None or settings is None or not count or _menuOpen[0] or not _csv[0].loaded:
        return
    lines = state['lines'][:count]
    lines += [u''] * (count - len(lines))
    if lines == state['shown']:
        return
    state['shown'] = lines
    settings = dict(settings)
    settings.update((NAMES_KEY + str(i), line) for i, line in enumerate(lines))
    api.updateModSettings(LINKAGE, settings)


def _reloadCsv():
    if _csv[0].poll():
        from gui.mods import curdebron_names as cn
        state['lines'] = cn.toLines(_csv[0].rows)
        _apply()
        LOG.info('names csv: %d rows loaded', len(_csv[0].rows))


def _pollCsv():
    import BigWorld
    _step('names csv', _reloadCsv)
    _step('names menu sync', _syncMenu)
    _pollId[0] = BigWorld.callback(CSV_POLL, _pollCsv)


_pollId = [None]


def _initCsv(old):
    """Wczytuje CSV, a gdy go nie ma, tworzy z listy wpisanej wcześniej w menu (albo domyślnej)."""
    import os
    from gui.mods import curdebron_names as cn
    _csv[0] = cn.NamesFile(os.path.join(_gameRoot(), 'mods', 'configs', 'curdebron', CSV_NAME))
    if _csv[0].exists():
        _csv[0].poll()
    else:
        keys = sorted((k for k in old if k.startswith(NAMES_KEY)), key=lambda k: int(k[len(NAMES_KEY):]))
        lines = [_u(old[k] or u'') for k in keys] or _u(DEFAULT_NAMES).split(u';')
        _csv[0].create([[a, b, u''] for a, b in cn.fromLines(lines)])
    state['lines'] = cn.toLines(_csv[0].rows)
    _apply()


def _storedSettings(api):
    """Ustawienia zapisane przez poprzednią wersję: zmiana szablonu menu kasuje je w ModsSettingsAPI."""
    if api is None:
        return {}
    old = None
    try:
        old = api.state['settings'].get(LINKAGE)
    except Exception:
        LOG.info('settings api: no state access')
    if old is None:
        try:
            old = api.getModSettings(LINKAGE, _template(MIN_FIELDS, OLD_LABEL))
        except Exception:
            LOG.exception('old settings')
    return dict(old or {})


def _setMenuOpen(value):
    _menuOpen[0] = value


def _registerMenu(api, old):
    if api is None:
        LOG.info('no mods settings menu, defaults used')
        return
    # pola co 8, z zapasem na nowe zamiany; szablon zmienia się tylko, gdy lista z nich wyrośnie
    fields = min(MAX_FIELDS, (len(state['lines']) // 8 + 1) * 8)
    saved = api.setModTemplate(LINKAGE, _template(fields), _onSettingsChanged)
    for event, value in (('onWindowOpened', True), ('onWindowClosed', False)):
        if hasattr(api, event):
            setattr(api, event, operator.iadd(getattr(api, event), lambda v=value: _setMenuOpen(v)))
    if not isinstance(saved, dict):
        return
    merged = dict(saved)
    merged.update((k, v) for k, v in old.items() if k in saved)
    if features['names']:
        lines = state['lines'][:fields]
        state['shown'] = lines + [u''] * (fields - len(lines))
        merged.update((NAMES_KEY + str(i), line) for i, line in enumerate(state['shown']))
    if merged == saved:
        _onSettingsChanged(LINKAGE, merged)
        return
    api.updateModSettings(LINKAGE, merged)
    if hasattr(api, 'saveState'):
        api.saveState()


def _step(name, func):
    try:
        func()
    except Exception:
        LOG.exception('%s failed', name)


def init():
    _loadFeatures()
    api = _settingsApi()
    old = _storedSettings(api)
    if features['names']:
        _step('names csv', lambda: _initCsv(old))
    _step('flash font', _applyFlashFont)
    if features['names']:
        _step('names', _hookNames)
    if features['comic'] or features['carousel']:
        _step('views', _hookViews)
    _step('rows', _hookRows)
    if features['alerts']:
        _step('alerts', _hookAlerts)
    _step('menu', lambda: _registerMenu(api, old))
    if _csv[0]:
        _step('names csv poll', _pollCsv)
    LOG.info('Curdebron init OK')


def fini():
    if _pollId[0] is not None:
        import BigWorld
        BigWorld.cancelCallback(_pollId[0])
        _pollId[0] = None
    _unhookNames()
    if _hookedViewImpl[0]:
        cls, orig = _hookedViewImpl[0]
        cls._onLoaded = orig
    _views.clear()
