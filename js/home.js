const byId=id=>document.getElementById(id);
const one=q=>document.querySelector(q);
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const safeUrl=url=>/^https?:\/\//i.test(url)?esc(url):'#';
const weightIds={price:'wP',vcrime:'wVC',pcrime:'wPC',deprivation:'wD',euro:'wDiv',income:'wInc',youngfamilies:'wYF',daycare:'wDC',access:'wAcc',school:'wSch',walkability:'wHaz',socialhousing:'wSoc'};
const fields={...LAYER_BIT,socialhousing:'sh'};
const weight=k=>+byId(weightIds[k]).value;
const formatScore=v=>Number.isFinite(v)?v.toFixed(1):'—';
const familyData={playgrounds:POI_PLAYGROUNDS,libraries:POI_LIBRARIES,activities:POI_ACTIVITIES,towers:POI_TOWERS};
const placesData={...familyData,churches:POI_CHURCHES,montessori:POI_MONTESSORI};
const familyNames={playgrounds:'Playgrounds',libraries:'Libraries',activities:'Play centres, pools & outings',towers:'Bell & clock towers'};
const familyG=L.layerGroup().addTo(map);
const scores=new Map();
let eligibleAreas=new Set();
byId('available').onchange=()=>{onLayerChange();fitAreas(ranking.slice(0,3))};
if(location.hostname.endsWith('.github.io')){
  byId('btnRent').textContent='↻ Refresh via GitHub';
  byId('btnRent').insertAdjacentHTML('afterend','<small>Updates daily · Sign in to GitHub and choose Run workflow to update now.</small>');
}
let focusAreas=[],groupUrls=[],ranking=[],metrics=[],combined=false,updating=false,expanded=false,activeTab='matches',ready=false;
const getSaved=(key,defaultValue)=>{try{return JSON.parse(localStorage.getItem('suburb.'+key))??defaultValue}catch{return defaultValue}};
const putSaved=(key,value)=>{try{localStorage.setItem('suburb.'+key,JSON.stringify(value))}catch{notifyUser('This browser blocked saving. Share a link to keep this view.')}};
let stars=getSaved('stars',{}), homes=getSaved('homes',{});
const favourites=()=>stars[currentCity]??=[];
const loved=()=>homes[currentCity]??=[];
const isSaved=s=>favourites().includes(s.name);
const allHomes=()=>RENTALS[currentCity]||[];
const cb=k=>one('.layer-toggle input[value="'+k+'"]');
const panel=cb('price').closest('.panel');
byId('matches').append(panel);
const poiGroup=cb('gyms').closest('.collapse-body');
byId('places').append(poiGroup.previousElementSibling,poiGroup);
for(const [k,name] of Object.entries(familyNames)){
  byId('family').insertAdjacentHTML('beforeend','<label class="layer-toggle"><input type="checkbox" value="'+k+'" id="cb'+k+'"><div class="lc lc-rent">✓</div><div class="ln">'+name+'</div></label>');
  cb(k).onchange=onLayerChange;
}
for(const k of ['churches','montessori'])byId('family').append(cb(k).parentElement);
byId('family').insertAdjacentHTML('beforeend','<small>OpenStreetMap · Check opening times and public access with the venue.</small>');
byId('places').append(one('.source-panel'));
panel.prepend(byId('wtPanel'));
cb('price').parentElement.after(cb('deprivation').parentElement);
for(const [k,id] of Object.entries(weightIds)){
  const input=byId(id);
  input.previousElementSibling.htmlFor=id;
  input.oninput=()=>{buildMap();updateLegend();renderTable();renderRanking()};
}
byId('wtPanel').querySelector('p').textContent='Importance · 0 ignores a priority';
byId('top3').innerHTML='<button id="equal">Equal weights</button>';
byId('equal').onclick=()=>{metrics.forEach(k=>byId(weightIds[k]).value=5);onLayerChange()};
function computeMatches(){
  const active=getActive(), all=active.includes('livability');
  metrics=Object.keys(fields).filter(k=>all||active.includes(k));
  combined=all||metrics.length>1;
  byId('wtPanel').hidden=!combined;
  byId('wtPanel').style.display=combined?'block':'none';
  const total=metrics.reduce((v,k)=>v+weight(k),0);
  for(const [k,id] of Object.entries(weightIds)){
    byId(id).parentNode.style.display=metrics.includes(k)?'flex':'none';
    byId(id+'v').textContent=weight(k);
  }
  scores.clear();
  for(const s of S){
    let sum=0;
    for(const k of metrics){
      const f=fields[k],range=R[k==='socialhousing'?'social':f];
      const w=combined?weight(k):1;
      if(!w)continue;
      if(!Number.isFinite(s[f])){sum=NaN;break}
      const t=norm(s[f],range.min,range.max);
      sum+=w*(['price','vcrime','pcrime','deprivation','socialhousing'].includes(k)?1-t:t);
    }
    scores.set(s,metrics.length?100*sum/(combined?total:1):NaN);
  }
  eligibleAreas=new Set(allHomes().filter(eligible).map(areaOf));
  ranking=S.filter(s=>(!eliminating||byDistrict.has(s))&&Number.isFinite(livScore(s))&&(!byId('available').checked||eligibleAreas.has(s))).sort((a,b)=>livScore(b)-livScore(a)||a.name.localeCompare(b.name));
}
function clearFocus(){focusAreas=[];groupUrls=[]}
function resetCityControls(){
  byId('suburbInfo').hidden=true;
  clearFocus();
  byId('available').checked=false;byId('onlySaved').checked=false;
  byId('near').value='';byId('rentType').value='';
  expanded=false;
}
const matchesByHome=new WeakMap();
function areaOf(p){
  if(eliminating)return allowedHome(p)?districtFor(pointArea(p)):null;
  if(matchesByHome.has(p))return matchesByHome.get(p);
  const key=name=>name.toLowerCase().replace(/[^a-z0-9]/g,'');
  const label=['citycentrechristchurchcity','centralcity'].includes(key(p.sub))?'christchurchcentral':key(p.sub);
  const sub=S.find(s=>key(s.name)===label)||S.find(s=>s.coords.some(r=>pointInRing(p.lat,p.lon,r)));
  matchesByHome.set(p,sub);
  return sub;
}
const approximate=p=>!['Address','Agency pin'].includes(p.acc);
function eligible(p){
  if(!allowedHome(p))return false;
  const type=byId('rentType').value;
  if(type && (type==='furnished')!==Boolean(p.starting))return false;
  const max=+byId('budget').value, distance=+byId('near').value;
  if((max>0&&!(p.rent>0&&p.rent<=max))||(minBeds()&&!(p.bed>=minBeds()))||(+byId('baths').value&&!(p.bath>=+byId('baths').value)))return false;
  return !distance||(!approximate(p)&&(placesData[byId('nearWhat').value][currentCity]||[]).some(t=>map.distance([p.lat,p.lon],[t.lat,t.lon])<=distance));
}
function filteredRentals(){
  return allHomes().filter(p=>eligible(p)&&
    (!focusAreas.length||focusAreas.includes(areaOf(p)?.name))&&
    (!groupUrls.length||groupUrls.includes(p.url))&&(!byId('onlySaved').checked||favourites().includes(areaOf(p)?.name)));
}
function wireStar(btn,s){
  btn.textContent=isSaved(s)?'★':'☆';
  btn.className='star';
  btn.setAttribute('aria-label',(isSaved(s)?'Remove ':'Save ')+s.name);
  btn.onclick=()=>{
    stars[currentCity]=isSaved(s)?favourites().filter(n=>n!==s.name):[...favourites(),s.name];
    putSaved('stars',stars);onLayerChange();
  };
}
function suburbRow(s,i,rows){
  const el=document.createElement('div'),count=rows.filter(p=>areaOf(p)===s);
  el.className='row';
  const facts=metrics.filter(k=>!combined||weight(k)).slice(0,3).map(k=>{
    const v=s[fields[k]];
    return k==='price'?'$'+v.toLocaleString()+'/m²':k==='deprivation'?'NZDep '+v:byId(weightIds[k]).previousElementSibling.textContent+' '+v;
  });
  el.innerHTML='<button class="pick"><b>'+(i>=0?(i+1)+'. ':'')+esc(s.name)+'</b><small>'+esc(facts.join(' · '))+(isEstimated(s,metrics.filter(k=>!combined||weight(k)))?' · est.':'')+'</small></button><span>'+formatScore(livScore(s))+'</span><button class="count">'+count.length+' rentals</button><button></button>';
  el.firstChild.onclick=()=>showDetail(s,true);
  el.querySelector('.count').onclick=()=>openHomes([s.name]);
  wireStar(el.lastChild,s);
  return el;
}
function renderRanking(){
  byId('family').querySelector('h3').textContent=currentCity==='christchurch'?'Family outings · Christchurch':'Local places';
  for(const k of Object.keys(familyData))cb(k).parentElement.hidden=currentCity!=='christchurch';
  const rows=allHomes().filter(eligible), box=byId('rankPanel');
  byId('whyHomes').hidden=!eliminating;
  if(eliminating)renderAreas(rows);
  const list=ranking.length?ranking:S.filter(s=>!byId("available").checked||eligibleAreas.has(s)).sort((a,b)=>a.name.localeCompare(b.name));
  box.innerHTML='<h3>'+(ranking.length?'Best matches · out of 100':!list.length?'No matching rentals':metrics.length?'Increase a weight to rank':'Select priorities below')+'</h3>';
  list.slice(0,expanded?list.length:3).forEach(s=>box.append(suburbRow(s,ranking.indexOf(s),rows)));
  byId('allRanks').textContent=expanded?'Show fewer':'All '+list.length+' suburbs';
  byId('fitBest').hidden=!ranking.length;
  const saved=byId('savedList');
  saved.innerHTML='<h3>Shortlisted suburbs</h3>';
  const chosen=S.filter(s=>isSaved(s)&&(!eliminating||byDistrict.has(s))).sort((a,b)=>livScore(b)-livScore(a));
  if(!chosen.length)saved.insertAdjacentHTML('beforeend','<p>Tap ☆ beside a suburb to track its rentals here.</p>');
  chosen.forEach(s=>saved.append(eliminating?areaRow(s,rows):suburbRow(s,ranking.indexOf(s),rows)));
  const selected=rows.filter(p=>chosen.includes(areaOf(p)));
  if(chosen.length){
    const btn=document.createElement('button');
    btn.textContent='Map '+selected.length+' matching rentals';
    btn.onclick=()=>{clearFocus();byId('onlySaved').checked=true;byId('cbRent').checked=true;onLayerChange();tab('homes');fitHomes(selected)};
    saved.append(btn);

  }
  if(chosen.length&&currentCity==='christchurch'){
    const extra=document.createElement('details');
    extra.innerHTML='<summary>Check other rental sites</summary>';
    for(const s of chosen){
      const path=(['Lincoln','Prebbleton','Rolleston'].includes(s.name)?'selwyn/':'christchurch-city/')+s.name.toLowerCase().replaceAll(' ','-');
      extra.insertAdjacentHTML('beforeend','<p>'+esc(s.name)+' · <a target="_blank" rel="noopener" href="https://www.trademe.co.nz/a/property/residential/rent/canterbury/'+path+'">Trade Me ↗</a> · <a target="_blank" rel="noopener" href="https://www.realestate.co.nz/residential/rental/canterbury/'+path+'">realestate.co.nz ↗</a></p>');
    }
    saved.append(extra);
  }
  saved.insertAdjacentHTML('beforeend','<h3>Favourite rentals</h3>');
  const visibleSaved=savedHomes();
  if(!visibleSaved.length)saved.insertAdjacentHTML('beforeend','<p>Tap ☆ on a rental to keep it here.</p>');
  visibleSaved.forEach(p=>saved.append(homeRow(p)));
  if(eliminating&&(chosen.length<favourites().length||visibleSaved.length<loved().length))saved.insertAdjacentHTML('beforeend','<small>Saved items outside your area filters are hidden.</small>');
  one('[data-tab="saved"]').textContent='★ Saved '+(chosen.length+visibleSaved.length||'');
  if(sel){updating=true;selectSuburb(sel);updating=false}
  updateRentStatus();
  saveView();
}
function savedHomes(){
  return loved().map(p=>allHomes().find(x=>x.url===p.url)||p).filter(allowedHome);
}
function showDetail(s,zoom=false){
  if(eliminating){
    if(!byDistrict.has(s))return notifyUser('Outside your area filters');
    tab('matches');fitKept(byDistrict.get(s));return;
  }
  selectSuburb(s);
  if(zoom)map.setView(polyM[s.name].getBounds().getCenter(),13);
  tab('matches');
  const detail=byId('suburbInfo');
  byId('matches').prepend(detail);
  detail.hidden=false;
  one('.sidebar').scrollTop=0;
  saveView();
}
byId('suburbInfo').hidden=true;
byId('suburbInfo').querySelector('.collapse-hdr').onclick=()=>{byId('suburbInfo').hidden=true;sel=null;buildMap();saveView()};
function fitAreas(list){
  if(list.length)map.fitBounds(list.map(s=>polyM[s.name].getBounds()),{padding:[25,25],maxZoom:14,animate:false});
}
function fitHomes(list){
  if(list.length)map.fitBounds(list.map(p=>[p.lat,p.lon]),{padding:[38,32],maxZoom:16,animate:false});
  else if(eliminating)fitKept();else fitAreas(S.filter(isSaved));
}
byId('allRanks').onclick=()=>{expanded=!expanded;renderRanking()};
byId('fitBest').onclick=()=>{fitAreas(ranking.slice(0,3));hideSheet()};
byId('overview').onclick=()=>{if(eliminating&&['matches','places'].includes(activeTab))return fitKept();if(eliminating&&activeTab==='saved')return fitHomes(savedHomes());if(activeTab==='homes')fitHomes(filteredRentals());else fitAreas(activeTab==='saved'&&favourites().length?S.filter(isSaved):S)};
function tab(k){
  map.closePopup();
  activeTab=k;
  document.querySelectorAll('.page').forEach(el=>el.hidden=el.id!==k);
  document.querySelectorAll('[data-tab]').forEach(el=>el.classList.toggle('on',el.dataset.tab===k));
  document.body.classList.add('sheet');
  one('.sidebar').scrollTop=0;
  if(k==='homes')updateRentStatus();
  if(k==='places'&&eliminating&&!Object.keys(placesData).some(n=>cb(n).checked)){
    cb('playgrounds').checked=true;renderFamily();
  }
  if(eliminating)syncPins();
  map.invalidateSize({pan:false});saveView();
}
function hideSheet(){document.body.classList.remove('sheet');map.invalidateSize({pan:false});saveView()}
byId('mobileMap').onclick=hideSheet;
document.querySelectorAll('[data-tab]').forEach(el=>el.onclick=()=>{
  if(el.dataset.tab==='homes'&&activeTab!=='homes'){
    clearFocus();
    byId('cbRent').checked=true;onLayerChange();
  }
  tab(el.dataset.tab);
  if(eliminating)byId('overview').click();
});
function homeMarkup(p){
  return '<b>'+(p.starting&&p.rent?'From ':'')+(p.rent?'$'+esc(p.rent)+'/wk':'Rent unknown')+' · '+(p.bed??'?')+' bed · '+(p.bath??'?')+' bath</b><small>'+esc(p.ad||p.t)+(p.starting?' · Furnished':'')+(approximate(p)?' · approx.':'')+'</small>';
}
function homeRow(p){
  const row=document.createElement('div');
  row.className='row';
  row.innerHTML='<button class="pick">'+homeMarkup(p)+'</button><button class="star"></button>';
  row.firstChild.onclick=()=>{hideSheet();map.setView([p.lat,p.lon],16,{animate:false});popupHome(p)};
  wireHome(row.lastChild,p);
  return row;
}
function wireHome(button,p){
  const exists=loved().some(x=>x.url===p.url);
  button.textContent=exists?'★':'☆';
  button.setAttribute('aria-label',(exists?'Remove ':'Save ')+p.ad);
  button.onclick=()=>{
    homes[currentCity]=exists?loved().filter(x=>x.url!==p.url):[...loved(),p];
    putSaved('homes',homes);wireHome(button,p);renderRanking();if(eliminating&&activeTab==='saved')syncPins();
  };
}
function popupHome(p){
  const div=document.createElement('div');div.className='rent-pop';
  div.innerHTML=(p.img?'<img style="height:110px;object-fit:cover" alt="" src="'+safeUrl(p.img)+'">':'')+homeMarkup(p)+'<button class="star"></button>'+
   (allHomes().includes(p)?'':'<small>Missing from latest snapshot</small>')+
   (p.from?'<small>Available '+esc(p.from)+'</small>':'')+localReadout(p)+(approximate(p)?'':shReadout(p.lat,p.lon))+'<a href="'+safeUrl(p.url)+'" target="_blank" rel="noopener">'+esc(p.agency)+' ↗</a>';
  wireHome(div.querySelector('button'),p);
  L.popup({minWidth:200,maxHeight:260}).setLatLng([p.lat,p.lon]).setContent(div).openOn(map);
}
function listHomes(list,title){
  const box=byId('rentalList');
  box.innerHTML='<h3>'+esc(title)+' · '+list.length+'</h3>';
  if(!list.length)box.insertAdjacentHTML('beforeend','<p>No matching listings in this snapshot.</p>');
  [...list].sort((a,b)=>a.rent-b.rent).forEach(p=>box.append(homeRow(p)));
}
function openHomes(names,group=[]){
  focusAreas=names;groupUrls=group.map(p=>p.url);
  byId('cbRent').checked=true;byId('onlySaved').checked=false;
  onLayerChange();tab('homes');
  const list=filteredRentals();
  if(list.length)fitHomes(list);else if(eliminating)fitKept(byDistrict.get(S.find(s=>names.includes(s.name))));else fitAreas(S.filter(s=>names.includes(s.name)));
}
function updateRentStatus(){
  const rows=filteredRentals(), all=allHomes(), stamp=RENTALS_FETCHED[currentCity];
  const sources=typeof RENTAL_SOURCES==='undefined'?{}:RENTAL_SOURCES[currentCity]||{};
  const counts=Object.entries(sources);
  if(eliminating&&!byId('btnRent').disabled)rentStatus(stamp?'Agency listings · '+stamp.slice(0,10)+' · Partial coverage':'No snapshot');
  else if(!byId('btnRent').disabled){
    rentStatus(stamp?rows.length+' of '+all.length+' · '+rows.filter(approximate).length+' approximate · '+stamp.replace('T',' ')+
      ' · Partial market'+(counts.some(([,n])=>!n)?' · Some sources returned nothing':'')+(byId('near').value?' · Straight-line distance, approximate locations excluded.':''):'No connected feeds here.');
  }
  one('#sources small').textContent=(counts.length?'Before removing duplicates and out-of-area listings: '+counts.map(([name,n])=>name+' '+n).join(', '):[...new Set(all.map(p=>p.agency))].join(', '))+
    '. Filtered Christchurch counts use the mapped location. Missing values are excluded from active filters. Check availability with each agency.';
  const catalogue=all.filter(p=>p.starting).length;
  byId('rentType').closest('label').hidden=!catalogue;
  byId('rentType').options[2].text='Furnished catalogue ('+catalogue+')';
  if(catalogue)one('#sources small').textContent+=' Chch Rentals offers furnished accommodation at starting prices. Confirm the term, weekly price and availability. Other agencies may also have furnished homes.';
  const extras=+byId('baths').value>0||byId('rentType').value||byId('onlySaved').checked||byId('near').value;
  one('#moreFilters summary').textContent=extras?'More filters · active':'More filters';
  byId('clearRent').hidden=!(extras||minBeds()||byId('budget').value);
  listHomes(rows,focusAreas.join(', ')||(groupUrls.length?'Map group':byId('onlySaved').checked?'Shortlisted areas':'Matching rentals'));
  if(focusAreas.length||groupUrls.length){
    const back=document.createElement('button');back.textContent='Show all matching suburbs';
    back.onclick=()=>{clearFocus();onLayerChange();fitHomes(filteredRentals())};
    byId('rentalList').prepend(back);
  }
}
function clusters(list,size){
  const groups=new Map();
  for(const p of list){
    const pt=map.project([p.lat,p.lon]), key=Math.floor(pt.x/size)+':'+Math.floor(pt.y/size);
    if(!groups.has(key))groups.set(key,[]);
    groups.get(key).push(p);
  }
  return groups.values();
}
// Group by actual marker spacing so pins across a grid edge cannot overlap.
// Reserve the full cluster width even for a pin that starts as one home.
function rentalGroups(list){
  const anchors=[];
  for(const p of list){
    const point=map.project([p.lat,p.lon]).round();
    let nearest=null, best=Infinity;
    for(const a of anchors){
      const dx=Math.abs(a.point.x-point.x),dy=Math.abs(a.point.y-point.y);
      if(dx>=72||dy>=32)continue;
      const distance=dx*dx+dy*dy;
      if(distance<best){nearest=a;best=distance}
    }
    if(nearest)nearest.rows.push(p);
    else anchors.push({point,rows:[p]});
  }
  return anchors.map(a=>a.rows);
}
function drawRentals(list=filteredRentals()){
  if(eliminating&&activeTab==='saved')list=savedHomes();
  if(eliminating&&!['homes','saved'].includes(activeTab))return;
  for(const group of rentalGroups(list)){
    const p=group[0], multi=group.length>1;
    const icon=L.divIcon({className:multi?'rent-pin group':'rent-pin',html:multi?group.length+' homes':(p.rent?'$'+p.rent+(p.starting?'+':''):'?'),iconSize:[multi?68:50,25]});
    L.marker([p.lat,p.lon],{icon,zIndexOffset:1000,title:multi?'View rentals':p.ad}).on('click',()=>{
      if(!multi){hideSheet();popupHome(p)}
      else openHomes([],group);
    }).addTo(rentG);
  }
}
const playSwitch=byId('showPlaygrounds');
playSwitch.onclick=()=>cb('playgrounds').click();
function renderFamily(){
  playSwitch.hidden=currentCity!=='christchurch';
  playSwitch.setAttribute('aria-pressed',String(cb('playgrounds').checked));
  familyG.clearLayers();
  for(const [k,data] of Object.entries(familyData)){
    if(!cb(k).checked)continue;
    for(const group of clusters((data[currentCity]||[]).filter(p=>!eliminating||insideArea(p)),map.getZoom()<13?94:map.getZoom()<15?53:20)){
      const p=group[0],multi=group.length>1;
      const icon=L.divIcon({className:'familyPin '+k,html:({playgrounds:'☀',libraries:'▤',towers:'♜',activities:'◆'})[k]+(multi?group.length:''),iconSize:[30,28]});
      const pin=L.marker([p.lat,p.lon],{icon,title:familyNames[k]}).addTo(familyG);
      if(multi&&map.getZoom()<18)pin.on('click',()=>map.setView([p.lat,p.lon],map.getZoom()+2));
      else pin.bindPopup(group.map(t=>'<a target="_blank" rel="noopener" href="https://www.openstreetmap.org/'+t.osm+'">'+esc(t.n)+' ↗</a>').join('<br>'));
    }
  }
}
function labelZoom(){byId('map').classList.toggle('quiet',map.getZoom()<13)}
labelZoom();
map.on('zoomend',()=>{labelZoom();renderFamily();rentG.clearLayers();if(eliminating||byId('cbRent').checked)drawRentals()});
const clearRent=document.createElement('button');
clearRent.id='clearRent';clearRent.textContent='Clear filters';
one('.rent-bar').insertBefore(clearRent,byId('rentStatus'));
clearRent.onclick=()=>{
  for(const id of rentalControls){
    const input=byId(id);
    if(input.options)input.selectedIndex=0;else{input.value='';input.checked=false}
  }
  clearFocus();byId('moreFilters').open=false;onLayerChange();fitHomes(filteredRentals());
};
const rentalControls=['rentType','minBeds','budget','baths','onlySaved','near','nearWhat'];
for(const id of rentalControls)byId(id).onchange=()=>{
  if(id==='onlySaved')clearFocus();
  byId('cbRent').checked=true;
  if(byId('near').value)cb(byId('nearWhat').value).checked=true;
  onLayerChange();
  if(eliminating&&activeTab==='homes')fitHomes(filteredRentals());
};
let notice;
function notifyUser(text){
  const msg=byId('message');msg.textContent=text;msg.hidden=false;
  clearTimeout(notice);notice=setTimeout(()=>msg.hidden=true,7000);
}
byId('message').onclick=()=>byId('message').hidden=true;
function saveView(){
  if(!ready)return;
  putSaved('view',dashboard.getShareUrl().split('?')[1]);
}
