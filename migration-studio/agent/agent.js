"use strict";
// Small supervised multinomial Naive Bayes router. It has no authority to edit files.
const training = {
  customer: "customer customers customer createCustomer signup registration user_id customer_id register clients ग्राहक ग्राहक",
  alias: "alias alias local payload variable indirect stored dictionary separate intermediate payload उपनाम",
  orders: "order orders orders search searchOrders query params transport get post v1 v2 ऑर्डर ऑर्डर",
  region: "region region required missing mandatory business unknown country geography क्षेत्र क्षेत्र"
};
const words = s => s.toLowerCase().match(/[\p{L}\p{M}\p{N}_]+/gu) || [];
function classify(request) {
  if (!request.trim() || request.length > 350) throw Error("Use a short request of 1–350 characters.");
  if (/\b(delete|send|publish|push|deploy|pay|book|email|remove|drop|don't|never|not|without)\b/i.test(request))
    throw Error("External actions and exclusions are unsupported. Ask for one local migration or review.");
  const q=request.toLowerCase();
  const tokens=words(q);
  const has=pattern=>pattern.test(q);
  if (has(/\b(no|cancel|stop|leave unchanged|undo|revert|rollback|reverse)\b/) ||
      has(/customer_id\s*(?:back\s+)?(?:into|to|->|→|as)\s*user_id|post\s*(?:back\s+)?(?:to|->|→)\s*get/))
    throw Error("Unsupported direction or cancellation. No edit prepared.");
  if (has(/\b(payments?|invoices?|products?|refunds?|billing|weather|shipping|accounts?)\b/) ||
      tokens.some(w=>w.includes("_") && !["customer_id","user_id"].includes(w)) ||
      has(/\b(?:user_id|customer_id)\s+(?:to|into|as)\s+(?!customer_id\b|user_id\b)\w+/))
    throw Error("Choose one sample. This target is unsupported.");
  if (has(/\bv2\s*(?:back\s+)?(?:to|->|→)\s*v1\b/) ||
      has(/\b(?:user_id|customer_id)\s*(?:->|→)\s*(?!customer_id\b|user_id\b)\w+/))
    throw Error("Unsupported direction or cancellation. No edit prepared.");
  // In this small catalog an unknown noun may name a different resource.
  // Ask for clarification instead of silently discarding it.
  const supportedWords = new Set(words(Object.values(training).join(" ")+" "+
    "add a an the this that my our me my please can could would you help i want need to of for into in only and as with via on from use using by at new old client api python httpx sample example service endpoint request requests field key json parameter parameters body value version api change changes edit edits migrate migration upgrade update move convert rename fix repair apply build generate prepare make patch switch local create get post review audit inspect explain compare check analyze analyse analysis show report preview read describe tell about give how what is are did does do will be should happen affected impact diff show list summary बदलें"));
  if (tokens.some(t=>!supportedWords.has(t))) throw Error("Choose one sample. Unrecognized terms need clarification.");
  const orders=has(/\b(orders?|searchorders)\b|ऑर्डर/);
  const paths=request.trim().match(/\/[^\s,;]+/g)?.map(s=>s.replace(/[.?!]$/,""))||[];
  if(orders && /\bpost\b.*\bget\b|\bv2\b.*\bv1\b/.test(q))
    throw Error("Choose one sample. Reverse order migration is unsupported.");
  const verbs=q.match(/\b(?:get|post|put|patch|delete)\b(?=\s+\/)/g)||[];
  if(paths.length && (orders
      ? paths.join(" ")!=="/v1/orders /v2/orders/search" ||
        (verbs.length && !/\bget\s+\/v1\/orders\s+(?:to|->|→)\s+post\s+\/v2\/orders\/search[.?!]?$/.test(q))
      : paths.length!==1 || paths[0]!=="/customers" || verbs.some(v=>v!=="post")))
    throw Error("Choose one sample. The method or destination differs from the supported migration.");
  const customers=has(/\b(customers?|createcustomer|registration|signup|customer_id)\b|ग्राहक/);
  const alias=has(/\b(alias|indirect|intermediate|variable|dictionary|stored|local payload)\b|उपनाम/);
  const region=has(/\bregion\b|क्षेत्र/);
  if ((orders && (customers || alias || region)) || (region && alias) ||
      (!orders && !customers && !alias && !region && !has(/\buser_id\b/)) ||
      (!orders && has(/\b(get|query|params|transport)\b/)) ||
      (orders && has(/\b(?:rename|user_id\s+to|post\s+to\s+get)\b/)))
    throw Error("Choose one sample. Specify customer, alias, orders or region.");
  const vocabulary = new Set(words(Object.values(training).join(" ")));
  const observed = [...new Set(tokens.filter(w => vocabulary.has(w) && (!orders || w!=="user_id") && (orders || !["post","v1","v2","search"].includes(w)) && (alias || w!=="payload")))];
  const ranked = Object.entries(training).map(([id, corpus]) => {
    const tokens = words(corpus);
    const hits = observed.filter(w => tokens.includes(w));
    const score = observed.reduce((sum,w) =>
      sum + (["alias","payload","region","missing","required","variable","indirect","dictionary","stored","intermediate"].includes(w) ? 4 : 1) * Math.log((1 + tokens.filter(t => t === w).length)/(tokens.length + vocabulary.size)), 0);
    return {id, hits, score};
  }).sort((a,b) => b.score-a.score);
  const [best, second] = ranked;
  const matches = ranked.filter(r=>r.hits.length).map(r=>r.id);
  const specific = matches.filter(id=>id!=="customer");
  if (!best.hits.length || specific.length>1 || (matches.length>1 && specific.includes("orders")) ||
      best.score-second.score < .4 || (matches.length>1 && best.id==="customer"))
    throw Error("Choose one sample. Specify customer, payload alias, orders or missing region.");
  return {...best, review: /\b(review|audit|inspect|explain|compare|check|analy[sz]e|analysis|show|report|preview|read.only|describe|tell|how|what|impact|summary|list|diff)\b/i.test(request)};
}

function operation(spec) {
  const paths = Object.entries(spec.paths);
  if (paths.length !== 1 || Object.keys(paths[0][1]).length !== 1) throw Error("Expected one operation.");
  const [[path, methods]] = paths;
  const [[method, op]] = Object.entries(methods);
  const schema = op.requestBody?.content?.["application/json"]?.schema;
  const fields = schema ? schema.required : op.parameters.filter(p=>p.required && p.in==="query").map(p=>p.name);
  return {method, path, key: schema ? "json" : "params", fields, id:op.operationId};
}
function describe(op) {
  return op.method.toUpperCase()+" "+op.path+" · "+op.key+" · "+op.fields.join(", ");
}
// Independent readback of the narrow HTTPX forms in the bundled samples.
function inspect(source, op) {
  const calls=[...source.matchAll(/httpx\.(\w+)\(\s*f?"(?:https:\/\/api\.example\.test|\{API_BASE_URL\})([^"]+)",\s*(\w+)=(payload|\{[^}]+\}),?\s*\)/g)];
  if(calls.length!==1) return false;
  const [,method,path,key,body]=calls[0];
  const payload=body==="payload" ? source.match(/^\s*payload = (\{[^}]+\})$/m)?.[1] : body;
  const field=payload?.match(/^\{"(\w+)": user_id\}$/)?.[1];
  return method===op.method && path===op.path && key===op.key && op.fields.length===1 && field===op.fields[0];
}
function singleChange(before,after){
  const a=before.trimEnd().split("\n"), b=after.trimEnd().split("\n");
  const i=a.findIndex((line,k)=>line!==b[k]);
  if(i<0 || a.length!==b.length || a.some((line,k)=>k!==i && line!==b[k])) throw Error("Expected one changed line.");
  const start=Math.max(0,i-3), end=Math.min(i+4,a.length), range=(start+1)+","+(end-start);
  return "--- a/client.py\n+++ b/client.py\n@@ -"+range+" +"+range+" @@\n"+
    a.slice(start,end).map((line,k)=>k+start===i?"-"+line+"\n+"+b[i]:" "+line).join("\n")+"\n";
}
async function run(request,progress,fixtures=samples,provider=null){
  const route=classify(request);
  if(provider && provider.sample!==route.id) throw Error("Model and local route disagree. Choose one example.");
  const review=route.review || provider?.mode==="review";
  await progress(0,route.id+" · "+(provider?"AI and local selection agree":"local Naive Bayes · matched "+route.hits.join(", ")));
  const sample=fixtures[route.id];
  if(!sample || JSON.stringify(sample)!==JSON.stringify(samples[route.id]))throw Error("Unexpected baseline.");
  const old=operation(sample.old_spec), next=operation(sample.new_spec);
  await progress(1,describe(old)+" → "+describe(next));
  const original=sample.files[0].content;
  if(!inspect(original,old)||inspect(original,next))throw Error("Unexpected baseline.");
  await progress(2,"Original matches only the old request.");
  const c=catalog[route.id];
  if(!c||c.blocked)throw Error("Missing a value for region. No safe edit exists until the caller supplies a region.");
  const expected = route.id==="orders"
    ? original.replace("httpx.get(", "httpx.post(").replace("/v1/orders", "/v2/orders/search").replace("params=", "json=")
    : original.replace('"user_id": user_id', '"customer_id": user_id');
  if (expected!==c.source || c.diff!==singleChange(original,expected))
    throw Error("Patch does not match the sample scope.");
  await progress(3,"Candidate "+c.hash.slice(0,12)+" · "+c.impact.edits+" edit(s)");
  if(!inspect(c.source,next)||inspect(c.source,old))throw Error("Candidate request check failed.");
  await progress(4,"Static checks passed. Runtime tests are separate.");
  return {router:{model:"Naive Bayes",matched:route.hits,mode:review?"review":"migrate"},sample:route.id,operation:old.id,from:describe(old),to:describe(next),provider,
    checks:"Original matches the old contract. Candidate matches the new request shape. Static checks only.",
    patch:c.diff,source:review?null:c.source,hash:c.hash,impact:c.impact,lines:c.lines,finding:c.finding};
}