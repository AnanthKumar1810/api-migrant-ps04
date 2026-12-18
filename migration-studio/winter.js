// Gate 2. Generated evidence is restricted to first-party examples.
(() => {
  const {invoice, shipping, proposal, limit} = __WINTER_DATA__;
  const setup = document.getElementById('setup');
  const anchor = setup || document.getElementById('view');
  const state = setup || document.querySelector('#steps [data-step="inputs"]');
  if (!anchor || !state) return;
  // Code city still opens the Django snapshot in its existing dialog.
  if (setup) document.getElementById('map')?.style.setProperty('display','none','important');
  const host = document.createElement('div');
  host.id = 'migration-replay';
  anchor.before(host);
  const root = host.attachShadow({mode:'open'});
  const sync = () => {
    host.hidden = setup ? setup.hidden : !state.hasAttribute('aria-current');
    if (host.hidden) reset();
  };
  root.innerHTML = `
  <style>
    :host{display:block;margin:16px 0 24px;min-width:0;font:14px/1.5 "Segoe UI",sans-serif;color:#193147}
    :host([hidden]),[hidden]{display:none!important}
    *{box-sizing:border-box}
    section{border:1px solid #cbd9e4;border-radius:15px;background:white;overflow:hidden}
    header,nav,.actions{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
    header{padding:12px 18px;background:#122e43;color:white}
    strong{font-weight:650} button,input{font:inherit;border:1px solid #b6c9d7;border-radius:7px;padding:7px 11px;background:white;color:inherit}
    button{cursor:pointer;font-weight:600}button:hover{border-color:#088778}
    nav button{background:transparent;border-color:transparent;color:#d3e4f2;font-size:13px}
    nav [aria-pressed=true]{background:#e2f8f3;color:#064f48}
    :focus-visible{outline:3px solid #269be8;outline-offset:2px}
    article{padding:18px} h2{margin:0;font-size:21px;line-height:1.25;letter-spacing:-.4px}
    p{margin:5px 0;color:#475e72}small{font-size:12px}
    .grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:14px 0}
    .tile{padding:13px;background:#f0f5fa;border-radius:10px;overflow-wrap:anywhere;min-width:0}
    .tile b{display:block;font-size:clamp(18px,2vw,25px);font-variant-numeric:tabular-nums}
    .bad{background:#fff0eb;color:#972e17}.good{background:#e3f7f0;color:#04604f}
    .tile span{display:block;font-weight:650;margin:5px 0}
    label{display:flex;align-items:center;gap:7px;flex-wrap:wrap}input{width:132px}
    #confirm{background:#07695f;color:white;border-color:#07695f}
    button:disabled{opacity:.5;cursor:default}
    details{margin-top:12px;border-top:1px solid #deE6ec;padding-top:10px}
    summary{font-weight:600;cursor:pointer}pre{background:#10283b;color:#e3f4fe;padding:12px;border-radius:7px;overflow:auto;max-height:260px;font:12px/1.6 monospace;white-space:pre-wrap;overflow-wrap:anywhere}
    .domains{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:14px}
    .domains button{border-radius:24px;font-size:13px}
    .domains [aria-pressed=true]{background:#12354c;color:white}
    #cards button{text-align:left;cursor:pointer;border:2px solid transparent}
    #cards button[aria-pressed=true]{border-color:currentColor}
    #cards small{display:block;font-weight:400}
    figure{background:#f6f9fc;border-radius:12px;margin:0;padding:12px}
    figcaption{font-weight:650;overflow-wrap:anywhere}
    svg{display:block;width:100%;max-width:620px;margin:6px auto}
    svg text{font:600 13px monospace;fill:#17344b;text-anchor:middle}
    #branch{stroke:#087461}#branchBox{fill:#d9f5ea}
    .broken #branch{stroke:#b2331e;stroke-dasharray:7 4}
    .broken #branchBox{fill:#ffe3d9}
    @media(prefers-reduced-motion:no-preference){.broken #branch{animation:trace .8s ease-out 2}@keyframes trace{from{stroke-dashoffset:33}to{stroke-dashoffset:0}}}
    #audit table{border-collapse:collapse;width:100%;margin:8px 0}
    #audit th,#audit td{text-align:left;padding:7px;border-bottom:1px solid #d5e1e9}
    #audit caption{text-align:left;font-weight:600;overflow-wrap:anywhere}
    @media(max-width:700px){.grid{grid-template-columns:1fr}article{padding:12px}header{padding:10px}nav{gap:2px}nav button{padding:6px}}
  </style>
  <section aria-label="Migration replay">
    <header><strong>Migration replay · Synthetic examples</strong><nav aria-label="Scenario">
      <button id="pay" aria-pressed="true">Payment units</button><button id="compare" aria-pressed="false">Patch tournament</button>
    </nav></header>
    <article id="payment">
      <h2>HTTP 200. Did the right amount arrive?</h2>
      <p id="change"></p>
      <div class="grid" aria-live="polite">
        <div class="tile">Original API<b id="before"></b><small id="v1"></small></div>
        <div class="tile bad">New API · unchanged client<b id="after"></b><small id="v2"></small></div>
        <div class="tile" id="result">New API · patched client<b id="fixed"></b><small id="check"></small></div>
      </div>
      <div class="actions"><label>Whole rupees <input id="amount" value="5000" inputmode="numeric" maxlength="11"></label>
        <button id="confirm">Confirm rupees → paise &amp; replay</button></div>
      <p id="status" role="status"></p>
      <details><summary>Inspect the request and verification</summary><pre id="wire"></pre>
      <small>Simulated request only. No payment is sent. The existing response conversion is unchanged.</small></details>
    </article>
    <article hidden id="tournament">
      <div class="domains" role="group" aria-label="Recorded Python examples">
        <button id="invoice">Invoice · httpx</button><button id="shipping">Shipping · requests</button>
      </div>
      <h2 id="question"></h2><p id="context"></p>
      <div id="cards" class="grid" role="group" aria-label="Select a patch to trace"></div>
      <figure>
        <figcaption id="impact" aria-live="polite"></figcaption>
        <svg viewBox="0 0 432 116" role="img" aria-labelledby="impact">
          <path d="M158 55 H182 Q194 55 194 42 V27 H214" stroke="#087461" stroke-width="3" fill="none"/>
          <path id="branch" d="M158 55 H182 Q194 55 194 70 V89 H214" stroke-width="3" fill="none"/>
          <rect x="2" y="32" width="156" height="46" rx="9" fill="#dce9f6"/>
          <rect x="214" y="4" width="216" height="46" rx="9" fill="#d9f5ea"/>
          <rect id="branchBox" x="214" y="66" width="216" height="46" rx="9"/>
          <text id="helper" x="80" y="60"></text><text id="caller" x="322" y="32"></text>
          <text id="sibling" x="322" y="94"></text>
        </svg>
        <small id="independent"></small><p id="metadata"><code>unrelated_metadata</code> · Separate function, outside this call path.</p>
      </figure>
      <details open><summary>Verification ledger</summary><div id="audit"></div><p id="limits"></p>
      <button id="download">Download ledger JSON</button></details>
      <div id="evidence"></div>
    </article>
  </section>`;
  const el = id => root.getElementById(id);
  const put = (id,s) => {el(id).textContent=s;};
  put('change',proposal.operation+' · '+proposal.field+' changed from “'+proposal.old+'” to “'+proposal.new+'”.');
  const fmt = new Intl.NumberFormat('en-IN');
  const money = p => '₹'+fmt.format(p/100n)+(p%100n ? '.'+String(p%100n).padStart(2,'0') : '');
  let consent = null;
  function render(){
    const raw = el('amount').value;
    const ok = /^[1-9][0-9]{0,10}$/.test(raw) && BigInt(raw)<=BigInt(limit);
    const n = ok ? BigInt(raw) : 0n;
    const approved = ok && consent === proposal.binding;
    // Simulated transport accepts either positive integer. Check booked money separately.
    function post(amount,minor) {
      return {http:amount>0n ? 200 : 400, booked:minor ? amount : amount*100n};
    }
    const original=post(n,false), broken=post(n,true);
    const patched = approved ? n*100n : null;
    const corrected = approved ? post(patched,true) : null;
    const match = approved && corrected.booked===original.booked && corrected.http===200;
    const statusOnly = original.http===200 && broken.http===200;
    put('before',ok?money(original.booked):'—'); put('after',ok?money(broken.booked):'—');
    put('v1',ok?'HTTP 200 · Intended amount':''); put('v2',ok?'HTTP 200 · 99% short':'');
    put('fixed',approved?money(corrected.booked):'Awaiting review');
    put('check',approved?(match?'HTTP 200 · Amount matches':'Amount mismatch'):'Conversion blocked');
    el('result').className='tile'+(match?' good':'');
    el('confirm').disabled=!ok;
    put('confirm',approved?'Reset confirmation':'Confirm rupees → paise & replay');
    put('status',!ok?'Enter a whole number from 1 to '+fmt.format(limit)+'.':approved?'Confirmed for this replay only. No project files changed.':statusOnly && broken.booked!==original.booked?'The HTTP status check passes. The booked amount fails the money check.':'Review the unit change.');
    put('wire',ok?'Original request   {"amount": '+n+'}  INR\nUnchanged request  {"amount": '+n+'}  paise\n'+
        (approved?'Patched request    {"amount": '+patched+'}  paise\nCheck: booked amount equals intended amount.':'Patched request    Blocked pending confirmation.'):'Invalid amount');
  }
  function reset(){consent=null;render();}
  el('amount').oninput=reset;
  el('confirm').onclick=()=>{consent=consent?null:proposal.binding;render();};
  function scenario(compare){
    el('payment').hidden=compare; el('tournament').hidden=!compare;
    el('pay').setAttribute('aria-pressed',String(!compare));
    el('compare').setAttribute('aria-pressed',String(compare));reset();
  }
  el('pay').onclick=()=>scenario(false); el('compare').onclick=()=>scenario(true);
  const labels={helper_edit:'Shared helper',call_site:'Call site',adapter:'Adapter'};
  function add(parent,tag,text){const node=document.createElement(tag);node.textContent=text;parent.append(node);return node;}
  let ledger;
  function trace(row){
    const broken = row.counterexample?.check === ledger.sibling;
    for(const btn of el('cards').children)btn.setAttribute('aria-pressed',String(btn.dataset.strategy===row.strategy));
    el('branch').closest('figure').classList.toggle('broken',broken);
    put('impact',labels[row.strategy]+' · '+(broken?'Breaks ':'Preserves ')+ledger.sibling);
    put('independent',row.strategy==='call_site'
      ?'Original flow shown. The patch bypasses the helper for this request only.'
      :row.strategy==='adapter'?'The request gets a new wrapper. The other caller keeps the original key.'
      :'Both callers receive the renamed key. The dashed line marks the failing path.');
  }
  function showDomain(isShipping){
    ledger=isShipping?shipping:invoice;
    for(const id of ['cards','evidence','audit'])el(id).replaceChildren();
    el('invoice').setAttribute('aria-pressed',String(!isShipping));
    el('shipping').setAttribute('aria-pressed',String(isShipping));
    put('question',isShipping?'Which patch preserves the shipping preview?':'Which patch preserves the legacy quote?');
    const m=ledger.mapping;
    put('context','Recorded Python replay · '+m.operation+' needs '+m.new_field+'. '+ledger.sibling+' still needs '+m.old_field+'. Select a patch to trace its effect.');
    el('metadata').hidden=isShipping;
    put('helper',isShipping?'package':'build_payload');
    put('caller',isShipping?'send':'create_invoice');
    put('sibling',ledger.sibling);
    for(const row of ledger.strategies){
      const card=add(el('cards'),'button',labels[row.strategy]);
      card.type='button';
      card.dataset.strategy=row.strategy;
      card.onclick=()=>trace(row);
      card.className='tile'+(row.failed?' bad':row.strategy===ledger.recommendation?' good':'');
      add(card,'span',row.failed?'Rejected':row.policy==='policy_blocked_for_export'?'Export blocked':'Review suggested');
      add(card,'small',(row.probes-row.failed)+' / '+row.probes+' payload checks passed');
      const detail=add(el('evidence'),'details','');
      add(detail,'summary',labels[row.strategy]+' · View diff'+(row.counterexample?' and failing input':''));
      if(row.counterexample){
        add(card,'small','Breaks '+row.counterexample.check);
        detail.open=true;
        add(detail,'pre',JSON.stringify(row.counterexample,null,2));
      }
      if(row.policy_reason)add(detail,'p',row.policy_reason);
      add(detail,'pre',row.diff);
    }
    trace(ledger.strategies.find(r=>r.strategy==='helper_edit'));
    const audit=ledger.test_audit;
    if(audit.status==='completed'){
      const table=add(el('audit'),'table','');
      add(table,'caption',audit.test+' · Mutation audit');
      const head=table.createTHead().insertRow();
      for(const label of ['Deliberate change','Test result'])add(head,'th',label).scope='col';
      const body=table.createTBody();
      for(const mutation of audit.mutations){
        const tr=body.insertRow();
        add(tr,'td',mutation.mutation==='helper_key_rename'?'Rename the helper key':'Increase amount by one');
        add(tr,'td',mutation.detected?'Caught':'Missed').className=mutation.detected?'good':'bad';
      }
    }else add(el('audit'),'p','Mutation audit not run. '+audit.reason+'.');
    put('limits','Unverified: '+ledger.unverified.join(', ')+'. No export approval granted.');
  }
  el('invoice').onclick=()=>showDomain(false);
  el('shipping').onclick=()=>showDomain(true);
  showDomain(false);
  el('download').onclick=()=>{
    const url=URL.createObjectURL(new Blob([JSON.stringify(ledger,null,2)],{type:'application/json'}));
    const link=document.createElement('a');link.href=url;link.download=ledger===shipping?'shipping-ledger.json':'tournament-ledger.json';link.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  };
  new MutationObserver(sync).observe(state,{attributes:true,attributeFilter:['aria-current','hidden']});
  sync();reset();
})();
