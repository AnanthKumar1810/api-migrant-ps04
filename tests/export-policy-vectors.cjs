const {sample,mutations}=require('./policy-fixtures.cjs');
const {assess}=require('../tools/contract-policy.cjs');
const rows=[];let s=sample();rows.push({name:'complete fabricated reference',...s,expected:'VERIFIED_PATCH'});
for(const[name,mutate,expected]of mutations){s=sample();mutate(s);rows.push({name,...s,expected});}
for(const row of rows)row.reference=assess(row.b,row.c,row.m);
console.log(JSON.stringify(rows));
