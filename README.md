# SuburbTool

[Open the dashboard](https://tmtdj.github.io/suburbtool/)

Choose suburb priorities, adjust their importance and star suburbs. Saved shows the number of matching properties in each suburb. Use Rentals to set your weekly budget, bedrooms, bathrooms and proximity to family venues. The text field accepts keyboard dictation and recognises phrases locally. Try “3 bedrooms under $700 near playgrounds” or “prioritise low deprivation and affordability”.

Scores use a weighted average over selected criteria, normalised within each city. Lower prices per square metre, deprivation, recorded crime and social housing shares score higher in the current model. Other selected metrics score higher for larger values. The default uses only price and deprivation. Prices describe property, not the underlying land. Hatched data includes estimates. Historical years are modelled and school deciles are from 2014.

Rental listings cover selected agencies. Check availability, addresses and suitability on the linked pages. Some pins indicate only a suburb. Distances are straight line and exclude suburb-only pins. Family places come from [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) under ODbL. Map tiles by CARTO and OpenStreetMap.

Favourites are stored in the browser. Shared links can contain suburb names, selected listings and map coordinates. They do not provide continuous sync.

## Running

Run `python3 scripts/serve.py` for the local web app. Use `python3 scripts/check_home.py` with Playwright, WebKit and Chromium installed to exercise the UI. Rental refresh requires lxml and Playwright Chromium.

GitHub Pages publishes on push. The [workflow](https://github.com/tmtdj/suburbtool/actions/workflows/pages.yml) also attempts a daily Christchurch refresh at 17:17 UTC and supports Run workflow. A failed refresh leaves the previous deployment available. Check the timestamp in Rentals.
