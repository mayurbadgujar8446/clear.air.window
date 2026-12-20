import React, {useEffect, useRef, useState} from 'react'
import {Crosshair, LocateFixed, MapPin, Search, X, MoveHorizontal} from 'lucide-react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import {displayDistance, parsePoint} from './distance'

export async function readJson(response) {
  const text = await response.text()
  let data = null
  try { data = text ? JSON.parse(text) : null } catch {}
  if (!response.ok) throw new Error(data?.error || 'Request failed (' + response.status + '). Try again.')
  if (data == null) throw new Error('Unexpected response from server. Try again.')
  return data
}

export async function post(path,body,signal) {
  const response = await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify(body),signal})
  return readJson(response)
}

function SearchField({label,value,onSelect,choices=[],locate,from}) {
  const [query,setQuery] = useState('')
  const [matches,setMatches] = useState(null)
  const [status,setStatus] = useState('')
  const [open,setOpen] = useState(false)
  const request=useRef(null)
  const input=useRef(null)
  function close(){
    request.current?.abort()
    setOpen(false)
    setStatus('')
    setMatches(null)
    setQuery('')
  }
  useEffect(()=>()=>request.current?.abort(),[])
  function pick(place){close();input.current.blur();onSelect(place)}
  async function submit(e){
    e.preventDefault()
    request.current?.abort()
    const controller = new AbortController()
    request.current = controller
    setOpen(true)
    try {
      const point = parsePoint(query)
      if (point) return pick(point)
      if (query.trim().length < 2) return setStatus('Enter a place and city, or latitude, longitude.')
      setMatches([])
      setStatus('Searching…')
      const {places} = await post('/api/search',{query},controller.signal)
      if(controller.signal.aborted) return
      setMatches(places)
      setStatus(places.length?'':'No matches. Try adding a city, or use a map pin.')
    } catch(error) {
      if (!controller.signal.aborted) setStatus(error.message)
    }
  }
  const options = matches ?? (query ? [] : choices)
  return <form className="place" onSubmit={submit}
    onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget)) close()}}
    onKeyDown={e=>{if(e.key==='Escape') {close();e.target.blur()}}}>
    <div className="row"><label htmlFor={label}>{label}</label>{locate}</div>
    <div className="inputbox">
      {locate ? <Crosshair size={18}/> : <MapPin size={18}/>}
      <input ref={input} id={label} autoComplete="off" maxLength={160} value={open ? query : value?.name || ''}
        placeholder={open?'Place name or latitude, longitude':'Search a place or drop a pin'}
        onFocus={()=>setOpen(true)}
        onChange={e=>{request.current?.abort();setQuery(e.target.value);setOpen(true);setMatches(null);setStatus('')}}/>
      <button aria-label={'Search '+label} type="submit" onMouseDown={e=>e.preventDefault()}><Search size={18}/></button>
    </div>
    {open && (status || options.length>0) && <div className="results">
      {status && <p role="status">{status}</p>}
      {options.map((place,i)=><button type="button" key={i} onMouseDown={e=>e.preventDefault()} onClick={()=>pick(place)}>
        <MapPin size={15}/><span>{place.name}{place.kind && <em> · {place.kind}</em>}
          {place.region && <small>{place.region}</small>}
          <small>{place.latitude.toFixed(5)}, {place.longitude.toFixed(5)}{from && ' · '+displayDistance(from,place)+' away'}</small>
        </span>
      </button>)}
    </div>}
  </form>
}

function RouteMap({from,to,pin,onPin,grounds,onChoose}) {
  const host = useRef(null)
  const map = useRef(null)
  const [failed,setFailed] = useState(false)
  useEffect(()=>{
    const m = L.map(host.current,{scrollWheelZoom:false,zoomControl:false,attributionControl:true})
    map.current = m
    L.control.zoom({position:'bottomright'}).addTo(m)
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{
      maxZoom:19, attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
    }).on('tileerror',()=>setFailed(true)).on('tileload',()=>setFailed(false)).addTo(m)
    const observer = new ResizeObserver(()=>m.invalidateSize())
    observer.observe(host.current)
    return ()=>{observer.disconnect();m.remove()}
  },[])
  useEffect(()=>{
    const m = map.current
    function drop({latlng}){
      const lng=latlng.wrap().lng
      onPin({latitude:latlng.lat,longitude:lng,name:latlng.lat.toFixed(5)+', '+lng.toFixed(5)})
    }
    if(pin) m.on('click',drop)
    return ()=>{m.off('click',drop)}
  },[pin,onPin])
  useEffect(()=>{
    const m = map.current
    const group=L.layerGroup().addTo(m)
    const coords=[]
    for(const p of [from,to]){
      if(!p)continue
      const point=[p.latitude,p.longitude]
      if(coords.length) point[1]+=360*Math.round((coords[0][1]-point[1])/360)
      coords.push(point)
      const start=p===from
      const icon=L.divIcon({className:'pin '+(start?'origin':'end'),html:start?'A':'B',iconSize:[32,32],iconAnchor:[16,30]})
      const label=document.createElement('span')
      label.textContent=(start?'From · ':'To · ')+p.name
      L.marker(point,{icon,title:label.textContent,zIndexOffset:start?500:1000}).bindTooltip(label,{direction:'top',offset:[0,-32]}).addTo(group)
    }
    if(coords.length===2) {
      L.polyline(coords,{color:'#12634b',weight:4,dashArray:'7 7',interactive:false}).addTo(group)
      grounds?.forEach((g,i)=>{
        if(g===to)return
        const point=[g.latitude,g.longitude]
        coords.push(point)
        const icon=L.divIcon({className:'pin other',html:String(i+1),iconSize:[26,26],iconAnchor:[13,24]})
        const label=document.createElement('span')
        label.textContent=g.name
        L.marker(point,{icon,title:g.name}).bindTooltip(label).addTo(group).on('click',()=>onChoose(g))
      })
      m.fitBounds(coords,{paddingTopLeft:[54,78],paddingBottomRight:[54,46],maxZoom:16,animate:false})
    } else if(coords.length) m.setView(coords[0],14,{animate:false})
    else m.setView([21,78],4)
    return ()=>{group.remove()}
  },[from,to,grounds,onChoose])
  return <div className={'mapbox '+(pin?'pinning':'')}>
    <div ref={host} className="map" aria-label="Interactive map of your starting point and destination"/>
    {failed && <span className="map-warning">Map unavailable. You can still search and measure.</span>}
  </div>
}

export default function PlacePicker({from,setFrom,to,setTo,choices,nearby,radius,setRadius,grounds}){
  const [pin,setPin]=useState('')
  const [message,setMessage]=useState('')
  const [locating,setLocating]=useState(false)
  const locationRequest=useRef(0)
  function start(point){
    locationRequest.current++
    setLocating(false)
    setMessage('')
    setFrom(point)
    setPin('')
  }
  function end(point){setPin('');setTo(point)}
  function locate(){
    if(!navigator.geolocation) return setMessage('Location is unavailable. Search for your starting point or drop a pin.')
    const id=++locationRequest.current
    setPin('')
    setLocating(true)
    setMessage('')
    navigator.geolocation.getCurrentPosition(({coords})=>{
      if(locationRequest.current!==id)return
      start({name:'My location',latitude:coords.latitude,longitude:coords.longitude,accuracy:coords.accuracy})
    },error=>{
      if(locationRequest.current!==id)return
      setLocating(false)
      setMessage((error.code===1?'Location access is off.':'Could not find your location.')+' Search or drop a starting pin instead.')
    },{enableHighAccuracy:true,timeout:12000,maximumAge:30000})
  }
  return <section className={'planner panel '+(nearby?'finder':'')}>
    <div className="controls">
      <SearchField label={nearby?'Your location':'From'} value={from} onSelect={start}
        locate={<button type="button" className="locate" onClick={locate} disabled={locating}><LocateFixed size={16}/>{locating?'Locating…':'Use my location'}</button>}/>
      {message && <p className="warning" role="alert">{message}</p>}
      {nearby ? <>
        <div className="radius"><span>Search radius</span>
          {[5,15,25].map(km=><button key={km} aria-pressed={radius===km} onClick={()=>setRadius(km)}>{km} km</button>)}
        </div>
        <p className="privacy">Choose a search result or pin your location. The app server receives your starting point to find nearby grounds.</p>
      </> : <SearchField label="To" value={to} onSelect={end} choices={choices} from={from}/>}
      {(!nearby || from) &&
      <div className="distance" aria-live="polite">
        <MoveHorizontal size={22}/><div><small>{nearby ? to?.name || 'Starting point' : 'Straight-line distance'}</small>
        {from && to ? <strong>{displayDistance(from,to)}{nearby && <small>straight-line distance</small>}</strong> : <p>{nearby?from.name:'Set your starting point to measure.'}</p>}
        {from?.accuracy!=null && <small>Location accuracy ±{Math.round(from.accuracy)} m</small>}</div>
        {from && <button aria-label="Clear starting point" onClick={()=>start(null)}><X size={17}/></button>}
      </div>}
    </div>
    <div className="maparea">
      <RouteMap from={from} to={to} pin={pin} onPin={pin==='From'?start:end} grounds={grounds} onChoose={setTo}/>
      <div className="pinbuttons">{(nearby?['From']:['From','To']).map((type,i)=>
        <button key={type} aria-pressed={pin===type} onClick={()=>setPin(pin===type?'':type)}>
          <b>{i?'B':'A'}</b>{pin===type?'Tap map to set pin':i?'Pin destination':'Pin start'}
        </button>)}</div>
    </div>
  </section>
}
