// Hard ceilings are independent of ranking weights. Only colour areas with all three inputs.
const ceilings=['depLimit','violentLimit','propertyLimit'].map(byId);
const pinGroups=[mosqueG,churchG,gymG,superG,hospG,montG,doctorG,rentG,evG,cycleG,familyG];

let eliminating=false, kept=new Set(), byDistrict=new Map();
const districtFor=a=>S.find(s=>s.name===areaMatches[a.id]);
function limits(){return ceilings.map(input=>+input.value)}
function crimeKnown(s){return s&&!!(s.real&RBIT.vcrime)&&Number.isFinite(s.vcrime)&&Number.isFinite(s.pcrime)}
function fitKept(areas=kept){
  if(areas.size)map.fitBounds([...areas].map(a=>a.bounds),{padding:[30,40],maxZoom:16,animate:false});
}
const socialByArea=new Map(SH_SA2.christchurch.map(a=>[a.name,a.pct]));
const hiddenDistricts=new Set(getSaved('hiddenDistricts',[]));
function hideDistrict(name,hide){
  if(hide)hiddenDistricts.add(name);else hiddenDistricts.delete(name);
  putSaved('hiddenDistricts',[...hiddenDistricts]);
  recalculate();
}
const pointAreas=new WeakMap();
function pointArea(p){
  if(!pointAreas.has(p))pointAreas.set(p,areaAt(p.lat,p.lon));
  return pointAreas.get(p);
}
function insideArea(p){return kept.has(pointArea(p))}
function allowedHome(p){return !eliminating||(!approximate(p)&&insideArea(p))}
function screenAreas(){
  eliminating=localAvailable();
  document.body.classList.toggle('eliminating',eliminating);
  byId('filteredAreas').hidden=!eliminating;
  kept.clear();byDistrict.clear();
  if(eliminating){
    const [dep,v,p]=limits();
    ceilings.forEach(input=>input.nextElementSibling.textContent=input.value);
    for(const a of smallAreas){
      if(!a.decile||a.decile>dep)continue;
      const s=districtFor(a);
      const share=socialByArea.get(a.name);
      if(!Number.isFinite(share)||share>2||hiddenDistricts.has(s?.name))continue;
      if(!crimeKnown(s)||s.vcrime>v||s.pcrime>p)continue;
      kept.add(a);
      if(!byDistrict.has(s))byDistrict.set(s,new Set());
      byDistrict.get(s).add(a);
    }
  }
  setLocalMode(eliminating);
  syncPins();
}
function syncPins(){
  for(const g of pinGroups){
    const visible=!eliminating||(g===rentG?activeTab==='homes'||activeTab==='saved':activeTab==='places');
    if(visible&&!map.hasLayer(g))g.addTo(map);
    if(!visible)map.removeLayer(g);
  }
  if(eliminating){
    rentG.clearLayers();
    if(activeTab==='homes'||activeTab==='saved')drawRentals();
    drawLocal();
  }
}
function areaRow(s,rows){
  const row=document.createElement('div'),count=rows.filter(p=>areaOf(p)===s).length;
  row.className='row';
  row.innerHTML='<button class="pick"><b>'+esc(s.name)+'</b></button><button class="count">'+count+' rental'+(count===1?'':'s')+'</button><button></button>';
  row.firstChild.onclick=()=>{if(activeTab!=='matches')tab('matches');hideSheet();fitKept(byDistrict.get(s))};
  const hide=document.createElement('button');
  hide.textContent='Hide';hide.className='hideDistrict';
  hide.setAttribute('aria-label','Hide '+s.name);
  hide.onclick=()=>hideDistrict(s.name,true);
  row.lastChild.before(hide);
  row.querySelector('.count').onclick=()=>openHomes([s.name]);
  wireStar(row.lastChild,s);
  return row;
}
function renderAreas(rows){
  const list=byId('keptList');
  list.replaceChildren();
  const hidden=one('#hiddenAreas div');
  hidden.replaceChildren();byId('hiddenAreas').hidden=!hiddenDistricts.size;
  for(const name of hiddenDistricts){
    const undo=document.createElement('button');
    undo.textContent='Restore '+name;undo.onclick=()=>hideDistrict(name,false);hidden.append(undo);
  }
  const [d,v,p]=limits();
  one('#whyHomes p').textContent='NZDep '+(d===1?'1':'1–'+d)+' locally. Suburb estimates per 100 residents are capped at '+v+' violent and '+p+' property victimisations (2025 inputs). Social housing is capped at 2% in the wider 2023 census area. Small counts may be understated. We exclude uncertain area matches and suburb-only pins. Agency pins can be imprecise.';
  byId('keptCount').textContent=byDistrict.size?byDistrict.size+' suburbs with matching areas':'No matches · check area filters';
  const districts=[...byDistrict.keys()];
  const counts=new Map(districts.map(s=>[s,rows.filter(p=>areaOf(p)===s).length]));
  districts.sort((a,b)=>counts.get(b)-counts.get(a)||livScore(b)-livScore(a)||a.name.localeCompare(b.name));
  for(const s of districts)list.append(areaRow(s,rows));
}
function eliminationDetail(a){
  const s=districtFor(a);
  return '<b>'+esc(s.name)+'</b><br>Local NZDep '+a.decile+'/10<br>Suburb crime per 100 residents<br>Violent '+s.vcrime+' · Property '+s.pcrime+'<br>2025 estimates<br>Social housing · '+socialByArea.get(a.name)+'% (2023 census area)';
}
function recalculate(){
  map.closePopup();clearFocus();screenAreas();onLayerChange();fitKept();
}
ceilings.forEach(input=>input.oninput=recalculate);
byId('resetLimits').onclick=()=>{ceilings.forEach(input=>input.value=input.defaultValue);recalculate()};

// One label per matching suburb, with room for map controls and adjacent names.
function labelKept(){
  if(!eliminating||activeTab!=='matches')return;
  const {x:w,y:h}=map.getSize(),used=[];
  for(const [s,areas] of [...byDistrict].sort((a,b)=>b[1].size-a[1].size)){
    const visible=[...areas].filter(a=>map.getBounds().contains(a.bounds.getCenter()));
    if(!visible.length)continue;
    const center=L.latLngBounds(visible.map(a=>a.bounds)).getCenter();
    const point=map.latLngToContainerPoint(center);
    if(point.x<50||point.x>w-50)continue;
    for(const dy of [-22,22]){
      const x=point.x,y=point.y+dy;
      if(y<64||y>h-65||used.some(p=>Math.abs(p.x-x)<108&&Math.abs(p.y-y)<27))continue;
      used.push({x,y});
      const icon=L.divIcon({className:'keptName',html:'<span>'+esc(s.name)+'</span>',iconSize:[110,20],iconAnchor:[55,10-dy]});
      L.marker(center,{icon,interactive:false,keyboard:false}).addTo(localGroup);
      break;
    }
    if(used.length>=Math.min(8,Math.ceil(w/78)))break;
  }
}
