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

function markNames(root) {
    if (!on || names.size === 0 || !root || !root.querySelectorAll) return;
    const els = root.querySelectorAll("div, span, p");
    for (let i = 0; i < els.length; i++) {
        const el = els[i];
        if (el.childElementCount !== 0) continue;
        const t = (el.textContent || "").trim();
        if (t && names.has(t)) el.classList.add("curd-comic-name");
    }
}

// Mniejsza karuzela: skalujemy cały pasek karuzeli od lewego dolnego rogu i poszerzamy go o 1/skala,
// więc mieszczą się kolejne kolumny kafelków, a ikony skalują się razem z kafelkami.
function applyCarousel() {
    const els = document.querySelectorAll('[class*="Page_carousel_"]');
    for (let i = 0; i < els.length; i++) {
        const el = els[i], st = el.style;
        if (carScale > 0 && carScale < 100) {
            const k = carScale / 100;
            st.transformOrigin = "left bottom";
            st.transform = "scale(" + k + ")";
            st.width = (100 / k) + "%";
            el.dataset.curdScaled = "1";
        } else if (el.dataset.curdScaled) {
            st.transform = ""; st.width = ""; st.transformOrigin = "";
            delete el.dataset.curdScaled;
        }
    }
}

function schedule() {
    if (pending) return;
    pending = true;
    requestAnimationFrame(() => {
        pending = false;
        if (!alive()) return;
        applyCarousel();
        if (on) markNames(document.body);
    });
}

function onUpdate() {
    const m = model.model;
    if (!m || !alive()) return;
    on = !!m.comic;
    carScale = Number(m.carScale) || 0;
    document.documentElement.classList.toggle("curd-comic", on);
    if (m.namesJson !== lastNames) {
        lastNames = m.namesJson;
        try { names = new Set(JSON.parse(m.namesJson || "[]")); } catch (e) { names = new Set(); }
    }
    schedule();
}

engine.whenReady.then(() => {
    model.onUpdate(onUpdate);
    model.subscribe();
    onUpdate();
    try {
        new window.MutationObserver(schedule).observe(document.body, { childList: true, subtree: true, characterData: true });
    } catch (e) {}
});
