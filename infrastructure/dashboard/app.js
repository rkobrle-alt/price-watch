"use strict";
const $ = (id) => document.getElementById(id);
const money = (n, c = "CZK") =>
    new Intl.NumberFormat("cs-CZ", {
        style: "currency",
        currency: c,
        minimumFractionDigits: 0,
        maximumFractionDigits: 2,
    }).format(n);
const date = (d) =>
    new Date(d).toLocaleString("cs-CZ", {
        dateStyle: "short",
        timeStyle: "short",
    });
const clean = (s) =>
    s
        .toLowerCase()
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "");
const names = {
    zahrada: "Zahrada",
    akumulatory_nabijecky: "Akumulátory a nabíječky",
    prislusenstvi: "Příslušenství",
    pracovni_odevy: "Pracovní oděvy",
    ostatni: "Ostatní",
};
const views = {
    top: "TOP 10 dne",
    all: "Katalog",
    drops: "Poklesy za 24 h",
    favorite: "Oblíbené",
    target: "Moje cíle",
    hit: "Dosažené cíle",
    hidden: "Skryté",
};
const labels = {
    reached: "Dosaženo",
    waiting: "Čekáme na pokles",
    unverified: "Neověřeno",
    currency_mismatch: "Jiná měna",
};
let items = [],
    view = "top",
    limit = 24,
    active,
    busy = false,
    asOf;
function el(tag, txt = "", cls = "") {
    const e = document.createElement(tag);
    e.textContent = txt;
    e.className = cls;
    return e;
}
function button(txt, fn, cls = "") {
    let b = el("button", txt, cls);
    b.onclick = fn;
    return b;
}
async function request(path, body) {
    const r = await fetch(
        path,
        body
            ? {
                  method: "POST",
                  headers: {
                      "Content-Type": "application/json",
                      "X-Price-Watch": "1",
                  },
                  body: JSON.stringify(body),
              }
            : { cache: "no-store" },
    );
    if (r.status === 409) throw Error("Nákupy se mezitím změnily. Obnov stránku a zkontroluj záznamy.");
    if (r.status === 400 && path === "shopping") throw Error("Zkontrolujte datum, částku a počet kusů. Nákup nelze uložit.");
    if (!r.ok) throw Error("Požadavek se nezdařil. Zkus to znovu.");
    return r.json();
}
function visible(p, key) {
    if (p.hidden) return key === "hidden";
    return {
        all: true,
        top: p.available && +p.discount > 0 && p.score >= 50,
        drops: +p.drop > 0,
        favorite: p.favorite,
        target: p.target !== null,
        hit: p.status === "reached",
    }[key];
}
function matches(p) {
    return (
        clean(p.name).includes(clean($("query").value.trim())) &&
        (!$("cat").value || p.categories.includes($("cat").value)) &&
        (!$("stock").value || p.available === ($("stock").value === "yes")) &&
        (!$("max").value ||
            (p.currency === "CZK" && +p.price <= +$("max").value)) &&
        +p.discount >= +$("min").value
    );
}
function render() {
    const catalog = items.filter(p => !p.hidden && p.available);
    $("stats").replaceChildren(...[
        ["Ve slevě", catalog.filter(p => +p.discount > 0).length],
        ["Koupit nyní", catalog.filter(p => p.score >= 90).length],
        ["Splněné cíle", catalog.filter(p => p.status === "reached").length],
    ].map(([label, count]) => {
        const stat = el("div");
        stat.append(el("strong", count), el("span", label));
        return stat;
    }));
    const list = items.filter(matches);
    $("tabs").replaceChildren(
        ...Object.entries(views).map(([k, title]) => {
            const count = list.filter((p) => visible(p, k)).length;
            const b = button(title + (k === "top" ? "" : " · " + count), () => {
                view = k;
                limit = 24;
                render();
            });
            b.setAttribute("aria-pressed", String(k === view));
            return b;
        }),
    );
    let rows = list.filter((p) => visible(p, view));
    $("sort").hidden = ["top", "drops"].includes(view);
    const order =
        view === "drops"
            ? "drop"
            : view === "top"
              ? "score"
              : $("sort").value;
    rows.sort(
        (a, b) =>
            ({
                price: +a.price - +b.price,
                score: (b.score ?? -1) - (a.score ?? -1) ||
                    Date.parse(b.observed) - Date.parse(a.observed) || a.id.localeCompare(b.id),
                discount: b.discount - a.discount,
                drop: b.drop - a.drop,
                observed: Date.parse(b.observed) - Date.parse(a.observed),
                name: a.name.localeCompare(b.name, "cs"),
            })[order],
    );
    if (view === "top") rows = rows.slice(0, 10);
    $("summary").textContent = views[view] + " · " + rows.length;
    $("note").textContent =
        {
            top: "Nejlepší dostupné slevy od 50 bodů podle cenové historie. Při shodě rozhoduje novější kontrola.",
            drops: "Rozdíl mezi první a poslední dostupnou cenou během posledních 24 hodin.",
            hit: "Ceny ověřené v poslední hodině k okamžiku načtení.",
            hidden: "Skryté produkty se nezobrazí v denním přehledu.",
        }[view] || "Filtry platí jen pro toto zobrazení.";
    $("cards").replaceChildren(...rows.slice(0, limit).map(card));
    if (!rows.length)
        $("cards").append(
            el(
                "p",
                "Žádné nabídky v tomto výběru. Zkus katalog nebo uprav filtry.",
            ),
        );
    $("more").hidden = rows.length <= limit;
}
function recommendation(p) {
    const score = p.score;
    const box = el("div", "", "advice");
    const heading = el("div", "", "verdict");
    heading.append(el("strong", p.action));
    if (score != null) {
        box.classList.add(score >= 90 ? "buy" : score >= 75 ? "good" : score >= 50 ? "fair" : "wait");
        heading.append(el("b", score + "/100"));
        const bar = el("progress");
        bar.max = 100;
        bar.value = score;
        bar.setAttribute("aria-label", "Skóre výhodnosti");
        box.append(heading, bar);
    } else box.append(heading);
    box.append(el("div", p.reason, "reason"));
    return box;
}
function card(p, index) {
    const a = el("article"),
        img = el("img", "", "photo"),
        fallback = el("div", "PARKSIDE", "photo");
    img.alt = p.name;
    img.loading = "lazy";
    img.onerror = () => img.replaceWith(fallback);
    if (/^https:\/\//i.test(p.image)) {
        img.src = p.image;
        a.append(img);
    } else a.append(fallback);
    if (+p.discount > 0)
        a.append(
            el(
                "span",
                (view === "top" ? "#" + (index + 1) + "  ·  " : "") +
                "−" + Number(p.discount).toLocaleString("cs-CZ", {maximumFractionDigits:1}) + " %",
                "badge",
            ),
        );
    const fav = button(
        p.favorite ? "♥" : "♡",
        () => edit(p, "favorite", !p.favorite),
        "heart",
    );
    fav.setAttribute(
        "aria-label",
        (p.favorite ? "Odebrat z oblíbených " : "Přidat do oblíbených ") +
            p.name,
    );
    fav.setAttribute("aria-pressed", String(p.favorite));
    a.append(
        fav,
        el("div", p.categories.map((k) => names[k] || k).join(" · "), "muted"),
        el("h3", p.name),
    );
    const price = el("div", money(p.price, p.currency), "price");
    if (+p.reference > +p.price)
        price.append(el("del", money(p.reference, p.currency)));
    a.append(price, recommendation(p));
    if (+p.drop > 0)
        a.append(
            el("div", "↓ " + money(p.drop, p.currency) + " za 24 h", "tag"),
        );
    if (p.target !== null)
        a.append(
            el(
                "div",
                labels[p.status] + " · " + money(p.target, p.targetCurrency),
                "tag",
            ),
        );
    a.append(
        el(
            "div",
            (p.available ? "Skladem" : "Nedostupné") + " · " + date(p.observed),
            "muted",
        ),
    );
    const actions = el("div", "", "actions");
    actions.append(
        button("Graf a cílová cena", () => detail(p), "primary"),
        button(p.hidden ? "Vrátit" : "Skrýt", () =>
            edit(p, "hidden", !p.hidden),
        ),
    );
    a.append(actions);
    if (ledger && p.currency === "CZK") {
        const listed = ledger.items[p.id];
        a.append(button(listed ? "✓ V seznamu · " + listed.qty + " ks" : "+ Na seznam",
            () => listed ? shoppingPage(true) : changeShop("list", p.id, {qty:1}), "addItem"));
    }
    return a;
}
async function load() {
    const [data, saved] = await Promise.all([request("catalog"), request("shopping").catch(() => null)]);
    ledger = saved;
    items = data.items;
    asOf = data.asOf;
    $("stamp").textContent = items.length + " produktů · Načteno " + date(asOf);
    const selected = $("cat").value;
    $("cat").replaceChildren(new Option("Všechny kategorie", ""));
    for (const k of new Set(items.flatMap((p) => p.categories)))
        $("cat").add(new Option(names[k] || k, k));
    $("cat").value = selected;
    renderShopping();
    render();
}
async function refresh() {
    if (busy) return;
    busy = true;
    $("alert").textContent = "";
    $("refresh").disabled = true;
    try {
        await load();
    } catch (e) {
        $("alert").textContent = e.message;
        $("stamp").textContent = "Katalog se nepodařilo obnovit.";
    } finally {
        busy = false;
        $("refresh").disabled = false;
    }
}
async function edit(p, field, value) {
    if (busy) return;
    busy = true;
    let saved = false;
    try {
        await request("edit", { id: p.id, field, value });
        saved = true;
        await load();
        $("detail").close();
        $("alert").textContent = "Uloženo · " + p.name;
    } catch (e) {
        $($("detail").open ? "notice" : "alert").textContent = saved
            ? "Uloženo. Obnov katalog pro aktuální stav."
            : e.message;
    } finally {
        busy = false;
    }
}
async function detail(p) {
    active = p;
    $("info").replaceChildren(
        el("h2", p.name),
        el("div", money(p.price, p.currency), "price"),
        recommendation(p),
    );
    if (/^https:\/\/(www\.)?lidl\.cz\//i.test(p.url)) {
        const link = el("a", "Otevřít na Lidl.cz ↗");
        link.href = p.url;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        $("info").append(link);
    }
    $("amount").value = p.targetCurrency === p.currency ? p.target || "" : "";
    $("amount").placeholder = p.currency;
    $("remove").disabled = p.target === null;
    $("notice").textContent = "Změna platí i pro příští denní přehled.";
    $("chart").textContent = "Načítám historii…";
    $("detail").showModal();
    try {
        const h = await request("history/" + p.id);
        if (active === p) chart(p, h);
    } catch (e) {
        if (active === p) $("chart").textContent = e.message;
    }
}
function chart(p, h) {
    const box = $("chart"),
        pts = h.points,
        ratings = {
            excellent: "Výborná cena",
            good: "Dobrá cena",
            lower: "Nižší cena",
            normal: "Obvyklá cena",
            above_usual: "Nad obvyklou cenou",
            insufficient_history: "Krátká historie",
            unverified: "Neověřená cena",
        };
    box.replaceChildren(el("h3", "Vývoj ceny · " + ratings[h.rating]));
    if (!pts.length) {
        box.append(el("p", "Zatím chybí dostupné ceny."));
        return;
    }
    const vals = pts.map((t) => +t[1]),
        lo = Math.min(...vals),
        hi = Math.max(...vals),
        start = Date.parse(pts[0][0]),
        span = Date.parse(pts.at(-1)[0]) - start;
    const xy = pts.map(([d, v]) => [
        span ? 14 + (412 * (Date.parse(d) - start)) / span : 220,
        hi === lo ? 75 : 134 - (118 * (v - lo)) / (hi - lo),
    ]);
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 440 150");
    svg.setAttribute("aria-label", "Denní závěrečné ceny");
    function shape(tag, attrs) {
        const node = document.createElementNS(svg.namespaceURI, tag);
        for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
        svg.append(node);
        return node;
    }
    shape("polyline", {
        points: xy.join(" "),
        fill: "none",
        stroke: "#197453",
        "stroke-width": 3,
    });
    const dot = shape("circle", { r: 6, fill: "#164739" }),
        slider = el("input"),
        out = el("output");
    slider.type = "range";
    slider.min = 0;
    slider.max = pts.length - 1;
    slider.value = slider.max;
    slider.setAttribute("aria-label", "Den pozorování");
    slider.oninput = () => {
        const i = +slider.value;
        dot.setAttribute("cx", xy[i][0]);
        dot.setAttribute("cy", xy[i][1]);
        out.textContent =
            new Date(pts[i][0]).toLocaleDateString("cs-CZ") +
            " · " +
            money(pts[i][1], p.currency);
    };
    slider.oninput();
    box.append(
        svg,
        slider,
        out,
        el(
            "p",
            "Denní závěrečné ceny · " +
                pts.length +
                " dnů s pozorováním. Mezery mezi kontrolami nejsou měření.",
            "muted",
        ),
    );
    if (h.minimum)
        box.append(
            el(
                "p",
                "Minimum za 90 dní " +
                    money(h.minimum, p.currency) +
                    (h.usual
                        ? " · Obvyklá cena " + money(h.usual, p.currency)
                        : ""),
            ),
        );
}
$("goal").onsubmit = (e) => {
    e.preventDefault();
    const n = $("amount").value.trim().replace(",", ".");
    if (!/^\d{1,9}(\.\d{1,2})?$/.test(n)) {
        $("notice").textContent =
            "Zadej nezápornou částku s nejvýše dvěma desetinnými místy.";
        return;
    }
    edit(active, "target", n);
};
$("remove").onclick = () => edit(active, "target", null);
$("reset").onclick = () => edit(active, "reset", true);
const filters = ["query", "cat", "stock", "max", "min", "sort"];
for (const id of filters)
    $(id).oninput = () => {
        limit = 24;
        render();
    };
$("clear").onclick = () => {
    for (const id of filters) $(id).value = id === "sort" ? "score" : "";
    limit = 24;
    render();
};
$("more").onclick = () => {
    limit += 24;
    render();
};
$("refresh").onclick = refresh;
$("browse").onclick = () => shoppingPage(false);
$("basket").onclick = () => shoppingPage(true);
$("month").onchange = renderShopping;
$("budget").onsubmit = saveBudget;
$("paidForm").onsubmit = savePurchase;
$("toggle").onclick = () => {
    const expanded = $("toggle").parentElement.classList.toggle("expanded");
    $("toggle").setAttribute("aria-expanded", String(expanded));
};
function theme(dark) {
    document.documentElement.classList.toggle("dark", dark);
    $("theme").setAttribute("aria-pressed", String(dark));
}
theme(matchMedia("(prefers-color-scheme: dark)").matches);
$("theme").onclick = () => theme(!document.documentElement.classList.contains("dark"));
refresh();
