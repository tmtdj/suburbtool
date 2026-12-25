// Hard ceilings are independent of ranking weights. Only colour areas with all three inputs.
const ceilings=['depLimit','violentLimit','propertyLimit'].map(byId);
const pinGroups=[mosqueG,churchG,gymG,superG,hospG,montG,doctorG,rentG,evG,cycleG,familyG];
const eliminateButton=byId('eliminate');
let eliminating=false, priorLocal=false, kept=new Set(), byDistrict=new Map();
const districtFor=a=>S.find(s=>s.name===areaMatches[a.id]);
function limits(){return ceilings.map(input=>+input.value)}
function crimeKnown(s){return s&&!!(s.real&RBIT.vcrime)&&Number.isFinite(s.vcrime)&&Number.isFinite(s.pcrime)}
function fitKept(areas=kept){
  if(areas.size)map.fitBounds([...areas].map(a=>a.bounds),{padding:[30,40],maxZoom:16,animate:false});
}
function recalculate(){
  map.closePopup();
  const [dep,v,p]=limits();
  ceilings.forEach(input=>input.nextElementSibling.textContent=input.value);
  kept.clear();byDistrict.clear();
  for(const a of smallAreas){
    if(!a.decile||a.decile>dep)continue;
    const s=districtFor(a);
    if(!crimeKnown(s)||s.vcrime>v||s.pcrime>p)continue;
    kept.add(a);
    if(!byDistrict.has(s))byDistrict.set(s,new Set());
    byDistrict.get(s).add(a);
  }
  byId('keptCount').textContent=kept.size?kept.size+' areas · '+byDistrict.size+' suburbs':'No matches · raise a limit';
  const list=byId('keptList');
  list.replaceChildren();
  for(const [s,areas] of [...byDistrict].sort(([a],[b])=>a.name.localeCompare(b.name))){
    const row=document.createElement('div');
    row.className='row';
    row.innerHTML='<button class="pick"><b>'+esc(s.name)+'</b><small>'+areas.size+' matching '+(areas.size===1?'area':'areas')+'</small></button><button></button>';
    row.firstChild.onclick=()=>{hideSheet();fitKept(areas)};
    const star=row.lastChild;
    wireStar(star,s);
    star.addEventListener("click",()=>wireStar(star,s));
    list.append(row);
  }
  drawLocal();saveView();
}
function eliminationDetail(a){
  const s=districtFor(a);
  const [d,v,p]=limits();
  const line=(label,n,max)=>'<br>'+label+' · '+(n==null?'unknown':n+(n>max?' > ':' ≤ ')+max);
  return '<b>'+(kept.has(a)?'Matches all limits':'Excluded')+' · '+esc(s?.name||a.name||'Unmatched area')+'</b>'+
    line('Local NZDep',a.decile,d)+(crimeKnown(s)?line('Violent',s.vcrime,v)+line('Property',s.pcrime,p)+
    '<br>Suburb estimates per 100 people':'<br>No reliable suburb match or crime data');
}
function eliminate(on,restore=false){
  if(on&&!localAvailable())return;
  if(on===eliminating)return;
  if(on)priorLocal=localMode;
  eliminating=on;
  map.closePopup();
  document.body.classList.toggle('eliminating',on);
  eliminateButton.textContent=on?'Exit elimination':'Elimination mode';
  eliminateButton.setAttribute('aria-pressed',String(on));
  for(const group of pinGroups)if(on)map.removeLayer(group);else group.addTo(map);
  setLocalMode(on||priorLocal);
  if(on){
    if(!restore)document.body.classList.add('sheet');
    one('.sidebar').scrollTop=0;
    map.invalidateSize({pan:false});
    recalculate();
    if(!restore)fitKept();
  }
  saveView();
}
eliminateButton.onclick=()=>eliminate(!eliminating);
byId('showLimits').onclick=()=>{
  document.body.classList.add('sheet');one('.sidebar').scrollTop=0;
  map.invalidateSize({pan:false});saveView();
};
ceilings.forEach(input=>input.oninput=recalculate);
byId('resetLimits').onclick=()=>{ceilings.forEach(input=>input.value=input.defaultValue);recalculate();fitKept()};

// One label per matching suburb, with room for map controls and adjacent names.
function labelKept(){
  if(!eliminating)return;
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
