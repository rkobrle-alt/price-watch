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
    personal: "Pro vás",
    all: "Katalog",
    shops: "Porovnání obchodů",
    cheaper: "Levnější alternativy",
    newPages: "Novinky",
    upcoming: "Chystá se",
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
    suggestions = null,
    shopState = {},
    calendar = {events:[], status:"unavailable"},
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
    if (r.status === 409 && body?.action === "receipt")
        throw Error("Účtenka již byla uložena nebo se evidence změnila. Obnovte nákupy. U dvou stejných nákupů vyplňte číslo účtenky.");
    if (r.status === 409) throw Error("Nákupy se mezitím změnily. Obnov stránku a zkontroluj záznamy.");
    if (r.status === 400 && path === "shopping") throw Error("Zkontrolujte datum, částku a počet kusů. Nákup nelze uložit.");
    if (!r.ok) throw Error("Požadavek se nezdařil. Zkus to znovu.");
    return r.json();
}
function visible(p, key) {
    if (p.hidden) return key === "hidden";
    return {
        all: true,
        personal: !!suggestions?.picks[p.id],
        shops: p.shops.length > 0,
        cheaper: p.alternatives.some(a => +a.difference > 0),
        newPages: !!p.firstSeen,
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
    const future = calendar.events.filter(p => clean(p.name + " " + p.campaign).includes(clean($("query").value.trim())));
    document.querySelector(".filters").classList.toggle("calendarMode", view === "upcoming");
    $("tabs").replaceChildren(
        ...Object.entries(views).map(([k, title]) => {
            const count = k === "upcoming" ? future.length : list.filter((p) => visible(p, k)).length;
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
    $("storeFilters").hidden = view !== "shops";
    if (view === "shops") rows = rows.filter(p=>p.shops.some(matchesStore));
    $("sort").hidden = ["top", "personal", "drops", "newPages", "upcoming"].includes(view);
    if (view === "upcoming") {
        $("summary").textContent = "Připravované akce · " + future.length;
        const status = {unavailable:"Termíny se zatím nepodařilo ověřit.",cached:"Poslední kontrola selhala. Ukazujeme dříve ověřené termíny.",
                        partial:"Zobrazen výběr z oznámených akcí.", ok:"Termíny v prodejnách podle Lidlu."};
        $("note").textContent = status[calendar.status] + (calendar.checked ? " Kontrola " + date(calendar.checked) : "");
        $("cards").replaceChildren(...future.slice(0, limit).map(eventCard));
        if (!future.length) $("cards").append(el("p", "Žádné potvrzené budoucí termíny v tomto výběru."));
        $("more").hidden = future.length <= limit;
        return;
    }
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
    if (view === "newPages") rows.sort((a,b) => Date.parse(b.firstSeen) - Date.parse(a.firstSeen));
    if (view === "personal" && suggestions) {
        const order = Object.keys(suggestions.picks);
        rows.sort((a,b) => order.indexOf(a.id) - order.indexOf(b.id));
    }
    if (view === "shops") rows.sort((a,b) => shopPriority(b) - shopPriority(a));
    if (view === "top") rows = rows.slice(0, 10);
    $("summary").textContent = views[view] + " · " + rows.length;
    $("note").textContent =
        {
            top: "Nejlepší dostupné slevy od 50 bodů podle cenové historie. Při shodě rozhoduje novější kontrola.",
            personal: personalNote(),
            drops: "Rozdíl mezi první a poslední dostupnou cenou během posledních 24 hodin.",
            shops: shopNote() + " Filtry a řazení vycházejí z nabídky Lidlu. Nejdřív ukazujeme srovnatelné ceny skladem.",
            cheaper: "Produkty, ke kterým jsme našli levnější nabídku stejného typu. Rozdíl počítáme z cen bez dopravy.",
            newPages: "Poprvé v našem katalogu za posledních 7 dní. Změny variant na známé stránce se nepočítají.",
            hit: "Ceny ověřené v poslední hodině k okamžiku načtení.",
            hidden: "Skryté produkty se nezobrazí v denním přehledu.",
        }[view] || "Filtry platí jen pro toto zobrazení.";
    $("cards").replaceChildren(...rows.slice(0, limit).map(card));
    if (!rows.length)
        $("cards").append(
            el(
                "p",
                view === "personal" ? "Žádné vhodné nabídky. Zkontrolujte filtry a zbývající rozpočet." :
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
function eventCard(p) {
    const a = el("article", "", "campaignCard");
    const day = value => new Date(value + "T12:00:00").toLocaleDateString("cs-CZ");
    if (p.image) {
        const img = el("img", "", "photo");
        img.src = p.image;
        img.alt = p.name;
        img.loading = "lazy";
        img.onerror = () => img.remove();
        a.append(img);
    }
    a.append(el("small", p.campaign, "muted"), el("h3",p.name),
        el("strong", "V prodejnách", "tag"), el("div",day(p.start) + " – " + day(p.end)));
    if (p.online) a.append(el("p","E-shop od " + day(p.start) + " · " + money(p.online)));
    const link = el("a", "Otevřít na Lidl.cz ↗");
    link.href = p.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    a.append(link);
    return a;
}
function personalNote() {
    if (!suggestions) return "Nákupy nelze načíst. Zkuste Obnovit.";
    const note = suggestions.personal ?
        "Tipy podle nákupů za posledních 180 dní. Přednost mají častější a novější zájmy. Kompatibilitu ověřte v obchodě." :
        "Obecný výběr podle slev. V části Moje nákupy zapište nákup, abychom mohli doporučit související výrobky.";
    return note + (suggestions.remaining == null ? "" :
        " Zůstatek na tento měsíc " + money(suggestions.remaining) + " · posuzujeme každý výrobek zvlášť.");
}
function currentOffer(x) {
    const age = Date.now()-Date.parse(x.checked);
    return x.status === "ok" && age>=0 && age<=21600000;
}
function matchesStore(x) {
    return (!$("merchant").value || x.source===$("merchant").value) &&
        (!$("belowLidl").checked || (currentOffer(x) && +x.difference>0));
}
function shopPriority(p) {
    return Math.max(...p.shops.filter(matchesStore).map(x => currentOffer(x) && x.difference !== null ? 2 : x.available ? 1 : 0));
}
function shopNote() {
    return Object.values(shopState.sources ?? {}).map(s=>s.shop+" · "+
        (s.status==="unavailable" ? "nedostupné" :
        s.count+" nabídek · "+date(s.checked)+(s.status==="cached" ? " (poslední kontrola selhala)" : ""))).join(" | ");
}
function shopComparison(p, filtered = false) {
    const box = el("section", "", "shopComparison");
    if (!p.shops.length) return box;
    box.append(el("strong", "Stejný model v obchodech"));
    function offer(shop, url, amount, available, checked, name) {
        const row = el("div", "", "shopRow");
        const link = el("a", shop + " ↗");
        link.href = url;
        link.rel = "noopener noreferrer";
        link.target = "_blank";
        row.append(link, el("b", money(amount)), el("small",
            (available ? "Skladem" : "Není skladem") + " · " + date(checked), "muted"));
        if (name) row.append(el("small",name,"muted"));
        box.append(row);
    }
    offer("Lidl.cz",p.url,p.price,p.available,p.observed);
    const offers = p.shops.filter(x=>!filtered || matchesStore(x));
    for (const x of offers.sort((a,b)=>Number(b.difference!=null)-Number(a.difference!=null) || a.price-b.price)) {
        offer(x.shop,x.url,x.price,x.available,x.checked,x.name);
        if (!currentOffer(x)) {
            box.append(el("small","Starší nabídka mimo nákupní plán. Ověřte cenu a dostupnost.","priceWarning"));
            continue;
        }
        if (x.uncertain) box.append(el("div","Ověřte obsah balení. Výbava se může lišit.","priceWarning"));
        if (x.difference !== null) {
            const diff = Number(x.difference);
            box.append(el("strong",diff === 0 ? "Stejná cena" :
                (diff > 0 ? x.shop : "Lidl.cz") + " levnější o " + money(Math.abs(diff)), "tag"));
        }
    }
    box.append(el("small","Ceny s DPH bez dopravy." + (shopState.status === "cached" ? " Poslední aktualizace se nezdařila." : ""),"muted"));
    return box;
}
function card(p, index) {
    const a = el("article"),
        img = el("img", "", "photo"),
        fallback = el("div", "PARKSIDE", "photo");
    img.alt = p.name;
    img.loading = "lazy";
    img.onerror = () => {
        photoChecks.set(p.id, false);
        img.replaceWith(fallback);
    };
    img.onload = () => photoChecks.set(p.id, true);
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
    if (p.firstSeen) a.append(el("strong", "Novinka · " + date(p.firstSeen), "tag"));
    if (view === "personal") a.append(el("div", suggestions.picks[p.id], "personalReason"));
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
    if (p.shops.length) a.append(shopComparison(p,view==="shops"));
    const actions = el("div", "", "actions");
    actions.append(
        button("Graf, odhad a cíl", () => detail(p), "primary"),
        button(p.hidden ? "Vrátit" : "Skrýt", () =>
            edit(p, "hidden", !p.hidden),
        ),
    );
    a.append(actions);
    if (p.alternatives.length && !p.hidden) {
        const best = p.alternatives.find(a => +a.difference > 0);
        const label = best ? "Levnější o " + money(best.difference, p.currency) :
            "Podobné produkty · " + p.alternatives.length;
        a.append(button(label + "  →", () => detail(p, null, true), "compareOffer"));
    }
    const watches = el("div", "", "pwWatches");
    for (const [field, label] of [["stock", "Naskladnění"], ["record", "Minimum"]]) {
        const toggle = button((p[field] ? "✓ " : "+ ") + label, () => edit(p, field, !p[field]));
        toggle.setAttribute("aria-pressed", String(p[field]));
        toggle.title = (p[field] ? "Vypnout" : "Zapnout") + " upozornění · " + label;
        watches.append(toggle);
    }
    a.append(watches);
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
    suggestions = data.recommendations;
    shopState = data.shops;
    calendar = data.calendar;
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
function relatedProducts(p) {
    const box = $("alternatives");
    box.replaceChildren();
    if (p.hidden) return;
    box.append(el("h3", "Alternativy a podobné produkty"));
    if (!p.alternatives.length) {
        box.append(el("p","V aktuálním katalogu nemáme dostatečnou shodu skladem.","muted"));
        return;
    }
    box.append(el("p","Podle názvu a parametrů v něm. Před nákupem ověřte kompatibilitu i obsah balení.","muted"));
    for (const match of p.alternatives) {
        const other = items.find(row => row.id === match.id);
        if (!other || other.hidden) continue;
        const b = button("", () => detail(other, p), "alternativeRow");
        if (/^https:\/\//i.test(other.image)) {
            const image = el("img");
            image.src = other.image;
            image.alt = "";
            image.onerror = () => image.remove();
            b.append(image);
        }
        const body = el("span", "", "alternativeBody");
        body.append(el("small",match.similar ? "Podobný výrobek" : "Alternativa"),
            el("strong",other.name), el("span",match.reason,"muted"));
        const prices = el("span", "", "alternativePrice");
        prices.append(el("b",money(other.price,other.currency)));
        const diff = Number(match.difference);
        if (match.difference !== null) prices.append(el("span",
            diff === 0 ? "Stejná cena" : "O " + money(Math.abs(diff),other.currency) +
            (diff > 0 ? " méně" : " více"), diff > 0 ? "tag" : "muted"));
        body.append(prices, el("small", "Ověřeno " + date(other.observed) + " · Detail →", "muted"));
        b.append(body);
        box.append(b);
    }
}
async function detail(p, previous = null, compare = false) {
    active = p;
    $("info").replaceChildren(
        el("h2", p.name),
        el("div", money(p.price, p.currency), "price"),
        recommendation(p),
    );
    if (previous) $("info").prepend(button("← Zpět k porovnání", () => detail(previous, null, true), "returnCompare"));
    if (p.shops.length) $("info").append(shopComparison(p));
    if (ledger && p.currency === "CZK") gearControls(p);
    relatedProducts(p);
    if (suggestions?.picks[p.id]) $("info").append(el("p",suggestions.picks[p.id],"personalReason"));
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
    if (!$("detail").open) $("detail").showModal();
    $("detail").scrollTop = 0;
    if (compare) $("alternatives").scrollIntoView({block:"start"});
    try {
        const h = await request("history/" + p.id);
        if (active === p) chart(p, h);
    } catch (e) {
        if (active === p) $("chart").textContent = e.message;
    }
}
function showOutlook(box, f, currency, rating) {
    const pane = el("section", "", "outlook");
    const format = n => money(n, currency);
    const day = value => new Date(value + "T12:00:00").toLocaleDateString("cs-CZ");
    const months = ["leden","únor","březen","duben","květen","červen","červenec","srpen","září","říjen","listopad","prosinec"];
    const weekdays = ["pondělí","úterý","středa","čtvrtek","pátek","sobota","neděle"];
    pane.append(el("h3", "Cenový výhled na 7 dní"));
    if (f.low != null) {
        const line = el("div", "", "line");
        line.append(el("strong", format(f.low), "price"), el("span", "Jistota · " + f.confidence, "tag"));
        pane.append(line, el("div", "Odhad minima včetně dnešní ceny", "muted"));
        const fall = f.typical_fall == null ? "" : " Při zlevnění byl typický pokles " +
            Number(f.typical_fall).toLocaleString("cs-CZ") + " %.";
        pane.append(el("p", "Cena klesla v " + f.cheaper_weeks + " z " + f.weeks + " sledovaných týdnů." + fall));
    } else {
        pane.append(el("p", rating === "unverified" ? "Pro odhad chybí dostupná cena ověřená v poslední hodině." :
            "Čekáme na dostatek údajů. Potřebujeme 4 úplné týdny a ceny alespoň z 10 posledních 14 dní."));
    }
    if (f.window) {
        pane.append(el("strong", "Možné zlevnění " + f.window.map(day).join(" – ")));
    } else {
        pane.append(el("div", "Termín příštího zlevnění nelze spolehlivě určit.", "muted"));
    }
    const stats = ["Za posledních 180 dní zachyceno " + f.drops + " poklesů o alespoň 10 %"];
    if (f.interval) stats.push("typický odstup ve dnech " + f.interval);
    if (f.duration) stats.push("typická délka akce ve dnech " + f.duration);
    if (f.typical_low != null) stats.push("typické minimum akce " + format(f.typical_low));
    pane.append(el("p", stats.join(" · ") + ".", "muted"));
    const season = el("details");
    season.open = true;
    season.append(el("summary", "Sezónnost a měsíční ceny"));
    if (f.weekday != null) season.append(el("p", "Nejčastější den zlevnění · " + weekdays[f.weekday]));
    season.append(el("p", f.seasonal.length ?
        "Opakovaně levnější měsíce · " + f.seasonal.map(m => months[m-1]).join(", ") :
        f.years < 2 ? "Pro roční sezónnost potřebujeme alespoň dva dostatečně pokryté roky." :
        "V historii se žádný levnější měsíc pravidelně neopakuje."));
    if (f.months.length) {
        season.append(el("p", "Medián denních cen a počet dní s měřením", "muted"));
        const peak = Math.max(...f.months.map(m => +m[1]));
        for (const [period, value, count] of f.months) {
            const row = el("div","","monthRow");
            const bar = el("progress");
            bar.max = peak;
            bar.value = value;
            bar.setAttribute("aria-label", "Medián " + period);
            row.append(el("span", period.split("-").reverse().join("/")), bar,
                el("strong", format(value)), el("span", count + " d", "muted"));
            season.append(row);
        }
    }
    const method = el("details");
    method.append(el("summary", "Jak odhad vzniká?"),
        el("p", "Porovnáváme začátek a nejnižší cenu během dalších sedmi dní za posledních 12 týdnů. Týdny s mezerami vynecháváme. Medián poměrů vztáhneme k dnešní ceně. Pokud celé odhadované období začátku akce spadá do příštích sedmi dní, zohledníme i obvyklé minimum akcí. Jistota vychází z počtu a rozptylu pozorování. Skutečná cena se může lišit."));
    box.append(pane, season, method);
}
function comparison(box, p, c) {
    const panel = el("section", "", "outlook comparison");
    const fmt = n => money(n, p.currency);
    const pct = n => Number(n).toLocaleString("cs-CZ", {maximumFractionDigits:1}) + " %";
    panel.append(el("h3", "Jak výhodná je cena?"));
    if (c.caution) panel.append(el("strong", "Pozor, proti běžné ceně ušetříte méně, než naznačuje cenovka.", "priceWarning"));
    panel.append(el("p", c.advertised ? "Přeškrtnutá cena Lidlu " + fmt(c.advertised) + " · sleva " + pct(c.declared)
        : "Přeškrtnutou cenu Lidlu se nepodařilo ověřit.", "muted"));
    for (const w of c.windows) {
        const row = el("div", "", "comparisonRow");
        const diff = w.saving == null ? "" : +w.saving < 0 ? " · dražší o " + pct(-w.saving) : " · úspora " + pct(w.saving);
        row.append(el("span", w.days + " dní"), el("strong", w.usual == null ? "Málo dat" : fmt(w.usual) + diff));
        row.title = w.count + " dní s dostupnou cenou";
        panel.append(row);
    }
    panel.append(el("p", "Medián posledních dostupných cen jednotlivých dní před měřením. Potřebujeme alespoň 7 dní.", "muted"));
    if (c.minimum != null) panel.append(el("strong", "Minimum od začátku sledování · " + fmt(c.minimum)));
    if (!p.available || c.returned) panel.append(el("p", (p.available ? "Poslední výpadek" : "Zatím nedostupné") +
        " · " + Math.floor(c.minutes / 60) + " h " + c.minutes % 60 + " min podle kontrol"));
    box.append(panel);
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
    box.replaceChildren();
    if (h.comparison) comparison(box, p, h.comparison);
    timing(box,p,h);
    if (h.outlook) showOutlook(box, h.outlook, p.currency, h.rating);
    box.append(el("h3", "Vývoj ceny · " + ratings[h.rating]));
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
const photoChecks = new Map();
const deliveryLabels = {
    already_sent: "Dnes již odesláno", sent: "Přijato službou HA", not_due: "Čeká na čas odeslání",
    disabled: "Vypnuto", delivery_retry: "Odeslání se zopakuje",
    delivery_uncertain: "Nejistý výsledek, automaticky neopakujeme",
    promotion_unavailable: "Akční banner nedostupný",
};
function reportRows(parent, entries) {
    for (const [label, value] of entries) {
        const row = el("div", "", "diagRow");
        row.append(el("span", label), el("b", value ?? "—"));
        parent.append(row);
    }
}
function problemList(parent, title, products) {
    const list = el("details");
    list.append(el("summary", title + " · " + products.length));
    for (const p of products) {
        list.append(button(p.name + " · " + date(p.observed), () => {
            $("diagnostics").close();
            detail(p);
        }, "itemName"));
    }
    parent.append(list);
}
async function diagnostics() {
    const box = $("report");
    if (!$("diagnostics").open) $("diagnostics").showModal();
    $("reloadReport").disabled = true;
    box.textContent = "Načítám stav…";
    try {
        const {history} = await request("diagnostics");
        const s = history[0];
        box.replaceChildren();
        if (s) {
            const ok = s.status === "ok";
            const banner = el("div", "", "diagStatus " + (ok ? "buy" : "wait"));
            banner.append(el("strong",ok ? "Poslední cyklus v pořádku" : "Vyžaduje pozornost"),
                el("div",date(s.checked_at) + " · v" + s.version));
            if (s.possible_layout_change) banner.append(el("p","Možná změna struktury stránek obchodu."));
            if (s.abnormal) banner.append(el("p","Výrazný pokles počtu produktů oproti poslednímu běžnému stavu."));
            if (s.discovery_error) banner.append(el("p","Načtení katalogu selhalo."));
            if (!s.published) banner.append(el("p","Některé údaje se nepodařilo předat Home Assistantu."));
            box.append(banner, el("h3","Kontroly produktů"));
            reportRows(box, [
                ["Úspěšné kontroly", s.success + " z " + s.checked],
                ["Chyby připojení",s.network], ["Nečitelná data",s.malformed],
                ["Vynecháno kvůli značce",s.foreign_brand ?? 0],
                ["Nenalezené stránky v cyklu",s.removed], ["Celkem odložených stránek",s.missing],
                ["Načteno z katalogu",s.discovered], ["Poslední běžný počet",s.baseline],
                ["Ceny starší než 24 hodin",s.stale], ["Bez fotografie",s.no_photo],
            ]);
            box.append(el("h3","Automatická obnova"));
            reportRows(box, [
                ["Obnoveno v cyklu",s.recovered], ["Čeká na opakování",s.queued],
                ["Zpět v běžném pořadí",s.exhausted],
                ["Další pokus nejdříve",s.next_retry && date(s.next_retry)],
                ["Opakování načtení katalogu",s.next_discovery && date(s.next_discovery)],
            ]);
            box.append(el("h3","Denní e-mail"));
            reportRows(box, [["Stav",deliveryLabels[s.digest] || s.digest],
                ["Poslední přijetí službou HA",s.last_accepted && date(s.last_accepted)]]);
            box.append(el("p","Přijetí službou nepotvrzuje doručení do schránky.","muted"));
            if (s.care) {
                const c = s.care;
                const mb = n => n == null ? "—" : (n / 1048576).toLocaleString("cs-CZ", {maximumFractionDigits:2}) + " MiB";
                box.append(el("h3","Údržba databáze"));
                reportRows(box, [
                    ["Kontrola a záloha", ({ok:"Ověřeno",space:"Chybí volné místo",error:"Selhání údržby"})[c.status]],
                    ["Poslední údržba",c.at && date(c.at)], ["Velikost",mb(c.size)],
                    ["Změna od minulé údržby",mb(c.growth)], ["Záznamy v archivu",c.archived],
                    ["Týdenní přehled",({waiting:"Čeká na neděli",accepted:"Přijato službou HA",error:"Chyba přípravy",uncertain:"Nejisté odeslání"})[s.weekly]]]);
            }
            const previous = el("details");
            previous.append(el("summary","Historie kontrol · " + history.length));
            reportRows(previous, history.map(r=>[date(r.checked_at),
                r.success + "/" + r.checked + " · obnoveno " + r.recovered]));
            box.append(previous);
        } else box.append(el("p","Čekáme na dokončení prvního cyklu."));
        box.append(el("h3","Nabídky v načteném dashboardu"));
        const stale = items.filter(p=>Date.parse(asOf)-Date.parse(p.observed)>86400000);
        problemList(box,"Starší než 24 hodin",stale.sort((a,b)=>a.observed.localeCompare(b.observed)));
        problemList(box,"Bez odkazu na fotografii",items.filter(p=>!p.image));
        problemList(box,"Fotografie se nenačetla",items.filter(p=>photoChecks.get(p.id)===false));
        box.append(el("p","Prohlížeč při procházení nabídek zkontroloval fotografie u " +
            photoChecks.size + " produktů. Selhání může způsobit i připojení nebo blokování obrázků.","muted"));
    } catch (e) {
        box.textContent = "Diagnostiku se nepodařilo načíst. Zkuste to po dalším cyklu.";
    } finally {
        $("reloadReport").disabled = false;
    }
}
$("diagnose").onclick = $("reloadReport").onclick = diagnostics;
for (const [key,label] of Object.entries(merchants))
    if (key !== "lidl") $("merchant").add(new Option(label,key));
$("merchant").onchange = $("belowLidl").onchange = ()=>{ limit=24; render(); };
$("refresh").onclick = refresh;
$("browse").onclick = () => shoppingPage(false);
$("basket").onclick = () => shoppingPage(true);
$("advisor").onclick = () => shoppingPage(false,true);
$("adjust").onclick = () => {
    displayMonths(ledger.today.slice(0,7));
    shoppingPage(true);
};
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
