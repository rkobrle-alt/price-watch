"use strict";

function receiptKey(value) {
    return value.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase()
        .replace(/\b(parkside|performance)\b|®/g," ").replace(/[^a-z0-9]+/g," ").trim();
}

function receiptMatch(name, catalog) {
    const key = receiptKey(name);
    if (!key) return "";
    const exact = catalog.filter(p=>receiptKey(p.name)===key);
    if (exact.length) return exact.length === 1 ? exact[0].id : "";
    const model = key.match(/\bp[a-z]{2,}\s+\d{1,5}(?:\s*li)?\s+[a-z]\d{1,2}\b/g);
    if (model?.length !== 1) return "";
    const candidates = catalog.filter(p=>(" "+receiptKey(p.name)+" ").includes(" "+model[0]+" "));
    return candidates.length === 1 ? candidates[0].id : "";
}

function parseSlip(text) {
    const lines = text.split(/\r?\n/).map(x=>x.replace(/\s+/g," ").trim()).filter(Boolean);
    const match = text.match(/\b(\d{1,2})[./-]\s*(\d{1,2})[./-]\s*(\d{2}|\d{4})\b/);
    const day = match ? [match[3].padStart(4,"20"),match[2].padStart(2,"0"),match[1].padStart(2,"0")].join("-")
        : text.match(/\b\d{4}-\d\d-\d\d\b/)?.[0] ?? "";
    const shop = ["Lidl","Hometrio","Říše snů","Nejlevnější Zboží","Kaufland","Albert","Tesco","Billa","Penny"]
        .find(s=>lines.slice(0,8).some(l=>receiptKey(l).includes(receiptKey(s)))) || "";
    const rows = [];
    let total="", pending="", skipped=false, discount=0;
    for (const line of lines) {
        const key = receiptKey(line);
        const price = line.match(/(?<![\p{L}\d,.])(-?\d{1,3}(?: \d{3})+|-?\d+)[,.](\d{2})\s*(?:Kč|Kc|CZK)?\s*[A-F]?\s*$/iu);
        if (/^(?:celkem|soucet|k uhrade|total|celkova castka|celkova cena|castka k uhrade|celkem k placeni)\b/.test(key)) {
            if (price) total = price[1].replaceAll(" ","")+"."+price[2];
            break;
        }
        if (/^(?:dph|zaklad|sazba|vraceno|placeno|hotovost|karta|zaplaceno|platebni|mezisoucet|zaokrouhleni|datum|dic|ico|uctenka|pokladna|prodejna|telefon|www)\b/.test(key)) {
            pending="";
            continue;
        }
        if (!price) {
            pending = /[a-z]/.test(key) && !/\d[.:/]\d/.test(line) ? line : "";
            continue;
        }
        const paid = price[1].replaceAll(" ","")+"."+price[2];
        let name = line.slice(0,price.index).trim();
        if (/^(sleva|kupon|bonus|voucher|lidl plus)\b/.test(key)) {
            const amount=Math.abs(Math.round(+paid*100));
            const basket=/^(kupon|voucher)|\b(nakup|celkem|kosik)/.test(key);
            const targets=basket ? rows : rows.slice(-1);
            let left=amount, base=targets.reduce((s,r)=>s+Math.round(+r.paid*100),0);
            if (base>=left && left>0) {
                for (const r of targets) {
                    if (!left) break;
                    const value=Math.round(+r.paid*100);
                    const part=Math.round(left*value/base);
                    r.paid=((value-part)/100).toFixed(2);
                    left-=part;
                    base-=value;
                }
                discount+=amount;
            } else skipped=true;
            pending="";
            continue;
        }
        if (+paid < 0 || name.endsWith("-")) {
            skipped=true;
            pending="";
            continue;
        }
        const weight=name.match(/\b(\d{1,4}(?:[.,]\d{1,3})?)\s*kg\s*[x×*@]\s*\d+[.,]\d\d(?:\s*(?:Kč|Kc))?(?:\s*\/\s*kg)?/i);
        if (weight) name=name.replace(weight[0]," ").trim();
        const count = name.match(/\b(\d{1,3})\s*(?:ks\s*)?[x×*]\s*(?:\d+[,.]\d\d(?:\s*Kč|\s*Kc)?)?(?=\s|$)/i);
        if (count) name = name.replace(count[0]," ").trim();
        name = (name || pending).replace(/^\d{5,}\s+/,"").trim();
        pending="";
        if (!/[a-z]/.test(receiptKey(name))) { skipped=true; continue; }
        rows.push({name,qty:count ? +count[1] : 1,paid,weight:weight?.[1].replace(",",".")});
    }
    return {day,shop,rows,total,skipped,discount};
}

function learnedLine(history, shop, name) {
    const norm=s=>s.trim().replace(/\s+/g," ").toLowerCase();
    return history.findLast(e=>e.original && norm(e.retailer)===norm(shop) && norm(e.original)===norm(name));
}

// Browser controls are initialized after the dashboard scripts.
function slipCatalog() {
    return items.filter(p=>!p.hidden && p.currency==="CZK");
}

function updateSum() {
    const lines = [...$("scanLines").children];
    const total = cash($("scanTotal").value);
    const amounts = lines.map(x=>cash(x.querySelector(".linePaid").value));
    const sum = amounts.reduce((s,n)=>s+(validCash(n) ? cents(n) : 0),0);
    const gap = validCash(total) ? cents(total)-sum : null;
    $("scanSum").textContent = "Součet položek · "+czk(sum)+" · "+
        (gap == null ? "Doplňte částku z účtenky." : gap===0 ? "Součet souhlasí." :
            "Rozdíl "+czk(gap)+". Zkontrolujte slevy a chybějící položky.");
    $("saveReceipt").disabled = !lines.length || gap!==0 || !sum || amounts.some(n=>!validCash(n));
    $("addLine").disabled = lines.length>=60;
}

function addReceiptLine({name="",paid="",qty=1,weight=""}={}) {
    const row = el("fieldset");
    row.dataset.original=name;
    const learned=learnedLine(ledger.entries,$("scanShop").value,name);
    const fields = el("div","","scanFields");
    const label = (parent,text,control)=>{
        const field = el("label",text);
        field.append(control);
        parent.append(field);
    };
    const title = el("input","","lineName");
    title.value = learned?.corrected ?? name;
    title.maxLength=160;
    title.required=true;
    label(row,"Položka z účtenky",title);
    const catalog = slipCatalog();
    const search = el("input");
    search.type = "search";
    search.placeholder = "Název nebo model";
    const match = el("select","","lineMatch");
    const populate = id=>{
        const words = receiptKey(search.value).split(" ").filter(Boolean);
        const found = catalog.filter(p=>p.id===id || (words.length &&
            words.every(w=>receiptKey(p.name).includes(w))));
        match.replaceChildren(new Option("Bez přiřazení",""));
        for (const p of found.slice(0,40)) match.add(new Option(p.name+" · "+money(p.price),p.id));
        match.value=id;
    };
    search.oninput=()=>populate("");
    title.onchange=()=>{search.value="";populate(receiptMatch(title.value,catalog));};
    populate(learned ? learned.id : receiptMatch(name,catalog));
    if (learned) row.append(el("small","Podle poslední účtenky · "+name,"muted"));
    label(fields,"Hledat v katalogu",search);
    label(fields,"Přiřazený výrobek",match);
    row.append(fields);
    const values=el("div","","scanFields");
    const count=el("input","","lineQty");
    count.type="number"; count.required=true; count.min=1; count.max=999; count.value=qty;
    const cost=el("input","","linePaid");
    cost.inputMode="decimal"; cost.required=true; cost.value=paid.replace(".",",");
    label(values,"Počet kusů",count);
    const kg=el("input","","lineWeight");
    kg.inputMode="decimal"; kg.value=weight.replace(".",",");
    kg.oninput=()=>{ count.disabled=!!kg.value; if (kg.value) count.value=1; };
    kg.oninput();
    label(values,"Hmotnost v kg (volitelná)",kg);
    label(values,"Částka za řádek v Kč",cost);
    const remove=button("Odebrat položku",()=>{row.remove();updateSum();});
    remove.type="button";
    row.append(values,remove);
    $("scanLines").append(row);
    updateSum();
}

function reviewReceipt() {
    const result = parseSlip($("scanText").value);
    $("scanDate").max=ledger.today;
    $("scanDate").value=result.day;
    $("scanShop").value=result.shop;
    $("scanTotal").value=result.total.replace(".",",");
    $("scanLines").replaceChildren();
    $("receiptForm").hidden=false;
    for (const line of result.rows.slice(0,60)) addReceiptLine(line);
    if (!result.rows.length) addReceiptLine();
    $("scanStatus").textContent = result.rows.length>60 ? "Limit je 60 položek. Zkontrolujte výběr." :
        result.skipped ? "Některé řádky včetně případných slev vyžadují ruční kontrolu." :
        result.rows.length ? "Zkontrolujte údaje před uložením." : "Položky se nepodařilo rozpoznat. Doplňte je ručně.";
    if (result.discount) $("scanStatus").textContent+=" Odečteny slevy "+czk(result.discount)+". Ověřte rozdělení.";
    updateSum();
}

let scanRun=0, mailDraft="";

function openDraft(text,key="") {
    if ($("scanText").value && !confirm("Nahradit rozpracovanou účtenku?")) return;
    clearReceipt();
    mailDraft=key;
    $("scanner").open=true;
    $("scanText").value=text;
    reviewReceipt();
    $("scanner").scrollIntoView({block:"start"});
}

function renderMail() {
    const inbox=Object.entries(ledger.inbox ?? {});
    $("mailCount").textContent=inbox.length;
    $("mailState").textContent=({
        off:"Schránka není připojená. Uložený e-mail můžete otevřít i bez připojení.",
        ok:"Kontrola schránky proběhla. Připravené doklady čekají na potvrzení.",
        error:"Schránku nelze zkontrolovat. Ověřte připojení a nastavení složky.",
        full:"Nejdřív zpracujte čekající doklady. Další načteme při příští kontrole.",
        skipped:"Některé zprávy neobsahovaly čitelný doklad. Zkontrolujte složku."
    })[ledger.mailStatus] ?? "Čeká se na kontrolu.";
    const box=$("mailDrafts");
    box.replaceChildren();
    for (const [key,text] of inbox) {
        const slip=parseSlip(text);
        const row=el("div","","line");
        row.append(el("strong",[slip.shop||"Účtenka",slip.day,slip.total && amountLabel(slip.total)].filter(Boolean).join(" · ")),
            button("Zkontrolovat",()=>openDraft(text,key)),
            button("Přeskočit",()=>{
                if (!busy && confirm("Odstranit návrh z Price Watch? Zpráva v poště zůstane.")) {
                    if (mailDraft===key) clearReceipt();
                    changeShop("dismissMail",key);
                }
            }));
        box.append(row);
    }
}

async function openEmail() {
    const input=$("eml"), file=input.files[0], status=$("emlStatus");
    if (!file) return;
    input.disabled=true;
    $("emlParts").replaceChildren();
    status.textContent="Čtu zprávu…";
    try {
        if (file.size>5242880) throw Error();
        const response=await fetch("mail",{method:"POST",body:file,headers:{
            "Content-Type":"application/octet-stream","X-Price-Watch":"1"}});
        if (!response.ok) throw Error();
        const {texts}=await response.json();
        if (!texts.length) throw Error();
        status.textContent="Nalezené doklady · "+texts.length;
        if (texts.length===1) openDraft(texts[0]);
        else texts.forEach((text,i)=>$("emlParts").append(button("Doklad "+(i+1),()=>openDraft(text))));
    } catch {
        status.textContent="Doklad nelze načíst. Vyberte EML s textem, HTML nebo textovým PDF.";
    } finally {
        input.value="";
        input.disabled=false;
    }
}

function clearReceipt() {
    mailDraft="";
    scanRun++;
    $("receiptForm").reset();
    $("receiptForm").hidden=true;
    $("scanLines").replaceChildren();
    $("scanText").value="";
    $("scanStatus").textContent="";
    $("receiptPreview").hidden=true;
    $("receiptPreview").width=0;
    $("parseReceipt").disabled=false;
    $("scanText").readOnly=false;
}

async function scanPhoto(input) {
    const file = input.files[0];
    if (!file) return;
    input.value="";
    clearReceipt();
    const generation=scanRun;
    $("scanStatus").textContent="Čtu účtenku v Home Assistantu…";
    $("parseReceipt").disabled=true;
    $("scanText").readOnly=true;
    try {
        if (file.size>20000000) throw Error();
        let body;
        if (file.type==="application/pdf" || /\.pdf$/i.test(file.name)) {
            if (file.size>3600004) throw Error();
            body=await file.arrayBuffer();
        } else {
            const img=await createImageBitmap(file);
            if (generation!==scanRun) { img.close();return; }
            const canvas=$("receiptPreview");
            const scale=Math.min(2,1800/img.width,4200/img.height,Math.sqrt(3500000/(img.width*img.height)));
            const w=canvas.width=Math.floor(img.width*scale), h=canvas.height=Math.floor(img.height*scale);
            const ctx=canvas.getContext("2d",{alpha:false});
            ctx.fillStyle="white";ctx.fillRect(0,0,w,h);
            ctx.drawImage(img,0,0,w,h);
            img.close();
            canvas.hidden=false;
            const pixels=ctx.getImageData(0,0,w,h).data;
            body=new Uint8Array(4+w*h);
            const size=new DataView(body.buffer);
            size.setUint16(0,w); size.setUint16(2,h);
            for (let i=0;i<w*h;i++) body[4+i]=(77*pixels[4*i]+150*pixels[4*i+1]+29*pixels[4*i+2])>>8;
        }
        const response=await fetch("scan",{method:"POST",body,headers:{
            "Content-Type":"application/octet-stream","X-Price-Watch":"1"}});
        if (!response.ok) throw Error();
        const result=await response.json();
        if (generation!==scanRun) return;
        $("scanText").value=result.text;
        reviewReceipt();
    } catch {
        if (generation===scanRun) $("scanStatus").textContent="Soubor nelze přečíst. Zkuste obrázek do 20 MB, textové PDF do 3,6 MB nebo vložte text.";
    } finally {
        if (generation===scanRun) {
            $("parseReceipt").disabled=false;
            $("scanText").readOnly=false;
        }
    }
}

function setupReceipts() {
    $("eml").onchange=openEmail;
    $("takePhoto").onclick=()=>$("camera").click();
    $("openPhoto").onclick=()=>$("fileReceipt").click();
    $("camera").onchange=$("fileReceipt").onchange=e=>scanPhoto(e.target);
    $("parseReceipt").onclick=reviewReceipt;
    $("scanShop").onchange=()=>{
        for (const row of $("scanLines").children) {
            const name=row.dataset.original;
            if (!name || row.dataset.edited) continue;
            const learned=learnedLine(ledger.entries,$("scanShop").value,name);
            const title=row.querySelector(".lineName");
            title.value=learned?.corrected ?? name;
            title.onchange();
            row.querySelector("small")?.remove();
            if (learned) {
                const match=row.querySelector(".lineMatch");
                const product=slipCatalog().find(p=>p.id===learned.id);
                if (product && match.value!==product.id) match.add(new Option(product.name,product.id));
                match.value=product?.id ?? "";
                row.append(el("small","Podle poslední účtenky · "+name,"muted"));
            }
        }
    };
    $("scanLines").oninput=e=>{
        if (e.target.matches(".lineName,.lineMatch")) e.target.closest("fieldset").dataset.edited="yes";
    };
    $("clearReceipt").onclick=clearReceipt;
    $("addLine").onclick=()=>addReceiptLine();
    $("receiptForm").oninput=updateSum;
    $("receiptForm").onsubmit=e=>{
        e.preventDefault();
        updateSum();
        if (busy || $("saveReceipt").disabled) return;
        const rows=[...$("scanLines").children].map(row=>({
            original:row.dataset.original,weight:cash(row.querySelector(".lineWeight").value),
            name:row.querySelector(".lineName").value.trim(), id:row.querySelector(".lineMatch").value,
            paid:cash(row.querySelector(".linePaid").value),qty:+row.querySelector(".lineQty").value,
        }));
        changeShop("receipt","scan",{rows,draft:mailDraft,day:$("scanDate").value,shop:$("scanShop").value.trim(),
            number:$("scanNumber").value.trim(),total:cash($("scanTotal").value)});
    };
}
if (typeof document !== "undefined") setupReceipts();
