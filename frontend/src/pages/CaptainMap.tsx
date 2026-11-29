import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, ApiError } from "../api";
import { useTitle } from "../useTitle";
import TrainingReplay, { type TrainingResult } from "./TrainingReplay";

type Point = [number, number];
type Delivery = "sent" | "queued" | "failed" | "skipped";
type Escalation = "reminded" | "captainAlerted";
type Status = "SAFE" | "HELP" | "NO_REPLY" | "AWAY" | "UNCLEAR" | "NOT_CHECKED_IN";
type Home = { id: number; address: string; lat: number | null; lng: number | null; status: Status; checkinId: number | null; reply: string | null; parsedBy: string | null; needs: string[]; priority: boolean; notes?: string | null; delivery?: Delivery | null; escalation?: Escalation | null; repliedAt?: string | null };
type Fire = { id: string; number: string | null; name: string; status: string; size: number | null; lat: number; lng: number; distanceKm: number };
type Polygon = { type: "Polygon"; coordinates: number[][][] } | { type: "MultiPolygon"; coordinates: number[][][][] };
type Flag = { id: number; kind: string; text: string; reportedBy: string | null };
const flagLabels: Record<string, string> = {other_household_at_risk:"Neighbour may need help", pet_left_behind:"Pet left behind", mobility_need:"Mobility need", other:"Other"};
type Snapshot = { group: {id: number; name: string; role?: "captain" | "subcaptain"}; center: Point | null; households: Home[]; counts: Record<Status, number>; event: {id: number; source: string; startedAt: string} | null; orderPolygon: Polygon | null; flags?: Flag[] };
type Feed = { state: "available" | "unavailable" | "no_location"; fires: Fire[]; fetchedAt: string | null };
const statuses: Status[] = ["SAFE", "HELP", "NO_REPLY", "AWAY", "UNCLEAR", "NOT_CHECKED_IN"];
const labels: Record<Status, string> = {SAFE:"Safe", HELP:"Need help", NO_REPLY:"No reply", AWAY:"Away", UNCLEAR:"Unclear", NOT_CHECKED_IN:"Not checked in"};
const symbols: Record<Status, string> = {SAFE:"✓", HELP:"!", NO_REPLY:"…", AWAY:"↗", UNCLEAR:"?", NOT_CHECKED_IN:"–"};
const width=720, height=440;
const minZoom=4, maxZoom=17;
/** Pointer movement (in screen pixels) before a press counts as a drag rather than a click. */
const dragThreshold=4;
function project(lat: number, lng: number, zoom: number): Point {
  const scale=256*2**zoom;
  const sin=Math.sin(Math.max(-85, Math.min(85,lat))*Math.PI/180);
  return [(lng+180)/360*scale, (0.5-Math.log((1+sin)/(1-sin))/(4*Math.PI))*scale];
}
function unproject(x: number,y: number,z: number): Point {
  const scale=256*2**z;
  return [Math.atan(Math.sinh(Math.PI*(1-2*y/scale)))*180/Math.PI,x/scale*360-180];
}
function StatusLabel({status}:{status:Status}) {return <span className={`cm-status cm-${status}`}><span aria-hidden="true">{symbols[status]}</span> {labels[status]}</span>}
const clock=(iso:string)=>new Date(iso).toLocaleTimeString([], {hour:"numeric", minute:"2-digit"});
/** A household's status, but a text that never arrived is shown as that, not as "No reply". */
function HomeStatus({home}:{home:Home}) {
  if(home.status==="NO_REPLY"&&home.delivery==="failed") return <span className="cm-status cm-NO_REPLY cm-undelivered"><span aria-hidden="true">✕</span> Text failed</span>;
  if(home.status==="NO_REPLY"&&home.delivery==="skipped") return <span className="cm-status cm-NO_REPLY cm-undelivered"><span aria-hidden="true">✕</span> Not texted</span>;
  return <StatusLabel status={home.status}/>;
}
/** Why the captain should act: the text failed, they opted out, or it has been escalated. */
function HomeNotes({home}:{home:Home}) {
  const waiting=home.status==="NO_REPLY"||home.status==="UNCLEAR";
  return <>
    {home.status==="NO_REPLY"&&home.delivery==="failed"&&<p className="cm-caption cm-alert-note">The check-in text couldn't be delivered. Call them.</p>}
    {home.status==="NO_REPLY"&&home.delivery==="skipped"&&<p className="cm-caption cm-alert-note">They've opted out of texts (replied STOP). Call them.</p>}
    {waiting&&home.escalation==="reminded"&&<p className="cm-caption">Reminder sent</p>}
    {waiting&&home.escalation==="captainAlerted"&&<p className="cm-caption cm-alert-note">No answer after the reminder: you were alerted</p>}
    {home.repliedAt&&<p className="cm-caption">Replied {clock(home.repliedAt)}</p>}
  </>;
}

function MapView({data, fires, selected, onSelect, trainingEndpoint}:{data:Snapshot; fires:Fire[]; selected:number|null; onSelect:(id:number)=>void; trainingEndpoint:string}) {
  const [view,setView]=useState<Point|null>(null);
  const [zoom,setZoom]=useState(12);
  const [tiles,setTiles]=useState(true);
  const [tileFailed,setTileFailed]=useState(false);
  const [dragging,setDragging]=useState(false);
  const [training,setTraining]=useState<TrainingResult|null>(null);
  const [minute,setMinute]=useState(0);
  const svgRef=useRef<SVGSVGElement>(null);
  // Where a drag started: pointer position, map centre in pixels, and whether it has moved enough to count.
  const drag=useRef<{id:number;x:number;y:number;cx:number;cy:number;moved:boolean}|null>(null);
  const justDragged=useRef(false);
  const center: Point|null=view ?? data.center ?? (training ? [training.start[1],training.start[0]] : null);
  const centerPx=center ? project(...center,zoom) : null;
  // Scroll to zoom, keeping the point under the cursor in place. Added by hand because React's
  // onWheel is passive, so it can't stop the page from scrolling.
  useEffect(()=>{
    const svg=svgRef.current;
    if(!svg||!centerPx) return;
    const onWheel=(e:WheelEvent)=>{
      e.preventDefault();
      const next=Math.max(minZoom,Math.min(maxZoom,zoom+(e.deltaY<0?1:-1)));
      if(next===zoom) return;
      const rect=svg.getBoundingClientRect(), k=width/(rect.width||width);
      const mx=(e.clientX-rect.left)*k-width/2, my=(e.clientY-rect.top)*k-height/2;
      const under=unproject(centerPx[0]+mx,centerPx[1]+my,zoom);
      const [ux,uy]=project(...under,next);
      setView(unproject(ux-mx,uy-my,next));
      setZoom(next);
    };
    svg.addEventListener("wheel",onWheel,{passive:false});
    return()=>svg.removeEventListener("wheel",onWheel);
  },[zoom,centerPx?.[0],centerPx?.[1]]);
  function updateTraining(result: TrainingResult | null) {
    setTraining(result);
    setMinute(0);
    if (result) {
      const points=[result.start,result.destination,...result.ignitions,...(result.route?.coordinates??[]),
        ...result.fireCells.flatMap(cell=>cell.geometry.coordinates[0])];
      const projected=points.map(([lng,lat])=>project(lat,lng,0));
      const xs=projected.map(([x])=>x), ys=projected.map(([,y])=>y);
      const x0=Math.min(...xs), x1=Math.max(...xs), y0=Math.min(...ys), y1=Math.max(...ys);
      const scale=Math.min((width-80)/(x1-x0),(height-80)/(y1-y0));
      setView(unproject((x0+x1)/2,(y0+y1)/2,0));
      setZoom(Math.max(minZoom,Math.min(maxZoom,Math.floor(Math.log2(scale)))));
    } else if (training) {
      setView(null);
      setZoom(12);
    }
  }
  const replayPanel=<TrainingReplay endpoint={trainingEndpoint} onResult={updateTraining}/>;
  if (!center) return <>{replayPanel}<div className="cm-empty">No geocoded household addresses yet. The map will appear once locations are available.</div></>;
  const [cx,cy]=project(...center,zoom), left=cx-width/2, top=cy-height/2;
  const xy=(lat:number,lng:number):Point=>{const [x,y]=project(lat,lng,zoom);return [x-left,y-top]};
  const ringPath=(ring:number[][])=>ring.map(([lng,lat],j)=>`${j?"L":"M"}${xy(lat,lng).join(" ")}`).join(" ")+" Z";
  const tileList: {x:number;y:number;url:string}[]=[];
  const max=2**zoom;
  for(let x=Math.floor(left/256);x<=Math.floor((left+width)/256);x++) for(let y=Math.floor(top/256);y<=Math.floor((top+height)/256);y++) {
    if(y>=0 && y<max) tileList.push({x:x*256-left,y:y*256-top,url:`https://tile.openstreetmap.org/${zoom}/${(x%max+max)%max}/${y}.png`});
  }
  const polygons=data.orderPolygon ? (data.orderPolygon.type==="Polygon"?[data.orderPolygon.coordinates]:data.orderPolygon.coordinates):[];
  const pan=(dx:number,dy:number)=>setView(unproject(cx+dx,cy+dy,zoom));
  // Drag to move the map, with a mouse or a finger. Screen pixels are scaled to map units,
  // because the SVG is drawn smaller than 720 px wide on phones.
  const scale=()=>{const w=svgRef.current?.getBoundingClientRect().width;return w?width/w:1};
  const onPointerDown=(e:React.PointerEvent<SVGSVGElement>)=>{
    if(e.button!==0) return;
    drag.current={id:e.pointerId,x:e.clientX,y:e.clientY,cx,cy,moved:false};
  };
  const onPointerMove=(e:React.PointerEvent<SVGSVGElement>)=>{
    const d=drag.current;
    if(!d||d.id!==e.pointerId) return;
    const dx=e.clientX-d.x, dy=e.clientY-d.y;
    if(!d.moved){
      if(Math.hypot(dx,dy)<dragThreshold) return;
      d.moved=true;setDragging(true);
      e.currentTarget.setPointerCapture?.(e.pointerId);
    }
    const k=scale();
    setView(unproject(d.cx-dx*k,d.cy-dy*k,zoom));
  };
  const endDrag=(e:React.PointerEvent<SVGSVGElement>)=>{
    const d=drag.current;
    if(!d||d.id!==e.pointerId) return;
    justDragged.current=d.moved;  // so releasing a drag over a marker doesn't select it
    drag.current=null;setDragging(false);
  };
  return <>
    {replayPanel}
    {training && <div className="cm-training-result">
      <label>Replay minute: {minute}
        <input type="range" min={0} max={training.durationMinutes} value={minute} onChange={e=>setMinute(Number(e.target.value))}/>
      </label>
      <p className="cm-caption">Orange shading: simulated fire spread. Purple pins: current location and designated spot.</p>
      <p className="cm-caption">{training.travelMinutes === null
        ? "No modeled route found to the designated spot."
        : `Purple dashed line: simulated grid route · ${training.travelMinutes.toFixed(1)} min travel time.`}</p>
    </div>}
    <div className="cm-map-controls" aria-label="Map controls">
      <button className="button outline" onClick={()=>setZoom(z=>Math.min(maxZoom,z+1))} aria-label="Zoom in">+</button>
      <button className="button outline" onClick={()=>setZoom(z=>Math.max(minZoom,z-1))} aria-label="Zoom out">−</button>
      <button className="button outline" onClick={()=>pan(-150,0)} aria-label="Pan west">←</button>
      <button className="button outline" onClick={()=>pan(150,0)} aria-label="Pan east">→</button>
      <button className="button outline" onClick={()=>pan(0,-150)} aria-label="Pan north">↑</button>
      <button className="button outline" onClick={()=>pan(0,150)} aria-label="Pan south">↓</button>
      <button className="button outline" disabled={!data.center} onClick={()=>{setView(null);setZoom(12)}}>Homes</button>
      {fires[0] && <button className="button outline" onClick={()=>{setView([fires[0].lat,fires[0].lng]);setZoom(10)}}>Nearest fire</button>}
      <button className="button outline" aria-pressed={tiles} onClick={()=>{setTiles(t=>!t);setTileFailed(false)}}>{tiles?"Hide streets":"Show streets"}</button>
    </div>
    <svg ref={svgRef} className={`cm-map cm-draggable${dragging?" cm-dragging":""}`} viewBox={`0 0 ${width} ${height}`} role="group"
      aria-label="Map of registered home addresses and reported fire locations. Drag to move, scroll to zoom, or use the buttons above."
      onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={endDrag} onPointerCancel={endDrag}
      onClickCapture={e=>{if(justDragged.current){justDragged.current=false;e.stopPropagation()}}}>
      <rect width={width} height={height} className="cm-map-bg"/>
      {tiles && tileList.map(t=><image key={t.url} href={t.url} x={t.x} y={t.y} width={256} height={256} onError={()=>setTileFailed(true)}/>)}
      {training && <g role="img" aria-label="Training replay overlay" className="cm-training-overlay">
        <path aria-label="Simulated fire spread" className="cm-training-fire" d={training.fireCells.filter(cell=>cell.arrivalMinute<=minute).map(cell=>ringPath(cell.geometry.coordinates[0])).join(" ")}/>
        {training.ignitions.map(([lng,lat],i)=>{const [x,y]=xy(lat,lng);return <circle key={i} className="cm-training-fire" cx={x} cy={y} r={4}><title>Simulated ignition site {i+1}</title></circle>})}
        {training.route && <polyline aria-label="Simulated grid route" className="cm-training-route" points={training.route.coordinates.map(([lng,lat])=>xy(lat,lng).join(",")).join(" ")}/>}
        {[training.start,training.destination].map(([lng,lat],i)=>{const [x,y]=xy(lat,lng);return <circle key={i} className="cm-training-pin" cx={x} cy={y} r={6}><title>{i===0?"Current location":"Designated evacuation spot"}</title></circle>})}
      </g>}
      {polygons.map((poly,i)=><path key={i} className="cm-order" fillRule="evenodd" d={poly.map(ringPath).join(" ")}/>)}
      {fires.map(f=>{const [x,y]=xy(f.lat,f.lng);return <g key={f.id} className="cm-fire" transform={`translate(${x} ${y})`}><title>{f.name}: {f.status}</title><path d="M0 -11 L10 9 H-10 Z"/><text y={5} textAnchor="middle">!</text></g>})}
      {data.households.filter(h=>h.lat!==null&&h.lng!==null).map(h=>{const [x,y]=xy(h.lat!,h.lng!);return <g key={h.id} transform={`translate(${x} ${y})`} className={`cm-marker cm-${h.status}`} role="button" tabIndex={x>=0&&x<=width&&y>=0&&y<=height?0:-1} aria-label={`${h.address}: ${labels[h.status]}`} onClick={()=>onSelect(h.id)} onKeyDown={e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();onSelect(h.id)}}}><title>{h.address}: {labels[h.status]}</title>{(h.priority||selected===h.id)&&<circle r={selected===h.id?17:15} className="cm-ring"/>}<circle r={11} className="cm-dot"/><text y={4} textAnchor="middle">{symbols[h.status]}</text></g>})}
    </svg>
    <p className="cm-caption">{tiles?<>Map tiles © <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap contributors</a>. </>:"Coordinate view; streets hidden. "}{tileFailed&&"Some map tiles are unavailable. "}Drag the map to move it and scroll to zoom. Markers show registered homes, not live resident locations. Fire triangles are reported points, not perimeters.</p>
  </>;
}

export default function CaptainMap(){
  useTitle("Captain dashboard");
  const {id}=useParams();
  const [data,setData]=useState<Snapshot|null>(null),[feed,setFeed]=useState<Feed|null>(null);
  const [error,setError]=useState(""),[lastUpdate,setLastUpdate]=useState<string|null>(null),[selected,setSelected]=useState<number|null>(null);
  const [busy,setBusy]=useState(false),[actionError,setActionError]=useState("");
  const path=`/api/groups/${id}/map`;
  useEffect(()=>{
    let alive=true, running=false;setData(null);setError("");setLastUpdate(null);setSelected(null);
    async function refresh(){if(running)return;running=true;try{const next=await api<Snapshot>(path);if(alive){setData(next);setError("");setLastUpdate(new Date().toLocaleTimeString())}}catch(e){if(alive){if(e instanceof ApiError&&(e.status===401||e.status===404)){setData(null);setLastUpdate(null)}setError("Household data could not be refreshed. Check your login and connection.")}}finally{running=false}}
    void refresh();const timer=window.setInterval(refresh,5000);return()=>{alive=false;window.clearInterval(timer)};
  },[path]);
  useEffect(()=>{
    let alive=true,running=false;setFeed(null);
    async function refresh(){if(running)return;running=true;try{const next=await api<Feed>(`${path}/fires`);if(alive)setFeed(next)}catch{if(alive)setFeed({state:"unavailable",fires:[],fetchedAt:null})}finally{running=false}}
    void refresh();const timer=window.setInterval(refresh,60000);return()=>{alive=false;window.clearInterval(timer)};
  },[path,Boolean(data?.center)]);
  async function action(endpoint:string, message:string, body?:unknown){
    if(busy||!window.confirm(message))return;setBusy(true);setActionError("");
    try{await api(endpoint,"POST",body??{});setData(await api<Snapshot>(path));setLastUpdate(new Date().toLocaleTimeString())}catch(e){setActionError(e instanceof Error?e.message:"Action failed. Try again.")}finally{setBusy(false)}
  }
  const nearest=feed?.fires[0], home=data?.households.find(h=>h.id===selected);
  return <main className="wrap workspace cm-page">
    <Link to="/groups" className="cm-back">← My groups</Link>
    <p className="eyebrow">Captain workspace</p>
    <div className="cm-heading"><div><h1>{data?.group.name ?? "Your neighbourhood."}</h1><p className="muted">Check on your neighbours. Know who still needs help.</p>{data?.group.role==="subcaptain"&&<p className="badge badge-sub">You're helping as a sub-captain</p>}{data?.group.name.startsWith("Demo —") && <p className="cm-caption">Demonstration only: generated households, locations and replies. Wildfire feed, when available, is real reference data.</p>}</div>{data&&<div>{data.event?<button className="button outline" disabled={busy||Boolean(error)} onClick={()=>action(`/api/events/${data.event!.id}/all-clear`,"End this check-in? This does not cancel official evacuation orders.")}>End check-in</button>:<button className="button primary" disabled={busy||Boolean(error)||!data.households.length} onClick={()=>action(`/api/groups/${id}/checkin`,"Start a check-in? This queues SMS messages to registered contacts.")}>Start check-in</button>}</div>}</div>
    <p className="cm-caption">Reference information only. Follow official evacuation instructions; never enter an unsafe area to check on someone.</p>
    {error&&<p role="alert" className="cm-warning">{error}{data&&" Showing the last successful household snapshot."}</p>}{actionError&&<p role="alert" className="cm-warning">{actionError}</p>}
    {!data&&!error&&<p role="status">Loading neighbourhood…</p>}
    {data&&<>
      <div className="cm-event"><strong>{data.event?`Check-in active · started ${clock(data.event.startedAt)}`:"No active check-in"}</strong><span>{lastUpdate?`Households last refreshed ${lastUpdate}`:""} · refreshes every 5 seconds</span></div>
      <div className="cm-metrics">{statuses.filter(s=>s!=="NOT_CHECKED_IN"||data.counts[s]>0).map(s=><section className="panel cm-metric" key={s}><StatusLabel status={s}/><strong>{data.counts[s]??0}</strong></section>)}</div>
      <div className="cm-layout"><section className="panel cm-map-panel"><h2>Neighbourhood map</h2><p className="muted">{data.households.length} registered households · {data.households.filter(h=>h.lat===null||h.lng===null).length} without mapped addresses</p>
        <MapView key={id} data={data} fires={feed?.fires??[]} selected={selected} onSelect={setSelected} trainingEndpoint={`${path}/training`}/>
        <div className="cm-legend">{statuses.map(s=><StatusLabel key={s} status={s}/>)}<span>○ Priority assistance</span><span>△ Reported fire</span>{data.orderPolygon&&<span>Dashed area: {data.event?.source==="official_order"?"Stored official order":data.event?.source==="replay"?"Training boundary (not an official order)":"Stored event boundary"}</span>}</div>
        {home&&<section className="cm-selected"><h3>{home.address}</h3><HomeStatus home={home}/><p>{home.needs.join(" · ")||"No assistance needs registered"}</p>{home.notes&&<p>Notes: {home.notes}</p>}{home.reply&&<p>Reply: {home.reply}</p>}<HomeNotes home={home}/></section>}
        <section className="cm-nearest"><p className="eyebrow">BC Wildfire Service · current season</p><h2>Nearest reported active fire</h2>{!feed?<p>Loading fire feed…</p>:feed.state==="no_location"?<p>No mapped household addresses; distance unavailable.</p>:feed.state==="unavailable"?<p className="cm-warning">Wildfire feed unavailable. Current fire conditions are unknown.</p>:nearest?<><h3>{nearest.name}</h3><p><strong>{nearest.distanceKm.toLocaleString()} km</strong> straight-line from the average registered home location · {nearest.status}</p>{nearest.size!==null&&<p>Reported size: {nearest.size.toLocaleString()} ha</p>}</>:<p>No active fire points returned by the feed. This is not an all-clear.</p>}{feed?.fetchedAt&&<p className="cm-caption">Feed retrieved {new Date(feed.fetchedAt).toLocaleString()}. Source may be delayed.</p>}<a href="https://wildfiresituation.nrs.gov.bc.ca/map" target="_blank" rel="noreferrer">Open official wildfire map ↗</a></section>
      </section><section className="panel cm-priority">{(data.flags?.length ?? 0) > 0&&<section className="cm-warning cm-flags" aria-labelledby="cm-flags-title"><h2 id="cm-flags-title">Reported by residents</h2><p className="cm-caption">Read from replies by AI. Check before acting.</p><ul>{data.flags!.map(f=><li key={f.id}><strong>{flagLabels[f.kind] ?? "Other"}:</strong> {f.text}{f.reportedBy&&<span className="cm-caption"> · from {f.reportedBy}</span>} <button className="button outline cm-dismiss" disabled={busy||Boolean(error)} aria-label={`Dismiss report: ${f.text}`} onClick={()=>action(`/api/flags/${f.id}/resolve`,"Dismiss this report? Only do this once it has been dealt with.")}>Dismiss</button></li>)}</ul></section>}<h2>Household check-ins</h2><p className="muted">Priority assistance and unresolved responses first.</p>{!data.households.length&&<p>No households have joined this group.</p>}<ul className="cm-list">{data.households.map(h=><li key={h.id} className={selected===h.id?"cm-chosen":""}><button className="cm-home-link" onClick={()=>setSelected(h.id)}>{h.address}</button><HomeStatus home={h}/>{h.needs.length>0&&<p className="cm-caption">{h.priority?"Priority · ":""}{h.needs.join(" · ")}</p>}<HomeNotes home={h}/>{h.reply&&<p className="cm-reply">“{h.reply}”{h.parsedBy==="ai"&&" (AI interpreted; review needed)"}</p>}{h.checkinId!==null&&data.event&&<div className="cm-overrides">{(["SAFE","HELP","AWAY"] as const).map(s=><button key={s} className="button outline" disabled={busy||Boolean(error)||h.status===s} onClick={()=>action(`/api/checkins/${h.checkinId}/status`,`Mark ${h.address} as ${labels[s]} based on a verified update?`,{status:s})}>{labels[s]}</button>)}</div>}</li>)}</ul></section></div>
    </>}
  </main>;
}
