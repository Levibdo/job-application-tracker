"use strict";

const $ = id => document.getElementById(id);
const PAGE = 20;
const MAX_OFFSET = 100000;
const state = {view:"opportunities", offset:0, historyOffset:0, filter:{q:"",work_mode:"",stage:"",due_state:""},
  current:null, opportunity:null, mode:null, stages:null, token:null, busy:false};
const modes = {onsite:"On-site",hybrid:"Hybrid",remote:"Remote",unspecified:"Unspecified"};
const dueLabels = {overdue:"Overdue",today:"Due today",upcoming:"Upcoming",not_scheduled:"Not scheduled",terminal:"Not applicable (terminal)"};
const dueKeys = ["overdue","today","upcoming","not_scheduled"];

async function loadDashboard(){
  $("dashboard-content").hidden=true;
  $("dashboard-date").textContent="Loading local indicators…";
  try {
    const data=await request("/api/dashboard");
    $("metric-total").textContent=data.total_applications;
    $("metric-active").textContent=data.active_applications;
    $("metric-terminal").textContent=data.terminal_applications;
    for(const key of dueKeys) $("due-"+key).textContent=data.due_counts[key];
    $("stage-counts").replaceChildren(...Object.entries(data.stage_counts).map(([stage,count])=>{
      const item=node("div");item.append(node("dt",stage),node("dd",count));return item;
    }));
    $("dashboard-date").textContent="All applications · "+data.as_of+" ("+data.timezone+")";
    $("dashboard-content").hidden=false;
  } catch {
    $("dashboard-date").textContent="Indicators unavailable. Use Refresh indicators to retry.";
    // Never present old counts as current or substitute zeros for an error.
    for(const id of ["metric-total","metric-active","metric-terminal",...dueKeys.map(k=>"due-"+k)])
      $(id).textContent="—";
    $("stage-counts").replaceChildren();
  }
}

function node(tag, text, classes) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = String(text);
  if (classes) el.className = classes;
  return el;
}
function notice(text, kind="info") {
  $("notice").textContent = text;
  $("notice").dataset.kind = kind;
}
class RequestError extends Error {}
async function request(path, method="GET", body) {
  const options = {method, credentials:"same-origin", cache:"no-store", redirect:"error"};
  if (method !== "GET") {
    if (!state.token) throw new RequestError("Refresh the workspace before saving.");
    options.headers = {"Content-Type":"application/json","X-CSRF-Token":state.token};
    options.body = JSON.stringify(body);
  }
  let response;
  try { response = await fetch(path,options); }
  catch { throw new RequestError(method==="GET" ? "Unable to read local records. Refresh to retry." :
    "Save result unknown. Refresh and check the record before trying again."); }
  if (!response.ok) {
    const messages = {403:"Local session rejected. Refresh before retrying.",404:"Record not found. Refresh the list.",
      409:"Conflict: duplicate record or changed recruitment stage. Refresh and review before trying again.",
      422:"Invalid input. Check the fields and dates.",413:"Request is too large. Shorten the notes.",
      503:"Local storage unavailable. Check the application and retry."};
    throw new RequestError(messages[response.status] || "Request failed. Refresh and verify the record.");
  }
  try { return await response.json(); }
  catch { throw new RequestError("Unexpected response. Refresh and verify the record before retrying."); }
}
async function run(task) {
  if (state.busy) return;
  state.busy=true; $("workspace").setAttribute("aria-busy","true");
  const enabled = [...document.querySelectorAll("button, input, select, textarea")].filter(el=>!el.disabled);
  enabled.forEach(el=>el.disabled=true);
  try { await task(); }
  catch(error) { notice(error instanceof RequestError ? error.message : "Unexpected local error. Refresh to recover.", "error"); }
  finally {
    enabled.forEach(el=>{if(el.isConnected) el.disabled=false;});
    state.busy=false; $("workspace").setAttribute("aria-busy","false");
    updateNavigation();
  }
}
function option(value,label=value) {
  const item=node("option",label); item.value=value; return item;
}
function updateNavigation() {
  $("prev").disabled=state.offset===0;
  $("next").disabled=!state.hasNext || state.offset+PAGE>MAX_OFFSET;
  $("history-prev").disabled=state.historyOffset===0;
  $("history-next").disabled=!state.moreHistory || state.historyOffset+PAGE>MAX_OFFSET;
}
async function connect() {
  const session=await request("/api/session");
  state.token=session.csrf_token;
  state.stages=await request("/api/stages");
  const selected=$("stage-filter").value;
  $("stage-filter").replaceChildren(option("","All stages"),...Object.keys(state.stages).map(value=>option(value)));
  $("stage-filter").value=selected;
}
function syncView() {
  const apps=state.view==="applications";
  $("op-view").setAttribute("aria-pressed",String(!apps));
  $("app-view").setAttribute("aria-pressed",String(apps));
  $("list-heading").textContent=apps?"Applications":"Opportunities";
  $("list-caption").textContent=apps?"Submitted applications and current recruitment stages.":"Saved roles and their application status.";
  $("stage-filter-wrap").hidden=!apps;
  $("due-filter-wrap").hidden=!apps;
}
function activeRecord(r) {
  return state.current && ((state.view==="opportunities" && state.mode==="op" && r.id===state.current.id) ||
    (state.view==="applications" && state.mode==="app" && r.id===state.current.id));
}
function recordButton(r) {
  const btn=node("button",undefined,"record"); btn.type="button";
  btn.dataset.recordId=String(r.id);
  btn.setAttribute("aria-current",String(Boolean(activeRecord(r))));
  const header=node("span",undefined,"record-head");
  header.append(node("strong",r.title));
  const stage=state.view==="applications"?r.stage:(r.application_id===null?"Not applied":"Application recorded");
  header.append(node("span",stage,"tag"+(stage==="Not applied"?" unsubmitted":"")));
  btn.append(header,node("span",r.company,"record-company"));
  const meta=node("span",undefined,"record-meta");
  meta.append(node("span",modes[r.work_mode] || r.work_mode));
  if(state.view==="opportunities" && r.location) meta.append(node("span",r.location));
  if(state.view==="applications"){
    meta.append(node("span","Applied: "+r.applied_date),node("span","Follow-up: "+(r.next_follow_up_date||"Not scheduled")),
      node("span",dueLabels[r.due_state]||"Unavailable","due-label "+(dueKeys.includes(r.due_state)?r.due_state:"")));
  }
  btn.append(meta);
  btn.addEventListener("click",()=>run(async()=>{
    notice("Loading record…");
    if(state.view==="opportunities") await openOpportunity(r.id);
    else await openApplication(r.id);
    markSelection(); notice("Record loaded.");
    $("detail-heading").focus();
  }));
  return btn;
}
function markSelection(){
  for(const el of $("records").querySelectorAll("[data-record-id]"))
    el.setAttribute("aria-current",String(Boolean(activeRecord({id:Number(el.dataset.recordId)}))));
}
async function loadList(){
  state.hasNext=false;
  $("records").replaceChildren(node("p","Loading records…","empty"));
  $("page-label").textContent="Loading";
  const params=new URLSearchParams({limit:String(PAGE+1),offset:String(state.offset)});
  for(const name of ["q","work_mode","stage","due_state"])
    if(state.filter[name] && (!["stage","due_state"].includes(name) || state.view==="applications")) params.set(name,state.filter[name]);
  let rows;
  try { rows=await request("/api/"+state.view+"?"+params); }
  catch(error) {
    $("records").replaceChildren(node("p","Unable to load records. Use Refresh.","empty"));
    $("page-label").textContent="Records unavailable";
    throw error;
  }
  state.hasNext=rows.length>PAGE;
  const visible=rows.slice(0,PAGE);
  $("records").replaceChildren(...visible.map(recordButton));
  if(!visible.length) $("records").append(node("p",state.offset?"No records on this page.":"No matching records. Add an opportunity or change your filters.","empty"));
  $("page-label").textContent=visible.length?"Showing "+(state.offset+1)+"–"+(state.offset+visible.length):"No records on this page";
  if(state.view==="applications" && visible.length) $("page-label").textContent+=" · As of "+visible[0].due_as_of;
}
function resetDetail(){
  state.current=null;state.opportunity=null;state.mode=null;state.historyOffset=0;state.moreHistory=false;
  $("op-editor").hidden=true;$("app-editor").hidden=true;
  $("detail-heading").textContent="Record details";
  $("detail-summary").textContent="Choose an opportunity or application to view and edit it.";
}
function opForm(r){
  resetDetail();
  state.mode="op";state.current=r;
  $("detail-heading").textContent=r?"Edit opportunity":"New opportunity";
  $("detail-summary").textContent=r?r.company+" — "+r.title:"Save a role before registering an application.";
  $("op-editor").hidden=false;$("op-form").reset();
  if(r) for(const input of $("op-form").elements) if(input.name) input.value=r[input.name]??"";
  $("op-action").hidden=!r;
  if(r){
    $("op-status").textContent=r.application_id===null?"No application recorded for this opportunity.":"An application has already been recorded.";
    $("application-action").textContent=r.application_id===null?"Register application":"Open application";
  }
}
async function openOpportunity(id){opForm(await request("/api/opportunities/"+id));}
function appForm(r,op){
  resetDetail();state.mode="app";state.current=r;state.opportunity=op;state.historyOffset=0;
  $("detail-heading").textContent=r?"Edit application":"Register application";
  $("detail-summary").textContent=op.company+" — "+op.title;
  $("app-editor").hidden=false;$("app-form").reset();$("transition-form").reset();
  $("stage-display").hidden=!r;$("workflow").hidden=!r;
  if(!r)return;
  for(const input of $("app-form").elements) if(input.name) input.value=r[input.name]??"";
  $("current-stage").textContent=r.stage;
  const targets=state.stages[r.stage]||[];
  $("terminal-note").hidden=targets.length!==0;
  $("transition-form").hidden=targets.length===0;
  $("target-stage").replaceChildren(option("","Select next stage"),...targets.map(value=>option(value)));
  $("history").replaceChildren();
}
async function openApplication(id){
  const r=await request("/api/applications/"+id);
  appForm(r,r);
  await loadHistory();
}
async function loadHistory(){
  if(!state.current || state.mode!=="app")return;
  const events=await request("/api/applications/"+state.current.id+"/history?limit="+(PAGE+1)+"&offset="+state.historyOffset);
  const shown=events.slice(0,PAGE); state.moreHistory=events.length>PAGE;
  $("history").replaceChildren(...shown.map(event=>{
    const li=node("li");li.append(node("strong",event.from_stage?event.from_stage+" → "+event.to_stage:"Initial: "+event.to_stage));
    const time=node("time",event.occurred_at.replace("T"," ").replace("+00:00"," UTC"));
    time.dateTime=event.occurred_at;li.append(time);
    if(event.reason)li.append(node("p",event.reason));return li;
  }));
  $("history-page").textContent=shown.length?"Events "+(state.historyOffset+1)+"–"+(state.historyOffset+shown.length):"No events on this page";
}
function formData(form){
  // Read named controls explicitly, including those temporarily disabled by run().
  return Object.fromEntries([...form.elements].filter(el=>el.name).map(el=>[el.name,el.value.trim()]));
}
async function refreshAfterSave(message,action){
  try{ await loadDashboard(); await action(); await loadList(); markSelection(); notice(message,"success"); }
  catch{ notice(message+" Refresh to reload the records.","error"); }
}
async function switchView(view){
  state.view=view;state.offset=0;state.filter.stage="";state.filter.due_state="";$("stage-filter").value="";$("due-filter").value="";
  syncView();resetDetail();await loadDashboard();await loadList();notice("Records loaded.");
}
$("op-view").addEventListener("click",()=>run(()=>switchView("opportunities")));
$("app-view").addEventListener("click",()=>run(()=>switchView("applications")));
$("new-op").addEventListener("click",()=>run(async()=>{if(state.view!=="opportunities")await switchView("opportunities");opForm(null);markSelection();notice("Enter opportunity details.");$("detail-heading").focus();}));
$("filters").addEventListener("submit",event=>{
  event.preventDefault();if(state.busy)return;
  state.filter=formData(event.currentTarget);state.offset=0;
  run(async()=>{await loadDashboard();await loadList();notice("Filters applied.");});
});
$("refresh").addEventListener("click",()=>run(async()=>{
  notice("Refreshing…");await connect();await loadDashboard();await loadList();
  if(state.current && state.mode==="op") await openOpportunity(state.current.id);
  else if(state.current && state.mode==="app") await openApplication(state.current.id);
  markSelection();notice("Records refreshed.");
}));
$("prev").addEventListener("click",()=>run(async()=>{state.offset=Math.max(0,state.offset-PAGE);await loadList();notice("Records loaded.");}));
$("next").addEventListener("click",()=>run(async()=>{if(state.hasNext && state.offset+PAGE<=MAX_OFFSET)state.offset+=PAGE;await loadList();notice("Records loaded.");}));
$("op-form").addEventListener("submit",event=>{
  event.preventDefault();if(state.busy)return;
  const data=formData(event.currentTarget);data.source_url=data.source_url||null;
  run(async()=>{
    const r=await request("/api/opportunities"+(state.current?"/"+state.current.id:""),state.current?"PATCH":"POST",data);
    await refreshAfterSave("Opportunity saved.",async()=>opForm(r));
  });
});
$("application-action").addEventListener("click",()=>run(async()=>{
  const r=state.current;if(!r || state.mode!=="op") return;
  if(r.application_id===null) appForm(null,r);else await openApplication(r.application_id);
  markSelection();$("detail-heading").focus();notice("Application form ready.");
}));
$("app-form").addEventListener("submit",event=>{
  event.preventDefault();if(state.busy)return;
  const data=formData(event.currentTarget);data.next_follow_up_date=data.next_follow_up_date||null;
  run(async()=>{
    if(!state.current)data.opportunity_id=state.opportunity.id;
    const r=await request("/api/applications"+(state.current?"/"+state.current.id:""),state.current?"PATCH":"POST",data);
    await refreshAfterSave("Application saved.",async()=>{appForm(r,r);await loadHistory();});
  });
});
$("transition-form").addEventListener("submit",event=>{
  event.preventDefault();if(state.busy)return;
  const data=formData(event.currentTarget);data.reason=data.reason||null;
  run(async()=>{
    data.expected_stage=state.current.stage;data.expected_event_id=state.current.current_event_id;
    const r=await request("/api/applications/"+state.current.id+"/transitions","POST",data);
    await refreshAfterSave("Transition recorded.",async()=>{appForm(r,r);await loadHistory();});
  });
});
$("history-prev").addEventListener("click",()=>run(async()=>{state.historyOffset=Math.max(0,state.historyOffset-PAGE);await loadHistory();}));
$("history-next").addEventListener("click",()=>run(async()=>{if(state.moreHistory && state.historyOffset+PAGE<=MAX_OFFSET)state.historyOffset+=PAGE;await loadHistory();}));
$("dashboard-refresh").addEventListener("click",()=>run(async()=>{await loadDashboard();await loadList();}));
for(const button of document.querySelectorAll("[data-due]"))
  button.addEventListener("click",()=>run(async()=>{
    state.view="applications";state.offset=0;state.filter={q:"",work_mode:"",stage:"",due_state:button.dataset.due};
    $("filters").reset();$("due-filter").value=button.dataset.due;
    syncView();resetDetail();await loadDashboard();await loadList();notice("Filters applied.");
    $("list-heading").scrollIntoView({block:"nearest"});
  }));
run(async()=>{await connect();await loadDashboard();await loadList();notice("Local database connected.","success");});
