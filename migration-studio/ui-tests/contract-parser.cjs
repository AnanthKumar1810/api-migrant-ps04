const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, '../static/app.js'), 'utf8');
const helper = source.slice(source.indexOf('  function parseContract('), source.indexOf('  function parseInput('));
const parse = new Function(helper + '\nreturn parseContract;')();
for (const text of ['{"a":0,"a":2}', '{"a":0,"\\u0061":1}', '{"x":[{"a":0,"a":1}]}', '{"x" : 1, "x" : 2}']) {
  assert.throws(() => parse(text), /Duplicate contract field/);
}
for (const text of ['{"a":{"a":2}}','[{"a":0},{"a":1}]','{"a":"} { \\"x\\":","x":0}', '{"name":"వాయిస్"}']) {
  assert.deepEqual(parse(text), JSON.parse(text));
}
assert.throws(() => parse('{"a":'), SyntaxError);
