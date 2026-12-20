import React, {useEffect, useState} from 'react'
import {CircleAlert, CloudFog, ExternalLink, Info, RefreshCw, Wind} from 'lucide-react'
import PlacePicker, {post} from './PlacePicker'
import {displayDistance} from './distance'

const labels = {candidate:'Lower concern',caution:'Moderate AQI',unknown:'Unverified',avoid:'Hold off'}
const km = m=>m==null?'Unknown':m<1000?m+' m':(m/1000).toFixed(1)+' km'
const fog = g=>g.fog==null?'Unknown':g.fog?'Fog indicated':'None indicated'
const air = value=>value==null?'—':Number(value.toFixed(1))+' µg/m³'

function Advice({data}){
  const first=data.grounds[0]
  const allBad=data.grounds.every(g=>g.status==='avoid')
  const moderate=first.status==='caution'
  const title=data.best ? (moderate?'Best match with caution':'Best nearby match') :
    allBad?'Hold off on outdoor practice':'No verified pick right now'
  const note=data.best ? (moderate?'Moderate US AQI may affect unusually sensitive players. ':'')+
    'This ground passed the current checks. Confirm local conditions and permission before playing.' :
    allBad?'Every ground has a pollution or weather warning. Check again later or consider indoor practice.' :
    'The available data or venue information is incomplete. Check local advisories and visibility before deciding.'
  return <div className={'advice '+first.status} role="status">
    {data.best && !moderate ? <Wind/> : <CircleAlert/>}
    <div><h2>{title}{data.best && ' · '+first.name}</h2><p>{note}</p></div>
  </div>
}

function GroundConditions({g,details,time}){
  return <section className="panel evidence">
    <div className="eyebrow"><CloudFog size={18}/>Selected ground</div>
    <h2>{g.name}</h2>
    <p>{g.cricket?'Cricket ground':'Cricket use unconfirmed'} · Confirm access before travelling.</p>
    <dl>
      <div className="row"><dt>Fog</dt><dd>{fog(g)}</dd></div>
      <div className="row"><dt>Model visibility</dt><dd>{km(g.visibility)}</dd></div>
      <div className="row"><dt>Regional US AQI</dt><dd>{g.aqi ?? 'Unknown'}</dd></div>
      <div className="row"><dt>Model PM2.5 / PM10</dt><dd>{air(g.modelPM)} / {air(g.modelPM10)}</dd></div>
      <div className="row"><dt>Monitor PM2.5</dt><dd>{air(g.pm25)}</dd></div>
    </dl>
    <p>{g.station ? g.station+' · '+g.distance+' km from ground · '+g.age+' min ago' : 'No local PM2.5 reading within 10 km.'}</p>
    {g.station && <button className="station" onClick={()=>details(g)}>Station details <Info size={15}/></button>}
    <p className="modeltime">Model times in IST · Weather {g.weatherTime?time(g.weatherTime*1000):'unavailable'} · Air {g.airTime?time(g.airTime*1000):'unavailable'}</p>
    <a className="view-venue" href={'https://www.openstreetmap.org/'+g.venueId} target="_blank" rel="noreferrer">View ground on OpenStreetMap <ExternalLink size={14}/></a>
  </section>
}

export default function Nearby({details,time}){
  const [from,setFrom]=useState(null)
  const [radius,setRadius]=useState(15)
  const [selected,select]=useState(null)
  const [busy,setBusy]=useState(false)
  const [result,setResult]=useState(null)
  const [error,setError]=useState('')
  const [reload,refresh]=useState(0)
  function reset(){setResult(null);select(null);setError('')}
  useEffect(()=>{
    if(!from){setBusy(false);return}
    const controller=new AbortController()
    setBusy(true)
    setError('')
    const {latitude,longitude}=from
    post('/api/nearby',{latitude,longitude,radius,name:'Start'},controller.signal)
      .then(data=>{if(!controller.signal.aborted)setResult(data)})
      .catch(e=>{if(!controller.signal.aborted){setResult(null);setError(e.message)}})
      .finally(()=>{if(!controller.signal.aborted)setBusy(false)})
    return ()=>controller.abort()
  },[from,radius,reload])
  useEffect(()=>{
    if(!result)return
    function check(){
      if(!document.hidden && Date.now()-Date.parse(result.checked)>=300000){
        setResult(null)
        refresh(n=>n+1)
      }
    }
    const timer=setInterval(check,15000)
    document.addEventListener('visibilitychange',check)
    return ()=>{clearInterval(timer);document.removeEventListener('visibilitychange',check)}
  },[result])
  const grounds=result?.grounds
  const current=grounds?.find(g=>g.venueId===selected?.venueId) || grounds?.[0]
  const monitors=new Set(grounds?.map(g=>g.stationId).filter(Boolean))
  return <>
    <PlacePicker nearby from={from} setFrom={p=>{reset();setFrom(p && {...p})}}
      to={current} setTo={select} grounds={grounds} radius={radius}
      setRadius={r=>{if(r!==radius){reset();setRadius(r)}}}/>
    {!from && <section className="banner current intro">
      <div className="eyebrow"><Wind size={18}/>Cricket practice</div>
      <h2>Where can I play today?</h2>
      <p>Enter your town or locality and select a result. We’ll compare nearby grounds by pollution, fog, visibility and distance.</p>
    </section>}
    {busy && <p className="checking" role="status"><RefreshCw size={16} className="spin"/> Finding grounds and checking current conditions…</p>}
    {error && <div className="panel row" role="alert">{error}<button onClick={()=>refresh(n=>n+1)}>Retry</button></div>}
    {result && <>
      <div className="row summary">
        <strong>{grounds.length} {grounds.length===1?'place':'places'} checked within {radius} km</strong>
        <button disabled={busy} onClick={()=>refresh(n=>n+1)}><RefreshCw size={15}/>Checked {time(result.checked)} IST</button>
      </div>
      {result.warnings.map(w=><p className="warning" key={w}>{w}</p>)}
      {!grounds.length ? <div className="panel"><h2>No mapped grounds found</h2>
        <p>{radius<25?'Try a wider radius or pin a nearby area.':'Try another starting point or look up a known ground in Manual comparison.'}</p></div>
      : <>
        <Advice data={result}/>
        <div className="columns nearby-columns">
          <section className="panel">
            <h2>Nearby grounds</h2>
            <p>{monitors.size===1 && grounds.filter(g=>g.stationId).length>1
            ? 'Several grounds share the same monitor. Their local air readings match.'
            : 'Select a ground to see its position and readings.'}</p>
            <div className="list">
              {grounds.map((g,i)=><button className="ground option" key={g.venueId} aria-pressed={g===current} onClick={()=>select(g)}>
                <span className="rank">{i+1}</span>
                <span className="groundname">{g.name}
                  <small>{displayDistance(from,g)} away · US AQI {g.aqi??'—'} · Visibility {km(g.visibility)}</small>
                  <small>{g.pm25!=null ? 'Monitor PM2.5 '+air(g.pm25)+' · '+g.age+' min ago' : 'Model PM2.5 '+air(g.modelPM)} · {fog(g)==='None indicated'?'No fog indicated':g.fog===true?'Fog indicated':'Fog unknown'}</small>
                  <small className={g.status}>{[labels[g.status],...g.alerts,...g.gaps].join(' · ')}</small>
                </span>
              </button>)}
            </div>
          </section>
          <GroundConditions g={current} details={details} time={time}/>
        </div>
      </>}
    </>}
    <footer className="sources"><Info size={16}/><span>Estimates can miss local fog or pollution. Check the field and local advisories before play. No result guarantees safety. <a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a> · <a href="https://openaq.org/">OpenAQ</a> · <a href="https://open-meteo.com/">Open-Meteo</a> · <a href="https://atmosphere.copernicus.eu/">CAMS</a></span></footer>
  </>
}
