import React, {useCallback,useEffect,useRef,useState} from 'react';
import {createRoot} from 'react-dom/client';
import { Activity, Archive, Clock3, Download, ArrowDownToLine, CheckCircle2, CloudUpload, Database, Folder, HardDrive, LockKeyhole, Play, RefreshCw, RotateCcw, ShieldCheck, XCircle } from 'lucide-react';
import './styles.css';

type Config = {source_path:string; schedule_minutes:number;scheduled_enabled:boolean};
type Health = {status:string;restic_installed:boolean;password_configured:boolean;storage_mode:string;storage_provider?:string|null;data_directory:string};
type Verification = {expected_files:number;matched:number;mismatched:number;missing:number;unexpected:number;passed:boolean};
type Job = {id:string;kind:string;status:string;started_at:string;ended_at:string|null;duration_seconds:number|null;message:string|null;details?:{verification?:Verification|null;[k:string]:unknown}|null};
type Snapshot = {id:string;short_id:string;time:string;paths:string[];has_reference_manifest?:boolean};
type Metrics = {backup_attempts:number;backup_success_rate:number|null;restore_attempts:number;restore_verified:number;restore_success_rate:number|null;recovery_point_age_seconds:number|null;verified_recovery_point_age_seconds:number|null;last_restore_duration_seconds:number|null;repository:{total_size:number;total_uncompressed_size?:number;snapshots_count:number}|null};
const API='/api';
// Build-time constant: the normal build drops the demo branch and never bundles the sample data.
const DEMO=import.meta.env.VITE_DEMO==='true';
async function call<T>(url:string, options?:RequestInit):Promise<T> {
 if(DEMO){const {demoCall}=await import('./demo');return demoCall(url,options) as T}
 const res=await fetch(`${API}${url}`,{...options,headers:{'Content-Type':'application/json',...options?.headers}});
 const body=await res.json().catch(()=>null);
 if(!res.ok) throw new Error(typeof body?.detail==='string'?body.detail:`Request failed (${res.status})`);
 return body as T;
}
function displayDate(iso?:string|null){return iso?new Date(iso).toLocaleString():'—'}
function age(seconds?:number|null){if(seconds==null)return '—';const m=Math.round(seconds/60);return m<60?`${m} min`:m<2880?`${(m/60).toFixed(1)} h`:`${Math.round(m/1440)} days`}
function bytes(n?:number|null){if(n==null)return '—';const u=['B','KB','MB','GB','TB'];let i=0,v=n;while(v>=1024&&i<u.length-1){v/=1024;i++}return `${v.toFixed(i?1:0)} ${u[i]}`}
function pct(v:number|null,n:number){return v==null?'—':`${v}% of ${n}`}
function App(){
 const [tab,setTab]=useState<'overview'|'recovery'|'activity'>('overview');
 const [health,setHealth]=useState<Health|null>(null);
 const [config,setConfig]=useState<Config>({source_path:'',schedule_minutes:1440,scheduled_enabled:false});
 const [jobs,setJobs]=useState<Job[]>([]);
 const [snaps,setSnaps]=useState<Snapshot[]>([]);
 const [metrics,setMetrics]=useState<Metrics|null>(null);
 const [error,setError]=useState(''); const [notice,setNotice]=useState(''); const [busy,setBusy]=useState(false);
 const refresh=useCallback(async()=>{
  const results=await Promise.allSettled([call<Health>('/health'),call<Config>('/config'),call<Job[]>('/jobs'),call<Snapshot[]>('/snapshots'),call<Metrics>('/metrics')]);
  if(results[0].status==='fulfilled')setHealth(results[0].value);
  if(results[1].status==='fulfilled')setConfig(results[1].value);
  if(results[2].status==='fulfilled')setJobs(results[2].value);
  if(results[3].status==='fulfilled')setSnaps(results[3].value);
  if(results[4].status==='fulfilled')setMetrics(results[4].value);
 },[]);
 const jobSignature=useRef<string>('');
 useEffect(()=>{refresh().catch(()=>{}); const interval=window.setInterval(()=>{
  call<Job[]>('/jobs').then(list=>{setJobs(list);const sig=list.map(j=>j.id+':'+j.status).join();
   // Any job state change (even one that finished between polls) reloads snapshots and metrics.
   if(sig!==jobSignature.current){const first=jobSignature.current==='';jobSignature.current=sig;if(!first)refresh().catch(()=>{})}}).catch(()=>{});
  call<Health>('/health').then(setHealth).catch(()=>{});
 },4000); return ()=>window.clearInterval(interval)},[refresh]);
 async function action(endpoint:string,payload?:unknown){setBusy(true);setError('');setNotice('');try{
  const data=await call<{message:string}>(endpoint,{method:'POST',body:payload?JSON.stringify(payload):undefined});
  setNotice(data.message); await refresh();
 }catch(e){setError((e as Error).message)}finally{setBusy(false)}}
 async function saveConfig(e:React.FormEvent){e.preventDefault();setBusy(true);setError('');setNotice('');try{
  await call<Config>('/config',{method:'PUT',body:JSON.stringify(config)});
  setNotice('Configuration saved. Backup files are not uploaded until you start a backup.');
 }catch(e){setError((e as Error).message)}finally{setBusy(false)}}
 const latestBackup=jobs.find(j=>j.kind==='backup');const running=jobs.find(j=>['running','queued'].includes(j.status));
 return <div className="shell">
 <aside className="sidebar"><div className="brand"><div className="brandicon"><CloudUpload size={24}/></div><div><strong>Recoverly</strong><small>SME Backup Manager</small></div></div>
 <div className="navlabel">WORKSPACE</div>
 <button className={'nav '+(tab==='overview'?'active':'')} onClick={()=>setTab('overview')}><Database size={19}/> Overview</button>
 <button className={'nav '+(tab==='recovery'?'active':'')} onClick={()=>setTab('recovery')}><RotateCcw size={19}/> Recovery points</button>
 <button className={'nav '+(tab==='activity'?'active':'')} onClick={()=>setTab('activity')}><Activity size={19}/> Activity log</button>
 <div className="asidebottom"><ShieldCheck size={19}/><div><b>Local-first</b><span>Data stays on this machine until backup is configured.</span></div></div>
 </aside>
 <main className="main"><header><div><div className="eyebrow">PROTECTION CENTER / VERSION 0.1</div><h1>{tab==='overview'?'Backup overview':tab==='recovery'?'Recovery points':'Activity log'}</h1><p>Manage encrypted backups and inspect restoration readiness.</p></div><div className="topstatus"><span className={health?.restic_installed&&health?.password_configured?'dot ok':'dot warn'}/>{health?.restic_installed&&health?.password_configured?'Engine ready':'Setup required'}</div></header>
 {DEMO&&<div className="alert demo"><ShieldCheck size={18}/><span><b>Demonstration only.</b> This page shows sample data so the interface can be reviewed online. Buttons are disabled, and nothing is backed up. The real app runs on the SME's own computer at http://127.0.0.1:8000.</span></div>}
 {error&&<div className="alert error"><XCircle size={18}/>{error}<button onClick={()=>setError('')}>Dismiss</button></div>}
 {notice&&<div className="alert good"><CheckCircle2 size={18}/>{notice}<button onClick={()=>setNotice('')}>Dismiss</button></div>}
 <div className="stats"><div className="stat"><span>Repository mode</span><div><HardDrive size={24}/> {health?.storage_mode==='cloud'?'Cloud':'Local test'}</div><small>{health?(health.storage_provider??'Repository on this computer'):'Waiting for backend'}</small></div><div className="stat"><span>Recovery points</span><div><Archive size={24}/> {snaps.length}</div><small>Snapshots available</small></div><div className="stat"><span>Latest backup job</span><div><ShieldCheck size={24}/> {latestBackup?latestBackup.status:'Not run'}</div><small>{latestBackup?displayDate(latestBackup.started_at):'No backups yet'}</small></div></div>
 <div className="stats"><div className="stat"><span>Recovery point age (RPO)</span><div className="plain"><Clock3 size={24}/> {age(metrics?.recovery_point_age_seconds)}</div><small>Verified by restore: {age(metrics?.verified_recovery_point_age_seconds)}</small></div><div className="stat"><span>Success rates</span><div className="plain"><CheckCircle2 size={24}/> {pct(metrics?.backup_success_rate??null,metrics?.backup_attempts??0)}</div><small>Backups · verified restores {pct(metrics?.restore_success_rate??null,metrics?.restore_attempts??0)}</small></div><div className="stat"><span>Repository storage</span><div className="plain"><Database size={24}/> {bytes(metrics?.repository?.total_size)}</div><small>Stored after dedup/compression{metrics?.last_restore_duration_seconds!=null?` · last restore ${metrics.last_restore_duration_seconds}s`:''}</small></div></div>
 {tab==='overview'?<div className="twocol"><section className="panel"><div className="sectionhead"><div><h2>Backup configuration</h2><p>Choose an existing folder on this Windows machine.</p></div><Folder size={22}/></div><form onSubmit={saveConfig}><label htmlFor="source">Source directory</label><input id="source" value={config.source_path} onChange={e=>setConfig({...config,source_path:e.target.value})} placeholder="C:\Users\...\Documents\BusinessRecords"/><div className="hint">Paste the full path. The backend validates that it exists.</div><label htmlFor="frequency">Backup frequency</label><select id="frequency" value={config.schedule_minutes} onChange={e=>setConfig({...config,schedule_minutes:Number(e.target.value)})}><option value={60}>Hourly</option><option value={360}>Every 6 hours</option><option value={720}>Every 12 hours</option><option value={1440}>Daily</option><option value={10080}>Weekly</option></select><label className="toggle"><input type="checkbox" checked={config.scheduled_enabled} onChange={e=>setConfig({...config,scheduled_enabled:e.target.checked})}/><span>Enable automatic scheduling while the backend is running</span></label><button className="primary" disabled={DEMO||busy} type="submit">Save settings</button></form></section>
 <section className="panel"><div className="sectionhead"><div><h2>Operations</h2><p>Repository initialization is required only once.</p></div><LockKeyhole size={22}/></div><div className="operations"><button disabled={DEMO||busy||!!running||!health?.restic_installed||!health.password_configured} onClick={()=>action('/repository/init')}><Database size={20}/><span><b>Initialize repository</b><small>Create an encrypted Restic repository</small></span></button><button disabled={DEMO||busy||!!running||!config.source_path} onClick={()=>action('/backup')}><CloudUpload size={20}/><span><b>Start backup</b><small>Securely save current source folder</small></span></button><button disabled={DEMO||busy||!!running} onClick={()=>action('/verify')}><ShieldCheck size={20}/><span><b>Verify repository</b><small>Check repository metadata and sample stored data</small></span></button></div>{running&&<div className="running"><span className="spinner"/> Running {running.kind} operation…</div>}<div className="note">Important: local test backups stored on the same disk do not protect against disk failure. Move to an off-site cloud repository (free Backblaze B2 or Google Drive) after confirming that local restore works.</div></section></div>
 :tab==='recovery'?<section className="panel"><div className="sectionhead"><div><h2>Available snapshots</h2><p>Restores write to a new folder inside runtime/restored and are checked against the SHA-256 hashes recorded at backup time; original data is never overwritten.</p></div><button className="subtle" onClick={()=>refresh()}><RefreshCw size={16}/> Refresh</button></div>{snaps.length===0?<div className="empty"><Archive size={35}/><h3>No recovery points</h3><p>Initialize a repository and create your first backup to see snapshots here.</p></div>:<div className="list">{snaps.map(s=><div className="item" key={s.id}><div className="itemicon"><Archive size={19}/></div><div className="itembody"><b>{s.short_id || s.id.slice(0,8)}</b><small>{displayDate(s.time)} · {s.paths?.join(', ')} · {s.has_reference_manifest?'SHA-256 reference recorded':'no SHA-256 reference (manual check needed)'}</small></div><button className="subtle" disabled={DEMO||busy||!!running} onClick={()=>{if(window.confirm('Restore this snapshot into a NEW app-managed folder?'))action('/restore',{snapshot_id:s.id})}}><ArrowDownToLine size={16}/> Restore</button></div>)}</div>}</section>
 :<section className="panel"><div className="sectionhead"><div><h2>Execution history</h2><p>{DEMO?'Sample records for demonstration only. These are not experiment results.':'Actual records produced by the local API, not demonstration results.'}</p></div><div>{!DEMO&&<><a className="subtle" href={`${API}/jobs/export.csv`} download><Download size={16}/> Export CSV</a> </>}<button className="subtle" onClick={()=>refresh()}><RefreshCw size={16}/> Refresh</button></div></div>{jobs.length===0?<div className="empty"><Activity size={35}/><h3>No recorded jobs</h3><p>Start an operation to populate the execution history.</p></div>:<div className="list">{jobs.map(j=><div className="item" key={j.id}><div className="itemicon"><Activity size={18}/></div><div className="itembody"><b>{j.kind.toUpperCase()} · {j.status}</b><small>{displayDate(j.started_at)} · {j.duration_seconds==null?'Pending':`${j.duration_seconds}s`}</small><span className="jobmessage">{j.message}</span>{j.details?.verification&&<span className={'verify '+(j.details.verification.passed?'pass':'fail')}>Integrity {j.details.verification.passed?'PASSED':'FAILED'}: {j.details.verification.matched}/{j.details.verification.expected_files} matched · {j.details.verification.mismatched} mismatched · {j.details.verification.missing} missing</span>}</div></div>)}</div>}</section>}
 <footer>Academic prototype · Do not use for sensitive production data until security, restore, and deployment reviews are completed.</footer>
 </main></div>;
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App/></React.StrictMode>);
