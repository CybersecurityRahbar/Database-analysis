import { mkdir, copyFile, readFile, writeFile, readdir } from "node:fs/promises";
import { resolve } from "node:path";
import { gunzipSync } from "node:zlib";

const root=process.cwd();
const webDir=resolve(root,"www");
const vendorDir=resolve(webDir,"vendor");
const modelDir=resolve(webDir,"models");
const assetDir=resolve(webDir,"assets");
await Promise.all([
 mkdir(webDir,{recursive:true}),
 mkdir(vendorDir,{recursive:true}),
 mkdir(modelDir,{recursive:true}),
 mkdir(assetDir,{recursive:true})
]);

for(const file of ["index.html","styles.css","app.js","profile-worker.js","semantic-engine.js"]){
 await copyFile(resolve(root,file),resolve(webDir,file));
}
await copyFile(
 resolve(root,"assets/database-analysis-icon.svg"),
 resolve(assetDir,"database-analysis-icon.svg")
);

const vendorSources=[
 ["node_modules/libphonenumber-js/bundle/libphonenumber-max.js","libphonenumber-max.js"],
 ["node_modules/xlsx/dist/xlsx.full.min.js","xlsx.full.min.js"],
 ["node_modules/onnxruntime-web/dist/ort.min.js","ort.min.js"]
];
for(const [source,destination] of vendorSources){
 await copyFile(resolve(root,source),resolve(vendorDir,destination));
}

const ortDist=resolve(root,"node_modules/onnxruntime-web/dist");
const wasmFiles=(await readdir(ortDist)).filter(name=>
 name.startsWith("ort-wasm-")&&/\.(wasm|mjs|js)$/.test(name)
);
if(!wasmFiles.some(name=>name.endsWith(".wasm"))){
 throw new Error("ONNX Runtime WASM assets were not found in onnxruntime-web");
}
for(const name of wasmFiles){
 await copyFile(resolve(ortDist,name),resolve(vendorDir,name));
}

const encoded=await readFile(resolve(root,"models/small_extractor.onnx.gz.b64"),"utf8");
const model=gunzipSync(Buffer.from(encoded.trim(),"base64"));
if(model.length<10000||model[0]!==0x08){
 throw new Error("Embedded ONNX model failed its basic integrity check");
}
await writeFile(resolve(modelDir,"small_extractor.onnx"),model);

console.log(
 "Prepared local ONNX model ("+model.length+" bytes), ONNX Runtime WASM and offline web assets in ./www"
);