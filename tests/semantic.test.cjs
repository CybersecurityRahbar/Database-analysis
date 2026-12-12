const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const source=fs.readFileSync("semantic-engine.js","utf8");
const fakeWindow={};
vm.runInNewContext(source,{window:fakeWindow,TextEncoder,Uint8Array,BigInt64Array,URL,document:{baseURI:"file:///test/index.html"}});
const engine=fakeWindow.SemanticFieldModel;

test("extracts unknown labelled values in a pipe-delimited record",()=>{
 const text="Credential: DemoPass123 | Member reference: 928371 | TCP endpoint: 8443";
 const candidates=engine.extractCandidates(text);
 assert.equal(candidates.length,3);
 assert.deepEqual(Array.from(candidates,x=>x.value),["DemoPass123","928371","8443"]);
 assert.deepEqual(Array.from(candidates,x=>x.label),["Credential","Member reference","TCP endpoint"]);
 for(const item of candidates){
  assert.equal(item.markedText.split("<VALUE>").length-1,1);
  assert.equal(item.markedText.split("</VALUE>").length-1,1);
  assert.ok(item.markedText.includes("<VALUE>"+item.value+"</VALUE>"));
 }
});
test("extracts unrecognized aliases while preserving known field labels",()=>{
 const candidates=engine.extractCandidates("Username: sample_user\\nAPI token: TokenExample77");
 assert.equal(candidates.length,2);
 assert.equal(candidates[0].label,"Username");
 assert.equal(candidates[1].label,"API token");
});
test("extracts quoted values without CSV quotes",()=>{
 const candidates=engine.extractCandidates('"External identifier","991827" | "Access credential","OnlyDemoPass9"');
 assert.equal(candidates.length,2);
 assert.deepEqual(Array.from(candidates,x=>x.value),["991827","OnlyDemoPass9"]);
});
test("keeps surrounding context around the exact candidate span",()=>{
 const text="host=server.example.invalid | Unknown field=QX-42 | port=443";
 const candidate=engine.extractCandidates(text).find(x=>x.value==="QX-42");
 assert.ok(candidate);
 assert.equal(candidate.markedText,"host=server.example.invalid | Unknown field=<VALUE>QX-42</VALUE> | port=443");
});