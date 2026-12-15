// WoT modpack by Curdebron: działa w dokumencie widoku Gameface (garaż, tooltipy, ekrany po bitwie...).
// Włącza/wyłącza Comic Sans na żywo (klasa na <html>) i oznacza elementy, których tekst to nazwa czołgu.
import { ModelObserver } from "../libs/model.js";

const model = ModelObserver("CurdView");
const RUN = window.__curdRun = (window.__curdRun || 0) + 1;
let names = new Set();
let lastNames = null;
let on = false;
let pending = false;
let carScale = 0;

function alive() { return window.__curdRun === RUN; }

function log(msg) { try { console.error("[Curdebron] " + msg); } catch (e) {} }

// klasy gry z nazwami czołgów (nazwa klasy + hash zmienia się z patchami, więc porównujemy początek)
const NAME_CLASSES = ["Vehicle_name_", "VehicleName", "vehicleName", "TankName", "tankName", "TankInfo_text_", "VehicleTitle_name"];
function markOne(el) {
    if (!el || !el.classList) return;
    const cls = typeof el.className === "string" ? el.className : "";
    if (cls.indexOf("Information_text_") >= 0 && cls.indexOf("Information_text__level") < 0) {
        el.classList.add("curd-comic-name");
        el.classList.add(cls.indexOf("Information_text__premium") >= 0 ? "curd-car-prem" : "curd-car-name");
        el.classList.remove(cls.indexOf("Information_text__premium") >= 0 ? "curd-car-name" : "curd-car-prem");
        return;
    }
    for (let i = 0; i < NAME_CLASSES.length; i++) {
        if (cls.indexOf(NAME_CLASSES[i]) >= 0) { el.classList.add("curd-comic-name"); return; }
    }
    if (el.childElementCount !== 0) return;
    const t = (el.textContent || "").trim();
    if (t && names.has(t)) el.classList.add("curd-comic-name");
}

function markNames(root) {
    if (!root || !root.querySelectorAll) return;
    const els = root.querySelectorAll("div, span, p");
    for (let i = 0; i < els.length; i++) markOne(els[i]);
}

// Mniejsza karuzela: skalujemy cały pasek karuzeli od lewego dolnego rogu i poszerzamy go o 1/skala,
// więc mieszczą się kolejne kolumny kafelków, a ikony skalują się razem z kafelkami.
let carEl = null;
function applyCarousel() {
    if (!carEl || !carEl.isConnected) {
        if (!(carScale > 0 && carScale < 100)) return;
        carEl = document.querySelector('[class*="Page_carousel_"]');
        if (!carEl) return;
        carEl.dataset.curdScale = "";
    }
    const el = carEl, st = el.style;
    const scaled = carScale > 0 && carScale < 100;
    const k = scaled ? carScale / 100 : 1;
    // transform nie zmienia miejsca w układzie: ujemny margines oddaje elementom nad karuzelą
    // wolne miejsce, więc pasek załogi/wyposażenia siada tuż nad faktycznie widoczną karuzelą
    const h = el.offsetHeight || 0;
    const want = carScale + ":" + h;
    if (el.dataset.curdScale === want) return;
    el.dataset.curdScale = want;
    if (scaled) {
        st.transformOrigin = "left bottom";
        st.transform = "scale(" + k + ")";
        st.width = (100 / k) + "%";
        st.marginTop = (-Math.round(h * (1 - k))) + "px";
    } else {
        st.transform = ""; st.width = ""; st.transformOrigin = ""; st.marginTop = "";
    }
}

// Sortowanie karuzeli: łatka bundla woła window.__curdSort(a, b, nacjaIdx, typy) przed sortowaniem gry.
let sortOrder = null;
function cmpKey(key, a, b, nat, types) {
    switch (key) {
        case "nation": return nat(a) - nat(b);
        case "level": return a.level - b.level;
        case "-level": return b.level - a.level;
        case "type": return (types[a.type] ?? 0) - (types[b.type] ?? 0);
        case "premium": return a.premium === b.premium ? 0 : (a.premium ? -1 : 1);
        case "name": return String(a.shortName).localeCompare(String(b.shortName));
    }
    return 0;
}
function applySort(order) {
    if (order === sortOrder) return;
    sortOrder = order;
    const keys = order ? order.split(",") : [];
    window.__curdSort = keys.length ? (a, b, nat, types) => {
        for (let i = 0; i < keys.length; i++) {
            const v = cmpKey(keys[i], a, b, nat, types);
            if (v) return v;
        }
        return 0;
    } : null;
    const tick = window.__curdSortTick;
    let ok = "no tick";
    if (tick) { try { tick.set(tick.get() + 1); ok = "tick"; } catch (e) { ok = "tick error " + e; } }
    log("sort '" + order + "' (" + ok + ")");
}

// Tylko nowe węzły z mutacji, nie cały dokument (karuzela przy przewijaniu podmienia kafelki bez przerwy).
let queue = [];
let full = true;
function schedule(records) {
    if (records && !full) {
        for (let i = 0; i < records.length; i++) {
            const r = records[i];
            if (r.type === "characterData") { if (r.target.parentElement) queue.push(r.target.parentElement); continue; }
            const added = r.addedNodes;
            for (let j = 0; j < added.length; j++) {
                const n = added[j];
                if (n.nodeType === 1) queue.push(n);
                else if (n.parentElement) queue.push(n.parentElement);
            }
        }
    } else {
        full = true;
    }
    if (pending) return;
    pending = true;
    requestAnimationFrame(() => {
        pending = false;
        if (!alive()) return;
        if (!carEl || !carEl.isConnected) applyCarousel();
        {
            if (full) markNames(document.body);
            else for (let i = 0; i < queue.length; i++) { markOne(queue[i]); markNames(queue[i]); }
        }
        queue = [];
        full = false;
    });
}


function onUpdate() {
    const m = model.model;
    if (!m || !alive()) return;
    on = !!m.comic;
    document.documentElement.classList.toggle("curd-colors", !!m.nameColors);
    carScale = Number(m.carScale) || 0;
    applySort(m.sortOrder || "");
    document.documentElement.classList.toggle("curd-comic", on);
    if (m.namesJson !== lastNames) {
        lastNames = m.namesJson;
        try { names = new Set(JSON.parse(m.namesJson || "[]")); } catch (e) { names = new Set(); }
    }
    schedule(null);
    applyCarousel();
}

engine.whenReady.then(() => {
    model.onUpdate(onUpdate);
    model.subscribe();
    // model bywa gotowy dopiero po kilku klatkach
    let tries = 0;
    const wait = () => {
        if (!alive()) return;
        if (model.model && model.model.sortOrder !== undefined) onUpdate();
        else if (++tries < 300) requestAnimationFrame(wait);
    };
    wait();
    log("CurdView.js ready");
    setInterval(() => { if (alive()) applyCarousel(); }, 1000);
    try {
        new window.MutationObserver(schedule).observe(document.body, { childList: true, subtree: true, characterData: true });
    } catch (e) {}
});
