const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
const js = fs.readFileSync(path.resolve(__dirname,"../../infrastructure/dashboard/receipt.js"),"utf8");
const {parseSlip,receiptMatch} = vm.runInNewContext(js+"\n({parseSlip,receiptMatch})");

test("Czech item totals, VAT, quantity, dates and payment lines",()=>{
    const r=parseSlip("LIDL ČR\n17. 12. 26\nVrtačka PABS 20-Li B1 999,00 A\nVrut 2 ks x 5,00 10,00\nCelkem 1 009,00 Kč\nHotovost 2000,00");
    assert.equal(r.shop,"Lidl");
    assert.equal(r.day,"2026-12-17");
    assert.equal(r.total,"1009.00");
    assert.equal(r.rows.length,2);
    assert.equal(r.rows[0].name,"Vrtačka PABS 20-Li B1");
    assert.equal(r.rows[1].qty,2);
    assert.equal(r.rows[1].paid,"10.00");
});
test("manual corrections for discounts and incomplete readings",()=>{
    const r=parseSlip("2026-12-17\nBaterie\n2 x 40.00 80,00 B\nSleva -10,00\nDPH 13,00\nK úhradě 70,00");
    assert.equal(r.rows.length,1);
    assert.equal(r.rows[0].qty,2);
    assert.equal(r.skipped,false);
    assert.equal(r.rows[0].paid,"70.00");
    assert.equal(r.total,"70.00");
    assert.equal(parseSlip("nečitelné").total,"");
});
test("weight and cart coupon use exact line cents",()=>{
    const r=parseSlip("Jablka\n0,500 kg x 20,00 Kč/kg 10,00\nVrut 20,00\nKupón -1,00\nCelkem 29,00");
    assert.equal(r.rows[0].weight,"0.500");
    assert.equal(r.rows[0].paid,"9.67");
    assert.equal(r.rows[1].paid,"19.33");
    assert.equal(parseSlip("Sleva -8,00").skipped,true);
});
test("remember corrections only for same shop",()=>{
    const learn=vm.runInNewContext(js+"\nlearnedLine");
    const rows=[{original:"AKU",retailer:"Lidl",corrected:"Pila"}];
    assert.equal(learn(rows,"lidl","AKU").corrected,"Pila");
    assert.equal(learn(rows,"Penny","AKU"),undefined);
});
test("match only unambiguous product names and revisions",()=>{
    const cat=[{id:"a",name:"Aku vrtačka PABS 20-Li B1"},{id:"b",name:"PABS 20 Li B10"}];
    assert.equal(receiptMatch("PARKSIDE PABS 20 Li B1",cat),"a");
    assert.equal(receiptMatch("Aku vrtačka",cat),"");
    assert.equal(receiptMatch("PABS 20 Li B1",cat.concat(cat)),"");
    assert.equal(receiptMatch("PABS 20 Li B1 / PABS 20 Li B10",cat),"");
});
