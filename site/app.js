"use strict";
const $ = (id) => document.getElementById(id);
const state = { entries: [], manifest: {}, category: "", page: 1, view: "grid", pageSize: 24 };
const controls = ["brand-filter","packaging-filter","country-filter","subtype-filter"];
const fieldFor = {"brand-filter":"brand","packaging-filter":"packaging","country-filter":"country","subtype-filter":"subtype"};
const colors = {"ketchup":"#c72e35","specialty sauce":"#873b92","honey":"#b97a00","mustard":"#a67d0b","mayonnaise":"#716d91","mayo":"#716d91","barbecue":"#85533b","bbq":"#85533b","hot sauce":"#d65825","relish":"#437a45","vinegar":"#776bb1","soy sauce":"#614735","jelly":"#a8457a","salad dressing":"#417f8a","salsa":"#ad4f3b","oil":"#727416","oils":"#727416","chili sauce":"#b71c1c","hoisin":"#543431","sweet & sour":"#9c315b","teriyaki":"#765449","jam & jelly":"#880e4f","syrup":"#88582e","other":"#555555"};
const dateFmt = new Intl.DateTimeFormat("en-US",{year:"numeric",month:"short",day:"numeric",timeZone:"UTC"});
const collator = new Intl.Collator("en",{numeric:true,sensitivity:"base"});
function element(tag, cls, text) {
  const node = document.createElement(tag);
  if(cls) node.className=cls;
  if(text !== undefined) node.textContent=text;
  return node;
}
function colorFor(type) {
  const key = String(type||"").toLowerCase();
  if(colors[key]) return colors[key];
  let hash=0; for(const c of key) hash=(hash*31+c.charCodeAt(0))>>>0;
  return "hsl("+hash%360+" 47% 37%)";
}
function safeString(v) {return String(v??"").trim()}
function display(v,fallback="—"){return safeString(v)||fallback}
function canonicalSubtype(value){
  const subtype=safeString(value);
  return /^(n\s*\/\s*a|standard)$/i.test(subtype)?"Standard":subtype;
}
function dateText(v){
  if(!v) return "Unknown";
  const d=new Date(v);
  return Number.isNaN(+d)?String(v):dateFmt.format(d);
}
function normal(v){return safeString(v).toLocaleLowerCase()}
function archiveCompare(a,b){
  const aN=a.archiveId.match(/\d+$/)?.[0],bN=b.archiveId.match(/\d+$/)?.[0];
  if(aN && bN){
    const byNum=collator.compare(aN,bN);
    if(byNum) return byNum;
  }
  return collator.compare(a.archiveId,b.archiveId);
}
function validRemote(value){
  try{const url=new URL(value);return url.protocol==="https:"||url.protocol==="http:"?url.href:""}catch{return ""}
}
function safeLocal(value){
  return /^photos\/[a-z0-9_-]+\.(?:png|jpe?g|webp|avif|gif)$/i.test(value||"")?value:"";
}
function directImage(url){
  try{return /\.(png|jpe?g|webp|avif|gif)$/i.test(new URL(url).pathname)}catch{return false}
}
function media(entry,side){
  const record=state.manifest[entry.archiveId]||{};
  const original=safeLocal(record[side])||"";
  const preview=safeLocal(record[side+"Preview"])||"";
  const link=validRemote(entry[side+"Link"]);
  return {original,preview,link,source:original||(directImage(link)?link:"")};
}
function photoImage(src,alt,cls){
  const im=element("img",cls);im.src=src;im.alt=alt;im.loading="lazy";im.decoding="async";
  im.addEventListener("error",()=>{im.replaceWith(element("p","no-photo","Photo unavailable"));},{once:true});
  return im;
}
function unique(field){
  return [...new Set(state.entries.map(e=>safeString(e[field])).filter(Boolean))].sort(collator.compare);
}
function fillFilters(){
  for(const id of controls){
    const select=$(id),field=fieldFor[id],old=select.value;
    select.replaceChildren(select.options[0]);
    for(const value of unique(field)){const op=element("option","",value);op.value=value;select.append(op)}
    if([...select.options].some(op=>op.value===old))select.value=old;
  }
}
function renderStats(){
  $("total-stat").textContent=state.entries.length.toLocaleString();
  $("brand-stat").textContent=unique("brand").length.toLocaleString();
  $("type-stat").textContent=unique("type").length.toLocaleString();
  $("country-stat").textContent=unique("country").length.toLocaleString();
}
function renderCategories(){
  const target=$("category-tabs");target.replaceChildren();
  const counts = new Map();
  for(const e of state.entries)counts.set(e.type,(counts.get(e.type)||0)+1);
  for(const [type,count] of [["",state.entries.length],...[...counts.entries()].sort((a,b)=>collator.compare(a[0],b[0]))]){
    const button=element("button","category-tab"+(type===state.category?" active":""));
    button.type="button";button.setAttribute("aria-pressed",String(type===state.category));
    if(type){button.style.setProperty("--type-color",colorFor(type));button.append(element("span","category-dot"))}
    button.append(document.createTextNode(type||"All specimens"),element("span","count",count));
    button.addEventListener("click",()=>{state.category=type;state.page=1;renderCategories();renderResults()});
    target.append(button);
  }
}
function filtered(){
  const words=normal($("search").value).split(/\s+/).filter(Boolean);
  const chosen=controls.map(id=>[fieldFor[id],$(id).value]);
  const found=state.entries.filter(e=>{
    if(state.category && e.type!==state.category)return false;
    if(chosen.some(([field,val])=>val && e[field]!==val))return false;
    const hay=normal([e.archiveId,e.brand,e.name,e.type,e.subtype,e.packaging,e.country,e.collected,e.notes].join(" "));
    return words.every(w=>hay.includes(w));
  });
  switch($("sort").value){
    case "newest":return found.sort((a,b)=>archiveCompare(b,a));
    case "brand":return found.sort((a,b)=>collator.compare(a.brand,b.brand)||archiveCompare(a,b));
    case "recent":return found.sort((a,b)=>collator.compare(b.collected||"",a.collected||"")||archiveCompare(a,b));
    default:return found.sort(archiveCompare);
  }
}
// Colors describe the illustrative liquid, not the archive category label.
const liquidColors = {"ketchup":"#c72524","mustard":"#edc126","mayonnaise":"#fff0d5","mayo":"#fff0d5","bbq":"#753421","barbecue":"#753421","hot sauce":"#e34a21","chili sauce":"#c92b1a","soy sauce":"#3c2119","honey":"#da941e","specialty sauce":"#e4ad79","hoisin":"#50261e","oil":"#e2c75b","oils":"#e2c75b","salad dressing":"#f6eedb","ranch":"#f6eedb","relish":"#719c38","sweet & sour":"#eb8432","teriyaki":"#693b24","vinegar":"#cba969","jam & jelly":"#a32861","jelly":"#a32861","syrup":"#b16b26","salsa":"#d94b29"};
function liquidFor(e){
  const type=normal(e.type), subtype=normal(e.subtype), name=normal(e.name);
  if((type==="oil"||type==="oils")&&/chili|chilli|hot/.test(subtype+" "+name))return "#d96b23";
  if(type==="salad dressing"&&/ranch|caesar/.test(subtype+" "+name))return "#f6eedb";
  return liquidColors[type]||"#e9b177";
}
function addSqueeze(panel, image, e){
  const stage=element("div","specimen-stage");
  stage.style.setProperty("--liquid",liquidFor(e));
  stage.dataset.packaging=normal(e.packaging);
  const motion=element("div","packet-motion");motion.append(image);
  const spill=element("span","sauce-spill");spill.setAttribute("aria-hidden","true");
  spill.append(element("span","sauce-stream"),element("span","sauce-puddle"),element("span","sauce-drop drop-one"),element("span","sauce-drop drop-two"));
  stage.append(spill,motion);panel.append(stage);
  // Fit the animation to the real rendered image, regardless of its proportions.
  function size(){
    if(!image.naturalWidth||!image.naturalHeight)return;
    const w=stage.clientWidth,h=stage.clientHeight;
    const scale=Math.min(w/image.naturalWidth,h/image.naturalHeight,1.5);
    motion.style.width=Math.round(image.naturalWidth*scale)+"px";
    motion.style.height=Math.round(image.naturalHeight*scale)+"px";
    stage.style.setProperty("--spout-x",Math.round((w+image.naturalWidth*scale)/2-9)+"px");
    stage.style.setProperty("--spout-y",Math.round((h+image.naturalHeight*scale)/2-8)+"px");
    stage.classList.add("has-photo");
  }
  image.addEventListener("load",size);if(image.complete)size();
  if(typeof ResizeObserver!=="undefined"){
    // One observer is shared across cards; detached cards are unobserved on render.
    stage._resize=size; galleryResize.observe(stage);
  }
  if(image.complete&&!image.naturalWidth)stage.classList.remove("has-photo");
  image.addEventListener("error",()=>stage.classList.remove("has-photo"));
}
const galleryResize=typeof ResizeObserver!=="undefined"?new ResizeObserver(entries=>{for(const e of entries)e.target._resize?.()}):null;
function specimenCard(e){
  const card=element("button","specimen-card");card.type="button";
  card.style.setProperty("--type-color",colorFor(e.type));
  card.setAttribute("aria-label","View "+e.archiveId+": "+e.brand+" "+e.name);
  const panel=element("div","image-panel");
  const front=media(e,"front"),back=media(e,"back");
  const src=front.source||back.source;
  if(src){addSqueeze(panel,photoImage(src,e.brand+" "+e.name,"original"),e);}
  else panel.append(element("div","no-photo",front.link||back.link?"Photo pending synchronization":"No photo yet"));
  const body=element("div","card-content");
  body.append(element("span","archive-id",e.archiveId),element("span","item-brand",display(e.brand)),element("h3","item-name",display(e.name)));
  const meta=element("div","item-meta");meta.append(element("span","item-type",display(e.type)),element("span","",display(e.packaging)),element("span","item-arrow","↗"));body.append(meta);
  card.append(panel,body);card.addEventListener("click",()=>openDetail(e.archiveId,true));
  return card;
}
function renderResults(){
  const results=filtered();const max=Math.max(1,Math.ceil(results.length/state.pageSize));state.page=Math.min(state.page,max);
  const start=(state.page-1)*state.pageSize,end=Math.min(start+state.pageSize,results.length);
  $("result-count").textContent=results.length===state.entries.length?results.length+" specimen"+(results.length===1?"":"s"):results.length+" of "+state.entries.length+" specimens";
  const target=$("specimens");target.className="specimen-grid"+(state.view==="list"?" list":"");if(galleryResize)for(const stage of target.querySelectorAll(".specimen-stage"))galleryResize.unobserve(stage);target.replaceChildren();
  if(!results.length){const empty=element("div","empty");empty.append(element("strong","","No matching specimens"),element("p","","Try another search or clear your filters."));target.append(empty);}
  else {const fragment=document.createDocumentFragment();for(const e of results.slice(start,end))fragment.append(specimenCard(e));target.append(fragment)}
  $("pagination").hidden=max===1;$("prev-page").disabled=state.page===1;$("next-page").disabled=state.page>=max;$("page-info").textContent=state.page+" / "+max;
}
function updateView(view){state.view=view;$("grid-view").setAttribute("aria-pressed",String(view==="grid"));$("list-view").setAttribute("aria-pressed",String(view==="list"));renderResults()}
function addField(list,label,value,cls){
  const row=element("div","");row.append(element("dt","",label),element("dd",cls,display(value)));list.append(row);
}
let activeId="";
function openDetail(id,writeHash){
  const e=state.entries.find(x=>x.archiveId===id);if(!e)return;
  activeId=id;
  const target=$("detail-content");target.replaceChildren();const layout=element("div","detail-layout");layout.style.setProperty("--type-color",colorFor(e.type));
  const photoColumn=element("div","");const panel=element("div","detail-photo");const tabs=element("div","photo-tabs");const notice=element("p","photo-notice");
  const mediaBySide={front:media(e,"front"),back:media(e,"back")};
  function show(side){
    const m=mediaBySide[side];panel.replaceChildren();notice.textContent="";
    if(m.source) panel.append(photoImage(m.source,e.brand+" "+e.name+" — "+side));
    else panel.append(element("p","no-photo",m.link?"Photo pending synchronization.":"No "+side+" photo recorded."));
    
    for(const button of tabs.children)button.setAttribute("aria-pressed",String(button.dataset.side===side));
  }
  for(const side of ["front","back"]){
    const m=mediaBySide[side];
    if(side==="back"&&!m.source&&!m.link&&!m.preview)continue;
    const btn=element("button","",side==="front"?"Front":"Back");
    btn.type="button";btn.dataset.side=side;btn.addEventListener("click",()=>show(side));tabs.append(btn);
  }
  photoColumn.append(panel,tabs,notice);show("front");
  const detail=element("div","detail-copy");const title=element("h2","",e.name);title.id="detail-title";detail.append(element("span","archive-id",e.archiveId),element("p","item-brand",e.brand),title);
  const list=element("dl","record-fields");
  addField(list,"Sauce type",e.type);addField(list,"Subtype",e.subtype);addField(list,"Packaging",e.packaging);addField(list,"Country",e.country);addField(list,"Notes",safeString(e.notes)||"No notes recorded.","specimen-notes");addField(list,"Date collected",dateText(e.collected));
  detail.append(list);layout.append(photoColumn,detail);target.append(layout);
  const dialog=$("detail"); if(!dialog.open)dialog.showModal();$("close-detail").focus();
  if(writeHash)history.pushState(null,"","#specimen="+encodeURIComponent(id));
}
function closeDetail(){if($("detail").open)$("detail").close();else activeId=""}
function followHash(){
  const m=location.hash.match(/^#specimen=(.+)$/);if(m){try{openDetail(decodeURIComponent(m[1]),false)}catch{}}
  else if($("detail").open)closeDetail();
}
async function initialize(){
  try{
    const [dataRes,manifestRes]=await Promise.all([fetch("data/catalog.json",{cache:"no-cache"}),fetch("photos/manifest.json",{cache:"no-cache"}).catch(()=>null)]);
    if(!dataRes.ok)throw new Error("Inventory unavailable");
    const data=await dataRes.json();
    if(!Array.isArray(data.specimens))throw new Error("Invalid inventory data");
    state.entries=data.specimens.map(e=>({...e,subtype:canonicalSubtype(e.subtype)}));
    if(manifestRes?.ok)try{state.manifest=await manifestRes.json()}catch{}
    $("sync-status").textContent=data.source==="Excel Online"?"Last data change: "+dateText(data.updatedAt):data.source==="Local Excel import"?"Local import: "+dateText(data.updatedAt):"Starter inventory · "+dateText(data.updatedAt);
    renderStats();fillFilters();renderCategories();renderResults();renderLatest();followHash();
  }catch(error){
    $("sync-status").textContent="Inventory could not load";$("sync-status").classList.add("error");$("result-count").textContent="Collection unavailable";
    const empty=element("div","empty");empty.append(element("strong","","Unable to load the collection"),element("p","","Refresh this page, or serve the site through a local web server during development."));$("specimens").replaceChildren(empty);
    console.error(error);
  }
}
function renderLatest(){
  const target=$("latest-specimens");target.replaceChildren();
  for(const e of [...state.entries].sort((a,b)=>collator.compare(b.collected||"",a.collected||"")||archiveCompare(b,a)).slice(0,3)){
    const btn=element("button","fresh-link",e.brand+" · "+e.name);btn.type="button";btn.addEventListener("click",()=>openDetail(e.archiveId,true));target.append(btn);
  }
}
$("roulette").addEventListener("click",()=>{if(state.entries.length)openDetail(state.entries[Math.floor(Math.random()*state.entries.length)].archiveId,true)});
$("search").addEventListener("input",()=>{state.page=1;renderResults()});
for(const id of [...controls,"sort"])$(id).addEventListener("change",()=>{state.page=1;renderResults()});
$("reset").addEventListener("click",()=>{$("search").value="";controls.forEach(id=>$(id).value="");$("sort").value="oldest";state.category="";state.page=1;renderCategories();renderResults()});
$("grid-view").addEventListener("click",()=>updateView("grid"));$("list-view").addEventListener("click",()=>updateView("list"));
$("prev-page").addEventListener("click",()=>{state.page--;renderResults();$("catalog").scrollIntoView()});$("next-page").addEventListener("click",()=>{state.page++;renderResults();$("catalog").scrollIntoView()});
$("close-detail").addEventListener("click",closeDetail);
$("detail").addEventListener("click",event=>{if(event.target===$("detail"))closeDetail()});
$("detail").addEventListener("close",()=>{activeId="";if(location.hash.startsWith("#specimen="))history.replaceState(null,"","#catalog")});
window.addEventListener("hashchange",followHash);
initialize();
