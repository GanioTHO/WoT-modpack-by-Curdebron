// WoT modpack by Curdebron: działa w dokumencie widoku Gameface (garaż, tooltipy, ekrany po bitwie...).
// Włącza/wyłącza Comic Sans na żywo (klasa na <html>) i oznacza elementy, których tekst to nazwa czołgu.
import { ModelObserver } from "../libs/model.js";

const model = ModelObserver("CurdView");
const RUN = window.__curdRun = (window.__curdRun || 0) + 1;
let names = new Set();
let lastNames = null;
let on = false;
let pending = false;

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

function schedule() {
    if (pending || !on) return;
    pending = true;
    requestAnimationFrame(() => { pending = false; if (alive()) markNames(document.body); });
}

function onUpdate() {
    const m = model.model;
    if (!m || !alive()) return;
    on = !!m.comic;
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
