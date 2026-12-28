import React,{useEffect,useRef,useState} from 'react'
import L from 'leaflet'
import {drawStreets} from './Map'

export function Neighborhood({area,limit}){
  const root=useRef(null)
  const mapRef=useRef(null)
  const [error,setError]=useState(false)
  useEffect(()=>{
    setError(false)
    const map=L.map(root.current,{preferCanvas:true,scrollWheelZoom:false,minZoom:13,maxZoom:18})
    mapRef.current=map
    map.fitBounds([area.center,...area.places.map(p=>p.point)],{padding:[35,35],maxZoom:16})
    map.attributionControl.addAttribution('© OpenStreetMap')
    const controller=new AbortController()
    fetch('/api/map',{signal:controller.signal}).then(r=>r.json()).then(data=>{
      if(!controller.signal.aborted)drawStreets(map,data)
    }).catch(()=>{if(!controller.signal.aborted)setError(true)})
    const observer=new ResizeObserver(()=>map.invalidateSize())
    observer.observe(root.current)
    return ()=>{controller.abort();observer.disconnect();map.remove()}
  },[area])
  useEffect(()=>{
    const layer=L.layerGroup().addTo(mapRef.current)
    for(const p of area.places){
      const label=document.createElement('a')
      label.href=p.route
      label.target='_blank'
      label.rel='noreferrer'
      label.textContent=[p.label,p.name,p.minutes?p.minutes+' мин ↗':'Маршрут ↗'].filter(Boolean).join(' · ')
      const color=p.parking?'#a25326':p.minutes && p.minutes<=limit?'#286337':'#667485'
      L.circleMarker(p.point,{radius:8,color:'white',weight:2,fillColor:color,fillOpacity:1}).bindPopup(label).addTo(layer)
    }
    L.circleMarker(area.center,{radius:10,color:'#102944',weight:4,fillColor:'#dafa57',fillOpacity:1})
      .bindTooltip('Дом',{permanent:true,direction:'top'}).addTo(layer)
    return ()=>layer.remove()
  },[area,limit])
  return <div className="localmap"><div ref={root} aria-label="Карта окружения" className="streets"/>
    <small>{error?'Подложка карты не загрузилась. ':''}<span>В пределах лимита</span> <span>Дальше или нет маршрута</span> <span>Парковка</span></small></div>
}
