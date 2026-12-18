"use strict";
let ledger, buying;
const cents = v => Math.round(Number(v) * 100);
const amountLabel = v => Number(v).toLocaleString("cs-CZ", {
    style:"currency",currency:"CZK",minimumFractionDigits:cents(v)%100 ? 2 : 0,
});
const czk = v => amountLabel(v / 100);
const cash = v => v.trim().replace(",", ".");
const validCash = v => /^\d{1,9}(\.\d{1,2})?$/.test(v);

function shoppingPage(open, advisor = false) {
    $("assistant").hidden = !advisor;
    $("advisor").setAttribute("aria-pressed", String(advisor));
    $("offers").hidden = open || advisor;
    $("shopping").hidden = !open;
    $("browse").setAttribute("aria-pressed", String(!open && !advisor));
    $("basket").setAttribute("aria-pressed", String(open));
    $("alert").textContent = "";
    if (open) renderShopping();
    if (advisor) renderAssistant();
    window.scrollTo(0, 0);
}

async function changeShop(action, id, fields = {}) {
    if (busy || !ledger) return;
    busy = true;
    const alert = $(action === "receipt" ? "scanStatus" : $("purchase").open ? "buyError" : "alert");
    alert.textContent = "";
    try {
        ledger = await request("shopping", {action, id, revision:ledger.revision, ...fields});
        if (action === "buy") {
            $("purchase").close();
            displayMonths(fields.day.slice(0, 7));
        }
        if (action === "receipt") {
            clearReceipt();
            $("scanner").open = false;
            displayMonths(fields.day.slice(0,7));
            $("alert").textContent = "Účtenka je uložená. Aktualizuji doporučení…";
        }
        if (["buy","undo","budget","receipt"].includes(action)) {
            const updated = await request("catalog").catch(() => null);
            suggestions = updated?.recommendations ?? null;
        }
        renderShopping();
        render();
        $("alert").textContent = action === "receipt" ? "Účtenka uložena · počet položek " + fields.rows.length :
            action === "list" ? "Nákupní seznam uložen." : "Uloženo.";
    } catch (e) {
        alert.textContent = e.message;
        alert.scrollIntoView({block:"nearest"});
    } finally {
        busy = false;
    }
}

function saveBudget(event) {
    event.preventDefault();
    const amount = cash($("cap").value);
    if (amount && !validCash(amount)) {
        $("alert").textContent = "Zadejte nezápornou částku s nejvýše dvěma desetinnými místy.";
        return;
    }
    changeShop("budget", $("month").value, {amount:amount || null});
}

function purchase(id, item, price) {
    buying = id;
    $("productName").textContent = item.name;
    $("day").value = $("day").max = ledger.today;
    $("pieces").value = item.qty;
    $("paid").value = price == null ? "" : (price / 100).toFixed(2).replace(".", ",");
    $("pieces").oninput = () => { $("paid").value = ""; };
    $("buyError").textContent = "";
    $("purchase").showModal();
}

function savePurchase(event) {
    event.preventDefault();
    const paid = cash($("paid").value);
    if (!validCash(paid)) {
        $("buyError").textContent = "Zadejte celkovou částku podle účtenky v Kč.";
        return;
    }
    changeShop("buy", buying, {qty:Number($("pieces").value), day:$("day").value, paid});
}

function displayMonths(selected) {
    const select = $("month");
    select.replaceChildren(...Object.keys(ledger.totals).sort().reverse().map(m =>
        new Option(new Date(m + "-01T12:00:00").toLocaleDateString("cs-CZ",
            {month:"long",year:"numeric"}), m)));
    select.value = ledger.totals[selected] ? selected : ledger.today.slice(0,7);
}

function renderShopping() {
    $("advisor").disabled = !ledger;
    $("basket").disabled = !ledger;
    if (!ledger) {
        $("assistant").hidden = true;
        $("advisor").setAttribute("aria-pressed","false");
        $("alert").textContent = "Nákupy nelze načíst. Zkuste Obnovit.";
        $("shopping").hidden = true;
        $("offers").hidden = false;
        $("browse").setAttribute("aria-pressed","true");
        $("basket").setAttribute("aria-pressed","false");
        return;
    }
    $("basket").textContent = "Moje nákupy · " + Object.keys(ledger.items).length;
    displayMonths($("month").value);
    const month = $("month").value;
    const totals = ledger.totals[month];
    const lines = ledger.entries.filter(e => e.day.startsWith(month)).reverse()
        .sort((a,b) => b.day.localeCompare(a.day));
    const remaining = totals.remaining == null ? null : cents(totals.remaining);
    $("balance").replaceChildren(...[
        ["Zaplaceno",amountLabel(totals.spent)],
        [remaining < 0 ? "Překročeno o" : "Zbývá", remaining == null ? "Bez limitu" : czk(Math.abs(remaining))],
        ["Úspora",totals.savings == null ? "—" : amountLabel(totals.savings)],
    ].map(([label,value]) => {
        const cell = el("div",label);
        cell.append(el("strong",value));
        return cell;
    }));
    $("cap").value = (totals.budget ?? "").replace(".",",");
    $("usage").hidden = totals.budget == null;
    $("usage").max = Math.max(1,cents(totals.budget));
    $("usage").value = cents(totals.spent);
    $("usage").classList.toggle("wait",remaining < 0);
    $("coverage").textContent = "Prázdná částka zruší limit. Srovnání cen u " +
        totals.covered + " z " + lines.length + " nákupů." +
        (totals.covered ? " Obvyklá cena celkem " + amountLabel(totals.baseline) +
         " · Úspora " + totals.percent.replace(".",",") + " %." : "") +
        " Záporná úspora znamená nákup nad obvyklou cenou.";
    $("receipts").replaceChildren(...lines.map(receipt));
    if (!lines.length) $("receipts").append(el("p","V tomto měsíci zatím nemáte zapsaný nákup.","muted"));
    renderPlan(month === ledger.today.slice(0,7), remaining);
    renderSavings(month);
    renderAssets();
    renderMail();
    renderFinance(month,lines);
    if (!$("assistant").hidden) renderAssistant();
}

function receipt(e) {
    const row = el("div","","sheet line");
    const info = el("div");
    if (e.receipt) info.append(el("small","Účtenka · "+e.shop,"muted"));
    info.append(el("strong",e.name), el("div",e.day.split("-").reverse().join(". ") +
        " · " + (e.weight ? e.weight+" kg" : e.qty+" ks") + " · Zaplaceno " + amountLabel(e.paid),"muted"));
    info.append(el("div", !e.id ? "Mimo katalog · bez srovnání" : e.baseline == null ? "Chybí alespoň 7 dní cenové historie." :
        "Obvykle " + amountLabel(e.baseline) + " · Úspora " + czk(cents(e.baseline)-cents(e.paid)), "tag"));
    row.append(info, button("Stornovat", () => {
        if (confirm("Stornovat nákup „" + e.name + "“ za " + amountLabel(e.paid) + " a vrátit položku na seznam?"))
            changeShop("undo",e.key);
    }));
    return row;
}

function evaluateLine(id, line, p, stores, now, rates = null) {
    const result = {id,line,p,decision:"Ověřit",cost:null,saving:0,shop:"Lidl.cz"};
    const recent = (stamp,hours) => {
        const age = now - Date.parse(stamp);
        return age >= 0 && age <= hours*3600000;
    };
    if (!p || p.hidden || !p.available || p.currency !== "CZK" || !(cents(p.price)>0))
        return {...result,reason:p?.hidden ? "Skrytá položka" : "Chybí dostupná nabídka v Kč"};
    if (!recent(p.observed,1))
        return {...result,reason:"Cena je starší než hodinu nebo má neplatný čas"};
    let unit = cents(p.price);
    result.prices = {lidl:unit * line.qty};
    result.times = {lidl:p.observed};
    result.checked = p.observed;
    for (const x of p.shops) {
        const k = x.source ?? "hometrio";
        const checked = x.checked ?? stores.checked;
        if (merchants[k] !== x.shop || (rates && !rates[k]) ||
            (x.status ?? stores.status) !== "ok" || !recent(checked,6)) continue;
        const price = cents(x.price);
        if (x.available && !x.uncertain && x.difference != null && price > 0) {
            result.prices[k] = Math.min(result.prices[k] ?? Infinity,price*line.qty);
            result.times[k] = checked;
            if (price >= unit) continue;
            unit = price;
            result.shop = x.shop;
            result.checked = checked;
        }
    }
    result.cost = unit * line.qty;
    result.saving = (cents(p.price)-unit) * line.qty;
    if (p.target != null) {
        if (p.targetCurrency !== "CZK") return {...result,reason:"Cíl je v jiné měně"};
        const gap = unit - cents(p.target);
        return gap <= 0 ? {...result,hit:true,decision:"Koupit",reason:"V limitu " + czk(cents(p.target)) + " za kus"} :
            {...result,decision:"Počkat",reason:"Nad cílem o " + czk(gap) + " za kus"};
    }
    if (p.score == null) return {...result,reason:"Chybí hodnocení ceny"};
    return {...result,decision:p.score >= 75 ? "Koupit" : "Počkat",
        reason:"Lidl · " + p.score + "/100 · " + p.reason};
}

function purchasePlan(catalog, list, stores, remaining, now, rates = null) {
    const rows = Object.entries(list).map(([id,line]) => evaluateLine(id,line,catalog.get(id),stores,now,rates));
    rows.sort((a,b) => Number(!!b.hit)-Number(!!a.hit) ||
        (b.p?.score ?? -1)-(a.p?.score ?? -1) || a.id.localeCompare(b.id));
    const priced = rows.filter(r=>r.cost != null);
    const full = routeBasket(priced,rates,false);
    const candidates = rows.filter(r=>r.decision==="Koupit");
    const together = routeBasket(candidates,rates);
    const fits = remaining == null || together.sum <= remaining;
    const selected = fits ? candidates : [];
    let route = fits ? together : routeBasket([],rates);
    for (const row of fits ? [] : candidates) {
        const next = routeBasket([...selected,row],rates);
        if (remaining != null && next.sum > remaining) {
            row.decision = "Odložit";
            row.reason += " · Do rozpočtu chybí " + czk(next.sum - remaining);
            continue;
        }
        route = next;
        selected.push(row);
    }
    for (const row of selected) {
        const k = route.choice.get(row.id);
        row.shop = merchants[k];
        row.checked = row.times[k];
        row.cost = row.prices[k];
        row.saving = row.prices.lidl-row.cost;
    }
    return {rows,sum:route.sum,saving:route.allL-route.sum,count:selected.length,
        missing:rows.length-priced.length,total:full.sum,route,full};
}

function renderPlan(current, remaining) {
    const {rows,sum,missing,count,total} = purchasePlan(new Map(items.map(p=>[p.id,p])),
        ledger.items,shopState,remaining,Date.now(),ledger.shipping);
    $("planned").replaceChildren();
    for (const {id,line,p,cost,shop,decision,reason,checked} of rows) {
        const row = el("div","","sheet line");
        const info = el("div");
        const price = cost;
        info.append(p ? button(p.name,()=>detail(p),"itemName") : el("strong",line.name),
            el("div",price == null ? reason :
            shop + " · " + line.qty + " × " + czk(price/line.qty) + " · " + czk(price) +
            " · " + date(checked),"muted"));
        if (p?.target != null) info.append(el("div","Cíl za kus " +
            money(p.target,p.targetCurrency) + " · " + labels[p.status],"muted"));
        if (current && decision === "Koupit")
            info.append(el("span","✓ V doporučeném výběru · " + reason,"tag"));
        const controls = el("div","","actions");
        if (p?.currency === "CZK") {
            const qty = el("input");
            qty.type = "number"; qty.min = 1; qty.max = 999; qty.value = line.qty;
            qty.setAttribute("aria-label","Počet kusů " + line.name);
            qty.onchange = () => {
                if (qty.value && qty.checkValidity()) changeShop("list",id,{qty:Number(qty.value)});
                else qty.value = line.qty;
            };
            controls.append(qty, button("Zakoupeno",()=>{
                if (!busy && +qty.value === line.qty) purchase(id,line,price);
            },"primary"));
        }
        controls.append(button("Odebrat",()=>changeShop("remove",id)));
        row.append(info,controls);
        $("planned").append(row);
    }
    $("planTotal").textContent = (ledger.shipping ? "Celý seznam s dopravou · " : "Ověřené ceny bez dopravy · ") + czk(total);
    $("suggest").textContent = (!current ? "Seznam je aktuální. Pro doporučení zvolte aktuální měsíc." :
        "Asistent doporučuje " + count + " položek za " + czk(sum) +
        (remaining == null ? " bez omezení rozpočtem." : " v rámci rozpočtu.")) +
        (missing ? " Mimo součet kvůli nedostupné ceně · " + missing : "");
    if (!rows.length) $("planned").append(button("Přidat z nabídek",()=>shoppingPage(false)));
}

function assistantCard(row, tip) {
    const {id,line,p,shop,cost,saving,decision,reason} = row;
    const card = el("div","","sheet planCard");
    if (p && !p.hidden && /^https:\/\//i.test(p.image)) {
        const img = el("img");
        img.alt = "";
        img.loading = "lazy";
        img.onerror = () => img.remove();
        img.src = p.image;
        card.append(img);
    }
    const info = el("div");
    info.append(el("strong",tip || decision,decision === "Koupit" ? "tag" : "muted"),
        p ? button(p.name,()=>detail(p),"itemName") : el("strong",line.name));
    if (cost != null) {
        info.append(el("b",shop + " · " + line.qty + " ks · " + czk(cost)),
            el("small","Kontrola " + date(row.checked),"muted"));
        if (saving > 0) info.append(el("div","O " + czk(saving) + " méně než na Lidl.cz","personalReason"));
        if (saving < 0) info.append(el("div","Vyšší cena za zboží se vyplatí díky dopravě.","muted"));
        const kit = accessoryAdvice(p,ledger.equipment,items,Date.now(),cost,line.qty,ledger.systems);
        if (kit) info.append(el("div",kit,"personalReason"));
    }
    if (p && platformWarning(p,ledger)) info.append(el("p",platformWarning(p,ledger),"priceWarning"));
    info.append(el("div",reason,"muted"));
    if (p?.alternatives.length && !p.hidden)
        info.append(button("Porovnat alternativy",()=>detail(p,null,true)));
    card.append(info);
    if (tip) card.append(button("+ Na seznam",()=>changeShop("list",id,{qty:1}),"primary"));
    else if (p?.currency === "CZK")
        card.append(button("Zakoupeno",()=>{if (!busy) purchase(id,line,cost);}));
    return card;
}

function renderAssistant() {
    const month = ledger.today.slice(0,7);
    const balance = ledger.totals[month].remaining;
    const remaining = balance == null ? null : cents(balance);
    const catalog = new Map(items.map(p=>[p.id,p]));
    const now = Date.now();
    const plan = purchasePlan(catalog,ledger.items,shopState,remaining,now,ledger.shipping);
    rateControls();
    renderRoutes(plan);
    renderWorkshop();
    $("planDate").textContent = "Katalog načten " + date(asOf);
    $("estimate").replaceChildren();
    for (const [label,value] of [
        ["Koupit teď · " + plan.count,czk(plan.sum)],
        ["Rozdíl proti Lidlu",czk(plan.saving)],
        ["Po nákupu zbude",remaining == null ? "Bez limitu" : czk(remaining-plan.sum)],
    ]) {
        const tile = el("div",label);
        tile.append(el("strong",value));
        $("estimate").append(tile);
    }
    $("method").textContent = "Přednost mají splněné cíle, pak nabídky bez cíle od 75 bodů. " +
        (ledger.shipping ? "Doprava podle vašeho nastavení. " : "Ceny bez dopravy. ") +
        "Volitelné příslušenství je mimo rozpočet. Před nákupem ověřte cenu a balení. " +
        "Celý seznam s ověřenou cenou · " + czk(plan.total) +
        (plan.missing ? " · Mimo součet " + plan.missing : "");
    const decisions = $("decisions");
    decisions.replaceChildren();
    for (const group of ["Koupit","Počkat","Odložit","Ověřit"])
        for (const row of plan.rows)
            if (row.decision === group) decisions.append(assistantCard(row));
    if (!plan.rows.length) decisions.append(el("p","Seznam je prázdný. Přidejte první výrobek z tipů nebo katalogu."),
        button("Procházet nabídky",()=>shoppingPage(false),"primary"));

    const picks = suggestions?.picks ?? {};
    const watched = items.filter(p => p.favorite || p.target != null)
        .sort((a,b)=>Number(b.status==="reached")-Number(a.status==="reached") ||
            (b.score ?? -1)-(a.score ?? -1));
    const ids = new Set([...watched.map(p=>p.id),...Object.keys(picks)]);
    const ideas = $("ideas");
    ideas.replaceChildren();
    for (const id of ids) {
        const p = catalog.get(id);
        if (!p || p.hidden || ledger.items[id] || p.currency !== "CZK") continue;
        const row = evaluateLine(id,{qty:1},p,shopState,now,ledger.shipping);
        if (row.cost == null) continue;
        const why = p.target != null ? "Hlídaná cena" : p.favorite ? "Oblíbené" :
            suggestions.personal ? picks[id] : "Obecný tip";
        ideas.append(assistantCard(row,why));
        if (ideas.childElementCount === 5) break;
    }
    if (!ideas.childElementCount)
        ideas.append(el("p","Žádné další aktuální tipy. V katalogu můžete označit oblíbené produkty nebo nastavit cíle."));
}
