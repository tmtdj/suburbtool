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
    assert ev('localMode && !map.hasLayer(polyG) && localGroup.getLayers().length>0 && dashboard.getShareUrl().includes("pin=")')
    assert '7036058' in p.inner_text('.depDetail')
    p.screenshot(path='/tmp/'+engine.name+'dep.png')
    p.click('#localDep',timeout=3000)
    assert ev('!localMode && map.hasLayer(polyG) && !localPin')
    p.click('#localDep')
    p.wait_for_timeout(350)
    p.locator('#map').click(position={'x':145,'y':270})
    assert ev('!!localPin')
    ev('dashboard.setYear(2018)')
    assert ev('!localMode && localSwitch.hidden')
    assert not errors,errors
    browser.close()
