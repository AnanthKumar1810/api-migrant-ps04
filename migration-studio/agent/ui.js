"use strict";
const byId = id=>document.getElementById(id);
const promptBox=byId("request"), approval=byId("approve"), statusLine=byId("status");
const plan=[
  ["Intent model","Select one supported sample."],
  ["OpenAPI comparison","Find the changed request contract."],
  ["HTTPX reader","Reproduce the mismatch at the call site."],
  ["Python candidate","Load the contract-linked patch."],
  ["Request checker","Check the candidate against both versions."]
];
const studioMode=typeof document.body!=="undefined" && document.body.dataset.studio==="yes";
byId("modelPanel").hidden=!studioMode;byId("own").hidden=!studioMode;
async function requestPlan(request){
  if(!studioMode)throw Error("Requires local Studio.");
  const status=await fetch("/api/status").then(r=>r.json());
  const res=await fetch("/api/intent",{method:"POST",headers:{"Content-Type":"application/json","X-CSRF-Token":status.csrf_token},body:JSON.stringify({request,consent:true})});
  const data=await res.json();
  if(!res.ok) throw Error(data.detail||"Model planning failed.");
  return data;
}
let pending=null, rows=[], busy=false;
function enableDownloads(){
  byId("patch").disabled=!approval.checked || !pending?.source;
  byId("client").disabled=!approval.checked || !pending?.source;
  byId("report").disabled=!approval.checked || !pending;
}
function reset(){
  byId("studio").hidden=true;byId("cityLink").hidden=true;
  byId("impact").textContent="";
  pending=null;
  approval.checked=false;
  enableDownloads();
  byId("actions").hidden=true;
  byId("diff").hidden=true;
  byId("diff").replaceChildren();
  byId("title").textContent="Patch review";
  statusLine.textContent="Run a request to inspect a proposed edit. No files are overwritten.";
  statusLine.className="";
  rows=plan.map(([name,why])=>{
    const li=document.createElement("li"), note=document.createElement("small");
    li.textContent=name; note.textContent=why; li.append(note); return li;
  });
  byId("plan").replaceChildren(...rows);
}
const examples=["Upgrade the customer client from user_id to customer_id.","Migrate the local customer payload alias.","Move order search from GET to POST.","Update customers with the missing region."];
const buttons=[...byId("examples").children];
buttons.forEach((button,i)=>button.onclick=()=>{byId("useModel").checked=false;promptBox.value=examples[i];reset();promptBox.focus();});
promptBox.oninput=()=>{byId("useModel").checked=false;reset();};
byId("useModel").onchange=reset;
approval.onchange=enableDownloads;
byId("cancel").onclick=()=>{reset();statusLine.textContent="Declined. No further export is enabled.";};
byId("task").onsubmit=async event=>{
  event.preventDefault();
  if(busy)return;
  reset();busy=true;
  const request=promptBox.value;
  const started=Date.now();
  const controls=[byId("useModel"),...buttons,promptBox,byId("start")];
  controls.forEach(el=>el.disabled=true);
  let step=0;
  try{
    statusLine.textContent="Checking the sample…";
    const provider=byId("useModel").checked?await requestPlan(request):null;
    const result=await run(request,async(i,detail)=>{
      rows[i].className="done";
      rows[i].lastChild.textContent=plan[i][1]+" ✓ "+detail;
      step=i+1;
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    },samples,provider);
    if(request!==promptBox.value)return;
    if (typeof location!=="undefined" && location.pathname==="/agent/index.html" && location.hostname==="127.0.0.1" && document.body.dataset.studio==="yes"){
      byId("studio").href="/?sample="+encodeURIComponent(result.sample);
      byId("studio").hidden=false;byId("cityLink").href=byId("studio").href+"&view=city";byId("cityLink").hidden=false;
    }
    result.elapsedMs=Date.now()-started;
    pending=result;
    byId("impact").textContent="client.py · call line "+result.lines.join(", ")+" · "+result.impact.edits+" edits · "+result.hash.slice(0,12);
    byId("patch").hidden=!result.source;
    byId("title").textContent=result.operation+" · "+(result.source?"Ready for review":"Review only");
    statusLine.textContent=result.checks+" Preview ready in "+result.elapsedMs+" ms (excludes review and export).";
    const view=byId("diff");
    for(const line of result.patch.split("\n")){
      const span=document.createElement("span");
      span.textContent=line;
      span.className=line.startsWith("+")?"plus":line.startsWith("-")?"minus":"";
      view.append(span);
    }
    view.hidden=false; byId("actions").hidden=false;
    byId("client").hidden=!result.source;
    enableDownloads();
  }catch(error){
    if(rows[step]) rows[step].className="error";
    statusLine.className="error";
    statusLine.textContent="Stopped. "+error.message+" Edit the request or choose another example.";
  }finally{byId("useModel").checked=false;busy=false;controls.forEach(el=>el.disabled=false);}
};
function save(client){
  if(!pending || !approval.checked || (client && !pending.source))return;
  const data=client==="diff"?pending.patch:client?pending.source:JSON.stringify(pending,null,2);
  const link=document.createElement("a");
  link.download=client==="diff"?"migration.patch":client?"client.py":"migration-evidence.json";
  link.href=URL.createObjectURL(new Blob([data],{type:"application/octet-stream"}));
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1500);
}
byId("patch").onclick=()=>save("diff");
byId("client").onclick=()=>save(true);
byId("report").onclick=()=>save(false);
reset();
