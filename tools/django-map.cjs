// Run node tools/django-map.cjs /path/to/django from the repository root.
// Upstream https://github.com/django/django/tree/9e7cc2b628fe8fd3895986af9b7fc9525034c1b0/django/db
const fs = require("node:fs");
const path = require("node:path");
const { execFileSync } = require("node:child_process");
if (!process.argv[2]) throw Error("Supply a local Django checkout");
const root = path.resolve(process.argv[2]);
const git = (...args) => execFileSync("git", ["-C", root, ...args], {encoding:"utf8"});
const ref = "9e7cc2b628fe8fd3895986af9b7fc9525034c1b0";
const names = git("ls-tree", "-r", "--name-only", ref, "django/db/").trim().split("\n");
const sources = {};
for (const name of names.filter(p => p.endsWith(".py"))) {
  const src = git("show", ref+":"+name);
  if(Buffer.byteLength(src)>40) sources[name.slice("django/db/".length)] = src;
}
const parse = (sources)=>{
 const names=Object.keys(sources);
 const mod=p=>'django.db.'+p.replace(/\.py$/,'').replaceAll('/','.').replace(/__init__$/,'').replace(/\.$/,'');
 const ids=new Map(names.map((p,i)=>[mod(p).replace(/\.$/,''),i]));
 return names.map((path,i)=>{
 const body=sources[path], lines=body.trimEnd().split('\n'), deps=new Map();
 function add(name,line){let id=ids.get(name);if(id!=null&&id!==i&&!deps.has(id))deps.set(id,line)}
 let quote='';
 for(let k=0;k<lines.length;k++){
 let s=lines[k].trim(), num=k+1;
 if(quote){if(s.includes(quote))quote='';continue}
 let m=s.match(/^([ru]*)(['"]{3})/);
 if(m){if(!s.slice(m[0].length).includes(m[2]))quote=m[2];continue}
 if(!/^(from |import )/.test(s))continue;
 s=s.split('#')[0];while(s.includes('(')&&!s.includes(')')&&k+1<lines.length)s+=' '+lines[++k].split('#')[0];
 let parts=s.match(/^(?:from\s+([\w.]+)\s+)?import\s+(.+)/);if(!parts)continue;
 let base=parts[1]||'';
 if(base.startsWith('.')){let n=base.match(/^\.+/)[0].length;let parent=mod(path).split('.');parent.splice(parent.length-n+(path.endsWith('__init__.py')?1:0));base=[...parent,base.slice(n)].filter(Boolean).join('.')}
 for(let token of parts[2].replace(/[()]/g,'').split(',')){let item=token.trim().split(/\s+/)[0];if(!item)continue;
 let target=base?base+'.'+item:item;add(ids.has(target)?target:base,num)}
 }
 let parts=path.split('/'),group=parts[0]==='backends'?(parts.length===3&&parts[1]!=='dummy'?parts[1]:'base'):parts[0]==='migrations'?'migrations':parts[0]==='models'?(parts.length===3?parts[1]:'models'):'base';
 return {path,group,lines:lines.length,deps:[...deps],symbols:lines.filter(x=>/^(class |def )/.test(x)).map(x=>x.split(/[\s(:]/)[1]).slice(0,14)}
 })
};
const files = parse(sources);
const size = files.reduce((t,f)=>t+f.lines,0);
const edges = files.reduce((t,f)=>t+f.deps.length,0);
if(files.length!==115 || size!==52800 || edges!==437) throw Error("Unexpected graph totals");
console.log(JSON.stringify(files));
