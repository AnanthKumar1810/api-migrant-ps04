// Rebuild the single-file offline sample, hashing only the bundled assets.
const fs=require("node:fs");
const {createHash}=require("node:crypto");
const read=file=>fs.readFileSync(__dirname+"/agent/"+file,"utf8").replace(/\r\n/g,"\n");
const scripts=["samples.js","catalog.js","agent.js","ui.js"].map(read).join("\n;\n");
const style=read("style.css");
if (/<\/script/i.test(scripts)||/<\/style/i.test(style)) throw Error("Unsafe embedded tag");
const hash=s=>"'sha256-"+createHash("sha256").update(s).digest("base64")+"'";
const html=read("index.html")
  .replace(/<script defer[^>]+><\/script>/g,"")
  .replace(/<link rel="stylesheet"[^>]+>/,()=>"<style>"+style+"</style>")
  .replace("connect-src 'self'; script-src 'self'; style-src 'self'", "connect-src 'none'; script-src "+hash(scripts)+"; style-src "+hash(style))
  .replace("</body>",()=>"<script>"+scripts+"</script></body>");
fs.writeFileSync(__dirname+"/../demo.html",html);
