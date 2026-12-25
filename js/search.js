function restore(){
  const q=new URLSearchParams(location.search||getSaved('view',''));
  if(!location.search&&(!q.has('city')||q.get('city')==='christchurch'))q.set('year','2023');
  dashboard.applyUrlState(q.toString());
  byId('available').checked=q.get('available')==='1';
  focusAreas=(q.get('focus')||'').split('|').filter(n=>S.some(s=>s.name===n));
  const ids=(q.get('group')||'').split('|');
  groupUrls=allHomes().filter(p=>ids.includes(String(p.id))).map(p=>p.url);
  const shared=(q.get('picks')||'').split('|');
  for(const p of allHomes())if(shared.includes(String(p.id))&&!loved().some(x=>x.url===p.url))loved().push(p);
  if(q.has('areas')){
    const names=q.get('areas').split('|').filter(n=>S.some(s=>s.name===n));
    stars[currentCity]=[...new Set([...favourites(),...names])];
  }
  for(const id of rentalControls)if(q.has(id)){
    if(id==='onlySaved')byId(id).checked=q.get(id)==='1';
    else if(id==='budget'||[...byId(id).options].some(o=>o.value===q.get(id)))byId(id).value=q.get(id);
  }
  const cuts=(q.get('limits')||'').split(',').map(Number);
  if(cuts.length===3&&cuts.every(Number.isFinite))ceilings.forEach((input,i)=>input.value=cuts[i]);
  for(const name of (q.get('hide')||'').split('|'))if(S.some(s=>s.name===name))hiddenDistricts.add(name);
  screenAreas();
  const legacy=eliminating&&!location.search&&!q.has('filtered');
  if(legacy){clearFocus();byId('onlySaved').checked=false;for(const k of Object.keys(placesData))cb(k).checked=false}
  if(eliminating){
    byId('cbRent').checked=true;
    if(legacy)clearFocus();
  }
  const requested=q.get('tab');
  tab(legacy?'homes':['homes','places','saved','matches'].includes(requested)?requested:eliminating?'homes':'matches');
  if(!legacy&&q.get('sheet')==='0')hideSheet();
  onLayerChange();
  const [lat,lon,z]=(q.get('view')||'').split(',').map(Number);
  if(!legacy&&Math.abs(lat)<=85&&Math.abs(lon)<=180&&z>=3&&z<=18)map.setView([lat,lon],z,{animate:false});
  else if(eliminating)byId('overview').click();
  else if(!q.has('select'))map.setView(CITIES[currentCity].center,CITIES[currentCity].zoom,{animate:false});
  const pin=(q.get('pin')||'').split(',').map(Number);
  if(localMode&&activeTab==='matches'&&pin.length===2&&pin.every(Number.isFinite))inspectLocal(L.latLng(...pin));
  ready=true;
  if(location.search&&servedLocally)history.replaceState(null,'',location.pathname);
  saveView();
}
restore();
map.on('moveend',saveView);
window.addEventListener('pagehide',saveView);
window.addEventListener('resize',()=>map.invalidateSize());
async function share(shortlist){
  const u=new URL(dashboard.getShareUrl());
  const names=favourites().filter(n=>!eliminating||byDistrict.has(S.find(s=>s.name===n)));
  if(shortlist){u.searchParams.set('areas',names.join('|'));u.searchParams.set('tab','saved');u.searchParams.set('picks',savedHomes().map(p=>p.id).join('|'))}
  const text=shortlist?[...names,...savedHomes().map(p=>p.ad+' '+p.url)].join('\n'):'';
  const url=u.href;
  try{
    if(navigator.share&&servedLocally)await navigator.share({title:'Suburb shortlist',text,url});
    else if(navigator.clipboard){await navigator.clipboard.writeText(text+'\n'+url);notifyUser('Copied. The recipient needs access to this dashboard.')}
    else prompt('Copy this link',url);
  }catch(e){if(e.name!=='AbortError')prompt('Copy this link',url)}
}
byId('shareView').onclick=()=>share(activeTab==='saved');
byId('shareSaved').onclick=()=>share(true);

// Keyboard dictation and typed input take the same local, deterministic path.
const phrases={
  price:/\b(affordability|affordable|cheap(er)?|land (price|value)s?|price(s)?( per (square met(re|er)|m²))?|property value)\b/,
  deprivation:/\b(deprivation|deprived|nz ?dep)\b/,
  vcrime:/\b(violent crime|violence|violent safety)\b/,pcrime:/\b(property crime|burglary|theft)\b/,
  school:/\b(school(s| decile)?)\b/,daycare:/\b(day ?care|child ?care|preschools?)\b/,
  walkability:/\b(walkability|walkable)\b/,access:/\b(buses|bus|public transport|transit)\b/,
  income:/\bincome\b/,youngfamilies:/\byoung famil(y|ies)\b/,
  socialhousing:/\bsocial housing\b/,playgrounds:/\b(play ?grounds?|play areas?)\b/,
  activities:/\b(kids?('s)? (events?|activities|centres?|centers?)|play ?cent(re|er)s?|indoor play|museums?|pools?|activities|family outings)\b/,
  towers:/\b((bell|clock) ?towers?|bells?)\b/,churches:/\b(church(es)?|cathedrals?)\b/,
  libraries:/\blibrar(y|ies)\b/,montessori:/\bmontessori\b/,gyms:/\bgyms?\b/,
  supermarkets:/\b(supermarkets?|groceries)\b/,doctors:/\b(doctors?|gps?)\b/,hospitals:/\bhospitals?\b/,
  cyclelanes:/\b(cycle lanes?|bike paths?)\b/,evchargers:/\bev chargers?\b/
};
function searchHomes(raw){
  if(/^elimination( mode)?$/i.test(raw.trim())&&localAvailable())return tab('matches');

  const numbers=['zero','one','two','three','four','five','six','seven','eight','nine','ten'];
  let q=raw.toLowerCase().replace(/(\d),(?=\d{3})/g,'$1').replace(/\b(zero|one|two|three|four|five|six|seven|eight|nine|ten)\b/g,n=>numbers.indexOf(n)).replace(/(\d) hundred/g,'$100').replace(/montessori schools?/g,'montessori');
  if(/^(reset|clear( filters)?|start over)[.!]?$/.test(q)){
    byId("available").checked=false;clearFocus();rentalControls.forEach(id=>{const el=byId(id);if(el.options)el.selectedIndex=0;else{el.value='';el.checked=false}});
    for(const id of Object.values(weightIds))byId(id).value=byId(id).defaultValue;
    sel=null;byId('suburbInfo').hidden=true;dashboard.setLayers(['price','deprivation','rentals']);tab(eliminating?'homes':'matches');byId('overview').click();notifyUser('Reset filters. Shortlist kept.');return;
  }
  const beds=q.match(/(\d+)\s*[-+ ]*bed/), baths=q.match(/(\d+)\s*[-+ ]*bath/);
  const max=q.match(/(?:under|below|up to|max(?:imum)?(?: of)?|budget(?: of)?|less than|no more than)\s*\$?\s*(\d{2,5})/)||q.match(/\$(\d{3,4})\s*(?:per week|a week|weekly|\/wk|or less)/);
  const names=S.filter(s=>q.includes(s.name.toLowerCase())).filter(s=>!S.some(t=>t!==s&&t.name.includes(s.name)&&q.includes(t.name.toLowerCase())));
  if(eliminating&&names.some(s=>!byDistrict.has(s)))return notifyUser('Outside your area filters');
  const saved=/short ?list|favou?rites|saved/.test(q);
  const wantRental=beds||baths||max||/\bfurnished\b/.test(q)||/rent(al)?s?|homes?|houses?|properties/.test(q);
  const keys=Object.keys(phrases).filter(k=>phrases[k].test(q));
  const priorities=keys.filter(k=>fields[k]), nearby=keys.find(k=>placesData[k]);
  const near=nearby&&/near|close to|within|walking distance/.test(q);
  const report=[];
  if(/\b(exclude|except|avoid|without|no (?!more)|not |higher deprivation|expensive|over \$)/.test(q))return notifyUser('Exclusions and minimum prices aren’t supported. Use the controls to refine the search.');
  if((beds&&+beds[1]>5)||(baths&&+baths[1]>3))return notifyUser('Search supports up to 5+ beds and 3+ baths.');
  if(!keys.length&&!wantRental&&!saved&&!names.length)return notifyUser('No change. Try “Ilam”, “3 beds under $700” or “low deprivation and walkability”.');
  if(priorities.length){
    Object.keys(fields).forEach(k=>cb(k).checked=false);cb('livability').checked=false;
    for(const k of priorities){
      const m=q.match(phrases[k]), before=q.slice(0,m.index), after=q.slice(m.index+m[0].length);
      const n=after.match(/^\s*(?:weight(?: of)?|at|:|=)\s*(10|\d)\b/);
      const w=n?+n[1]:/(prioriti[sz]e|prefer|mostly|focus on|emphasise)\s*(low |lower |high )?$/.test(before)||/^\s*(matters most|is most important)/.test(after)?10:5;
      byId(weightIds[k]).value=w;report.push(byId(weightIds[k]).previousElementSibling.textContent+' ×'+w);
    }
  }
  keys.forEach(k=>{cb(k).checked=true;if(!fields[k])report.push(cb(k).parentElement.querySelector('.ln').textContent)});
  if(wantRental||near){
    clearFocus();byId('cbRent').checked=true;
    if(/with (matching )?rentals|available rentals/.test(q))byId('available').checked=true;
    byId('minBeds').value=beds?beds[1]:0;byId('baths').value=baths?baths[1]:0;byId('budget').value=max?max[1]:'';
    byId('onlySaved').checked=saved;
    byId('rentType').value=/\bfurnished\b/.test(q)&&currentCity==='christchurch'?'furnished':'';
    if(byId('rentType').value)report.push('Chch Rentals furnished catalogue');
    byId('near').value='';
    if(near){
      const d=q.match(/(\d+(?:\.\d+)?)\s*(km|kilometres?|m|metres?)\b/);
      const metres=d?+d[1]*(d[2].startsWith('k')?1000:1):1000;
      byId('near').value=[500,1000,2000].includes(metres)?metres:1000;
      byId('nearWhat').value=nearby;report.push(byId('near').value+' m straight line');
    }
    if(beds)report.push(beds[1]+'+ beds');
    if(baths)report.push(baths[1]+'+ baths');
    if(max)report.push('≤ $'+max[1]+'/wk');
    if(saved)report.push('shortlist only');
  }
  if(names.length&&/\b(save|add|shortlist|favourite)\b/.test(q)){
    stars[currentCity]=[...new Set([...favourites(),...names.map(s=>s.name)])];putSaved('stars',stars);
  }
  onLayerChange();
  if(names.length){
    report.push(names.map(s=>s.name).join(', '));
    if(wantRental||near)openHomes(names.map(s=>s.name));
    else if(saved)tab('saved');
    else showDetail(names[0]);
    if(eliminating&&!wantRental&&!near)fitKept(byDistrict.get(names[0]));else if(!eliminating)fitAreas(names);
  }else if(wantRental||near){tab('homes');fitHomes(filteredRentals());report.push(filteredRentals().length+' rentals')}
  else if(saved)tab('saved');
  else if(priorities.length){tab('matches');fitAreas(ranking.slice(0,3))}
  else tab('places');
  notifyUser('Applied only '+(report.join(' · ')||'shortlist')+(keys.includes('price')?' · Property price/m², not land value.':''));
}
byId('ask').onsubmit=e=>{e.preventDefault();byId('request').blur();searchHomes(byId('request').value.trim())};
