/* Compact multilingual candidate classifier — local ONNX Runtime Web */
(() => {
"use strict";
const LABELS=["unresolved","display_name","account_name","username","phone","email","password","platform_id","url","website_url","admin_url","platform","ip_address","port","role","server","other"];
const START_ID=257,END_ID=258,BYTE_OFFSET=1,MAX_BYTES=1536,CONFIDENCE_THRESHOLD=0.55;
let sessionPromise=null,session=null,lastError="";
const utf8=new TextEncoder();
function trimSpan(line,start,end){
 while(start<end&&/\s/.test(line[start]))start++;
 while(end>start&&/\s/.test(line[end-1]))end--;
 if(end-start>=2){
  const quote=line[start];
  if((quote==='"'||quote==="'")&&line[end-1]===quote&&line.indexOf(quote,start+1)===end-1){start++;end--;}
 }
 return{start,end,value:line.slice(start,end)};
}
function splitWithSpans(line){
 const candidates=[];
 for(const delimiter of ["|","\t",";",","]){
  const pieces=[];let start=0,quoted=false;
  for(let i=0;i<line.length;i++){
   const ch=line[i];
   if(ch==='"'){if(quoted&&line[i+1]==='"'){i++;continue;}quoted=!quoted;}
   else if(ch===delimiter&&!quoted){const span=trimSpan(line,start,i);if(span.value)pieces.push(span);start=i+1;}
  }
  const last=trimSpan(line,start,line.length);if(last.value)pieces.push(last);
  if(pieces.length>=2)candidates.push({pieces,score:pieces.length+(delimiter==="|"?3:delimiter==="\t"?2:0)});
 }
 candidates.sort((a,b)=>b.score-a.score);
 return candidates[0]?.pieces||[trimSpan(line,0,line.length)].filter(x=>x.value);
}
function parseLabelValue(line,segment){
 const part=segment.value;let at=-1,sep="";
 for(let i=0;i<part.length;i++)if(part[i]===":"||part[i]==="="){at=i;sep=part[i];break;}
 if(at<1||at>64)return null;
 const label=part.slice(0,at).trim().replace(/^["']|["']$/g,"").trim();
 if(!label||/^https?$/i.test(label))return null;
 const span=trimSpan(line,segment.start+at+1,segment.start+part.length);
 return span.value?{label,value:span.value,start:span.start,end:span.end,separator:sep}:null;
}
function markCandidate(text,start,end){return text.slice(0,start)+"<VALUE>"+text.slice(start,end)+"</VALUE>"+text.slice(end);}
function extractCandidates(rawText){
 const text=String(rawText??"");if(!text.trim())return [];
 const lines=text.split("\n"),out=[],seen=new Set();let offset=0;
 function add(item){
  if(!item.value||item.value.length>512||item.value.length<2)return;
  const key=item.start+":"+item.end;if(seen.has(key))return;seen.add(key);
  out.push({...item,markedText:markCandidate(text,item.start,item.end)});
 }
 for(const line of lines){
  if(line.trim()){
   const segments=splitWithSpans(line);
   for(const segment of segments){
    const labeled=parseLabelValue(line,segment);
    if(labeled)add({value:labeled.value,label:labeled.label,start:offset+labeled.start,end:offset+labeled.end,source:"label-value"});
    else if(segments.length>1){
     const csvCells=segment.value.includes(",")?splitWithSpans(segment.value):[];
     if(csvCells.length>=2){
      const key=csvCells[0].value.replace(/^["']|["']$/g,"").trim(),value=csvCells[1];
      add({value:value.value,label:key,start:offset+segment.start+value.start,end:offset+segment.start+value.end,source:"csv-cell"});
     }else add({value:segment.value,label:"",start:offset+segment.start,end:offset+segment.start+segment.value.length,source:"delimited-cell"});
    }
   }
  }
  offset+=line.length+1;
  if(out.length>=120)break;
 }
 return out.slice(0,120);
}
function encodeMarkedText(text){
 const start=text.indexOf("<VALUE>"),end=start>=0?text.indexOf("</VALUE>",start+7):-1;
 if(start<0||end<0)throw new Error("Missing target markers");
 let prefix=utf8.encode(text.slice(0,start));
 const target=utf8.encode(text.slice(start+7,end));
 let suffix=utf8.encode(text.slice(end+8));
 const keptTarget=target.length>MAX_BYTES-2?target.slice(0,MAX_BYTES-2):target;
 const budget=Math.max(0,MAX_BYTES-keptTarget.length-2),left=Math.floor(budget/2),right=budget-left;
 if(prefix.length>left)prefix=prefix.slice(prefix.length-left);
 if(suffix.length>right)suffix=suffix.slice(0,right);
 const ids=new Array(prefix.length+keptTarget.length+suffix.length+2);let p=0;
 for(const b of prefix)ids[p++]=b+BYTE_OFFSET;
 ids[p++]=START_ID;for(const b of keptTarget)ids[p++]=b+BYTE_OFFSET;
 ids[p++]=END_ID;for(const b of suffix)ids[p++]=b+BYTE_OFFSET;
 return ids;
}
async function initialize(){
 if(session)return session;if(sessionPromise)return sessionPromise;
 sessionPromise=(async()=>{
  if(!window.ort?.InferenceSession)throw new Error("ONNX Runtime Web did not load");
  const ort=window.ort;ort.env.wasm.numThreads=1;ort.env.wasm.proxy=false;
  ort.env.wasm.wasmPaths=new URL("./vendor/",document.baseURI).href;
  const url=new URL("./models/small_extractor.onnx",document.baseURI).href;
  session=await ort.InferenceSession.create(url,{executionProviders:["wasm"],graphOptimizationLevel:"all"});
  lastError="";return session;
 })().catch(error=>{lastError=String(error?.message||error);sessionPromise=null;throw error;});
 return sessionPromise;
}
function decodeRow(logits,offset){
 let max=-Infinity;for(let j=0;j<LABELS.length;j++)max=Math.max(max,Number(logits[offset+j]));
 let probs=[],sum=0;for(let j=0;j<LABELS.length;j++){const p=Math.exp(Number(logits[offset+j])-max);probs.push(p);sum+=p;}
 let best=0;for(let j=1;j<probs.length;j++)if(probs[j]>probs[best])best=j;
 return{label:LABELS[best],confidence:probs[best]/sum};
}
async function classifyMarkedTexts(texts,batchSize=24){
 if(!texts.length)return [];
 const ort=window.ort,active=await initialize(),results=[];
 for(let offset=0;offset<texts.length;offset+=batchSize){
  const rows=texts.slice(offset,offset+batchSize).map(encodeMarkedText);
  const maxLength=Math.max(...rows.map(row=>row.length));
  const data=new BigInt64Array(rows.length*maxLength);
  rows.forEach((row,i)=>row.forEach((token,j)=>{data[i*maxLength+j]=BigInt(token);}));
  const tensor=new ort.Tensor("int64",data,[rows.length,maxLength]);
  const outputs=await active.run({input_ids:tensor}),logits=outputs.logits?.data;
  if(!logits||logits.length!==rows.length*LABELS.length)throw new Error("Unexpected ONNX output shape");
  for(let i=0;i<rows.length;i++){
   const prediction=decodeRow(logits,i*LABELS.length);
   results.push({...prediction,accepted:prediction.confidence>=CONFIDENCE_THRESHOLD&&prediction.label!=="unresolved",threshold:CONFIDENCE_THRESHOLD});
  }
 }
 return results;
}
window.SemanticFieldModel=Object.freeze({labels:LABELS,confidenceThreshold:CONFIDENCE_THRESHOLD,extractCandidates,initialize,classifyMarkedTexts,getStatus:()=>({ready:Boolean(session),loading:Boolean(sessionPromise&&!session),error:lastError})});
})();