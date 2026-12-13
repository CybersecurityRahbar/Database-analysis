/* Database Analysis — context-aware extraction engine */
(() => {
"use strict";
const PHONE_LIB_URL="./vendor/libphonenumber-max.js";
const PHONE_LIB_FALLBACK_URL="https://cdn.jsdelivr.net/npm/libphonenumber-js@1.13.18/bundle/libphonenumber-max.js";
const $=id=>document.getElementById(id);
const state={records:[],files:[],nextId:1,phoneEngine:null,phoneStatus:"loading",pendingImports:[]};
let workspaceDbPromise=null;
function openWorkspaceDb(){
 if(!("indexedDB" in window))return Promise.reject(new Error("IndexedDB غير مدعوم في هذا المتصفح."));
 if(workspaceDbPromise)return workspaceDbPromise;
 workspaceDbPromise=new Promise((resolve,reject)=>{
  const request=indexedDB.open("DatabaseAnalysisWorkspace",1);
  request.onupgradeneeded=()=>{const db=request.result;if(!db.objectStoreNames.contains("workspace"))db.createObjectStore("workspace");};
  request.onsuccess=()=>resolve(request.result);
  request.onerror=()=>reject(request.error||new Error("تعذر فتح التخزين المحلي."));
 });
 return workspaceDbPromise;
}
async function saveWorkspace(){
 try{
  const db=await openWorkspaceDb();
  await new Promise((resolve,reject)=>{
   const tx=db.transaction("workspace","readwrite");
   tx.objectStore("workspace").put({records:state.records,files:state.files,nextId:state.nextId,updatedAt:new Date().toISOString()},"current");
   tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error||new Error("تعذر حفظ مساحة العمل."));
  });
 }catch(error){console.warn("Workspace autosave unavailable:",error);}
}
async function restoreWorkspace(){
 try{
  const db=await openWorkspaceDb();
  const saved=await new Promise((resolve,reject)=>{
   const tx=db.transaction("workspace","readonly"),request=tx.objectStore("workspace").get("current");
   request.onsuccess=()=>resolve(request.result||null);request.onerror=()=>reject(request.error);
  });
  if(saved&&Array.isArray(saved.records)){
   state.records=saved.records;state.files=Array.isArray(saved.files)?saved.files:[];
   state.nextId=Math.max(Number(saved.nextId)||1,state.records.length+1);
   return state.records.length;
  }
 }catch(error){console.warn("Workspace restore unavailable:",error);}
 return 0;
}
function exactDuplicateGroups(){
 const groups=new Map();
 state.records.forEach(record=>{
  const raw=norm(record.raw_text).replace(/\s+/g," ").trim();
  if(!raw)return;
  const key=raw;
  if(!groups.has(key))groups.set(key,[]);
  groups.get(key).push(record);
 });
 return [...groups.entries()].filter(([,items])=>items.length>1).map(([,items])=>items);
}
function showDuplicateReport(){
 const groups=exactDuplicateGroups(),count=groups.reduce((sum,items)=>sum+items.length-1,0);
 const body=groups.length?groups.map((items,index)=>'<article class="duplicate-group"><div class="review-top"><strong>مجموعة '+(index+1)+'</strong><span class="confidence medium">'+items.length+' نسخ متطابقة</span></div>'+items.map(item=>'<p class="duplicate-item">سجل #'+item.id+' · '+esc(item.source_file)+' · سطر '+item.source_line+'</p>').join("")+'<pre>'+esc(items[0].raw_text)+'</pre></article>').join(""):'<div class="empty-state"><span>✓</span><h3>لا توجد تكرارات حرفية</h3><p>لم يجد الفحص سجلات لها النص الأصلي نفسه بعد التطبيع البسيط.</p></div>';
 $("recordModalBody").innerHTML='<div class="modal-head"><div><span class="eyebrow">DUPLICATE SCAN</span><h2>نتيجة فحص التكرارات</h2></div><button class="icon-btn" id="closeRecord">×</button></div><p class="field-hint">تم العثور على '+groups.length+' مجموعات، و'+count+' سجل إضافي مطابق. لم تُحذف أو تُدمج أي بيانات تلقائيًا.</p>'+body;
 $("recordModal").classList.add("open");$("closeRecord").addEventListener("click",()=>$("recordModal").classList.remove("open"));
}

const regions=[["","غير محدد"],["YE","اليمن (+967)"],["SA","السعودية (+966)"],["AE","الإمارات (+971)"],["EG","مصر (+20)"],["IQ","العراق (+964)"],["JO","الأردن (+962)"],["KW","الكويت (+965)"],["QA","قطر (+974)"],["OM","عُمان (+968)"],["BH","البحرين (+973)"],["US","الولايات المتحدة (+1)"],["GB","بريطانيا (+44)"],["IN","الهند (+91)"],["PK","باكستان (+92)"],["TR","تركيا (+90)"],["RU","روسيا (+7)"],["DE","ألمانيا (+49)"],["FR","فرنسا (+33)"],["BR","البرازيل (+55)"],["ID","إندونيسيا (+62)"],["PH","الفلبين (+63)"],["NG","نيجيريا (+234)"]];
const aliases={
display_name:["display name","full name","fullname","name","الاسم","الاسم الكامل","اسم العرض","الاسم الظاهر"],
account_name:["account name","account","الحساب","اسم الحساب","اسم الاكونت","الاكونت"],
username:["username","user name","user","login","handle","screen name","nickname","اسم المستخدم","يوزر","اليوزر","المستخدم"],
platform:["platform","site","website","service","network","الموقع","المنصة","التطبيق","الشبكة"],
platform_id:["platform id","user id","userid","uid","id","account id","معرف المنصة","معرف الحساب","المعرف","ايدي","آيدي"],
phone:["phone","mobile","tel","telephone","phone number","mobile number","رقم الهاتف","الهاتف","الجوال","موبايل","هاتف"],
email:["email","e-mail","mail","البريد","البريد الالكتروني","البريد الإلكتروني","ايميل","إيميل"],
password:["password","pass","pwd","كلمة المرور","كلمة السر","باسورد","باس"],
url:["url","link","website url","الرابط","لينك","رابط"],
profile_url:["profile url","profile link","account url","رابط الحساب","رابط الملف الشخصي"]
};
const digitMap={"٠":"0","١":"1","٢":"2","٣":"3","٤":"4","٥":"5","٦":"6","٧":"7","٨":"8","٩":"9","۰":"0","۱":"1","۲":"2","۳":"3","۴":"4","۵":"5","۶":"6","۷":"7","۸":"8","۹":"9"};
const ascii=s=>String(s??"").replace(/[٠-٩۰-۹]/g,c=>digitMap[c]||c);
const norm=s=>ascii(s).normalize("NFKD").replace(/[\u064B-\u065F\u0670]/g,"").replace(/[أإآ]/g,"ا").replace(/ى/g,"ي").toLowerCase().replace(/[_-]+/g," ").replace(/\s+/g," ").trim();
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
function status(msg,kind="info"){const el=$("status");el.className="notice "+kind;el.textContent=msg;}
function setPhoneStatus(){const el=$("phoneStatus");if(!el)return;el.textContent=state.phoneStatus==="ready"?"التحقق الدولي جاهز":state.phoneStatus==="loading"?"تحميل محرك التحقق…":"تحقق أساسي دون اتصال";el.className="engine-badge "+state.phoneStatus;}
function loadPhoneEngine(){
 if(window.libphonenumber){state.phoneEngine=window.libphonenumber;state.phoneStatus="ready";setPhoneStatus();return;}
 const load=(source,onFailure)=>{
  const script=document.createElement("script");script.src=source;script.async=true;
  script.onload=()=>{state.phoneEngine=window.libphonenumber||null;state.phoneStatus=state.phoneEngine?"ready":"fallback";setPhoneStatus();};
  script.onerror=onFailure;
  document.head.appendChild(script);
 };
 load(PHONE_LIB_URL,()=>{
  if(navigator.onLine)load(PHONE_LIB_FALLBACK_URL,()=>{state.phoneStatus="fallback";setPhoneStatus();});
  else{state.phoneStatus="fallback";setPhoneStatus();}
 });
}
function fieldFromLabel(label){const k=norm(label);for(const [field,list] of Object.entries(aliases)){if(list.some(x=>norm(x)===k))return field;}return null;}
function phoneFallback(value,region,international){
 const n=ascii(value).replace(/\D/g,"");if(n.length<8||n.length>15)return null;
 const codes=[["967","YE"],["966","SA"],["971","AE"],["973","BH"],["974","QA"],["968","OM"],["965","KW"],["964","IQ"],["962","JO"],["970","PS"],["961","LB"],["963","SY"],["20","EG"],["212","MA"],["213","DZ"],["216","TN"],["218","LY"],["44","GB"],["49","DE"],["33","FR"],["34","ES"],["39","IT"],["7","RU"],["1","US"],["91","IN"],["92","PK"],["90","TR"],["62","ID"],["63","PH"],["234","NG"],["27","ZA"],["55","BR"],["61","AU"],["81","JP"],["82","KR"],["86","CN"],["852","HK"],["880","BD"],["94","LK"],["98","IR"]];
 const nationalLengths={YE:[9],SA:[9],AE:[9],BH:[8],QA:[8],OM:[8],KW:[8],IQ:[10],JO:[9],PS:[9],LB:[8],SY:[9],EG:[10],MA:[9],DZ:[9],TN:[8],LY:[9],GB:[10],DE:[10],FR:[9],ES:[9],IT:[10],RU:[10],US:[10],IN:[10],PK:[10],TR:[10],ID:[10],PH:[10],NG:[10],ZA:[9],BR:[10,11],AU:[9],JP:[10],KR:[9,10],CN:[11],HK:[8],BD:[10],LK:[9],IR:[10]};
 if(international){
  const hit=codes.find(([code])=>n.startsWith(code));
  if(!hit)return null;
  const national=n.length-hit[0].length,expected=nationalLengths[hit[1]];
  if(expected&&!expected.includes(national))return null;
  return{value:"+"+n,country:hit[1],confidence:expected?.includes(national)?.76:.60,reason:"بادئة دولية وطول وطني متوافقان مبدئيًا؛ يلزم تحقق نهائي"};
 }
 const localLengths={YE:9,SA:9,AE:9,EG:10,IQ:10,JO:9,KW:8,QA:8,OM:8,BH:8,US:10,GB:10,IN:10,PK:10,TR:10,RU:10};
 if(region&&localLengths[region]===n.length)return{value:n,country:region,confidence:.55,reason:"طول محلي محتمل دون تحقق كامل"};
 const bareCode=codes.find(([code,country])=>n.startsWith(code)&&nationalLengths[country]?.includes(n.length-code.length));
 if(bareCode)return{value:"+"+n,country:bareCode[1],confidence:.63,reason:"رمز دولة محتمل دون علامة + وطول وطني مطابق مبدئيًا؛ يلزم مراجعة"};
 return null;
}
function detectPhone(raw,region,forced=false){
 const original=ascii(raw).trim();if(!original)return null;
 let candidate=original.replace(/[\s().-]/g,"");
 const international=/^\+/.test(candidate)||/^(00|011)/.test(candidate);
 if(candidate.startsWith("00"))candidate="+"+candidate.slice(2);else if(candidate.startsWith("011"))candidate="+"+candidate.slice(3);
 const lib=state.phoneEngine;
 if(lib&&lib.parsePhoneNumberFromString){
  try{
   let p=null;
   if(international)p=lib.parsePhoneNumberFromString(candidate);
   else if(region){
    p=lib.parsePhoneNumberFromString(original,region);
    if(!p||!p.isValid()){
     const internationalCandidate=/^\d{8,15}$/.test(candidate)?lib.parsePhoneNumberFromString("+"+candidate):null;
     if(internationalCandidate&&internationalCandidate.isValid())p=internationalCandidate;
    }
   }else if(/^\d{8,15}$/.test(candidate))p=lib.parsePhoneNumberFromString("+"+candidate);
   if(p&&p.isValid())return{value:p.number,country:p.country||"غير محدد",confidence:(international||forced)?.99:.88,reason:"رقم صالح وفق بيانات خطة الترقيم الدولية"};
   if(p&&p.isPossible()&&(international||forced||region))return{value:p.number,country:p.country||"غير محدد",confidence:.70,reason:"طول الرقم ممكن لكن التحقق الدقيق لم يكتمل"};
  }catch(_){}
 }
 const fallback=phoneFallback(candidate,region,international);
 if(fallback&&forced)fallback.confidence=Math.min(.82,fallback.confidence+.10);
 return fallback;
}
function splitCsvLine(line,delimiter){
 let cells=[],field="",quoted=false;
 for(let i=0;i<line.length;i++){const c=line[i];if(quoted){if(c==='"'&&line[i+1]==='"'){field+='"';i++;}else if(c==='"')quoted=false;else field+=c;}else if(c==='"'&&!field)quoted=true;else if(c===delimiter){cells.push(field.trim());field="";}else field+=c;}
 cells.push(field.trim());return cells;
}
function splitLine(line){
 const value=line.trim();if(!value)return[];
 let best=null;
 for(const d of ["|","\t",";",","]){const cells=splitCsvLine(value,d);const filled=cells.filter(Boolean).length;if(filled>=2){const score=filled+(d==="|"?3:d==="\t"?2:0);if(!best||score>best.score)best={cells,score};}}
 if(best)return best.cells;
 const spaced=value.indexOf(" : ");if(spaced>0&&value.indexOf(" : ",spaced+3)<0)return[value.slice(0,spaced).trim(),value.slice(spaced+3).trim()];
 return[value];
}
function labeledLine(line){
 const colon=line.indexOf(":"),equal=line.indexOf("=");let at=-1;
 if(colon>0&&(equal<0||colon<equal))at=colon;else if(equal>0)at=equal;
 if(at<1)return null;
 const label=line.slice(0,at).trim(),value=line.slice(at+1).trim();
 if(!label||!value||/^https?$/i.test(label)||label.length>35)return null;
 return{label,value,field:fieldFromLabel(label)};
}
function guessPlatform(url){
 try{const host=String(url).replace(/^https?:\/\//i,"").replace(/^www\./i,"").split(/[\/?#]/)[0].toLowerCase();
 const map=[["instagram.com","Instagram"],["facebook.com","Facebook"],["fb.com","Facebook"],["tiktok.com","TikTok"],["twitter.com","X"],["x.com","X"],["youtube.com","YouTube"],["t.me","Telegram"],["telegram.org","Telegram"],["vk.com","VK"],["linkedin.com","LinkedIn"],["snapchat.com","Snapchat"],["reddit.com","Reddit"]];
 const hit=map.find(([d])=>host===d||host.endsWith("."+d));return hit?hit[1]:host;}catch(_){return"";}
}
function classify(raw,region,index,total){
 const v=ascii(raw).trim();if(!v)return{type:"empty",confidence:1};
 if(/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/i.test(v))return{type:"email",confidence:.99};
 if(/^(https?:\/\/|www\.)\S+$/i.test(v))return{type:"url",confidence:.99};
 if(/^[0-9a-f]{8}-[0-9a-f-]{27,}$/i.test(v))return{type:"platform_id",confidence:.88};
 const ph=detectPhone(v,region);if(ph&&ph.confidence>=.84)return{type:"phone",confidence:ph.confidence,phone:ph};
 if(/^@[A-Za-z0-9_.]{2,40}$/.test(v))return{type:"username",confidence:.96};
 if(/^\d{5,6}$/.test(v))return{type:"platform_id",confidence:.66};
 if(/^\+?\d[\d\s().-]{6,}$/.test(v))return ph?{type:"phone",confidence:ph.confidence,phone:ph}:{type:"platform_id",confidence:.58};
 if(/^[A-Z][a-z]{2,25}$/.test(v)&&index===0&&total>1)return{type:"display_name",confidence:.68};
 if(/^[A-Za-z0-9._-]{3,40}$/.test(v)&&/[A-Za-z]/.test(v)){
  if(/[A-Z]/.test(v)&&/\d/.test(v)&&v.length>=8&&index===total-1)return{type:"password",confidence:.62};
  return{type:"username",confidence:.78};
 }
 if(/^[\p{L}][\p{L}\s.'’-]{1,70}$/u.test(v)&&/\s/.test(v))return{type:"display_name",confidence:.78};
 if(/^[\p{L}]{2,30}$/u.test(v)&&index===0&&total>1)return{type:"display_name",confidence:.64};
 if(/^[A-Za-z0-9!@#$%^&*()_+=[\]{};:,.?~-]{6,80}$/.test(v)&&/[A-Za-z]/.test(v)&&/[\d!@#$%^&*()_+=[\]{};:,.?~-]/.test(v))return{type:"password",confidence:.58};
 return{type:"extra",confidence:.35};
}
function newRecord(raw,file,line){return{id:state.nextId++,display_name:"",account_name:"",username:"",platform:"",platform_id:"",phone:"",phone_country:"",email:"",password:"",url:"",profile_url:"",other_identifiers:[],extra_fields:{},ml_suggestions:[],ml_analysis:null,raw_text:raw,source_file:file,source_line:line,confidence:[],confidence_avg:0,review_status:"review"};}
function addExtra(r,key,val){if(!val)return;const k=key||"قيمة إضافية";(r.extra_fields[k]||(r.extra_fields[k]=[])).push(val);}
function assign(r,field,value,confidence,sourceLabel=""){
 if(!value)return;
 let confidenceScore=confidence;
 if(field==="phone"){const p=detectPhone(value,$("defaultCountry").value,true);confidenceScore=p?Math.min(confidence,p.confidence):Math.min(confidence,.45);if(r.phone)addExtra(r,"هواتف إضافية",p?p.value:value);else{r.phone=p?p.value:value;r.phone_country=p?p.country:"غير محدد";}}
 else if(field==="url"&&r.url){if(/profile|account|user/i.test(sourceLabel))r.profile_url=value;else addExtra(r,"روابط إضافية",value);}
 else if(field==="url"&&/profile|account|user/i.test(sourceLabel))r.profile_url=value;
 else if(field==="platform_id"&&r.platform_id)r.other_identifiers.push(value);
 else if(["display_name","account_name","username","platform","platform_id","email","password","url","profile_url"].includes(field)){if(r[field])addExtra(r,sourceLabel||field,value);else r[field]=value;}
 else addExtra(r,sourceLabel||field,value);
 r.confidence.push(confidenceScore);
}
function parseChunk(items,file,start,region,columnHints=null){
 const raw=items.map(x=>x.text).join("\n"),r=newRecord(raw,file,start),free=[];
 let labelled=false;
 for(const item of items){
  const raw=item.text.trim(),colon=raw.indexOf(":");
  if(colon>0&&raw.indexOf(":",colon+1)<0&&!/^https?:\/\//i.test(raw)){
   const left=raw.slice(0,colon).trim(),right=raw.slice(colon+1).trim(),known=fieldFromLabel(left);
   const leftEmail=/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(left);
   const leftNumeric=/^\d{5,20}$/.test(left);
   const leftUser=/^[A-Za-z0-9_.-]{3,40}$/.test(left);
   const rightSecret=right.length>=4&&!/\s/.test(right)&&!/^https?:/i.test(right);
   if(!known&&rightSecret&&(leftEmail||leftNumeric||leftUser)){
    labelled=true;
    assign(r,leftEmail?"email":leftNumeric?"platform_id":"username",left,.76,"login");
    assign(r,"password",right,.72,"password");
    continue;
   }
  }
  const p=labeledLine(item.text);
  if(!p){free.push(item);continue;}
  labelled=true;
  if(p.field){
   const pair=p.value.includes(" : ")?p.value.split(" : "):p.value.split(":");
   const loginLabel=["login","username","user","اسم المستخدم","اليوزر"].includes(norm(p.label));
   if(p.field==="username"&&loginLabel&&pair.length===2&&pair[0]&&pair[1]){
    assign(r,"username",pair[0],.92,"username");
    assign(r,"password",pair[1],.78,"password");
    continue;
   }
   assign(r,p.field,p.value,p.field==="phone"?.98:.99,p.label);
   if((p.field==="url"||p.field==="profile_url")&&!r.platform)r.platform=guessPlatform(p.value);
  }else addExtra(r,p.label,p.value);
 }
 for(const item of free){
  const cells=splitLine(item.text);
  if(cells.length===2&&!labelled&&!/^https?:\/\//i.test(cells[0])){
   const a=classify(cells[0],region,0,2),b=classify(cells[1],region,1,2);
   const login=["username","email","phone","platform_id"].includes(a.type);
   const secret=b.type==="password"||(/^[A-Za-z0-9!@#$%^&*()_+=[\]{};:,.?~-]{5,80}$/.test(cells[1]));
   if(login&&secret){assign(r,a.type,cells[0],a.confidence,"login");assign(r,"password",cells[1],.72,"password");continue;}
  }
  cells.forEach((cell,i)=>{
   let m=classify(cell,region,i,cells.length);
   const hint=columnHints&&columnHints[i];
   if(hint==="phone"&&/^\+?[0-9٠-٩۰-۹][0-9٠-٩۰-۹\s().-]{6,}$/.test(cell)){
    const phone=detectPhone(cell,region);
    if(phone)m={type:"phone",confidence:Math.min(.78,Math.max(.62,phone.confidence)),phone};
   }else if(hint==="platform_id"&&/^\d{5,20}$/.test(ascii(cell).replace(/\s/g,""))){
    m={type:"platform_id",confidence:Math.max(.64,m.confidence)};
   }else if(hint==="username"&&/^[A-Za-z0-9_.@-]{3,40}$/.test(cell)&&m.type==="extra"){
    m={type:"username",confidence:.62};
   }else if(hint==="display_name"&&/[\p{L}]/u.test(cell)&&m.type==="extra"){
    m={type:"display_name",confidence:.62};
   }
   if(m.type==="empty")return;
   if(m.type==="phone"&&m.phone){if(r.phone)addExtra(r,"هواتف إضافية",m.phone.value);else{r.phone=m.phone.value;r.phone_country=m.phone.country;}r.confidence.push(m.confidence);return;}
   if(m.type==="url"&&!r.platform)r.platform=guessPlatform(cell);
   if(["display_name","username","platform_id","email","password","url"].includes(m.type)&&!r[m.type]){r[m.type]=cell;r.confidence.push(m.confidence);return;}
   if(m.type==="platform_id"&&r.platform_id)r.other_identifiers.push(cell);else addExtra(r,m.type,cell);
   r.confidence.push(m.confidence);
  });
 }
 return finalizeRecord(r);
}
function finalizeRecord(r){
 r.confidence_avg=r.confidence.length?Math.round(r.confidence.reduce((a,b)=>a+b,0)/r.confidence.length*100):0;
 const keys=["display_name","account_name","username","platform","platform_id","phone","email","password","url","profile_url"];
 if(!keys.some(k=>r[k])&&!Object.keys(r.extra_fields).length)return null;
 r.review_status=r.confidence_avg>=85?"ready":"review";return r;
}

const ML_CONFIDENCE_THRESHOLD=.55;
function setSemanticStatus(mode,message){
 const el=$("mlStatus");if(!el)return;
 el.className="engine-badge "+(mode==="ready"?"ready":mode==="loading"?"loading":"fallback");
 el.textContent=message;
}
function hasRecordValue(record,value,excludeExtraLabel=""){
 if(!value)return false;
 const fields=["display_name","account_name","username","platform","platform_id","phone","email","password","url","profile_url"];
 if(fields.some(field=>record[field]===value))return true;
 if((record.other_identifiers||[]).includes(value))return true;
 return Object.entries(record.extra_fields||{}).some(([label,values])=>
  label!==excludeExtraLabel&&(Array.isArray(values)?values:[values]).includes(value)
 );
}
function clearSourceExtra(record,label,value){
 if(!label||!record.extra_fields||!Array.isArray(record.extra_fields[label]))return;
 record.extra_fields[label]=record.extra_fields[label].filter(item=>item!==value);
 if(!record.extra_fields[label].length)delete record.extra_fields[label];
}
function addMlSuggestion(record,candidate,prediction){
 if(!Array.isArray(record.ml_suggestions))record.ml_suggestions=[];
 if(!record.ml_suggestions.some(item=>item.field===prediction.label&&item.value===candidate.value)){
  record.ml_suggestions.push({field:prediction.label,value:candidate.value,confidence:Math.round(prediction.confidence*100),source_label:candidate.label||"",accepted:false});
 }
 record.review_status="review";
}
function applySemanticPrediction(record,candidate,prediction){
 const value=candidate.value,field=prediction.label,score=prediction.confidence;
 if(!prediction.accepted||score<ML_CONFIDENCE_THRESHOLD||field==="unresolved"){
  addMlSuggestion(record,candidate,{...prediction,accepted:false});return false;
 }
 const primary=["display_name","account_name","username","platform","platform_id","phone","email","password","url","profile_url"];
 const target=field==="website_url"?"url":field;
 if(primary.includes(target)){
  if(record[target]===value){clearSourceExtra(record,candidate.label,value);return false;}
  if(record[target]&&record[target]!==value){addMlSuggestion(record,candidate,prediction);return false;}
  const conflict=primary.find(key=>key!==target&&record[key]===value);
  if(conflict){addMlSuggestion(record,candidate,prediction);return false;}
  if(hasRecordValue(record,value,candidate.label)){clearSourceExtra(record,candidate.label,value);return false;}
  if(target==="phone"){
   const parsed=detectPhone(value,$("defaultCountry").value,true);
   if(!parsed||parsed.confidence<.70){addMlSuggestion(record,candidate,{...prediction,accepted:false});return false;}
   assign(record,"phone",parsed.value,score,"ML");
  }else{
   assign(record,target,value,score,"ML");
   if(field==="website_url"&&record.url===value)addExtra(record,"نوع الرابط","website_url");
  }
  clearSourceExtra(record,candidate.label,value);return true;
 }
 if(hasRecordValue(record,value,candidate.label)){clearSourceExtra(record,candidate.label,value);return false;}
 const names={admin_url:"مسارات الإدارة المقترحة",ip_address:"عناوين IP",port:"منافذ الشبكة",role:"الأدوار والصلاحيات",server:"الخوادم والمضيفون",other:"حقول أخرى",website_url:"روابط المواقع"};
 addExtra(record,names[field]||("اقتراح النموذج: "+field),value);
 record.confidence.push(score);
 clearSourceExtra(record,candidate.label,value);return true;
}
async function enrichRecordsWithSemanticModel(records){
 const api=window.SemanticFieldModel;
 if(!api||!records.length)return {analyzed:0,accepted:0,available:false};
 const work=[];
 try{
  setSemanticStatus("loading","تحميل المصنف الدلالي المحلي…");
  await api.initialize();
  for(const record of records){
   for(const candidate of api.extractCandidates(record.raw_text||"")){
    if(candidate.label&&fieldFromLabel(candidate.label))continue;
    if(candidate.value.length>=2)work.push({record,candidate});
   }
  }
  const predictions=await api.classifyMarkedTexts(work.map(item=>item.candidate.markedText));
  let accepted=0;
  const counts=new Map(),promoted=new Map();
  work.forEach((item,index)=>{
   counts.set(item.record,(counts.get(item.record)||0)+1);
   if(applySemanticPrediction(item.record,item.candidate,predictions[index])){
    accepted++;promoted.set(item.record,(promoted.get(item.record)||0)+1);
   }
  });
  for(const [record,count] of counts){
   finalizeRecord(record);
   record.ml_analysis={candidate_count:count,promoted_count:promoted.get(record)||0,review_count:record.ml_suggestions?.length||0};
   if(record.ml_suggestions?.length)record.review_status="review";
  }
  setSemanticStatus("ready","المصنف الدلالي المحلي جاهز");
  return {analyzed:work.length,accepted,available:true};
 }catch(error){
  console.warn("Local semantic model unavailable; base parser remains active:",error);
  setSemanticStatus("fallback","النموذج غير متاح · التحليل الأساسي مستمر");
  return {analyzed:0,accepted:0,available:false,error:String(error?.message||error)};
 }
}

function detectLineDelimiter(line){
 const options=["|","\t","; ",",",";"];
 let best=null;
 options.forEach(delimiter=>{
  const cells=splitCsvLine(line,delimiter);
  if(cells.length<2||cells.filter(Boolean).length<2)return;
  const score=cells.length+(delimiter==="|"?3:delimiter==="\t"?2:0);
  if(!best||score>best.score)best={delimiter,cells,score};
 });
 return best;
}
function inferTextColumnHints(lines,region){
 const groups=new Map(),lineHints=new Map();
 lines.forEach((line,index)=>{
  if(!line.trim()||labeledLine(line))return;
  const detected=detectLineDelimiter(line);
  if(!detected)return;
  const key=detected.delimiter+"|"+detected.cells.length;
  if(!groups.has(key))groups.set(key,{rows:[],delimiter:detected.delimiter,count:detected.cells.length});
  groups.get(key).rows.push({index,cells:detected.cells});
 });
 groups.forEach(group=>{
  if(group.rows.length<2)return;
  const hints=[];
  for(let column=0;column<group.count;column++){
   const counts=Object.create(null);let nonEmpty=0;
   group.rows.forEach(row=>{
    const value=String(row.cells[column]??"").trim();if(!value)return;
    nonEmpty++;
    const type=classify(value,region,column,group.count).type;
    counts[type]=(counts[type]||0)+1;
   });
   const ranked=Object.entries(counts).sort((a,b)=>b[1]-a[1]);
   const top=ranked[0];
   const supported=["phone","platform_id","username","display_name","email","url","password"];
   if(top&&supported.includes(top[0])&&nonEmpty>=2&&top[1]/nonEmpty>=.65)hints[column]=top[0];
  }
  if(hints.some(Boolean))group.rows.forEach(row=>lineHints.set(row.index,hints));
 });
 return lineHints;
}
function parseText(text,file,region){
 const lines=ascii(text).replace(/^\uFEFF/,"").replace(/\r\n?/g,"\n").split("\n"),records=[];
 const columnHints=inferTextColumnHints(lines,region);
 let chunk=[],start=1;
 const flush=()=>{if(chunk.length){const r=parseChunk(chunk,file,start,region);if(r)records.push(r);chunk=[];}};
 lines.forEach((line,i)=>{
  if(!line.trim()){flush();return;}
  if(!chunk.length)start=i+1;
  const parts=splitLine(line),label=labeledLine(line);
  if(parts.length>1&&!label&&chunk.length===0){const r=parseChunk([{text:line}],file,i+1,region,columnHints.get(i)||null);if(r)records.push(r);return;}
  if(label&&chunk.some(x=>{const prior=labeledLine(x.text);return prior&&prior.field===label.field&&["username","email","account_name","platform_id"].includes(label.field);})){flush();start=i+1;}
  chunk.push({text:line});
  if(!label&&chunk.length===1)flush();
 });
 flush();return records;
}
function parseCsv(text){let rows=[],row=[],field="",quoted=false;for(let i=0;i<text.length;i++){const c=text[i];if(quoted){if(c==='"'){if(text[i+1]==='"'){field+='"';i++;}else quoted=false;}else field+=c;}else if(c==='"'&&!field)quoted=true;else if(c===","){row.push(field);field="";}else if(c==="\n"){row.push(field);rows.push(row);row=[];field="";}else if(c!=="\r")field+=c;}if(field||row.length){row.push(field);rows.push(row);}return rows;}
function headerRow(rows){if(rows.length<2)return false;return rows[0].filter(x=>fieldFromLabel(x)).length>=Math.max(1,Math.ceil(rows[0].length*.35));}
function rowsToRecords(rows,file,region){
 if(!rows||!rows.length)return[];
 const hasHeaders=headerRow(rows),headers=hasHeaders?rows[0].map((x,i)=>String(x||"").trim()||("عمود "+(i+1))):[];
 const data=hasHeaders?rows.slice(1):rows;
 return data.map((row,index)=>{
  if(!row||!row.some(value=>String(value??"").trim()))return null;
  if(!hasHeaders)return parseChunk([{text:row.map(value=>String(value??"")).join(" | ")}],file,index+1,region);
  const raw=row.map(value=>String(value??"")).join(" | ");
  const rec=newRecord(raw,file,index+2);
  headers.forEach((label,col)=>{
   const value=String(row[col]??"").trim();if(!value)return;
   const field=fieldFromLabel(label);
   if(field){
    assign(rec,field,value,field==="phone"?.96:.99,label);
    if((field==="url"||field==="profile_url")&&!rec.platform)rec.platform=guessPlatform(value);
   }else addExtra(rec,label,value);
  });
  return finalizeRecord(rec);
 }).filter(Boolean);
}
async function loadSpreadsheetLibrary(){
 if(window.XLSX)return window.XLSX;
 const sources=["./vendor/xlsx.full.min.js","https://cdn.sheetjs.com/xlsx-0.20.3/package/dist/xlsx.full.min.js"];
 let lastError=null;
 for(const source of sources){
  try{
   await new Promise((resolve,reject)=>{
    const script=document.createElement("script");script.src=source;script.async=true;
    script.onload=resolve;script.onerror=()=>reject(new Error("تعذر تحميل "+source));
    document.head.appendChild(script);
   });
   if(window.XLSX)return window.XLSX;
  }catch(error){lastError=error;}
 }
 throw new Error(lastError?lastError.message:"تعذر تحميل مكتبة Excel.");
}
function jsonToRecords(data,file,region){
 const items=Array.isArray(data)?data:(data&&Array.isArray(data.records)?data.records:[data]);
 return items.map((item,index)=>{
  if(item&&typeof item==="object"&&("raw_text" in item||"confidence_avg" in item||"source_file" in item)){
   const record=newRecord(String(item.raw_text??JSON.stringify(item)),file,index+1),newId=record.id;
   Object.assign(record,item);
   record.id=newId;record.source_file=file;record.source_line=index+1;
   record.other_identifiers=Array.isArray(item.other_identifiers)?item.other_identifiers:[];
   record.extra_fields=item.extra_fields&&typeof item.extra_fields==="object"?item.extra_fields:{};
   record.confidence=Array.isArray(item.confidence)?item.confidence:[Number(item.confidence_avg||0)/100];
   record.confidence_avg=Number(item.confidence_avg)||0;
   record.review_status=item.review_status==="ready"?"ready":"review";
   return record;
  }
  const lines=[];
  if(item&&typeof item==="object")Object.entries(item).forEach(([key,value])=>{
   if(value==null)return;
   const text=typeof value==="object"?JSON.stringify(value):String(value);
   lines.push({text:key+": "+text});
  });
  else lines.push({text:String(item)});
  return parseChunk(lines,file,index+1,region);
 }).filter(Boolean);
}
async function readOne(file){
 const ext=file.name.toLowerCase().split(".").pop(),region=$("defaultCountry").value;let records=[];
 if(ext==="xlsx"||ext==="xls"){
  const XLSX=await loadSpreadsheetLibrary(),workbook=XLSX.read(await file.arrayBuffer(),{type:"array",cellDates:false});
  workbook.SheetNames.forEach(name=>{
   const rows=XLSX.utils.sheet_to_json(workbook.Sheets[name],{header:1,defval:"",raw:false});
   records.push(...rowsToRecords(rows,file.name+" ["+name+"]",region));
  });
  return{records,file:file.name,count:records.length};
 }
 const text=await file.text();
 if(ext==="txt"){
  const rows=text.replace(/^\uFEFF/,"").replace(/\r\n?/g,"\n").split("\n").filter(line=>line.trim()).map(splitLine);
  records=headerRow(rows)?rowsToRecords(rows,file.name,region):parseText(text,file.name,region);
 }
 else if(ext==="csv")records=rowsToRecords(parseCsv(text),file.name,region);
 else if(ext==="json"){records=jsonToRecords(JSON.parse(text),file.name,region);}
 else if(ext==="html"||ext==="htm"){const doc=new DOMParser().parseFromString(text,"text/html"),rows=[...doc.querySelectorAll("table tr")].map(tr=>[...tr.querySelectorAll("th,td")].map(td=>td.textContent.trim())).filter(r=>r.length);records=rows.length?rowsToRecords(rows,file.name,region):parseText(doc.body?.innerText||text.replace(/<[^>]+>/g,"\n"),file.name,region);}
 else throw new Error("الصيغ المدعومة حاليًا: TXT وCSV وJSON وHTML.");
 return{records,file:file.name,count:records.length};
}
function updateStats(){
 const a=state.records,has=k=>a.filter(r=>r[k]).length;
 $("statRecords").textContent=a.length;$("statPhones").textContent=has("phone");$("statAccounts").textContent=a.filter(r=>r.username||r.email||r.account_name).length;$("statPasswords").textContent=has("password");$("statReview").textContent=a.filter(r=>r.review_status!=="ready").length;$("statFiles").textContent=state.files.length;$("workspaceCount").textContent=a.length+" سجل";
 ["exportCsv","exportJson","clearAll","scanDuplicates"].forEach(id=>$(id).disabled=!a.length);
}
function view(name){document.querySelectorAll("[data-view]").forEach(x=>x.classList.toggle("active",x.dataset.view===name));document.querySelectorAll("[data-panel]").forEach(x=>x.classList.toggle("hidden",x.dataset.panel!==name));if(name==="database")renderDb();if(name==="review")renderReview();}
function filteredRecords(){const q=norm($("databaseSearch").value),f=$("fieldFilter").value,s=$("statusFilter").value;return state.records.filter(r=>{if(s==="review"&&r.review_status==="ready")return false;if(s==="ready"&&r.review_status!=="ready")return false;if(f&&!r[f])return false;if(q){const text=norm([r.display_name,r.account_name,r.username,r.platform,r.platform_id,r.phone,r.email,r.password,r.url,r.profile_url,r.raw_text,JSON.stringify(r.extra_fields)].join(" "));if(!text.includes(q))return false;}return true;});}
function cell(v,cls=""){return v?'<span class="'+cls+'">'+esc(v)+'</span>':'<span class="muted">—</span>';}
function renderDb(){
 const list=filteredRecords(),size=Number($("pageSize").value)||50,pages=Math.max(1,Math.ceil(list.length/size));let page=Math.min(Number($("dbPage").value)||1,pages);$("dbPage").value=page;
 const start=(page-1)*size,rows=list.slice(start,start+size);
 $("dbTableBody").innerHTML=rows.map((r,i)=>'<tr><td class="rownum">'+(start+i+1)+'</td><td>'+cell(r.display_name||r.account_name)+'</td><td>'+cell(r.username,"mono")+'</td><td>'+cell(r.platform)+'</td><td>'+cell(r.platform_id,"mono")+'</td><td>'+cell(r.phone,"mono")+'</td><td>'+cell(r.email,"mono")+'</td><td>'+(r.password?($("showPasswords").checked?cell(r.password,"password-value"):'<span class="masked">••••••</span>'):'<span class="muted">—</span>')+'</td><td>'+cell(r.url,"url-cell")+'</td><td><span class="confidence '+(r.confidence_avg>=85?"high":r.confidence_avg>=60?"medium":"low")+'">'+r.confidence_avg+'%</span></td><td><button class="icon-btn" data-detail="'+r.id+'">↗</button></td></tr>').join("");
 $("dbCount").textContent="عرض "+rows.length+" من "+list.length+" سجل";$("pageInfo").textContent=page+" / "+pages;$("prevPage").disabled=page<=1;$("nextPage").disabled=page>=pages;
 $("dbTableBody").querySelectorAll("[data-detail]").forEach(b=>b.addEventListener("click",()=>showDetail(+b.dataset.detail)));
}
function renderReview(){
 const items=state.records.filter(r=>r.review_status!=="ready").slice(0,100);$("reviewCount").textContent=items.length+" سجل يحتاج مراجعة";
 $("reviewList").innerHTML=items.length?items.map(r=>'<article class="review-card"><div class="review-top"><strong>سجل #'+r.id+'</strong><span class="confidence low">'+r.confidence_avg+'% ثقة</span></div>'+(r.ml_suggestions?.length?'<div class="ml-suggestions"><b>اقتراحات النموذج الدلالي</b>'+r.ml_suggestions.map(s=>'<div>'+esc(s.field)+' · '+esc(s.value)+' · '+s.confidence+'%</div>').join("")+'</div>':"")+'<p class="raw-preview">'+esc(r.raw_text)+'</p><div class="review-grid">'+[["display_name","اسم العرض"],["username","اسم المستخدم"],["platform_id","المعرف"],["phone","الهاتف"],["email","البريد"],["password","كلمة المرور"]].map(([k,l])=>'<label>'+l+'<input data-edit="'+k+'" data-id="'+r.id+'" value="'+esc(r[k])+'"></label>').join("")+'</div><div class="review-actions"><button class="btn small" data-approve="'+r.id+'">اعتماد السجل</button><span class="muted">'+esc(r.source_file)+' · سطر '+r.source_line+'</span></div></article>').join(""):'<div class="empty-state"><span>✓</span><h3>لا توجد سجلات معلقة</h3><p>أضف ملفات أو راجع السجلات غير المؤكدة.</p></div>';
 $("reviewList").querySelectorAll("[data-edit]").forEach(el=>el.addEventListener("change",()=>{const r=state.records.find(x=>x.id===+el.dataset.id);if(r){r[el.dataset.edit]=el.value.trim();saveWorkspace();}}));
 $("reviewList").querySelectorAll("[data-approve]").forEach(b=>b.addEventListener("click",()=>{const r=state.records.find(x=>x.id===+b.dataset.approve);if(r)r.review_status="ready";saveWorkspace();updateStats();renderReview();}));
}
function showDetail(id){
 const r=state.records.find(x=>x.id===id);if(!r)return;
 const fields=[["الاسم",r.display_name],["اسم الحساب",r.account_name],["اسم المستخدم",r.username],["المنصة",r.platform],["معرف المنصة",r.platform_id],["الهاتف",r.phone],["بلد الهاتف",r.phone_country],["البريد",r.email],["كلمة المرور",r.password],["الرابط",r.url],["رابط الملف",r.profile_url]];
 $("recordModalBody").innerHTML='<div class="modal-head"><div><span class="eyebrow">تفاصيل السجل</span><h2>السجل #'+r.id+'</h2></div><button class="icon-btn" id="closeRecord">×</button></div><div class="detail-grid">'+fields.map(([k,v])=>'<div><small>'+k+'</small><strong>'+(v?esc(v):"—")+'</strong></div>').join("")+'</div><div class="detail-section"><h3>حقول إضافية</h3><pre>'+esc(JSON.stringify(r.extra_fields,null,2))+'</pre></div><div class="detail-section"><h3>النص الأصلي</h3><pre>'+esc(r.raw_text)+'</pre></div><div class="detail-footer">'+esc(r.source_file)+' · السطر '+r.source_line+' · الثقة '+r.confidence_avg+'%</div>';
 $("recordModal").classList.add("open");$("closeRecord").addEventListener("click",()=>$("recordModal").classList.remove("open"));
}
function download(content,name,type){const url=URL.createObjectURL(new Blob([content],{type})),a=document.createElement("a");a.href=url;a.download=name;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1200);}
function csvExport(){
 const cols=[["display_name","اسم العرض"],["account_name","اسم الحساب"],["username","اسم المستخدم"],["platform","المنصة"],["platform_id","معرف المنصة"],["phone","الهاتف"],["phone_country","بلد الهاتف"],["email","البريد"],["password","كلمة المرور"],["url","الرابط"],["profile_url","رابط الملف"],["other_identifiers","معرفات أخرى"],["extra_fields","حقول إضافية"],["raw_text","النص الأصلي"],["source_file","الملف"],["source_line","السطر"],["confidence_avg","الثقة"]];
 const q=v=>{let s=Array.isArray(v)||typeof v==="object"&&v!==null?JSON.stringify(v):String(v??"");if(/^\s*[=+\-@]/.test(s))s="'"+s;return'"'+s.replace(/"/g,'""')+'"';};
 return"\uFEFF"+[cols.map(x=>q(x[1])).join(","),...state.records.map(r=>cols.map(([k])=>q(r[k])).join(","))].join("\r\n");
}
function recordShape(record){
 const fields=["display_name","account_name","username","platform","platform_id","phone","email","password","url","profile_url"];
 const present=fields.filter(key=>record[key]);
 const extra=Object.keys(record.extra_fields||{}).sort();
 return {key:present.join("+")+(extra.length?"+extra:"+extra.join("," ):""),label:present.map(key=>({
  display_name:"اسم",account_name:"حساب",username:"مستخدم",platform:"منصة",platform_id:"معرف",phone:"هاتف",
  email:"بريد",password:"كلمة مرور",url:"رابط",profile_url:"رابط ملف"
 }[key])).join(" · ")+(extra.length?" · حقول إضافية":"")||"غير مصنف",fields:present,extra};
}
function identityTokens(record){
 const tokens=[];
 [["email",record.email],["phone",record.phone],["platform_id",record.platform_id],["username",record.username]].forEach(([kind,value])=>{
  const normalized=norm(value||"");
  if(normalized.length>=4)tokens.push({kind,value:normalized});
 });
 return tokens;
}
function inspectImportBatch(batch){
 const records=batch.flatMap(item=>item.records||[]);
 const fields=["display_name","account_name","username","platform","platform_id","phone","email","password","url","profile_url"];
 const fieldCounts=Object.fromEntries(fields.map(field=>[field,records.filter(record=>Boolean(record[field])).length]));
 const shapes=new Map();
 records.forEach(record=>{
  const shape=recordShape(record);
  if(!shapes.has(shape.key))shapes.set(shape.key,{...shape,count:0,files:new Set()});
  const entry=shapes.get(shape.key);entry.count++;entry.files.add(record.source_file);
 });
 const identityMap=new Map();
 records.forEach(record=>{
  identityTokens(record).forEach(token=>{
   const key=token.kind+":"+token.value;
   if(!identityMap.has(key))identityMap.set(key,[]);
   identityMap.get(key).push(record);
  });
 });
 const potentialDuplicateGroups=[...identityMap.entries()]
  .filter(([,items])=>items.length>1)
  .map(([key,items])=>({key,items}))
  .filter(group=>new Set(group.items.map(record=>record.id)).size>1);
 const lowConfidence=records.filter(record=>record.confidence_avg<75).slice(0,8);
 return{
  files:batch.map(item=>({name:item.file,count:item.count,error:item.error||""})),
  recordCount:records.length,
  fieldCounts,
  shapes:[...shapes.values()].sort((a,b)=>b.count-a.count).map(shape=>({...shape,files:[...shape.files]})),
  potentialDuplicateGroups,
  lowConfidence,
  needsReview:records.filter(record=>record.review_status!=="ready").length,
  labelledRecords:records.filter(record=>record.raw_text.split("\n").some(line=>labeledLine(line))).length
 };
}
function inspectImportBatchAsync(batch){
 if(typeof Worker==="undefined")return Promise.resolve(inspectImportBatch(batch));
 return new Promise(resolve=>{
  let settled=false;
  let worker;
  const finish=report=>{
   if(settled)return;
   settled=true;
   if(worker)worker.terminate();
   resolve(report);
  };
  try{
   worker=new Worker("./profile-worker.js");
   worker.onerror=()=>finish(inspectImportBatch(batch));
   worker.onmessage=event=>{
    if(event.data&&event.data.ok&&event.data.report)finish(event.data.report);
    else finish(inspectImportBatch(batch));
   };
   const records=batch.flatMap(item=>item.records||[]).map(record=>({
    id:record.id,
    display_name:record.display_name,
    account_name:record.account_name,
    username:record.username,
    platform:record.platform,
    platform_id:record.platform_id,
    phone:record.phone,
    email:record.email,
    password:record.password,
    url:record.url,
    profile_url:record.profile_url,
    extra_fields:record.extra_fields,
    confidence_avg:record.confidence_avg,
    review_status:record.review_status,
    source_file:record.source_file,
    source_line:record.source_line,
    raw_text:record.confidence_avg<75?record.raw_text:""
   }));
   worker.postMessage({
    files:batch.map(item=>({name:item.file,count:item.count,error:item.error||""})),
    records
   });
  }catch(_){finish(inspectImportBatch(batch));}
 });
}
function renderImportPreview(report){
 $("previewSummary").innerHTML=[
  ["السجلات المكتشفة",report.recordCount,"RECORDS"],
  ["قوالب مختلفة",report.shapes.length,"PATTERNS"],
  ["تحتاج مراجعة",report.needsReview,"REVIEW"],
  ["مجموعات تشابه",report.potentialDuplicateGroups.length,"POSSIBLE MATCHES"]
 ].map(([label,value,tag])=>'<article class="preview-metric"><small>'+label+'</small><strong>'+value+'</strong><em>'+tag+'</em></article>').join("");
 $("previewFiles").innerHTML=report.files.map(file=>'<div class="preview-file"><span>'+esc(file.name)+'</span><b>'+ (file.error?'<i class="error-text">'+esc(file.error)+'</i>':file.count+" سجل")+'</b></div>').join("");
 $("previewPatterns").innerHTML=report.shapes.length?report.shapes.map((shape,index)=>'<article class="pattern-card"><div><b>قالب '+(index+1)+'</b><strong>'+shape.count+' سجل</strong></div><p>'+esc(shape.label)+'</p><small>الحقول: '+esc(shape.fields.join("، ")||"لا توجد")+(shape.extra.length?" · إضافي: "+esc(shape.extra.join("، ")):"")+'</small></article>').join(""):'<p class="muted">لم يتم التعرف على قوالب سجلات واضحة.</p>';
 $("previewFields").innerHTML=Object.entries(report.fieldCounts).filter(([,count])=>count>0).map(([field,count])=>'<span class="field-chip"><b>'+esc(field)+'</b>'+count+'</span>').join("")||'<span class="muted">لم يتم استخراج حقول قياسية.</span>';
 $("previewDuplicates").innerHTML=report.potentialDuplicateGroups.length?report.potentialDuplicateGroups.slice(0,8).map(group=>'<div class="preview-file"><span>'+esc(group.key.split(":")[0])+' · '+esc(group.items[0][group.key.split(":")[0]])+'</span><b>'+group.items.length+' سجلات محتملة</b></div>').join(""):'<p class="muted">لم تظهر معرفات مشتركة في عينة المعاينة.</p>';
 $("previewSamples").innerHTML=report.lowConfidence.length?report.lowConfidence.map(record=>'<div class="preview-sample"><span>'+esc(record.source_file)+' · سطر '+record.source_line+'</span><b>'+record.confidence_avg+'%</b><p>'+esc(record.raw_text)+'</p></div>').join(""):'<p class="muted">لم تظهر سجلات منخفضة الثقة ضمن هذا الحد.</p>';
 $("importPreview").classList.remove("hidden");
 $("importPreview").scrollIntoView({behavior:"smooth",block:"start"});
}
async function importFiles(files){
 const arr=[...files];if(!arr.length)return;
 $("progressWrap").classList.remove("hidden");
 $("progressLabel").textContent="فحص بنية الملفات قبل الاستيراد…";
 $("progressBar").style.width="0%";
 state.pendingImports=[];
 for(let i=0;i<arr.length;i++){
  const file=arr[i];
  $("progressLabel").textContent="فحص "+file.name;
  $("progressBar").style.width=Math.round(i/arr.length*100)+"%";
  try{
   const result=await readOne(file);
   if(result.records?.length)await enrichRecordsWithSemanticModel(result.records);
   state.pendingImports.push(result);
  }catch(error){
   state.pendingImports.push({file:file.name,count:0,records:[],error:error.message});
  }
  await new Promise(resolve=>setTimeout(resolve,0));
 }
 $("progressBar").style.width="100%";
 $("progressLabel").textContent="اكتمل الفحص الأولي";
 const report=await inspectImportBatchAsync(state.pendingImports);
 renderImportPreview(report);
 $("confirmImport").disabled=!report.recordCount;
 setTimeout(()=>$("progressWrap").classList.add("hidden"),1000);
 status("اكتمل فحص الملفات. راجع القوالب والحقول قبل اعتماد الاستيراد.","success");
}
async function confirmPendingImport(){
 const valid=state.pendingImports.filter(item=>!item.error&&item.records.length);
 if(!valid.length){status("لا توجد سجلات صالحة للاستيراد.","error");return;}
 let added=0;
 valid.forEach(item=>{
  item.records.forEach(record=>{record.id=state.nextId++;state.records.push(record);});
  state.files.push(item.file);added+=item.records.length;
 });
 await saveWorkspace();
 state.pendingImports=[];
 $("importPreview").classList.add("hidden");
 updateStats();view("database");
 status("تم استيراد "+added+" سجل بعد مراجعة تقرير التحليل الأولي.","success");
}
function cancelPendingImport(){
 state.pendingImports=[];
 $("importPreview").classList.add("hidden");
 $("confirmImport").disabled=true;
 status("تم إلغاء الاستيراد؛ لم تتم إضافة السجلات المفحوصة إلى قاعدة البيانات.","info");
}

async function sampleData(){
 const text=["Username: phantom_77","Password: Demo@12345","Phone: +967 771 234 567","Platform: Telegram","ID: 928371","","سارة أحمد | sara_90 | 8472910 | +966 55 123 4567 | https://instagram.com/sara_90","","Ahmed | ahmed.dev | ahmed@example.test | 777123456","Login: ghost_user : TestPass88","Profile URL: https://example.test/ghost_user"].join("\\n");
 const records=parseText(text,"بيانات تجريبية.txt",$("defaultCountry").value);
 await enrichRecordsWithSemanticModel(records);
 state.pendingImports=[{file:"بيانات تجريبية.txt",count:records.length,records}];
 renderImportPreview(await inspectImportBatchAsync(state.pendingImports));
 $("confirmImport").disabled=!records.length;
 status("تم تجهيز بيانات اصطناعية. راجع تقرير الفحص ثم اعتمد الاستيراد.","success");
}
async function init(){
 $("defaultCountry").innerHTML=regions.map(([v,l])=>'<option value="'+v+'">'+l+'</option>').join("");setPhoneStatus();const restored=await restoreWorkspace();updateStats();if(restored)status("تم استعادة "+restored+" سجل محفوظ تلقائيًا على هذا الجهاز.","success");
 document.querySelectorAll("[data-view]").forEach(b=>b.addEventListener("click",()=>view(b.dataset.view)));
 $("fileInput").addEventListener("change",e=>{importFiles(e.target.files);e.target.value="";});
 $("dropZone").addEventListener("dragover",e=>{e.preventDefault();$("dropZone").classList.add("dragover");});
 $("dropZone").addEventListener("dragleave",()=>$("dropZone").classList.remove("dragover"));
 $("dropZone").addEventListener("drop",e=>{e.preventDefault();$("dropZone").classList.remove("dragover");importFiles(e.dataTransfer.files);});
 $("databaseSearch").addEventListener("input",()=>{$("dbPage").value=1;renderDb();});
 ["fieldFilter","statusFilter","pageSize","showPasswords"].forEach(id=>$(id).addEventListener("change",()=>{$("dbPage").value=1;renderDb();}));
 $("prevPage").addEventListener("click",()=>{$("dbPage").value=Math.max(1,+$("dbPage").value-1);renderDb();});
 $("nextPage").addEventListener("click",()=>{$("dbPage").value=+$("dbPage").value+1;renderDb();});
 $("exportCsv").addEventListener("click",()=>download(csvExport(),"database-export.csv","text/csv;charset=utf-8"));
 $("exportJson").addEventListener("click",()=>download(JSON.stringify({schemaVersion:1,records:state.records},null,2),"database-export.json","application/json"));
 $("clearAll").addEventListener("click",()=>{if(confirm("مسح السجلات من مساحة العمل؟")){state.records=[];state.files=[];state.nextId=1;saveWorkspace();updateStats();renderDb();status("تم مسح مساحة العمل.","info");}});
 $("scanDuplicates").addEventListener("click",showDuplicateReport);
 $("showImport").addEventListener("click",()=>view("import"));$("sampleData").addEventListener("click",sampleData);
 $("confirmImport").addEventListener("click",confirmPendingImport);$("cancelImport").addEventListener("click",cancelPendingImport);
 $("recordModal").addEventListener("click",e=>{if(e.target===$("recordModal"))$("recordModal").classList.remove("open");});
 loadPhoneEngine();
 setSemanticStatus("loading","المصنف الدلالي سيعمل محليًا عند الاستيراد");
}
window.DatabaseAnalyzerEngine=Object.freeze({parseText,parseRows:rowsToRecords,jsonToRecords,inferTextColumnHints,inspectImportBatch,inspectImportBatchAsync,detectPhone,fieldFromLabel,splitLine,guessPlatform,enrichRecordsWithSemanticModel});
document.addEventListener("DOMContentLoaded",init);
})();