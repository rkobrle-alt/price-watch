"use strict";

const merchants = {lidl:"Lidl.cz",hometrio:"Hometrio",risesnu:"Říše snů",nejlevnejsizbozi:"Nejlevnější Zboží"};

// Compare complete lines. A pricier item can make the whole shipment cheaper.
function routeBasket(rows, rates, respectTargets = true) {
    const keys = Object.keys(merchants).filter(k=>!rates || rates[k]);
    const fee = (n,k) => !n || !rates || (rates[k].free != null && n >= cents(rates[k].free))
        ? 0 : cents(rates[k].fee);
    const single = {}, subtotals = {}, choices = new Map(), variable = [];
    for (const k of keys) {
        subtotals[k] = 0;
        const amount = rows.reduce((sum,r)=>sum+(r.prices[k] ?? Infinity),0);
        single[k] = amount + fee(amount,k);
    }
    let combinations = 1;
    for (const row of rows) {
        const cap = respectTargets && row.hit ? cents(row.p.target)*row.line.qty : Infinity;
        const options = keys.filter(k=>row.prices[k] != null && row.prices[k]<=cap)
            .sort((a,b)=>row.prices[a]-row.prices[b]);
        if (options.length === 1) {
            choices.set(row.id,options[0]);
            subtotals[options[0]] += row.prices[options[0]];
        } else {
            combinations *= options.length;
            variable.push({row,options});
        }
    }
    const exact = !rates || combinations <= 65536;
    let best = {sum:Infinity};
    function consider() {
        let sum = 0, shipping = 0;
        for (const k of keys) {
            sum += subtotals[k];
            shipping += fee(subtotals[k],k);
        }
        if (sum+shipping < best.sum)
            best = {sum:sum+shipping,shipping,choice:new Map(choices),subtotals:{...subtotals}};
    }
    function visit(i) {
        if (i===variable.length) return consider();
        const {row,options} = variable[i];
        for (const k of options) {
            choices.set(row.id,k);
            subtotals[k] += row.prices[k];
            visit(i+1);
            subtotals[k] -= row.prices[k];
        }
    }
    if (rates && exact) visit(0);
    else {
        for (const preferred of rates ? [null,...keys] : [null]) {
            for (const {row,options} of variable) {
                const k = options.includes(preferred) ? preferred : options[0];
                choices.set(row.id,k);
                subtotals[k] += row.prices[k];
            }
            consider();
            for (const {row} of variable) subtotals[choices.get(row.id)] -= row.prices[choices.get(row.id)];
        }
    }
    return {...best,exact,single,allL:single.lidl};
}

function renderRoutes(plan) {
    const box = $("routes");
    box.replaceChildren();
    function summary(node,route,rows) {
        const line = (label,value)=>{
            const row = el("div","","comparisonRow");
            row.append(el("span",label),el("b",isFinite(value) ? czk(value) : "Chybí nabídky"));
            node.append(row);
        };
        for (const [k,v] of Object.entries(route.single)) line("Vše · "+merchants[k],v);
        for (const [k,v] of Object.entries(route.subtotals))
            if (v) line("Vybráno · "+merchants[k],v);
        if (ledger.shipping) line("Doprava celkem",route.shipping);
        line(ledger.shipping ? "Celkem s dopravou" : "Celkem bez dopravy",route.sum);
        node.append(el("small",route.exact ? "Nejlevnější rozdělení po celých položkách." :
            "Přes 65 536 kombinací. Porovnáváme nejlevnější položky a varianty s předností jednotlivých obchodů.","muted"));
        for (const row of rows) {
            const k = route.choice.get(row.id);
            if (k) node.append(el("p",merchants[k]+" · "+row.line.qty+" × "+row.p.name+" · "+czk(row.prices[k])));
        }
    }
    if (plan.total) {
        const detail = el("details","","sheet");
        detail.append(el("summary","Celý seznam · "+czk(plan.total)+(ledger.shipping ? " s dopravou" : " bez dopravy")));
        detail.append(el("p","Bez omezení cíli a rozpočtem. Neověřené položky mimo součet · "+plan.missing,"muted"));
        summary(detail,plan.full,plan.rows);
        box.append(detail);
    }
    if (!plan.count) return;
    const card = el("section","","sheet");
    card.append(el("strong","Doporučený nákup podle cílů a rozpočtu"));
    summary(card,plan.route,[]);
    box.append(card);
}

function rateControls() {
    const fields = $("rateFields");
    fields.replaceChildren();
    for (const shop of Object.keys(merchants)) {
        const row = el("div","","line");
        row.append(el("b",merchants[shop]));
        for (const key of ["fee","free"]) {
            const label = el("label",key === "fee" ? "Doprava v Kč" : "Zdarma od Kč");
            const input = el("input");
            input.name = shop+key;
            input.inputMode = "decimal";
            input.pattern = "[0-9]{1,9}([,.][0-9]{1,2})?";
            input.required = key === "fee" && ["lidl","hometrio"].includes(shop);
            input.value = (ledger.shipping?.[shop]?.[key] ?? "").replace(".",",");
            label.append(input);
            row.append(label);
        }
        fields.append(row);
    }
    $("rates").onsubmit = e=>{
        e.preventDefault();
        const rates = {};
        for (const shop of Object.keys(merchants)) {
            const read = key=>cash(e.target.elements[shop+key].value);
            if (!read("fee") && !read("free")) continue;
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
    if (platformWarning(p,ledger)) info.append(el("p",platformWarning(p,ledger),"priceWarning"));
    const advice = accessoryAdvice(p,ledger.equipment,items,Date.now(),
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

function platformWarning(p,state) {
    const spec=identifyGear(p.name);
    const target=state.gear?.[p.id]?.family ?? state.systems?.[p.id] ?? spec.family;
    if (target==="?") return "";
    const owned=Object.values(state.equipment ?? {}).filter(g=>g.family!=="?" &&
        (spec.kind==="tool" ? g.kind==="battery" : g.kind!==spec.kind));
    if (!owned.length || owned.some(g=>g.family===target)) return "";
    return "Pozor · "+families[target]+" není kompatibilní s vaší výbavou "+families[owned[0].family]+".";
}

function renderAssets() {
    const box=$("assets"), search=$("assetSearch"), all=$("allAssets");
    search.oninput=all.onchange=renderAssets;
    const assets=ledger.entries.filter(e=>e.asset);
    $("inventoryTotals").textContent=assets.reduce((n,e)=>n+e.qty,0)+" ks · "+amountLabel(ledger.value)+
        " · Záruka do 30 dnů "+assets.filter(e=>e.due).length;
    box.replaceChildren();
    for (const e of ledger.entries.filter(e=>(e.asset || all.checked) &&
        receiptKey(e.name).includes(receiptKey(search.value))).sort((a,b)=>(a.until||"z").localeCompare(b.until||"z"))) {
        const row=el("details","","sheet");
        row.append(el("summary",e.name+" · "+amountLabel(e.paid)+(e.until ? " · do "+e.until : ""),
            e.due ? "priceWarning" : ""));
        row.append(el("p",e.day+" · "+(e.shop||"Obchod neuveden")+" · "+(e.weight ? e.weight+" kg" : e.qty+" ks")));
        const form=el("form","","scanFields");
        function field(label,type,value,options) {
            const input=el(options ? "select" : "input");
            if (options) for (const [k,v] of Object.entries(options)) input.add(new Option(v,k));
            else input.type=type;
            if (type==="checkbox") input.checked=value;
            else input.value=value;
            const wrap=el("label",label);
            wrap.append(input); form.append(wrap);
            return input;
        }
        const asset=field("V inventáři","checkbox",e.asset);
        const shop=field("Obchod","text",e.shop||"Neuvedeno");
        const category=field("Kategorie","text",e.category);
        const until=field("Konec záruky","date",e.until||"");
        until.min=e.day;
        const kind=field("Typ","",e.kind,kinds);
        const family=field("Systém","",e.family,families);
        form.append(el("button","Uložit vybavení","primary"));
        form.onsubmit=event=>{
            event.preventDefault();
            changeShop("asset",e.key,{asset:asset.checked,shop:shop.value,category:category.value,
                until:until.value,kind:kind.value,family:family.value});
        };
        row.append(form); box.append(row);
    }
    if (!box.childElementCount) box.append(el("p","Žádné položky. Pro zařazení nákupu zobrazte i ostatní nákupy.","muted"));
    const known=new Set(Object.values(ledger.equipment).map(g=>g.family));
    const deals=$("accessoryDeals");
    deals.replaceChildren();
    for (const p of items) {
        const age=Date.now()-Date.parse(p.observed);
        if (p.hidden || !p.available || p.currency!=="CZK" || +p.discount<15 || age<0 || age>86400000) continue;
        const spec=identifyGear(p.name), family=ledger.systems?.[p.id] ?? spec.family;
        if (spec.kind!=="tool" && family!=="?" && known.has(family))
            deals.append(button(p.name+" · "+amountLabel(p.price)+" · "+families[family],()=>detail(p),"itemName"));
    }
    if (!deals.childElementCount) deals.append(el("p","Žádná odpovídající nabídka se slevou alespoň 15 %.","muted"));
}

function renderFinance(month,lines) {
    const box=$("monthReport"), rows=[];
    box.replaceChildren(el("h3","Útrata a úspory · "+month));
    const date=new Date(month+"-01T12:00:00Z");
    for(let i=0;i<6;i++) {
        const key=date.toISOString().slice(0,7);
        rows.unshift({key,...ledger.totals[key]});
        date.setUTCMonth(date.getUTCMonth()-1);
    }
    const max=Math.max(1,...rows.map(t=>Math.abs(cents(t.savings||0))));
    for (const t of rows) {
        const bar=el("progress");
        bar.max=max; bar.value=Math.abs(cents(t.savings||0));
        bar.classList.toggle("wait",+t.savings<0);
        box.append(el("div",t.key+" · "+amountLabel(t.spent||0)+" · "+
            (t.savings==null ? "bez srovnání" : "úspora "+amountLabel(t.savings))),bar);
    }
    for (const [key,label] of [["category","Kategorie"],["shop","Obchody"]]) {
        const groups=new Map();
        for(const e of lines) groups.set(e[key]||"Neuvedeno",(groups.get(e[key]||"Neuvedeno")||0)+cents(e.paid));
        box.append(el("h3",label));
        for(const [name,value] of groups) box.append(el("p",name+" · "+czk(value)));
    }
}
