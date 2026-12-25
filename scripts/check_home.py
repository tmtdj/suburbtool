"""Run against the local dashboard with Playwright Chromium and WebKit installed."""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright
base=sys.argv[1] if len(sys.argv)>1 else (Path(__file__).resolve().parents[1]/'index.html').as_uri()
with sync_playwright() as pw:
 for engine in [pw.webkit,pw.chromium]:
    mobile=engine.name=='webkit'
    browser=engine.launch()
    p=browser.new_page(viewport={'width':390,'height':844} if mobile else {'width':1280,'height':800},is_mobile=mobile,has_touch=mobile)
    errors=[]
    p.on('pageerror',lambda e: errors.append(str(e)))
    p.on('requestfailed',lambda r:print(r.url[:65],r.failure) if r.resource_type=='script' else None)
    p.goto(base,wait_until='domcontentloaded')
    ev=p.evaluate
    p.wait_for_timeout(650)
    print(engine.name,errors,ev('[ready,ranking.length,map.getSize(),document.body.scrollWidth]'))
    def shot(name):p.screenshot(path='/tmp/'+engine.name+name+'.png')
    shot('start')
    assert ev('document.body.scrollWidth<=innerWidth && ready')
    for w in [1,5,10]:
        ev(f'dashboard.setWeights({{price:{w},deprivation:{11-w}}})')
        assert ev('''S.every(s=>Math.abs(livScore(s)-100*((R.price.max-s.price)/(R.price.max-R.price.min)*weight('price')+(R.dep.max-s.dep)/(R.dep.max-R.dep.min)*weight('deprivation'))/11)<1e-6)''')
        print(ev('ranking.slice(0,3).map(s=>s.name)'))
        assert ev("dashboard.rank('livability').best[0].name===ranking[0].name&&document.querySelectorAll('.winner').length===3")
    ev('dashboard.setWeights({price:0,deprivation:0})')
    assert ev("ranking.length===0")
    ev("dashboard.setWeights({price:5,deprivation:5})")
    p.fill('#request','Ilam')
    p.click('#ask button')
    p.click('#detailSave',timeout=4000)
    p.click('[data-tab=saved]')
    shot('saved')
    p.click('#savedList>button')
    assert ev('filteredRentals().every(p=>areaOf(p).name==="Ilam")')
    p.click('#rentalList .star')
    ev("map.setView([-43.52,172.58],14,{animate:false});saveView()")
    print(ev('[getSaved("view",null),loved().length]'))
    p.reload(wait_until='domcontentloaded')
    print(errors,ev('[favourites(),activeTab,map.getZoom(),loved().length]'))
    assert ev('activeTab==="homes"&&favourites().includes("Ilam")&&loved().length===1&&map.getZoom()===14')
    p.fill('#request','three bedrooms under $700 near playgrounds')
    p.click('#ask button')
    assert ev('minBeds()===3&&budget.value==="700"&&near.value==="1000"&&cb("playgrounds").checked')
    shot('search')
    url=ev('dashboard.getShareUrl()')
    p.goto(url,wait_until='domcontentloaded')
    assert ev('minBeds()===3&&budget.value==="700"&&near.value==="1000"&&cb("playgrounds").checked')
    ev("dashboard.setCity('wellington');dashboard.selectSuburb(S[0].name);dashboard.setCity('christchurch');dashboard.setLayers(['price','deprivation','rentals']);dashboard.selectSuburb('Ilam')")
    p.click('[data-tab=places]')
    shot('places')
    ev("searchHomes('rentals in Ilam')")
    assert ev('filteredRentals().length && filteredRentals().every(p=>areaOf(p).name==="Ilam")')
    ev("map.setZoom(15,{animate:false})")
    assert ev("rentG.getLayers().length<=filteredRentals().length")
    ev("searchHomes('deprivation weight 10 and land value weight 2')")
    assert ev("weight('price')===2&&weight('deprivation')===10")
    ev("searchHomes('reset');dashboard.setLayers(['price','deprivation','playgrounds']);dashboard.setYear(2018);dashboard.setYear(2023)")
    assert ev("dashboard.getPois('playgrounds').length>100&&familyG.getLayers().length>0")
    ev("searchHomes('reset');searchHomes('furnished rentals')")
    assert ev("filteredRentals().length && filteredRentals().every(p=>p.starting)")
    p.select_option('#rentType','standard')
    assert ev("filteredRentals().length && filteredRentals().every(p=>!p.starting)")
    assert ev("new URL(dashboard.getShareUrl()).searchParams.get('rentType')==='standard'")
    print('rentals / furnished / other',ev('[allHomes().length,allHomes().filter(p=>p.starting).length,filteredRentals().length]'))
    from agent_search import PUBLIC,find_homes
    spec=dict(weights={"deprivation":10,"price":2},available_only=True,min_beds=3,max_rent=700,near="playgrounds")
    r=find_homes(**spec)
    p.goto(r["map_url"].replace(PUBLIC,base),wait_until='domcontentloaded')
    assert ev("filteredRentals().length")==r["matching_listings"]
    assert ev("ranking.slice(0,10).map(s=>s.name)")==[s["name"] for s in r["suburbs"]]
    print('Agent and map agree',r['matching_listings'],r['suburbs'][0]['name'])
    ev("""tab('matches');dashboard.setLayers([...Object.keys(fields),'rentals']);
           byId('allRanks').click();one('.sidebar').scrollTop=99999;window.scrollTo(0,99999)""")
    assert ev("scrollY===0 && document.documentElement.scrollHeight===innerHeight && one('.sidebar').scrollTop>0")
    ev("cb('socialhousing').focus()")
    p.keyboard.press('Space')
    assert ev("!cb('socialhousing').checked && scrollY===0 && one('header').getBoundingClientRect().top===0")
    ev("map.setView([-43.545,172.6],11,{animate:false})")
    assert ev("""rentalGroups(filteredRentals()).flat().length===filteredRentals().length &&
        [...document.querySelectorAll('.rent-pin')].map(e=>e.getBoundingClientRect()).every((a,i,pins)=>
          pins.slice(i+1).every(b=>a.right<=b.left||b.right<=a.left||a.bottom<=b.top||b.bottom<=a.top))""")
    assert not errors,errors
    browser.close()
