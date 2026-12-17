"use strict";
let ledger, buying;
const cents = v => Math.round(Number(v) * 100);
const amountLabel = v => Number(v).toLocaleString("cs-CZ", {
    style:"currency",currency:"CZK",minimumFractionDigits:cents(v)%100 ? 2 : 0,
});
const czk = v => amountLabel(v / 100);
const cash = v => v.trim().replace(",", ".");
const validCash = v => /^\d{1,9}(\.\d{1,2})?$/.test(v);

function shoppingPage(open) {
    $("offers").hidden = open;
    $("shopping").hidden = !open;
    $("browse").setAttribute("aria-pressed", String(!open));
    $("basket").setAttribute("aria-pressed", String(open));
    $("alert").textContent = "";
    if (open) renderShopping();
    window.scrollTo(0, 0);
}

async function changeShop(action, id, fields = {}) {
    if (busy || !ledger) return;
    busy = true;
    const alert = $($("purchase").open ? "buyError" : "alert");
    alert.textContent = "";
    try {
        ledger = await request("shopping", {action, id, revision:ledger.revision, ...fields});
        if (action === "buy") {
            $("purchase").close();
            displayMonths(fields.day.slice(0, 7));
        }
        renderShopping();
        if (["buy","undo","budget"].includes(action)) {
            const updated = await request("catalog").catch(() => null);
            suggestions = updated?.recommendations ?? null;
        }
        render();
        $("alert").textContent = action === "list" ? "Nákupní seznam uložen." : "Uloženo.";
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
    $("basket").disabled = !ledger;
    if (!ledger) {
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
}

function receipt(e) {
    const row = el("div","","sheet line");
    const info = el("div");
    info.append(el("strong",e.name), el("div",e.day.split("-").reverse().join(". ") +
        " · " + e.qty + " ks · Zaplaceno " + amountLabel(e.paid),"muted"));
    info.append(el("div", e.baseline == null ? "Chybí alespoň 7 dní cenové historie." :
        "Obvykle " + amountLabel(e.baseline) + " · Úspora " + czk(cents(e.baseline)-cents(e.paid)), "tag"));
    row.append(info, button("Stornovat", () => {
        if (confirm("Stornovat nákup „" + e.name + "“ za " + amountLabel(e.paid) + " a vrátit položku na seznam?"))
            changeShop("undo",e.key);
    }));
    return row;
}

function renderPlan(current, remaining) {
    const catalog = new Map(items.map(p => [p.id,p]));
    let sum = 0, missing = 0, suggested = 0, count = 0;
    const rows = Object.entries(ledger.items).map(([id,line]) => ({id,line,p:catalog.get(id)}));
    rows.sort((a,b) => Number(b.p?.status==="reached") - Number(a.p?.status==="reached") ||
        (b.p?.score ?? -1) - (a.p?.score ?? -1));
    $("planned").replaceChildren();
    for (const {id,line,p} of rows) {
        const row = el("div","","sheet line");
        const info = el("div");
        const price = p?.available && p.currency==="CZK" ? cents(p.price)*line.qty : null;
        if (price == null) missing++;
        else sum += price;
        info.append(p ? button(p.name,()=>detail(p),"itemName") : el("strong",line.name),
            el("div",price == null ? "Cena není dostupná" :
            line.qty + " × " + amountLabel(p.price) + " · " + czk(price) + " · " + date(p.observed),"muted"));
        if (p?.target != null) info.append(el("div","Cíl za kus " +
            money(p.target,p.targetCurrency) + " · " + labels[p.status],"muted"));
        const hit = p?.status === "reached";
        if (current && remaining != null && price != null && !p.hidden &&
            Date.now()-Date.parse(p.observed)<=3600000 && (hit || (p.target == null && p.score >= 75)) &&
            suggested+price <= remaining) {
            suggested += price;
            count++;
            info.append(el("span","✓ V doporučeném výběru · " + (hit ? "Cíl dosažen" : p.action),"tag"));
        }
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
    $("planTotal").textContent = "Dostupné položky · " + czk(sum);
    $("suggest").textContent = (!current ? "Seznam je aktuální. Pro doporučení zvolte aktuální měsíc." :
        remaining == null ? "Nastavte rozpočet pro doporučený výběr." :
        "Do rozpočtu vybíráme nejdřív splněné cíle, pak nabídky bez cíle od 75 bodů. Výběr obsahuje " +
        count + " položek za " + czk(suggested) + ".") +
        (missing ? " Mimo součet kvůli nedostupné ceně · " + missing : "");
    if (!rows.length) $("planned").append(button("Přidat z nabídek",()=>shoppingPage(false)));
}
