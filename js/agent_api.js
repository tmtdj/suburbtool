// Agent-facing API for the dashboard: window.dashboard
//
// Loaded after the inline script so it can close over its top-level consts
// (S, R, CITIES, RENTALS, POI_*). Everything here returns plain JSON-safe
// values so an agent driving the page can read state and act on it without
// scraping the DOM.
//
// Every setter re-renders, so calls compose: setCity then setLayers then rank.
(function () {
  const LAYERS = {
    price:         {field: 'price', label: 'Price / m²', unit: 'NZD per m²', lowerIsBetter: true},
    euro:          {field: 'euro',  label: '% European ethnicity', unit: 'percent', lowerIsBetter: false},
    vcrime:        {field: 'vcrime', label: 'Violent crime', unit: 'estimated victimisations / 100 residents', lowerIsBetter: true},
    pcrime:        {field: 'pcrime', label: 'Property crime', unit: 'estimated victimisations / 100 residents', lowerIsBetter: true},
    deprivation:   {field: 'dep',   label: 'NZDep2023', unit: 'decile 1-10', lowerIsBetter: true},
    income:        {field: 'inc',   label: 'Median household income', unit: 'NZD / year', lowerIsBetter: false},
    youngfamilies: {field: 'yf',    label: 'Young families', unit: 'percent with under-5s', lowerIsBetter: false},
    daycare:       {field: 'dc',    label: 'Daycare centre count score', unit: 'score, observed range 1-15', lowerIsBetter: false},
    access:        {field: 'acc',   label: 'Public transport stop score', unit: 'score 1-10', lowerIsBetter: false},
    school:        {field: 'sch',   label: 'School decile', unit: 'decile 1-10', lowerIsBetter: false},
    walkability:   {field: 'walk',  label: 'Walkability', unit: 'score 1-10', lowerIsBetter: false},
    socialhousing: {field: 'sh',    label: 'Social housing', unit: '% of households (KO+council+community)', lowerIsBetter: true},
  };
  const WEIGHTS = weightIds;
  const aliases = {affordability:'price',violentCrime:'vcrime',propertyCrime:'pcrime',
    european:'euro',youngFamilies:'youngfamilies',ptAccess:'access'};
  const POI = {playgrounds:'cbplaygrounds',libraries:'cblibraries',activities:'cbactivities',towers:'cbtowers',mosques:'cbMosque', churches:'cbChurch', gyms:'cbGym',
    supermarkets:'cbSuper', hospitals:'cbHosp', doctors:'cbDoctor',
    montessori:'cbMont', rentals:'cbRent', evchargers:'cbEV',
    cyclelanes:'cbCycle'};

  // Captured up front: the page's own selectSuburb takes a suburb object, and
  // the api method below shares its name.
  const pageSelect = selectSuburb;
  const el = id => document.getElementById(id);
  const clean = s => { const o = Object.assign({}, s); delete o.coords; return o; };


  const api = {
    /** Layer definitions, units, and which direction is "good". */
    listLayers() { return LAYERS; },
    listPoiLayers() { return Object.keys(POI); },

    /** Everything about the current view in one call. */
    getState() {
      const active = [...document.querySelectorAll('.layer-toggle input:checked')]
        .map(e => e.value);
      return {
        city: currentCity,
        year: YEAR_STOPS[currentYearIdx],
        yearIndex: currentYearIdx,
        activeLayers: active.filter(v => v in LAYERS || v === 'livability'),
        activePoiLayers: active.filter(v => v in POI),
        selectedSuburb: sel ? sel.name : null,
        comparing: cmpList.map(s => s.name),
        suburbCount: S.length,
        minBeds: typeof minBeds === 'function' ? minBeds() : 0,
        weights: api.getWeights(),
      };
    },

    /** Suburb records for the current city, geometry stripped. */
    getSuburbs() { return S.map(clean); },

    getSuburb(name) {
      const s = S.find(x => x.name.toLowerCase() === String(name).toLowerCase());
      if (!s) return null;
      const out = clean(s);
      out.livability = +livScore(s).toFixed(1);
      out.percentiles = {};
      for (const [k, m] of Object.entries(LAYERS)) {
        const vals = S.map(x => x[m.field]).sort((a, b) => a - b);
        const below = vals.filter(v => v < s[m.field]).length;
        out.percentiles[k] = Math.round(below / (vals.length - 1) * 100);
      }
      return out;
    },

    /** Min/max per metric - the basis for the map's colour scaling. */
    getRanges() { return R; },

    /** Best and worst suburbs on one metric. Direction is handled for you. */
    rank(layer, n) {
      n = n || 10;
      if (layer === 'livability') {
        const r = ranking.map(s => ({name:s.name,value:+livScore(s).toFixed(1)}));
        return {layer, unit: 'score 0-100', best: r.slice(0, n), worst: r.slice(-n).reverse()};
      }
      const m = LAYERS[layer];
      if (!m) throw new Error(`unknown layer '${layer}'; try ${Object.keys(LAYERS).join(', ')}`);
      const rows = S.map(s => ({name: s.name, value: s[m.field]}))
        .sort((a, b) => a.value - b.value);
      const best = m.lowerIsBetter ? rows.slice(0, n) : rows.slice(-n).reverse();
      const worst = m.lowerIsBetter ? rows.slice(-n).reverse() : rows.slice(0, n);
      return {layer, label: m.label, unit: m.unit, lowerIsBetter: m.lowerIsBetter, best, worst};
    },

    /** Side-by-side on every metric, plus the livability score. */
    compare(names) {
      return names.map(n => api.getSuburb(n)).filter(Boolean);
    },

    /** Filter suburbs by metric thresholds, e.g.
     *  query({school: {min: 8}, price: {max: 6000}, sort: 'livability'}) */
    query(spec) {
      spec = spec || {};
      let rows = S.filter(s => Object.entries(spec).every(([k, cond]) => {
        const m = LAYERS[k];
        if (!m || typeof cond !== 'object') return true;
        const v = s[m.field];
        return (cond.min == null || v >= cond.min) && (cond.max == null || v <= cond.max);
      }));
      rows = rows.map(s => {
        const o = clean(s);
        o.livability = +livScore(s).toFixed(1);
        return o;
      });
      const sortBy = spec.sort || 'livability';
      const m = LAYERS[sortBy];
      rows.sort((a, b) => m ? (m.lowerIsBetter ? a[m.field] - b[m.field] : b[m.field] - a[m.field])
                            : b.livability - a.livability);
      return rows;
    },

    // --- point-of-interest + rental layers ---
    getPois(layer) {
      const src = {...familyData,mosques: typeof POI_MOSQUES !== 'undefined' && POI_MOSQUES,
        churches: typeof POI_CHURCHES !== 'undefined' && POI_CHURCHES,
        gyms: typeof POI_GYMS !== 'undefined' && POI_GYMS,
        supermarkets: typeof POI_SUPERMARKETS !== 'undefined' && POI_SUPERMARKETS,
        hospitals: typeof POI_HOSPITALS !== 'undefined' && POI_HOSPITALS,
        doctors: typeof POI_DOCTORS !== 'undefined' && POI_DOCTORS,
        montessori: typeof POI_MONTESSORI !== 'undefined' && POI_MONTESSORI,
        evchargers: typeof POI_EV !== 'undefined' && POI_EV}[layer];
      if (!src) throw new Error(`unknown POI layer '${layer}'`);
      return (src[currentCity] || []).slice();
    },

    getMatchingRentals() { return filteredRentals().map(p=>({...p})); },
    getRentals(opts) {
      opts = opts || {};
      const all = (typeof RENTALS !== 'undefined' && RENTALS[currentCity]) || [];
      const m = opts.minBeds != null ? opts.minBeds : 0;
      const rows = m ? all.filter(r => r.bed >= m) : all.slice();
      return {
        fetched: (typeof RENTALS_FETCHED !== 'undefined' && RENTALS_FETCHED[currentCity]) || null,
        total: all.length, count: rows.length, listings: rows,
      };
    },

    // --- setters: each one re-renders ---
    setCity(city) { switchCity(city); return api.getState(); },

    setYear(year) {
      const i = YEAR_STOPS.indexOf(+year);
      if (i < 0) throw new Error(`year must be one of ${YEAR_STOPS.join(', ')}`);
      applyYear(i);
      const sl = el('yearSlider'); if (sl) sl.value = i;
      return api.getState();
    },

    /** Replace the active layer set, e.g. setLayers(['school','rentals']). */
    setLayers(names) {
      const want = new Set(names || []);
      document.querySelectorAll('.layer-toggle input').forEach(cb => {
        cb.checked = want.has(cb.value);
      });
      onLayerChange();
      return api.getState();
    },

    toggleLayer(name, on) {
      const cb = [...document.querySelectorAll('.layer-toggle input')]
        .find(c => c.value === name);
      if (!cb) throw new Error(`unknown layer '${name}'`);
      cb.checked = on == null ? !cb.checked : !!on;
      onLayerChange();
      return api.getState();
    },

    setMinBeds(n) {
      const s = el('minBeds');
      if (!s) throw new Error('rentals layer not present');
      s.value = String(n);
      s.dispatchEvent(new Event('change'));
      return api.getRentals({minBeds: n});
    },

    getWeights() {
      const w = {};
      for (const [k, id] of Object.entries(WEIGHTS)) {
        const e = el(id); if (e) w[k] = +e.value;
      }
      return w;
    },

    /** Reweight the livability score, e.g. setWeights({school: 10, price: 2}). */
    setWeights(w) {
      for (const [k, v] of Object.entries(w || {})) {
        const id = WEIGHTS[aliases[k]||k];
        if (!id) throw new Error(`unknown weight '${k}'; try ${Object.keys(WEIGHTS).join(', ')}`);
        const e = el(id);
        e.value = String(v);
        }
      onLayerChange();
      return api.getWeights();
    },

    selectSuburb(name) {
      const s = S.find(x => x.name.toLowerCase() === String(name).toLowerCase());
      if (!s) throw new Error(`no suburb '${name}' in ${currentCity}`);
      showDetail(s);
      const poly = polyM[s.name];
      if (poly) {
        // invalidateSize first: without it a fitBounds during page load, before
        // Leaflet has measured its container, resolves to zoom 0.
        map.invalidateSize();
        const b = poly.getBounds();
        // maxZoom keeps a small suburb in context rather than filling the
        // screen with one polygon.
        if (b.isValid()) map.fitBounds(b, {padding: [40, 40], maxZoom: 13, animate: false});
      }
      return api.getSuburb(s.name);
    },

    /** Units, caveats and sources - read this before interpreting numbers. */
    localNZDep(lat,lon) {
      const area=areaAt(lat,lon);
      return area?{sa1:area.id,sa2:area.name,nzdep2023:area.decile}:null;
    },
    getContext() {
      return {
        cities: Object.keys(CITIES),
        layers: LAYERS,
        poiLayers: Object.keys(POI),
        yearStops: YEAR_STOPS.slice(),
        livability: 'Metrics are min-max normalised across the current city, ' +
          'flipped where lowerIsBetter, combined as a weighted mean, scaled 0-100. ' +
          'Weights come from the sliders - see getWeights().',
        caveats: [
          'School decile is the frozen 2014 value; deciles were replaced by the Equity Index in 2023.',
          'Suburbs are Statistics NZ SA2 areas and may not match colloquial names.',
          'Pre-2023 years are modelled from city-level trend multipliers, not measured per suburb.',
          'Suburbs with real=0 have estimated price data (hatched on the map).',
          'Rentals cover selected agency websites, not the whole market; no direct Trade Me feed.',
        ],
      };
    },
  };

  // --- URL state -----------------------------------------------------------
  // Lets an agent hand a human a link that opens the dashboard already
  // configured: ?city=christchurch&layers=school,rentals&minBeds=3&select=Ilam
  // Same vocabulary as the setters above.
  api.buildUrl = function (spec, base) {
    spec = spec || {};
    const q = new URLSearchParams();
    if (spec.city) q.set('city', spec.city);
    if (spec.year) q.set('year', spec.year);
    if (spec.layers) q.set('layers', spec.layers.join(','));
    if (spec.minBeds) q.set('minBeds', spec.minBeds);
    if (spec.select) q.set('select', spec.select);
    if (spec.compare && spec.compare.length) q.set('compare', spec.compare.join(','));
    if (spec.weights) {
      q.set('weights', Object.entries(spec.weights).map(([k, v]) => k + ':' + v).join(','));
    }
    const root = base || (location.href.split(/[?#]/)[0]);
    return root + '?' + q.toString();
  };

  /** A link that reproduces exactly what is on screen right now. */
  api.getShareUrl = function () {
    const st = api.getState();
    const result = new URL(api.buildUrl({
      city: st.city, year: st.year,
      layers: st.activeLayers.concat(st.activePoiLayers),
      minBeds: st.minBeds, select: st.selectedSuburb,
      compare: st.comparing, weights: st.weights,
    }));
    const q=result.searchParams, c=map.getCenter();
    q.set('view',[c.lat.toFixed(5),c.lng.toFixed(5),map.getZoom()].join(','));
    if(localMode&&!eliminating)q.set('local','1');
    if(eliminating){
      q.set('filtered','1');
      if(hiddenDistricts.size)q.set('hide',[...hiddenDistricts].join('|'));
    }
    if(eliminating||ceilings.some(i=>i.value!==i.defaultValue))q.set('limits',limits().join(','));
    if(localPin)q.set('pin',[localPin.lat,localPin.lng].join(','));
    q.set('tab',activeTab);
    if(byId('available').checked)q.set('available','1');
    q.set('sheet',+document.body.classList.contains('sheet'));
    for(const id of rentalControls)q.set(id,id==='onlySaved'?+byId(id).checked:byId(id).value);
    if(byId('onlySaved').checked||activeTab==='saved')q.set('areas',favourites().filter(n=>!eliminating||byDistrict.has(S.find(s=>s.name===n))).join('|'));
    if(focusAreas.length)q.set('focus',focusAreas.join('|'));
    if(groupUrls.length)q.set('group',allHomes().filter(p=>groupUrls.includes(p.url)).map(p=>p.id).join('|'));
    return result.href;
  };

  api.applyUrlState = function (search) {
    const q = new URLSearchParams(search != null ? search : location.search);
    if (!q.toString()) return null;
    const applied = [];
    try {
      if (q.get('city') && q.get('city') !== currentCity) {
        api.setCity(q.get('city')); applied.push('city');
      }
      if (q.get('weights')) {
        const w = {};
        q.get('weights').split(',').forEach(p => {
          const [k, v] = p.split(':');
          if (k && v != null) w[k] = +v;
        });
        api.setWeights(w); applied.push('weights');
      }
      if (q.get('year')) { api.setYear(+q.get('year')); applied.push('year'); }
      if (q.has('layers')) {
        api.setLayers(q.get('layers').split(',').filter(Boolean)); applied.push('layers');
      }
      // After setLayers, since it re-renders the rental markers.
      if (q.get('minBeds')) { api.setMinBeds(+q.get('minBeds')); applied.push('minBeds'); }
      if (q.get('compare')) {
        cmpList = q.get('compare').split(',')
          .map(n => S.find(s => s.name.toLowerCase() === n.trim().toLowerCase()))
          .filter(Boolean).slice(0, 5);
        renderCmpTags(); renderCmpChart(); applied.push('compare');
      }
      if (q.get('select')) { api.selectSuburb(q.get('select')); applied.push('select'); }
    } catch (e) {
      console.warn('dashboard: could not apply URL state -', e.message);
    }
    return applied;
  };

  window.dashboard = api;

})();
