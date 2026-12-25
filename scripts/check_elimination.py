from pathlib import Path
import sys
from playwright.sync_api import sync_playwright
base=sys.argv[1] if len(sys.argv)>1 else Path('index.html').resolve().as_uri()
with sync_playwright() as pw:
 for engine in [pw.webkit,pw.chromium]:
    mobile=engine.name=='webkit'
    browser=engine.launch()
    p=browser.new_page(viewport={'width':390,'height':844} if mobile else {'width':1280,'height':800},is_mobile=mobile,has_touch=mobile)
    p.set_default_timeout(7000)
    errors=[]
    p.on('pageerror',lambda e: errors.append(str(e)))
    p.goto(base+'?layers=deprivation,price,rentals,playgrounds,churches,cyclelanes',wait_until='domcontentloaded')
    ev=p.evaluate
    print(engine.name,errors)
    p.click('#eliminate')
    p.wait_for_timeout(600)
    print(ev('[kept.size,[...byDistrict.keys()].map(s=>s.name),map.getZoom(),map.getSize()]'),errors)
    p.screenshot(path='/tmp/'+engine.name+'elim.png')
    assert ev('kept.size>0 && byDistrict.size<10 && pinGroups.every(g=>!map.hasLayer(g)) && !map.hasLayer(polyG)')
    assert ev('document.querySelectorAll(".keptName").length>0 && [...kept].every(a=>a.decile<=2 && districtFor(a).vcrime<=.3 && districtFor(a).pcrime<=1.1)')
    p.click('#keptList .star >> nth=0')
    assert ev('document.querySelector("#keptList .star").textContent==="★"')
    p.click('#keptList .star >> nth=0')
    sizes=[ev('kept.size')]
    for key in ['depLimit','violentLimit','propertyLimit']:
        ev("()=>{const el=byId('"+key+"');el.value=el.max;el.dispatchEvent(new Event('input'))}")
        sizes.append(ev('kept.size'))
    print(sizes)
    assert all(x<y for x,y in zip(sizes,sizes[1:]))
    url=ev('dashboard.getShareUrl()')
    p.goto(url,wait_until='domcontentloaded')
    if not ev('eliminating && limits().join(",")==="10,5,15"'):
        p.reload(wait_until='domcontentloaded')
    assert ev('eliminating && limits().join(",")==="10,5,15"')
    p.click('#resetLimits')
    if mobile:
        p.click('#mobileMap')
        p.click('#showLimits')
    p.click('#eliminate')
    assert ev('!eliminating && map.hasLayer(polyG) && pinGroups.every(g=>map.hasLayer(g))')
    assert not errors,errors
    browser.close()
