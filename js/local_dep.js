// Stats NZ SA1 geometry and University of Otago NZDep2023 via EHINZ.
const localSwitch=byId('localDep'), localGroup=L.layerGroup().addTo(map);
const localCanvas=L.canvas({padding:0.25});
const palette=['#227caa','#369cc1','#60bfd1','#99d4d7','#d1e4dc','#fae6b1','#ffcd77','#ffa046','#f16c32','#d43f22'];
const smallAreas=nzAreas.map(([id,name,decile,polys])=>{
  const bounds=L.latLngBounds([]);
  for(const [outer] of polys)for(const [x,y] of outer)bounds.extend([y,x]);
  return {id,name,decile,polys,bounds};
});
let localMode=false, localPin=null;
function localAvailable(){return currentCity==='christchurch'&&YEAR_STOPS[currentYearIdx]===2023}
function areaAt(lat,lon){
  return smallAreas.find(a=>a.bounds.contains([lat,lon])&&a.polys.some(([outer,...holes])=>
    pointInRing(lon,lat,outer)&&!holes.some(h=>pointInRing(lon,lat,h))));
}
function localReadout(p){
  if(!localAvailable()||approximate(p))return '';
  const a=areaAt(p.lat,p.lon);
  return a?.decile?'<small>NZDep2023 · '+a.decile+'/10 near '+(p.acc==='Address'?'address':'agency pin')+'</small>':'';
}
function inspectLocal(point){
  const area=areaAt(point.lat,point.lng);
  if(!area||(eliminating&&!kept.has(area)))return;
  localPin=point;
  const dot=L.circleMarker(point,{radius:6,color:'#fff',weight:2,fillColor:'#142135',fillOpacity:1,interactive:false}).addTo(map);
  const values=smallAreas.filter(a=>a.name===area.name&&a.decile).map(a=>a.decile);
  const range=values.length?'Within this SA2 · '+Math.min(...values)+'–'+Math.max(...values)+'/10':'';
  L.popup({maxWidth:235,autoPanPaddingTopLeft:[10,105],className:'depDetail'})
    .setLatLng(point).setContent(eliminating?eliminationDetail(area):'<b>'+esc(area.name||'Local area')+'</b><br>SA1 '+esc(area.id)+
    '<h3>NZDep2023 · '+(area.decile?area.decile+'/10':'No data')+'</h3>'+range+
    '<br>Area deprivation only. House condition and safety are separate.').on('remove',()=>{dot.remove();if(localPin===point){localPin=null;saveView()}}).openOn(map);
  saveView();
}
function drawLocal(){
  localGroup.clearLayers();
  if(!localMode)return;
  if(eliminating&&activeTab!=='matches')return;
  const view=map.getBounds().pad(.1);
  for(const a of eliminating?kept:smallAreas){
    if(!view.intersects(a.bounds))continue;
    const rings=a.polys.map(poly=>poly.map(ring=>ring.map(([x,y])=>[y,x])));
    L.polygon(rings,{renderer:localCanvas,interactive:false,color:eliminating?'#b9ffe8':'#121b28',weight:map.getZoom()<13?.35:1,
      fillColor:eliminating?"#27e8ac":palette[a.decile-1]||'#888',fillOpacity:eliminating?.78:a.decile?.62:.18,smoothFactor:.3})
      .addTo(localGroup);
  }
  labelKept();
}
function setLocalMode(on){
  localMode=on&&localAvailable();
  localSwitch.hidden=!localAvailable();
  localSwitch.setAttribute('aria-pressed',String(localMode));
  byId('depKey').hidden=!localMode;
  byId('legendBox').style.display=localMode?'none':'';
  for(const group of [polyG,lblG,hatchG,shSA2G]){
    if(localMode)map.removeLayer(group);else if(!map.hasLayer(group))group.addTo(map);
  }
  if(!localMode&&localPin)map.closePopup();
  drawLocal();
  saveView();
}
localSwitch.onclick=()=>setLocalMode(!localMode);
map.on('click',e=>{if(localMode&&(!eliminating||activeTab==='matches'))inspectLocal(e.latlng)});
map.on('moveend',drawLocal);
