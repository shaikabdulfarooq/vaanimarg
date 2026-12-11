/* VaaniMarg - voice-first rural transit, POI map, turn-by-turn navigation
 * and the ambulance green-wave demo.
 * Offline-first: local tiles, local GeoJSON, local Leaflet. OSM/API fallbacks kick in only when needed.
 */
(function () {
  'use strict';

  var BBOX = [[16.93, 81.75], [17.12, 82.28]];
  var CORRIDOR_CENTER = [17.02, 82.12];
  var DEMO_TTA_SECONDS = 35;
  var DISPATCH_TOKEN = 'EMRG_AP108_KKD-108-0412';
  var API_BASE = (location.hostname === 'localhost' || location.hostname === '127.0.0.1')
    ? 'http://localhost:8000/api'
    : 'https://vaanimarg-api-latest.onrender.com/api';
  var OSM_TILE_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
  var LOCAL_TILE_URL = './tiles/{z}/{x}/{y}.png';
  var OSM_ATTRIBUTION = '&copy; OpenStreetMap contributors';
  var OSM_MAX_ZOOM = 19;
  var OSRM_ROUTE_BASE = 'https://router.project-osrm.org/route/v1/driving/';
  var ANIMATION_TICK_MS = 60;
  var DEFAULT_PREEMPT_RADIUS_M = 150;

  var ROAD_STYLE = {
    trunk:        { color: '#b9a13c', weight: 2.6, opacity: 0.55 },
    primary:      { color: '#c58a4a', weight: 2.1, opacity: 0.5 },
    secondary:    { color: '#a9a28c', weight: 1.7, opacity: 0.45 },
    tertiary:     { color: '#bbb4a0', weight: 1.2, opacity: 0.4 },
    unclassified: { color: '#c9c2ae', weight: 0.9, opacity: 0.35 }
  };

  var STOP_EMOJI = {
    bus_station:    { emoji: '🚌', label: 'RTC Bus Stop' },
    bus_stop:       { emoji: '🚌', label: 'RTC Bus Stop' },
    railway_station:{ emoji: '🚆', label: 'Railway Station' },
    college:        { emoji: '🎓', label: 'College' },
    ferry_point:    { emoji: '⛴️', label: 'Ferry Point' }
  };

  var POI_STYLE = {
    shop:            { emoji: '🏪', label: 'Shop / Market' },
    marketplace:     { emoji: '🏪', label: 'Market' },
    hospital:        { emoji: '🏥', label: 'Hospital' },
    temple:          { emoji: '🛕', label: 'Temple' },
    atm:             { emoji: '🏧', label: 'ATM' },
    college:         { emoji: '🎓', label: 'College' },
    bus_stop:        { emoji: '🚌', label: 'Bus Stop' },
    bus_station:     { emoji: '🚌', label: 'Bus Station' },
    railway_station: { emoji: '🚆', label: 'Railway Station' },
    auto_stand:      { emoji: '🛺', label: 'Auto Stand' }
  };

  var I18N = {
    'en-IN': {
      brandTagline: 'Voice-first rural transit · Kakinada – Rajahmundry',
      commuterMode: 'Commuter Mode',
      ambulanceMode: 'Ambulance Green-Wave',
      heroKicker: 'Voice-first rural transit',
      heroTitle: 'Where do you want to go?',
      heroSub: 'Tap the mic and speak in Telugu or English.',
      voiceIdle: 'Listening is off · tap the mic to start',
      voiceListening: 'Listening… speak now',
      voiceUnsupported: 'Voice input is not available in this browser - type instead',
      voiceHeard: 'Heard',
      voiceError: 'Could not hear that. Please try again.',
      originLabel: 'Start',
      destLabel: 'Destination',
      originPlaceholder: 'Your location / start',
      destPlaceholder: 'Where to?',
      myLocation: 'My Location',
      mapCenter: 'Map centre',
      useGps: 'Use my GPS',
      transitMode: 'Bus + Shared Auto',
      drivingMode: 'Exact Road Navigation',
      findRoute: 'Find route',
      gpsUnavailable: 'GPS is not available in this browser',
      gpsDenied: 'Location permission denied - using the map centre',
      pickDestination: 'Pick a destination first',
      routeError: 'Route not found. Please try again.',
      routeLoading: 'Finding the best route…',
      buildingPath: 'Snapping the ambulance route to the road…',
      navigating: 'Navigating',
      stepsTitle: 'Turn-by-turn',
      popularRoutes: 'Popular routes',
      fare: 'Fare',
      duration: 'Duration',
      frequency: 'Frequency',
      lastService: 'Last service',
      shareWhatsApp: 'Share on WhatsApp',
      ambulanceTitle: 'Emergency green wave',
      ambulanceSub: 'Samalkot → GGH Kakinada · dispatch token EMRG_AP108_…',
      startGreenWave: '🚑 Start Green-Wave',
      ttaUnit: 's TTA',
      ambulanceHint: 'Press the button to run the 35-second green-wave simulation.',
      routesShown: 'routes',
      noRoutes: 'No matching routes',
      rtcBus: 'RTC Bus',
      sharedAuto: 'Shared Auto',
      every: 'every',
      minShort: 'min',
      navigateHere: 'Navigate Here'
    },
    'te-IN': {
      brandTagline: 'వాయిస్-ఫస్ట్ రూరల్ ట్రాన్సిట్ · కాకినాడ – రాజమండ్రి',
      commuterMode: 'ప్రయాణిక మోడ్',
      ambulanceMode: 'అంబులెన్స్ గ్రీన్-వేవ్',
      heroKicker: 'వాయిస్-ఫస్ట్ రూరల్ ట్రాన్సిట్',
      heroTitle: 'మీరు ఎక్కడికి వెళ్లాలనుకుంటున్నారు?',
      heroSub: 'మైక్ నొక్కి తెలుగు లేదా ఇంగ్లీష్‌లో మాట్లాడండి.',
      voiceIdle: 'వినడం ఆఫ్ · ప్రారంభించడానికి మైక్ నొక్కండి',
      voiceListening: 'వింటున్నాము… ఇప్పుడు మాట్లాడండి',
      voiceUnsupported: 'ఈ బ్రౌజర్‌లో వాయిస్ ఇన్‌పుట్ లేదు - టైప్ చేయండి',
      voiceHeard: 'వినిపించింది',
      voiceError: 'వినిపించలేదు. దయచేసి మళ్లీ ప్రయత్నించండి.',
      originLabel: 'ప్రారంభం',
      destLabel: 'గమ్యం',
      originPlaceholder: 'మీ లొకేషన్ / ప్రారంభం',
      destPlaceholder: 'ఎక్కడికి వెళ్లాలి?',
      myLocation: 'నా లొకేషన్',
      mapCenter: 'మ్యాప్ కేంద్రం',
      useGps: 'నా GPS వాడండి',
      transitMode: 'బస్ + షేర్డ్ ఆటో',
      drivingMode: 'ఖచ్చితమైన రోడ్డు మార్గం',
      findRoute: 'మార్గం వెతకండి',
      gpsUnavailable: 'ఈ బ్రౌజర్‌లో GPS అందుబాటులో లేదు',
      gpsDenied: 'లొకేషన్ అనుమతి లేదు - మ్యాప్ కేంద్రం వాడుతున్నాము',
      pickDestination: 'మొదట గమ్యాన్ని ఎంచుకోండి',
      routeError: 'మార్గం కనబడలేదు. మళ్లీ ప్రయత్నించండి.',
      routeLoading: 'ఉత్తమ మార్గం వెతుకుతోంది…',
      buildingPath: 'అంబులెన్స్ మార్గాన్ని రోడ్డుకు సరిపోతోంది…',
      navigating: 'నావిగేట్ అవుతోంది',
      stepsTitle: 'దశల వారీ మార్గదర్శకం',
      popularRoutes: 'ప్రసిద్ధ మార్గాలు',
      fare: 'చార్జీ',
      duration: 'ప్రయాణ సమయం',
      frequency: 'తరచుదనం',
      lastService: 'చివరి సర్వీస్',
      shareWhatsApp: 'వాట్సాప్‌లో పంచుకోండి',
      ambulanceTitle: 'అత్యవసర గ్రీన్ వేవ్',
      ambulanceSub: 'సామర్లకోట → GGH కాకినాడ · డిస్పాచ్ టోకెన్ EMRG_AP108_…',
      startGreenWave: '🚑 గ్రీన్-వేవ్ ప్రారంభించండి',
      ttaUnit: 'సెకన్లు TTA',
      ambulanceHint: '35 సెకన్ల గ్రీన్-వేవ్ సిమ్యులేషన్ కోసం బటన్ నొక్కండి.',
      routesShown: 'మార్గాలు',
      noRoutes: 'సరిపోయే మార్గాలు లేవు',
      rtcBus: 'ఆర్టీసీ బస్',
      sharedAuto: 'షేర్డ్ ఆటో',
      every: 'ప్రతి',
      minShort: 'నిమి',
      navigateHere: 'ఇక్కడికి నావిగేట్'
    }
  };

  var els = {};
  var map = null;
  var signalMarkers = {};
  var state = {
    mode: 'commuter',
    lang: 'te-IN',
    stops: [],
    stopsById: {},
    stopMarkers: {},
    signalsDoc: null,
    routes: [],
    routeCards: [],
    routeFilter: '',
    selectedRouteId: null,
    recognition: null,
    listening: false,
    voiceTarget: 'dest',
    origin: null,
    destination: null,
    travelMode: 'transit',
    poiLayer: null,
    navLayer: null,
    navLine: null,
    plan: [],
    running: false,
    startedAt: 0,
    lastTickAt: 0,
    ambCoords: [],
    signalStates: [],
    ambulanceMarker: null,
    routeLine: null,
    tileMode: 'online',
    onlineTiles: null,
    offlineTiles: null,
    tileErrors: 0
  };

  function t(key) {
    var dict = I18N[state.lang] || I18N['en-IN'];
    return dict[key] || I18N['en-IN'][key] || key;
  }

  // ---------------------------------------------------------------------
  // Utilities
  // ---------------------------------------------------------------------

  function haversineKm(a, b) {
    var R = 6371.0088;
    var toRad = function (d) { return d * Math.PI / 180; };
    var dLat = toRad(b[0] - a[0]);
    var dLon = toRad(b[1] - a[1]);
    var s = Math.pow(Math.sin(dLat / 2), 2) +
      Math.cos(toRad(a[0])) * Math.cos(toRad(b[0])) * Math.pow(Math.sin(dLon / 2), 2);
    return 2 * R * Math.asin(Math.min(1, Math.sqrt(s)));
  }

  async function loadJSON(paths) {
    for (var i = 0; i < paths.length; i++) {
      try {
        var res = await fetch(paths[i], { cache: 'no-store' });
        if (res.ok) return await res.json();
      } catch (err) {
        /* try the next source */
      }
    }
    return null;
  }

  function debounce(fn, wait) {
    var timer = null;
    return function () {
      var args = arguments;
      var ctx = this;
      clearTimeout(timer);
      timer = setTimeout(function () { fn.apply(ctx, args); }, wait);
    };
  }

  function pathWithCumulative(coords) {
    var cum = [0];
    for (var i = 1; i < coords.length; i++) {
      cum.push(cum[i - 1] + haversineKm(coords[i - 1], coords[i]));
    }
    return { coords: coords, cum: cum, total: cum.length ? cum[cum.length - 1] : 0 };
  }

  function emojiIcon(emoji, className, sizePx) {
    var size = sizePx || 22;
    return L.divIcon({
      className: '',
      html: '<div class="transit-marker ' + (className || '') + '" style="font-size:' + size + 'px">' + emoji + '</div>',
      iconSize: [34, 34],
      iconAnchor: [17, 17],
      popupAnchor: [0, -14]
    });
  }

  function stepIcon(emoji, className, sizePx) {
    var size = sizePx || 16;
    return L.divIcon({
      className: '',
      html: '<div class="step-pin ' + (className || '') + '" style="font-size:' + size + 'px">' + emoji + '</div>',
      iconSize: [24, 24],
      iconAnchor: [12, 12]
    });
  }

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function stopPopup(stop, label) {
    var aliases = (stop.aliases || []).slice(0, 4).map(escapeHtml).join(' · ');
    return '<strong>' + escapeHtml(stop.name) + '</strong><br>' +
      '<span style="color:#5b6f66">' + escapeHtml(label) + '</span>' +
      (aliases ? '<br><small>' + aliases + '</small>' : '');
  }

  function poiPopup(poi) {
    var meta = POI_STYLE[poi.category] || { label: poi.category };
    return '<div class="poi-popup"><strong>' + escapeHtml(poi.name) + '</strong><br>' +
      '<span class="muted">' + escapeHtml(meta.label) +
      (poi.district ? ' · ' + escapeHtml(poi.district) : '') + '</span><br>' +
      '<button type="button" class="popup-nav" data-lat="' + poi.lat + '" data-lon="' + poi.lon +
      '" data-name="' + escapeHtml(poi.name) + '">🧭 ' + escapeHtml(t('navigateHere')) + '</button></div>';
  }

  function maneuverIcon(type, modifier) {
    if (type === 'arrive') return '🏁';
    if (type === 'depart') return '🚦';
    if (type === 'roundabout' || type === 'rotary') return '🔄';
    if (type === 'merge') return '🔀';
    if (modifier === 'uturn') return '↩️';
    if (modifier && modifier.indexOf('left') !== -1) return '↰';
    if (modifier && modifier.indexOf('right') !== -1) return '↱';
    return '⬆️';
  }

  // ---------------------------------------------------------------------
  // UI helpers
  // ---------------------------------------------------------------------

  function setNetStatus() {
    if (!els.netStatus) return;
    if (state.tileMode === 'offline') {
      els.netStatus.textContent = 'offline tiles';
      els.netStatus.classList.add('cdn');
    } else {
      els.netStatus.textContent = 'online HD tiles';
      els.netStatus.classList.remove('cdn');
    }
  }

  function setHudMessage(text) {
    if (els.hudMessage) els.hudMessage.innerHTML = text;
  }

  function setVoiceStatus(text) {
    if (els.voiceStatus) els.voiceStatus.textContent = text;
  }

  function renderSignalList() {
    if (!els.signalList || !state.plan.length) return;
    els.signalList.innerHTML = state.plan.map(function (item) {
      return '<li data-signal="' + escapeHtml(item.signal_id) + '">' +
        '<span class="dot"></span>' +
        '<span>' + escapeHtml(item.name) + '</span>' +
        '<span class="meta">E+' + item.eta_seconds + 's</span>' +
        '</li>';
    }).join('');
  }

  function resetSignalUI() {
    Object.keys(signalMarkers).forEach(function (id) {
      var marker = signalMarkers[id];
      if (marker && marker.getElement()) {
        var node = marker.getElement().querySelector('.transit-marker');
        if (node) node.classList.remove('preempted');
      }
    });
    if (els.signalList) {
      Array.prototype.forEach.call(els.signalList.children, function (li) {
        li.classList.remove('green', 'passed');
      });
    }
  }

  function renderSummary(html) {
    if (!els.navSummary) return;
    if (!html) {
      els.navSummary.hidden = true;
      els.navSummary.innerHTML = '';
      return;
    }
    els.navSummary.hidden = false;
    els.navSummary.innerHTML = html;
  }

  function renderSteps(items) {
    if (!els.stepsList) return;
    if (!items.length) {
      els.stepsList.hidden = true;
      els.stepsList.innerHTML = '';
      return;
    }
    els.stepsList.hidden = false;
    els.stepsList.innerHTML = items.map(function (item) {
      return '<li>' +
        '<span class="step-icon" aria-hidden="true">' + (item.icon || '•') + '</span>' +
        '<span class="step-text">' + escapeHtml(item.instruction) + '</span>' +
        (item.meta ? '<span class="step-meta">' + escapeHtml(item.meta) + '</span>' : '') +
        '</li>';
    }).join('');
  }

  // ---------------------------------------------------------------------
  // Commuter UI: mode switcher and language toggle
  // ---------------------------------------------------------------------

  function applyLanguage(lang) {
    state.lang = lang;
    document.documentElement.lang = lang.slice(0, 2);
    Array.prototype.forEach.call(document.querySelectorAll('[data-i18n]'), function (node) {
      node.textContent = t(node.getAttribute('data-i18n'));
    });
    Array.prototype.forEach.call(document.querySelectorAll('[data-i18n-placeholder]'), function (node) {
      node.placeholder = t(node.getAttribute('data-i18n-placeholder'));
    });
    Array.prototype.forEach.call(document.querySelectorAll('[data-i18n-title]'), function (node) {
      node.title = t(node.getAttribute('data-i18n-title'));
    });
    if (els.langTe) els.langTe.classList.toggle('active', lang === 'te-IN');
    if (els.langEn) els.langEn.classList.toggle('active', lang === 'en-IN');
    if (state.recognition) state.recognition.lang = lang;
    renderRouteCards();
    renderSelectedRoute();
  }

  function setMode(mode) {
    state.mode = mode;
    if (els.commuterPanel) els.commuterPanel.hidden = mode !== 'commuter';
    if (els.ambulancePanel) els.ambulancePanel.hidden = mode !== 'ambulance';
    Array.prototype.forEach.call(document.querySelectorAll('.mode-btn'), function (btn) {
      var active = btn.getAttribute('data-mode') === mode;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-selected', active ? 'true' : 'false');
    });
    if (map) setTimeout(function () { map.invalidateSize(); }, 60);
  }

  function setupChrome() {
    Array.prototype.forEach.call(document.querySelectorAll('.mode-btn'), function (btn) {
      btn.addEventListener('click', function () { setMode(btn.getAttribute('data-mode')); });
    });
    Array.prototype.forEach.call(document.querySelectorAll('.lang-btn'), function (btn) {
      btn.addEventListener('click', function () { applyLanguage(btn.getAttribute('data-lang')); });
    });
    Array.prototype.forEach.call(document.querySelectorAll('.travel-mode'), function (btn) {
      btn.addEventListener('click', function () { setTravelMode(btn.getAttribute('data-travel')); });
    });
    if (els.routeCards) {
      els.routeCards.addEventListener('click', function (event) {
        var card = event.target.closest ? event.target.closest('.route-card') : null;
        if (card) selectRoute(card.getAttribute('data-route-id'));
      });
    }
    applyLanguage(state.lang);
    setMode(state.mode);
  }

  function setTravelMode(mode) {
    state.travelMode = mode;
    Array.prototype.forEach.call(document.querySelectorAll('.travel-mode'), function (btn) {
      btn.classList.toggle('active', btn.getAttribute('data-travel') === mode);
    });
  }

  // ---------------------------------------------------------------------
  // Voice input
  // ---------------------------------------------------------------------

  function setupVoice() {
    var Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (Recognition) {
      var recognition = new Recognition();
      recognition.continuous = false;
      recognition.interimResults = false;
      recognition.maxAlternatives = 1;
      recognition.lang = state.lang;
      recognition.onstart = function () {
        state.listening = true;
        if (els.voiceMic) els.voiceMic.classList.add('listening');
        setVoiceStatus(t('voiceListening'));
      };
      recognition.onresult = function (event) {
        var transcript = event.results[0][0].transcript;
        setVoiceStatus(t('voiceHeard') + ': "' + transcript + '"');
        searchPlaces(transcript).then(function (places) {
          if (!places.length) return;
          if (state.voiceTarget === 'origin') setOrigin(places[0]); else setDestination(places[0]);
        });
      };
      recognition.onerror = function () { setVoiceStatus(t('voiceError')); };
      recognition.onend = function () {
        state.listening = false;
        if (els.voiceMic) els.voiceMic.classList.remove('listening');
      };
      state.recognition = recognition;
    }
    if (els.voiceMic) {
      els.voiceMic.addEventListener('click', function () {
        if (!state.recognition) {
          setVoiceStatus(t('voiceUnsupported'));
          return;
        }
        state.recognition.lang = state.lang;
        try {
          state.recognition.start();
        } catch (err) {
          /* recognition already running */
        }
      });
    }
    if (els.originInput) {
      els.originInput.addEventListener('focus', function () { state.voiceTarget = 'origin'; });
    }
    if (els.destInput) {
      els.destInput.addEventListener('focus', function () { state.voiceTarget = 'dest'; });
    }
  }

  // ---------------------------------------------------------------------
  // Places: autocomplete, GPS and origin/destination state
  // ---------------------------------------------------------------------

  async function searchPlaces(query) {
    var q = (query || '').trim();
    if (q.length < 2) return [];
    try {
      var res = await fetch(API_BASE + '/places/search?q=' + encodeURIComponent(q) + '&limit=8');
      if (!res.ok) return [];
      var data = await res.json();
      return data.places || [];
    } catch (err) {
      return [];
    }
  }

  function setOrigin(place) {
    state.origin = place;
    if (els.originInput) els.originInput.value = place.name;
    hideSuggest(els.originSuggest);
  }

  function setDestination(place) {
    state.destination = place;
    if (els.destInput) els.destInput.value = place.name;
    hideSuggest(els.destSuggest);
  }

  function ensureOrigin() {
    if (state.origin || !map) return;
    var center = map.getCenter();
    state.origin = { name: t('mapCenter'), lat: center.lat, lon: center.lng };
    if (els.originInput) els.originInput.value = state.origin.name;
  }

  function hideSuggest(container) {
    if (!container) return;
    container.hidden = true;
    container.innerHTML = '';
  }

  function renderSuggestions(container, places, kind) {
    if (!container) return;
    if (!places.length) {
      hideSuggest(container);
      return;
    }
    container.innerHTML = places.map(function (place, index) {
      var style = POI_STYLE[place.category] || { emoji: '📍' };
      var meta = [place.category, place.district].filter(Boolean).join(' · ');
      return '<button type="button" class="suggestion" data-index="' + index + '">' +
        '<span class="s-emoji" aria-hidden="true">' + style.emoji + '</span>' +
        '<span class="s-name">' + escapeHtml(place.name) + '</span>' +
        '<span class="s-meta">' + escapeHtml(meta) + '</span>' +
        '</button>';
    }).join('');
    container.hidden = false;
    Array.prototype.forEach.call(container.querySelectorAll('.suggestion'), function (btn) {
      btn.addEventListener('click', function () {
        var place = places[parseInt(btn.getAttribute('data-index'), 10)];
        if (kind === 'origin') setOrigin(place); else setDestination(place);
      });
    });
  }

  function setupAutocomplete(input, container, kind) {
    if (!input || !container) return;
    var run = debounce(function () {
      var q = input.value.trim();
      if (q.length < 2) {
        hideSuggest(container);
        return;
      }
      searchPlaces(q).then(function (places) {
        if (input.value.trim() === q) renderSuggestions(container, places, kind);
      });
    }, 250);
    input.addEventListener('input', run);
    input.addEventListener('keydown', function (event) {
      if (event.key === 'Escape') hideSuggest(container);
    });
  }

  function useGps() {
    if (!navigator.geolocation) {
      setVoiceStatus(t('gpsUnavailable'));
      return;
    }
    navigator.geolocation.getCurrentPosition(function (pos) {
      var place = { name: t('myLocation'), lat: pos.coords.latitude, lon: pos.coords.longitude };
      setOrigin(place);
      if (map) map.setView([place.lat, place.lon], Math.max(map.getZoom(), 13));
    }, function () {
      setVoiceStatus(t('gpsDenied'));
      ensureOrigin();
    }, { enableHighAccuracy: true, timeout: 8000, maximumAge: 30000 });
  }

  // ---------------------------------------------------------------------
  // Navigation: transit plan or exact road turn-by-turn
  // ---------------------------------------------------------------------

  function clearNavigation() {
    if (state.navLayer) state.navLayer.clearLayers();
    state.navLine = null;
    renderSummary('');
    renderSteps([]);
  }

  function drawNavigation(coords, origin, destination, color) {
    clearNavigation();
    if (!map) return;
    if (!state.navLayer) state.navLayer = L.layerGroup().addTo(map);
    if (coords && coords.length > 1) {
      state.navLine = L.polyline(coords, {
        color: color || '#2563eb',
        weight: 5,
        opacity: 0.85,
        lineJoin: 'round'
      }).addTo(state.navLayer);
      map.fitBounds(state.navLine.getBounds(), { padding: [34, 34] });
    }
    if (origin && origin.lat != null) {
      L.marker([origin.lat, origin.lon], {
        icon: stepIcon('📍', 'start-pin', 20), zIndexOffset: 900
      }).bindPopup('<strong>' + escapeHtml(origin.name || t('originLabel')) + '</strong>').addTo(state.navLayer);
    }
    if (destination && destination.lat != null) {
      L.marker([destination.lat, destination.lon], {
        icon: stepIcon('🏁', 'end-pin', 19), zIndexOffset: 900
      }).bindPopup('<strong>' + escapeHtml(destination.name || t('destLabel')) + '</strong>').addTo(state.navLayer);
    }
  }

  async function fetchDirections(from, to) {
    try {
      var res = await fetch(API_BASE + '/directions', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          origin_lat: from.lat,
          origin_lon: from.lon,
          dest_lat: to.lat,
          dest_lon: to.lon,
          mode: 'driving'
        })
      });
      if (!res.ok) return null;
      return await res.json();
    } catch (err) {
      return null;
    }
  }

  async function planDrivingRoute() {
    renderSummary('<span class="muted">' + escapeHtml(t('routeLoading')) + '</span>');
    var data = await fetchDirections(state.origin, state.destination);
    if (!data || !data.geometry) {
      renderSummary('<span class="muted">' + escapeHtml(t('routeError')) + '</span>');
      return;
    }
    drawNavigation(data.geometry, state.origin, state.destination, '#2563eb');
    renderSummary(
      '<strong>🧭 ' + escapeHtml(t('drivingMode')) + '</strong><br>' +
      '<span class="big">' + data.distance_km + ' km · ' + data.duration_mins + ' ' + escapeHtml(t('minShort')) + '</span>'
    );
    renderSteps((data.steps || []).map(function (step) {
      return {
        icon: maneuverIcon(step.maneuver_type, step.modifier),
        instruction: step.instruction,
        meta: Math.round(step.distance_m) + ' m'
      };
    }));
    if (state.navLine && state.navLine.getBounds().isValid()) {
      map.fitBounds(state.navLine.getBounds(), { padding: [34, 34] });
    }
  }

  async function planTransitRoute() {
    renderSummary('<span class="muted">' + escapeHtml(t('routeLoading')) + '</span>');
    var utterance = state.origin.name + ' to ' + state.destination.name;
    var data = null;
    try {
      var res = await fetch(API_BASE + '/navigate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ utterance: utterance, language: state.lang })
      });
      if (res.ok) data = await res.json();
    } catch (err) {
      data = null;
    }
    if (!data) {
      renderSummary('<span class="muted">' + escapeHtml(t('routeError')) + '</span>');
      return;
    }

    var coords = [];
    if (data.geometry && data.geometry.type === 'LineString' && data.geometry.coordinates) {
      coords = data.geometry.coordinates.map(function (c) { return [c[1], c[0]]; });
    }
    drawNavigation(coords, state.origin, state.destination, '#0e7a4a');

    var summary = '<strong>🚌 ' + escapeHtml(t('transitMode')) + '</strong><br>';
    if (data.total_duration_mins || data.total_fare_inr) {
      summary += '<span class="big">₹' + (data.total_fare_inr || 0) + ' · ' +
        (data.total_duration_mins || 0) + ' ' + escapeHtml(t('minShort')) + '</span>';
    }
    if (data.spoken_instruction_en) {
      summary += '<br><span class="muted">' + escapeHtml(data.spoken_instruction_en) + '</span>';
    }
    renderSummary(summary);

    var steps = (data.legs || []).map(function (leg) {
      var isBus = leg.mode === 'rtc_bus';
      return {
        icon: isBus ? '🚌' : '🛺',
        instruction: (leg.route_name || leg.mode) + ' · ' +
          ((leg.from && leg.from.name) || '') + ' → ' + ((leg.to && leg.to.name) || ''),
        meta: '₹' + (leg.fare_inr || 0) + ' · ' + (leg.duration_mins || 0) + ' ' + t('minShort')
      };
    });
    if (!steps.length && data.destination) {
      steps.push({ icon: '📍', instruction: data.destination.name || '', meta: '' });
    }
    renderSteps(steps);
  }

  async function planRoute() {
    if (!state.destination) {
      setVoiceStatus(t('pickDestination'));
      if (els.destInput) els.destInput.focus();
      return;
    }
    ensureOrigin();
    if (state.travelMode === 'driving') return planDrivingRoute();
    return planTransitRoute();
  }

  // ---------------------------------------------------------------------
  // Popular route cards + detail + WhatsApp share
  // ---------------------------------------------------------------------

  function findStop(id) {
    return state.stopsById[id] || { name: id, aliases: [] };
  }

  function findRoute(id) {
    for (var i = 0; i < state.routes.length; i++) {
      if (state.routes[i].route_id === id) return state.routes[i];
    }
    return null;
  }

  function routeKey(route) {
    return route.mode + '|' + [route.from_stop_id, route.to_stop_id].sort().join('|');
  }

  function buildRouteCards() {
    var seen = {};
    state.routeCards = [];
    state.routes.forEach(function (route) {
      var key = routeKey(route);
      if (seen[key]) return;
      seen[key] = true;
      state.routeCards.push(route);
    });
  }

  function renderRouteCards() {
    if (!els.routeCards) return;
    var query = (state.routeFilter || '').trim().toLowerCase();
    var cards = state.routeCards.filter(function (route) {
      if (!query) return true;
      var from = findStop(route.from_stop_id);
      var to = findStop(route.to_stop_id);
      var hay = [
        route.route_name, route.operator, route.mode, route.notes,
        from.name, to.name, (from.aliases || []).join(' '), (to.aliases || []).join(' ')
      ].join(' ').toLowerCase();
      return hay.indexOf(query) !== -1;
    });
    if (els.routeCount) els.routeCount.textContent = cards.length + ' ' + t('routesShown');
    if (!cards.length) {
      els.routeCards.innerHTML = '<p class="route-count">' + escapeHtml(t('noRoutes')) + '</p>';
      return;
    }
    els.routeCards.innerHTML = cards.map(function (route) {
      var isRtc = route.mode === 'rtc_bus';
      var from = findStop(route.from_stop_id);
      var to = findStop(route.to_stop_id);
      var badge = isRtc ? '🚌 ' + t('rtcBus') : '🛺 ' + t('sharedAuto');
      var meta = '₹' + route.fare_inr + ' · ' + route.duration_mins + ' ' + t('minShort');
      if (route.frequency_mins) {
        meta += ' · ' + t('every') + ' ' + route.frequency_mins + ' ' + t('minShort');
      }
      return '<button type="button" role="listitem" class="route-card ' + (isRtc ? 'rtc' : 'auto') +
        (state.selectedRouteId === route.route_id ? ' selected' : '') +
        '" data-route-id="' + escapeHtml(route.route_id) + '">' +
        '<span class="badge">' + escapeHtml(badge) + '</span>' +
        '<span class="name">' + escapeHtml(from.name) + ' → ' + escapeHtml(to.name) + '</span>' +
        '<span class="meta">' + escapeHtml(meta) + '</span>' +
        '</button>';
    }).join('');
  }

  function focusRoute(route) {
    var from = state.stopsById[route.from_stop_id];
    var to = state.stopsById[route.to_stop_id];
    if (!map || !from || !to) return;
    map.fitBounds(L.latLngBounds([[from.lat, from.lon], [to.lat, to.lon]]).pad(0.35), {
      padding: [30, 30],
      maxZoom: 14
    });
    [from, to].forEach(function (stop) {
      var marker = state.stopMarkers[stop.stop_id];
      if (marker) marker.openPopup();
    });
  }

  function selectRoute(routeId) {
    var route = findRoute(routeId);
    if (!route) return;
    state.selectedRouteId = routeId;
    renderRouteCards();
    renderSelectedRoute();
    focusRoute(route);
  }

  function routeShareText(route) {
    var from = findStop(route.from_stop_id);
    var to = findStop(route.to_stop_id);
    return [
      'VaaniMarg · ' + (route.route_name || (from.name + ' → ' + to.name)),
      (route.mode === 'rtc_bus' ? '🚌 ' + t('rtcBus') : '🛺 ' + t('sharedAuto')) +
        (route.operator ? ' · ' + route.operator : ''),
      '₹' + route.fare_inr + ' · ' + route.duration_mins + ' ' + t('minShort') +
        (route.frequency_mins ? ' · ' + t('every') + ' ' + route.frequency_mins + ' ' + t('minShort') : ''),
      from.name + ' → ' + to.name,
      route.cutoff_time ? t('lastService') + ': ' + route.cutoff_time : ''
    ].filter(function (line) { return line; }).join('\n');
  }

  function renderSelectedRoute() {
    if (!els.routeDetail) return;
    var route = findRoute(state.selectedRouteId);
    if (!route) {
      els.routeDetail.hidden = true;
      return;
    }
    var from = findStop(route.from_stop_id);
    var to = findStop(route.to_stop_id);
    els.routeDetail.hidden = false;
    if (els.detailTitle) els.detailTitle.textContent = route.route_name || (from.name + ' → ' + to.name);
    if (els.detailOp) {
      els.detailOp.textContent = [
        route.operator,
        route.mode === 'rtc_bus' ? t('rtcBus') : t('sharedAuto')
      ].filter(function (value) { return value; }).join(' · ');
    }
    if (els.detailFare) els.detailFare.textContent = '₹' + route.fare_inr;
    if (els.detailDuration) els.detailDuration.textContent = route.duration_mins + ' ' + t('minShort');
    if (els.detailFrequency) {
      els.detailFrequency.textContent = route.frequency_mins
        ? t('every') + ' ' + route.frequency_mins + ' ' + t('minShort')
        : '—';
    }
    if (els.detailCutoff) els.detailCutoff.textContent = route.cutoff_time || '—';
    if (els.detailNotes) els.detailNotes.textContent = route.notes || '';
    if (els.whatsappShare) {
      els.whatsappShare.href = 'https://wa.me/?text=' + encodeURIComponent(routeShareText(route));
    }
  }

  // ---------------------------------------------------------------------
  // Map layers
  // ---------------------------------------------------------------------

  function createOnlineTiles() {
    var layer = L.tileLayer(OSM_TILE_URL, {
      maxZoom: OSM_MAX_ZOOM,
      attribution: OSM_ATTRIBUTION
    });
    layer.on('tileerror', handleOnlineTileError);
    return layer;
  }

  function createOfflineTiles() {
    return L.tileLayer(LOCAL_TILE_URL, {
      minZoom: 11,
      maxNativeZoom: 14,
      maxZoom: OSM_MAX_ZOOM,
      attribution: OSM_ATTRIBUTION
    });
  }

  function setTileMode(mode) {
    if (!map) return;
    state.tileMode = mode;
    if (mode === 'offline') {
      if (!state.offlineTiles) state.offlineTiles = createOfflineTiles();
      if (state.onlineTiles && map.hasLayer(state.onlineTiles)) map.removeLayer(state.onlineTiles);
      if (!map.hasLayer(state.offlineTiles)) state.offlineTiles.addTo(map);
    } else {
      state.tileErrors = 0;
      if (!state.onlineTiles) state.onlineTiles = createOnlineTiles();
      if (state.offlineTiles && map.hasLayer(state.offlineTiles)) map.removeLayer(state.offlineTiles);
      if (!map.hasLayer(state.onlineTiles)) state.onlineTiles.addTo(map);
    }
    setNetStatus();
  }

  function handleOnlineTileError() {
    state.tileErrors += 1;
    if (navigator.onLine === false || state.tileErrors >= 4) setTileMode('offline');
  }

  function initMap() {
    map = L.map('map', {
      center: CORRIDOR_CENTER,
      zoom: 12,
      minZoom: 11,
      maxZoom: OSM_MAX_ZOOM,
      zoomControl: true,
      preferCanvas: true
    });
    map.fitBounds(BBOX, { padding: [18, 18] });
    map.createPane('roadsPane');
    map.getPane('roadsPane').style.zIndex = 350;
    map.getPane('roadsPane').style.pointerEvents = 'none';

    setTileMode(navigator.onLine === false ? 'offline' : 'online');
    window.addEventListener('offline', function () { setTileMode('offline'); });
    window.addEventListener('online', function () { setTileMode('online'); });
    window.addEventListener('resize', debounce(function () {
      if (map) map.invalidateSize();
    }, 200));

    L.control.scale({ imperial: false, position: 'bottomright' }).addTo(map);

    state.poiLayer = L.layerGroup().addTo(map);
    map.on('moveend', debounce(fetchPois, 350));
  }

  async function fetchPois() {
    if (!map) return;
    var bounds = map.getBounds();
    var url = API_BASE + '/pois?min_lat=' + bounds.getSouth().toFixed(5) +
      '&max_lat=' + bounds.getNorth().toFixed(5) +
      '&min_lon=' + bounds.getWest().toFixed(5) +
      '&max_lon=' + bounds.getEast().toFixed(5) +
      '&limit=180';
    try {
      var res = await fetch(url);
      if (!res.ok) return;
      var data = await res.json();
      renderPois(data.pois || []);
    } catch (err) {
      /* keep the previous pins when offline */
    }
  }

  function renderPois(pois) {
    if (!state.poiLayer) return;
    state.poiLayer.clearLayers();
    pois.forEach(function (poi) {
      var style = POI_STYLE[poi.category];
      if (!style) return;
      L.marker([poi.lat, poi.lon], {
        icon: emojiIcon(style.emoji, 'poi-marker poi-' + poi.category, 16),
        title: poi.name,
        keyboard: false
      }).bindPopup(poiPopup(poi)).addTo(state.poiLayer);
    });
  }

  async function loadRoads() {
    var roads = await loadJSON([
      './data/corridor_roads.geojson',
      '../data/raw/corridor_roads.geojson'
    ]);
    if (!roads || !roads.features) return;
    L.geoJSON(roads, {
      pane: 'roadsPane',
      interactive: false,
      style: function (feature) {
        var highway = (feature.properties && feature.properties.highway) || 'unclassified';
        return ROAD_STYLE[highway] || ROAD_STYLE.unclassified;
      }
    }).addTo(map);
  }

  async function loadStops() {
    var payload = await loadJSON([
      './data/stops.json',
      API_BASE + '/stops',
      '../data/stops.json'
    ]);
    var stops = Array.isArray(payload) ? payload : (payload && payload.stops) || [];
    state.stops = stops;
    state.stopsById = {};

    stops.forEach(function (stop) {
      var meta = STOP_EMOJI[stop.type] || { emoji: '📍', label: stop.type || 'Transit point' };
      state.stopsById[stop.stop_id] = stop;
      state.stopMarkers[stop.stop_id] = L.marker([stop.lat, stop.lon], {
        icon: emojiIcon(meta.emoji, 'stop-marker', stop.type === 'bus_station' ? 24 : 20),
        title: stop.name
      }).addTo(map).bindPopup(stopPopup(stop, meta.label));
    });

    var routes = await loadJSON(['./data/routes.json', '../data/routes.json']);
    state.routes = Array.isArray(routes) ? routes : [];
    buildRouteCards();
    renderRouteCards();
    var byId = state.stopsById;
    var autoStands = {};
    state.routes.forEach(function (route) {
      if (route.mode !== 'shared_auto') return;
      [route.from_stop_id, route.to_stop_id].forEach(function (id) {
        if (byId[id]) autoStands[id] = byId[id];
      });
    });
    Object.keys(autoStands).forEach(function (id) {
      var stop = autoStands[id];
      L.marker([stop.lat - 0.0011, stop.lon + 0.0011], {
        icon: emojiIcon('🛺', 'auto-marker', 19),
        title: 'Shared-Auto Stand · ' + stop.name
      }).addTo(map).bindPopup(stopPopup(stop, 'Shared-Auto Stand'));
    });
  }

  async function loadSignals() {
    var doc = await loadJSON([
      './data/signals.json',
      API_BASE + '/signals',
      '../data/signals.json'
    ]);
    if (!doc) return;
    state.signalsDoc = doc;
    var signals = (doc.signals || []).slice().sort(function (a, b) { return a.order - b.order; });

    signals.forEach(function (signal) {
      var marker = L.marker([signal.lat, signal.lon], {
        icon: emojiIcon('🚦', 'signal-marker', 21),
        title: signal.name,
        zIndexOffset: 500
      }).addTo(map);
      marker.bindPopup('<strong>' + escapeHtml(signal.name) + '</strong><br><span style="color:#5b6f66">Traffic signal #' +
        escapeHtml(signal.order) + ' · green ' + escapeHtml(signal.preempt_green_s || 12) +
        's on preempt · radius ' + escapeHtml(signal.preempt_radius_m || DEFAULT_PREEMPT_RADIUS_M) + 'm</span>');
      signalMarkers[signal.signal_id] = marker;
    });

    var hospital = doc.hospital;
    if (hospital) {
      L.marker([hospital.lat, hospital.lon], {
        icon: emojiIcon('🏥', 'hospital-marker', 25),
        title: hospital.name,
        zIndexOffset: 600
      }).addTo(map).bindPopup('<strong>' + escapeHtml(hospital.name) + '</strong><br><span style="color:#5b6f66">Emergency destination · dial 108</span>');
    }
  }

  // ---------------------------------------------------------------------
  // Green-wave simulation: road-snapped, point-by-point ambulance animation
  // ---------------------------------------------------------------------

  function corridorSignals() {
    if (!state.signalsDoc) return [];
    return (state.signalsDoc.signals || [])
      .slice()
      .sort(function (a, b) { return a.order - b.order; });
  }

  function corridorPoints() {
    var doc = state.signalsDoc;
    if (!doc) return [];
    var pts = corridorSignals().map(function (s) { return [s.lat, s.lon]; });
    if (doc.hospital) pts.push([doc.hospital.lat, doc.hospital.lon]);
    return pts;
  }

  function localPlan(ttaSeconds) {
    var points = corridorPoints();
    var pline = pathWithCumulative(points);
    var signals = corridorSignals();
    return signals.map(function (signal, index) {
      var eta = pline.total === 0 ? 0 : Math.round(ttaSeconds * pline.cum[index] / pline.total);
      return { signal_id: signal.signal_id, name: signal.name, eta_seconds: eta };
    });
  }

  async function fetchPreemptPlan() {
    try {
      var res = await fetch(API_BASE + '/ambulance/preempt', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ dispatch_token: DISPATCH_TOKEN, tta_seconds: DEMO_TTA_SECONDS })
      });
      if (!res.ok) return null;
      var data = await res.json();
      return data.signal_plan || null;
    } catch (err) {
      return null;
    }
  }

  async function firePreempt(signal) {
    var marker = signalMarkers[signal.signal_id];
    if (marker && marker.getElement()) {
      var node = marker.getElement().querySelector('.transit-marker');
      if (node) node.classList.add('preempted');
    }
    if (els.signalList) {
      var li = els.signalList.querySelector('[data-signal="' + signal.signal_id + '"]');
      if (li) {
        li.classList.add('green');
        setTimeout(function () { li.classList.add('passed'); }, 4000);
      }
    }
    try {
      await fetch(API_BASE + '/ambulance/preempt', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          dispatch_token: DISPATCH_TOKEN,
          tta_seconds: DEMO_TTA_SECONDS,
          signal_id: signal.signal_id
        })
      });
    } catch (err) {
      /* offline demo still shows the green wave locally */
    }
  }

  function corridorCoordString() {
    return corridorPoints()
      .map(function (point) { return point[1] + ',' + point[0]; })
      .join(';');
  }

  // Direct HTTPS OSRM call: dense road geometry for every signal + the hospital.
  async function fetchOsrmRoadCoords() {
    var coordStr = corridorCoordString();
    if (!coordStr) return null;
    var url = OSRM_ROUTE_BASE + coordStr + '?overview=full&geometries=geojson';
    try {
      var res = await fetch(url);
      if (!res.ok) return null;
      var data = await res.json();
      var coords = data && data.routes && data.routes[0] && data.routes[0].geometry &&
        data.routes[0].geometry.coordinates;
      if (!coords || coords.length < 2) return null;
      return coords.map(function (c) { return [c[1], c[0]]; });
    } catch (err) {
      return null;
    }
  }

  // Offline fallback: road geometry cached inside signals.json as [[lat, lon], ...].
  function cachedRoadCoords() {
    var cached = state.signalsDoc && state.signalsDoc.road_geometry;
    if (!Array.isArray(cached) || cached.length < 2) return null;
    return cached.map(function (point) {
      if (Array.isArray(point)) return [Number(point[0]), Number(point[1])];
      return [Number(point.lat), Number(point.lon)];
    });
  }

  async function resolveRoadCoords() {
    var online = await fetchOsrmRoadCoords();
    if (online && online.length > 1) return { coords: online, source: 'OSRM live' };
    var cached = cachedRoadCoords();
    if (cached) return { coords: cached, source: 'cached road geometry' };
    return { coords: [], source: 'none' };
  }

  // Interpolate between consecutive road vertices so the marker glides at 60fps.
  function positionAtIndex(coords, indexFloat) {
    var last = coords.length - 1;
    var i = Math.max(0, Math.min(last, indexFloat));
    var base = Math.min(Math.floor(i), last);
    var frac = i - base;
    var a = coords[base];
    var b = coords[Math.min(base + 1, last)];
    return [a[0] + (b[0] - a[0]) * frac, a[1] + (b[1] - a[1]) * frac];
  }

  function resetSignalMarker(signal) {
    var marker = signalMarkers[signal.signal_id];
    if (marker && marker.getElement()) {
      var node = marker.getElement().querySelector('.transit-marker');
      if (node) node.classList.remove('preempted');
    }
    if (els.signalList) {
      var li = els.signalList.querySelector('[data-signal="' + signal.signal_id + '"]');
      if (li) li.classList.remove('green');
    }
  }

  function finishGreenWave() {
    state.running = false;
    if (els.btn) els.btn.disabled = false;
    if (els.tta) els.tta.textContent = '0';
    if (els.progress) els.progress.style.width = '100%';
    setHudMessage('🏥 <strong>GGH Kakinada reached.</strong> Green wave cleared - signals return to normal cycles.');
    setTimeout(resetSignalUI, 4000);
  }

  function tickAmbulance(now) {
    if (!state.running || !state.ambCoords.length) return;
    requestAnimationFrame(tickAmbulance);
    if (now - state.lastTickAt < ANIMATION_TICK_MS) return;
    state.lastTickAt = now;

    if (!state.startedAt) state.startedAt = now;
    var elapsed = Math.max(0, (now - state.startedAt) / 1000);
    // The clock can stutter (rAF timestamps, throttled tabs): never move backwards.
    var progress = Math.max(state.lastProgress || 0, Math.min(1, elapsed / DEMO_TTA_SECONDS));
    state.lastProgress = progress;

    var indexFloat = progress * (state.ambCoords.length - 1);
    var pos = positionAtIndex(state.ambCoords, indexFloat);
    if (state.ambulanceMarker) state.ambulanceMarker.setLatLng(pos);
    if (els.tta) els.tta.textContent = String(Math.max(0, Math.ceil((1 - progress) * DEMO_TTA_SECONDS)));
    if (els.progress) els.progress.style.width = (progress * 100).toFixed(1) + '%';

    var nextEntry = null;
    var nextDistance = Infinity;
    state.signalStates.forEach(function (entry) {
      var distanceM = haversineKm(pos, [entry.signal.lat, entry.signal.lon]) * 1000;
      if (!entry.fired && distanceM <= entry.radius) {
        entry.fired = true;
        firePreempt(entry.signal);
      } else if (entry.fired && !entry.passed && distanceM > entry.radius) {
        entry.passed = true;
        setTimeout(function () { resetSignalMarker(entry.signal); }, 2500);
      }
      if (!entry.passed && distanceM < nextDistance) {
        nextDistance = distanceM;
        nextEntry = entry;
      }
    });
    if (nextEntry) {
      setHudMessage('🚑 <strong>' + escapeHtml(nextEntry.signal.name) + '</strong> · ' +
        (nextDistance < 1000 ? Math.round(nextDistance) + ' m' : (nextDistance / 1000).toFixed(1) + ' km') +
        ' · preempt radius ' + nextEntry.radius + ' m');
    }

    if (progress < 1) return;
    finishGreenWave();
  }

  async function startGreenWave() {
    if (state.running || !state.signalsDoc) return;
    resetSignalUI();
    state.running = true;
    if (els.btn) els.btn.disabled = true;
    setHudMessage(escapeHtml(t('buildingPath')));

    var apiPlan = await fetchPreemptPlan();
    state.plan = apiPlan && apiPlan.length ? apiPlan : localPlan(DEMO_TTA_SECONDS);
    renderSignalList();

    var resolved = await resolveRoadCoords();
    if (resolved.coords.length < 2) {
      state.running = false;
      if (els.btn) els.btn.disabled = false;
      setHudMessage('⚠️ Road geometry unavailable. Reconnect, or cache road_geometry in signals.json.');
      return;
    }
    state.ambCoords = resolved.coords;

    state.signalStates = corridorSignals().map(function (signal) {
      return {
        signal: signal,
        radius: Number(signal.preempt_radius_m) || DEFAULT_PREEMPT_RADIUS_M,
        fired: false,
        passed: false
      };
    });

    if (state.routeLine) map.removeLayer(state.routeLine);
    if (state.ambulanceMarker) map.removeLayer(state.ambulanceMarker);

    state.routeLine = L.polyline(state.ambCoords, {
      color: '#dc2626',
      weight: 4,
      opacity: 0.8
    }).addTo(map);
    state.ambulanceMarker = L.marker(state.ambCoords[0], {
      icon: emojiIcon('🚑', 'ambulance-marker', 27),
      zIndexOffset: 1200
    }).addTo(map);
    map.fitBounds(state.routeLine.getBounds(), { padding: [30, 30], maxZoom: 14 });

    setHudMessage('🚑 <strong>' + escapeHtml(DISPATCH_TOKEN) + '</strong> following the road corridor (' +
      escapeHtml(resolved.source) + '). Signals hold green as the ambulance approaches.');
    state.startedAt = 0;
    state.lastTickAt = 0;
    state.lastProgress = 0;
    requestAnimationFrame(tickAmbulance);
  }

  // ---------------------------------------------------------------------
  // Boot
  // ---------------------------------------------------------------------

  async function init() {
    els = {
      btn: document.getElementById('green-wave-btn'),
      tta: document.getElementById('tta-value'),
      progress: document.getElementById('progress-bar'),
      signalList: document.getElementById('signal-list'),
      hudMessage: document.getElementById('hud-message'),
      netStatus: document.getElementById('net-status'),
      commuterPanel: document.getElementById('commuter-panel'),
      ambulancePanel: document.getElementById('ambulance-panel'),
      voiceMic: document.getElementById('voice-mic'),
      voiceStatus: document.getElementById('voice-status'),
      routeForm: document.getElementById('route-form'),
      originInput: document.getElementById('origin-input'),
      originSuggest: document.getElementById('origin-suggest'),
      destInput: document.getElementById('dest-input'),
      destSuggest: document.getElementById('dest-suggest'),
      gpsBtn: document.getElementById('gps-btn'),
      routeCards: document.getElementById('route-cards'),
      routeCount: document.getElementById('route-count'),
      routeDetail: document.getElementById('route-detail'),
      detailTitle: document.getElementById('detail-title'),
      detailOp: document.getElementById('detail-op'),
      detailFare: document.getElementById('detail-fare'),
      detailDuration: document.getElementById('detail-duration'),
      detailFrequency: document.getElementById('detail-frequency'),
      detailCutoff: document.getElementById('detail-cutoff'),
      detailNotes: document.getElementById('detail-notes'),
      whatsappShare: document.getElementById('whatsapp-share'),
      navSummary: document.getElementById('nav-summary'),
      stepsList: document.getElementById('steps-list'),
      langTe: document.getElementById('lang-te'),
      langEn: document.getElementById('lang-en')
    };

    initMap();
    setupVoice();
    setupAutocomplete(els.originInput, els.originSuggest, 'origin');
    setupAutocomplete(els.destInput, els.destSuggest, 'dest');
    setupChrome();

    if (els.gpsBtn) els.gpsBtn.addEventListener('click', useGps);
    if (els.routeForm) {
      els.routeForm.addEventListener('submit', function (event) {
        event.preventDefault();
        planRoute();
      });
    }
    document.addEventListener('click', function (event) {
      var btn = event.target.closest ? event.target.closest('.popup-nav') : null;
      if (!btn) return;
      setDestination({
        name: btn.getAttribute('data-name'),
        lat: parseFloat(btn.getAttribute('data-lat')),
        lon: parseFloat(btn.getAttribute('data-lon'))
      });
      ensureOrigin();
      planRoute();
    });

    await Promise.all([loadRoads(), loadStops(), loadSignals()]);
    setNetStatus();
    fetchPois();

    if (els.btn) els.btn.addEventListener('click', startGreenWave);

    // Deep link: ?greenwave=1 opens ambulance mode and auto-starts the demo.
    if (new URLSearchParams(location.search).get('greenwave') === '1') {
      setMode('ambulance');
      startGreenWave();
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
