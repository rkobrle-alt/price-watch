const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
const source = fs.readFileSync(path.resolve(__dirname,"../../infrastructure/dashboard/shopping.js"),"utf8");
const plan = vm.runInNewContext(source + "\npurchasePlan");
const now = Date.parse("2026-12-17T10:00:00Z");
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
