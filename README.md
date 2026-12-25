# SuburbTool

[Open the dashboard](https://tmtdj.github.io/suburbtool/)

Choose suburb priorities, adjust their importance and star suburbs. Saved shows the number of matching properties in each suburb. Use Rentals to set your weekly budget, bedrooms, bathrooms and proximity to family venues. The text field accepts keyboard dictation and recognises phrases locally. Try “3 bedrooms under $700 near playgrounds” or “prioritise low deprivation and affordability”.

Scores use a weighted average over selected criteria, normalised within each city. Lower prices per square metre, deprivation, recorded crime and social housing shares score higher in the current model. Other selected metrics score higher for larger values. The default uses only price and deprivation. Prices describe property, not the underlying land. Hatched data includes estimates. Historical years are modelled and school deciles are from 2014.

Rental listings cover selected agencies. Check availability, addresses and suitability on the linked pages. Some pins indicate only a suburb. Distances are straight line and exclude suburb-only pins. Family places come from [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) under ODbL. Map tiles by CARTO and OpenStreetMap.

Favourites are stored in the browser. Shared links can contain suburb names, selected listings and map coordinates. They do not provide continuous sync.

## Running

Run `python3 scripts/serve.py` for the local web app. Use `python3 scripts/check_home.py` with Playwright, WebKit and Chromium installed to exercise the UI. Rental refresh requires lxml and Playwright Chromium.

GitHub Pages publishes on push. The [workflow](https://github.com/tmtdj/suburbtool/actions/workflows/pages.yml) also attempts a daily Christchurch refresh at 17:17 UTC and supports Run workflow. A failed refresh leaves the previous deployment available. Check the timestamp in Rentals.

## Agent access

Start with [llms.txt](https://tmtdj.github.io/suburbtool/llms.txt) and [JSON context](https://tmtdj.github.io/suburbtool/api/context.json). Static JSON files are regenerated with each deployment. The local tools read the files in your checkout, so check the snapshot date. An agent using the public JSON gets the deployed version.

For local MCP, set the command to `python3` and the argument to the absolute path of `scripts/mcp_server.py`. Restart the client after updating. Call `get_context`, then `find_homes`. For example, from the project directory you can use the same search directly.

```sh
python3 scripts/agent_search.py '{"weights":{"price":2,"deprivation":10},"min_beds":3,"max_rent":700,"near":"playgrounds","metres":1000,"available_only":true}'
```

With the local server running, POST the same JSON to `http://localhost:8000/api/find_homes`. The output contains ranked suburbs, full match counts, a bounded sample of listings, agency URLs and configured public map links. Supply `suburbs` as a list of names to compare a shortlist. Set `per_suburb` to 0 for counts only. No private local favourites are read.

Harcourts regional listings are matched against office feeds by ID. The Chch Rentals furnished catalogue uses advertised starting prices. Use `catalogue: "standard"` to exclude that catalogue. Individual listings from other agencies may be furnished as well.

### Christchurch small areas

Select **Local NZDep** in the 2023 view and tap a location. This replaces suburb colouring while retaining the sidebar rankings. The browser API supports `dashboard.localNZDep(lat, lon)`. A shared link can include `local=1&pin=latitude,longitude&view=latitude,longitude,16`.

Source: [EHINZ small-area layer](https://services6.arcgis.com/ZVM1rEuVZjtC1Wwk/arcgis/rest/services/New_Zealand_Index_of_Deprivation_2023_WFL1/FeatureServer/0), University of Otago NZDep2023 and [Stats NZ](https://www.stats.govt.nz/information-releases/new-zealand-index-of-socioeconomic-deprivation-2023-census/) boundaries ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). The Christchurch extract rounds coordinates to six decimals. Rebuild with `python3 scripts/build_nzdep.py`. Some SA1s share scores. A pin identifies an area only, and approximate property locations can cross boundaries.

### Elimination mode

Open `?city=christchurch&year=2023&eliminate=1&limits=2,0.3,1.1` for ceilings on SA1 deprivation decile, suburb violent crime and suburb property crime (estimated victimisations per 100 residents). All three limits are inclusive. These are adjustable examples. Grey also covers missing inputs, fallback crime values and uncertain boundary matches. A small area is assigned to a suburb only when over 80% of its polygon overlaps that suburb and no other suburb also meets that threshold. Run `python3 scripts/match_small_areas.py` with Shapely 2 after changing either boundary dataset.
