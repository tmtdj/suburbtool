from pathlib import Path
import sys
from playwright.sync_api import sync_playwright
base=sys.argv[1] if len(sys.argv)>1 else Path('index.html').resolve().as_uri()
with sync_playwright() as pw:
 for engine in [pw.webkit,pw.chromium]:
    mobile=engine.name=='webkit'
    browser=engine.launch()
    p=browser.new_page(viewport={'width':390,'height':844} if mobile else {'width':1280,'height':800},is_mobile=mobile,has_touch=mobile)
    errors=[]
    p.on('pageerror',lambda e: errors.append(str(e)))
    p.goto(base+'?local=1&sheet=0&view=-43.5181,172.6600,16&pin=-43.5181,172.6600',wait_until='domcontentloaded')
    p.wait_for_timeout(800)
    print(engine.name,errors)
    ev=p.evaluate
    assert ev('dashboard.localNZDep(-43.5181,172.6600).nzdep2023===10')
    assert ev('localMode && !map.hasLayer(polyG) && !localPin && !insideArea({lat:-43.5181,lon:172.6600})')
    ev("tab('matches');inspectLocal(L.latLng(-43.5181,172.6600))")
    assert ev('!localPin')
    ev('''const a=[...kept][0]; const xy=a.polys[0][0][0];map.setView([xy[1],xy[0]],15,{animate:false});''')
    assert ev('localGroup.getLayers().length>0')
    ev('dashboard.setYear(2018)')
    assert ev('!localMode && localSwitch.hidden')
    ev('dashboard.setYear(2023)')
    assert ev('eliminating && localMode')
    assert not errors,errors
    browser.close()
