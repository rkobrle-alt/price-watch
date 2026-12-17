"use strict";

// Compare complete lines. A pricier item can make the whole shipment cheaper.
function routeBasket(rows, rates, respectTargets = true) {
    const fee = (n,rate) => !n || !rate || (rate.free != null && n >= cents(rate.free)) ? 0 : cents(rate.fee);
    let fixedL = 0, fixedH = 0, allL = 0, allH = 0;
    const shared = [], fixed = new Set();
    for (const r of rows) {
        const {lidl:l,other:h} = r;
        const cap = respectTargets && r.hit ? cents(r.p.target)*r.line.qty : Infinity;
        allL += l;
        allH += h ?? Infinity;
        if (h == null || h > cap) fixedL += l;
        else if (l > cap) { fixedH += h; fixed.add(r.id); }
        else shared.push(r);
    }
    const delivered = (l,h) => l+h+fee(l,rates?.lidl)+fee(h,rates?.hometrio);
    let best = Infinity, choice, lidl, hometrio;
    function consider(l,h,ids) {
        const value = delivered(l,h);
        if (value < best) {
            best = value;
            choice = new Set(ids);
            lidl = l;
            hometrio = h;
        }
    }
    const exact = !rates || shared.length <= 16;
    if (rates && exact) {
        function visit(i,l,h) {
            if (i === shared.length) return consider(l,h,fixed);
            const r = shared[i];
            visit(i+1,l+r.lidl,h);
            fixed.add(r.id);
            visit(i+1,l,h+r.other);
            fixed.delete(r.id);
        }
        visit(0,fixedL,fixedH);
    } else {
        for (const mode of ["low","lidl","hometrio"]) {
            let l = fixedL, h = fixedH;
            const ids = new Set(fixed);
            for (const r of shared) {
                if (mode === "hometrio" || (mode === "low" && r.other < r.lidl)) {
                    ids.add(r.id);
                    h += r.other;
                } else l += r.lidl;
            }
            consider(l,h,ids);
        }
    }
    return {sum:best, choice, lidl, hometrio, exact, shipping:best-lidl-hometrio,
        allL:delivered(allL,0), allH:delivered(0,allH)};
}

function renderRoutes(plan) {
    const box = $("routes"), r = plan.route;
    box.replaceChildren();
    if (plan.total) {
        const full = plan.full;
        const detail = el("details","","sheet");
        detail.append(el("summary","Celý seznam · "+czk(full.sum)+(ledger.shipping ? " s dopravou" : " bez dopravy")));
        detail.append(el("p","Vše na Lidl.cz · "+czk(full.allL)+" · Vše na Hometrio · "+
            (isFinite(full.allH) ? czk(full.allH) : "chybí nabídky")));
        detail.append(el("p",(full.exact ? "Nejlevnější varianta" : "Nejlepší ze tří variant") +
            " bez omezení cíli a rozpočtem. Neověřené položky mimo součet · "+plan.missing,"muted"));
        for (const row of plan.rows) {
            if (row.cost == null) continue;
            const external = full.choice.has(row.id);
            detail.append(el("p",(external ? "Hometrio" : "Lidl.cz")+" · "+row.line.qty+
                " × "+row.p.name+" · "+czk(external ? row.other : row.lidl)));
        }
        if (ledger.shipping) detail.append(el("b","Doprava · "+czk(full.shipping)));
        box.append(detail);
    }
    if (!plan.count) return;
    const card = el("section","","sheet");
    card.append(el("strong",r.exact ? "Nejlevnější rozdělení doporučených položek" : "Nejlepší ze tří variant"));
    const line = (name,amount) => {
        const node = el("div","","comparisonRow");
        node.append(el("span",name),el("b",isFinite(amount) ? czk(amount) : "Chybí nabídky"));
        card.append(node);
    };
    line("Vše na Lidl.cz",r.allL);
    line("Vše na Hometrio",r.allH);
    if (r.lidl) line("Vybráno · Lidl.cz",r.lidl);
    if (r.hometrio) line("Vybráno · Hometrio",r.hometrio);
    if (ledger.shipping) line("Doprava celkem",r.shipping);
    line(ledger.shipping ? "Celkem s dopravou" : "Celkem bez dopravy",r.sum);
    card.append(el("small","Jeden výrobek se všemi kusy objednáváme v jednom obchodě. Dodržujeme cíle za kus. " +
        (ledger.shipping ? "Sazby z vašeho nastavení." : "Pro přesnější odhad nastavte dopravu."),"muted"));
    box.append(card);
}

function rateControls() {
    const fields = $("rateFields");
    fields.replaceChildren();
    for (const shop of ["lidl","hometrio"]) {
        const row = el("div","","line");
        row.append(el("b",shop === "lidl" ? "Lidl.cz" : "Hometrio"));
        for (const key of ["fee","free"]) {
            const label = el("label",key === "fee" ? "Doprava v Kč" : "Zdarma od Kč");
            const input = el("input");
            input.name = shop+key;
            input.inputMode = "decimal";
            input.pattern = "[0-9]{1,9}([,.][0-9]{1,2})?";
            input.required = key === "fee";
            input.value = (ledger.shipping?.[shop][key] ?? "").replace(".",",");
            label.append(input);
            row.append(label);
        }
        fields.append(row);
    }
    $("rates").onsubmit = e=>{
        e.preventDefault();
        const rates = {};
        for (const shop of ["lidl","hometrio"]) {
            const read = key=>cash(e.target.elements[shop+key].value);
            rates[shop] = {fee:read("fee"),free:read("free") || null};
        }
        changeShop("shipping","rates",rates);
    };
    $("clearRates").onclick = ()=>changeShop("resetShipping","rates");
}

// Use consecutive, non-overlapping intervals. Missing days never imply a stable price.
function horizons(points, current) {
    const days = new Map(points.map(([d,v])=>[Date.parse(d)/86400000,cents(v)]));
    const last = Date.parse(points.at(-1)?.[0])/86400000;
    return [7,14,30].map(span=>{
        const returns = [];
        let falls = 0;
        for (let end=last;end-span>=last-365;end-=span) {
            const start = days.get(end-span);
            if (!start || !days.has(end)) continue;
            let low = start, count = 0;
            for (let i=end-span+1;i<=end;i++) {
                if (!days.has(i)) continue;
                low = Math.min(low,days.get(i));
                count++;
            }
            if (count < Math.ceil(span*0.85)) continue;
            if (low < start) falls++;
            returns.push(days.get(end)/start);
        }
        const n = returns.length;
        if (n < 4) return {span,n};
        returns.sort((a,b)=>a-b);
        const mid = (returns[Math.floor((n-1)/2)]+returns[Math.floor(n/2)])/2;
        return {span,n,estimate:Math.round(cents(current)*mid)/100,probability:Math.round(100*falls/n),
            confidence:n>=12 && returns[Math.floor(n*.75)]-returns[Math.floor(n*.25)]<=.15 ? "vyšší" :
                n>=8 ? "střední" : "nízká"};
    });
}

function timing(box,p,h) {
    const pane = el("section","","outlook timing");
    pane.append(el("h3","Kdy nakoupit"));
    const obs = h.points;
    const fresh = p.available && h.rating !== "unverified" && obs.length &&
        cents(obs.at(-1)[1]) === cents(p.price) && Date.now()-Date.parse(p.observed)<=3600000;
    const data = fresh ? horizons(obs,p.price) : [];
    const wait = data.find(x=>x.probability>=50 && x.estimate < +p.price && x.n>=8);
    const message = !fresh ? "Chybí aktuální ověřená cena." :
        p.status === "reached" ? "Cíl je splněn. Další čekání není nutné." :
        wait ? "Zvažte počkat " + wait.span + " dní a cenu znovu ověřit." :
        data.some(x=>x.n>=8) ? "Historie zatím nedává jasný důvod k odkladu." :
        "Pro doporučení délky čekání zatím chybí historie.";
    pane.append(el("strong",message));
    for (const x of data) {
        const line = el("p");
        line.append(el("b","Za " + x.span + " dní · " + (x.estimate == null ? "Málo dat" : money(x.estimate,p.currency))),
            el("small", (x.estimate == null ? "" : "Šance na pokles během období " + x.probability +
                " % · jistota " + x.confidence + " · ") + "Počet období " + x.n,"muted"));
        pane.append(line);
    }
    pane.append(el("small","Orientační odhad z mediánu poměrů koncové a počáteční ceny. Šance vyjadřuje četnost poklesů v samostatných obdobích za poslední rok. Potřebujeme alespoň 4 období, pro doporučení 8.","muted"));
    if (fresh && h.comparison?.days>=7 && +h.comparison.minimum === +p.price)
        pane.append(el("p","Na nejnižší pozorované ceně od začátku sledování.","personalReason"));
    box.append(pane);
}

const families = {"12":"X12V Team","20":"X20V Team","?":"Neurčeno"};
const kinds = {tool:"Nářadí", battery:"Akumulátor", charger:"Nabíječka"};

function identifyGear(name) {
    const t = name.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
    const bare = /bez (?:aku(?:mulator\w*)?|baterii)\b/.test(t);
    const chargerMissing = /bez .*nabijeck/.test(t);
    const combo = !bare && /akumulator|bateri/.test(t) && /nabijeck/.test(t);
    const kind = !bare && !combo && !/\b(sada|set|s|pro|bez)\b/.test(t) ?
        /\b(?:rychlo|dvojita )?nabijecka\b/.test(t) ? "charger" : /\bakumulator\b/.test(t) ? "battery" : "tool" : "tool";
    const twelve = /\bx\s*12\s*v\s*team\b|\b(?:papk|plgk)\s*12/.test(t);
    const twenty = /\bx\s*20\s*v\s*team\b|\b(?:paps?|plgs?|pdslg)\s*20/.test(t);
    const family = twelve === twenty ? "?" : twelve ? "12" : "20";
    const hint = /\b(12|20)\s*(?:v\b|[- ]?li\b)/.exec(t)?.[1];
    return {family, kind, hint, bare, chargerMissing, count:/\b2\s*[x×]\s*20/.test(t) ? 2 : 1};
}

function accessoryAdvice(p,gear={},catalog,now,price,qty,systems={}) {
    const spec = identifyGear(p.name);
    if (!spec.bare) return "";
    const family = gear?.[p.id]?.family ?? systems[p.id] ?? spec.family;
    const message = ["Bez akumulátoru" + (spec.chargerMissing ? " a nabíječky" : "")];
    if (family === "?") return message[0] + ". Ověřte systém" +
        (spec.hint ? " · údaj " + spec.hint + " V sám nestačí." : " v návodu.") +
        " Systém potvrďte v detailu výrobku.";
    message.push(families[family]);
    let extra = 0, known = true;
    for (const kind of spec.chargerMissing ? ["battery","charger"] : ["battery"]) {
        const needed = kind === "charger" ? 1 : qty*spec.count;
        const have = Object.values(gear ?? {}).filter(g=>g.kind===kind && g.family===family)
            .reduce((n,g)=>n+g.qty,0);
        const missing = needed-have;
        if (missing<=0) {
            message.push(kinds[kind]+" máte");
            continue;
        }
        const options = catalog.filter(x=>{
            if (x.hidden || !x.available || x.currency!=="CZK" || !(+x.price>0) ||
                !(now-Date.parse(x.observed)>=0 && now-Date.parse(x.observed)<=3600000)) return false;
            const candidate = identifyGear(x.name);
            return candidate.family===family && candidate.kind===kind;
        }).sort((a,b)=>a.price-b.price);
        if (!options.length) {
            known = false;
            message.push(kinds[kind]+" · chybí cena pro "+missing+" ks");
        } else {
            const amount = cents(options[0].price)*missing;
            extra += amount;
            message.push(missing+" × "+options[0].name+" za "+czk(amount));
        }
    }
    if (known && price != null) message.push("Odhad za komplet bez dopravy "+czk(price+extra));
    message.push("Ověřte model, počet a kapacitu v návodu.");
    return message.join(" · ");
}

function gearControls(p) {
    const owned = ledger.gear?.[p.id];
    const spec = identifyGear(p.name);
    const info = $("info");
    const advice = accessoryAdvice(p,ledger.gear,items,Date.now(),
        p.available && Date.now()-Date.parse(p.observed)<=3600000 ? cents(p.price) : null,1,ledger.systems);
    if (advice) info.append(el("p",advice,"priceWarning"));
    const panel = el("details","","sheet gearControls");
    panel.append(el("summary",owned ? "V dílně · upravit výbavu" : "Potvrdit systém nebo přidat do dílny"));
    panel.append(el("p","Před uložením potvrďte typ a systém podle štítku. Jen napětí kompatibilitu nezaručuje.","muted"));
    function select(label,values,key) {
        const input = el("select");
        for (const [value,name] of Object.entries(values)) input.add(new Option(name,value));
        input.value = key;
        const field = el("label",label);
        field.append(input);
        panel.append(field);
        return input;
    }
    const kind = select("Typ",kinds,owned?.kind ?? spec.kind);
    const family = select("Systém",families,owned?.family ?? ledger.systems?.[p.id] ?? spec.family);
    if (!owned && spec.bare) panel.append(button("Potvrdit systém bez nákupu",()=>{
        if (busy) return;
        $("detail").close();
        changeShop("system",p.id,{qty:1,family:family.value,kind:"tool"});
    },"confirmSystem"));
    const qty = el("input");
    qty.type = "number"; qty.min = 1; qty.max = 999; qty.required = true;
    qty.value = owned?.qty ?? 1;
    qty.setAttribute("aria-label","Počet kusů v dílně");
    panel.append(qty,button("Uložit do dílny",()=>{
        if (busy || !qty.reportValidity()) return;
        $("detail").close();
        changeShop("own",p.id,{qty:+qty.value,family:family.value,kind:kind.value});
    },"primary"));
    info.append(panel);
}

function renderWorkshop() {
    const box = $("workshop");
    box.replaceChildren(el("p","V detailu výrobku potvrďte systém a počet kusů. U nářadí bez baterie zohledníme, co už máte.","muted"));
    for (const [id,g] of Object.entries(ledger.gear ?? {})) {
        const row = el("div","","line"), p = items.find(x=>x.id===id);
        row.append(p ? button(g.name,()=>detail(p),"itemName") : el("b",g.name),
            el("span",g.qty+" × "+kinds[g.kind]+" · "+families[g.family]),
            button("Odebrat",()=>changeShop("disown",id)));
        box.append(row);
    }
    box.append(button("Vybrat z katalogu",()=>shoppingPage(false)));
}

function savingsSummary(entries,prefix) {
    let spent = 0, base = 0, saved = 0, best, covered = 0, count = 0;
    for (const e of entries) {
        if (!e.day.startsWith(prefix)) continue;
        count++;
        spent += cents(e.paid);
        if (e.baseline == null) continue;
        covered++;
        const delta = cents(e.baseline)-cents(e.paid);
        base += cents(e.baseline);
        saved += delta;
        if (delta>0 && (!best || delta>best.delta)) best = {name:e.name,delta};
    }
    return {spent,saved,best,covered,count,percent:base ? saved*100/base : null};
}

function renderSavings(month) {
    const box = $("savings");
    box.replaceChildren();
    for (const key of [month,month.slice(0,4)]) {
        const s = savingsSummary(ledger.entries,key);
        const tile = el("section","","sheet");
        tile.append(el("b",key.length===4 ? "Rok "+key : "Měsíc "+key),
            el("strong",s.covered ? czk(s.saved) : "Bez srovnání","price"),
            el("div","Útrata "+czk(s.spent)+" · srovnáno "+s.covered+" z "+s.count,"muted"));
        if (s.percent != null) tile.append(el("p","Úspora proti obvyklé ceně "+
            s.percent.toLocaleString("cs-CZ",{maximumFractionDigits:1})+" %"));
        if (s.best) tile.append(el("div","Největší úspora · "+s.best.name+" · "+czk(s.best.delta),"personalReason"));
        box.append(tile);
    }
    if (month === ledger.today.slice(0,7)) {
        const t = ledger.totals[month].remaining;
        const plan = purchasePlan(new Map(items.map(p=>[p.id,p])),ledger.items,shopState,
            t == null ? null : cents(t),Date.now(),ledger.shipping);
        box.append(el("p","Možná další úspora u doporučených položek proti Lidlu · "+czk(plan.saving)+
            (ledger.shipping ? " včetně dopravy" : " bez dopravy")+". Do skutečných úspor se nezapočítává.","muted"));
    }
}
