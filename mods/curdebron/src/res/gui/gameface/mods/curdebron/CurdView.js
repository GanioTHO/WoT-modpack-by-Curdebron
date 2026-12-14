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
let lastSess = null;

// ---------- panel sesji (tylko garaż: Python wysyła sessJson tylko do widoku garażu) ----------
const WN8_COLORS = [[450,"#FF6B5B"],[650,"#F2A541"],[900,"#E8D44D"],[1200,"#9CCB5A"],[1600,"#3FB37F"],[2000,"#4FA8E0"],[2450,"#9B7BEA"],[1e9,"#D46BE0"]];
function wn8Color(v) { for (const [t, c] of WN8_COLORS) if (v < t) return c; return "#EEF1F6"; }
function wrColor(w) { return w < 47 ? "#FF6B5B" : w < 50 ? "#E8D44D" : w < 53 ? "#9CCB5A" : w < 57 ? "#4FA8E0" : "#9B7BEA"; }
function fmt(n, d) {
    const s = Number(n).toFixed(d || 0).replace(".", ",");
    const [a, b] = s.split(",");
    return a.replace(/\B(?=(\d{3})+(?!\d))/g, "\u2009") + (b ? "," + b : "");
}
function el(tag, cls, text, style) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    if (style) for (const k in style) e.style[k] = style[k];
    return e;
}
function renderSession(json) {
    let box = document.getElementById("curd-sess");
    if (!json) { if (box) box.remove(); return; }
    let d;
    try { d = JSON.parse(json); } catch (e) { return; }
    if (!box) { box = el("div"); box.id = "curd-sess"; document.body.appendChild(box); }
    box.textContent = "";
    const bar = el("div", "cs-bar");
    for (const c of ["#FF6B5B", "#F2A541", "#3FB37F"]) bar.appendChild(el("div", "cs-dot", undefined, { backgroundColor: c }));
    box.appendChild(bar);
    const inn = el("div", "cs-in");
    box.appendChild(inn);
    const head = el("div", "cs-row");
    head.appendChild(el("div", "cs-chip", "Sesja \u00b7 dzi\u015b"));
    head.appendChild(el("div", "cs-cap", d.n ? "od " + d.start : "bitwy losowe"));
    inn.appendChild(head);
    if (!d.n) { inn.appendChild(el("div", "cs-foot", "Zagraj bitw\u0119 losow\u0105, a statystyki pojawi\u0105 si\u0119 tutaj.", { fontSize: "13px", marginTop: "12px" })); return; }
    const top = el("div", "cs-row", undefined, { alignItems: "flex-end", marginTop: "8px" });
    const left = el("div", "cs-row", undefined, { alignItems: "flex-end" });
    if (d.wn8 !== null) {
        left.appendChild(el("div", "cs-big", fmt(d.wn8), { color: wn8Color(d.wn8) }));
        left.appendChild(el("div", "cs-cap", "WN8", { marginLeft: "8px", marginBottom: "8px" }));
    } else {
        left.appendChild(el("div", "cs-big", fmt(d.dmg), {}));
        left.appendChild(el("div", "cs-cap", "\u015br. obra\u017cenia", { marginLeft: "8px", marginBottom: "8px" }));
    }
    top.appendChild(left);
    if (d.lastWn8 !== null) top.appendChild(el("div", "cs-tag", "ostatnia " + fmt(d.lastWn8), { backgroundColor: wn8Color(d.lastWn8), marginBottom: "8px" }));
    inn.appendChild(top);
    const meter = el("div", "cs-meter");
    meter.appendChild(el("div", undefined, undefined, { width: Math.min(100, d.wr) + "%", backgroundColor: wrColor(d.wr) }));
    inn.appendChild(meter);
    const grid = el("div", "cs-grid");
    const cells = [["Bitwy", fmt(d.n)], ["Zwyci\u0119stwa", fmt(d.wr, 1) + "%", wrColor(d.wr)], ["\u015ar. obra\u017cenia", fmt(d.dmg)],
                   ["\u015ar. asysta", fmt(d.ast)], ["Fragi / bitw\u0119", fmt(d.frag, 2)], ["Przetrwanie", fmt(d.surv) + "%"]];
    for (const [k, v, c] of cells) {
        const cell = el("div", "cs-cell");
        cell.appendChild(el("div", "cs-cap", k, { fontSize: "11px" }));
        cell.appendChild(el("div", "cs-num", v, c ? { color: c } : undefined));
        grid.appendChild(cell);
    }
    inn.appendChild(grid);
    const hist = el("div", "cs-hist");
    const max = Math.max(1, ...d.hist.map(h => h[0]));
    for (const [dmg, win] of d.hist) hist.appendChild(el("div", undefined, undefined, { height: Math.max(3, Math.round(24 * dmg / max)) + "px", backgroundColor: win ? "#3FB37F" : "#FF6B5B" }));
    inn.appendChild(hist);
    const foot = el("div", "cs-row cs-foot");
    foot.appendChild(el("div", undefined, "Obra\u017cenia w kolejnych bitwach"));
    foot.appendChild(el("div", undefined, "ostatnia: " + fmt(d.lastDmg)));
    inn.appendChild(foot);
}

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
    const sess = m.sessJson || "";
    if (sess !== lastSess) { lastSess = sess; try { renderSession(sess); } catch (e) {} }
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
