/* VaaniMarg - Google Maps-style minimalist white geospatial & voice-first transit UI
 * Full English + Telugu (EN | తెలుగు), Google Sign-In, 7 Overlays, 2 Map Tools,
 * 18 Drawer Workflows, and unstoppable OSRM + Transit routing waterfall.
 */
(function () {
  'use strict';

  var GOOGLE_CLIENT_ID = '150450948042-5sd8jpq6ndcp7bsmm18os8orqerqtc3k.apps.googleusercontent.com';
  var BBOX = [[16.93, 81.75], [17.12, 82.28]];
  var CORRIDOR_CENTER = [17.02, 82.12];
  var DEMO_TTA_SECONDS = 35;
  var DISPATCH_TOKEN = 'EMRG_AP108_KKD-108-0412';
  var API_BASE = (function () {
    try {
      var custom = localStorage.getItem('vaanimarg_api_base');
      if (custom && /^https?:\/\//i.test(custom)) return custom.replace(/\/+$/, '');
    } catch (e) {}
    var h = location.hostname;
    if (h === 'localhost' || h === '127.0.0.1' || h === '0.0.0.0') return 'http://localhost:8000/api';
    return 'https://16.178.142.31.sslip.io/api';
  })();
  var VOICE_API_URL = 'http://127.0.0.1:8001/api/voice/text';

  var OSM_TILE_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
  var LOCAL_TILE_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
  var SATELLITE_TILE_URL = 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}';
  var SATELLITE_LABELS_URL = 'https://services.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}';
  var BIKING_TILE_URL = 'https://a.tile-cyclosm.openstreetmap.fr/cyclosm/{z}/{x}/{y}.png';
  var TERRAIN_TILE_URL = 'https://a.tile.opentopomap.org/{z}/{x}/{y}.png';
  var DEFAULT_OSM_TILE_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
  var OSRM_ROUTE_BASE = 'https://router.project-osrm.org/route/v1/driving/';
  var PHOTON_BASE = 'https://photon.komoot.io/api/';
  var OSM_MAX_ZOOM = 20;
  var OSM_MIN_ZOOM = 2;

  var STORAGE_KEYS = {
    user: 'vaanimarg_google_user',
    lang: 'vaanimarg_lang',
    recents: 'vaanimarg_recent_searches',
    contributions: 'vaanimarg_contributions',
    timeline: 'vaanimarg_timeline',
    prefs: 'vaanimarg_prefs'
  };

  var POPULAR_HUBS = [
    { name: 'Samalkot Railway Station', lat: 17.0535, lon: 82.1695, category: 'railway_station', district: 'Kakinada', state: 'Andhra Pradesh', stop_id: 'samalkot-railway-station' },
    { name: 'Surampalem / Aditya University Gate', lat: 17.0894, lon: 82.0668, category: 'college', district: 'Kakinada', state: 'Andhra Pradesh', stop_id: 'surampalem-aditya-gate' },
    { name: 'Kakinada RTC Complex', lat: 16.9891, lon: 82.2475, category: 'bus_station', district: 'Kakinada', state: 'Andhra Pradesh', stop_id: 'kakinada-rtc-complex' },
    { name: 'Rajahmundry RTC Complex', lat: 17.0052, lon: 81.7833, category: 'bus_station', district: 'East Godavari', state: 'Andhra Pradesh', stop_id: 'rajahmundry-rtc-complex' },
    { name: 'Polavaram Bus Stand', lat: 17.2478, lon: 81.6432, category: 'bus_stop', district: 'Eluru', state: 'Andhra Pradesh', stop_id: 'polavaram-bus-stand' }
  ];

  var POI_STYLE = {
    all: '🗺️',
    tourist_attractions: '🏛️',
    restaurants: '🍽️', restaurant: '🍽️',
    hotels: '🏨', hotel: '🏨',
    cafes: '☕', cafe: '☕',
    shopping_malls: '🛍️', shop: '🏪', marketplace: '🏪',
    hospitals: '🏥', hospital: '🏥',
    temples: '🛕', temple: '🛕',
    parks: '🌳', park: '🌳',
    transportation: '🚌', bus_stop: '🚌', bus_stands: '🚌', bus_station: '🚌', railway_station: '🚆', auto_stand: '🛺', auto_stands: '🛺',
    entertainment: '🎭',
    educational: '🎓', college: '🎓', school: '🏫',
    fuel: '⛽', petrol_stations: '⛽',
    parking: '🅿️',
    public_services: '🏛️', police: '🚓', post_office: '📮',
    atm: '🏧',
    traffic_signals: '🚦', traffic_signal: '🚦', crossing: '🚶', roundabout: '🔄',
    gps: '📍', map: '🗺️', place: '📍'
  };

  var I18N = {
    en: {
      searchPlaceholder: 'Search bus stands, auto stands, landmarks...',
      askVaaniMarg: 'Ask VaaniMarg',
      modeTransit: 'Transit',
      catAll: 'All Places',
      catAuto: 'Auto Stands',
      catBusStands: 'Bus Stands',
      catTrafficSignals: 'Traffic Signals',
      catColleges: 'Colleges',
      catHotels: 'Hotels',
      catParks: 'Parks',
      catSchoolsColleges: 'Schools & Colleges',
      catPetrol: 'Petrol Stations',
      catParking: 'Parking Areas',
      catPublicServices: 'Public Services',
      catRestaurants: 'Restaurants',
      catHospitals: 'Hospitals',
      catTemples: 'Temples',
      catAtms: 'ATMs',
      saved: 'Saved',
      recents: 'Recents',
      yourContributions: 'Your contributions',
      locationSharing: 'Location Sharing',
      yourTimeline: 'Your timeline',
      yourData: 'Your data',
      personalization: 'Personalization',
      shareEmbed: 'Share / embed map',
      printMap: 'Print / PDF',
      addMissingPlace: 'Add missing place / Auto Stand',
      addBusiness: 'Add your business / Auto Stand',
      editMap: 'Edit map',
      tipsTricks: 'Tips',
      getHelp: 'Help',
      consumerInfo: 'Consumer information',
      languageLabel: 'Language',
      searchSettings: 'Search settings',
      mapsHistory: 'Maps history',
      signOut: 'Sign out',
      busAuto: 'Bus + Auto',
      privateAuto: 'Private Auto',
      cabRoad: 'Cab / Road',
      cabMode: 'Cab',
      carMode: 'Car',
      bikeMode: 'Bike',
      walkMode: 'Walk',
      driving: 'Driving',
      walking: 'Walking',
      topMatch: 'Top Match',
      nearbyHub: 'Nearby Hub',
      recentSearchesHeader: 'Recent Searches',
      nearbyHubsHeader: 'Nearby Hubs & Landmarks',
      freeWalk: '₹0 • Free',
      estFuelCar: 'est. fuel · ~₹8/km',
      estFuelBike: 'est. fuel · ~₹2.5/km',
      walkPaceNote: '~55 kcal/km · 5 km/h pace',
      originPlaceholder: 'Choose starting point…',
      destPlaceholder: 'Choose destination…',
      findRoute: 'Get Directions',
      clear: 'Clear',
      corridorPresets: 'Quick corridors',
      replayAudio: 'Listen in Telugu / English',
      saveRoute: '⭐ Save Route',
      shareWhatsapp: 'Share on WhatsApp',
      stepsTitle: 'Turn-by-turn steps',
      mapDetails: 'Map details',
      traffic: 'Traffic',
      biking: 'Biking',
      terrain: 'Terrain',
      streetView: 'Street View',
      alerts: 'Alerts',
      airQuality: 'Air Quality',
      greenwaveConsole: 'Emergency Green Wave',
      mapTools: 'Map tools',
      travelTime: 'Travel time',
      measure: 'Measure',
      mapType: 'Map type',
      defaultMap: 'Default',
      satellite: 'Satellite',
      globeView: 'Globe view',
      labels: 'Labels',
      layers: 'Layers',
      ctxSetStart: 'Set as Start',
      ctxSetDest: 'Set as Destination',
      measureFromHere: 'Measure distance',
      ctxAddStand: 'Add Missing Auto Stand Here',
      sheetCategory: 'Category',
      sheetCoords: 'Coordinates',
      sheetDistrict: 'District',
      sheetSource: 'Data source',
      sheetDirections: 'Directions Here',
      sheetClose: 'Close',
      guestMode: 'Guest mode',
      signedInAs: 'Signed in as',
      useGps: 'Your Location',
      chooseOnMap: 'Choose on Map',
      yourCurrentLocation: 'High-accuracy GPS',
      tapAnywhereOnMap: 'Tap anywhere on the map',
      recent: 'Recent',
      searching: 'Searching…',
      routeLoading: 'Finding best route…',
      routeError: 'Route not found. Please try again.',
      pickDestination: 'Pick a destination first',
      showingRoadRoute: 'Showing direct road route',
      eveningCutoff: 'Evening cutoff: last service 19:30',
      minShort: 'min',
      stepsLabel: 'steps',
      availableOptions: 'Transit options',
      modeDirections: 'Directions',
      signInToSave: 'Please sign in with Google to save routes.',
      toastRouteSaved: 'Route saved',
      toastSignedIn: 'Signed in as {{email}}',
      toastSignedOut: 'Signed out',
      gpsUnavailable: 'GPS unavailable in this browser',
      gpsDenied: 'Location permission denied — using map center',
      signalSimulated: 'Simulated corridor signal (no live feed)',
      signalStatic: 'Static OSM location',
      transitBar: 'Transit — Click on stations for more information',
      trafficBar: 'Traffic & 108 Green-Wave — Click signals for details',
      bikingBar: 'Biking — CyclOSM two-wheeler & cycle lanes',
      terrainBar: 'Terrain — Topographic contours & elevation',
      streetviewBar: 'Street View — Click any road to view nearby street photos',
      alertsBar: 'Alerts — Evening 19:30 cutoffs & live weather',
      aqiBar: 'Air Quality — Live Open-Meteo PM2.5 & US AQI'
    },
    te: {
      searchPlaceholder: 'బస్సు స్టాండ్లు, ఆటో స్టాండ్లు శోధించండి...',
      askVaaniMarg: 'VaaniMarg ని అడగండి',
      modeTransit: 'ప్రయాణిక',
      catAll: 'అన్ని స్థలాలు',
      catAuto: 'ఆటో స్టాండ్లు',
      catBusStands: 'బస్సు స్టాండ్లు',
      catTrafficSignals: 'ట్రాఫిక్ సిగ్నల్స్',
      catColleges: 'కళాశాలలు',
      catHotels: 'హోటళ్ళు',
      catParks: 'పార్కులు',
      catSchoolsColleges: 'పాఠశాలలు & కళాశాలలు',
      catPetrol: 'పెట్రోల్ బంకులు',
      catParking: 'పార్కింగ్ ప్రాంతాలు',
      catPublicServices: 'ప్రజా సేవలు',
      catRestaurants: 'రెస్టారెంట్లు',
      catHospitals: 'ఆసుపత్రులు',
      catTemples: 'దేవాలయాలు',
      catAtms: 'ఏటీఎంలు',
      saved: 'సేవ్ చేసినవి',
      recents: 'ఇటీవలి',
      yourContributions: 'మీ సహకారాలు',
      locationSharing: 'లొకేషన్ షేరింగ్',
      yourTimeline: 'మీ టైమ్‌లైన్',
      yourData: 'మీ డేటా',
      personalization: 'వ్యక్తిగతీకరణ',
      shareEmbed: 'మ్యాప్ షేర్ / ఎంబెడ్',
      printMap: 'ప్రింట్ / PDF',
      addMissingPlace: 'మిస్సింగ్ స్థలం / ఆటో స్టాండ్ జోడించండి',
      addBusiness: 'వ్యాపారం / ఆటో స్టాండ్ జోడించండి',
      editMap: 'మ్యాప్‌ను సవరించండి',
      tipsTricks: 'చిట్కాలు',
      getHelp: 'సహాయం',
      consumerInfo: 'వినియోగదారు సమాచారం',
      languageLabel: 'భాష',
      searchSettings: 'శోధన సెట్టింగ్‌లు',
      mapsHistory: 'మ్యాప్స్ చరిత్ర',
      signOut: 'సైన్ ఔట్',
      busAuto: 'బస్సు + షేర్డ్ ఆటో',
      privateAuto: 'ప్రైవేట్ ఆటో',
      cabRoad: 'క్యాబ్ / రోడ్డు',
      cabMode: 'క్యాబ్',
      carMode: 'కారు',
      bikeMode: 'బైక్',
      walkMode: 'నడక',
      driving: 'డ్రైవింగ్',
      walking: 'నడక',
      topMatch: 'టాప్ మ్యాచ్',
      nearbyHub: 'దగ్గరి హబ్',
      recentSearchesHeader: 'ఇటీవలి శోధనలు',
      nearbyHubsHeader: 'సమీప హబ్‌లు & గుర్తులు',
      freeWalk: '₹0 • ఉచితం',
      estFuelCar: 'అంచనా ఇంధనం · ~₹8/km',
      estFuelBike: 'అంచనా ఇంధనం · ~₹2.5/km',
      walkPaceNote: '~55 kcal/km · గంటకు 5 కి.మీ',
      originPlaceholder: 'ప్రారంభ స్థలం…',
      destPlaceholder: 'గమ్యం ఎంచుకోండి…',
      findRoute: 'మార్గం వెతకండి',
      clear: 'క్లియర్',
      corridorPresets: 'త్వరిత మార్గాలు',
      replayAudio: 'తెలుగు / ఇంగ్లీష్‌లో వినండి',
      saveRoute: '⭐ మార్గం సేవ్ చేయండి',
      shareWhatsapp: 'WhatsApp లో షేర్',
      stepsTitle: 'దశల వారీ మార్గదర్శకం',
      mapDetails: 'మ్యాప్ వివరాలు',
      traffic: 'ట్రాఫిక్',
      biking: 'బైకింగ్',
      terrain: 'టెర్రైన్',
      streetView: 'స్ట్రీట్ వ్యూ',
      alerts: 'హెచ్చరికలు',
      airQuality: 'గాలి నాణ్యత',
      greenwaveConsole: 'అత్యవసర గ్రీన్ వేవ్',
      mapTools: 'మ్యాప్ టూల్స్',
      travelTime: 'ప్రయాణ సమయం',
      measure: 'కొలత',
      mapType: 'మ్యాప్ రకం',
      defaultMap: 'డిఫాల్ట్',
      satellite: 'శాటిలైట్',
      globeView: 'గ్లోబ్ వ్యూ',
      labels: 'లేబుల్స్',
      layers: 'లేయర్లు',
      ctxSetStart: 'ప్రారంభంగా సెట్ చేయండి',
      ctxSetDest: 'గమ్యంగా సెట్ చేయండి',
      measureFromHere: 'దూరం కొలవండి',
      ctxAddStand: 'ఇక్కడ ఆటో స్టాండ్ జోడించండి',
      sheetCategory: 'వర్గం',
      sheetCoords: 'కోఆర్డినేట్స్',
      sheetDistrict: 'జిల్లా',
      sheetSource: 'డేటా మూలం',
      sheetDirections: 'ఇక్కడికి మార్గం',
      sheetClose: 'మూసివేయండి',
      guestMode: 'గెస్ట్ మోడ్',
      signedInAs: 'సైన్ ఇన్:',
      useGps: 'మీ లొకేషన్',
      chooseOnMap: 'మ్యాప్‌పై ఎంచుకోండి',
      yourCurrentLocation: 'హై-యాక్యురసీ GPS',
      tapAnywhereOnMap: 'మ్యాప్‌పై ఎక్కడైనా నొక్కండి',
      recent: 'ఇటీవలి',
      searching: 'వెతుకుతోంది…',
      routeLoading: 'ఉత్తమ మార్గం వెతుకుతోంది…',
      routeError: 'మార్గం కనబడలేదు. మళ్లీ ప్రయత్నించండి.',
      pickDestination: 'మొదట గమ్యాన్ని ఎంచుకోండి',
      showingRoadRoute: 'నేరుగా రోడ్డు మార్గం చూపిస్తోంది',
      eveningCutoff: 'సాయంత్రం చివరి సర్వీస్ 19:30',
      minShort: 'నిమి',
      stepsLabel: 'దశలు',
      availableOptions: 'ప్రయాణ ఎంపికలు',
      modeDirections: 'మార్గదర్శకం',
      signInToSave: 'మార్గాలను సేవ్ చేయడానికి Googleతో సైన్ ఇన్ చేయండి.',
      toastRouteSaved: 'మార్గం సేవ్ చేయబడింది',
      toastSignedIn: '{{email}}గా సైన్ ఇన్ జరిగింది',
      toastSignedOut: 'సైన్ ఔట్',
      gpsUnavailable: 'ఈ బ్రౌజర్‌లో GPS లేదు',
      gpsDenied: 'లొకేషన్ అనుమతి లేదు — మ్యాప్ కేంద్రం వాడుతున్నాము',
      signalSimulated: 'సిమ్యులేటెడ్ కారిడార్ సిగ్నల్ (లైవ్ ఫీడ్ లేదు)',
      signalStatic: 'స్టాటిక్ OSM లొకేషన్',
      transitBar: 'ట్రాన్సిట్ — స్టేషన్లపై నొక్కి వివరాలు చూడండి',
      trafficBar: 'ట్రాఫిక్ & 108 గ్రీన్-వేవ్ — సిగ్నల్స్ పై నొక్కండి',
      bikingBar: 'బైకింగ్ — CyclOSM సైకిల్ & టూ-వీలర్ మార్గాలు',
      terrainBar: 'టెర్రైన్ — ఎత్తు & టోపోగ్రాఫిక్ మ్యాప్',
      streetviewBar: 'స్ట్రీట్ వ్యూ — రోడ్డుపై నొక్కి ఫోటోలు చూడండి',
      alertsBar: 'హెచ్చరికలు — రాత్రి 19:30 కటాఫ్ & లైవ్ వాతావరణం',
      aqiBar: 'గాలి నాణ్యత — లైవ్ Open-Meteo PM2.5 & AQI'
    }
  };

  var map = null;
  var els = {};
  var state = {
    lang: 'en',
    travelMode: 'transit',
    mapType: 'default',
    labelsEnabled: true,
    activeOverlays: { transit: true },
    activeTool: null,
    origin: null,
    destination: null,
    stops: [],
    stopsById: {},
    signalsDoc: null,
    googleUser: null,
    gsiInitialized: false,
    gsiRetryScheduled: false,
    recentSearches: [],
    contributions: [],
    timeline: [],
    prefs: { defaultMode: 'transit', ttsRate: 0.9, scope: 'india', units: 'km' },
    tileLayers: {},
    layerGroups: {},
    navLayer: null,
    userMarker: null,
    poiCache: new Map(),
    activeChipCat: null,
    chooseOnMap: false,
    chooseOnMapTarget: 'dest',
    editMapMode: false,
    measurePoints: [],
    measureLayer: null,
    travelTimeLayer: null,
    streetViewLayer: null,
<<<<<<< Updated upstream
    greenWave: { running: false, coords: [], marker: null, line: null, signals: [], startedAt: 0, lastTick: 0, progress: 0 },
    signalMarkers: {},
    voiceSessionId: 'vaani-' + Date.now() + '-' + Math.random().toString(36).slice(2, 8),
    activeVoiceRec: null,
    voiceRecRunning: false
=======
    greenWave: { running: false, coords: [], marker: null, line: null, signals: [], startedAt: 0, lastTick: 0, progress: 0, signalStates: {} },
    signalMarkers: {},
    buildingCache: new Map(),
    trafficSignalCache: new Map(),
    trafficSignalEntries: {}
>>>>>>> Stashed changes
  };

  // Canonical mapping of language variants to registry codes.
  // Supports all 22 Eighth Schedule languages + English.
  var LANG_ALIASES = {
    en: 'en', english: 'en',
    te: 'te', 'te-in': 'te', telugu: 'te', '\u0c24\u0c46\u0c32\u0c41\u0c17\u0c41': 'te',
    hi: 'hi', 'hi-in': 'hi', hindi: 'hi', '\u0939\u093f\u0928\u094d\u0926\u0940': 'hi',
    bn: 'bn', 'bn-in': 'bn', bengali: 'bn', '\u09ac\u09be\u0982\u09b2\u09be': 'bn',
    gu: 'gu', 'gu-in': 'gu', gujarati: 'gu', '\u0a97\u0ac1\u0a9c\u0ab0\u0abe\u0aa4\u0ac0': 'gu',
    kn: 'kn', 'kn-in': 'kn', kannada: 'kn', '\u0c95\u0ca8\u0ccd\u0ca8\u0ca1': 'kn',
    ml: 'ml', 'ml-in': 'ml', malayalam: 'ml', '\u0d2e\u0d32\u0d2f\u0d3e\u0d33\u0d02': 'ml',
    mr: 'mr', 'mr-in': 'mr', marathi: 'mr', '\u092e\u0930\u093e\u0920\u0940': 'mr',
    ta: 'ta', 'ta-in': 'ta', tamil: 'ta', '\u0ba4\u0bae\u0bbf\u0bb4\u0bcd': 'ta',
    ur: 'ur', 'ur-in': 'ur', urdu: 'ur', '\u0627\u0631\u062f\u0648': 'ur',
    pa: 'pa', 'pa-in': 'pa', punjabi: 'pa', '\u0a2a\u0a70\u0a1c\u0a3e\u0a2c\u0a40': 'pa',
    or: 'or', 'or-in': 'or', odia: 'or', '\u0b13\u0b21\u0b3c\u0b3f\u0b06': 'or',
    as: 'as', 'as-in': 'as', assamese: 'as', '\u0985\u09b8\u09ae\u09c0\u09af\u09bc\u09be': 'as',
    brx: 'brx', 'brx-in': 'brx', bodo: 'brx',
    doi: 'doi', 'doi-in': 'doi', dogri: 'doi',
    kok: 'kok', 'kok-in': 'kok', konkani: 'kok',
    ks: 'ks', 'ks-in': 'ks', kashmiri: 'ks',
    mai: 'mai', 'mai-in': 'mai', maithili: 'mai',
    mni: 'mni', 'mni-in': 'mni', manipuri: 'mni',
    ne: 'ne', 'ne-in': 'ne', nepali: 'ne',
    sa: 'sa', 'sa-in': 'sa', sanskrit: 'sa',
    sat: 'sat', 'sat-in': 'sat', santali: 'sat',
    sd: 'sd', 'sd-in': 'sd', sindhi: 'sd',
  };

  function normalizeLangCode(lang) {
    var raw = String(lang == null ? '' : lang).replace(/^["']+|["']+$/g, '').trim().toLowerCase();
    return LANG_ALIASES[raw] || 'en';
  }

  // BCP-47 locale tags for browser Web Speech API (SpeechRecognition & SpeechSynthesis).
  // Browser support varies; unsupported locales fall back gracefully.
  var SPEECH_LOCALE_MAP = {
    en: 'en-IN',
    te: 'te-IN',
    hi: 'hi-IN',
    bn: 'bn-IN',
    gu: 'gu-IN',
    kn: 'kn-IN',
    ml: 'ml-IN',
    mr: 'mr-IN',
    ta: 'ta-IN',
    ur: 'ur-IN',
    pa: 'pa-IN',
    or: 'or-IN',
    as: 'as-IN',
    brx: 'brx-IN',
    doi: 'doi-IN',
    kok: 'kok-IN',
    ks: 'ks-IN',
    mai: 'mai-IN',
    mni: 'mni-IN',
    ne: 'ne-IN',
    sa: 'sa-IN',
    sat: 'sat-IN',
    sd: 'sd-IN',
  };

  function getSpeechLocale(lang) {
    var code = normalizeLangCode(lang != null ? lang : state.lang);
    return SPEECH_LOCALE_MAP[code] || 'en-IN';
  }

  function formatSpeechError(errCode, locale) {
    if (errCode === 'language-not-supported') {
      return 'Speech recognition for ' + locale + ' is not supported in this browser.';
    }
    if (errCode === 'not-allowed' || errCode === 'service-not-allowed') {
      return 'Microphone permission was denied. Please allow microphone access.';
    }
    if (errCode === 'no-speech') {
      return 'No speech detected for ' + locale + '. Please try again.';
    }
    if (errCode === 'audio-capture') {
      return 'No microphone was found. Please check your audio device.';
    }
    if (errCode === 'network') {
      return 'Speech recognition network error. Please try again.';
    }
    return 'Speech recognition failed (' + (errCode || 'unknown') + ') for ' + locale + '.';
  }

  // -----------------------------------------------------------------------
  // Shared, robust Web Speech recognition manager.
  //
  // Used by both voice interfaces (main search pill and Ask VaaniMarg modal).
  // Guarantees:
  //  - at most one active SpeechRecognition instance (state.activeVoiceRec);
  //  - an explicit running state (state.voiceRecRunning);
  //  - interim transcripts are shown as temporary text and never submitted;
  //  - only completed final transcripts are submitted, once per session;
  //  - onend never auto-restarts recognition (no infinite restart loops);
  //  - permission/language/audio-capture errors are not retried;
  //  - clicking the mic while listening stops the current session.
  // -----------------------------------------------------------------------
  function startVoiceRecognition(opts) {
    var btn = opts.btn;
    var inputEl = opts.inputEl;
    var onInterim = opts.onInterim;
    var onFinal = opts.onFinal;
    var onError = opts.onError;
    var locale = opts.locale;

    var Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Rec) {
      var msg = 'Voice input is not supported in this browser.';
      if (onError) onError(msg);
      else showToast(msg);
      return null;
    }

    // Toggle-to-stop: if a recognition is already running, stop it and return
    // so the user can start a fresh session on the next click.
    if (state.activeVoiceRec) {
      try { state.activeVoiceRec.stop(); } catch (e) {}
      if (state.activeVoiceRec) {
        state.activeVoiceRec = null;
        state.voiceRecRunning = false;
      }
      if (btn) btn.classList.remove('mic-listening');
      return null;
    }

    var rec = null;
    try {
      rec = new Rec();
      rec.continuous = false;
      rec.interimResults = true;
      rec.maxAlternatives = 1;
      rec.lang = locale;

      var finalSubmitted = false;
      state.activeVoiceRec = rec;
      state.voiceRecRunning = true;

      function cleanup() {
        if (btn) btn.classList.remove('mic-listening');
        if (state.activeVoiceRec === rec) {
          state.activeVoiceRec = null;
          state.voiceRecRunning = false;
        }
      }

      rec.onstart = function () {
        if (btn) btn.classList.add('mic-listening');
      };

      rec.onend = function () {
        cleanup();
        // Never automatically restart recognition here.
      };

      rec.onerror = function (ev) {
        cleanup();
        var errCode = ev && ev.error ? ev.error : 'unknown';
        if (errCode === 'aborted') return;
        var errText = formatSpeechError(errCode, locale);
        if (onError) onError(errText, errCode);
        else showToast(errText);
        // No automatic retry after permission-denied, service-not-allowed,
        // language-not-supported or audio-capture errors.
      };

      rec.onresult = function (ev) {
        if (!ev || !ev.results) return;

        var interimText = '';
        var finalText = '';
        for (var i = ev.resultIndex; i < ev.results.length; i++) {
          var result = ev.results[i];
          if (!result) continue;
          var alt = result[0];
          var t = alt ? alt.transcript : '';
          if (result.isFinal) finalText += t;
          else interimText += t;
        }

        // Display interim speech as temporary text; never submit it.
        if (interimText) {
          if (inputEl) inputEl.value = interimText;
          if (onInterim) onInterim(interimText);
        }

        // Submit only completed final transcripts, once per session.
        if (finalText && !finalSubmitted) {
          finalSubmitted = true;
          if (inputEl) inputEl.value = finalText;
          if (onFinal) onFinal(finalText);
        }
      };

      rec.start();
      return rec;
    } catch (err) {
      if (btn) btn.classList.remove('mic-listening');
      state.activeVoiceRec = null;
      state.voiceRecRunning = false;
      var startErr = 'Could not start speech recognition for ' + locale + '.';
      if (onError) onError(startErr, 'start-failed');
      else showToast(startErr);
      return null;
    }
  }

  function stopSpeech() {
    if ('speechSynthesis' in window) window.speechSynthesis.cancel();
  }

  function speakText(text, lang) {
    if (!text || !('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    var u = new SpeechSynthesisUtterance(text);
    u.lang = getSpeechLocale(lang != null ? lang : state.lang);
    u.rate = (state.prefs && state.prefs.ttsRate) || 0.9;
    window.speechSynthesis.speak(u);
  }

  function t(key) {
    return (I18N[state.lang] && I18N[state.lang][key]) || I18N.en[key] || key;
  }

  function escapeHtml(v) {
    return String(v == null ? '' : v)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function haversineKm(a, b) {
    var R = 6371.0088;
    var toRad = function (d) { return d * Math.PI / 180; };
    var dLat = toRad(b[0] - a[0]);
    var dLon = toRad(b[1] - a[1]);
    var s = Math.pow(Math.sin(dLat / 2), 2) + Math.cos(toRad(a[0])) * Math.cos(toRad(b[0])) * Math.pow(Math.sin(dLon / 2), 2);
    return 2 * R * Math.asin(Math.min(1, Math.sqrt(s)));
  }

  function formatDist(km) {
    if (state.prefs.units === 'miles') {
      var mi = km * 0.621371;
      return mi < 0.2 ? Math.round(km * 3280.84) + ' ft' : mi.toFixed(2) + ' mi';
    }
    return km < 1 ? Math.round(km * 1000) + ' m' : km.toFixed(2) + ' km';
  }

  function debounce(fn, wait) {
    var timer = null;
    return function () {
      var args = arguments, ctx = this;
      clearTimeout(timer);
      timer = setTimeout(function () { fn.apply(ctx, args); }, wait);
    };
  }

  var toastTimer = null;
  function showToast(msg) {
    var toast = document.getElementById('toast');
    if (!toast) return;
    toast.textContent = msg;
    toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toast.hidden = true; }, 2800);
  }

  function loadStorage(key, fallback) {
    try {
      var raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch (e) { return fallback; }
  }

  function saveStorage(key, val) {
    try { localStorage.setItem(key, JSON.stringify(val)); } catch (e) {}
  }

  function applyI18n() {
    document.documentElement.lang = state.lang === 'te' ? 'te-IN' : 'en';
    Array.prototype.forEach.call(document.querySelectorAll('[data-i18n]'), function (el) {
      var k = el.getAttribute('data-i18n');
      if (k) el.textContent = t(k);
    });
    Array.prototype.forEach.call(document.querySelectorAll('[data-i18n-placeholder]'), function (el) {
      var k = el.getAttribute('data-i18n-placeholder');
      if (k) el.placeholder = t(k);
    });
    if (els.langEn) {
      els.langEn.className = state.lang === 'en'
        ? 'px-2.5 py-1 rounded-full text-xs font-semibold bg-zinc-900 text-white transition'
        : 'px-2.5 py-1 rounded-full text-xs font-semibold text-zinc-600 hover:text-zinc-900 transition';
    }
    if (els.langTe) {
      els.langTe.className = state.lang === 'te'
        ? 'px-2.5 py-1 rounded-full text-xs font-semibold bg-zinc-900 text-white transition'
        : 'px-2.5 py-1 rounded-full text-xs font-semibold text-zinc-600 hover:text-zinc-900 transition';
    }
    if (els.langSelect) {
      els.langSelect.value = state.lang;
    }
    var badge = document.getElementById('drawerLangBadge');
    if (badge) badge.textContent = state.lang === 'te' ? 'తెలుగు' : 'EN';
    updateAccountStatus();
    updateActiveLayerBar();
  }

  // =====================================================================
  // Google Sign-In
  // =====================================================================

  function decodeJwtPayload(token) {
    if (!token || token.indexOf('.') === -1) return null;
    var b64 = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    try {
      var str = decodeURIComponent(atob(b64).split('').map(function (c) {
        return '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2);
      }).join(''));
      return JSON.parse(str);
    } catch (e) { return null; }
  }

  function renderGoogleArea() {
    var btnEl = document.getElementById('googleSignInBtn');
    var profEl = document.getElementById('googleProfile');
    var menuEl = document.getElementById('googleMenu');
    if (!btnEl || !profEl) return;

    btnEl.innerHTML = '';
    if (state.googleUser) {
      btnEl.hidden = true;
      profEl.hidden = false;
      if (menuEl) menuEl.hidden = true;
      var photoEl = document.getElementById('googlePhoto');
      var nameEl = document.getElementById('googleName');
      var emailEl = document.getElementById('googleMenuEmail');
      if (photoEl) {
        if (state.googleUser.picture) { photoEl.src = state.googleUser.picture; photoEl.hidden = false; }
        else photoEl.hidden = true;
      }
      if (nameEl) nameEl.textContent = (state.googleUser.name || state.googleUser.email || '').split(' ')[0];
      if (emailEl) emailEl.textContent = state.googleUser.email || '';
    } else {
      btnEl.hidden = false;
      profEl.hidden = true;
      if (menuEl) menuEl.hidden = true;
      if (typeof google !== 'undefined' && google.accounts && google.accounts.id) {
        if (!state.gsiInitialized) {
          google.accounts.id.initialize({
            client_id: GOOGLE_CLIENT_ID,
            callback: function (resp) { if (resp && resp.credential) handleGoogleCredential(resp.credential); }
          });
          state.gsiInitialized = true;
        }
        google.accounts.id.renderButton(btnEl, { theme: 'outline', size: 'medium', shape: 'pill', text: 'signin_with' });
      } else if (!state.gsiRetryScheduled) {
        state.gsiRetryScheduled = true;
        setTimeout(function () { state.gsiRetryScheduled = false; if (!state.googleUser) renderGoogleArea(); }, 800);
      }
    }
    updateAccountStatus();
  }

  function handleGoogleCredential(cred) {
    var p = decodeJwtPayload(cred);
    if (!p || !p.email) { showToast('Google sign-in failed'); return; }
    state.googleUser = { email: p.email, name: p.name || p.email, picture: p.picture || null, saved_routes: [] };
    saveStorage(STORAGE_KEYS.user, state.googleUser);
    fetch(API_BASE + '/auth/google', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: state.googleUser.email, name: state.googleUser.name, picture: state.googleUser.picture })
    }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
      if (d && Array.isArray(d.saved_routes) && state.googleUser) {
        state.googleUser.saved_routes = d.saved_routes;
        saveStorage(STORAGE_KEYS.user, state.googleUser);
      }
    }).catch(function () {});
    renderGoogleArea();
    showToast(t('toastSignedIn').replace('{{email}}', state.googleUser.email));
  }

  function signOut() {
    try { google.accounts.id.disableAutoSelect(); } catch (e) {}
    state.googleUser = null;
    try { localStorage.removeItem(STORAGE_KEYS.user); } catch (e) {}
    renderGoogleArea();
    showToast(t('toastSignedOut'));
  }

  function updateAccountStatus() {
    var el = document.getElementById('accountStatus');
    if (!el) return;
    if (state.googleUser) {
      el.textContent = t('signedInAs') + ' ' + state.googleUser.email;
      el.style.color = '#18181B';
    } else {
      el.textContent = t('guestMode');
      el.style.color = '#52525B';
    }
  }

  function saveRouteToBackend(summary) {
    if (!state.googleUser) return Promise.resolve();
    return fetch(API_BASE + '/users/save-route', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: state.googleUser.email, route_summary: summary })
    }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
      if (d && Array.isArray(d.saved_routes) && state.googleUser) {
        state.googleUser.saved_routes = d.saved_routes;
        saveStorage(STORAGE_KEYS.user, state.googleUser);
      }
    }).catch(function () {});
  }

  // =====================================================================
  // Map, Base Layers & 7 Overlays
  // =====================================================================

  var POI_PALETTE = {
    auto_stand: { color: '#D97706', icon: '🛺' },
    auto_stands: { color: '#D97706', icon: '🛺' },
    bus_stop: { color: '#2563EB', icon: '🚌' },
    bus_station: { color: '#2563EB', icon: '🚌' },
    bus_stands: { color: '#2563EB', icon: '🚌' },
    transit: { color: '#2563EB', icon: '🚌' },
    transportation: { color: '#2563EB', icon: '🚌' },
    railway_station: { color: '#4F46E5', icon: '🚆' },
    traffic_signals: { color: '#18181B', icon: '🚦' },
    traffic_signal: { color: '#18181B', icon: '🚦' },
    hospital: { color: '#DC2626', icon: 'H' },
    hospitals: { color: '#DC2626', icon: 'H' },
    school: { color: '#475569', icon: '🎓' },
    college: { color: '#475569', icon: '🎓' },
    university: { color: '#475569', icon: '🎓' },
    educational: { color: '#475569', icon: '🎓' },
    temple: { color: '#78716C', icon: '🛕' },
    temples: { color: '#78716C', icon: '🛕' },
    place_of_worship: { color: '#78716C', icon: '🛕' },
    hotel: { color: '#EC4899', icon: '🛏' },
    hotels: { color: '#EC4899', icon: '🛏' },
    lodge: { color: '#EC4899', icon: '🛏' },
    restaurant: { color: '#EA580C', icon: '🍽' },
    restaurants: { color: '#EA580C', icon: '🍽' },
    cafe: { color: '#EA580C', icon: '☕' },
    cafes: { color: '#EA580C', icon: '☕' },
    tourist_attraction: { color: '#9333EA', icon: '★' },
    tourist_attractions: { color: '#9333EA', icon: '★' },
    viewpoint: { color: '#9333EA', icon: '📷' },
    theatre: { color: '#9333EA', icon: '🎭' },
    entertainment: { color: '#9333EA', icon: '🎭' },
    park: { color: '#16A34A', icon: '🌳' },
    parks: { color: '#16A34A', icon: '🌳' },
    nature: { color: '#16A34A', icon: '🌳' },
    fuel: { color: '#475569', icon: '⛽' },
    parking: { color: '#2563EB', icon: 'P' },
    atm: { color: '#475569', icon: '₹' },
    shop: { color: '#EA580C', icon: '🛍' },
    marketplace: { color: '#EA580C', icon: '🏪' }
  };

  function labeledPoiIcon(feature, fallbackCat) {
    var cat = ((feature && feature.category) || fallbackCat || 'place').toLowerCase();
    var spec = POI_PALETTE[cat] || { color: '#52525B', icon: POI_STYLE[cat] || '📍' };
    var rawName = (feature && feature.name) ? String(feature.name).trim() : '';
    var shortName = rawName.length > 26 ? rawName.slice(0, 24) + '…' : rawName;
    var localName = (feature && feature.local_name) ? String(feature.local_name).trim() : '';
    var showSub = localName && localName !== rawName && localName.length <= 28;
    var textHtml = shortName
      ? '<span class="vm-poi-text vm-poi-label"><span>' + escapeHtml(shortName) + '</span>' +
        (showSub ? '<span class="vm-poi-text-sub">' + escapeHtml(localName) + '</span>' : '') + '</span>'
      : '';
    return L.divIcon({
      className: '',
      html: '<div class="vm-poi-marker">' +
        '<span class="vm-poi-dot" style="background:' + spec.color + '">' + spec.icon + '</span>' +
        textHtml +
        '</div>',
      iconSize: [22, 22],
      iconAnchor: [11, 11],
      popupAnchor: [0, -12]
    });
  }

  function svgMarker(svgHtml, sizePx, anchorY) {
    var s = sizePx || 28;
    return L.divIcon({
      className: '',
      html: '<div style="filter:drop-shadow(0 1px 2px rgba(0,0,0,0.22))">' + svgHtml + '</div>',
      iconSize: [s, s],
      iconAnchor: [s / 2, anchorY || s / 2],
      popupAnchor: [0, -s / 2]
    });
  }

  function pinIcon(emoji, bg) {
    return svgMarker(
      '<svg width="26" height="26" viewBox="0 0 26 26" xmlns="http://www.w3.org/2000/svg">' +
      '<circle cx="13" cy="13" r="12" fill="' + (bg || '#18181B') + '" stroke="#FFFFFF" stroke-width="1.5"/>' +
      '<text x="13" y="17.5" font-size="13" text-anchor="middle" font-family="sans-serif">' + emoji + '</text></svg>', 26, 13);
  }

  function makeClusterGroup(disableAtZoom) {
    if (typeof L.markerClusterGroup === 'function') {
      return L.markerClusterGroup({
        maxClusterRadius: 55,
        disableClusteringAtZoom: disableAtZoom || 16,
        spiderfyOnMaxZoom: true,
        showCoverageOnHover: false,
        iconCreateFunction: function (cluster) {
          var n = cluster.getChildCount();
          var label = n > 150 ? '150+' : String(n);
          var sz = n >= 100 ? 34 : (n >= 20 ? 30 : 26);
          return L.divIcon({
            html: '<div class="vm-cluster" style="width:' + sz + 'px;height:' + sz + 'px;">' + label + '</div>',
            className: '',
            iconSize: [sz, sz]
          });
        }
      });
    }
    return L.layerGroup();
  }

  function initMap() {
    map = L.map('map', {
      center: CORRIDOR_CENTER,
      zoom: 12,
      minZoom: OSM_MIN_ZOOM,
      maxZoom: OSM_MAX_ZOOM,
      zoomControl: false,
      preferCanvas: true
    });
    map.fitBounds(BBOX, { padding: [30, 30] });

    state.tileLayers.offline = L.tileLayer(LOCAL_TILE_URL, { minZoom: 11, maxNativeZoom: 14, maxZoom: OSM_MAX_ZOOM });
    state.tileLayers.osm = L.tileLayer(OSM_TILE_URL, { minZoom: OSM_MIN_ZOOM, maxNativeZoom: 19, maxZoom: OSM_MAX_ZOOM, attribution: '&copy; OpenStreetMap' });
    state.tileLayers.sat = L.tileLayer(SATELLITE_TILE_URL, { minZoom: OSM_MIN_ZOOM, maxNativeZoom: 19, maxZoom: OSM_MAX_ZOOM, attribution: '&copy; Esri' });
    state.tileLayers.labels = L.tileLayer(SATELLITE_LABELS_URL, { minZoom: OSM_MIN_ZOOM, maxNativeZoom: 19, maxZoom: OSM_MAX_ZOOM, pane: 'overlayPane' });
    state.tileLayers.biking = L.tileLayer(BIKING_TILE_URL, { minZoom: OSM_MIN_ZOOM, maxNativeZoom: 19, maxZoom: OSM_MAX_ZOOM, opacity: 0.78 });
    state.tileLayers.terrain = L.tileLayer(TERRAIN_TILE_URL, { minZoom: OSM_MIN_ZOOM, maxNativeZoom: 17, maxZoom: OSM_MAX_ZOOM, opacity: 0.85 });
    state.tileLayers.voyager = L.tileLayer(DEFAULT_OSM_TILE_URL, {
      minZoom: 5,
      maxNativeZoom: 19,
      maxZoom: 19,
      attribution: '&copy; OpenStreetMap contributors'
    });

    state.layerGroups.bus = makeClusterGroup(14).addTo(map);
    state.layerGroups.auto = makeClusterGroup(14).addTo(map);
    state.layerGroups.signals = makeClusterGroup();
    state.layerGroups.landmarks = makeClusterGroup().addTo(map);
    state.layerGroups.chipPois = makeClusterGroup().addTo(map);
    state.layerGroups.buildings = L.layerGroup().addTo(map);
    state.layerGroups.trafficSignals = makeClusterGroup(12);
    state.navLayer = L.layerGroup().addTo(map);
    state.measureLayer = L.layerGroup().addTo(map);
    state.travelTimeLayer = L.layerGroup().addTo(map);
    state.streetViewLayer = L.layerGroup().addTo(map);

    applyBaseMapType('default');
    L.control.scale({ imperial: false, position: 'bottomright' }).addTo(map);
    function syncZoomLabelClass() {
      var mapEl = document.getElementById('map');
      if (mapEl && map) mapEl.classList.toggle('vm-zoom-low', map.getZoom() < 11);
    }
    syncZoomLabelClass();
    map.on('zoomend', syncZoomLabelClass);
    map.on('move zoom', function () {
      if (state.floatingCardLatLng) positionFloatingCard(state.floatingCardLatLng);
    });
    document.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape') {
        closeFloatingCard();
        var svm = document.getElementById('streetViewModal');
        if (svm && !svm.hidden) svm.hidden = true;
      }
    });
    window.addEventListener('resize', debounce(function () {
      if (map) map.invalidateSize();
      if (state.floatingCardLatLng) positionFloatingCard(state.floatingCardLatLng);
    }, 200));
  }

  function applyBaseMapType(type) {
    if (!map) return;
    state.mapType = type;
    ['offline', 'osm', 'sat', 'voyager'].forEach(function (k) {
      if (state.tileLayers[k] && map.hasLayer(state.tileLayers[k])) map.removeLayer(state.tileLayers[k]);
    });
    if (type === 'satellite') {
      state.tileLayers.sat.addTo(map);
    } else {
<<<<<<< Updated upstream
      if (navigator.onLine === false) {
        state.tileLayers.offline.addTo(map);
      } else {
        state.tileLayers.osm.addTo(map);
      }
=======
      state.tileLayers.offline.addTo(map);
      if (navigator.onLine !== false) state.tileLayers.voyager.addTo(map);
    }
    var mapEl = document.getElementById('map');
    if (mapEl) mapEl.classList.toggle('vm-map-muted', type === 'default');
    if (type === 'default') {
      fetchDefaultBuildings();
>>>>>>> Stashed changes
    }
    if (state.labelsEnabled) {
      if (!map.hasLayer(state.tileLayers.labels)) state.tileLayers.labels.addTo(map);
    } else if (map.hasLayer(state.tileLayers.labels)) {
      map.removeLayer(state.tileLayers.labels);
    }
    Array.prototype.forEach.call(document.querySelectorAll('[data-maptype]'), function (b) {
      b.classList.toggle('active', b.getAttribute('data-maptype') === type);
    });
  }

  function updateActiveLayerBar() {
    var bar = document.getElementById('activeLayerBar');
    var txt = document.getElementById('activeLayerText');
    if (!bar || !txt) return;
    var active = Object.keys(state.activeOverlays).filter(function (k) { return state.activeOverlays[k]; });
    if (!active.length) { bar.hidden = true; return; }
    var primary = active[active.length - 1];
    var mapKeys = {
      transit: 'transitBar', traffic: 'trafficBar', biking: 'bikingBar',
      terrain: 'terrainBar', streetview: 'streetviewBar', alerts: 'alertsBar', aqi: 'aqiBar'
    };
    txt.textContent = t(mapKeys[primary] || 'transitBar');
    bar.hidden = false;
  }

  function toggleOverlay(name, forceState) {
    var next = forceState != null ? forceState : !state.activeOverlays[name];
    state.activeOverlays[name] = next;

    Array.prototype.forEach.call(document.querySelectorAll('[data-overlay]'), function (btn) {
      btn.classList.toggle('active', !!state.activeOverlays[btn.getAttribute('data-overlay')]);
    });

    if (name === 'transit') {
      if (next) {
        if (!map.hasLayer(state.layerGroups.bus)) state.layerGroups.bus.addTo(map);
        if (!map.hasLayer(state.layerGroups.auto)) state.layerGroups.auto.addTo(map);
        fetchMapFeatures();
      } else {
        if (map.hasLayer(state.layerGroups.bus)) map.removeLayer(state.layerGroups.bus);
        if (map.hasLayer(state.layerGroups.auto)) map.removeLayer(state.layerGroups.auto);
      }
    } else if (name === 'traffic') {
      var gwRow = document.getElementById('greenWaveQuickRow');
      if (gwRow) gwRow.hidden = !next;
      if (next) {
        if (!map.hasLayer(state.layerGroups.signals)) state.layerGroups.signals.addTo(map);
        if (!map.hasLayer(state.layerGroups.trafficSignals)) state.layerGroups.trafficSignals.addTo(map);
        fetchInfrastructure();
        fetchTrafficSignals();
      } else {
        if (map.hasLayer(state.layerGroups.trafficSignals)) map.removeLayer(state.layerGroups.trafficSignals);
        if (map.hasLayer(state.layerGroups.signals)) map.removeLayer(state.layerGroups.signals);
      }
    } else if (name === 'biking') {
      if (next) state.tileLayers.biking.addTo(map);
      else if (map.hasLayer(state.tileLayers.biking)) map.removeLayer(state.tileLayers.biking);
    } else if (name === 'terrain') {
      if (next) state.tileLayers.terrain.addTo(map);
      else if (map.hasLayer(state.tileLayers.terrain)) map.removeLayer(state.tileLayers.terrain);
    } else if (name === 'streetview') {
      if (map && map.getContainer()) map.getContainer().style.cursor = next ? 'crosshair' : '';
      if (next) renderStreetViewOverlay();
      else state.streetViewLayer.clearLayers();
    } else if (name === 'alerts') {
      if (next) fetchLiveAlerts();
      else hideMetricBadgeIfUnused();
    } else if (name === 'aqi') {
      if (next) fetchLiveAqi();
      else hideMetricBadgeIfUnused();
    }
    updateActiveLayerBar();
  }

  function hideMetricBadgeIfUnused() {
    if (!state.activeOverlays.aqi && !state.activeOverlays.alerts) {
      var b = document.getElementById('liveMetricBadge');
      if (b) b.hidden = true;
    }
  }

  async function fetchLiveAqi() {
    if (!map) return;
    var c = map.getCenter();
    var badge = document.getElementById('liveMetricBadge');
    if (!badge) return;
    badge.hidden = false;
    badge.innerHTML = '🍃 Loading Air Quality…';
    try {
      var url = 'https://air-quality-api.open-meteo.com/v1/air-quality?latitude=' + c.lat.toFixed(4) + '&longitude=' + c.lng.toFixed(4) + '&current=us_aqi,pm2_5,pm10';
      var res = await fetch(url);
      var data = await res.json();
      var cur = data && data.current;
      if (!cur) throw new Error('no data');
      badge.innerHTML =
        '<div class="font-bold text-zinc-900 mb-0.5">🍃 Air Quality (Open-Meteo)</div>' +
        '<div>US AQI: <strong>' + escapeHtml(cur.us_aqi) + '</strong> · PM2.5: <strong>' + escapeHtml(cur.pm2_5) + ' µg/m³</strong></div>' +
        '<div class="text-[11px] text-zinc-500">PM10: ' + escapeHtml(cur.pm10) + ' µg/m³</div>';
    } catch (e) {
      badge.innerHTML = '🍃 Air Quality unavailable offline';
    }
  }

  async function fetchLiveAlerts() {
    if (!map) return;
    var c = map.getCenter();
    var badge = document.getElementById('liveMetricBadge');
    if (!badge) return;
    badge.hidden = false;
    badge.innerHTML = '🔥 Checking weather & cutoff alerts…';
    try {
      var url = 'https://api.open-meteo.com/v1/forecast?latitude=' + c.lat.toFixed(4) + '&longitude=' + c.lng.toFixed(4) + '&current=temperature_2m,wind_speed_10m,weather_code';
      var res = await fetch(url);
      var data = await res.json();
      var cur = (data && data.current) || {};
      badge.innerHTML =
        '<div class="font-bold text-zinc-900 mb-0.5">🔥 Corridor Alerts &amp; Weather</div>' +
        '<div>Temp: <strong>' + escapeHtml(cur.temperature_2m) + '°C</strong> · Wind: <strong>' + escapeHtml(cur.wind_speed_10m) + ' km/h</strong></div>' +
        '<div class="text-[11px] text-amber-700 mt-1">⚠️ Rural shared-auto evening cutoff: 19:30</div>';
    } catch (e) {
      badge.innerHTML = '⚠️ Rural shared-auto evening cutoff: 19:30';
    }
  }

  var infraAbort = null;
  var svAbort = null;
  var chipAbort = null;
  var trafficSignalAbort = null;

  // High-contrast 3-light traffic signal pin.
  // kind = 'static'   -> verified OSM static location: all lights dim (no live municipal feed connected)
  // kind = 'green'    -> 108 Green-Wave preemption active: green light lit
  // kind = 'red'      -> 108 Green-Wave normal state: red light lit
  function trafficSignalPinIcon(kind) {
    var isLive = kind === 'green' || kind === 'red' || kind === 'amber';
    var rLight = kind === 'red' ? '#EF4444' : isLive ? '#9CA3AF' : '#6B7280';
    var aLight = kind === 'amber' ? '#F59E0B' : isLive ? '#9CA3AF' : '#6B7280';
    var gLight = kind === 'green' ? '#22C55E' : isLive ? '#9CA3AF' : '#6B7280';
    var ring = kind === 'reset' ? '#E5E7EB' : '#FFFFFF';
    return svgMarker(
      '<svg width="26" height="36" viewBox="0 0 26 36" xmlns="http://www.w3.org/2000/svg">' +
      '<rect x="6" y="2" width="14" height="32" rx="6" fill="#1F2937" stroke="' + ring + '" stroke-width="1.6"/>' +
      '<circle cx="13" cy="10" r="3.4" fill="' + rLight + '" stroke="#FFFFFF" stroke-width="1.2"/>' +
      '<circle cx="13" cy="17.5" r="3.4" fill="' + aLight + '" stroke="#FFFFFF" stroke-width="1.2"/>' +
      '<circle cx="13" cy="25" r="3.4" fill="' + gLight + '" stroke="#FFFFFF" stroke-width="1.2"/>' +
      (kind === 'static' || kind === 'reset' ? '<text x="13" y="33.5" font-size="8" text-anchor="middle" fill="#E5E7EB" font-family="sans-serif" font-weight="bold">OSM</text>' : '') +
      '</svg>', 26, 28);
  }

  async function fetchInfrastructure() {
    if (!map || !state.activeOverlays.traffic) return;
    var b = map.getBounds();
    var zoom = Math.round(map.getZoom());
    if (infraAbort) infraAbort.abort();
    infraAbort = new AbortController();
    var url = API_BASE + '/infrastructure?min_lat=' + b.getSouth().toFixed(5) + '&max_lat=' + b.getNorth().toFixed(5) +
      '&min_lon=' + b.getWest().toFixed(5) + '&max_lon=' + b.getEast().toFixed(5) + '&zoom=' + zoom;
    try {
      var res = await fetch(url, { signal: infraAbort.signal });
      if (!res.ok) return;
      var data = await res.json();
      state.layerGroups.signals.clearLayers();
      state.signalMarkers = {};

      (data.signals || []).forEach(function (f) {
        var m = L.marker([f.lat, f.lon], { icon: trafficSignalPinIcon('static') }).addTo(state.layerGroups.signals);
        m.on('click', function () { openFloatingCard(f); });
        state.signalMarkers[f.id] = m;
      });
      (data.crossings || []).forEach(function (f) {
        var m = L.marker([f.lat, f.lon], { icon: pinIcon('🚶', '#3F3F46') }).addTo(state.layerGroups.signals);
        m.on('click', function () { openFloatingCard(f); });
      });
      (data.roundabouts || []).forEach(function (f) {
        var m = L.marker([f.lat, f.lon], { icon: pinIcon('🔄', '#52525B') }).addTo(state.layerGroups.signals);
        m.on('click', function () { openFloatingCard(f); });
      });
      if (data.empty_message) showToast(data.empty_message);
    } catch (e) {}
  }

  // ---------------------------------------------------------------------------
  // Default-mode local buildings & landmarks (zoom >= 15)
  // ---------------------------------------------------------------------------

  async function fetchDefaultBuildings() {
    if (!map || state.mapType !== 'default') return;
    var zoom = Math.round(map.getZoom());
    if (zoom < 15) {
      state.layerGroups.buildings.clearLayers();
      return;
    }
    var b = map.getBounds();
    var key = zoom + '|' + Math.round(b.getSouth() * 20) / 20 + '|' + Math.round(b.getNorth() * 20) / 20 +
      '|' + Math.round(b.getWest() * 20) / 20 + '|' + Math.round(b.getEast() * 20) / 20;
    var cached = state.buildingCache.get(key);
    if (cached && Date.now() - cached.time < 90000) {
      renderBuildings(cached.data);
      return;
    }
    var url = API_BASE + '/buildings?min_lat=' + b.getSouth().toFixed(5) + '&max_lat=' + b.getNorth().toFixed(5) +
      '&min_lon=' + b.getWest().toFixed(5) + '&max_lon=' + b.getEast().toFixed(5) + '&zoom=' + zoom;
    fetch(url).then(function (r) { return r.ok ? r.json() : null; }).then(function (data) {
      if (!data) return;
      state.buildingCache.set(key, { data: data, time: Date.now() });
      renderBuildings(data);
    }).catch(function () {});
  }

  function renderBuildings(data) {
    state.layerGroups.buildings.clearLayers();
    (data.buildings || []).forEach(function (f) {
      if (f.lat == null || f.lon == null) return;
      var m = L.marker([f.lat, f.lon], { icon: labeledPoiIcon(f), zIndexOffset: 400 });
      m.on('click', function () { openFloatingCard(f, m); });
      state.layerGroups.buildings.addLayer(m);
    });
  }

  // ---------------------------------------------------------------------------
  // Traffic signals layer (dedicated trafficSignalsLayer, fed by /api/signals)
  // ---------------------------------------------------------------------------

  async function fetchTrafficSignals() {
    if (!map || !state.activeOverlays.traffic) return;
    if (trafficSignalAbort) trafficSignalAbort.abort();
    trafficSignalAbort = new AbortController();
    var b = map.getBounds();
    var zoom = Math.round(map.getZoom());
    var key = 'sig|' + zoom + '|' + Math.round(b.getSouth() * 20) / 20 + '|' + Math.round(b.getNorth() * 20) / 20 +
      '|' + Math.round(b.getWest() * 20) / 20 + '|' + Math.round(b.getEast() * 20) / 20;
    var cached = state.trafficSignalCache.get(key);
    if (cached && Date.now() - cached.time < 60000) {
      renderTrafficSignals(cached.data);
      return;
    }
    var url = API_BASE + '/signals?min_lat=' + b.getSouth().toFixed(5) + '&max_lat=' + b.getNorth().toFixed(5) +
      '&min_lon=' + b.getWest().toFixed(5) + '&max_lon=' + b.getEast().toFixed(5);
    try {
      var res = await fetch(url, { signal: trafficSignalAbort.signal });
      if (!res.ok) return;
      var data = await res.json();
      state.trafficSignalCache.set(key, { data: data, time: Date.now() });
      renderTrafficSignals(data);
    } catch (e) {
      if (e && e.name === 'AbortError') return;
    }
  }

  function renderTrafficSignals(data) {
    state.layerGroups.trafficSignals.clearLayers();
    state.trafficSignalEntries = {};
    var signals = data.signals || [];
    var running = state.greenWave.running;
    var gwStates = state.greenWave.signalStates || {};
    signals.forEach(function (raw) {
      var lat = raw.lat != null ? raw.lat : raw.latitude;
      var lon = raw.lon != null ? raw.lon : raw.longitude;
      if (lat == null || lon == null) return;
      var sid = raw.id || raw.signal_id || ('SIG_' + lat.toFixed(5) + '_' + lon.toFixed(5));
      var f = Object.assign({}, raw, { id: sid, signal_id: raw.signal_id || sid, lat: lat, lon: lon });
      var kind = 'static';
      if (running && gwStates[sid]) {
        kind = gwStates[sid];
      } else if (f.status_type === 'simulated_corridor') {
        kind = (running && gwStates[sid]) ? gwStates[sid] : 'red';
      }
      var m = L.marker([lat, lon], { icon: trafficSignalPinIcon(kind), zIndexOffset: 500 });
      m.on('click', function () { openFloatingCard(f, m); });
      state.layerGroups.trafficSignals.addLayer(m);
      state.signalMarkers[sid] = m;
      state.trafficSignalEntries[sid] = { marker: m, feature: f };
    });
  }

  function refreshTrafficSignalIcons() {
    if (!map) return;
    var running = state.greenWave.running;
    var gwStates = state.greenWave.signalStates || {};
    Object.keys(state.trafficSignalEntries || {}).forEach(function (id) {
      var entry = state.trafficSignalEntries[id];
      if (!entry || !entry.marker) return;
      var f = entry.feature;
      var kind = 'static';
      if (running && gwStates[id]) {
        kind = gwStates[id];
      } else if (f.status_type === 'simulated_corridor') {
        kind = (running && gwStates[id]) ? gwStates[id] : 'red';
      }
      entry.marker.setIcon(trafficSignalPinIcon(kind));
    });
  }

  async function renderStreetViewOverlay() {
    if (!map || !state.activeOverlays.streetview) return;
    state.streetViewLayer.clearLayers();
    var c = map.getCenter();
    // Highlight explorable street photo pins anywhere in the current viewport
    try {
      var res = await fetch(API_BASE + '/street-view?lat=' + c.lat.toFixed(5) + '&lon=' + c.lng.toFixed(5) + '&radius=2500');
      if (!res.ok || !state.activeOverlays.streetview) return;
      var data = await res.json();
      (data.images || []).forEach(function (img) {
        var m = L.circleMarker([img.lat, img.lon], {
          radius: 7, color: '#FFFFFF', weight: 2, fillColor: '#06B6D4', fillOpacity: 0.95
        }).bindTooltip(escapeHtml(img.title || 'Street View')).addTo(state.streetViewLayer);
        m.on('click', function () { openStreetPhotosAt(img.lat, img.lon); });
      });
    } catch (e) {}
  }

  async function fetchWikimediaPhotos(lat, lon) {
    try {
      var res = await fetch(API_BASE + '/street-view?lat=' + lat.toFixed(5) + '&lon=' + lon.toFixed(5) + '&radius=2500');
      if (!res.ok) return [];
      var d = await res.json();
      return d.images || [];
    } catch (e) { return []; }
  }

  async function openStreetPhotosAt(lat, lon) {
    var modal = document.getElementById('streetViewModal');
    if (!modal) return;
    modal.hidden = false;
    var titleEl = document.getElementById('svStreetTitle');
    var subEl = document.getElementById('svStreetSub');
    var mainImg = document.getElementById('svMainImg');
    var emptyBox = document.getElementById('svEmptyState');
    var emptyMsg = document.getElementById('svEmptyMsg');
    var attrBadge = document.getElementById('svAttrBadge');
    var thumbsRow = document.getElementById('svThumbsRow');
    var exitBtn = document.getElementById('svExitBtn');

    if (exitBtn) exitBtn.onclick = function () { modal.hidden = true; };
    if (titleEl) titleEl.textContent = 'Loading street-level view…';
    if (subEl) subEl.textContent = lat.toFixed(5) + ', ' + lon.toFixed(5);
    if (mainImg) mainImg.hidden = true;
    if (emptyBox) emptyBox.hidden = true;
    if (thumbsRow) thumbsRow.innerHTML = '';

    if (svAbort) svAbort.abort();
    svAbort = new AbortController();
    try {
      var res = await fetch(API_BASE + '/street-view?lat=' + lat.toFixed(6) + '&lon=' + lon.toFixed(6) + '&radius=1500', { signal: svAbort.signal });
      if (!res.ok) throw new Error('street-view failed');
      var data = await res.json();
      if (titleEl) titleEl.textContent = data.street_name || 'Street View';
      if (subEl) subEl.textContent = (data.address || '') + ' · ' + (data.snapped ? data.snapped.lat.toFixed(5) + ', ' + data.snapped.lon.toFixed(5) : '');

      var imgs = data.images || [];
      var idx = 0;
      function showImg(i) {
        if (!imgs.length) {
          if (mainImg) mainImg.hidden = true;
          if (emptyBox) emptyBox.hidden = false;
          if (emptyMsg) emptyMsg.textContent = data.empty_message || 'No street-level imagery captured at this exact rural spot — try a nearby main road or town center.';
          if (attrBadge) attrBadge.textContent = 'OSRM Road Snapped';
          return;
        }
        idx = (i + imgs.length) % imgs.length;
        var cur = imgs[idx];
        if (emptyBox) emptyBox.hidden = true;
        if (mainImg) { mainImg.src = cur.url || cur.thumb; mainImg.hidden = false; }
        if (attrBadge) attrBadge.textContent = (cur.source || '') + ' · ' + (cur.author || '') + ' · ' + (cur.distance_text || '');
        Array.prototype.forEach.call(thumbsRow.querySelectorAll('.sv-thumb'), function (b, j) {
          b.classList.toggle('ring-2', j === idx);
          b.classList.toggle('ring-white', j === idx);
        });
      }

      if (thumbsRow) {
        thumbsRow.innerHTML = imgs.map(function (im, j) {
          return '<button type="button" data-sv-idx="' + j + '" class="sv-thumb shrink-0 w-16 h-12 rounded-lg overflow-hidden border border-zinc-700">' +
            '<img src="' + escapeHtml(im.thumb) + '" class="w-full h-full object-cover" alt="" /></button>';
        }).join('');
        Array.prototype.forEach.call(thumbsRow.querySelectorAll('.sv-thumb'), function (b) {
          b.onclick = function () { showImg(parseInt(b.getAttribute('data-sv-idx'), 10)); };
        });
      }

      document.getElementById('svPrevImg').onclick = function () { showImg(idx - 1); };
      document.getElementById('svNextImg').onclick = function () { showImg(idx + 1); };
      var nav = data.navigation || {};
      document.getElementById('svStepFwd').onclick = function () {
        if (nav.forward) {
          if (map) map.panTo([nav.forward.lat, nav.forward.lon]);
          openStreetPhotosAt(nav.forward.lat, nav.forward.lon);
        }
      };
      document.getElementById('svStepBack').onclick = function () {
        if (nav.backward) {
          if (map) map.panTo([nav.backward.lat, nav.backward.lon]);
          openStreetPhotosAt(nav.backward.lat, nav.backward.lon);
        }
      };
      showImg(0);
    } catch (e) {
      if (e && e.name === 'AbortError') return;
      if (emptyBox) emptyBox.hidden = false;
      if (emptyMsg) emptyMsg.textContent = 'Could not load street-level imagery at this location.';
    }
  }

  // =====================================================================
  // Map Features & Category Chips
  // =====================================================================

  function fetchMapFeatures() {
    if (!map) return;
    var b = map.getBounds();
    var zoom = Math.round(map.getZoom());
    var key = zoom + '|' + b.getSouth().toFixed(3) + '|' + b.getNorth().toFixed(3) + '|' + b.getWest().toFixed(3) + '|' + b.getEast().toFixed(3);
    var cached = state.poiCache.get(key);
    if (cached && Date.now() - cached.time < 60000) {
      renderMapFeatures(cached.data);
      return;
    }
    var url = API_BASE + '/map-features?min_lat=' + b.getSouth().toFixed(5) + '&max_lat=' + b.getNorth().toFixed(5) +
      '&min_lon=' + b.getWest().toFixed(5) + '&max_lon=' + b.getEast().toFixed(5) + '&zoom=' + zoom;
    fetch(url).then(function (r) { return r.ok ? r.json() : null; }).then(function (data) {
      if (!data) return;
      state.poiCache.set(key, { data: data, time: Date.now() });
      renderMapFeatures(data);
    }).catch(function () {});
  }

  function renderMapFeatures(data) {
    state.layerGroups.bus.clearLayers();
    state.layerGroups.auto.clearLayers();
    state.layerGroups.signals.clearLayers();
    state.layerGroups.landmarks.clearLayers();

    var z = map ? Math.round(map.getZoom()) : 12;
    var minSpacingDeg = z < 11 ? 0.045 : (z <= 13 ? 0.018 : 0.0);
    var placed = [];
    function hasSpace(f) {
      if (minSpacingDeg <= 0) return true;
      for (var i = 0; i < placed.length; i++) {
        if (Math.abs(placed[i][0] - f.lat) < minSpacingDeg && Math.abs(placed[i][1] - f.lon) < minSpacingDeg) {
          return false;
        }
      }
      placed.push([f.lat, f.lon]);
      return true;
    }

    var busStands = data.bus_stands || [];
    var busCap = z < 11 ? 8 : (z <= 13 ? 18 : busStands.length);
    var busShown = 0;
    busStands.forEach(function (f) {
      if (busShown >= busCap) return;
      if (z < 14 && !hasSpace(f)) return;
      busShown++;
      var m = L.marker([f.lat, f.lon], { icon: labeledPoiIcon(f, 'bus_stop') });
      m.on('click', function () { openFloatingCard(f, m); });
      state.layerGroups.bus.addLayer(m);
    });

    if (z >= 14) {
      (data.auto_stands || []).forEach(function (f) {
        var m = L.marker([f.lat, f.lon], { icon: labeledPoiIcon(f, 'auto_stand') });
        m.on('click', function () { openFloatingCard(f, m); });
        state.layerGroups.auto.addLayer(m);
      });
    }

    // Traffic signal pins are owned exclusively by trafficSignalsLayer (/api/signals)
    var landmarks = data.landmarks || [];
    var lmCap = z < 11 ? 6 : (z <= 13 ? 14 : landmarks.length);
    var lmShown = 0;
    landmarks.forEach(function (f) {
      if (state.mapType === 'default' && z >= 15) return;
      if (lmShown >= lmCap) return;
      if (z < 14 && !hasSpace(f)) return;
      lmShown++;
      var m = L.marker([f.lat, f.lon], { icon: labeledPoiIcon(f) });
      m.on('click', function () { openFloatingCard(f, m); });
      state.layerGroups.landmarks.addLayer(m);
    });
  }

  function updateChipCount(cat, count) {
    var el = document.querySelector('[data-count-for="' + cat + '"]');
    if (!el) return;
    el.textContent = count != null && count > 0 ? '(' + count + ')' : '';
  }

  async function loadActiveChipPois(silent) {
    var cats = Array.isArray(state.activeChipCats) ? state.activeChipCats : [];
    if (!map || !cats.length) return;
    if (chipAbort) chipAbort.abort();
    chipAbort = new AbortController();
    var b = map.getBounds();
    var zoom = Math.round(map.getZoom());
    var hasSignals = cats.indexOf('traffic_signals') >= 0;
    var poiCats = cats.filter(function (c) { return c !== 'traffic_signals'; });
    var pois = [];
    try {
      if (poiCats.length) {
        var catParam = poiCats.indexOf('all') >= 0 ? 'all' : poiCats.join(',');
        var url = API_BASE + '/pois?min_lat=' + b.getSouth().toFixed(5) + '&max_lat=' + b.getNorth().toFixed(5) +
          '&min_lon=' + b.getWest().toFixed(5) + '&max_lon=' + b.getEast().toFixed(5) +
          '&zoom=' + zoom + '&category=' + encodeURIComponent(catParam) + '&limit=200';
        var res = await fetch(url, { signal: chipAbort.signal });
        var data = res.ok ? await res.json() : { pois: [] };
        pois = data.pois || [];
      }
      if (hasSignals) {
        var sUrl = API_BASE + '/signals?min_lat=' + b.getSouth().toFixed(5) + '&max_lat=' + b.getNorth().toFixed(5) +
          '&min_lon=' + b.getWest().toFixed(5) + '&max_lon=' + b.getEast().toFixed(5);
        var sRes = await fetch(sUrl, { signal: chipAbort.signal });
        var sData = sRes.ok ? await sRes.json() : { signals: [] };
        var sigs = (sData.signals || []).map(function (s) {
          return Object.assign({}, s, { category: 'traffic_signal', name: s.name || 'Traffic Signal' });
        });
        updateChipCount('traffic_signals', sigs.length);
        pois = pois.concat(sigs);
      }
      state.layerGroups.chipPois.clearLayers();
      pois.forEach(function (f) {
        var m = L.marker([f.lat, f.lon], { icon: labeledPoiIcon(f, cats[0]), zIndexOffset: 700 });
        m.on('click', function () { openFloatingCard(f, m); });
        state.layerGroups.chipPois.addLayer(m);
      });
      if (poiCats.length === 1) updateChipCount(poiCats[0], pois.length - (hasSignals ? sigs.length : 0));
      if (!silent) showToast(pois.length + ' places found in view');
    } catch (e) {
      if (e && e.name === 'AbortError') return;
      if (!silent) showToast('Could not load places');
    }
  }

  async function filterChipCategory(cat) {
    if (!map) return;
    if (!Array.isArray(state.activeChipCats)) state.activeChipCats = [];
    if (cat === 'all') {
      state.activeChipCats = state.activeChipCats.indexOf('all') >= 0 ? [] : ['all'];
    } else {
      state.activeChipCats = state.activeChipCats.filter(function (c) { return c !== 'all'; });
      var idx = state.activeChipCats.indexOf(cat);
      if (idx >= 0) state.activeChipCats.splice(idx, 1);
      else state.activeChipCats.push(cat);
    }
    state.activeChipCat = state.activeChipCats[0] || null;
    Array.prototype.forEach.call(document.querySelectorAll('.cat-chip'), function (b) {
      var active = state.activeChipCats.indexOf(b.getAttribute('data-chip-cat')) >= 0;
      b.classList.toggle('active', active);
      var cnt = b.querySelector('.chip-count');
      if (cnt && !active) cnt.textContent = '';
    });
    state.layerGroups.chipPois.clearLayers();
    var showAllBase = !state.activeChipCats.length || state.activeChipCats.indexOf('all') >= 0;
    ['bus', 'auto', 'landmarks', 'buildings'].forEach(function (k) {
      var lg = state.layerGroups[k];
      if (!lg) return;
      if (showAllBase) {
        if (!map.hasLayer(lg)) lg.addTo(map);
      } else {
        if (map.hasLayer(lg)) map.removeLayer(lg);
      }
    });
    if (!state.activeChipCats.length) return;
    await loadActiveChipPois(false);
  }

  // =====================================================================
  // Search & Autocomplete (Main Pill + Origin + Destination)
  // =====================================================================

  var searchAbort = null;

  function getSearchRefLatLng() {
    if (state.userLatLng) return state.userLatLng;
    var c = map ? map.getCenter() : { lat: CORRIDOR_CENTER[0], lng: CORRIDOR_CENTER[1] };
    return [c.lat, c.lng];
  }

  function highlightMatch(text, query) {
    var safe = escapeHtml(text || '');
    var q = (query || '').trim();
    if (!q) return safe;
    var idx = (text || '').toLowerCase().indexOf(q.toLowerCase());
    if (idx < 0) return safe;
    return escapeHtml(text.slice(0, idx)) +
      '<strong class="font-extrabold text-[#18181B]">' + escapeHtml(text.slice(idx, idx + q.length)) + '</strong>' +
      escapeHtml(text.slice(idx + q.length));
  }

  async function resolveReadablePlaceName(lat, lon) {
    try {
      var res = await fetch(API_BASE + '/stop-details?lat=' + lat.toFixed(5) + '&lon=' + lon.toFixed(5));
      if (!res.ok) return null;
      var d = await res.json();
      var st = d && d.stop;
      if (st && st.name && !/^-?\d+\.\d+,\s*-?\d+\.\d+$/.test(st.name)) return st.name;
      if (st && st.address) return st.address.split(',')[0].trim();
    } catch (e) {}
    return null;
  }

  function getZeroQueryRecommendations() {
    var ref = getSearchRefLatLng();
    var recs = [
      { name: t('useGps'), emoji: '📍', category: 'gps', lat: ref[0], lon: ref[1], place_id: 'gps-current', meta: t('yourCurrentLocation'), group: 'quick' },
      { name: t('chooseOnMap'), emoji: '🗺️', category: 'map', lat: ref[0], lon: ref[1], place_id: 'map-picker', meta: t('tapAnywhereOnMap'), group: 'quick' }
    ];
    (state.recentSearches || []).slice(0, 4).forEach(function (r) {
      var dKm = (r.lat != null && r.lon != null) ? haversineKm(ref, [r.lat, r.lon]) : null;
      recs.push({
        name: r.name, emoji: POI_STYLE[r.category] || '📍', category: r.category || 'place',
        lat: r.lat, lon: r.lon, district: r.district || '', state: r.state || '',
        source: r.source || 'recent', place_id: r.place_id || 'rec-' + r.name,
        badge: t('recent'), group: 'recent',
        meta: [r.district, dKm != null ? formatDist(dKm) : ''].filter(Boolean).join(' · ') || t('recent')
      });
    });
    var hubs = POPULAR_HUBS.map(function (h) {
      var dKm = haversineKm(ref, [h.lat, h.lon]);
      return {
        name: h.name, emoji: POI_STYLE[h.category] || '📍', category: h.category,
        lat: h.lat, lon: h.lon, district: h.district, state: h.state,
        source: 'stops.json', place_id: h.stop_id,
        badge: t('nearbyHub'), group: 'hub', distKm: dKm,
        meta: h.district + ', ' + h.state + ' · ' + formatDist(dKm)
      };
    }).sort(function (a, b) { return a.distKm - b.distKm; });
    return recs.concat(hubs);
  }

  async function searchPlaces(query) {
    var q = (query || '').trim();
    if (!q.length) return getZeroQueryRecommendations();
    if (q.length < 2) return [];
    if (searchAbort) searchAbort.abort();
    searchAbort = new AbortController();
    try {
      var res = await fetch(API_BASE + '/places/search?q=' + encodeURIComponent(q) + '&limit=10', { signal: searchAbort.signal });
      if (!res.ok) return [];
      var data = await res.json();
      var ref = getSearchRefLatLng();
      var ql = q.toLowerCase();
      var raw = (data.places || []).slice();
      raw.forEach(function (p) {
        var nameL = (p.name || '').toLowerCase();
        var localL = (p.local_name || '').toLowerCase();
        var distKm = (p.lat != null && p.lon != null) ? haversineKm(ref, [p.lat, p.lon]) : 9999;
        var isIndia = !p.country || /india/i.test(p.country) || (p.lat >= 6 && p.lat <= 37 && p.lon >= 68 && p.lon <= 98);
        var isAP = /andhra/i.test(p.state || '');
        var score = 0;
        if (nameL === ql || localL === ql) score += 1000;
        else if (nameL.indexOf(ql) === 0 || localL.indexOf(ql) === 0) score += 600;
        else if (nameL.indexOf(ql) >= 0 || localL.indexOf(ql) >= 0) score += 250;
        if (isAP) score += 300;
        else if (isIndia) score += 150;
        else score -= 400; // demote distant international results
        score -= Math.min(distKm, 500) * 0.5;
        p._score = score;
        p._distKm = distKm;
      });
      raw.sort(function (a, b) { return b._score - a._score; });
      if (raw.length) raw[0].badge = t('topMatch');
      return raw;
    } catch (e) { return []; }
  }

  function saveRecentSearch(place) {
    if (!place || !place.name || place.place_id === 'gps-current' || place.place_id === 'map-picker') return;
    var list = (state.recentSearches || []).filter(function (r) { return r.name !== place.name; });
    list.unshift({ name: place.name, lat: place.lat, lon: place.lon, category: place.category || 'place', district: place.district || '', state: place.state || '', source: place.source || '', place_id: place.place_id || '' });
    if (list.length > 15) list = list.slice(0, 15);
    state.recentSearches = list;
    saveStorage(STORAGE_KEYS.recents, list);
  }

  function setupAutocomplete(input, container, clearBtn, kind) {
    if (!input || !container) return;
    var lastPlaces = [];

    function selectItem(place) {
      container.hidden = true;
      if (place.place_id === 'gps-current') { useGps(kind === 'main' ? 'origin' : kind); return; }
      if (place.place_id === 'map-picker') {
        state.chooseOnMap = true;
        state.chooseOnMapTarget = kind === 'main' ? 'dest' : kind;
        showToast(t('tapAnywhereOnMap'));
        return;
      }
      saveRecentSearch(place);
      if (kind === 'main') {
        input.value = place.name;
        if (clearBtn) clearBtn.hidden = false;
        state.destination = place;
        if (els.destInput) { els.destInput.value = place.name; if (els.destClear) els.destClear.hidden = false; }
        if (map) map.flyTo([place.lat, place.lon], 17);
        openBottomSheet(place);
      } else if (kind === 'origin') {
        setOrigin(place);
        if (map) map.flyTo([place.lat, place.lon], 17);
      } else {
        setDestination(place);
        if (map) map.flyTo([place.lat, place.lon], 17);
      }
    }

    function render(places, queryStr) {
      lastPlaces = places;
      if (!places.length) { container.hidden = true; return; }
      var ref = getSearchRefLatLng();
      var q = (queryStr != null ? queryStr : input.value).trim();
      var lastGroup = '';
      container.innerHTML = places.map(function (p, i) {
        var hdr = '';
        if (!q && p.group && p.group !== lastGroup) {
          lastGroup = p.group;
          if (p.group === 'recent') hdr = '<div class="s-group-hdr">' + escapeHtml(t('recentSearchesHeader')) + '</div>';
          else if (p.group === 'hub') hdr = '<div class="s-group-hdr">' + escapeHtml(t('nearbyHubsHeader')) + '</div>';
        }
        var em = p.emoji || POI_STYLE[p.category] || '📍';
        var distText = (p.lat != null && p.lon != null && p.place_id !== 'gps-current' && p.place_id !== 'map-picker')
          ? formatDist(p._distKm != null ? p._distKm : haversineKm(ref, [p.lat, p.lon]))
          : '';
        var meta = p.meta || [p.district, p.state, distText].filter(Boolean).join(' · ');
        var badgeHtml = p.badge
          ? '<span class="s-badge ' + (p.badge === t('topMatch') ? 's-badge-top' : '') + '">' + escapeHtml(p.badge) + '</span>'
          : '';
        return hdr + '<button type="button" class="suggestion" data-idx="' + i + '">' +
          '<span class="s-emoji">' + em + '</span>' +
          '<span class="s-body"><span class="s-name">' + highlightMatch(p.name, q) + '</span>' +
          (meta ? '<span class="s-meta">' + escapeHtml(meta) + '</span>' : '') + '</span>' +
          badgeHtml + '</button>';
      }).join('');
      container.hidden = false;
      Array.prototype.forEach.call(container.querySelectorAll('.suggestion'), function (btn) {
        btn.addEventListener('click', function () {
          var p = lastPlaces[parseInt(btn.getAttribute('data-idx'), 10)];
          if (p) selectItem(p);
        });
      });
    }

    var run = debounce(function () {
      var q = input.value.trim();
      if (q.length >= 2) {
        container.innerHTML = '<div class="suggest-loading">⏳ ' + escapeHtml(t('searching')) + '</div>';
        container.hidden = false;
      }
      searchPlaces(q).then(function (places) {
        if (input.value.trim() === q) render(places);
      });
    }, 250);

    input.addEventListener('focus', function () {
      if (!input.value.trim()) searchPlaces('').then(render);
      else if (lastPlaces.length) container.hidden = false;
    });
    input.addEventListener('input', function () {
      if (clearBtn) clearBtn.hidden = !input.value.trim();
      run();
    });
    input.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape') { container.hidden = true; return; }
      if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') {
        ev.preventDefault();
        var items = container.querySelectorAll('.suggestion');
        if (!items.length) return;
        var cur = container.querySelector('.suggestion.highlighted');
        var idx = cur ? Array.prototype.indexOf.call(items, cur) : -1;
        idx = ev.key === 'ArrowDown' ? (idx + 1) % items.length : (idx - 1 + items.length) % items.length;
        items.forEach(function (x) { x.classList.remove('highlighted'); });
        items[idx].classList.add('highlighted');
      }
      if (ev.key === 'Enter' && !container.hidden) {
        ev.preventDefault();
        var hl = container.querySelector('.suggestion.highlighted') || container.querySelector('.suggestion');
        if (hl) {
          var p = lastPlaces[parseInt(hl.getAttribute('data-idx'), 10)];
          if (p) selectItem(p);
        }
      }
    });
    if (clearBtn) {
      clearBtn.addEventListener('click', function () {
        input.value = '';
        clearBtn.hidden = true;
        container.hidden = true;
        if (kind === 'origin') state.origin = null;
        else state.destination = null;
        input.focus();
      });
    }
  }

  function setOrigin(place) {
    state.origin = place;
    if (els.originInput) els.originInput.value = place.name;
    if (els.originClear) els.originClear.hidden = !place.name;
    if (els.originSuggest) els.originSuggest.hidden = true;
    maybeAutoRoute();
  }

  function setDestination(place) {
    state.destination = place;
    if (els.destInput) els.destInput.value = place.name;
    if (els.destClear) els.destClear.hidden = !place.name;
    if (els.destSuggest) els.destSuggest.hidden = true;
    maybeAutoRoute();
  }

  function maybeAutoRoute() {
    if (state.origin && state.destination && state.origin.lat != null && state.destination.lat != null) {
      openDirectionsPanel();
      setTimeout(planRoute, 200);
    }
  }

  function useGps(target) {
    if (!navigator.geolocation) { showToast(t('gpsUnavailable')); return; }
    navigator.geolocation.getCurrentPosition(function (pos) {
      var lat = pos.coords.latitude, lon = pos.coords.longitude, acc = Math.min(pos.coords.accuracy || 40, 500);
      state.userLatLng = [lat, lon];
      var place = { name: t('useGps'), lat: lat, lon: lon, category: 'gps' };
      if (target === 'dest') setDestination(place); else setOrigin(place);
      resolveReadablePlaceName(lat, lon).then(function (readable) {
        if (!readable) return;
        place.name = readable;
        if (target === 'dest' && state.destination && state.destination.lat === lat) {
          if (els.destInput) els.destInput.value = readable;
        } else if (state.origin && state.origin.lat === lat) {
          if (els.originInput) els.originInput.value = readable;
        }
      });
      if (map) map.setView([lat, lon], Math.max(map.getZoom(), 16));
      if (state.userMarker) map.removeLayer(state.userMarker);
      state.userMarker = L.layerGroup([
        L.circle([lat, lon], { radius: acc, color: '#18181B', weight: 1.5, fillColor: '#18181B', fillOpacity: 0.14, className: 'gps-pulse-ring' }),
        L.circleMarker([lat, lon], { radius: 7, color: '#FFFFFF', weight: 2.5, fillColor: '#18181B', fillOpacity: 1 })
      ]).addTo(map);
    }, function () {
      showToast(t('gpsDenied'));
      if (map && target !== 'dest') {
        var c = map.getCenter();
        setOrigin({ name: 'Map Center', lat: c.lat, lon: c.lng, category: 'map' });
      }
    }, { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 });
  }

  // =====================================================================
  // Directions Drawer & Routing Waterfall
  // =====================================================================

  function openDirectionsPanel() {
    var p = document.getElementById('directionsPanel');
    if (!p) return;
    p.hidden = false;
    requestAnimationFrame(function () { p.classList.add('open'); });
  }

  function closeDirectionsPanel() {
    var p = document.getElementById('directionsPanel');
    if (!p) return;
    p.classList.remove('open');
    setTimeout(function () {
      if (!p.classList.contains('open')) p.hidden = true;
    }, 190);
  }

  function clearNavigation() {
    if (state.navLayer) state.navLayer.clearLayers();
    var sum = document.getElementById('nav-summary');
    var steps = document.getElementById('steps-list');
    var det = document.getElementById('stepsDetails');
    var rep = document.getElementById('replayAudio');
    var act = document.getElementById('navActionsRow');
    var alt = document.getElementById('routeAltPills');
    var stp = document.getElementById('routeStopsCard');
    var fbc = document.getElementById('fareBreakdownCard');
    if (sum) { sum.hidden = true; sum.innerHTML = ''; }
    if (steps) { steps.hidden = true; steps.innerHTML = ''; }
    if (det) det.hidden = true;
    if (rep) rep.hidden = true;
    if (act) act.hidden = true;
    if (alt) { alt.hidden = true; alt.innerHTML = ''; }
    if (stp) { stp.hidden = true; stp.innerHTML = ''; }
    if (fbc) fbc.hidden = true;
  }

  async function fetchOsrmProfileRoute(origin, dest, profile, modeKey) {
    var coordsStr = origin.lon + ',' + origin.lat + ';' + dest.lon + ',' + dest.lat;
    var url = 'https://router.project-osrm.org/route/v1/' + profile + '/' + coordsStr + '?overview=full&geometries=geojson&steps=true';
    var res = await fetch(url);
    if (!res.ok) throw new Error('OSRM failed');
    var d = await res.json();
    if (!d.routes || !d.routes.length) throw new Error('No route');
    var rt = d.routes[0];
    var distKm = Math.round((rt.distance / 1000) * 100) / 100;
    var durMins = Math.max(1, Math.round(rt.duration / 60));
    if (modeKey === 'bike' && profile === 'driving') {
      durMins = Math.max(1, Math.round(distKm / 32 * 60)); // realistic Indian two-wheeler ~32 km/h
    }
    var steps = [];
    (rt.legs || []).forEach(function (lg) {
      (lg.steps || []).forEach(function (st) {
        var mn = st.maneuver || {};
        var instr = [mn.type, mn.modifier, st.name ? ('onto ' + st.name) : ''].filter(Boolean).join(' ');
        steps.push({ instruction: instr || 'Continue', distance_m: st.distance || 0, road_name: st.name || '' });
      });
    });
    var geom = (rt.geometry && rt.geometry.coordinates || []).map(function (c) { return [c[1], c[0]]; });
    var fareInr = 0, costNote = '';
    if (modeKey === 'walking') {
      fareInr = 0;
      costNote = t('freeWalk') + ' · ' + t('walkPaceNote');
    } else if (modeKey === 'bike') {
      fareInr = Math.round(distKm * 2.5);
      costNote = '~₹' + fareInr + ' (' + t('estFuelBike') + ')';
    } else if (modeKey === 'car') {
      fareInr = Math.round(distKm * 8);
      costNote = '~₹' + fareInr + ' (' + t('estFuelCar') + ')';
    } else {
      fareInr = Math.max(50, Math.round(35 + distKm * 15));
      costNote = 'Cab estimate';
    }
    var icons = { walking: '🚶', bike: '🏍️', car: '🚗', driving: '🚕' };
    var labels = { walking: t('walkMode'), bike: t('bikeMode'), car: t('carMode'), driving: t('cabMode') };
    return {
      id: modeKey,
      icon: icons[modeKey] || '🧭',
      label: labels[modeKey] || modeKey,
      mode: modeKey,
      distance_km: distKm,
      duration_mins: durMins,
      total_duration_mins: durMins,
      total_fare_inr: fareInr,
      cost_note: costNote,
      geometry: geom,
      steps: steps,
      legs: [{
        mode: modeKey === 'walking' ? 'walk' : modeKey,
        geometry: geom,
        steps: steps,
        distance_km: distKm,
        duration_mins: durMins,
        from: origin,
        to: dest
      }]
    };
  }

  async function planRoute() {
    if (!state.destination && els.destInput && els.destInput.value.trim().length >= 2) {
      var dh = await searchPlaces(els.destInput.value.trim());
      if (dh.length) { state.destination = dh[0]; els.destInput.value = dh[0].name; }
    }
    if (!state.origin && els.originInput && els.originInput.value.trim().length >= 2) {
      var oh = await searchPlaces(els.originInput.value.trim());
      if (oh.length) { state.origin = oh[0]; els.originInput.value = oh[0].name; }
    }
    if (!state.destination) { showToast(t('pickDestination')); return; }
    if (!state.origin && map) {
      var c = map.getCenter();
      state.origin = { name: 'Map Center', lat: c.lat, lon: c.lng };
      if (els.originInput) els.originInput.value = state.origin.name;
    }

    openDirectionsPanel();
    var sumEl = document.getElementById('nav-summary');
    if (sumEl) { sumEl.hidden = false; sumEl.innerHTML = '<span class="text-zinc-500">' + escapeHtml(t('routeLoading')) + '</span>'; }

    var data = null, usedFallback = false;
    if (state.travelMode === 'transit' || state.travelMode === 'private_auto') {
      try {
        var r1 = await fetch(API_BASE + '/navigate', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            utterance: state.origin.name + ' to ' + state.destination.name,
            language: state.lang === 'te' ? 'te-IN' : 'en-IN',
            origin_lat: state.origin.lat, origin_lon: state.origin.lon,
            dest_lat: state.destination.lat, dest_lon: state.destination.lon,
            route_mode: state.travelMode
          })
        });
        if (r1.ok) data = await r1.json();
      } catch (e) {}
      if (!data || !data.legs || !data.legs.length) {
        usedFallback = true;
        try {
          var r2 = await fetch(API_BASE + '/directions', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              origin_lat: state.origin.lat, origin_lon: state.origin.lon,
              dest_lat: state.destination.lat, dest_lon: state.destination.lon,
              mode: 'driving'
            })
          });
          if (r2.ok) data = await r2.json();
        } catch (e) {}
      }
    } else if (state.travelMode === 'walking' || state.travelMode === 'bike' || state.travelMode === 'car') {
      usedFallback = true;
      var prof = state.travelMode === 'walking' ? 'foot' : (state.travelMode === 'bike' ? 'cycling' : 'driving');
      try {
        data = await fetchOsrmProfileRoute(state.origin, state.destination, prof, state.travelMode);
      } catch (e) {
        if (state.travelMode !== 'car') {
          try { data = await fetchOsrmProfileRoute(state.origin, state.destination, 'driving', state.travelMode); } catch (e2) {}
        }
      }
      if (!data) {
        try {
          var rFb = await fetch(API_BASE + '/directions', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              origin_lat: state.origin.lat, origin_lon: state.origin.lon,
              dest_lat: state.destination.lat, dest_lon: state.destination.lon,
              mode: state.travelMode === 'walking' ? 'walking' : 'driving'
            })
          });
          if (rFb.ok) data = await rFb.json();
        } catch (e) {}
      }
      if (data && !data.alternatives) {
        var distBase = data.distance_km || Math.max(0.5, Math.round(haversineKm([state.origin.lat, state.origin.lon], [state.destination.lat, state.destination.lon]) * 120) / 100);
        data.alternatives = [
          Object.assign({}, data, { id: state.travelMode, icon: data.icon || (state.travelMode === 'walking' ? '🚶' : (state.travelMode === 'bike' ? '🏍️' : '🚗')), label: data.label || state.travelMode }),
          { id: 'cmp_car', icon: '🚗', label: t('carMode'), distance_km: distBase, total_duration_mins: Math.max(1, Math.round(distBase / 35 * 60)), total_fare_inr: Math.round(distBase * 8), cost_note: t('estFuelCar'), legs: data.legs, switchMode: 'car' },
          { id: 'cmp_bike', icon: '🏍️', label: t('bikeMode'), distance_km: distBase, total_duration_mins: Math.max(1, Math.round(distBase / 30 * 60)), total_fare_inr: Math.round(distBase * 2.5), cost_note: t('estFuelBike'), legs: data.legs, switchMode: 'bike' },
          { id: 'cmp_walk', icon: '🚶', label: t('walkMode'), distance_km: distBase, total_duration_mins: Math.max(1, Math.round(distBase / 5 * 60)), total_fare_inr: 0, cost_note: t('freeWalk'), legs: data.legs, switchMode: 'walking' }
        ].filter(function (a, i) {
          return i === 0 || a.switchMode !== state.travelMode;
        });
      }
    } else {
      usedFallback = true;
      try {
        var r3 = await fetch(API_BASE + '/directions', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            origin_lat: state.origin.lat, origin_lon: state.origin.lon,
            dest_lat: state.destination.lat, dest_lon: state.destination.lon,
            mode: state.travelMode
          })
        });
        if (r3.ok) data = await r3.json();
      } catch (e) {}
    }

    if (!data) {
      if (sumEl) sumEl.innerHTML = '<span class="text-red-700">' + escapeHtml(t('routeError')) + '</span>';
      return;
    }

<<<<<<< Updated upstream
    applyRouteResult(data, usedFallback);
  }
=======
    clearNavigation();
    var alternatives = Array.isArray(data.alternatives) && data.alternatives.length ? data.alternatives : null;
    var defaultIdx = 0;
    if (alternatives && state.travelMode === 'driving') {
      var cabIdx = alternatives.findIndex(function (a) { return a.id === 'cab_taxi'; });
      if (cabIdx >= 0) defaultIdx = cabIdx;
    } else if (alternatives && state.travelMode === 'private_auto') {
      var paIdx = alternatives.findIndex(function (a) { return a.id === 'private_auto'; });
      if (paIdx >= 0) defaultIdx = paIdx;
    }
>>>>>>> Stashed changes

  function renderRouteOption(optData, usedFallback) {
    if (state.navLayer) state.navLayer.clearLayers();
    var sumEl = document.getElementById('nav-summary');
    var legs = optData.legs || [];
    if (!legs.length && optData.geometry) {
      if (optData.geometry.type === 'Point' && Array.isArray(optData.geometry.coordinates) && optData.geometry.coordinates.length >= 2) {
        var ptLon = optData.geometry.coordinates[0];
        var ptLat = optData.geometry.coordinates[1];
        L.marker([ptLat, ptLon], { icon: pinIcon('B', '#B91C1C'), zIndexOffset: 900 }).addTo(state.navLayer);
        if (map) map.flyTo([ptLat, ptLon], 13);
      } else {
        legs = [{
          mode: state.travelMode === 'walking' ? 'walk' : (state.travelMode === 'private_auto' ? 'private_auto' : 'direct_road'),
          geometry: optData.geometry, steps: optData.steps || [],
          distance_km: optData.distance_km, duration_mins: optData.duration_mins,
          from: state.origin, to: state.destination
        }];
      }
    }

<<<<<<< Updated upstream
    var allCoords = [], allSteps = [];
    legs.forEach(function (leg, li) {
      var isRtc = leg.mode === 'rtc_bus';
      var isAuto = leg.mode === 'shared_auto' || leg.mode === 'private_auto';
      var isWalk = leg.mode === 'walk';
      var color = isRtc ? '#18181B' : (isAuto ? '#3F3F46' : (isWalk ? '#71717A' : '#18181B'));
      var dash = isAuto ? '10,8' : (isWalk ? '4,6' : null);
      var coords = Array.isArray(leg.geometry)
        ? leg.geometry
        : (leg.geometry && leg.geometry.coordinates ? leg.geometry.coordinates.map(function (c) { return [c[1], c[0]]; }) : []);
      if (coords.length > 1) {
        L.polyline(coords, { color: color, weight: isRtc ? 5 : 4, opacity: 0.9, dashArray: dash }).addTo(state.navLayer);
        allCoords = allCoords.concat(coords);
      }
      (leg.steps || []).forEach(function (s) {
        allSteps.push({
          icon: isRtc ? '🚌' : (isAuto ? '🛺' : (isWalk ? '🚶' : '🚕')),
          instruction: s.instruction || s.road_name || 'Continue',
          meta: Math.round(s.distance_m || 0) + ' m'
=======
      var allCoords = [], allSteps = [], legBadges = [];
      legs.forEach(function (leg, li) {
        var isRtc = leg.mode === 'rtc_bus';
        var isAuto = leg.mode === 'shared_auto' || leg.mode === 'private_auto';
        var isWalk = leg.mode === 'walk' || leg.mode === 'walking';
        var isBike = leg.mode === 'bike';
        var isCar = leg.mode === 'car';
        var color = isRtc ? '#2563EB' : (isAuto ? '#D97706' : (isWalk ? '#52525B' : (isBike ? '#4F46E5' : (isCar ? '#2563EB' : '#18181B'))));
        var dash = isAuto ? '10,8' : (isWalk ? '4, 8' : null);
        if (isRtc) legBadges.push('<span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-[#2563EB] text-white">🚌 APSRTC Bus</span>');
        else if (isAuto) legBadges.push('<span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-[#D97706] text-white">🛺 ' + (leg.mode === 'private_auto' ? 'Private Auto' : '7-Seater Auto') + '</span>');
        else if (isWalk) legBadges.push('<span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-zinc-700 text-white">🚶 ' + escapeHtml(t('walkMode')) + '</span>');
        else if (isBike) legBadges.push('<span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-[#4F46E5] text-white">🏍️ ' + escapeHtml(t('bikeMode')) + '</span>');
        else if (isCar) legBadges.push('<span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-[#2563EB] text-white">🚗 ' + escapeHtml(t('carMode')) + '</span>');
        var coords = Array.isArray(leg.geometry)
          ? leg.geometry
          : (leg.geometry && leg.geometry.coordinates ? leg.geometry.coordinates.map(function (c) { return [c[1], c[0]]; }) : []);
        if (coords.length > 1) {
          L.polyline(coords, { color: color, weight: isRtc ? 5 : 4, opacity: 0.92, dashArray: dash }).addTo(state.navLayer);
          allCoords = allCoords.concat(coords);
        }
        (leg.steps || []).forEach(function (s) {
          allSteps.push({
            icon: isRtc ? '🚌' : (isAuto ? '🛺' : (isWalk ? '🚶' : (isBike ? '🏍️' : (isCar ? '🚗' : '🚕')))),
            instruction: s.instruction || s.road_name || 'Continue',
            meta: Math.round(s.distance_m || 0) + ' m'
          });
>>>>>>> Stashed changes
        });
      });
      if (li === 0 && leg.from && leg.from.lat != null) {
        L.marker([leg.from.lat, leg.from.lon], { icon: pinIcon('A', '#18181B'), zIndexOffset: 900 }).addTo(state.navLayer);
      }
      if (li === legs.length - 1 && leg.to && leg.to.lat != null) {
        L.marker([leg.to.lat, leg.to.lon], { icon: pinIcon('B', '#B91C1C'), zIndexOffset: 900 }).addTo(state.navLayer);
      }
    });

    var interStops = optData.intermediate_stops || [];
    interStops.forEach(function (st) {
      if (st.lat != null && st.lon != null) {
        L.circleMarker([st.lat, st.lon], {
          radius: 4, color: '#18181B', weight: 1.5, fillColor: '#FFFFFF', fillOpacity: 1
        }).bindTooltip(escapeHtml(st.stop_name + ' (' + st.distance_from_start_km + ' km)')).addTo(state.navLayer);
      }
    });

    if (allCoords.length > 1 && map) map.fitBounds(L.latLngBounds(allCoords), { padding: [60, 60] });

<<<<<<< Updated upstream
    var distLabel = optData.distance_km != null ? formatDist(optData.distance_km) + ' · ' : '';
    var fareLabel = optData.total_fare_inr != null ? '₹' + optData.total_fare_inr + ' · ' : '';
    var durVal = optData.total_duration_mins != null ? optData.total_duration_mins : (optData.duration_mins || 0);
    var html = '';
    if (!usedFallback) {
      html = '<div class="font-bold text-zinc-900">' + escapeHtml((optData.icon || '🚌') + ' ' + (optData.label || t('availableOptions'))) + '</div>' +
        '<div class="text-base font-bold text-zinc-900 mt-0.5">' + fareLabel + distLabel + durVal + ' ' + escapeHtml(t('minShort')) + '</div>' +
        (optData.spoken_instruction_en ? '<div class="text-zinc-600 mt-1">' + escapeHtml(state.lang === 'te' ? (optData.spoken_instruction_te || optData.spoken_instruction_en) : optData.spoken_instruction_en) + '</div>' : '');
      if (optData.cutoff_warning) html += '<div class="mt-2 bg-red-50 border border-red-200 text-red-700 rounded-lg px-2.5 py-1.5">⚠️ ' + escapeHtml(t('eveningCutoff')) + '</div>';
    } else {
      html = '<div class="font-bold text-zinc-900">🧭 ' + escapeHtml(t('modeDirections')) + '</div>' +
        '<div class="text-base font-bold text-zinc-900 mt-0.5">' + fareLabel + distLabel + (optData.duration_mins || 0) + ' ' + escapeHtml(t('minShort')) + '</div>';
      if (usedFallback && state.travelMode === 'transit') {
        html += '<div class="mt-2 bg-zinc-100 border border-zinc-200 text-zinc-700 rounded-lg px-2.5 py-1.5">ℹ️ ' + escapeHtml(t('showingRoadRoute')) + '</div>';
      }
    }
    if (sumEl) { sumEl.hidden = false; sumEl.innerHTML = html; }

    // Boarding -> Intermediate Stops -> Dropping Card
    var stopsCard = document.getElementById('routeStopsCard');
    if (stopsCard) {
      var bp = optData.boarding_point || (legs[0] && legs[0].from);
      var dp = optData.dropping_point || (legs[legs.length - 1] && legs[legs.length - 1].to);
      var th = optData.transfer_hub;
      if (bp || dp || interStops.length) {
        var sHtml = '<div class="font-bold text-zinc-900 flex items-center justify-between"><span>🚏 Route Stops &amp; Corridor</span><span class="text-[10px] text-zinc-500 font-normal">' + interStops.length + ' stops</span></div>';
        sHtml += '<div class="space-y-1.5 pl-2 border-l-2 border-zinc-200 ml-1">';
        if (bp && bp.name) sHtml += '<div class="flex justify-between gap-2"><span class="font-semibold text-zinc-900">🟢 Board: ' + escapeHtml(bp.name) + '</span><span class="text-zinc-400">0 km</span></div>';
        interStops.slice(0, 8).forEach(function (st) {
          sHtml += '<div class="flex justify-between gap-2 text-zinc-600"><span class="truncate">• ' + escapeHtml(st.stop_name) + '</span><span class="text-zinc-400 shrink-0">' + st.distance_from_start_km + ' km (+' + st.segment_distance_km + ')</span></div>';
        });
        if (interStops.length > 8) sHtml += '<div class="text-[10px] text-zinc-400">+ ' + (interStops.length - 8) + ' more intermediate stops along corridor</div>';
        if (th && th.name && (!dp || th.name !== dp.name)) sHtml += '<div class="flex justify-between gap-2 text-zinc-800"><span class="font-semibold">🔄 Transfer: ' + escapeHtml(th.name) + '</span></div>';
        if (dp && dp.name) sHtml += '<div class="flex justify-between gap-2"><span class="font-semibold text-red-700">🏁 Drop: ' + escapeHtml(dp.name) + '</span><span class="text-zinc-400">' + (optData.distance_km || '') + ' km</span></div>';
        sHtml += '</div>';
        stopsCard.innerHTML = sHtml;
        stopsCard.hidden = false;
      } else {
        stopsCard.hidden = true;
      }
    }
=======
      var distLabel = optData.distance_km != null ? formatDist(optData.distance_km) : '';
      var fareVal = optData.total_fare_inr != null ? '₹' + optData.total_fare_inr : '₹—';
      var durVal = (optData.total_duration_mins || optData.duration_mins || 0) + ' ' + t('minShort');
      var badgeStrip = legBadges.length ? '<div class="flex flex-wrap gap-1 mt-2">' + legBadges.join('') + '</div>' : '';
      var cutoffHtml = optData.cutoff_warning
        ? '<div class="mt-2 bg-amber-50 border border-amber-300 text-amber-900 rounded-xl px-2.5 py-1.5 text-[11px] font-semibold flex items-center gap-1.5"><span>⚠️</span><span>19:30 ' + escapeHtml(t('eveningCutoff')) + '</span></div>'
        : '';
      var html = '';
      if (!usedFallback) {
        html = '<div class="flex items-center justify-between gap-2">' +
          '<div class="font-bold text-[#18181B] text-xs">' + escapeHtml((optData.icon || '🚌') + ' ' + (optData.label || t('availableOptions'))) + '</div>' +
          (distLabel ? '<span class="text-[11px] font-semibold text-[#52525B]">' + escapeHtml(distLabel) + '</span>' : '') +
          '</div>' +
          '<div class="flex items-baseline gap-2.5 mt-1">' +
          '<span class="text-xl font-extrabold text-[#18181B] tracking-tight">' + escapeHtml(fareVal) + '</span>' +
          '<span class="text-sm font-bold text-[#52525B]">' + escapeHtml(durVal) + '</span>' +
          '</div>' +
          cutoffHtml +
          badgeStrip +
          (optData.spoken_instruction_en ? '<div class="text-zinc-600 mt-2 text-[11.5px]">' + escapeHtml(state.lang === 'te' ? (optData.spoken_instruction_te || optData.spoken_instruction_en) : optData.spoken_instruction_en) + '</div>' : '');
      } else {
        html = '<div class="flex items-center justify-between gap-2">' +
          '<div class="font-bold text-[#18181B] text-xs">' + escapeHtml((optData.icon || '🧭') + ' ' + (optData.label || t('modeDirections'))) + '</div>' +
          (distLabel ? '<span class="text-[11px] font-semibold text-[#52525B]">' + escapeHtml(distLabel) + '</span>' : '') +
          '</div>' +
          '<div class="flex items-baseline gap-2.5 mt-1">' +
          '<span class="text-xl font-extrabold text-[#18181B] tracking-tight">' + escapeHtml(fareVal) + '</span>' +
          '<span class="text-sm font-bold text-[#52525B]">' + escapeHtml(durVal) + '</span>' +
          '</div>' +
          (optData.cost_note ? '<div class="text-[11px] text-zinc-600 mt-1">' + escapeHtml(optData.cost_note) + '</div>' : '') +
          badgeStrip;
        if (usedFallback && state.travelMode === 'transit') {
          html += '<div class="mt-2 bg-zinc-100 border border-zinc-200 text-zinc-700 rounded-lg px-2.5 py-1.5">ℹ️ ' + escapeHtml(t('showingRoadRoute')) + '</div>';
        }
      }
      if (sumEl) { sumEl.hidden = false; sumEl.innerHTML = html; }
      var focusBtn = document.getElementById('navFocusBtn');
      if (focusBtn && allCoords.length > 1 && map) {
        focusBtn.onclick = function () { map.fitBounds(L.latLngBounds(allCoords), { padding: [60, 60] }); };
      }
      var audioIconBtn = document.getElementById('navAudioIconBtn');
      if (audioIconBtn) {
        audioIconBtn.onclick = function () {
          var rep = document.getElementById('replayAudio');
          if (rep) rep.click();
        };
      }
>>>>>>> Stashed changes

    // Transparent Fare Breakdown Card
    var fbc = document.getElementById('fareBreakdownCard');
    var fbb = document.getElementById('fareBreakdownBody');
    var fbadge = document.getElementById('fareTypeBadge');
    var ftitle = document.getElementById('fareCardTitle');
    var fb = optData.fare_breakdown;
    if (fbc && fbb && fb && Array.isArray(fb.legs_breakdown) && fb.legs_breakdown.length) {
      if (ftitle) ftitle.textContent = 'Fare Breakdown · ₹' + fb.total_estimated_fare_inr;
      if (fbadge) {
        var isOfficial = fb.fare_type === 'operator_verified';
        fbadge.textContent = isOfficial ? 'Official Fare' : 'Estimated Fare';
        fbadge.className = isOfficial
          ? 'text-[10px] px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 font-semibold'
          : 'text-[10px] px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200 font-semibold';
      }
      var fbHtml = fb.legs_breakdown.map(function (lb) {
        return '<div class="border border-zinc-100 rounded-lg p-2 bg-slate-50 space-y-1">' +
          '<div class="flex justify-between font-semibold text-zinc-900"><span>' + escapeHtml(lb.mode_label) + ' (' + lb.distance_km + ' km)</span><span>₹' + lb.subtotal_inr + '</span></div>' +
          '<div class="grid grid-cols-3 gap-1 text-[10px] text-zinc-600">' +
          '<span>Base: ₹' + lb.base_fare_inr + '</span>' +
          '<span>Dist: ₹' + lb.distance_charge_inr + '</span>' +
          '<span>Extra: ₹' + lb.extra_charges_inr + '</span>' +
          '</div>' +
          '<div class="text-[10px] text-zinc-500">' + escapeHtml(lb.rate_card_note || '') + '</div>' +
          '</div>';
      }).join('');
      fbHtml += '<div class="text-[10px] text-zinc-500 pt-1">' + escapeHtml(fb.pricing_disclaimer || '') + '</div>';
      fbb.innerHTML = fbHtml;
      fbc.hidden = false;
    } else if (fbc) {
      fbc.hidden = true;
    }

<<<<<<< Updated upstream
    var stepsEl = document.getElementById('steps-list');
    var detEl = document.getElementById('stepsDetails');
    var cntEl = document.getElementById('stepsCount');
    if (stepsEl && detEl && allSteps.length) {
      detEl.hidden = false;
      stepsEl.hidden = false;
      if (cntEl) cntEl.textContent = allSteps.length + ' ' + t('stepsLabel');
      stepsEl.innerHTML = allSteps.map(function (s) {
        return '<li class="pt-1.5 flex items-start gap-2"><span>' + s.icon + '</span><span class="flex-1">' + escapeHtml(s.instruction) + '</span><span class="text-zinc-400 shrink-0">' + escapeHtml(s.meta) + '</span></li>';
      }).join('');
    } else if (detEl) {
      detEl.hidden = true;
    }
=======
      // Transparent Fare Breakdown Card
      var fbc = document.getElementById('fareBreakdownCard');
      var fbb = document.getElementById('fareBreakdownBody');
      var fbadge = document.getElementById('fareTypeBadge');
      var ftitle = document.getElementById('fareCardTitle');
      var fb = optData.fare_breakdown;
      if (fbc && fbb && fb && Array.isArray(fb.legs_breakdown) && fb.legs_breakdown.length) {
        if (ftitle) ftitle.textContent = 'Fare Breakdown · ₹' + fb.total_estimated_fare_inr;
        if (fbadge) {
          var isOfficial = fb.fare_type === 'operator_verified';
          fbadge.textContent = isOfficial ? 'Official Fare' : 'Estimated Fare';
          fbadge.className = isOfficial
            ? 'text-[10px] px-2 py-0.5 rounded-full bg-[#2563EB]/10 text-[#2563EB] border border-[#2563EB]/30 font-semibold'
            : 'text-[10px] px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200 font-semibold';
        }
        var fbHtml = fb.legs_breakdown.map(function (lb) {
          return '<div class="border border-zinc-100 rounded-lg p-2 bg-slate-50 space-y-1">' +
            '<div class="flex justify-between font-semibold text-zinc-900"><span>' + escapeHtml(lb.mode_label) + ' (' + lb.distance_km + ' km)</span><span>₹' + lb.subtotal_inr + '</span></div>' +
            '<div class="grid grid-cols-3 gap-1 text-[10px] text-zinc-600">' +
            '<span>Base: ₹' + lb.base_fare_inr + '</span>' +
            '<span>Dist: ₹' + lb.distance_charge_inr + '</span>' +
            '<span>Extra: ₹' + lb.extra_charges_inr + '</span>' +
            '</div>' +
            '<div class="text-[10px] text-zinc-500">' + escapeHtml(lb.rate_card_note || '') + '</div>' +
            '</div>';
        }).join('');
        fbHtml += '<div class="text-[10px] text-zinc-500 pt-1">' + escapeHtml(fb.pricing_disclaimer || '') + '</div>';
        fbb.innerHTML = fbHtml;
        fbc.hidden = false;
      } else if (fbc) {
        fbc.hidden = true;
      }
>>>>>>> Stashed changes

    var repBtn = document.getElementById('replayAudio');
    if (repBtn) {
      var origLabel = state.origin ? state.origin.name : 'Current location';
      var destLabel = state.destination ? state.destination.name : '';
      var teT = optData.spoken_instruction_te || '';
      var enT = optData.spoken_instruction_en || ('Route from ' + origLabel + ' to ' + destLabel + ', ' + durVal + ' minutes.');
      repBtn.setAttribute('data-te-text', teT || enT);
      repBtn.setAttribute('data-en-text', enT);
      repBtn.hidden = false;
    }
  }

  function applyRouteResult(data, usedFallback) {
    clearNavigation();
    var alternatives = Array.isArray(data.alternatives) && data.alternatives.length ? data.alternatives : null;
    var defaultIdx = 0;
    if (alternatives && state.travelMode === 'driving') {
      var cabIdx = alternatives.findIndex(function (a) { return a.id === 'cab_taxi'; });
      if (cabIdx >= 0) defaultIdx = cabIdx;
    }

    var altEl = document.getElementById('routeAltPills');
    if (altEl && alternatives) {
      altEl.innerHTML = alternatives.map(function (alt, idx) {
        var active = idx === defaultIdx;
        return '<button type="button" data-alt-idx="' + idx + '" class="alt-pill text-left p-2 rounded-xl border text-[11px] transition ' +
          (active ? 'bg-zinc-900 text-white border-zinc-900' : 'bg-white text-zinc-800 border-zinc-200 hover:bg-zinc-50') + '">' +
          '<div class="font-bold truncate">' + escapeHtml((alt.icon || '') + ' ' + alt.label) + '</div>' +
          '<div class="mt-0.5 ' + (active ? 'text-zinc-200' : 'text-zinc-500') + '">₹' + (alt.total_fare_inr || 0) + ' · ' + (alt.distance_km || 0) + ' km</div>' +
          '<div class="text-[10px] ' + (active ? 'text-zinc-300' : 'text-zinc-400') + '">' + (alt.total_duration_mins || 0) + ' min</div>' +
          '</button>';
      }).join('');
      altEl.hidden = false;
      Array.prototype.forEach.call(altEl.querySelectorAll('.alt-pill'), function (btn) {
        btn.addEventListener('click', function () {
          var selIdx = parseInt(btn.getAttribute('data-alt-idx'), 10);
          var chosen = alternatives[selIdx];
          if (chosen && chosen.switchMode) {
            state.travelMode = chosen.switchMode;
            Array.prototype.forEach.call(document.querySelectorAll('.dir-mode-btn'), function (x) {
              var actMode = x.getAttribute('data-travel-mode') === state.travelMode;
              x.className = actMode
                ? 'dir-mode-btn px-2.5 py-1 rounded-full text-[11px] font-semibold bg-[#18181B] text-white whitespace-nowrap transition'
                : 'dir-mode-btn px-2.5 py-1 rounded-full text-[11px] font-semibold text-[#52525B] hover:text-[#18181B] whitespace-nowrap transition';
            });
            planRoute();
            return;
          }
          Array.prototype.forEach.call(altEl.querySelectorAll('.alt-pill'), function (b, i) {
            var act = i === selIdx;
            b.className = 'alt-pill text-left p-2 rounded-xl border text-[11px] transition ' +
              (act ? 'bg-zinc-900 text-white border-zinc-900' : 'bg-white text-zinc-800 border-zinc-200 hover:bg-zinc-50');
          });
<<<<<<< Updated upstream
          renderRouteOption(alternatives[selIdx], usedFallback);
=======
          renderActiveOption(chosen);
>>>>>>> Stashed changes
        });
      });
      renderRouteOption(alternatives[defaultIdx], usedFallback);
    } else {
      renderRouteOption(data, usedFallback);
    }

    var actRow = document.getElementById('navActionsRow');
    var waBtn = document.getElementById('navWhatsappBtn');
    var saveBtn = document.getElementById('navSaveBtn');
    var origName = state.origin ? state.origin.name : '';
    var destName = state.destination ? state.destination.name : '';
    var routeLabel = origName ? (origName + ' → ' + destName) : destName;
    if (actRow) actRow.hidden = false;
    if (waBtn) waBtn.href = 'https://wa.me/?text=' + encodeURIComponent('VaaniMarg · ' + routeLabel + ' · ' + (data.total_duration_mins || data.duration_mins || 0) + ' min');
    if (saveBtn) {
      saveBtn.onclick = function () {
        if (!state.googleUser) { showToast(t('signInToSave')); return; }
        saveRouteToBackend({
          route_id: 'nav-' + Date.now(), route_name: routeLabel,
          from: origName, to: destName,
          fare_inr: data.total_fare_inr || 0, duration_mins: data.total_duration_mins || data.duration_mins || 0
        }).then(function () { showToast(t('toastRouteSaved')); });
      };
    }

    // Record in Timeline
    if (destName) {
      var tl = state.timeline || [];
      tl.unshift({
        name: routeLabel, from: origName, to: destName,
        distance_km: Number(data.distance_km || 0), fare_inr: Number(data.total_fare_inr || 0),
        at: new Date().toISOString()
      });
      if (tl.length > 30) tl = tl.slice(0, 30);
      state.timeline = tl;
      saveStorage(STORAGE_KEYS.timeline, tl);
    }
  }

  // =====================================================================
  // Map Tools: Travel Time & Measure
  // =====================================================================

  function setMapTool(tool) {
    state.activeTool = state.activeTool === tool ? null : tool;
    Array.prototype.forEach.call(document.querySelectorAll('[data-tool]'), function (b) {
      b.classList.toggle('active', b.getAttribute('data-tool') === state.activeTool);
    });
    var row = document.getElementById('toolStatusRow');
    var txt = document.getElementById('toolStatusText');
    if (!state.activeTool) {
      clearMapTools();
      if (row) row.hidden = true;
      return;
    }
    if (row && txt) {
      row.hidden = false;
      txt.textContent = state.activeTool === 'measure'
        ? 'Click 2+ points on map to measure distance'
        : 'Click anywhere on map for 10/20/30-min reach rings';
    }
  }

  function clearMapTools() {
    state.measurePoints = [];
    if (state.measureLayer) state.measureLayer.clearLayers();
    if (state.travelTimeLayer) state.travelTimeLayer.clearLayers();
  }

  function handleMeasureClick(latlng) {
    state.measurePoints.push([latlng.lat, latlng.lng]);
    state.measureLayer.clearLayers();
    state.measurePoints.forEach(function (pt, idx) {
      L.circleMarker(pt, { radius: 5, color: '#18181B', fillColor: '#FFFFFF', fillOpacity: 1, weight: 2 }).addTo(state.measureLayer);
      if (idx > 0) {
        L.polyline([state.measurePoints[idx - 1], pt], { color: '#18181B', weight: 3, dashArray: '6,5' }).addTo(state.measureLayer);
      }
    });
    var totalKm = 0;
    for (var i = 1; i < state.measurePoints.length; i++) {
      totalKm += haversineKm(state.measurePoints[i - 1], state.measurePoints[i]);
    }
    var txt = document.getElementById('toolStatusText');
    if (txt) txt.textContent = state.measurePoints.length + ' pts · Total: ' + formatDist(totalKm);
  }

  function handleTravelTimeClick(latlng) {
    state.travelTimeLayer.clearLayers();
    var rings = [
      { mins: 10, km: 3.5, color: '#18181B', fill: 0.14 },
      { mins: 20, km: 7.5, color: '#52525B', fill: 0.08 },
      { mins: 30, km: 12.0, color: '#A1A1AA', fill: 0.04 }
    ];
    rings.slice().reverse().forEach(function (r) {
      L.circle([latlng.lat, latlng.lng], { radius: r.km * 1000, color: r.color, weight: 1.5, fillColor: r.color, fillOpacity: r.fill }).addTo(state.travelTimeLayer);
    });
    var nearby = (state.stops || []).filter(function (s) {
      return haversineKm([latlng.lat, latlng.lng], [s.lat, s.lon]) <= 12.0;
    }).length;
    var txt = document.getElementById('toolStatusText');
    if (txt) txt.textContent = '10/20/30 min rings · ' + nearby + ' transit hubs reachable';
  }

  // =====================================================================
  // Floating Contextual Card, Modals & All 18 Drawer Menu Workflows
  // =====================================================================

  function closeFloatingCard() {
    var card = document.getElementById('floatingPlaceCard');
    if (card) card.classList.remove('open');
    state.floatingCardLatLng = null;
    if (state.activeMarkerEl) {
      state.activeMarkerEl.classList.remove('vm-marker-active');
      state.activeMarkerEl = null;
    }
  }

  function positionFloatingCard(latlng) {
    var card = document.getElementById('floatingPlaceCard');
    if (!card || !map || !latlng) return;
    var pt = map.latLngToContainerPoint(latlng);
    var rect = map.getContainer().getBoundingClientRect();
    var cardW = Math.min(320, window.innerWidth - 24);
    var cardH = card.offsetHeight || 360;
    var pad = 16;

    var left = rect.left + pt.x + 20;
    if (left + cardW > window.innerWidth - pad) {
      left = rect.left + pt.x - cardW - 20;
    }
    if (left < pad) {
      left = Math.max(pad, Math.min(window.innerWidth - cardW - pad, rect.left + pt.x - cardW / 2));
    }

    var top = rect.top + pt.y - Math.min(100, cardH / 3);
    if (top + cardH > window.innerHeight - pad) {
      top = window.innerHeight - cardH - pad;
    }
    if (top < pad) top = pad;

    card.style.left = Math.round(left) + 'px';
    card.style.top = Math.round(top) + 'px';
  }

  async function openFloatingCard(feature, marker) {
    var card = document.getElementById('floatingPlaceCard');
    if (!card) return;
    if (state.activeMarkerEl) {
      state.activeMarkerEl.classList.remove('vm-marker-active');
      state.activeMarkerEl = null;
    }
    if (marker && typeof marker.getElement === 'function') {
      var el = marker.getElement();
      if (el) {
        el.classList.add('vm-marker-active');
        state.activeMarkerEl = el;
      }
    }

    document.getElementById('sheetTitle').textContent = feature.name || '';
    document.getElementById('sheetCategory').textContent = (feature.category || 'place').replace(/_/g, ' ');
    document.getElementById('sheetCoords').textContent = feature.lat != null ? feature.lat.toFixed(5) + ', ' + feature.lon.toFixed(5) : '';
    document.getElementById('sheetSource').textContent = feature.source || 'OpenStreetMap';

    var addrEl = document.getElementById('sheetAddress');
    if (addrEl) addrEl.textContent = feature.district ? (feature.district + (feature.state ? ', ' + feature.state : '')) : 'Resolving address…';

    var distEl = document.getElementById('sheetDistance');
    if (distEl && feature.lat != null && feature.lon != null) {
      var ref = state.origin || (map ? { lat: map.getCenter().lat, lon: map.getCenter().lng } : null);
      if (ref && ref.lat != null) {
        distEl.textContent = formatDist(haversineKm([ref.lat, ref.lon], [feature.lat, feature.lon])) + ' away';
      } else {
        distEl.textContent = feature.district || 'Selected Location';
      }
    }

    var photoWrap = document.getElementById('fpPhotoWrap');
    if (photoWrap) photoWrap.hidden = true;
    var osmTagsEl = document.getElementById('fpOsmTags');
    if (osmTagsEl) { osmTagsEl.hidden = true; osmTagsEl.innerHTML = ''; }

    var noticeEl = document.getElementById('sheetNotice');
    var isInfra = feature.category === 'traffic_signal' || feature.category === 'crossing' || feature.category === 'roundabout';
    if (noticeEl) {
      if (isInfra && feature.category === 'traffic_signal') {
        var sigId = feature.signal_id || feature.id || 'OSM_SIGNAL';
        var coordText = (feature.lat != null && feature.lon != null)
          ? Number(feature.lat).toFixed(5) + ', ' + Number(feature.lon).toFixed(5)
          : '';
        var running = !!state.greenWave.running;
        var states = state.greenWave.signalStates || {};
        if (running && states[sigId]) {
          var stLabel = states[sigId] === 'green' ? 'GREEN PREEMPTED'
            : (states[sigId] === 'amber' ? 'FLUSH (AMBER)'
            : (states[sigId] === 'reset' ? 'RESET' : 'RED'));
          noticeEl.textContent = 'Signal ID: ' + sigId + ' · Coords: ' + coordText + ' · 108 Green-Wave state: ' + stLabel + '. Verified static OSM signal location — live municipal signal timing feed not connected.';
        } else {
          noticeEl.textContent = 'Signal ID: ' + sigId + ' · Coords: ' + coordText + ' · Verified static OSM signal location — live municipal signal timing feed not connected.';
        }
        noticeEl.hidden = false;
      } else if (isInfra) {
        noticeEl.textContent = feature.status_note || feature.disclaimer || 'Verified static OSM signal location — live municipal signal timing feed not connected';
        noticeEl.hidden = false;
      } else {
        noticeEl.hidden = true;
      }
    }

    document.getElementById('sheetDirections').onclick = function () {
      setDestination({ name: feature.name, lat: feature.lat, lon: feature.lon, category: feature.category });
      openDirectionsPanel();
      planRoute();
      closeFloatingCard();
    };
    var setStartBtn = document.getElementById('sheetSetStart');
    if (setStartBtn) {
      setStartBtn.onclick = function () {
        setOrigin({ name: feature.name, lat: feature.lat, lon: feature.lon, category: feature.category });
        openDirectionsPanel();
        closeFloatingCard();
      };
    }

    if (feature.lat != null && feature.lon != null) {
      state.floatingCardLatLng = L.latLng(feature.lat, feature.lon);
      positionFloatingCard(state.floatingCardLatLng);
    }
    card.classList.add('open');

    var listEl = document.getElementById('sheetNearbyList');
    if (listEl) listEl.innerHTML = '<div class="text-zinc-500 py-2 text-center">Loading real-world details…</div>';
    if (feature.lat == null || feature.lon == null) return;

    var activeMainTab = 'overview';
    var activeSubTab = 'tourist_attractions';
    var detailsData = null;

    function renderMainTab(mainTab) {
      activeMainTab = mainTab;
      Array.prototype.forEach.call(document.querySelectorAll('[data-fp-tab]'), function (b) {
        var act = b.getAttribute('data-fp-tab') === mainTab;
        b.className = 'fp-tab-btn flex-1 py-1 rounded-lg text-[11px] font-semibold ' +
          (act ? 'bg-white text-zinc-900 shadow-sm' : 'text-zinc-600 hover:text-zinc-900');
      });
      var subRow = document.getElementById('fpNearbySubtabs');
      if (subRow) subRow.hidden = mainTab !== 'nearby';
      if (!listEl || !detailsData) return;

      if (mainTab === 'overview') {
        var st = detailsData.stop || {};
        var rows = [];
        if (st.address) rows.push('<div><span class="text-zinc-400">Address:</span> ' + escapeHtml(st.address) + '</div>');
        if (st.district) rows.push('<div><span class="text-zinc-400">District:</span> ' + escapeHtml(st.district + (st.pincode ? ' · ' + st.pincode : '')) + '</div>');
        if (feature.infrastructure_type) rows.push('<div><span class="text-zinc-400">Type:</span> ' + escapeHtml(feature.infrastructure_type) + '</div>');
        if (feature.corridor) rows.push('<div><span class="text-zinc-400">Corridor:</span> ' + escapeHtml(feature.corridor) + '</div>');
        listEl.innerHTML = rows.join('') || '<div class="text-zinc-500">Verified geospatial node.</div>';
        return;
      }

      if (mainTab === 'transit') {
        var routes = detailsData.connecting_routes || [];
        var cstops = (detailsData.nearby && detailsData.nearby.connecting_stops) || [];
        var html = '';
        if (routes.length) {
          html += '<div class="text-[10px] font-bold uppercase tracking-wider text-zinc-400 mb-1">RTC Bus Routes</div>';
          html += routes.map(function (r) {
            return '<div class="p-1.5 rounded-xl border border-zinc-200 bg-slate-50 flex items-center justify-between gap-2">' +
              '<div class="min-w-0"><div class="font-semibold text-zinc-900 truncate">' + escapeHtml((r.agency_code || 'RTC') + ' · ' + (r.route_number || '')) + '</div>' +
              '<div class="text-[10px] text-zinc-600 truncate">' + escapeHtml(r.route_name || (r.origin + ' → ' + r.destination)) + '</div></div>' +
              '<span class="text-[9px] px-1.5 py-0.5 rounded-full bg-white border border-zinc-200 text-zinc-600 shrink-0">GTFS</span></div>';
          }).join('');
        }
        if (cstops.length) {
          html += '<div class="text-[10px] font-bold uppercase tracking-wider text-zinc-400 mt-1.5 mb-1">Nearby Stops (&lt;1.5 km)</div>';
          html += cstops.map(function (it, idx) {
            return '<div class="p-1.5 rounded-xl border border-zinc-200 bg-white flex items-center justify-between gap-2">' +
              '<div class="min-w-0"><div class="font-semibold text-zinc-900 truncate">' + escapeHtml(it.name) + '</div>' +
              '<div class="text-[10px] text-zinc-500">' + escapeHtml(it.distance_text) + '</div></div>' +
              '<button type="button" data-nearby-dir="' + idx + '" class="px-2 py-0.5 rounded-lg bg-zinc-900 text-white text-[10px] font-semibold shrink-0">Go</button></div>';
          }).join('');
        }
        listEl.innerHTML = html || '<div class="text-zinc-500 py-2 text-center">No connecting transit routes found nearby.</div>';
        Array.prototype.forEach.call(listEl.querySelectorAll('[data-nearby-dir]'), function (btn) {
          btn.onclick = function () {
            var it = cstops[parseInt(btn.getAttribute('data-nearby-dir'), 10)];
            if (it) {
              setDestination({ name: it.name, lat: it.lat, lon: it.lon, category: it.category });
              openDirectionsPanel();
              planRoute();
              closeFloatingCard();
            }
          };
        });
        return;
      }

      renderNearbySubTab(activeSubTab);
    }

    function renderNearbySubTab(tabKey) {
      activeSubTab = tabKey;
      Array.prototype.forEach.call(document.querySelectorAll('[data-sheet-tab]'), function (btn) {
        var act = btn.getAttribute('data-sheet-tab') === tabKey;
        btn.className = 'sheet-tab-btn px-2 py-0.5 rounded-full text-[10px] font-semibold shrink-0 ' +
          (act ? 'bg-zinc-900 text-white' : 'bg-zinc-100 text-zinc-700');
      });
      if (!listEl || !detailsData) return;
      var items = (detailsData.nearby && detailsData.nearby[tabKey]) || [];
      if (!items.length) {
        listEl.innerHTML = '<div class="text-zinc-500 py-2 text-center">No places found within 2.5 km in this category.</div>';
        return;
      }
      listEl.innerHTML = items.map(function (it, idx) {
        return '<div class="p-1.5 rounded-xl border border-zinc-200 bg-white flex items-center justify-between gap-2">' +
          '<div class="min-w-0"><div class="font-semibold text-zinc-900 truncate">' + escapeHtml(it.name) + '</div>' +
          '<div class="text-[10px] text-zinc-500">' + escapeHtml(it.distance_text) + ' · ' + escapeHtml((it.category || '').replace(/_/g, ' ')) + '</div></div>' +
          '<button type="button" data-nearby-dir="' + idx + '" class="px-2 py-0.5 rounded-lg bg-zinc-900 text-white text-[10px] font-semibold shrink-0">Go</button></div>';
      }).join('');
      Array.prototype.forEach.call(listEl.querySelectorAll('[data-nearby-dir]'), function (btn) {
        btn.onclick = function () {
          var it = items[parseInt(btn.getAttribute('data-nearby-dir'), 10)];
          if (it) {
            setDestination({ name: it.name, lat: it.lat, lon: it.lon, category: it.category });
            openDirectionsPanel();
            planRoute();
            closeFloatingCard();
          }
        };
      });
    }

    Array.prototype.forEach.call(document.querySelectorAll('[data-fp-tab]'), function (btn) {
      btn.onclick = function () { renderMainTab(btn.getAttribute('data-fp-tab')); };
    });
    Array.prototype.forEach.call(document.querySelectorAll('[data-sheet-tab]'), function (btn) {
      btn.onclick = function () { renderNearbySubTab(btn.getAttribute('data-sheet-tab')); };
    });

    try {
      var qs = 'lat=' + encodeURIComponent(feature.lat) + '&lon=' + encodeURIComponent(feature.lon) + '&name=' + encodeURIComponent(feature.name || '');
      if (feature.place_id || feature.id) qs += '&place_id=' + encodeURIComponent(feature.place_id || feature.id);
      var res = await fetch(API_BASE + '/stop-details?' + qs);
      if (res.ok) {
        detailsData = await res.json();
        var st = detailsData.stop || {};
        if (st.address && addrEl) addrEl.textContent = st.address;
        if (detailsData.data_source) document.getElementById('sheetSource').textContent = detailsData.data_source;
        if (st.photo_url && photoWrap) {
          document.getElementById('fpPhotoImg').src = st.photo_url;
          document.getElementById('fpPhotoAttr').textContent = st.photo_attribution ? ('📷 ' + st.photo_attribution) : 'Wikimedia Commons';
          photoWrap.hidden = false;
        }
        if (osmTagsEl && (st.opening_hours || st.phone || st.website)) {
          var tagsHtml = [];
          if (st.opening_hours) tagsHtml.push('<div>🕒 ' + escapeHtml(st.opening_hours) + '</div>');
          if (st.phone) tagsHtml.push('<div>📞 ' + escapeHtml(st.phone) + '</div>');
          if (st.website) tagsHtml.push('<div>🌐 <a href="' + escapeHtml(st.website) + '" target="_blank" rel="noopener" class="underline">' + escapeHtml(st.website) + '</a></div>');
          osmTagsEl.innerHTML = tagsHtml.join('');
          osmTagsEl.hidden = false;
        }
        if (noticeEl && !isInfra && detailsData.realtime_note) {
          noticeEl.textContent = 'ℹ️ ' + detailsData.realtime_note;
          noticeEl.hidden = false;
        }
        positionFloatingCard(state.floatingCardLatLng);
        renderMainTab(activeMainTab);
      } else if (listEl) {
        listEl.innerHTML = '<div class="text-zinc-500 py-2 text-center">Could not load nearby place details.</div>';
      }
    } catch (e) {
      if (listEl) listEl.innerHTML = '<div class="text-zinc-500 py-2 text-center">Offline or stop details unavailable.</div>';
    }
  }

  function openBottomSheet(feature) {
    return openFloatingCard(feature);
  }

  function openFeatureModal(title, html) {
    var m = document.getElementById('featureModal');
    document.getElementById('featureModalTitle').textContent = title;
    document.getElementById('featureModalBody').innerHTML = html;
    m.hidden = false;
  }

  function closeFeatureModal() {
    if (state.activeVoiceRec) {
      try { state.activeVoiceRec.abort(); } catch (e) {}
      state.activeVoiceRec = null;
    }
    document.getElementById('featureModal').hidden = true;
  }

  function bindSpeakControls(text, lang) {
    var playBtn = document.getElementById('aiSpeakPlay');
    var stopBtn = document.getElementById('aiSpeakStop');
    if (playBtn) playBtn.onclick = function () { speakText(text, lang); };
    if (stopBtn) stopBtn.onclick = stopSpeech;
  }

  function openAskVaaniMargModal() {
    var html =
      '<p class="text-zinc-600">Ask in English, Telugu, Hindi, Marathi, Tamil, Kannada, Malayalam, Bengali, Gujarati, Punjabi or Odia (e.g. <em>"Kakinada to Palasa"</em> or <em>"मुंबई से पुणे जाना"</em>).</p>' +
      '<div class="flex gap-2">' +
      '<input id="aiAskInput" type="text" placeholder="How do I reach Palasa from Kakinada?" class="flex-1 px-3 py-2 rounded-xl border border-zinc-200 text-xs focus:outline-none focus:border-zinc-900" />' +
      '<button id="aiAskMic" type="button" class="w-9 h-9 rounded-xl border border-zinc-200 hover:bg-zinc-50 flex items-center justify-center shrink-0" title="Voice input">🎤</button>' +
      '<button id="aiAskSubmit" type="button" class="px-3.5 py-2 rounded-xl bg-zinc-900 text-white text-xs font-semibold">Ask</button>' +
      '</div>' +
      '<div class="flex flex-wrap gap-1.5">' +
      '<button type="button" class="ai-sample px-2.5 py-1 rounded-full border border-zinc-200 hover:bg-zinc-50 text-[11px]">Kakinada to Palasa</button>' +
      '<button type="button" class="ai-sample px-2.5 py-1 rounded-full border border-zinc-200 hover:bg-zinc-50 text-[11px]">Samalkot to Aditya College</button>' +
      '</div>' +
      '<div id="aiAskResult" class="bg-slate-50 border border-zinc-200 rounded-xl p-3 text-xs hidden"></div>';
    openFeatureModal('✨ ' + t('askVaaniMarg'), html);
    var inp = document.getElementById('aiAskInput');
    var submitBtn = document.getElementById('aiAskSubmit');
    var micBtn = document.getElementById('aiAskMic');
    var resBox = document.getElementById('aiAskResult');

    async function runAsk() {
      var q = inp.value.trim();
      if (!q) {
        resBox.classList.remove('hidden');
        resBox.innerHTML = '<span class="text-zinc-600">Please enter or speak a navigation request.</span>';
        inp.focus();
        return;
      }
      resBox.classList.remove('hidden');
      resBox.innerHTML = '⏳ Thinking…';
      if (submitBtn) submitBtn.disabled = true;
      try {
        var r = await fetch(VOICE_API_URL, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            text: q,
            language: normalizeLangCode(state.lang),
            session_id: state.voiceSessionId
          })
        });
        var d = null;
        try { d = await r.json(); } catch (jsonErr) { d = null; }
        if (!r.ok || !d) {
          var errMsg = (d && d.detail) ? String(d.detail) : ('Voice assistant error (' + r.status + ')');
          throw new Error(errMsg);
        }

        var respLang = d.language || state.lang;
        var spokenText = d.tts_text || d.tts_text_en || d.message || '';
        var speechBtns =
          '<div class="flex flex-wrap items-center gap-1.5 mt-2">' +
          '<button id="aiSpeakPlay" type="button" class="px-2.5 py-1 rounded-lg border border-zinc-200 bg-white hover:bg-zinc-100 text-[11px] font-semibold">▶ Play</button>' +
          '<button id="aiSpeakStop" type="button" class="px-2.5 py-1 rounded-lg border border-zinc-200 bg-white hover:bg-zinc-100 text-[11px] font-semibold">⏹ Stop</button>' +
          '</div>';

        if (!d.ok || d.needs_clarification) {
          resBox.innerHTML =
            '<div class="font-semibold text-amber-800 mb-1">' + (d.needs_clarification ? 'Clarification needed' : 'Unable to complete request') + '</div>' +
            '<p class="text-zinc-700">' + escapeHtml(spokenText || 'Could not resolve your request.') + '</p>' +
            speechBtns;
          bindSpeakControls(spokenText, respLang);
          speakText(spokenText, respLang);
          return;
        }

        if (d.action === 'navigate_to_destination') {
          var dData = d.data || {};
          var destObj = dData.destination || null;
          var originObj = dData.origin || null;
          var routeObj = (dData.route && typeof dData.route === 'object') ? dData.route : {};
          var legs = Array.isArray(dData.legs) && dData.legs.length ? dData.legs : (Array.isArray(routeObj.legs) ? routeObj.legs : []);
          var geom = dData.geometry || routeObj.geometry || null;
          var hasLegCoords = legs.some(function (l) {
            return (Array.isArray(l.geometry) && l.geometry.length > 1) ||
              (l.geometry && Array.isArray(l.geometry.coordinates) && l.geometry.coordinates.length > 1);
          });
          var hasGeomCoords = Boolean(geom && Array.isArray(geom.coordinates) && geom.coordinates.length > 0);
          var hasValidRoute = Boolean(destObj && destObj.name && (hasLegCoords || hasGeomCoords));

          if (!hasValidRoute) {
            resBox.innerHTML =
              '<div class="font-semibold text-red-700 mb-1">No valid route returned</div>' +
              '<p class="text-zinc-700">' + escapeHtml(spokenText || 'The assistant could not produce a valid map route.') + '</p>' +
              speechBtns;
            bindSpeakControls(spokenText, respLang);
            speakText(spokenText, respLang);
            return;
          }

          var distKm = dData.distance_km != null ? dData.distance_km : routeObj.distance_km;
          var durMins = dData.duration_mins != null ? dData.duration_mins : routeObj.duration_mins;
          var fareInr = routeObj.total_fare_inr;
          var mappedData = {
            origin: originObj,
            destination: destObj,
            legs: legs,
            geometry: geom,
            geometry_source: routeObj.geometry_source || null,
            distance_km: distKm,
            total_duration_mins: durMins,
            duration_mins: durMins,
            total_fare_inr: fareInr,
            fare_breakdown: routeObj.fare_breakdown || null,
            boarding_point: routeObj.boarding_point || null,
            transfer_hub: routeObj.transfer_hub || null,
            dropping_point: routeObj.dropping_point || null,
            intermediate_stops: routeObj.intermediate_stops || [],
            alternatives: Array.isArray(routeObj.alternatives) ? routeObj.alternatives : [],
            spoken_instruction_en: routeObj.spoken_instruction_en || d.tts_text_en || spokenText,
            spoken_instruction_te: routeObj.spoken_instruction_te || (respLang === 'te' ? spokenText : ''),
            is_single_point: Boolean(dData.is_single_point || routeObj.is_single_point)
          };

          state.origin = originObj;
          state.destination = destObj;
          if (els.originInput) els.originInput.value = originObj && originObj.name ? originObj.name : '';
          if (els.destInput) els.destInput.value = destObj.name || '';
          openDirectionsPanel();
          applyRouteResult(mappedData, false);

          var origLabel = originObj && originObj.name ? originObj.name : 'Current location';
          var routeHeader = originObj && originObj.name ? (origLabel + ' → ' + destObj.name) : destObj.name;
          var metaParts = [];
          if (fareInr != null && fareInr > 0) metaParts.push('₹' + fareInr);
          if (distKm != null) metaParts.push(formatDist(distKm));
          if (durMins != null) metaParts.push(durMins + ' ' + t('minShort'));

          resBox.innerHTML =
            '<div class="font-bold text-zinc-900">' + escapeHtml(routeHeader) + '</div>' +
            (metaParts.length ? '<div class="text-[11px] font-semibold text-zinc-700 mt-0.5">' + escapeHtml(metaParts.join(' · ')) + '</div>' : '') +
            '<p class="text-zinc-700 mt-1.5">' + escapeHtml(spokenText) + '</p>' +
            '<div class="flex flex-wrap items-center gap-1.5 mt-2">' +
            '<button id="aiShowOnMap" type="button" class="px-3 py-1 rounded-lg bg-zinc-900 text-white text-[11px] font-semibold">Show on Map</button>' +
            '<button id="aiSpeakPlay" type="button" class="px-2.5 py-1 rounded-lg border border-zinc-200 bg-white hover:bg-zinc-100 text-[11px] font-semibold">▶ Play</button>' +
            '<button id="aiSpeakStop" type="button" class="px-2.5 py-1 rounded-lg border border-zinc-200 bg-white hover:bg-zinc-100 text-[11px] font-semibold">⏹ Stop</button>' +
            '</div>';
          var showBtn = document.getElementById('aiShowOnMap');
          if (showBtn) showBtn.onclick = function () { closeFeatureModal(); };
          bindSpeakControls(spokenText, respLang);
          speakText(spokenText, respLang);
          return;
        }

        if (d.action === 'stop_navigation') {
          clearNavigation();
        } else if (d.action === 'change_response_language' && d.language) {
          var nextLang = normalizeLangCode(d.language);
          state.lang = nextLang;
          saveStorage(STORAGE_KEYS.lang, nextLang);
          applyI18n();
        }

        var extraHtml = '';
        if (d.action === 'search_nearby_place' && d.data && Array.isArray(d.data.places) && d.data.places.length) {
          extraHtml = '<ul class="mt-1.5 space-y-1 text-[11px] text-zinc-700">' +
            d.data.places.slice(0, 5).map(function (p) {
              return '<li>• ' + escapeHtml(p.name || 'Place') + '</li>';
            }).join('') +
            '</ul>';
        }
        resBox.innerHTML =
          '<p class="text-zinc-800 font-medium">' + escapeHtml(spokenText || 'Done.') + '</p>' +
          extraHtml +
          speechBtns;
        bindSpeakControls(spokenText, respLang);
        speakText(spokenText, respLang);
      } catch (e) {
        var msg = (e && e.name === 'TypeError')
          ? 'Voice assistant backend is unavailable (http://127.0.0.1:8001). Please ensure the voice service is running.'
          : (e && e.message ? e.message : 'Request failed');
        resBox.innerHTML = '<span class="text-red-700">' + escapeHtml(msg) + '</span>';
      } finally {
        if (submitBtn) submitBtn.disabled = false;
      }
    }

    if (micBtn) {
      micBtn.onclick = function () {
        startVoiceRecognition({
          btn: micBtn,
          inputEl: inp,
          locale: getSpeechLocale(state.lang),
          onInterim: function (text) {
            inp.value = text;
            resBox.classList.remove('hidden');
          },
          onFinal: function (text) {
            inp.value = text;
            runAsk();
          },
          onError: function (errText, errCode) {
            resBox.classList.remove('hidden');
            resBox.innerHTML = '<span class="text-red-700">' + escapeHtml(errText) + '</span>';
            showToast(errText);
          }
        });
      };
    }

    document.getElementById('aiAskSubmit').onclick = runAsk;
    inp.addEventListener('keydown', function (ev) { if (ev.key === 'Enter') runAsk(); });
    Array.prototype.forEach.call(document.querySelectorAll('.ai-sample'), function (b) {
      b.onclick = function () { inp.value = b.textContent; runAsk(); };
    });
  }

  function openCrowdsourceModal(customLatLng, modeType) {
    var c = customLatLng || (map ? map.getCenter() : { lat: CORRIDOR_CENTER[0], lng: CORRIDOR_CENTER[1] });
    var lat = c.lat, lon = c.lng != null ? c.lng : c.lon;
    var isBiz = modeType === 'business';
    var html =
      '<div class="space-y-2.5">' +
      '<div class="text-[11px] text-zinc-500">Pin: ' + lat.toFixed(5) + ', ' + lon.toFixed(5) + '</div>' +
      '<input id="csName" type="text" placeholder="' + (isBiz ? 'Business / Auto Stand name' : 'Place / Landmark name') + '" class="w-full px-3 py-2 rounded-xl border border-zinc-200 text-xs" />' +
      '<select id="csType" class="w-full px-3 py-2 rounded-xl border border-zinc-200 text-xs bg-white">' +
      '<option value="auto_stand">🛺 Shared Auto Stand</option><option value="bus_stop">🚌 Bus Stop</option><option value="shop">🏪 Shop / Business</option><option value="place">📍 Landmark</option>' +
      '</select>' +
      '<div class="grid grid-cols-2 gap-2">' +
      '<input id="csFare" type="number" value="15" placeholder="Fare ₹" class="px-3 py-2 rounded-xl border border-zinc-200 text-xs" />' +
      '<input id="csCutoff" type="text" value="19:30" placeholder="Cutoff (19:30)" class="px-3 py-2 rounded-xl border border-zinc-200 text-xs" />' +
      '</div>' +
      '<button id="csSubmitBtn" type="button" class="w-full py-2.5 rounded-xl bg-zinc-900 text-white text-xs font-semibold">Submit Contribution</button>' +
      '<div id="csMsg" class="text-[11px] text-zinc-600"></div></div>';
    openFeatureModal(isBiz ? '🏪 ' + t('addBusiness') : '➕ ' + t('addMissingPlace'), html);
    document.getElementById('csSubmitBtn').onclick = async function () {
      var name = document.getElementById('csName').value.trim();
      if (!name) return;
      try {
        var r = await fetch(API_BASE + '/crowdsource', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            name: name, lat: lat, lon: lon,
            type: document.getElementById('csType').value,
            fare_inr: Number(document.getElementById('csFare').value || 15),
            cutoff_time: document.getElementById('csCutoff').value || '19:30'
          })
        });
        if (!r.ok) throw new Error('Failed');
        var contribs = state.contributions || [];
        contribs.unshift({ name: name, lat: lat, lon: lon, type: document.getElementById('csType').value, at: new Date().toISOString() });
        state.contributions = contribs;
        saveStorage(STORAGE_KEYS.contributions, contribs);
        closeFeatureModal();
        showToast('Submitted for review!');
        fetchMapFeatures();
      } catch (e) {
        document.getElementById('csMsg').textContent = 'Could not submit right now.';
      }
    };
  }

  function handleDrawerMenu(action) {
    closeDrawer();
    if (action === 'saved') {
      var saved = (state.googleUser && state.googleUser.saved_routes) || [];
      var html = saved.length
        ? saved.map(function (r, idx) {
            return '<button type="button" data-sidx="' + idx + '" class="saved-load w-full text-left p-2.5 rounded-xl border border-zinc-200 hover:bg-zinc-50">' +
              '<div class="font-semibold text-zinc-900">' + escapeHtml(r.route_name || (r.from + ' → ' + r.to)) + '</div>' +
              '<div class="text-[11px] text-zinc-500">₹' + (r.fare_inr || 0) + ' · ' + (r.duration_mins || 0) + ' min</div></button>';
          }).join('')
        : '<p class="text-zinc-500">No saved routes yet. Sign in with Google and save any route.</p>';
      openFeatureModal('🔖 ' + t('saved'), html);
      Array.prototype.forEach.call(document.querySelectorAll('.saved-load'), function (b) {
        b.onclick = function () {
          var item = saved[parseInt(b.getAttribute('data-sidx'), 10)];
          closeFeatureModal();
          if (item.from && els.originInput) { els.originInput.value = item.from; state.origin = null; }
          if (item.to && els.destInput) { els.destInput.value = item.to; state.destination = null; }
          planRoute();
        };
      });
    } else if (action === 'recents' || action === 'maps_history') {
      var recs = state.recentSearches || [];
      var h = recs.length
        ? recs.map(function (r, i) {
            return '<button type="button" data-ridx="' + i + '" class="rec-load w-full text-left p-2.5 rounded-xl border border-zinc-200 hover:bg-zinc-50">' +
              '<div class="font-semibold">' + escapeHtml(r.name) + '</div>' +
              '<div class="text-[11px] text-zinc-500">' + escapeHtml(r.district || '') + '</div></button>';
          }).join('') + '<button id="clrHistBtn" type="button" class="w-full py-2 rounded-xl border border-red-200 text-red-700 font-semibold mt-2">Clear History</button>'
        : '<p class="text-zinc-500">No search history yet.</p>';
      openFeatureModal('🕒 ' + (action === 'maps_history' ? t('mapsHistory') : t('recents')), h);
      Array.prototype.forEach.call(document.querySelectorAll('.rec-load'), function (b) {
        b.onclick = function () {
          var p = recs[parseInt(b.getAttribute('data-ridx'), 10)];
          closeFeatureModal();
          if (map) map.flyTo([p.lat, p.lon], 17);
          openBottomSheet(p);
        };
      });
      var cb = document.getElementById('clrHistBtn');
      if (cb) cb.onclick = function () { state.recentSearches = []; saveStorage(STORAGE_KEYS.recents, []); closeFeatureModal(); showToast('History cleared'); };
    } else if (action === 'contributions') {
      var cs = state.contributions || [];
      openFeatureModal('📝 ' + t('yourContributions'), cs.length
        ? cs.map(function (c) { return '<div class="p-2.5 rounded-xl border border-zinc-200"><div class="font-semibold">' + escapeHtml(c.name) + '</div><div class="text-[11px] text-zinc-500">' + c.lat.toFixed(4) + ', ' + c.lon.toFixed(4) + '</div></div>'; }).join('')
        : '<p class="text-zinc-500">No contributions yet. Use "+ Add a missing place" to contribute!</p>');
    } else if (action === 'location_sharing') {
      openFeatureModal('📍 ' + t('locationSharing'), '<div class="text-zinc-500">Capturing high-accuracy GPS…</div>');
      navigator.geolocation.getCurrentPosition(function (pos) {
        var url = location.origin + location.pathname + '?lat=' + pos.coords.latitude.toFixed(6) + '&lon=' + pos.coords.longitude.toFixed(6) + '&share=live';
        document.getElementById('featureModalBody').innerHTML =
          '<input id="shareLocUrl" readonly value="' + escapeHtml(url) + '" class="w-full px-3 py-2 rounded-xl border border-zinc-200 text-xs bg-slate-50" />' +
          '<div class="flex gap-2">' +
          '<button id="copyLocBtn" type="button" class="flex-1 py-2 rounded-xl bg-zinc-900 text-white font-semibold">Copy Link</button>' +
          '<a href="https://wa.me/?text=' + encodeURIComponent('My live VaaniMarg location: ' + url) + '" target="_blank" rel="noopener" class="flex-1 py-2 rounded-xl border border-zinc-200 text-center font-semibold">WhatsApp</a></div>';
        document.getElementById('copyLocBtn').onclick = function () { navigator.clipboard.writeText(url); showToast('Link copied!'); };
      }, function () {
        document.getElementById('featureModalBody').innerHTML = '<p class="text-red-700">' + escapeHtml(t('gpsDenied')) + '</p>';
      }, { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 });
    } else if (action === 'timeline') {
      var tl = state.timeline || [];
      var totKm = tl.reduce(function (s, x) { return s + (x.distance_km || 0); }, 0);
      var totFare = tl.reduce(function (s, x) { return s + (x.fare_inr || 0); }, 0);
      openFeatureModal('📈 ' + t('yourTimeline'),
        '<div class="grid grid-cols-2 gap-2"><div class="p-2.5 rounded-xl bg-slate-50 border border-zinc-200"><div class="text-[11px] text-zinc-500">Total Distance</div><div class="font-bold text-sm">' + formatDist(totKm) + '</div></div>' +
        '<div class="p-2.5 rounded-xl bg-slate-50 border border-zinc-200"><div class="text-[11px] text-zinc-500">Total Fare</div><div class="font-bold text-sm">₹' + totFare + '</div></div></div>' +
        (tl.length ? tl.map(function (x) { return '<div class="p-2 border-b border-zinc-100"><div class="font-semibold">' + escapeHtml(x.name) + '</div><div class="text-[11px] text-zinc-500">' + formatDist(x.distance_km || 0) + ' · ₹' + (x.fare_inr || 0) + '</div></div>'; }).join('') : '<p class="text-zinc-500">No trips recorded yet.</p>'));
    } else if (action === 'your_data') {
      openFeatureModal('🛡️ ' + t('yourData'),
        '<p class="text-zinc-600">Your recents, timeline, and contributions are stored locally in your browser.</p>' +
        '<div class="flex gap-2"><button id="expJsonBtn" type="button" class="flex-1 py-2 rounded-xl bg-zinc-900 text-white font-semibold">Export JSON</button>' +
        '<button id="clrAllDataBtn" type="button" class="flex-1 py-2 rounded-xl border border-red-200 text-red-700 font-semibold">Clear All</button></div>');
      document.getElementById('expJsonBtn').onclick = function () {
        var blob = new Blob([JSON.stringify({ recents: state.recentSearches, timeline: state.timeline, contributions: state.contributions }, null, 2)], { type: 'application/json' });
        var a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'vaanimarg-data.json'; a.click();
      };
      document.getElementById('clrAllDataBtn').onclick = function () {
        state.recentSearches = []; state.timeline = []; state.contributions = [];
        saveStorage(STORAGE_KEYS.recents, []); saveStorage(STORAGE_KEYS.timeline, []); saveStorage(STORAGE_KEYS.contributions, []);
        closeFeatureModal(); showToast('Local data cleared');
      };
    } else if (action === 'personalization') {
      openFeatureModal('✨ ' + t('personalization'),
        '<label class="block font-semibold">Default Language</label><select id="prefLang" class="w-full px-3 py-2 rounded-xl border border-zinc-200 bg-white"><option value="en">English</option><option value="te">తెలుగు</option></select>' +
        '<label class="block font-semibold">Preferred Travel Mode</label><select id="prefMode" class="w-full px-3 py-2 rounded-xl border border-zinc-200 bg-white"><option value="transit">Bus + Shared Auto</option><option value="driving">Driving</option><option value="walking">Walking</option></select>' +
        '<label class="block font-semibold">Voice Speed</label><select id="prefTts" class="w-full px-3 py-2 rounded-xl border border-zinc-200 bg-white"><option value="0.75">0.75x (Slow)</option><option value="0.9">0.9x (Normal)</option><option value="1.1">1.1x (Fast)</option></select>' +
        '<button id="savePrefBtn" type="button" class="w-full py-2.5 rounded-xl bg-zinc-900 text-white font-semibold">Save Preferences</button>');
      document.getElementById('prefLang').value = state.lang;
      document.getElementById('prefMode').value = state.prefs.defaultMode;
      document.getElementById('prefTts').value = String(state.prefs.ttsRate);
      document.getElementById('savePrefBtn').onclick = function () {
        state.lang = document.getElementById('prefLang').value;
        state.prefs.defaultMode = document.getElementById('prefMode').value;
        state.prefs.ttsRate = Number(document.getElementById('prefTts').value);
        state.travelMode = state.prefs.defaultMode;
        saveStorage(STORAGE_KEYS.lang, state.lang);
        saveStorage(STORAGE_KEYS.prefs, state.prefs);
        applyI18n();
        closeFeatureModal();
        showToast('Preferences saved');
      };
    } else if (action === 'share_embed') {
      var c = map ? map.getCenter() : { lat: CORRIDOR_CENTER[0], lng: CORRIDOR_CENTER[1] };
      var z = map ? map.getZoom() : 12;
      var sUrl = location.origin + location.pathname + '?lat=' + c.lat.toFixed(5) + '&lon=' + c.lng.toFixed(5) + '&z=' + z;
      var iframe = '<iframe src="' + sUrl + '" width="600" height="450" style="border:0;" loading="lazy"></iframe>';
      openFeatureModal('🔗 ' + t('shareEmbed'),
        '<label class="font-semibold">Share Link</label><input readonly value="' + escapeHtml(sUrl) + '" class="w-full px-3 py-2 rounded-xl border border-zinc-200 bg-slate-50" />' +
        '<label class="font-semibold">Embed HTML</label><textarea readonly rows="3" class="w-full px-3 py-2 rounded-xl border border-zinc-200 bg-slate-50">' + escapeHtml(iframe) + '</textarea>' +
        '<button id="copyShareBtn" type="button" class="w-full py-2 rounded-xl bg-zinc-900 text-white font-semibold">Copy Link</button>');
      document.getElementById('copyShareBtn').onclick = function () { navigator.clipboard.writeText(sUrl); showToast('Link copied!'); };
    } else if (action === 'print') {
      window.print();
    } else if (action === 'add_place') {
      openCrowdsourceModal(null, 'place');
    } else if (action === 'add_business') {
      openCrowdsourceModal(null, 'business');
    } else if (action === 'edit_map') {
      state.editMapMode = true;
      showToast('Click anywhere on the map to submit a coordinate correction.');
    } else if (action === 'tips' || action === 'help' || action === 'consumer_info') {
      openFeatureModal('💡 VaaniMarg Guide',
        '<div class="space-y-2">' +
        '<div class="p-2.5 rounded-xl bg-slate-50 border border-zinc-200"><div class="font-bold">🎤 Telugu &amp; English Voice</div><p class="text-zinc-600 mt-0.5">Tap the mic and say e.g. "Samalkot station nundi Aditya college ki ela vellali?"</p></div>' +
        '<div class="p-2.5 rounded-xl bg-slate-50 border border-zinc-200"><div class="font-bold">🛰️ Satellite &amp; Offline Tiles</div><p class="text-zinc-600 mt-0.5">Open Layers → Satellite for house-level roofs (zoom 20). Local tiles (z11–14) cache automatically offline.</p></div>' +
        '<div class="p-2.5 rounded-xl bg-slate-50 border border-zinc-200"><div class="font-bold">ℹ️ Data Sources</div><p class="text-zinc-600 mt-0.5">OpenStreetMap (867,798 India places), APSRTC Corridor GTFS, OSRM, Open-Meteo AQI &amp; Weather.</p></div></div>');
    } else if (action === 'language') {
      state.lang = state.lang === 'en' ? 'te' : 'en';
      saveStorage(STORAGE_KEYS.lang, state.lang);
      applyI18n();
    } else if (action === 'search_settings') {
      var localApi = 'http://localhost:8000/api';
      var prodApi = 'https://16.178.142.31.sslip.io/api';
      var savedApi = localStorage.getItem('vaanimarg_api_base') || '';
      openFeatureModal('⚙️ ' + t('searchSettings'),
        '<label class="block font-semibold">Search Scope</label><select id="setScope" class="w-full px-3 py-2 rounded-xl border border-zinc-200 bg-white"><option value="india">All-India Search (867k+ places)</option><option value="corridor">Local Corridor Priority</option></select>' +
        '<label class="block font-semibold">Distance Units</label><select id="setUnits" class="w-full px-3 py-2 rounded-xl border border-zinc-200 bg-white"><option value="km">Kilometers (km)</option><option value="miles">Miles (mi)</option></select>' +
        '<label class="block font-semibold">Backend API Server</label><select id="setBackendPreset" class="w-full px-3 py-2 rounded-xl border border-zinc-200 bg-white">' +
        '<option value="auto">Auto (' + escapeHtml(location.hostname === 'localhost' || location.hostname === '127.0.0.1' ? localApi : prodApi) + ')</option>' +
        '<option value="' + localApi + '">Local FastAPI (' + localApi + ')</option>' +
        '<option value="' + prodApi + '">Production AWS (' + prodApi + ')</option>' +
        '<option value="custom">Custom URL…</option></select>' +
        '<input id="setBackendCustom" type="url" placeholder="https://example.com/api" value="' + escapeHtml(savedApi) + '" class="w-full px-3 py-2 rounded-xl border border-zinc-200 bg-white text-xs" hidden />' +
        '<button id="saveSearchSet" type="button" class="w-full py-2.5 rounded-xl bg-zinc-900 text-white font-semibold">Save</button>');
      document.getElementById('setScope').value = state.prefs.scope;
      document.getElementById('setUnits').value = state.prefs.units;
      var presetEl = document.getElementById('setBackendPreset');
      var customEl = document.getElementById('setBackendCustom');
      if (!savedApi) presetEl.value = 'auto';
      else if (savedApi === localApi || savedApi === prodApi) presetEl.value = savedApi;
      else { presetEl.value = 'custom'; customEl.hidden = false; }
      presetEl.onchange = function () { customEl.hidden = presetEl.value !== 'custom'; };
      document.getElementById('saveSearchSet').onclick = function () {
        state.prefs.scope = document.getElementById('setScope').value;
        state.prefs.units = document.getElementById('setUnits').value;
        saveStorage(STORAGE_KEYS.prefs, state.prefs);
        var chosen = presetEl.value;
        if (chosen === 'auto') {
          localStorage.removeItem('vaanimarg_api_base');
          var h = location.hostname;
          API_BASE = (h === 'localhost' || h === '127.0.0.1' || h === '0.0.0.0') ? localApi : prodApi;
        } else {
          var nextUrl = (chosen === 'custom' ? customEl.value.trim() : chosen).replace(/\/+$/, '');
          if (/^https?:\/\//i.test(nextUrl)) {
            localStorage.setItem('vaanimarg_api_base', nextUrl);
            API_BASE = nextUrl;
          }
        }
        closeFeatureModal();
        showToast('Settings saved · API: ' + API_BASE);
      };
    }
  }

  function openDrawer() {
    document.getElementById('leftDrawer').classList.add('open');
    document.getElementById('drawerBackdrop').hidden = false;
  }

  function closeDrawer() {
    document.getElementById('leftDrawer').classList.remove('open');
    document.getElementById('drawerBackdrop').hidden = true;
  }

  // =====================================================================
  // Ambulance Green-Wave Simulation (Pan-India Dynamic Corridor)
  // =====================================================================

  var GW_PRESETS = {
    samalkot: {
      label: 'Samalkot → GGH Kakinada',
      start: [17.0535, 82.1695],
      end: [16.9794, 82.2389],
      hospitalName: 'GGH Kakinada'
    },
    hyderabad: {
      label: 'Hyderabad → Gandhi Hospital',
      start: [17.4065, 78.4772],
      end: [17.4243, 78.5042],
      hospitalName: 'Gandhi Hospital'
    },
    vizag: {
      label: 'Visakhapatnam → KGH',
      start: [17.7231, 83.3013],
      end: [17.7061, 83.3046],
      hospitalName: 'King George Hospital (KGH)'
    },
    bengaluru: {
      label: 'Bengaluru → Victoria Hospital',
      start: [12.9766, 77.5993],
      end: [12.9634, 77.5740],
      hospitalName: 'Victoria Hospital'
    },
    delhi: {
      label: 'Delhi → AIIMS',
      start: [28.6139, 77.2090],
      end: [28.5672, 77.2100],
      hospitalName: 'AIIMS Delhi'
    }
  };

  function pointToSegmentDistM(pt, a, b) {
    var latScale = 111320.0;
    var lonScale = 111320.0 * Math.cos(((a[0] + b[0]) * 0.5) * Math.PI / 180.0);
    var px = (pt[1] - a[1]) * lonScale, py = (pt[0] - a[0]) * latScale;
    var ax = 0, ay = 0;
    var bx = (b[1] - a[1]) * lonScale, by = (b[0] - a[0]) * latScale;
    var dx = bx - ax, dy = by - ay;
    var len2 = dx * dx + dy * dy;
    var t = len2 > 0 ? Math.max(0, Math.min(1, (px * dx + py * dy) / len2)) : 0;
    var cx = ax + t * dx, cy = ay + t * dy;
    return Math.hypot(px - cx, py - cy);
  }

  function matchSignalsToRoute(coords, rawSignals) {
    if (!coords || coords.length < 2 || !rawSignals || !rawSignals.length) return [];
    var cumM = [0];
    for (var i = 1; i < coords.length; i++) {
      cumM.push(cumM[i - 1] + haversineKm(coords[i - 1], coords[i]) * 1000.0);
    }
    var matched = [];
    rawSignals.forEach(function (raw) {
      var lat = raw.lat != null ? raw.lat : raw.latitude;
      var lon = raw.lon != null ? raw.lon : raw.longitude;
      if (lat == null || lon == null) return;
      var bestDistM = Infinity;
      var bestSegIdx = 0;
      for (var i = 1; i < coords.length; i++) {
        var dM = pointToSegmentDistM([lat, lon], coords[i - 1], coords[i]);
        if (dM < bestDistM) {
          bestDistM = dM;
          bestSegIdx = i - 1;
        }
      }
      if (bestDistM <= 120) {
        var sid = raw.signal_id || raw.id || ('OSM_SIG_' + lat.toFixed(5) + '_' + lon.toFixed(5));
        matched.push({
          signal_id: sid,
          id: sid,
          name: raw.name || 'Traffic Signal Junction',
          lat: lat,
          lon: lon,
          alongM: cumM[bestSegIdx],
          distToRouteM: Math.round(bestDistM),
          preempt_radius_m: raw.preempt_radius_m || 400,
          status_type: raw.status_type || 'static_osm_location'
        });
      }
    });
    matched.sort(function (a, b) { return a.alongM - b.alongM; });
    return matched;
  }

  async function findNearestHospitalInView() {
    if (!map) return;
    var hud = document.getElementById('hudMessage');
    if (hud) hud.textContent = 'Searching nearest hospital in current view…';
    var b = map.getBounds();
    var c = map.getCenter();
    var url = API_BASE + '/pois?min_lat=' + b.getSouth().toFixed(5) + '&max_lat=' + b.getNorth().toFixed(5) +
      '&min_lon=' + b.getWest().toFixed(5) + '&max_lon=' + b.getEast().toFixed(5) +
      '&zoom=' + Math.round(map.getZoom()) + '&category=hospitals&limit=30';
    try {
      var res = await fetch(url);
      var data = res.ok ? await res.json() : { pois: [] };
      var pois = (data.pois || []).filter(function (p) { return p.lat != null && p.lon != null; });
      if (!pois.length) {
        if (hud) hud.textContent = 'No hospital found in current view. Pan to a city or tap a preset.';
        showToast('No hospital found in view');
        return;
      }
      pois.sort(function (a, b2) {
        return haversineKm([c.lat, c.lng], [a.lat, a.lon]) - haversineKm([c.lat, c.lng], [b2.lat, b2.lon]);
      });
      var hosp = pois[0];
      var distKm = haversineKm([c.lat, c.lng], [hosp.lat, hosp.lon]);
      var startPt = distKm < 0.4 ? [hosp.lat - 0.018, hosp.lon - 0.018] : [c.lat, c.lng];
      state.greenWave.activePreset = {
        label: 'Current View → ' + (hosp.name || 'Nearest Hospital'),
        start: startPt,
        end: [hosp.lat, hosp.lon],
        hospitalName: hosp.name || 'Nearest Hospital'
      };
      var lbl = document.getElementById('gwCorridorLabel');
      if (lbl) lbl.textContent = 'Corridor: ' + state.greenWave.activePreset.label;
      startGreenWave(state.greenWave.activePreset);
    } catch (e) {
      if (hud) hud.textContent = 'Could not look up nearest hospital.';
    }
  }

  async function startGreenWave(presetOverride) {
    var gw = state.greenWave;
    if (gw.running) {
      gw.running = false;
      if (gw.line) map.removeLayer(gw.line);
      if (gw.marker) map.removeLayer(gw.marker);
    }
    var preset = (presetOverride && presetOverride.start && presetOverride.end)
      ? presetOverride
      : (gw.activePreset || GW_PRESETS.samalkot);
    gw.activePreset = preset;
    gw.running = true;
    gw.preemptedIds = {};

    var lbl = document.getElementById('gwCorridorLabel');
    if (lbl) lbl.textContent = 'Corridor: ' + preset.label;
    var hud = document.getElementById('hudMessage');
    var btn = document.getElementById('greenWaveBtn');
    var rst = document.getElementById('resetGreenWave');
    if (btn) btn.disabled = true;
    if (rst) rst.hidden = false;
    if (hud) hud.textContent = 'Snapping 108 corridor to OSRM road…';

    var coords = [];
    try {
      var osrmUrl = OSRM_ROUTE_BASE + preset.start[1] + ',' + preset.start[0] + ';' + preset.end[1] + ',' + preset.end[0] + '?overview=full&geometries=geojson';
      var r = await fetch(osrmUrl);
      var d = await r.json();
      coords = (d.routes && d.routes[0] && d.routes[0].geometry && d.routes[0].geometry.coordinates || [])
        .map(function (c) { return [c[1], c[0]]; });
    } catch (e) {}
    if (!coords.length) coords = [preset.start, preset.end];

    gw.coords = coords;
    if (gw.line) map.removeLayer(gw.line);
    if (gw.marker) map.removeLayer(gw.marker);
    gw.line = L.polyline(coords, { color: '#B91C1C', weight: 4, opacity: 0.85 }).addTo(map);
    gw.marker = L.marker(coords[0], { icon: pinIcon('🚑', '#B91C1C'), zIndexOffset: 1200 }).addTo(map);
    map.fitBounds(gw.line.getBounds(), { padding: [45, 45] });

    if (hud) hud.textContent = 'Loading real OSM traffic signals along route…';
    var minLat = Infinity, maxLat = -Infinity, minLon = Infinity, maxLon = -Infinity;
    coords.forEach(function (pt) {
      if (pt[0] < minLat) minLat = pt[0];
      if (pt[0] > maxLat) maxLat = pt[0];
      if (pt[1] < minLon) minLon = pt[1];
      if (pt[1] > maxLon) maxLon = pt[1];
    });
    var pad = 0.006;
    var routeRawSignals = [];
    try {
      var sigRes = await fetch(
        API_BASE + '/signals?min_lat=' + (minLat - pad).toFixed(5) +
        '&max_lat=' + (maxLat + pad).toFixed(5) +
        '&min_lon=' + (minLon - pad).toFixed(5) +
        '&max_lon=' + (maxLon + pad).toFixed(5)
      );
      if (sigRes.ok) {
        var sigJson = await sigRes.json();
        routeRawSignals = sigJson.signals || [];
        renderTrafficSignals(sigJson);
      }
    } catch (e) {}

    gw.signals = matchSignalsToRoute(coords, routeRawSignals);
    gw.totalRouteM = 0;
    for (var i = 1; i < coords.length; i++) {
      gw.totalRouteM += haversineKm(coords[i - 1], coords[i]) * 1000.0;
    }

    function computeStatesAndPreempt(curLatLng, ambulanceDistM) {
      var states = {};
      var activeStatus = '';
      gw.signals.forEach(function (s) {
        var distM = haversineKm(curLatLng, [s.lat, s.lon]) * 1000.0;
        var aheadM = s.alongM - ambulanceDistM;
        var radiusM = s.preempt_radius_m || 400;
        if (aheadM < -120) {
          states[s.signal_id] = 'reset';
        } else if (aheadM <= 250 && aheadM >= -120) {
          states[s.signal_id] = 'green';
          activeStatus = '🟢 GREEN PREEMPTED · ' + s.name;
        } else if (distM <= radiusM && aheadM > 0) {
          states[s.signal_id] = 'amber';
          activeStatus = '🟡 FLUSH (' + Math.round(distM) + 'm) · ' + s.name;
          if (!gw.preemptedIds[s.signal_id]) {
            gw.preemptedIds[s.signal_id] = true;
            fetch(API_BASE + '/ambulance/preempt', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                dispatch_token: DISPATCH_TOKEN,
                tta_seconds: DEMO_TTA_SECONDS,
                signal_id: s.signal_id
              })
            }).catch(function () {});
          }
        } else {
          states[s.signal_id] = 'red';
        }
      });
      return { states: states, activeStatus: activeStatus };
    }

    gw.startedAt = 0;
    gw.lastTick = 0;
    var initial = computeStatesAndPreempt(coords[0], 0);
    gw.signalStates = initial.states;
    refreshTrafficSignalIcons();

    function tick(now) {
      if (!gw.running) return;
      if (!gw.startedAt) gw.startedAt = now;
      if (gw.lastTick && (now - gw.lastTick) < 60) {
        requestAnimationFrame(tick);
        return;
      }
      gw.lastTick = now;
      var prog = Math.min(1, (now - gw.startedAt) / (DEMO_TTA_SECONDS * 1000));
      var idx = Math.min(coords.length - 1, Math.floor(prog * (coords.length - 1)));
      var curPt = coords[idx];
      gw.marker.setLatLng(curPt);
      var badge = document.getElementById('ttaBadge');
      if (badge) badge.textContent = Math.max(0, Math.ceil((1 - prog) * DEMO_TTA_SECONDS)) + 's';

      var res = computeStatesAndPreempt(curPt, prog * (gw.totalRouteM || 0));
      gw.signalStates = res.states;
      refreshTrafficSignalIcons();

      if (hud) {
        if (prog >= 1) {
          hud.textContent = '🏥 ' + preset.hospitalName + ' reached · ⚪ Signals RESET (' + gw.signals.length + ' junctions)';
        } else {
          hud.textContent = res.activeStatus || ('🔴 RED · ' + gw.signals.length + ' signals along ' + preset.label);
        }
      }
      if (prog < 1) requestAnimationFrame(tick);
      else { gw.running = false; if (btn) btn.disabled = false; }
    }
    requestAnimationFrame(tick);
  }

  // =====================================================================
  // Boot
  // =====================================================================

  async function loadJSON(paths) {
    for (var i = 0; i < paths.length; i++) {
      try { var r = await fetch(paths[i], { cache: 'no-store' }); if (r.ok) return await r.json(); } catch (e) {}
    }
    return null;
  }

  async function init() {
    els = {
      originInput: document.getElementById('originInput'),
      originClear: document.getElementById('originClear'),
      originSuggest: document.getElementById('originSuggest'),
      destInput: document.getElementById('destInput'),
      destClear: document.getElementById('destClear'),
      destSuggest: document.getElementById('destSuggest'),
      langEn: document.getElementById('langEn'),
      langTe: document.getElementById('langTe'),
      langSelect: document.getElementById('langSelect')
    };

    state.lang = normalizeLangCode(loadStorage(STORAGE_KEYS.lang, 'en'));
    state.googleUser = loadStorage(STORAGE_KEYS.user, null);
    state.recentSearches = loadStorage(STORAGE_KEYS.recents, []);
    state.contributions = loadStorage(STORAGE_KEYS.contributions, []);
    state.timeline = loadStorage(STORAGE_KEYS.timeline, []);
    state.prefs = Object.assign(state.prefs, loadStorage(STORAGE_KEYS.prefs, {}));
    state.travelMode = state.prefs.defaultMode || 'transit';

    initMap();
    applyI18n();
    renderGoogleArea();

    setupAutocomplete(document.getElementById('mainSearchInput'), document.getElementById('mainSearchSuggest'), document.getElementById('mainSearchClear'), 'main');
    setupAutocomplete(els.originInput, els.originSuggest, els.originClear, 'origin');
    setupAutocomplete(els.destInput, els.destSuggest, els.destClear, 'dest');

    // Top-left search & directions buttons
    document.getElementById('drawerOpenBtn').onclick = openDrawer;
    document.getElementById('drawerCloseBtn').onclick = closeDrawer;
    document.getElementById('drawerBackdrop').onclick = closeDrawer;
    document.getElementById('directionsOpenBtn').onclick = openDirectionsPanel;
    document.getElementById('directionsCloseBtn').onclick = closeDirectionsPanel;

    // Category chips
    document.getElementById('drawerAskAi').onclick = function () { closeDrawer(); openAskVaaniMargModal(); };
    Array.prototype.forEach.call(document.querySelectorAll('.cat-chip'), function (b) {
      b.onclick = function () { filterChipCategory(b.getAttribute('data-chip-cat')); };
    });
    document.getElementById('chipsScrollRight').onclick = function () {
      document.getElementById('categoryChipsRow').scrollBy({ left: 180, behavior: 'smooth' });
    };

    // Drawer menu items
    Array.prototype.forEach.call(document.querySelectorAll('.drawer-item'), function (b) {
      b.onclick = function () { handleDrawerMenu(b.getAttribute('data-menu')); };
    });

    // Language & Google Profile
    function setActiveLanguage(lang) {
      if (state.activeVoiceRec) {
        try { state.activeVoiceRec.abort(); } catch (e) {}
        state.activeVoiceRec = null;
        state.voiceRecRunning = false;
      }
      state.lang = normalizeLangCode(lang);
      saveStorage(STORAGE_KEYS.lang, state.lang);
      applyI18n();
    }
    els.langEn.onclick = function () { setActiveLanguage('en'); };
    els.langTe.onclick = function () { setActiveLanguage('te'); };
    if (els.langSelect) {
      els.langSelect.value = state.lang;
      els.langSelect.onchange = function () { setActiveLanguage(els.langSelect.value); };
    }
    document.getElementById('googleProfile').onclick = function () {
      var m = document.getElementById('googleMenu');
      m.hidden = !m.hidden;
    };
    document.getElementById('menuSavedRoutes').onclick = function () { document.getElementById('googleMenu').hidden = true; handleDrawerMenu('saved'); };
    document.getElementById('menuTimeline').onclick = function () { document.getElementById('googleMenu').hidden = true; handleDrawerMenu('timeline'); };
    document.getElementById('googleSignOut').onclick = function () { document.getElementById('googleMenu').hidden = true; signOut(); };

    // Directions panel controls
    Array.prototype.forEach.call(document.querySelectorAll('.dir-mode-btn'), function (b) {
      b.onclick = function () {
        state.travelMode = b.getAttribute('data-travel-mode');
        Array.prototype.forEach.call(document.querySelectorAll('.dir-mode-btn'), function (x) {
          var on = x === b;
          x.className = on
            ? 'dir-mode-btn px-2 py-1 rounded-full text-[11px] font-semibold bg-[#18181B] text-white whitespace-nowrap'
            : 'dir-mode-btn px-2 py-1 rounded-full text-[11px] font-semibold text-[#52525B] hover:text-[#18181B] whitespace-nowrap';
        });
        if (state.origin && state.destination) planRoute();
      };
    });
    document.getElementById('gpsBtn').onclick = function () { useGps('origin'); };
    document.getElementById('swapBtn').onclick = function () {
      var o = state.origin, d = state.destination;
      state.origin = d; state.destination = o;
      els.originInput.value = d ? d.name : '';
      els.destInput.value = o ? o.name : '';
      maybeAutoRoute();
    };
    document.getElementById('routeForm').onsubmit = function (ev) { ev.preventDefault(); planRoute(); };
    document.getElementById('clearRouteBtn').onclick = function () {
      state.origin = null; state.destination = null;
      els.originInput.value = ''; els.destInput.value = '';
      clearNavigation();
    };
    document.getElementById('replayAudio').onclick = function () {
      var btn = document.getElementById('replayAudio');
      var txt = state.lang === 'te' ? btn.getAttribute('data-te-text') : btn.getAttribute('data-en-text');
      speakText(txt, state.lang);
    };
    Array.prototype.forEach.call(document.querySelectorAll('.preset-btn'), function (b) {
      b.onclick = function () {
        var f = state.stopsById[b.getAttribute('data-from')], to = state.stopsById[b.getAttribute('data-to')];
        if (f) setOrigin(f);
        if (to) setDestination(to);
        planRoute();
      };
    });

    // Map Details Card & Bottom Layer Bar
    document.getElementById('mapDetailsToggle').onclick = function () {
      var c = document.getElementById('mapDetailsCard');
      c.hidden = !c.hidden;
    };
    document.getElementById('mapDetailsClose').onclick = function () { document.getElementById('mapDetailsCard').hidden = true; };
    Array.prototype.forEach.call(document.querySelectorAll('[data-overlay]'), function (b) {
      b.onclick = function () { toggleOverlay(b.getAttribute('data-overlay')); };
    });
    toggleOverlay('transit', true);
    Array.prototype.forEach.call(document.querySelectorAll('[data-tool]'), function (b) {
      b.onclick = function () { setMapTool(b.getAttribute('data-tool')); };
    });
    document.getElementById('toolClearBtn').onclick = function () { clearMapTools(); setMapTool(state.activeTool); };
    Array.prototype.forEach.call(document.querySelectorAll('[data-maptype]'), function (b) {
      b.onclick = function () { applyBaseMapType(b.getAttribute('data-maptype')); };
    });
    document.getElementById('toggleLabels').onchange = function (ev) {
      state.labelsEnabled = ev.target.checked;
      applyBaseMapType(state.mapType);
    };
    document.getElementById('toggleGlobeView').onchange = function (ev) {
      map.flyTo(ev.target.checked ? [20.59, 78.96] : CORRIDOR_CENTER, ev.target.checked ? 3 : 12);
    };
    document.getElementById('activeLayerClose').onclick = function () {
      Object.keys(state.activeOverlays).forEach(function (k) { if (state.activeOverlays[k]) toggleOverlay(k, false); });
    };
    document.getElementById('activeLayerToggle').onclick = function () {
      var active = Object.keys(state.activeOverlays).filter(function (k) { return state.activeOverlays[k]; });
      if (active.length) toggleOverlay(active[active.length - 1], false);
    };

    // Bottom-right controls & Street Strip
    document.getElementById('zoomIn').onclick = function () { map.zoomIn(); };
    document.getElementById('zoomOut').onclick = function () { map.zoomOut(); };
    document.getElementById('currentLocation').onclick = function () { useGps('origin'); };
    var gwQuickBtn = document.getElementById('greenWaveConsoleBtn');
    if (gwQuickBtn) gwQuickBtn.onclick = function () {
      if (!state.activeOverlays.traffic) toggleOverlay('traffic', true);
      var c = document.getElementById('mapDetailsCard');
      if (c) c.hidden = false;
      var gwRow = document.getElementById('greenWaveQuickRow');
      if (gwRow) {
        gwRow.hidden = false;
        gwRow.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      }
    };
    document.getElementById('streetStripToggle').onclick = async function () {
      var strip = document.getElementById('streetStrip');
      var thumbs = document.getElementById('streetStripThumbs');
      thumbs.hidden = !thumbs.hidden;
      if (strip) strip.hidden = thumbs.hidden;
      if (!thumbs.hidden) {
        thumbs.innerHTML = '<span class="text-[11px] text-zinc-500 px-2">Loading…</span>';
        var c = map.getCenter();
        var photos = await fetchWikimediaPhotos(c.lat, c.lng);
        thumbs.innerHTML = photos.length
          ? photos.map(function (p) {
              return '<button type="button" data-plat="' + p.lat + '" data-plon="' + p.lon + '" class="street-thumb shrink-0 w-10 h-8 rounded-lg overflow-hidden border border-zinc-200 hover:border-zinc-900">' +
                '<img src="' + escapeHtml(p.thumb) + '" class="w-full h-full object-cover" alt="" /></button>';
            }).join('')
          : '<span class="text-[11px] text-zinc-500 px-2">No photos</span>';
        Array.prototype.forEach.call(thumbs.querySelectorAll('.street-thumb'), function (b) {
          b.onclick = function () {
            var la = parseFloat(b.getAttribute('data-plat')), lo = parseFloat(b.getAttribute('data-plon'));
            map.flyTo([la, lo], 17);
            openStreetPhotosAt(la, lo);
          };
        });
      }
    };

    // Map click & Context Menu (desktop right-click + mobile long-press)
    var ctxMenu = document.getElementById('mapCtxMenu'), ctxLatLng = null;
    function showCtx(ll, pt) {
      ctxLatLng = ll;
      ctxMenu.style.left = Math.max(8, Math.min(pt.x, window.innerWidth - 220)) + 'px';
      ctxMenu.style.top = Math.max(8, Math.min(pt.y, window.innerHeight - 160)) + 'px';
      ctxMenu.hidden = false;
    }
    map.on('contextmenu', function (e) { showCtx(e.latlng, e.containerPoint); });
    var lpTimer = null, lpMoved = false, mapEl = map.getContainer();
    mapEl.addEventListener('touchstart', function (ev) {
      if (ev.touches.length !== 1) return;
      lpMoved = false;
      var t0 = ev.touches[0], r = mapEl.getBoundingClientRect(), pt = L.point(t0.clientX - r.left, t0.clientY - r.top);
      lpTimer = setTimeout(function () { if (!lpMoved) showCtx(map.containerPointToLatLng(pt), pt); }, 550);
    }, { passive: true });
    mapEl.addEventListener('touchmove', function () { lpMoved = true; clearTimeout(lpTimer); }, { passive: true });
    mapEl.addEventListener('touchend', function () { clearTimeout(lpTimer); }, { passive: true });
    map.on('click', function (e) {
      ctxMenu.hidden = true;
      if (state.activeOverlays.streetview) {
        openStreetPhotosAt(e.latlng.lat, e.latlng.lng);
        return;
      }
      if (state.chooseOnMap) {
        state.chooseOnMap = false;
        var p = { name: e.latlng.lat.toFixed(5) + ', ' + e.latlng.lng.toFixed(5), lat: e.latlng.lat, lon: e.latlng.lng, category: 'map' };
        if (state.chooseOnMapTarget === 'origin') setOrigin(p); else setDestination(p);
        return;
      }
      if (state.editMapMode) {
        state.editMapMode = false;
        openCrowdsourceModal(e.latlng, 'place');
        return;
      }
      if (state.activeTool === 'measure') handleMeasureClick(e.latlng);
      else if (state.activeTool === 'travel_time') handleTravelTimeClick(e.latlng);
    });
    document.getElementById('ctxSetStart').onclick = function () { ctxMenu.hidden = true; if (ctxLatLng) setOrigin({ name: ctxLatLng.lat.toFixed(5) + ', ' + ctxLatLng.lng.toFixed(5), lat: ctxLatLng.lat, lon: ctxLatLng.lng, category: 'map' }); };
    document.getElementById('ctxSetDest').onclick = function () { ctxMenu.hidden = true; if (ctxLatLng) setDestination({ name: ctxLatLng.lat.toFixed(5) + ', ' + ctxLatLng.lng.toFixed(5), lat: ctxLatLng.lat, lon: ctxLatLng.lng, category: 'map' }); };
    document.getElementById('ctxMeasure').onclick = function () { ctxMenu.hidden = true; setMapTool('measure'); if (ctxLatLng) handleMeasureClick(ctxLatLng); };
    document.getElementById('ctxAddStand').onclick = function () { ctxMenu.hidden = true; if (ctxLatLng) openCrowdsourceModal(ctxLatLng, 'business'); };

    // Floating card & Feature modal close
    var sc1 = document.getElementById('sheetClose');
    if (sc1) sc1.onclick = closeFloatingCard;
    document.getElementById('featureModalClose').onclick = closeFeatureModal;
    document.getElementById('featureModal').onclick = function (ev) { if (ev.target.id === 'featureModal') closeFeatureModal(); };

    // Green wave buttons & presets
    var gwBtnEl = document.getElementById('greenWaveBtn');
    if (gwBtnEl) gwBtnEl.onclick = function () { startGreenWave(); };
    var gwNearestEl = document.getElementById('gwNearestHospitalBtn');
    if (gwNearestEl) gwNearestEl.onclick = findNearestHospitalInView;
    Array.prototype.forEach.call(document.querySelectorAll('[data-gw-preset]'), function (b) {
      b.onclick = function () {
        var key = b.getAttribute('data-gw-preset');
        var p = GW_PRESETS[key];
        if (p) startGreenWave(p);
      };
    });
    document.getElementById('resetGreenWave').onclick = function () {
      state.greenWave.running = false;
      state.greenWave.signalStates = {};
      if (state.greenWave.line) map.removeLayer(state.greenWave.line);
      if (state.greenWave.marker) map.removeLayer(state.greenWave.marker);
      refreshTrafficSignalIcons();
      document.getElementById('greenWaveBtn').disabled = false;
      document.getElementById('resetGreenWave').hidden = true;
      document.getElementById('hudMessage').textContent = '';
    };

    // Load stops & signals
    var stopsPayload = await loadJSON(['./data/stops.json', API_BASE + '/stops', '../data/stops.json']);
    state.stops = Array.isArray(stopsPayload) ? stopsPayload : (stopsPayload && stopsPayload.stops) || [];
    state.stops.forEach(function (s) { state.stopsById[s.stop_id] = s; });
    state.signalsDoc = await loadJSON(['./data/signals.json', API_BASE + '/signals', '../data/signals.json']);

    map.on('moveend', debounce(function () {
      fetchMapFeatures();
      fetchDefaultBuildings();
      if (Array.isArray(state.activeChipCats) && state.activeChipCats.length) loadActiveChipPois(true);
      if (state.activeOverlays.traffic) {
        fetchInfrastructure();
        fetchTrafficSignals();
      }
      if (state.activeOverlays.streetview) renderStreetViewOverlay();
    }, 350));
    fetchMapFeatures();
    if (state.activeOverlays.traffic) fetchTrafficSignals();

    // URL deep-link support (?lat=...&lon=...&z=...)
    var qp = new URLSearchParams(location.search);
    if (qp.get('lat') && qp.get('lon')) {
      var qlat = parseFloat(qp.get('lat')), qlon = parseFloat(qp.get('lon')), qz = parseInt(qp.get('z') || '16', 10);
      if (!isNaN(qlat) && !isNaN(qlon)) map.setView([qlat, qlon], qz);
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
