// Test the browser artifact that Vercel serves. No network or credentials needed.
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const assert = require('node:assert/strict');
const html = fs.readFileSync(path.join(__dirname,'../docs/index.html'),'utf8').replace(/\r\n/g,'\n');
const script = html.split('<script>')[1].split('</script>')[0];
assert(html.includes("sha256-"+createHash('sha256').update(script).digest('base64')));
const code = script.slice(0,script.indexOf("const byId")) +
  script.slice(script.indexOf("const plan="),script.indexOf("const studioMode=")) +
  script.slice(script.indexOf("const demoCases="),script.indexOf(";(()=>{",script.indexOf("const demoCases=")));
const {demoCases,exercise,run} = Function(code+'\nreturn {demoCases,exercise,run}')();
async function check(){
  assert.equal(demoCases.length,8);
  for(const test of demoCases){
    const result=await exercise(test);
    assert.equal(result.pass,true,test.name+" — "+result.actual);
    console.log("Pass",test.name);
  }
  const rejected=await exercise(demoCases[4],async()=>{throw Error("Unexpected failure")});
  assert.equal(rejected.pass,false);
  const wrong=await exercise(demoCases[0],async(q,step)=>({...await run(q,step),source:'Wrong edit'}));
  assert.equal(wrong.pass,false);
  console.log("Unexpected failure and wrong edit were detected.");
}
check().catch(e=>{console.error(e);process.exitCode=1});
