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
    assert ev('eliminating && activeTab==="homes" && !map.hasLayer(polyG)')
    assert ev('filteredRentals().every(p=>allowedHome(p)&&!approximate(p))')
    assert ev('pinGroups.every(g=>g===rentG||!map.hasLayer(g))')
    p.click('[data-tab=matches]')
    p.wait_for_timeout(350)
    assert ev('document.querySelectorAll(".keptName").length>0 && [...kept].every(a=>a.decile<=3 && districtFor(a).vcrime<=.9 && districtFor(a).pcrime<=2.9 && socialByArea.get(a.name)<=2)')
    before=ev('filteredRentals().length')
    p.click('#keptList .hideDistrict')
    assert ev('hiddenDistricts.size===1 && [...byDistrict.keys()].every(s=>!hiddenDistricts.has(s.name))')
    assert ev('filteredRentals().length')<before
    p.reload(wait_until='domcontentloaded')
    assert ev('hiddenDistricts.size===1 && eliminating')
    p.click('[data-tab=matches]')
    p.click('#hiddenAreas summary')
    p.click('#hiddenAreas button')
    assert ev('filteredRentals().length')==before
    sizes=[ev('kept.size')]
    for key in ['depLimit','violentLimit','propertyLimit']:
        ev("()=>{const el=byId('"+key+"');el.value=el.min;el.dispatchEvent(new Event('input'))}")
        sizes.append(ev('kept.size'))
    print(sizes)
    assert sizes==sorted(sizes,reverse=True) and sizes[0]>sizes[-1]
    p.goto(ev('dashboard.getShareUrl()'),wait_until='domcontentloaded')
    assert ev('eliminating && limits().join(",")==="1,0,0"')
    p.click('#limits summary')
    p.click('#resetLimits')
    if mobile:
        p.click('#mobileMap')
    for tab in ['places','saved','homes','matches']:
        p.click('[data-tab='+tab+']')
        assert ev('eliminating && !map.hasLayer(polyG)')
    assert ev('filteredRentals().length')==before
    assert not errors,errors
    browser.close()
