# SuburbTool

[Open the dashboard](https://tmtdj.github.io/suburbtool/)

Christchurch opens on matching rentals. Enter bedrooms and weekly budget or try “3 bedrooms under $700 near playgrounds”. Star a home to keep it. In Suburbs, tap a name to zoom, a count to see rentals, or Hide to remove that suburb. Hidden suburbs can be restored. Places keeps family destinations separate from rental pins.

The agent ranking uses a weighted average over selected criteria, normalised within each city. The initial weights are price and deprivation. Prices describe property per square metre. Historical years include modelled values and school deciles are from 2014.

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

Tap a highlighted area in Suburbs for its local score. The browser API supports `dashboard.localNZDep(lat, lon)`. Use `dashboard.getMatchingRentals()` for the current filtered rental list.

Source: [EHINZ small-area layer](https://services6.arcgis.com/ZVM1rEuVZjtC1Wwk/arcgis/rest/services/New_Zealand_Index_of_Deprivation_2023_WFL1/FeatureServer/0), University of Otago NZDep2023 and [Stats NZ](https://www.stats.govt.nz/information-releases/new-zealand-index-of-socioeconomic-deprivation-2023-census/) boundaries ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). The Christchurch extract rounds coordinates to six decimals. Rebuild with `python3 scripts/build_nzdep.py`. Some SA1s share scores. A pin identifies an area only, and approximate property locations can cross boundaries.

### Christchurch filters

The 2023 map and find_homes apply the following ceilings by default. Local NZDep is at most 3. Estimated 2025 violent and property victimisations per 100 residents are at most 0.9 and 2.9 respectively at suburb level. The wider SA2 social housing share is at most 2% (2023 Census, small counts may be understated). These are search preferences. They cannot establish street safety or distance to particular households. Only address or agency pins with matching data qualify. Browser exclusions and tighter limits are personal and can travel in a shared link. Raw feed exports retain all listings.

A small area is assigned to a suburb only when over 80% of its polygon overlaps that suburb and no other suburb also meets that threshold. Run `python3 scripts/match_small_areas.py` with Shapely 2 after changing either boundary dataset.
