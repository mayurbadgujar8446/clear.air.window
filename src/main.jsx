import React, {useEffect, useRef, useState} from 'react'
import {createRoot} from 'react-dom/client'
import {ArrowRight, ChartNoAxesColumn, Check, ChevronDown, CircleHelp, Clock3, Info, RefreshCw, Wind, X} from 'lucide-react'
import PlacePicker, {post} from './PlacePicker'
import Nearby from './Nearby'
import {displayDistance} from './distance'
import './style.css'

function time(value) {
  return new Date(value).toLocaleTimeString('en-US', {timeZone:'Asia/Kolkata', hour:'numeric', minute:'2-digit'})
}
function hour(h) { return (h % 12 || 12) + (h < 12 ? ' AM' : ' PM') }
function age(m) {
  if (m == null) return 'Unavailable'
  if (!m) return 'Just now'
  if (m < 60) return m+' min ago'
  return Math.floor(m/60)+'h '+m%60+'m ago'
}
const reading = n => n == null ? '—' : +n.toFixed(2)
const unit = 'µg/m³'

function Modal({title, close, children}) {
  const ref = useRef(null)
  useEffect(()=>{ ref.current.showModal() }, [])
  return <dialog aria-label={title} ref={ref} onClose={close} onClick={e=>{if(e.target===ref.current)close()}}>
    <article><div className="row"><h2>{title}</h2><button className="icon" onClick={close} aria-label="Close"><X/></button></div>{children}</article>
  </dialog>
}

function Help({close}) {
  return <Modal title="How it works" close={close}>
    <h3>Nearby grounds</h3>
    <p>Choose your location to search mapped venues in India. We check up to eight nearby places, prioritising cricket grounds. Verify access, permission and pitch conditions with the venue.</p>
    <p>We withhold a recommendation during indicated fog or adverse weather, visibility below 2 km, modelled US AQI above 100, PM2.5 above 35 or PM10 above 100 µg/m³. Missing weather, incomplete regional data, no reliable PM2.5 monitor or unconfirmed cricket use also rule out a pick.</p>
    <p>These are conservative app filters, not official safety thresholds. US AQI 51–100 may still affect unusually sensitive people. See <a href="https://www.airnow.gov/aqi/aqi-basics/" target="_blank" rel="noreferrer">AirNow guidance</a>. US AQI differs from Indian AQI.</p>
    <p>Among eligible grounds, we prefer lower AQI and PM2.5 in bands of five, then visibility of at least 5 km, then shorter distance. Nearby grounds may share the same regional estimate or monitor.</p>
    <h3>Measure distance</h3>
    <p>Use your device location once, search for a place and city, paste a latitude and longitude pair, or choose a pin button and tap the map. A marks your starting point. B marks the destination. Distance follows a direct path over the Earth, so driving distances may be longer.</p>
    <p>Device location is optional. The app server receives your starting point for nearby searches and sends an approximate search area to OpenStreetMap services. Photon receives place searches. OpenAQ and Open-Meteo receive venue coordinates.</p>
    <h3>Current comparison</h3>
    <p>Each ground uses its highest-confidence nearby fixed monitor. Lower PM2.5 means fewer fine particles measured in the air. Grounds using the same monitor share a reading.</p>
    <h3>Confidence score</h3>
    <p>Distance and freshness each contribute up to 50 points. The score falls linearly to zero for each part at 10 km and 4 hours. We exclude readings that are 4 hours old, beyond 10 km or below 60 points overall. This score is a rule of thumb.</p>
    <h3>Practice windows</h3>
    <p>We compare average PM2.5 by hour over the last seven complete days in India. Each hour needs at least three days of readings. A highlighted period shows the lowest historical mean for the chosen duration.</p>
    <p>Historical patterns cannot predict today’s conditions. Check local advisories before practice. This tool does not determine whether outdoor exercise is safe.</p>
    <h3>Data source</h3><p>Measurements come from <a href="https://docs.openaq.org/" target="_blank" rel="noreferrer">OpenAQ</a> when connected. Demo readings are simulated. Station checks are cached for five minutes. Place search uses <a href="https://photon.komoot.io/" target="_blank" rel="noreferrer">Photon</a> and OpenStreetMap.</p>
  </Modal>
}

function Banner({g, details}) {
  return <section className="banner current">
    <div className="eyebrow"><Wind size={18}/>{g.reason || 'Destination air quality · '+age(g.age)}</div>
    <h2>{g.name}</h2>
    {g.station ? <>
      <div className="stats">
        <div><span>PM2.5</span><b>{reading(g.pm25)} <small>{unit}</small></b></div>
        <div><span>To monitor</span><b>{g.distance} <small>km</small></b></div>
        <div><span>Confidence</span><b>{g.confidence}<small>/100</small></b></div>
      </div>
      <button className="primary" onClick={()=>details(g)}>View station details {g.reason && '· '+age(g.age)}<ArrowRight size={17}/></button>
    </> : <p>No PM2.5 reading was found within 10 km of this destination.</p>}
  </section>
}

function GroundList({grounds,selected,select,from}) {
  const eligible=grounds.filter(g=>!g.reason)
  const low=Math.min(...eligible.map(g=>g.pm25))
  return <section className="panel">
    <h2>Compare places</h2><p>{eligible.length>1 && eligible.every(g=>g.stationId===eligible[0].stationId)
        ? 'These places share a monitor, so their readings match.'
        : 'Select a destination to update the map and practice times.'}</p>
    <div className="list">
      {grounds.map((g,i)=><button key={g.latitude+','+g.longitude} className="ground" aria-pressed={same(selected,g)} onClick={()=>select(g)}>
        <span className={'field field'+i%3}><i/></span>
        <span className="groundname">{g.name}
          <small>{from ? displayDistance(from,g)+' from start · ' : ''}{g.reason || age(g.age)}</small>
          {!g.reason && eligible.some(x=>x.pm25>low) && g.pm25===low && <small className="lowest">{eligible.filter(x=>x.pm25===low).length>1?'Tied lowest PM2.5':'Lowest PM2.5'}</small>}
        </span>
        <span className="number">{reading(g.pm25)}<small>PM2.5</small></span>
        <span className="tick">{same(selected,g) && <Check size={14} strokeWidth={3}/>}</span>
      </button>)}
    </div>
  </section>
}

function Chart({ground,details}) {
  const [duration,setDuration] = useState(2)
  const [focus,setFocus] = useState(null)
  const rows = ground.profile || []
  const choices = rows.flatMap((slot,i)=>{
    const block = rows.slice(i,i+duration)
    if(block.length !== duration || block.some(r=>r.value==null)) return []
    return [{start:slot.hour, end:slot.hour+duration, avg:block.reduce((s,r)=>s+r.value,0)/duration}]
  })
  const best = choices.sort((a,b)=>a.avg-b.avg)[0]
  const scale = Math.max(20,Math.ceil(Math.max(...rows.map(r=>r.value || 0))/20)*20)
  const active = rows.find(r=>r.hour===focus)
  return <section className="panel chart">
    <div className="row">
      <h2>Practice window</h2>
      <label className="select"><Clock3 size={15}/><select aria-label="Practice duration" value={duration} onChange={e=>setDuration(Number(e.target.value))}>
        {[1,2,3].map(n=><option value={n} key={n}>{n} hour{n===1?'':'s'}</option>)}
      </select><ChevronDown size={15}/></label>
    </div>
    <button className="station" onClick={()=>details(ground)}>{ground.name}<Info size={14}/></button>
    {rows.some(r=>r.value!=null) ? <>
      <div className="highlight"><ChartNoAxesColumn size={19}/>{best ? <><strong>{hour(best.start)} – {hour(best.end)}</strong>Lowest average</> : 'Too few consecutive hours'}</div>
      <div className="legend" aria-live="polite">{active ? hour(active.hour)+' · '+(active.value==null?'Insufficient data':active.value+' '+unit+' · '+active.days+' days') : 'PM2.5 ('+unit+') · 7-day average'}</div>
      <div className="plot">
        {[0,1,2,3,4].map(i=><div className="grid" key={i} style={{bottom:i*25+'%'}}><span>{scale*i/4}</span></div>)}
        {rows.map((r,i)=><button key={r.hour} className="bar" aria-label={hour(r.hour)+' '+(r.value==null?'unavailable':r.value+' '+unit)}
          onMouseEnter={()=>setFocus(r.hour)} onMouseLeave={()=>setFocus(null)}
          onFocus={()=>setFocus(r.hour)} onBlur={()=>setFocus(null)} onClick={()=>setFocus(r.hour)}>
          <i className={best && r.hour>=best.start && r.hour<best.end?'best':''} style={{height:(r.value || 0)*100/scale+'%'}}/>
          {i%2===0 && <span>{hour(r.hour).replace(' ','')}</span>}
        </button>)}
      </div>
    </> : <p className="empty">{ground.historyError ? 'Station history could not be loaded. Try refreshing.' : 'Too few readings to compare practice hours. Each hour needs three days of data.'}</p>}
  </section>
}

function Detail({g,close}) {
  const fields = [['Station',g.station],['Provider',g.provider],['Destination to monitor',g.distance!=null && g.distance+' km'],
    ['Measured',g.timestamp && new Date(g.timestamp).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'})+' IST'],
    ['PM2.5',g.pm25!=null && reading(g.pm25)+' '+unit],['PM10',g.pm10!=null ? reading(g.pm10)+' '+unit : 'Unavailable'],
    ['Confidence',g.confidence!=null && g.confidence+'/100']]
  return <Modal title={g.name} close={close}>
    <p>{g.reason || 'Latest station reading · '+age(g.age)}</p>
    {g.station && <dl>{fields.filter(([,value])=>value).map(([label,value])=><div className="row" key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>}
    <p>Measurements are taken at the monitor. Conditions on the ground can differ.</p>
  </Modal>
}

function same(a,b){
  return a && b && a.latitude===b.latitude && a.longitude===b.longitude
}

function App(){
  const [mode,setMode]=useState('nearby')
  const [presets,setPresets]=useState([])
  const [from,setFrom]=useState(null)
  const [to,setTo]=useState(null)
  const [data,setData]=useState(null)
  const [recent,setRecent]=useState([])
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const [modal,setModal]=useState(null)
  const [reload,setReload]=useState(0)
  const refresh=()=>setReload(n=>n+1)
  useEffect(()=>{
    if(mode!=='manual' || to)return
    fetch('/api/grounds').then(r=>r.json()).then(config=>{
      if(!config.grounds?.length) throw new Error()
      setPresets(config.grounds)
      setTo(config.grounds[0])
    }).catch(()=>setError('Could not load the starting places. Check your connection and refresh.'))
  },[reload,mode])
  useEffect(()=>{
    if(mode!=='manual' || !to)return
    let controller
    const standard=presets.some(p=>same(p,to))
    async function update(){
      controller?.abort()
      controller=new AbortController()
      const {signal}=controller
      setBusy(true)
      setError('')
      try{
        let next
        if(standard){
          const response=await fetch('/api/dashboard',{signal})
          next=await response.json()
          if(!response.ok) throw new Error(next.error)
        } else {
          const {name,latitude,longitude}=to
          next=await post('/api/place',{name,latitude,longitude},signal)
        }
        if(signal.aborted)return
        setData(next)
        setRecent(old=>[...next.grounds.map(p=>({...p,demo:next.demo,loaded:Date.now()})),
          ...old.filter(p=>p.demo===next.demo && !next.grounds.some(g=>same(g,p)) && Date.now()-p.loaded<300000)].slice(0,6))
      } catch(e){
        if(!signal.aborted){setError(e.message);setData(null)}
      } finally{if(!signal.aborted)setBusy(false)}
    }
    const delay=setTimeout(update,250)
    const tick=setInterval(()=>{if(!document.hidden)update()},60000)
    return ()=>{clearTimeout(delay);clearInterval(tick);controller?.abort()}
  },[to,presets,reload,mode])
  function choose(p){
    if(same(p,to))return
    setData(null)
    setError('')
    setBusy(true)
    setTo({name:p.name,latitude:p.latitude,longitude:p.longitude})
  }
  const ground=data?.grounds.find(g=>same(to,g))
  const places=recent.map(p=>{
    const minutes=Math.floor((Date.now()-p.loaded)/60000)
    const age=p.age==null?null:p.age+minutes
    const reason=age>=240?'Outdated reading':p.reason
    return {...p,age,reason}
  })
  const choices=[...places,...presets.filter(p=>!places.some(g=>same(p,g)))]
  const close=()=>setModal(null)
  return <>
    <header><div className="wrap row">
      <div className="brand"><img src="/wind.svg" alt=""/>Clear Air Window</div>
      <div className="tools">{mode==='manual' && data && <span className={'badge '+(data.demo?'':'connected')}><i/>{data.demo?'Demo data':'OpenAQ'}</span>}
      <button className="help" aria-label="How it works" onClick={()=>setModal('help')}><CircleHelp size={18}/><span>How it works</span></button></div>
    </div></header>
    <main className="wrap">
      <div className="row heading">
        <h1>{mode==='nearby'?'Find a cricket ground':'Practice planner'}</h1>
        <nav className="modes">
          <button aria-pressed={mode==='nearby'} onClick={()=>setMode('nearby')}>Nearby grounds</button>
          <button aria-pressed={mode==='manual'} onClick={()=>setMode('manual')}>Manual comparison</button>
        </nav>
      </div>
      {mode==='nearby'? <Nearby details={setModal} time={time}/> : <>
      <div className="tools manual-refresh"><span className="checked">{data && 'Checked '+time(data.checked)+' IST'}</span>
        <button className="refresh" onClick={refresh} disabled={busy} aria-label="Refresh data"><RefreshCw className={busy?'spin':''} size={16}/><span>Refresh</span></button></div>
      {to && <PlacePicker from={from} setFrom={setFrom} to={to} setTo={choose} choices={choices}/>}
      {error && <div className="panel" role="alert">{error}</div>}
      {!ground && !error && <p role="status" className="checking">Checking monitoring stations…</p>}
      {ground && <>
        <Banner g={ground} details={setModal}/>
        <div className="columns">
          <GroundList grounds={places} selected={ground} select={choose} from={from}/>
          <Chart ground={ground} details={setModal}/>
        </div>
        <footer><Info size={16}/><span>{data.demo?'Simulated readings for demonstration. ':'Station data via '} {!data.demo && <a href="https://explore.openaq.org/">OpenAQ. </a>}Practice windows reflect historical averages in IST. Check local advisories before playing.</span></footer>
      </>}
      </>}
    </main>
    {modal==='help' ? <Help close={close}/> : modal && <Detail g={modal} close={close}/>}
  </>
}

createRoot(document.getElementById('root')).render(<App/>)
