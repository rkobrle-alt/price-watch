const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
const source = fs.readFileSync(path.resolve(__dirname,"../../infrastructure/dashboard/shopping.js"),"utf8");
const advisor = fs.readFileSync(path.resolve(__dirname,"../../infrastructure/dashboard/advisor.js"),"utf8");
const {purchasePlan:plan,horizons,identifyGear,accessoryAdvice,savingsSummary} = vm.runInNewContext(
    source + "\n" + advisor + "\n({purchasePlan,horizons,identifyGear,accessoryAdvice,savingsSummary})");
const now = Date.parse("2026-12-17T10:00:00Z");
test("warn on incompatible battery systems, never infer from voltage alone",()=>{
    const warn=vm.runInNewContext(advisor+"\nplatformWarning");
    const state={equipment:{a:{kind:"battery",family:"12"}}};
    assert.match(warn({name:"Pila X20V Team"},state),/není kompatibilní/);
    assert.equal(warn({name:"Pila X12V Team"},state),"");
    assert.equal(warn({name:"Pila 20 V"},state),"");
});
const base = {currency:"CZK",price:"80.10",observed:new Date(now).toISOString(),
    available:true,score:75,shops:[],targetCurrency:"CZK"};
const store = {status:"ok",checked:base.observed};
const offer = {price:"65.01",shop:"Hometrio",difference:"15.09",available:true,uncertain:false};
function run(values,remaining=null,stores=store) {
    const list = {}, catalog = new Map();
    values.forEach((value,i)=>{
        list[i]={qty:value?.qty ?? 1};
        if (value) catalog.set(String(i),{...base,...value});
    });
    return plan(catalog,list,stores,remaining,now);
}
test("reserve full quantities for reached targets before higher scores",()=>{
    const p = run([{score:99},{target:"80.10",qty:2,score:null},{price:"1"}],16120);
    assert.equal(p.sum,16120);
    assert.equal(p.count,2);
    assert.equal(p.rows[0].id,"1");
    assert.equal(p.rows[1].decision,"Odložit");
    assert.equal(p.total,24130);
});
test("use comparable same-model price to meet target without rounding loss",()=>{
    const p = run([{shops:[offer],qty:3,target:"70"}],19503);
    assert.equal(p.sum,19503);
    assert.equal(p.saving,4527);
    assert.equal(p.rows[0].shop,"Hometrio");
});
test("ignore stale, cached, ambiguous and unavailable comparisons",()=>{
    for (const x of [{uncertain:true},{difference:null},{available:false},{price:"0"}])
        assert.equal(run([{shops:[{...offer,...x}]}]).sum,8010);
    for (const s of [{status:"cached"},{checked:"2026-12-17T03:59:59Z"}])
        assert.equal(run([{shops:[offer]}],null,{...store,...s}).sum,8010);
});
test("exclude stale, hidden, missing and foreign prices",()=>{
    const p = run([null,{hidden:true},{currency:"EUR"},{observed:"2026-12-17T08:59:59Z"},
        {price:null},{available:false},{observed:"2026-12-18T10:00:00Z"}]);
    assert.equal(p.missing,7);
    assert.equal(p.total,0);
    assert.equal(p.count,0);
});
test("respect target and score thresholds and zero budget",()=>{
    for (const x of [{target:"80"},{target:"90",targetCurrency:"EUR"},{score:74},{score:null}])
        assert.equal(run([x]).sum,0);
    assert.equal(run([{}],0).sum,0);
    assert.equal(run([{}],-10).sum,0);
    assert.equal(run([{}]).sum,8010);
    assert.equal(run([]).count,0);
});

function basket(values,rates,remaining=null) {
    const catalog = new Map(), list = {};
    for (const [i,[price,alt,target]] of values.entries()) {
        catalog.set(String(i),{...base,price,target,shops:alt ? [{...offer,price:alt}] : []});
        list[i]={qty:1};
    }
    return plan(catalog,list,store,remaining,now,rates);
}
const rates = {lidl:{fee:"50",free:"200"},hometrio:{fee:"40",free:"180"}};
test("delivery can outweigh a discount or reward a split",()=>{
    assert.equal(basket([[100,90],[100]],rates).sum,20000);
    const split = basket([[200,90],[200]],rates);
    assert.equal(split.sum,33000);
    assert.equal(split.route.shipping,4000);
    assert.equal(split.saving,7000);
    assert.equal(basket([[100,90]],rates,12999).count,0);
    assert.equal(basket([[190],[10]],rates,20000).count,2);
    assert.equal(basket([[100,90,95],[100]],rates).sum,28000);
    assert.equal(basket([[100,90],[100,91]],rates).sum,18100);
    assert.equal(basket(Array(17).fill([100,90]),rates).route.exact,false);
});
test("compare all routes with independent enumeration",()=>{
    for (let n=1;n<9;n++) {
        const values = Array.from({length:n},(_,i)=>[21+i*7,55-i*4]);
        let best=Infinity;
        for(let mask=0;mask<2**n;mask++) {
            let l=0,h=0;
            values.forEach(([a,b],i)=>{if(mask & (1<<i)) h+=b; else l+=a;});
            best=Math.min(best,l+h+(l && l<200 ? 50 : 0)+(h && h<180 ? 40 : 0));
        }
        assert.equal(basket(values,rates).sum,best*100);
    }
});
test("three horizons require real, sufficiently dense observations",()=>{
    const pts=Array.from({length:365},(_,i)=>[new Date(now-(364-i)*86400000).toISOString().slice(0,10),500-i]);
    for (const h of horizons(pts,136)) {
        assert.equal(h.probability,100);
        assert.ok(h.estimate<136);
        assert.ok(h.confidence);
    }
    assert.equal(horizons(pts.slice(-20),136)[0].estimate,undefined);
    assert.equal(horizons(pts.filter((_,i)=>i%2),136)[1].estimate,undefined);
});
test("match confirmed systems and account for owned accessories",()=>{
    const p={name:"X20V Team vrtačka bez akumulátoru a nabíječky",id:"tool"};
    const catalog=["Akumulátor PAP 20 B3","Nabíječka PLG 20 A1","Akumulátor PAPK 12"].map(
        (name,i)=>({...base,name,price:[200,150,50][i]}));
    assert.equal(identifyGear(catalog[2].name).family,"12");
    assert.equal(identifyGear("Aku pila 20 V").family,"?");
    assert.equal(identifyGear("X12V Team X20V Team").family,"?");
    assert.ok(accessoryAdvice(p,{},catalog,now,10000,1).includes("450"));
    const gear={a:{kind:"battery",family:"20",qty:1}};
    assert.ok(accessoryAdvice(p,gear,catalog,now,10000,1).includes("250"));
    assert.ok(accessoryAdvice(p,gear,catalog,now+3600001,10000,1).includes("chybí cena"));
});
test("only comparable receipts count toward realised savings",()=>{
    const entries=[{paid:"80",baseline:"100",day:"2026-01-03",name:"A"},
        {paid:"110",baseline:"100",day:"2026-02-01"},{paid:"7",baseline:null,day:"2026-01-03"}];
    const year=savingsSummary(entries,"2026");
    assert.equal(year.spent,19700);
    assert.equal(year.saved,1000);
    assert.equal(year.percent,5);
    assert.equal(year.best.name,"A");
    assert.equal(savingsSummary(entries,"2026-01").percent,20);
    assert.equal(savingsSummary(entries,"2025").percent,null);
});

test("isolate each source timestamp, stock, price and tariff",()=>{
    const r = {...offer,source:"risesnu",shop:"Říše snů",price:"42",status:"ok",checked:base.observed};
    const n = {...r,source:"nejlevnejsizbozi",shop:"Nejlevnější Zboží",price:"48"};
    const compare=(x,rates)=>plan(new Map([["a",{...base,shops:[offer,x,n]}]]),
        {a:{qty:2}},store,null,now,rates);
    assert.equal(compare(r).sum,8400);
    for (const change of [{available:false},{status:"cached"},{checked:"2026-12-17T01:00:00Z"},{uncertain:true}])
        assert.equal(compare({...r,...change}).sum,9600);
    assert.equal(compare(r,rates).sum,17002);
    const all={...rates,risesnu:{fee:"20"},nejlevnejsizbozi:{fee:"0"}};
    assert.equal(compare(r,all).rows[0].shop,n.shop);
    assert.equal(compare(r,all).sum,9600);
});

test("four-store split respects free shipping and exact targets",()=>{
    const rows=new Map(),list={};
    for (const [key,shop] of Object.entries({risesnu:"Říše snů",nejlevnejsizbozi:"Nejlevnější Zboží",hometrio:"Hometrio"})) {
        list[key]={qty:1};
        rows.set(key,{...base,target:"55",shops:[{...offer,source:key,shop,price:"50"}]});
    }
    list.local={qty:1};
    rows.set("local",base);
    const four={...rates,risesnu:{fee:"10"},nejlevnejsizbozi:{fee:"60",free:"50"}};
    const result=plan(rows,list,store,null,now,four);
    assert.equal(result.sum,33010);
    assert.equal(result.route.shipping,10000);
    assert.equal(new Set(result.rows.map(row=>row.shop)).size,4);
});
