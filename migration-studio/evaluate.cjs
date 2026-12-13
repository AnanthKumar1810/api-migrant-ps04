// Offline routing and patch checks. No Python or model provider needed.
const fs = require("node:fs");
const source = ["samples.js", "catalog.js", "agent.js"].map(
  file => fs.readFileSync(__dirname + "/agent/" + file, "utf8")
).join("\n");
const {run, samples, catalog} = Function(source+"\nreturn {run,samples,catalog}")();
const cases = [
  ["Please repair the registration request field user_id to customer_id", "customer"],
  ["Update our stored dictionary for the customer request", "alias"],
  ["Convert GET /v1/orders to POST /v2/orders/search", "orders"],
  ["Move GET /v2/orders to POST /v1/orders", null],
  ["Move order search POST /v1/orders to GET /v2/orders", null],
  ["Please migrate customer region and order search", null]
];
async function evaluate(){
  const expected=Object.values(JSON.parse(fs.readFileSync(__dirname+"/agent/expected.json","utf8")));
  let fixes=0, refusals=0, wrongEdits=0, missed=0;
  for(const [prompt,want] of cases){
    let result;
    try { result=await run(prompt,()=>{}); }
    catch(error){
      if(!want && /^Choose one sample/.test(error.message)) refusals++;
      else { missed++; console.error(prompt,error.message); }
      continue;
    }
    if(want && result.sample===want && result.source===expected[["customer","alias","orders"].indexOf(want)]) fixes++;
    else { wrongEdits++; console.error("Wrong edit",prompt); }
  }
  console.log({fixes,refusals,wrongEdits,missed});
  if(fixes!==3 || refusals!==3 || wrongEdits || missed) throw Error("Evaluation failed");
  const diff=catalog.customer.diff;
  try{
    catalog.customer.diff+="unexpected line";
    await run("Upgrade customer",()=>{});
    throw Error("Accepted unrelated diff");
  }catch(error){
    if(!error.message.includes("sample scope")) throw error;
  }finally{ catalog.customer.diff=diff; }
}
evaluate().catch(error=>{console.error(error);process.exitCode=1});
