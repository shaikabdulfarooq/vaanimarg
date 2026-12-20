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

  var OSM_TILE_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
  var LOCAL_TILE_URL = './tiles/{z}/{x}/{y}.png';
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
    locationHistory: 'vaanimarg_location_history',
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
      giveFeedback: 'Give Voice Feedback',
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
      replayAudio: 'Listen in Telugu / Hindi / English',
      stopAudio: '⏹ Stop',
      saveRoute: '⭐ Save Route',
      shareWhatsapp: 'Share on WhatsApp',
      shareSms: '📲 SMS',
      simAlertBtn: '🔔 500m',
      downloadOfflinePack: 'Download Offline Pack',
      adminAuditLog: 'Admin Audit Log',
      replayTour: 'Replay Tour',
      alightAlert500m: 'You are within 500m of your destination stop. Prepare to get down.',
      fareBreakdownTitle: 'Fare Breakdown',
      estimatedBadge: 'Estimated',
      gwNearestHospital: 'Nearest Hospital in Current View',
      start108: 'Start 108 Corridor',
      resetLabel: 'Reset',
      tabOverview: 'Overview',
      tabNearby: 'Nearby',
      tabTransit: 'Transit',
      subAttractions: 'Attractions',
      subFood: 'Food',
      exitStreetView: '✕ Exit Street View',
      svMoveBack: '⬇ Move Back',
      svMoveForward: '⬆ Move Forward',
      tourTitle: '🎓 VaaniMarg Tour',
      tourStepOf: 'Step {{n}} of {{total}}',
      tourBack: 'Back',
      tourNext: 'Next',
      tourDone: 'Done',
      tour1Title: '1. Voice Search (11 Languages)',
      tour1Body: 'Tap the microphone and speak in Telugu, Hindi, or English—even local village names.',
      tour2Title: '2. Multi-Modal Routes & GTFS',
      tour2Body: 'View Bus, Shared Auto, Walk, Bike, and Car segments with exact fares and APSRTC times.',
      tour3Title: '3. Offline Pack & 500m Alert',
      tour3Body: 'Download maps & timetables for offline travel and get a 500m voice alert before your stop.',
      tour4Title: '4. Instant Language & SMS Share',
      tour4Body: 'Switch between 11 Indian languages anytime and share live trip coordinates via WhatsApp or SMS.',
      busShort: 'Bus',
      autoShort: 'Auto',
      stepsTitle: 'Turn-by-turn steps',
      mapDetails: 'Map details',
      traffic: 'Traffic',
      biking: 'Biking',
      terrain: 'Terrain',
      streetView: 'Street View',
      alerts: 'Alerts',
      airQuality: 'Air Quality',
      greenwaveConsole: 'Emergency Green Wave',
      greenWaveBadge: '108 Green-Wave',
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
      replayAudio: 'తెలుగు / హిందీ / ఇంగ్లీష్‌లో వినండి',
      stopAudio: '⏹ ఆపండి',
      saveRoute: '⭐ మార్గం సేవ్ చేయండి',
      shareWhatsapp: 'WhatsApp లో షేర్',
      shareSms: '📲 SMS',
      simAlertBtn: '🔔 500m',
      downloadOfflinePack: 'ఆఫ్‌లైన్ ప్యాక్ డౌన్‌లోడ్',
      adminAuditLog: 'అడ్మిన్ ఆడిట్ లాగ్',
      replayTour: 'టూర్ మళ్లీ చూడండి',
      alightAlert500m: 'మీరు గమ్యస్థానానికి 500 మీటర్ల దూరంలో ఉన్నారు. దిగడానికి సిద్ధంగా ఉండండి.',
      fareBreakdownTitle: 'ఛార్జీల వివరాలు',
      estimatedBadge: 'అంచనా',
      gwNearestHospital: 'ప్రస్తుత వీక్షణలో సమీప ఆసుపత్రి',
      start108: '108 కారిడార్ ప్రారంభించండి',
      resetLabel: 'రీసెట్',
      tabOverview: 'అవలోకనం',
      tabNearby: 'సమీపంలో',
      tabTransit: 'రవాణా',
      subAttractions: 'ఆకర్షణలు',
      subFood: 'ఆహారం',
      exitStreetView: '✕ స్ట్రీట్ వ్యూ మూయండి',
      svMoveBack: '⬇ వెనక్కి',
      svMoveForward: '⬆ ముందుకు',
      tourTitle: '🎓 VaaniMarg టూర్',
      tourStepOf: 'దశ {{n}} / {{total}}',
      tourBack: 'వెనక్కి',
      tourNext: 'తరువాత',
      tourDone: 'పూర్తయింది',
      tour1Title: '1. వాయిస్ సెర్చ్ (11 భాషలు)',
      tour1Body: 'మైక్ నొక్కి తెలుగు, హిందీ లేదా ఇంగ్లీష్‌లో మీ గ్రామం లేదా స్టాప్ పేరు చెప్పండి.',
      tour2Title: '2. బస్సు + షేర్డ్ ఆటో మార్గాలు',
      tour2Body: 'బస్సు, షేర్డ్ ఆటో, నడక మార్గాలతో ఖచ్చితమైన ఛార్జీలు & APSRTC సమయాలు చూడండి.',
      tour3Title: '3. ఆఫ్‌లైన్ ప్యాక్ & 500మీ అలర్ట్',
      tour3Body: 'ఆఫ్‌లైన్ మ్యాప్‌లు డౌన్‌లోడ్ చేసుకోండి మరియు స్టాప్ రాకముందే 500మీ వాయిస్ అలర్ట్ పొందండి.',
      tour4Title: '4. భాష మార్పు & SMS షేర్',
      tour4Body: 'ఎప్పుడైనా భాష మార్చుకోండి మరియు WhatsApp లేదా SMS ద్వారా ప్రయాణ వివరాలు పంపండి.',
      busShort: 'బస్సు',
      autoShort: 'ఆటో',
      stepsTitle: 'దశల వారీ మార్గదర్శకం',
      mapDetails: 'మ్యాప్ వివరాలు',
      traffic: 'ట్రాఫిక్',
      biking: 'బైకింగ్',
      terrain: 'టెర్రైన్',
      streetView: 'స్ట్రీట్ వ్యూ',
      alerts: 'హెచ్చరికలు',
      airQuality: 'గాలి నాణ్యత',
      greenwaveConsole: 'అత్యవసర గ్రీన్ వేవ్',
      greenWaveBadge: '108 గ్రీన్-వేవ్',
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
      trafficBar: 'ట్రాఫిక్ & 108 గ్రీన్-వేవ్ — సిగ్నల్స్ పై నొక్కండి',
      bikingBar: 'బైకింగ్ — CyclOSM సైకిల్ & టూ-వీలర్ మార్గాలు',
      terrainBar: 'టెర్రైన్ — ఎత్తు & టోపోగ్రాఫిక్ మ్యాప్',
      streetviewBar: 'స్ట్రీట్ వ్యూ — రోడ్డుపై నొక్కి ఫోటోలు చూడండి',
      alertsBar: 'హెచ్చరికలు — రాత్రి 19:30 కటాఫ్ & లైవ్ వాతావరణం',
      aqiBar: 'గాలి నాణ్యత — లైవ్ Open-Meteo PM2.5 & AQI'
    },
    hi: {
      searchPlaceholder: 'बस स्टैंड, ऑटो स्टैंड, स्थान खोजें...',
      askVaaniMarg: 'VaaniMarg से पूछें',
      modeTransit: 'ट्रांज़िट',
      catAll: 'सभी स्थान',
      catAuto: 'ऑटो स्टैंड',
      catBusStands: 'बस स्टैंड',
      catTrafficSignals: 'ट्रैफ़िक सिग्नल',
      catColleges: 'कॉलेज',
      catHotels: 'होटल',
      catParks: 'पार्क',
      catRestaurants: 'रेस्तरां',
      catHospitals: 'अस्पताल',
      catTemples: 'मंदिर',
      catAtms: 'एटीएम',
      catSchoolsColleges: 'स्कूल और कॉलेज',
      catPetrol: 'पेट्रोल पंप',
      catParking: 'पार्किंग',
      catPublicServices: 'सार्वजनिक सेवाएं',
      saved: 'सहेजे गए',
      recents: 'हाल ही के',
      yourContributions: 'आपके योगदान',
      locationSharing: 'लोकेशन शेयरिंग',
      yourTimeline: 'आपकी टाइमलाइन',
      yourData: 'आपका डेटा',
      personalization: 'पर्सनलाइज़ेशन',
      shareEmbed: 'मैप शेयर / एम्बेड',
      printMap: 'प्रिंट / PDF',
      addMissingPlace: 'स्थान / ऑटो स्टैंड जोड़ें',
      addBusiness: 'व्यापार / ऑटो स्टैंड जोड़ें',
      editMap: 'मैप संपादित करें',
      tipsTricks: 'सुझाव',
      getHelp: 'सहायता',
      consumerInfo: 'उपभोक्ता जानकारी',
      languageLabel: 'भाषा',
      searchSettings: 'खोज सेटिंग्स',
      mapsHistory: 'मैप इतिहास',
      signOut: 'साइन आउट',
      busAuto: 'बस + ऑटो',
      privateAuto: 'प्राइवेट ऑटो',
      cabRoad: 'कैब / सड़क',
      cabMode: 'कैब',
      carMode: 'कार',
      bikeMode: 'बाइक',
      walkMode: 'पैदल',
      driving: 'ड्राइविंग',
      walking: 'पैदल',
      originPlaceholder: 'प्रारंभिक स्थान चुनें…',
      destPlaceholder: 'गंतव्य चुनें…',
      findRoute: 'दिशा-निर्देश प्राप्त करें',
      clear: 'साफ़ करें',
      corridorPresets: 'त्वरित मार्ग',
      replayAudio: 'आवाज़ में सुनें',
      stopAudio: '⏹ रोकें',
      saveRoute: '⭐ मार्ग सहेजें',
      shareWhatsapp: 'WhatsApp पर शेयर करें',
      shareSms: '📲 SMS',
      simAlertBtn: '🔔 500m',
      downloadOfflinePack: 'ऑफ़लाइन पैक डाउनलोड करें',
      adminAuditLog: 'एडमिन ऑडिट लॉग',
      replayTour: 'टूर फिर से देखें',
      alightAlert500m: 'आप अपने गंतव्य स्टॉप से 500 मीटर के भीतर हैं। उतरने के लिए तैयार रहें।',
      fareBreakdownTitle: 'किराया विवरण',
      estimatedBadge: 'अनुमानित',
      gwNearestHospital: 'वर्तमान दृश्य में निकटतम अस्पताल',
      start108: '108 कॉरिडोर शुरू करें',
      resetLabel: 'रीसेट',
      tabOverview: 'विवरण',
      tabNearby: 'आस-पास',
      tabTransit: 'ट्रांज़िट',
      subAttractions: 'दर्शनीय स्थल',
      subFood: 'भोजन',
      exitStreetView: '✕ स्ट्रीट व्यू बंद करें',
      svMoveBack: '⬇ पीछे जाएं',
      svMoveForward: '⬆ आगे बढ़ें',
      tourTitle: '🎓 VaaniMarg टूर',
      tourStepOf: 'चरण {{n}} / {{total}}',
      tourBack: 'पीछे',
      tourNext: 'अगला',
      tourDone: 'पूर्ण',
      tour1Title: '1. वॉइस सर्च (11 भाषाएं)',
      tour1Body: 'माइक दबाएं और तेलुगु, हिंदी या अंग्रेज़ी में अपने गांव या स्टॉप का नाम बोलें।',
      tour2Title: '2. मल्टी-मॉडल मार्ग और GTFS',
      tour2Body: 'बस, शेयर ऑटो और पैदल मार्ग सटीक किराए और APSRTC समय के साथ देखें।',
      tour3Title: '3. ऑफ़लाइन पैक और 500मी अलर्ट',
      tour3Body: 'ऑफ़लाइन यात्रा के लिए मैप और समय-सारणी डाउनलोड करें और स्टॉप से 500मी पहले वॉइस अलर्ट पाएं।',
      tour4Title: '4. भाषा बदलें और SMS शेयर',
      tour4Body: 'कभी भी 11 भारतीय भाषाओं में स्विच करें और WhatsApp या SMS से यात्रा विवरण भेजें।',
      busShort: 'बस',
      autoShort: 'ऑटो',
      stepsTitle: 'चरण-दर-चरण निर्देश',
      mapDetails: 'मैप विवरण',
      traffic: 'ट्रैफ़िक',
      biking: 'बाइकिंग',
      terrain: 'टेरेन',
      streetView: 'स्ट्रीट व्यू',
      alerts: 'अलर्ट',
      airQuality: 'वायु गुणवत्ता',
      greenwaveConsole: 'आपातकालीन ग्रीन वेव',
      greenWaveBadge: '108 ग्रीन-वेव',
      mapTools: 'मैप टूल्स',
      travelTime: 'यात्रा समय',
      measure: 'दूरी मापें',
      mapType: 'मैप प्रकार',
      defaultMap: 'डिफ़ॉल्ट',
      satellite: 'सैटेलाइट',
      globeView: 'ग्लोब व्यू',
      labels: 'लेबल',
      layers: 'लेयर्स',
      ctxSetStart: 'प्रारंभ के रूप में सेट करें',
      ctxSetDest: 'गंतव्य के रूप में सेट करें',
      measureFromHere: 'दूरी मापें',
      ctxAddStand: 'यहाँ ऑटो स्टैंड जोड़ें',
      sheetCategory: 'श्रेणी',
      sheetCoords: 'निर्देशांक',
      sheetDistrict: 'ज़िला',
      sheetSource: 'डेटा स्रोत',
      sheetDirections: 'यहाँ के लिए मार्ग',
      sheetClose: 'बंद करें',
      guestMode: 'गेस्ट मोड',
      signedInAs: 'साइन इन:',
      useGps: 'मेरा स्थान',
      chooseOnMap: 'मैप पर चुनें',
      yourCurrentLocation: 'सटीक GPS',
      tapAnywhereOnMap: 'मैप पर कहीं भी टैप करें',
      recent: 'हाल ही का',
      searching: 'खोज रहा है…',
      routeLoading: 'सबसे अच्छा मार्ग खोज रहे हैं…',
      routeError: 'मार्ग नहीं मिला। कृपया पुनः प्रयास करें।',
      pickDestination: 'पहले गंतव्य चुनें',
      showingRoadRoute: 'सीधा सड़क मार्ग दिखाया जा रहा है',
      eveningCutoff: 'शाम की अंतिम सेवा 19:30',
      minShort: 'मिनट',
      stepsLabel: 'चरण',
      availableOptions: 'यात्रा विकल्प',
      modeDirections: 'दिशा-निर्देश',
      signInToSave: 'मार्ग सहेजने के लिए कृपया Google से साइन इन करें।',
      toastRouteSaved: 'मार्ग सहेजा गया',
      toastSignedIn: '{{email}} के रूप में साइन इन किया गया',
      toastSignedOut: 'साइन आउट किया गया',
      gpsUnavailable: 'इस ब्राउज़र में GPS उपलब्ध नहीं है',
      gpsDenied: 'लोकेशन अनुमति अस्वीकृत — मैप केंद्र का उपयोग किया जा रहा है',
      signalSimulated: 'सिम्युलेटेड कॉरिडोर सिग्नल',
      signalStatic: 'स्थिर OSM स्थान',
      topMatch: 'शीर्ष मिलान',
      nearbyHub: 'पास का हब',
      recentSearchesHeader: 'हाल की खोजें',
      nearbyHubsHeader: 'पास के हब और स्थान',
      freeWalk: '₹0 • मुफ़्त',
      estFuelCar: 'अनुमानित ईंधन · ~₹8/km',
      estFuelBike: 'अनुमानित ईंधन · ~₹2.5/km',
      walkPaceNote: '~55 kcal/km · 5 km/h गति',
      trafficBar: 'ट्रैफ़िक और 108 ग्रीन-वेव — सिग्नल पर क्लिक करें',
      bikingBar: 'बाइकिंग — दोपहिया और साइकिल लेन',
      terrainBar: 'टेरेन — स्थलाकृतिक ऊंचाई मैप',
      streetviewBar: 'स्ट्रीट व्यू — फ़ोटो के लिए सड़क पर क्लिक करें',
      alertsBar: 'अलर्ट — 19:30 कटऑफ़ और मौसम',
      aqiBar: 'वायु गुणवत्ता — लाइव Open-Meteo PM2.5 & AQI'
    },
    ta: {
      searchPlaceholder: 'பேருந்து நிலையம், ஆட்டோ ஸ்டாண்ட், அடையாளங்கள் தேடுக...',
      askVaaniMarg: 'VaaniMarg-இடம் கேளுங்கள்',
      modeTransit: 'பொது போக்குவரத்து',
      catAll: 'அனைத்து இடங்கள்',
      catAuto: 'ஆட்டோ ஸ்டாண்டுகள்',
      catBusStands: 'பேருந்து நிலையங்கள்',
      catTrafficSignals: 'போக்குவரத்து சிக்னல்கள்',
      catHospitals: 'மருத்துவமனைகள்',
      catColleges: 'கல்லூரிகள்',
      saved: 'சேமித்தவை',
      recents: 'சமீபத்தியவை',
      yourContributions: 'உங்கள் பங்களிப்புகள்',
      locationSharing: 'இருப்பிட பகிர்வு',
      yourTimeline: 'உங்கள் காலவரிசை',
      yourData: 'உங்கள் தரவு',
      personalization: 'தனிப்பயனாக்கம்',
      shareEmbed: 'வரைபடம் பகிர் / உட்பொதி',
      printMap: 'அச்சிடு / PDF',
      addMissingPlace: 'விடுபட்ட இடம் / ஆட்டோ ஸ்டாண்ட் சேர்க்கவும்',
      editMap: 'வரைபடம் திருத்து',
      tipsTricks: 'குறிப்புகள்',
      getHelp: 'உதவி',
      consumerInfo: 'நுகர்வோர் தகவல்',
      languageLabel: 'மொழி',
      searchSettings: 'தேடல் அமைப்புகள்',
      mapsHistory: 'வரைபட வரலாறு',
      signOut: 'வெளியேறு',
      busAuto: 'பேருந்து + ஆட்டோ',
      privateAuto: 'தனி ஆட்டோ',
      cabRoad: 'கார் / சாலை',
      cabMode: 'கார்',
      carMode: 'கார்',
      bikeMode: 'பைக்',
      walkMode: 'நடை',
      driving: 'வாகனம்',
      walking: 'நடைபயணம்',
      topMatch: 'சிறந்த பொருத்தம்',
      nearbyHub: 'அருகிலுள்ள மையம்',
      recentSearchesHeader: 'சமீபத்திய தேடல்கள்',
      nearbyHubsHeader: 'அருகிலுள்ள மையங்கள் & அடையாளங்கள்',
      freeWalk: '₹0 • இலவசம்',
      estFuelCar: 'எரிபொருள் · ~₹8/km',
      estFuelBike: 'எரிபொருள் · ~₹2.5/km',
      walkPaceNote: '~55 kcal/km · 5 km/h வேகம்',
      originPlaceholder: 'புறப்படும் இடம்…',
      destPlaceholder: 'சேரும் இடம்…',
      findRoute: 'வழி தேடு',
      clear: 'அழி',
      corridorPresets: 'விரைவு வழித்தடங்கள்',
      replayAudio: 'தமிழ் / ஆங்கிலத்தில் கேளுங்கள்',
      stopAudio: '⏹ நிறுத்து',
      saveRoute: '⭐ சேமி',
      shareWhatsapp: 'WhatsApp-இல் பகிர்',
      shareSms: '📲 SMS',
      simAlertBtn: '🔔 500மீ',
      downloadOfflinePack: 'ஆஃப்லைன் பேக் பதிவிறக்கு',
      adminAuditLog: 'நிர்வாக தணிக்கை பதிவு',
      replayTour: 'சுற்றுலாவை மீண்டும் பார்',
      alightAlert500m: 'உங்கள் நிறுத்தத்திற்கு 500 மீட்டருக்குள் உள்ளீர்கள். இறங்கத் தயாராகுங்கள்.',
      fareBreakdownTitle: 'கட்டண விவரம்',
      estimatedBadge: 'மதிப்பீடு',
      gwNearestHospital: 'தற்போதைய பார்வையில் அருகிலுள்ள மருத்துவமனை',
      start108: '108 வழித்தடம் தொடங்கு',
      resetLabel: 'மீட்டமை',
      tabOverview: 'சுருக்கம்',
      tabNearby: 'அருகில்',
      tabTransit: 'போக்குவரத்து',
      subAttractions: 'சுற்றுலா',
      subFood: 'உணவு',
      exitStreetView: '✕ தெரு காட்சியை மூடு',
      svMoveBack: '⬇ பின்னால் நகர்',
      svMoveForward: '⬆ முன்னால் நகர்',
      busShort: 'பேருந்து',
      autoShort: 'ஆட்டோ',
      stepsTitle: 'வழிமுறை படிகள்',
      mapDetails: 'வரைபட விவரங்கள்',
      traffic: 'போக்குவரத்து',
      biking: 'சைக்கிள்',
      terrain: 'நிலப்பரப்பு',
      streetView: 'தெரு காட்சி',
      alerts: 'எச்சரிக்கைகள்',
      airQuality: 'காற்றின் தரம்',
      greenwaveConsole: 'அவசர கிரீன்-வேவ்',
      greenWaveBadge: '108 கிரீன்-வேவ்',
      mapTools: 'வரைபட கருவிகள்',
      travelTime: 'பயண நேரம்',
      measure: 'அளவிடு',
      mapType: 'வரைபட வகை',
      defaultMap: 'இயல்புநிலை',
      satellite: 'செயற்கைக்கோள்',
      globeView: 'உலக காட்சி',
      labels: 'பெயர்கள்',
      layers: 'அடுக்குகள்',
      ctxSetStart: 'தொடக்கமாக அமை',
      ctxSetDest: 'இலக்காக அமை',
      measureFromHere: 'தூரம் அளவிடு',
      ctxAddStand: 'இங்கு ஆட்டோ ஸ்டாண்ட் சேர்',
      sheetCategory: 'வகை',
      sheetCoords: 'ஆயத்தொலைவு',
      sheetDistrict: 'மாவட்டம்',
      sheetSource: 'தரவு மூலம்',
      sheetDirections: 'இங்கு வழி தேடு',
      sheetClose: 'மூடு',
      guestMode: 'விருந்தினர் நிலை',
      signedInAs: 'உள்நுழைந்தவர்',
      useGps: 'என் இருப்பிடம்',
      chooseOnMap: 'வரைபடத்தில் தேர்ந்தெடு',
      yourCurrentLocation: 'துல்லியமான GPS',
      tapAnywhereOnMap: 'வரைபடத்தில் எங்கும் தட்டவும்',
      recent: 'சமீபத்திய',
      searching: 'தேடுகிறது…',
      routeLoading: 'சிறந்த வழியைத் தேடுகிறது…',
      routeError: 'வழி கிடைக்கவில்லை. மீண்டும் முயலவும்.',
      pickDestination: 'முதலில் இலக்கைத் தேர்ந்தெடுக்கவும்',
      showingRoadRoute: 'நேரடி சாலை வழி காட்டப்படுகிறது',
      eveningCutoff: 'மாலை கடைசி சேவை 19:30',
      minShort: 'நிமி',
      stepsLabel: 'படிகள்',
      availableOptions: 'பயண விருப்பங்கள்',
      modeDirections: 'வழிகாட்டல்',
      signInToSave: 'வழிகளைச் சேமிக்க Google-இல் உள்நுழையவும்.',
      toastRouteSaved: 'வழி சேமிக்கப்பட்டது',
      toastSignedIn: '{{email}} ஆக உள்நுழைந்தது',
      toastSignedOut: 'வெளியேறியது',
      gpsUnavailable: 'இந்த உலாவியில் GPS இல்லை',
      gpsDenied: 'இருப்பிட அனுமதி மறுக்கப்பட்டது',
      signalSimulated: 'மாதிரி சிக்னல் (நேரடி தரவு இல்லை)',
      signalStatic: 'நிலையான OSM இடம்'
    },
    kn: {
      searchPlaceholder: 'ಬಸ್ ನಿಲ್ದಾಣ, ಆಟೋ ಸ್ಟ್ಯಾಂಡ್, ಸ್ಥಳ ಹುಡುಕಿ...',
      askVaaniMarg: 'VaaniMarg ಕೇಳಿ',
      modeTransit: 'ಸಾರಿಗೆ',
      catAll: 'ಎಲ್ಲಾ ಸ್ಥಳಗಳು',
      catAuto: 'ಆಟೋ ಸ್ಟ್ಯಾಂಡ್‌ಗಳು',
      catBusStands: 'ಬಸ್ ನಿಲ್ದಾಣಗಳು',
      catTrafficSignals: 'ಟ್ರಾಫಿಕ್ ಸಿಗ್ನಲ್‌ಗಳು',
      catHospitals: 'ಆಸ್ಪತ್ರೆಗಳು',
      catColleges: 'ಕಾಲೇಜುಗಳು',
      saved: 'ಉಳಿಸಿದವು',
      recents: 'ಇತ್ತೀಚಿನವು',
      yourContributions: 'ನಿಮ್ಮ ಕೊಡುಗೆಗಳು',
      locationSharing: 'ಸ್ಥಳ ಹಂಚಿಕೆ',
      yourTimeline: 'ನಿಮ್ಮ ಟೈಮ್‌ಲೈನ್',
      yourData: 'ನಿಮ್ಮ ಡೇಟಾ',
      personalization: 'ವೈಯಕ್ತೀಕರಣ',
      shareEmbed: 'ನಕ್ಷೆ ಹಂಚಿ / ಎಂಬೆಡ್',
      printMap: 'ಮುದ್ರಿಸು / PDF',
      addMissingPlace: 'ತಪ್ಪಿದ ಸ್ಥಳ / ಆಟೋ ಸ್ಟ್ಯಾಂಡ್ ಸೇರಿಸಿ',
      editMap: 'ನಕ್ಷೆ ಸಂಪಾದಿಸಿ',
      tipsTricks: 'ಸಲಹೆಗಳು',
      getHelp: 'ಸಹಾಯ',
      consumerInfo: 'ಗ್ರಾಹಕ ಮಾಹಿತಿ',
      languageLabel: 'ಭಾಷೆ',
      searchSettings: 'ಹುಡುಕಾಟ ಸೆಟ್ಟಿಂಗ್‌ಗಳು',
      mapsHistory: 'ನಕ್ಷೆ ಇತಿಹಾಸ',
      signOut: 'ಸೈನ್ ಔಟ್',
      busAuto: 'ಬಸ್ + ಆಟೋ',
      privateAuto: 'ಖಾಸಗಿ ಆಟೋ',
      cabRoad: 'ಕ್ಯಾಬ್ / ರಸ್ತೆ',
      cabMode: 'ಕ್ಯಾಬ್',
      carMode: 'ಕಾರು',
      bikeMode: 'ಬೈಕ್',
      walkMode: 'ನಡಿಗೆ',
      driving: 'ಚಾಲನೆ',
      walking: 'ನಡಿಗೆ',
      topMatch: 'ಅತ್ಯುತ್ತಮ ಹೊಂದಾಣಿಕೆ',
      nearbyHub: 'ಹತ್ತಿರದ ಕೇಂದ್ರ',
      recentSearchesHeader: 'ಇತ್ತೀಚಿನ ಹುಡುಕಾಟಗಳು',
      nearbyHubsHeader: 'ಹತ್ತಿರದ ಕೇಂದ್ರಗಳು & ಸ್ಥಳಗಳು',
      freeWalk: '₹0 • ಉಚಿತ',
      estFuelCar: 'ಅಂದಾಜು ಇಂಧನ · ~₹8/km',
      estFuelBike: 'ಅಂದಾಜು ಇಂಧನ · ~₹2.5/km',
      walkPaceNote: '~55 kcal/km · 5 km/h ವೇಗ',
      originPlaceholder: 'ಪ್ರಾರಂಭ ಸ್ಥಳ…',
      destPlaceholder: 'ಗಮ್ಯಸ್ಥಾನ…',
      findRoute: 'ಮಾರ್ಗ ಹುಡುಕಿ',
      clear: 'ತೆರವುಗೊಳಿಸಿ',
      corridorPresets: 'ತ್ವರಿತ ಮಾರ್ಗಗಳು',
      replayAudio: 'ಕನ್ನಡ / ಇಂಗ್ಲಿಷ್‌ನಲ್ಲಿ ಕೇಳಿ',
      stopAudio: '⏹ ನಿಲ್ಲಿಸಿ',
      saveRoute: '⭐ ಉಳಿಸಿ',
      shareWhatsapp: 'WhatsApp ಹಂಚಿ',
      shareSms: '📲 SMS',
      simAlertBtn: '🔔 500ಮೀ',
      downloadOfflinePack: 'ಆಫ್‌ಲೈನ್ ಪ್ಯಾಕ್ ಡೌನ್‌ಲೋಡ್',
      adminAuditLog: 'ನಿರ್ವಾಹಕ ಆಡಿಟ್ ಲಾಗ್',
      replayTour: 'ಪ್ರವಾಸ ಮರುಪಂದ್ಯ',
      alightAlert500m: 'ನಿಮ್ಮ ನಿಲ್ದಾಣಕ್ಕೆ 500 ಮೀಟರ್ ಒಳಗಿದ್ದೀರಿ. ಇಳಿಯಲು ಸಿದ್ಧರಾಗಿ.',
      fareBreakdownTitle: 'ದರ ವಿವರ',
      estimatedBadge: 'ಅಂದಾಜು',
      gwNearestHospital: 'ಪ್ರಸ್ತುತ ನೋಟದಲ್ಲಿ ಹತ್ತಿರದ ಆಸ್ಪತ್ರೆ',
      start108: '108 ಕಾರಿಡಾರ್ ಪ್ರಾರಂಭಿಸಿ',
      resetLabel: 'ಮರುಹೊಂದಿಸಿ',
      tabOverview: 'ಸಾರಾಂಶ',
      tabNearby: 'ಹತ್ತಿರ',
      tabTransit: 'ಸಾರಿಗೆ',
      subAttractions: 'ಪ್ರೇಕ್ಷಣೀಯ',
      subFood: 'ಆಹಾರ',
      exitStreetView: '✕ ಸ್ಟ್ರೀಟ್ ವ್ಯೂ ಮುಚ್ಚಿ',
      svMoveBack: '⬇ ಹಿಂದಕ್ಕೆ',
      svMoveForward: '⬆ ಮುಂದಕ್ಕೆ',
      busShort: 'ಬಸ್',
      autoShort: 'ಆಟೋ',
      stepsTitle: 'ಹಂತ-ಹಂತದ ಮಾರ್ಗದರ್ಶನ',
      mapDetails: 'ನಕ್ಷೆ ವಿವರಗಳು',
      traffic: 'ಟ್ರಾಫಿಕ್',
      biking: 'ಬೈಕಿಂಗ್',
      terrain: 'ಭೂಪ್ರದೇಶ',
      streetView: 'ಸ್ಟ್ರೀಟ್ ವ್ಯೂ',
      alerts: 'ಎಚ್ಚರಿಕೆಗಳು',
      airQuality: 'ಗಾಳಿಯ ಗುಣಮಟ್ಟ',
      greenwaveConsole: 'ತುರ್ತು ಗ್ರೀನ್ ವೇವ್',
      greenWaveBadge: '108 ಗ್ರೀನ್-ವೇವ್',
      mapTools: 'ನಕ್ಷೆ ಉಪಕರಣಗಳು',
      travelTime: 'ಪ್ರಯಾಣ ಸಮಯ',
      measure: 'ಅಳತೆ',
      mapType: 'ನಕ್ಷೆ ಪ್ರಕಾರ',
      defaultMap: 'ಡೀಫಾಲ್ಟ್',
      satellite: 'ಉಪಗ್ರಹ',
      globeView: 'ಗ್ಲೋಬ್ ನೋಟ',
      labels: 'ಲೇಬಲ್‌ಗಳು',
      layers: 'ಪದರಗಳು',
      ctxSetStart: 'ಪ್ರಾರಂಭವಾಗಿ ಹೊಂದಿಸಿ',
      ctxSetDest: 'ಗಮ್ಯವಾಗಿ ಹೊಂದಿಸಿ',
      measureFromHere: 'ದೂರ ಅಳೆಯಿರಿ',
      ctxAddStand: 'ಇಲ್ಲಿ ಆಟೋ ಸ್ಟ್ಯಾಂಡ್ ಸೇರಿಸಿ',
      sheetCategory: 'ವರ್ಗ',
      sheetCoords: 'ನಿರ್ದೇಶಾಂಕಗಳು',
      sheetDistrict: 'ಜಿಲ್ಲೆ',
      sheetSource: 'ಡೇಟಾ ಮೂಲ',
      sheetDirections: 'ಇಲ್ಲಿಗೆ ದಿಕ್ಕುಗಳು',
      sheetClose: 'ಮುಚ್ಚಿ',
      guestMode: 'ಅತಿಥಿ ಮೋಡ್',
      signedInAs: 'ಸೈನ್ ಇನ್ ಆಗಿದೆ',
      useGps: 'ನನ್ನ ಸ್ಥಳ',
      chooseOnMap: 'ನಕ್ಷೆಯಲ್ಲಿ ಆರಿಸಿ',
      yourCurrentLocation: 'ನಿಖರ GPS',
      tapAnywhereOnMap: 'ನಕ್ಷೆಯಲ್ಲಿ ಎಲ್ಲಿಯಾದರೂ ಟ್ಯಾಪ್ ಮಾಡಿ',
      recent: 'ಇತ್ತೀಚಿನ',
      searching: 'ಹುಡುಕುತ್ತಿದೆ…',
      routeLoading: 'ಉತ್ತಮ ಮಾರ್ಗ ಹುಡುಕುತ್ತಿದೆ…',
      routeError: 'ಮಾರ್ಗ ಕಂಡುಬಂದಿಲ್ಲ. ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.',
      pickDestination: 'ಮೊದಲು ಗಮ್ಯಸ್ಥಾನ ಆರಿಸಿ',
      showingRoadRoute: 'ನೇರ ರಸ್ತೆ ಮಾರ್ಗ ತೋರಿಸಲಾಗುತ್ತಿದೆ',
      eveningCutoff: 'ಸಂಜೆ ಕೊನೆಯ ಸೇವೆ 19:30',
      minShort: 'ನಿಮಿ',
      stepsLabel: 'ಹಂತಗಳು',
      availableOptions: 'ಸಾರಿಗೆ ಆಯ್ಕೆಗಳು',
      modeDirections: 'ದಿಕ್ಕುಗಳು',
      signInToSave: 'ಮಾರ್ಗಗಳನ್ನು ಉಳಿಸಲು Google ನಿಂದ ಸೈನ್ ಇನ್ ಮಾಡಿ.',
      toastRouteSaved: 'ಮಾರ್ಗ ಉಳಿಸಲಾಗಿದೆ',
      toastSignedIn: '{{email}} ಆಗಿ ಸೈನ್ ಇನ್',
      toastSignedOut: 'ಸೈನ್ ಔಟ್ ಆಗಿದೆ',
      gpsUnavailable: 'ಈ ಬ್ರೌಸರ್‌ನಲ್ಲಿ GPS ಲಭ್ಯವಿಲ್ಲ',
      gpsDenied: 'ಸ್ಥಳ ಅನುಮತಿ ನಿರಾಕರಿಸಲಾಗಿದೆ',
      signalSimulated: 'ಸಿಮ್ಯುಲೇಟೆಡ್ ಸಿಗ್ನಲ್',
      signalStatic: 'ಸ್ಥಿರ OSM ಸ್ಥಳ'
    },
    ml: {
      searchPlaceholder: 'ബസ് സ്റ്റാൻഡ്, ഓട്ടോ സ്റ്റാൻഡ് തിരയുക...',
      askVaaniMarg: 'VaaniMarg-നോട് ചോദിക്കുക',
      modeTransit: 'ഗതാഗതം',
      catAll: 'എല്ലാ സ്ഥലങ്ങളും',
      catAuto: 'ഓട്ടോ സ്റ്റാൻഡുകൾ',
      catBusStands: 'ബസ് സ്റ്റാൻഡുകൾ',
      catTrafficSignals: 'ട്രാഫിക് സിഗ്നലുകൾ',
      catHospitals: 'ആശുപത്രികൾ',
      catColleges: 'കോളേജുകൾ',
      saved: 'സേവ് ചെയ്തവ',
      recents: 'സമീപകാലം',
      yourContributions: 'നിങ്ങളുടെ സംഭാവനകൾ',
      locationSharing: 'ലൊക്കേഷൻ പങ്കിടൽ',
      yourTimeline: 'ടൈംലൈൻ',
      yourData: 'നിങ്ങളുടെ ഡാറ്റ',
      personalization: 'വ്യക്തിഗതമാക്കൽ',
      shareEmbed: 'മാപ്പ് പങ്കിടുക / എംബഡ്',
      printMap: 'പ്രിന്റ് / PDF',
      addMissingPlace: 'വിട്ടുപോയ സ്ഥലം / ഓട്ടോ സ്റ്റാൻഡ് ചേർക്കുക',
      editMap: 'മാപ്പ് എഡിറ്റ് ചെയ്യുക',
      tipsTricks: 'നുറുങ്ങുകൾ',
      getHelp: 'സഹായം',
      consumerInfo: 'ഉപഭോക്തൃ വിവരങ്ങൾ',
      languageLabel: 'ഭാഷ',
      searchSettings: 'തിരയൽ ക്രമീകരണങ്ങൾ',
      mapsHistory: 'മാപ്പ് ചരിത്രം',
      signOut: 'സൈൻ ഔട്ട്',
      busAuto: 'ബസ് + ഓട്ടോ',
      privateAuto: 'സ്വകാര്യ ഓട്ടോ',
      cabRoad: 'ക്യാബ് / റോഡ്',
      cabMode: 'ക്യാബ്',
      carMode: 'കാർ',
      bikeMode: 'ബൈക്ക്',
      walkMode: 'നടത്തം',
      driving: 'ഡ്രൈവിംഗ്',
      walking: 'നടത്തം',
      topMatch: 'മികച്ച പൊരുത്തം',
      nearbyHub: 'അടുത്തുള്ള ഹബ്',
      recentSearchesHeader: 'സമീപകാല തിരയലുകൾ',
      nearbyHubsHeader: 'അടുത്തുള്ള കേന്ദ്രങ്ങൾ',
      freeWalk: '₹0 • സൗജന്യം',
      estFuelCar: 'ഇന്ധനം · ~₹8/km',
      estFuelBike: 'ഇന്ധനം · ~₹2.5/km',
      walkPaceNote: '~55 kcal/km · 5 km/h വേഗം',
      originPlaceholder: 'തുടങ്ങുന്ന സ്ഥലം…',
      destPlaceholder: 'ലക്ഷ്യസ്ഥാനം…',
      findRoute: 'വഴി കണ്ടെത്തുക',
      clear: 'മായ്ക്കുക',
      corridorPresets: 'വേഗത്തിലുള്ള വഴികൾ',
      replayAudio: 'മലയാളം / ഇംഗ്ലീഷിൽ കേൾക്കുക',
      stopAudio: '⏹ നിർത്തുക',
      saveRoute: '⭐ സേവ്',
      shareWhatsapp: 'WhatsApp പങ്കിടുക',
      shareSms: '📲 SMS',
      simAlertBtn: '🔔 500മീ',
      downloadOfflinePack: 'ഓഫ്‌ലൈൻ പാക്ക് ഡൗൺലോഡ്',
      adminAuditLog: 'അഡ്മിൻ ഓഡിറ്റ് ലോഗ്',
      replayTour: 'ടൂർ വീണ്ടും കാണുക',
      alightAlert500m: 'നിങ്ങളുടെ സ്റ്റോപ്പിന് 500 മീറ്റർ അടുത്താണ്. ഇറങ്ങാൻ തയ്യാറാകൂ.',
      fareBreakdownTitle: 'യാത്രാക്കൂലി വിവരം',
      estimatedBadge: 'ഏകദേശം',
      gwNearestHospital: 'അടുത്തുള്ള ആശുപത്രി',
      start108: '108 ഇടനാഴി തുടങ്ങുക',
      resetLabel: 'റീസെറ്റ്',
      tabOverview: 'അവലോകനം',
      tabNearby: 'സമീപം',
      tabTransit: 'ഗതാഗതം',
      subAttractions: 'ആകർഷണങ്ങൾ',
      subFood: 'ഭക്ഷണം',
      exitStreetView: '✕ സ്ട്രീറ്റ് വ്യൂ അടയ്ക്കുക',
      svMoveBack: '⬇ പിന്നിലേക്ക്',
      svMoveForward: '⬆ മുന്നിലേക്ക്',
      busShort: 'ബസ്',
      autoShort: 'ഓട്ടോ',
      stepsTitle: 'വഴി നിർദ്ദേശങ്ങൾ',
      mapDetails: 'മാപ്പ് വിശദാംശങ്ങൾ',
      traffic: 'ട്രാഫിക്',
      biking: 'ബൈക്കിംഗ്',
      terrain: 'ഭൂപ്രകൃതി',
      streetView: 'സ്ട്രീറ്റ് വ്യൂ',
      alerts: 'അറിയിപ്പുകൾ',
      airQuality: 'വായു ഗുണനിലവാരം',
      greenwaveConsole: 'എമർജൻസി ഗ്രീൻ വേവ്',
      greenWaveBadge: '108 ഗ്രീൻ-വേവ്',
      mapTools: 'മാപ്പ് ടൂളുകൾ',
      travelTime: 'യാത്രാ സമയം',
      measure: 'അളക്കുക',
      mapType: 'മാപ്പ് തരം',
      defaultMap: 'ഡിഫോൾട്ട്',
      satellite: 'സാറ്റലൈറ്റ്',
      globeView: 'ഗ്ലോബ് കാഴ്ച',
      labels: 'ലേബലുകൾ',
      layers: 'ലെയറുകൾ',
      ctxSetStart: 'തുടക്കമായി സജ്ജമാക്കുക',
      ctxSetDest: 'ലക്ഷ്യമായി സജ്ജമാക്കുക',
      measureFromHere: 'ദൂരം അളക്കുക',
      ctxAddStand: 'ഇവിടെ ഓട്ടോ സ്റ്റാൻഡ് ചേർക്കുക',
      sheetCategory: 'വിഭാഗം',
      sheetCoords: 'കോർഡിനേറ്റുകൾ',
      sheetDistrict: 'ജില്ല',
      sheetSource: 'ഡാറ്റ ഉറവിടം',
      sheetDirections: 'ഇവിടേക്ക് വഴി',
      sheetClose: 'അടയ്ക്കുക',
      guestMode: 'ഗസ്റ്റ് മോഡ്',
      signedInAs: 'സൈൻ ഇൻ ചെയ്തത്',
      useGps: 'എന്റെ ലൊക്കേഷൻ',
      chooseOnMap: 'മാപ്പിൽ തിരഞ്ഞെടുക്കുക',
      yourCurrentLocation: 'കൃത്യമായ GPS',
      tapAnywhereOnMap: 'മാപ്പിൽ എവിടെയും ടാപ്പ് ചെയ്യുക',
      recent: 'സമീപകാലം',
      searching: 'തിരയുന്നു…',
      routeLoading: 'മികച്ച വഴി തേടുന്നു…',
      routeError: 'വഴി കണ്ടെത്താനായില്ല. വീണ്ടും ശ്രമിക്കുക.',
      pickDestination: 'ആദ്യം ലക്ഷ്യസ്ഥാനം തിരഞ്ഞെടുക്കുക',
      showingRoadRoute: 'നേരിട്ടുള്ള റോഡ് വഴി കാണിക്കുന്നു',
      eveningCutoff: 'വൈകുന്നേരം അവസാന സർവീസ് 19:30',
      minShort: 'മിനി',
      stepsLabel: 'ഘട്ടങ്ങൾ',
      availableOptions: 'ഗതാഗത ഓപ്ഷനുകൾ',
      modeDirections: 'ദിശകൾ',
      signInToSave: 'വഴി സേവ് ചെയ്യാൻ Google-ൽ സൈൻ ഇൻ ചെയ്യുക.',
      toastRouteSaved: 'വഴി സേവ് ചെയ്തു',
      toastSignedIn: '{{email}} ആയി സൈൻ ഇൻ ചെയ്തു',
      toastSignedOut: 'സൈൻ ഔട്ട് ചെയ്തു',
      gpsUnavailable: 'ഈ ബ്രൗസറിൽ GPS ലഭ്യമല്ല',
      gpsDenied: 'ലൊക്കേഷൻ അനുമതി നിരസിച്ചു',
      signalSimulated: 'സിമുലേറ്റഡ് സിഗ്നൽ',
      signalStatic: 'സ്റ്റാറ്റിക് OSM സ്ഥാനം'
    },
    mr: {
      searchPlaceholder: 'बस स्टँड, ऑटो स्टँड, ठिकाण शोधा...',
      askVaaniMarg: 'VaaniMarg ला विचारा',
      modeTransit: 'वाहतूक',
      catAll: 'सर्व ठिकाणे',
      catAuto: 'ऑटो स्टँड',
      catBusStands: 'बस स्टँड',
      catTrafficSignals: 'ट्रॅफिक सिग्नल',
      catHospitals: 'रुग्णालये',
      catColleges: 'महाविद्यालये',
      saved: 'जतन केलेले',
      recents: 'अलीकडील',
      yourContributions: 'तुमचे योगदान',
      locationSharing: 'स्थान शेअरिंग',
      yourTimeline: 'तुमची टाइमलाइन',
      yourData: 'तुमचा डेटा',
      personalization: 'वैयक्तिकरण',
      shareEmbed: 'नकाशा शेअर / एम्बेड',
      printMap: 'प्रिंट / PDF',
      addMissingPlace: 'राहिलेले ठिकाण / ऑटो स्टँड जोडा',
      editMap: 'नकाशा संपादित करा',
      tipsTricks: 'टिप्स',
      getHelp: 'मदत',
      consumerInfo: 'ग्राहक माहिती',
      languageLabel: 'भाषा',
      searchSettings: 'शोध सेटिंग्ज',
      mapsHistory: 'नकाशा इतिहास',
      signOut: 'साइन आउट',
      busAuto: 'बस + ऑटो',
      privateAuto: 'खाजगी ऑटो',
      cabRoad: 'कॅब / रस्ता',
      cabMode: 'कॅब',
      carMode: 'कार',
      bikeMode: 'बाइक',
      walkMode: 'चालणे',
      driving: 'ड्रायव्हिंग',
      walking: 'चालणे',
      topMatch: 'सर्वोत्तम जुळणी',
      nearbyHub: 'जवळचे केंद्र',
      recentSearchesHeader: 'अलीकडील शोध',
      nearbyHubsHeader: 'जवळची केंद्रे आणि ठिकाणे',
      freeWalk: '₹0 • मोफत',
      estFuelCar: 'अंदाजे इंधन · ~₹8/km',
      estFuelBike: 'अंदाजे इंधन · ~₹2.5/km',
      walkPaceNote: '~55 kcal/km · 5 km/h वेग',
      originPlaceholder: 'सुरुवातीचे ठिकाण…',
      destPlaceholder: 'गंतव्यस्थान…',
      findRoute: 'मार्ग शोधा',
      clear: 'साफ करा',
      corridorPresets: 'जलद मार्ग',
      replayAudio: 'मराठी / इंग्रजीत ऐका',
      stopAudio: '⏹ थांबवा',
      saveRoute: '⭐ जतन करा',
      shareWhatsapp: 'WhatsApp वर शेअर',
      shareSms: '📲 SMS',
      simAlertBtn: '🔔 500मी',
      downloadOfflinePack: 'ऑफलाइन पॅक डाउनलोड',
      adminAuditLog: 'प्रशासक ऑडिट लॉग',
      replayTour: 'टूर पुन्हा पहा',
      alightAlert500m: 'तुम्ही तुमच्या थांब्यापासून 500 मीटरच्या आत आहात. उतरण्याची तयारी करा.',
      fareBreakdownTitle: 'भाडे तपशील',
      estimatedBadge: 'अंदाजे',
      gwNearestHospital: 'सध्याच्या दृश्यातील जवळचे रुग्णालय',
      start108: '108 कॉरिडॉर सुरू करा',
      resetLabel: 'रीसेट',
      tabOverview: 'सारांश',
      tabNearby: 'जवळपास',
      tabTransit: 'वाहतूक',
      subAttractions: 'आकर्षण',
      subFood: 'जेवण',
      exitStreetView: '✕ स्ट्रीट व्ह्यू बंद करा',
      svMoveBack: '⬇ मागे जा',
      svMoveForward: '⬆ पुढे जा',
      busShort: 'बस',
      autoShort: 'ऑटो',
      stepsTitle: 'टप्प्याटप्प्याने मार्गदर्शन',
      mapDetails: 'नकाशा तपशील',
      traffic: 'ट्रॅफिक',
      biking: 'सायकल',
      terrain: 'भूप्रदेश',
      streetView: 'स्ट्रीट व्ह्यू',
      alerts: 'सूचना',
      airQuality: 'हवेची गुणवत्ता',
      greenwaveConsole: 'आपत्कालीन ग्रीन वेव्ह',
      greenWaveBadge: '108 ग्रीन-वेव्ह',
      mapTools: 'नकाशा साधने',
      travelTime: 'प्रवास वेळ',
      measure: 'मोजा',
      mapType: 'नकाशा प्रकार',
      defaultMap: 'डीफॉल्ट',
      satellite: 'उपग्रह',
      globeView: 'ग्लोब दृश्य',
      labels: 'लेबले',
      layers: 'स्तर',
      ctxSetStart: 'सुरुवात म्हणून सेट करा',
      ctxSetDest: 'गंतव्य म्हणून सेट करा',
      measureFromHere: 'अंतर मोजा',
      ctxAddStand: 'येथे ऑटो स्टँड जोडा',
      sheetCategory: 'प्रकार',
      sheetCoords: 'निर्देशांक',
      sheetDistrict: 'जिल्हा',
      sheetSource: 'डेटा स्रोत',
      sheetDirections: 'येथे दिशा',
      sheetClose: 'बंद करा',
      guestMode: 'अतिथी मोड',
      signedInAs: 'साइन इन केलेले',
      useGps: 'माझे स्थान',
      chooseOnMap: 'नकाशावर निवडा',
      yourCurrentLocation: 'अचूक GPS',
      tapAnywhereOnMap: 'नकाशावर कुठेही टॅप करा',
      recent: 'अलीकडील',
      searching: 'शोधत आहे…',
      routeLoading: 'सर्वोत्तम मार्ग शोधत आहे…',
      routeError: 'मार्ग सापडला नाही. पुन्हा प्रयत्न करा.',
      pickDestination: 'प्रथम गंतव्यस्थान निवडा',
      showingRoadRoute: 'थेट रस्ता मार्ग दाखवत आहे',
      eveningCutoff: 'संध्याकाळची शेवटची सेवा 19:30',
      minShort: 'मि',
      stepsLabel: 'टप्पे',
      availableOptions: 'वाहतूक पर्याय',
      modeDirections: 'दिशा',
      signInToSave: 'मार्ग जतन करण्यासाठी Google ने साइन इन करा.',
      toastRouteSaved: 'मार्ग जतन केला',
      toastSignedIn: '{{email}} म्हणून साइन इन',
      toastSignedOut: 'साइन आउट झाले',
      gpsUnavailable: 'या ब्राउझरमध्ये GPS उपलब्ध नाही',
      gpsDenied: 'स्थान परवानगी नाकारली',
      signalSimulated: 'सिम्युलेटेड सिग्नल',
      signalStatic: 'स्थिर OSM स्थान'
    },
    bn: {
      searchPlaceholder: 'বাস স্ট্যান্ড, অটো স্ট্যান্ড, স্থান খুঁজুন...',
      askVaaniMarg: 'VaaniMarg-কে জিজ্ঞাসা করুন',
      modeTransit: 'পরিবহন',
      catAll: 'সব স্থান',
      catAuto: 'অটো স্ট্যান্ড',
      catBusStands: 'বাস স্ট্যান্ড',
      catTrafficSignals: 'ট্র্যাফিক সিগন্যাল',
      catHospitals: 'হাসপাতাল',
      catColleges: 'কলেজ',
      saved: 'সংরক্ষিত',
      recents: 'সাম্প্রতিক',
      yourContributions: 'আপনার অবদান',
      locationSharing: 'লোকেশন শেয়ারিং',
      yourTimeline: 'আপনার টাইমলাইন',
      yourData: 'আপনার ডেটা',
      personalization: 'পার্সোনালাইজেশন',
      shareEmbed: 'মানচিত্র শেয়ার / এম্বেড',
      printMap: 'প্রিন্ট / PDF',
      addMissingPlace: 'বাদ পড়া স্থান / অটো স্ট্যান্ড যোগ করুন',
      editMap: 'মানচিত্র সম্পাদনা',
      tipsTricks: 'টিপস',
      getHelp: 'সাহায্য',
      consumerInfo: 'গ্রাহক তথ্য',
      languageLabel: 'ভাষা',
      searchSettings: 'অনুসন্ধান সেটিংস',
      mapsHistory: 'মানচিত্র ইতিহাস',
      signOut: 'সাইন আউট',
      busAuto: 'বাস + অটো',
      privateAuto: 'ব্যক্তিগত অটো',
      cabRoad: 'ক্যাব / রাস্তা',
      cabMode: 'ক্যাব',
      carMode: 'গাড়ি',
      bikeMode: 'বাইক',
      walkMode: 'হাঁটা',
      driving: 'ড্রাইভিং',
      walking: 'হাঁটা',
      topMatch: 'সেরা মিল',
      nearbyHub: 'কাছাকাছি কেন্দ্র',
      recentSearchesHeader: 'সাম্প্রতিক অনুসন্ধান',
      nearbyHubsHeader: 'কাছাকাছি কেন্দ্র ও স্থান',
      freeWalk: '₹0 • বিনামূল্যে',
      estFuelCar: 'আনুমানিক জ্বালানি · ~₹8/km',
      estFuelBike: 'আনুমানিক জ্বালানি · ~₹2.5/km',
      walkPaceNote: '~55 kcal/km · 5 km/h গতি',
      originPlaceholder: 'শুরুর স্থান…',
      destPlaceholder: 'গন্তব্য…',
      findRoute: 'পথ খুঁজুন',
      clear: 'মুছুন',
      corridorPresets: 'দ্রুত রুট',
      replayAudio: 'বাংলা / ইংরেজিতে শুনুন',
      stopAudio: '⏹ থামান',
      saveRoute: '⭐ সংরক্ষণ',
      shareWhatsapp: 'WhatsApp-এ শেয়ার',
      shareSms: '📲 SMS',
      simAlertBtn: '🔔 500মি',
      downloadOfflinePack: 'অফলাইন প্যাক ডাউনলোড',
      adminAuditLog: 'অ্যাডমিন অডিট লগ',
      replayTour: 'ট্যুর পুনরায় দেখুন',
      alightAlert500m: 'আপনি আপনার স্টপের 500 মিটারের মধ্যে আছেন। নামার জন্য প্রস্তুত হন।',
      fareBreakdownTitle: 'ভাড়ার বিবরণ',
      estimatedBadge: 'আনুমানিক',
      gwNearestHospital: 'বর্তমান দৃশ্যে নিকটতম হাসপাতাল',
      start108: '108 করিডোর শুরু করুন',
      resetLabel: 'রিসেট',
      tabOverview: 'সারসংক্ষেপ',
      tabNearby: 'কাছাকাছি',
      tabTransit: 'পরিবহন',
      subAttractions: 'দর্শনীয়',
      subFood: 'খাবার',
      exitStreetView: '✕ স্ট্রিট ভিউ বন্ধ করুন',
      svMoveBack: '⬇ পিছনে যান',
      svMoveForward: '⬆ সামনে যান',
      busShort: 'বাস',
      autoShort: 'অটো',
      stepsTitle: 'ধাপে ধাপে নির্দেশনা',
      mapDetails: 'মানচিত্রের বিবরণ',
      traffic: 'ট্র্যাফিক',
      biking: 'বাইকিং',
      terrain: 'ভূপ্রকৃতি',
      streetView: 'স্ট্রিট ভিউ',
      alerts: 'সতর্কতা',
      airQuality: 'বায়ুর মান',
      greenwaveConsole: 'জরুরি গ্রিন ওয়েভ',
      greenWaveBadge: '108 গ্রিন-ওয়েভ',
      mapTools: 'মানচিত্র টুলস',
      travelTime: 'ভ্রমণ সময়',
      measure: 'মাপুন',
      mapType: 'মানচিত্রের ধরন',
      defaultMap: 'ডিফল্ট',
      satellite: 'স্যাটেলাইট',
      globeView: 'গ্লোব ভিউ',
      labels: 'লেবেল',
      layers: 'লেয়ার',
      ctxSetStart: 'শুরু হিসেবে সেট করুন',
      ctxSetDest: 'গন্তব্য হিসেবে সেট করুন',
      measureFromHere: 'দূরত্ব মাপুন',
      ctxAddStand: 'এখানে অটো স্ট্যান্ড যোগ করুন',
      sheetCategory: 'বিভাগ',
      sheetCoords: 'স্থানাঙ্ক',
      sheetDistrict: 'জেলা',
      sheetSource: 'ডেটা উৎস',
      sheetDirections: 'এখানে দিকনির্দেশ',
      sheetClose: 'বন্ধ করুন',
      guestMode: 'অতিথি মোড',
      signedInAs: 'সাইন ইন করা',
      useGps: 'আমার অবস্থান',
      chooseOnMap: 'মানচিত্রে নির্বাচন করুন',
      yourCurrentLocation: 'সঠিক GPS',
      tapAnywhereOnMap: 'মানচিত্রে যেকোনো জায়গায় ট্যাপ করুন',
      recent: 'সাম্প্রতিক',
      searching: 'খোঁজা হচ্ছে…',
      routeLoading: 'সেরা পথ খোঁজা হচ্ছে…',
      routeError: 'পথ পাওয়া যায়নি। আবার চেষ্টা করুন।',
      pickDestination: 'প্রথমে গন্তব্য নির্বাচন করুন',
      showingRoadRoute: 'সরাসরি সড়ক পথ দেখানো হচ্ছে',
      eveningCutoff: 'সন্ধ্যার শেষ পরিষেবা 19:30',
      minShort: 'মি',
      stepsLabel: 'ধাপ',
      availableOptions: 'পরিবহন বিকল্প',
      modeDirections: 'দিকনির্দেশ',
      signInToSave: 'রুট সংরক্ষণ করতে Google দিয়ে সাইন ইন করুন।',
      toastRouteSaved: 'রুট সংরক্ষিত হয়েছে',
      toastSignedIn: '{{email}} হিসেবে সাইন ইন',
      toastSignedOut: 'সাইন আউট হয়েছে',
      gpsUnavailable: 'এই ব্রাউজারে GPS উপলব্ধ নয়',
      gpsDenied: 'লোকেশন অনুমতি প্রত্যাখ্যাত',
      signalSimulated: 'সিমুলেটেড সিগন্যাল',
      signalStatic: 'স্ট্যাটিক OSM অবস্থান'
    },
    gu: {
      searchPlaceholder: 'બસ સ્ટેન્ડ, ઓટો સ્ટેન્ડ, સ્થળ શોધો...',
      askVaaniMarg: 'VaaniMarg ને પૂછો',
      modeTransit: 'પરિવહન',
      catAll: 'બધા સ્થળો',
      catAuto: 'ઓટો સ્ટેન્ડ',
      catBusStands: 'બસ સ્ટેન્ડ',
      catTrafficSignals: 'ટ્રાફિક સિગ્નલ',
      catHospitals: 'હોસ્પિટલો',
      catColleges: 'કોલેજો',
      saved: 'સાચવેલ',
      recents: 'તાજેતરના',
      yourContributions: 'તમારું યોગદાન',
      locationSharing: 'સ્થાન શેરિંગ',
      yourTimeline: 'તમારી ટાઇમલાઇન',
      yourData: 'તમારો ડેટા',
      personalization: 'વ્યક્તિગતકરણ',
      shareEmbed: 'નકશો શેર / એમ્બેડ',
      printMap: 'પ્રિન્ટ / PDF',
      addMissingPlace: 'બાકી સ્થળ / ઓટો સ્ટેન્ડ ઉમેરો',
      editMap: 'નકશો સંપાદિત કરો',
      tipsTricks: 'ટિપ્સ',
      getHelp: 'મદદ',
      consumerInfo: 'ગ્રાહક માહિતી',
      languageLabel: 'ભાષા',
      searchSettings: 'શોધ સેટિંગ્સ',
      mapsHistory: 'નકશા ઇતિહાસ',
      signOut: 'સાઇન આઉટ',
      busAuto: 'બસ + ઓટો',
      privateAuto: 'ખાનગી ઓટો',
      cabRoad: 'કેબ / રોડ',
      cabMode: 'કેબ',
      carMode: 'કાર',
      bikeMode: 'બાઇક',
      walkMode: 'ચાલવું',
      driving: 'ડ્રાઇવિંગ',
      walking: 'ચાલવું',
      topMatch: 'શ્રેષ્ઠ મેળ',
      nearbyHub: 'નજીકનું કેન્દ્ર',
      recentSearchesHeader: 'તાજેતરની શોધ',
      nearbyHubsHeader: 'નજીકના કેન્દ્રો અને સ્થળો',
      freeWalk: '₹0 • મફત',
      estFuelCar: 'અંદાજિત ઇંધણ · ~₹8/km',
      estFuelBike: 'અંદાજિત ઇંધણ · ~₹2.5/km',
      walkPaceNote: '~55 kcal/km · 5 km/h ગતિ',
      originPlaceholder: 'શરૂઆતનું સ્થળ…',
      destPlaceholder: 'ગંતવ્ય…',
      findRoute: 'માર્ગ શોધો',
      clear: 'સાફ કરો',
      corridorPresets: 'ઝડપી માર્ગો',
      replayAudio: 'ગુજરાતી / અંગ્રેજીમાં સાંભળો',
      stopAudio: '⏹ રોકો',
      saveRoute: '⭐ સાચવો',
      shareWhatsapp: 'WhatsApp પર શેર',
      shareSms: '📲 SMS',
      simAlertBtn: '🔔 500મી',
      downloadOfflinePack: 'ઓફલાઇન પેક ડાઉનલોડ',
      adminAuditLog: 'એડમિન ઓડિટ લોગ',
      replayTour: 'ટૂર ફરી જુઓ',
      alightAlert500m: 'તમે તમારા સ્ટોપથી 500 મીટરની અંદર છો. ઉતરવા તૈયાર રહો.',
      fareBreakdownTitle: 'ભાડાની વિગત',
      estimatedBadge: 'અંદાજિત',
      gwNearestHospital: 'નજીકની હોસ્પિટલ',
      start108: '108 કોરિડોર શરૂ કરો',
      resetLabel: 'રીસેટ',
      tabOverview: 'સારાંશ',
      tabNearby: 'નજીકમાં',
      tabTransit: 'પરિવહન',
      subAttractions: 'આકર્ષણો',
      subFood: 'ભોજન',
      exitStreetView: '✕ સ્ટ્રીટ વ્યૂ બંધ કરો',
      svMoveBack: '⬇ પાછળ જાઓ',
      svMoveForward: '⬆ આગળ જાઓ',
      busShort: 'બસ',
      autoShort: 'ઓટો',
      stepsTitle: 'પગલું-દર-પગલું માર્ગદર્શન',
      mapDetails: 'નકશા વિગતો',
      traffic: 'ટ્રાફિક',
      biking: 'બાઇકિંગ',
      terrain: 'ભૂપ્રદેશ',
      streetView: 'સ્ટ્રીટ વ્યૂ',
      alerts: 'ચેતવણીઓ',
      airQuality: 'હવાની ગુણવત્તા',
      greenwaveConsole: 'કટોકટી ગ્રીન વેવ',
      greenWaveBadge: '108 ગ્રીન-વેવ',
      mapTools: 'નકશા સાધનો',
      travelTime: 'મુસાફરી સમય',
      measure: 'માપો',
      mapType: 'નકશા પ્રકાર',
      defaultMap: 'ડિફોલ્ટ',
      satellite: 'સેટેલાઇટ',
      globeView: 'ગ્લોબ વ્યૂ',
      labels: 'લેબલ્સ',
      layers: 'સ્તરો',
      ctxSetStart: 'શરૂઆત તરીકે સેટ કરો',
      ctxSetDest: 'ગંતવ્ય તરીકે સેટ કરો',
      measureFromHere: 'અંતર માપો',
      ctxAddStand: 'અહીં ઓટો સ્ટેન્ડ ઉમેરો',
      sheetCategory: 'શ્રેણી',
      sheetCoords: 'કોઓર્ડિનેટ્સ',
      sheetDistrict: 'જિલ્લો',
      sheetSource: 'ડેટા સ્ત્રોત',
      sheetDirections: 'અહીં દિશાઓ',
      sheetClose: 'બંધ કરો',
      guestMode: 'અતિથિ મોડ',
      signedInAs: 'સાઇન ઇન કરેલ',
      useGps: 'મારું સ્થાન',
      chooseOnMap: 'નકશા પર પસંદ કરો',
      yourCurrentLocation: 'સચોટ GPS',
      tapAnywhereOnMap: 'નકશા પર ગમે ત્યાં ટેપ કરો',
      recent: 'તાજેતરનું',
      searching: 'શોધી રહ્યું છે…',
      routeLoading: 'શ્રેષ્ઠ માર્ગ શોધી રહ્યું છે…',
      routeError: 'માર્ગ મળ્યો નહીં. ફરી પ્રયાસ કરો.',
      pickDestination: 'પહેલા ગંતવ્ય પસંદ કરો',
      showingRoadRoute: 'સીધો રસ્તો બતાવી રહ્યું છે',
      eveningCutoff: 'સાંજની છેલ્લી સેવા 19:30',
      minShort: 'મિ',
      stepsLabel: 'પગલાં',
      availableOptions: 'પરિવહન વિકલ્પો',
      modeDirections: 'દિશાઓ',
      signInToSave: 'માર્ગ સાચવવા Google થી સાઇન ઇન કરો.',
      toastRouteSaved: 'માર્ગ સાચવ્યો',
      toastSignedIn: '{{email}} તરીકે સાઇન ઇન',
      toastSignedOut: 'સાઇન આઉટ થયું',
      gpsUnavailable: 'આ બ્રાઉઝરમાં GPS ઉપલબ્ધ નથી',
      gpsDenied: 'સ્થાન પરવાનગી નકારી',
      signalSimulated: 'સિમ્યુલેટેડ સિગ્નલ',
      signalStatic: 'સ્થિર OSM સ્થાન'
    },
    pa: {
      searchPlaceholder: 'ਬੱਸ ਸਟੈਂਡ, ਆਟੋ ਸਟੈਂਡ, ਥਾਂ ਖੋਜੋ...',
      askVaaniMarg: 'VaaniMarg ਨੂੰ ਪੁੱਛੋ',
      modeTransit: 'ਆਵਾਜਾਈ',
      catAll: 'ਸਾਰੀਆਂ ਥਾਵਾਂ',
      catAuto: 'ਆਟੋ ਸਟੈਂਡ',
      catBusStands: 'ਬੱਸ ਸਟੈਂਡ',
      catTrafficSignals: 'ਟ੍ਰੈਫਿਕ ਸਿਗਨਲ',
      catHospitals: 'ਹਸਪਤਾਲ',
      catColleges: 'ਕਾਲਜ',
      saved: 'ਸੰਭਾਲੇ',
      recents: 'ਹਾਲੀਆ',
      yourContributions: 'ਤੁਹਾਡਾ ਯੋਗਦਾਨ',
      locationSharing: 'ਟਿਕਾਣਾ ਸਾਂਝਾਕਰਨ',
      yourTimeline: 'ਤੁਹਾਡੀ ਟਾਈਮਲਾਈਨ',
      yourData: 'ਤੁਹਾਡਾ ਡਾਟਾ',
      personalization: 'ਨਿੱਜੀਕਰਨ',
      shareEmbed: 'ਨਕਸ਼ਾ ਸਾਂਝਾ / ਏਮਬੈੱਡ',
      printMap: 'ਪ੍ਰਿੰਟ / PDF',
      addMissingPlace: 'ਗੁੰਮ ਥਾਂ / ਆਟੋ ਸਟੈਂਡ ਸ਼ਾਮਲ ਕਰੋ',
      editMap: 'ਨਕਸ਼ਾ ਸੋਧੋ',
      tipsTricks: 'ਸੁਝਾਅ',
      getHelp: 'ਮਦਦ',
      consumerInfo: 'ਖਪਤਕਾਰ ਜਾਣਕਾਰੀ',
      languageLabel: 'ਭਾਸ਼ਾ',
      searchSettings: 'ਖੋਜ ਸੈਟਿੰਗਾਂ',
      mapsHistory: 'ਨਕਸ਼ਾ ਇਤਿਹਾਸ',
      signOut: 'ਸਾਈਨ ਆਊਟ',
      busAuto: 'ਬੱਸ + ਆਟੋ',
      privateAuto: 'ਨਿੱਜੀ ਆਟੋ',
      cabRoad: 'ਕੈਬ / ਸੜਕ',
      cabMode: 'ਕੈਬ',
      carMode: 'ਕਾਰ',
      bikeMode: 'ਬਾਈਕ',
      walkMode: 'ਪੈਦਲ',
      driving: 'ਡਰਾਈਵਿੰਗ',
      walking: 'ਪੈਦਲ',
      topMatch: 'ਸਭ ਤੋਂ ਵਧੀਆ ਮੇਲ',
      nearbyHub: 'ਨੇੜਲਾ ਕੇਂਦਰ',
      recentSearchesHeader: 'ਹਾਲੀਆ ਖੋਜਾਂ',
      nearbyHubsHeader: 'ਨੇੜਲੇ ਕੇਂਦਰ ਅਤੇ ਥਾਵਾਂ',
      freeWalk: '₹0 • ਮੁਫ਼ਤ',
      estFuelCar: 'ਅੰਦਾਜ਼ਨ ਬਾਲਣ · ~₹8/km',
      estFuelBike: 'ਅੰਦਾਜ਼ਨ ਬਾਲਣ · ~₹2.5/km',
      walkPaceNote: '~55 kcal/km · 5 km/h ਗਤੀ',
      originPlaceholder: 'ਸ਼ੁਰੂਆਤੀ ਥਾਂ…',
      destPlaceholder: 'ਮੰਜ਼ਿਲ…',
      findRoute: 'ਰਸਤਾ ਲੱਭੋ',
      clear: 'ਸਾਫ਼ ਕਰੋ',
      corridorPresets: 'ਤੇਜ਼ ਰਸਤੇ',
      replayAudio: 'ਪੰਜਾਬੀ / ਅੰਗਰੇਜ਼ੀ ਵਿੱਚ ਸੁਣੋ',
      stopAudio: '⏹ ਰੋਕੋ',
      saveRoute: '⭐ ਸੰਭਾਲੋ',
      shareWhatsapp: 'WhatsApp ਤੇ ਸਾਂਝਾ',
      shareSms: '📲 SMS',
      simAlertBtn: '🔔 500ਮੀ',
      downloadOfflinePack: 'ਆਫ਼ਲਾਈਨ ਪੈਕ ਡਾਊਨਲੋਡ',
      adminAuditLog: 'ਐਡਮਿਨ ਆਡਿਟ ਲੌਗ',
      replayTour: 'ਟੂਰ ਦੁਬਾਰਾ ਦੇਖੋ',
      alightAlert500m: 'ਤੁਸੀਂ ਆਪਣੇ ਸਟਾਪ ਤੋਂ 500 ਮੀਟਰ ਦੇ ਅੰਦਰ ਹੋ। ਉਤਰਨ ਲਈ ਤਿਆਰ ਰਹੋ।',
      fareBreakdownTitle: 'ਕਿਰਾਏ ਦਾ ਵੇਰਵਾ',
      estimatedBadge: 'ਅੰਦਾਜ਼ਨ',
      gwNearestHospital: 'ਨੇੜਲਾ ਹਸਪਤਾਲ',
      start108: '108 ਕੋਰੀਡੋਰ ਸ਼ੁਰੂ ਕਰੋ',
      resetLabel: 'ਰੀਸੈੱਟ',
      tabOverview: 'ਸੰਖੇਪ',
      tabNearby: 'ਨੇੜੇ',
      tabTransit: 'ਆਵਾਜਾਈ',
      subAttractions: 'ਆਕਰਸ਼ਣ',
      subFood: 'ਭੋਜਨ',
      exitStreetView: '✕ ਸਟ੍ਰੀਟ ਵਿਊ ਬੰਦ ਕਰੋ',
      svMoveBack: '⬇ ਪਿੱਛੇ ਜਾਓ',
      svMoveForward: '⬆ ਅੱਗੇ ਜਾਓ',
      busShort: 'ਬੱਸ',
      autoShort: 'ਆਟੋ',
      stepsTitle: 'ਕਦਮ-ਦਰ-ਕਦਮ ਹਦਾਇਤਾਂ',
      mapDetails: 'ਨਕਸ਼ਾ ਵੇਰਵੇ',
      traffic: 'ਟ੍ਰੈਫਿਕ',
      biking: 'ਬਾਈਕਿੰਗ',
      terrain: 'ਭੂ-ਦ੍ਰਿਸ਼',
      streetView: 'ਸਟ੍ਰੀਟ ਵਿਊ',
      alerts: 'ਚੇਤਾਵਨੀਆਂ',
      airQuality: 'ਹਵਾ ਦੀ ਗੁਣਵੱਤਾ',
      greenwaveConsole: 'ਐਮਰਜੈਂਸੀ ਗ੍ਰੀਨ ਵੇਵ',
      greenWaveBadge: '108 ਗ੍ਰੀਨ-ਵੇਵ',
      mapTools: 'ਨਕਸ਼ਾ ਟੂਲ',
      travelTime: 'ਯਾਤਰਾ ਸਮਾਂ',
      measure: 'ਮਾਪੋ',
      mapType: 'ਨਕਸ਼ਾ ਕਿਸਮ',
      defaultMap: 'ਡਿਫਾਲਟ',
      satellite: 'ਸੈਟੇਲਾਈਟ',
      globeView: 'ਗਲੋਬ ਵਿਊ',
      labels: 'ਲੇਬਲ',
      layers: 'ਪਰਤਾਂ',
      ctxSetStart: 'ਸ਼ੁਰੂਆਤ ਵਜੋਂ ਸੈੱਟ ਕਰੋ',
      ctxSetDest: 'ਮੰਜ਼ਿਲ ਵਜੋਂ ਸੈੱਟ ਕਰੋ',
      measureFromHere: 'ਦੂਰੀ ਮਾਪੋ',
      ctxAddStand: 'ਇੱਥੇ ਆਟੋ ਸਟੈਂਡ ਸ਼ਾਮਲ ਕਰੋ',
      sheetCategory: 'ਸ਼੍ਰੇਣੀ',
      sheetCoords: 'ਨਿਰਦੇਸ਼ਾਂਕ',
      sheetDistrict: 'ਜ਼ਿਲ੍ਹਾ',
      sheetSource: 'ਡਾਟਾ ਸਰੋਤ',
      sheetDirections: 'ਇੱਥੇ ਦਿਸ਼ਾਵਾਂ',
      sheetClose: 'ਬੰਦ ਕਰੋ',
      guestMode: 'ਮਹਿਮਾਨ ਮੋਡ',
      signedInAs: 'ਸਾਈਨ ਇਨ',
      useGps: 'ਮੇਰਾ ਟਿਕਾਣਾ',
      chooseOnMap: 'ਨਕਸ਼ੇ ਤੇ ਚੁਣੋ',
      yourCurrentLocation: 'ਸਹੀ GPS',
      tapAnywhereOnMap: 'ਨਕਸ਼ੇ ਤੇ ਕਿਤੇ ਵੀ ਟੈਪ ਕਰੋ',
      recent: 'ਹਾਲੀਆ',
      searching: 'ਖੋਜ ਰਿਹਾ ਹੈ…',
      routeLoading: 'ਸਭ ਤੋਂ ਵਧੀਆ ਰਸਤਾ ਲੱਭ ਰਿਹਾ ਹੈ…',
      routeError: 'ਰਸਤਾ ਨਹੀਂ ਮਿਲਿਆ। ਦੁਬਾਰਾ ਕੋਸ਼ਿਸ਼ ਕਰੋ।',
      pickDestination: 'ਪਹਿਲਾਂ ਮੰਜ਼ਿਲ ਚੁਣੋ',
      showingRoadRoute: 'ਸਿੱਧਾ ਸੜਕ ਰਸਤਾ ਦਿਖਾ ਰਿਹਾ ਹੈ',
      eveningCutoff: 'ਸ਼ਾਮ ਦੀ ਆਖਰੀ ਸੇਵਾ 19:30',
      minShort: 'ਮਿੰਟ',
      stepsLabel: 'ਕਦਮ',
      availableOptions: 'ਆਵਾਜਾਈ ਵਿਕਲਪ',
      modeDirections: 'ਦਿਸ਼ਾਵਾਂ',
      signInToSave: 'ਰਸਤੇ ਸੰਭਾਲਣ ਲਈ Google ਨਾਲ ਸਾਈਨ ਇਨ ਕਰੋ।',
      toastRouteSaved: 'ਰਸਤਾ ਸੰਭਾਲਿਆ ਗਿਆ',
      toastSignedIn: '{{email}} ਵਜੋਂ ਸਾਈਨ ਇਨ',
      toastSignedOut: 'ਸਾਈਨ ਆਊਟ ਹੋ ਗਿਆ',
      gpsUnavailable: 'ਇਸ ਬ੍ਰਾਊਜ਼ਰ ਵਿੱਚ GPS ਉਪਲਬਧ ਨਹੀਂ',
      gpsDenied: 'ਟਿਕਾਣਾ ਇਜਾਜ਼ਤ ਨਕਾਰੀ ਗਈ',
      signalSimulated: 'ਸਿਮੂਲੇਟਿਡ ਸਿਗਨਲ',
      signalStatic: 'ਸਥਿਰ OSM ਟਿਕਾਣਾ'
    },
    ur: {
      searchPlaceholder: 'بس اسٹینڈ، آٹو اسٹینڈ، مقام تلاش کریں...',
      askVaaniMarg: 'VaaniMarg سے پوچھیں',
      modeTransit: 'ٹرانزٹ',
      catAll: 'تمام مقامات',
      catAuto: 'آٹو اسٹینڈز',
      catBusStands: 'بس اسٹینڈز',
      catTrafficSignals: 'ٹریفک سگنلز',
      catHospitals: 'ہسپتال',
      catColleges: 'کالجز',
      saved: 'محفوظ شدہ',
      recents: 'حالیہ',
      yourContributions: 'آپ کا تعاون',
      locationSharing: 'مقام کا اشتراک',
      yourTimeline: 'آپ کی ٹائم لائن',
      yourData: 'آپ کا ڈیٹا',
      personalization: 'ذاتی نوعیت',
      shareEmbed: 'نقشہ شیئر / ایمبیڈ',
      printMap: 'پرنٹ / PDF',
      addMissingPlace: 'غائب مقام / آٹو اسٹینڈ شامل کریں',
      editMap: 'نقشہ ترمیم کریں',
      tipsTricks: 'تجاویز',
      getHelp: 'مدد',
      consumerInfo: 'صارف کی معلومات',
      languageLabel: 'زبان',
      searchSettings: 'تلاش کی ترتیبات',
      mapsHistory: 'نقشے کی تاریخ',
      signOut: 'سائن آؤٹ',
      busAuto: 'بس + آٹو',
      privateAuto: 'نجی آٹو',
      cabRoad: 'کیب / سڑک',
      cabMode: 'کیب',
      carMode: 'کار',
      bikeMode: 'بائیک',
      walkMode: 'پیدل',
      driving: 'ڈرائیونگ',
      walking: 'پیدل',
      topMatch: 'بہترین مطابقت',
      nearbyHub: 'قریبی مرکز',
      recentSearchesHeader: 'حالیہ تلاش',
      nearbyHubsHeader: 'قریبی مراکز اور مقامات',
      freeWalk: '₹0 • مفت',
      estFuelCar: 'تخمینی ایندھن · ~₹8/km',
      estFuelBike: 'تخمینی ایندھن · ~₹2.5/km',
      walkPaceNote: '~55 kcal/km · 5 km/h رفتار',
      originPlaceholder: 'شروع کا مقام…',
      destPlaceholder: 'منزل…',
      findRoute: 'راستہ تلاش کریں',
      clear: 'صاف کریں',
      corridorPresets: 'فوری راستے',
      replayAudio: 'اردو / انگریزی میں سنیں',
      stopAudio: '⏹ روکیں',
      saveRoute: '⭐ محفوظ کریں',
      shareWhatsapp: 'WhatsApp پر شیئر',
      shareSms: '📲 SMS',
      simAlertBtn: '🔔 500م',
      downloadOfflinePack: 'آف لائن پیک ڈاؤن لوڈ',
      adminAuditLog: 'ایڈمن آڈٹ لاگ',
      replayTour: 'ٹور دوبارہ دیکھیں',
      alightAlert500m: 'آپ اپنے اسٹاپ سے 500 میٹر کے اندر ہیں۔ اترنے کے لیے تیار رہیں۔',
      fareBreakdownTitle: 'کرایہ کی تفصیل',
      estimatedBadge: 'تخمینی',
      gwNearestHospital: 'قریبی ہسپتال',
      start108: '108 کوریڈور شروع کریں',
      resetLabel: 'ری سیٹ',
      tabOverview: 'جائزہ',
      tabNearby: 'قریبی',
      tabTransit: 'ٹرانزٹ',
      subAttractions: 'پرکشش مقامات',
      subFood: 'کھانا',
      exitStreetView: '✕ اسٹریٹ ویو بند کریں',
      svMoveBack: '⬇ پیچھے جائیں',
      svMoveForward: '⬆ آگے جائیں',
      busShort: 'بس',
      autoShort: 'آٹو',
      stepsTitle: 'مرحلہ وار رہنمائی',
      mapDetails: 'نقشہ کی تفصیلات',
      traffic: 'ٹریفک',
      biking: 'بائیکنگ',
      terrain: 'خطہ',
      streetView: 'اسٹریٹ ویو',
      alerts: 'انتباہات',
      airQuality: 'ہوا کا معیار',
      greenwaveConsole: 'ایمرجنسی گرین ویو',
      greenWaveBadge: '108 گرین ویو',
      mapTools: 'نقشہ ٹولز',
      travelTime: 'سفر کا وقت',
      measure: 'پیمائش',
      mapType: 'نقشہ کی قسم',
      defaultMap: 'ڈیفالٹ',
      satellite: 'سیٹلائٹ',
      globeView: 'گلوب ویو',
      labels: 'لیبلز',
      layers: 'تہیں',
      ctxSetStart: 'آغاز کے طور پر سیٹ کریں',
      ctxSetDest: 'منزل کے طور پر سیٹ کریں',
      measureFromHere: 'فاصلہ ناپیں',
      ctxAddStand: 'یہاں آٹو اسٹینڈ شامل کریں',
      sheetCategory: 'زمرہ',
      sheetCoords: 'نقاط',
      sheetDistrict: 'ضلع',
      sheetSource: 'ڈیٹا ماخذ',
      sheetDirections: 'یہاں کا راستہ',
      sheetClose: 'بند کریں',
      guestMode: 'مہمان موڈ',
      signedInAs: 'سائن ان',
      useGps: 'میرا مقام',
      chooseOnMap: 'نقشے پر منتخب کریں',
      yourCurrentLocation: 'درست GPS',
      tapAnywhereOnMap: 'نقشے پر کہیں بھی ٹیپ کریں',
      recent: 'حالیہ',
      searching: 'تلاش جاری ہے…',
      routeLoading: 'بہترین راستہ تلاش کیا جا رہا ہے…',
      routeError: 'راستہ نہیں ملا۔ دوبارہ کوشش کریں۔',
      pickDestination: 'پہلے منزل منتخب کریں',
      showingRoadRoute: 'براہ راست سڑک کا راستہ دکھایا جا رہا ہے',
      eveningCutoff: 'شام کی آخری سروس 19:30',
      minShort: 'منٹ',
      stepsLabel: 'مراحل',
      availableOptions: 'ٹرانزٹ اختیارات',
      modeDirections: 'ہدایات',
      signInToSave: 'راستے محفوظ کرنے کے لیے Google سے سائن ان کریں۔',
      toastRouteSaved: 'راستہ محفوظ ہو گیا',
      toastSignedIn: '{{email}} کے طور پر سائن ان',
      toastSignedOut: 'سائن آؤٹ ہو گیا',
      gpsUnavailable: 'اس براؤزر میں GPS دستیاب نہیں',
      gpsDenied: 'مقام کی اجازت مسترد کر دی گئی',
      signalSimulated: 'سمولیٹڈ سگنل',
      signalStatic: 'جامد OSM مقام'
    },
    or: {
      searchPlaceholder: 'ବସ୍ ଷ୍ଟାଣ୍ଡ, ଅଟୋ ଷ୍ଟାଣ୍ଡ, ସ୍ଥାନ ଖୋଜନ୍ତୁ...',
      askVaaniMarg: 'VaaniMarg କୁ ପଚାରନ୍ତୁ',
      modeTransit: 'ଯାତାୟାତ',
      catAll: 'ସବୁ ସ୍ଥାନ',
      catAuto: 'ଅଟୋ ଷ୍ଟାଣ୍ଡ',
      catBusStands: 'ବସ୍ ଷ୍ଟାଣ୍ଡ',
      catTrafficSignals: 'ଟ୍ରାଫିକ୍ ସିଗନାଲ୍',
      catHospitals: 'ଡାକ୍ତରଖାନା',
      catColleges: 'କଲେଜ',
      saved: 'ସଂରକ୍ଷିତ',
      recents: 'ସମ୍ପ୍ରତି',
      yourContributions: 'ଆପଣଙ୍କ ଅବଦାନ',
      locationSharing: 'ଲୋକେସନ୍ ସେୟାର',
      yourTimeline: 'ଟାଇମଲାଇନ୍',
      yourData: 'ଆପଣଙ୍କ ଡାଟା',
      personalization: 'ବ୍ୟକ୍ତିଗତକରଣ',
      shareEmbed: 'ମ୍ୟାପ୍ ସେୟାର / ଏମବେଡ୍',
      printMap: 'ପ୍ରିଣ୍ଟ୍ / PDF',
      addMissingPlace: 'ସ୍ଥାନ / ଅଟୋ ଷ୍ଟାଣ୍ଡ ଯୋଡ଼ନ୍ତୁ',
      editMap: 'ମ୍ୟାପ୍ ସମ୍ପାଦନା',
      tipsTricks: 'ଟିପ୍ସ',
      getHelp: 'ସାହାଯ୍ୟ',
      consumerInfo: 'ଉପଭୋକ୍ତା ସୂଚନା',
      languageLabel: 'ଭାଷା',
      searchSettings: 'ସର୍ଚ୍ଚ ସେଟିଂସ୍',
      mapsHistory: 'ମ୍ୟାପ୍ ଇତିହାସ',
      signOut: 'ସାଇନ୍ ଆଉଟ୍',
      busAuto: 'ବସ୍ + ଅଟୋ',
      privateAuto: 'ପ୍ରାଇଭେଟ୍ ଅଟୋ',
      cabRoad: 'କ୍ୟାବ୍ / ରାସ୍ତା',
      cabMode: 'କ୍ୟାବ୍',
      carMode: 'କାର୍',
      bikeMode: 'ବାଇକ୍',
      walkMode: 'ଚାଲିବା',
      originPlaceholder: 'ଆରମ୍ଭ ସ୍ଥାନ…',
      destPlaceholder: 'ଗନ୍ତବ୍ୟ ସ୍ଥାନ…',
      findRoute: 'ରାସ୍ତା ଖୋଜନ୍ତୁ',
      clear: 'ସଫା କରନ୍ତୁ',
      corridorPresets: 'ତ୍ୱରିତ ରାସ୍ତା',
      replayAudio: 'ଓଡ଼ିଆ / ଇଂରାଜୀରେ ଶୁଣନ୍ତୁ',
      stopAudio: '⏹ ବନ୍ଦ କରନ୍ତୁ',
      saveRoute: '⭐ ସେଭ୍',
      shareWhatsapp: 'WhatsApp ରେ ସେୟାର',
      shareSms: '📲 SMS',
      stepsTitle: 'ପଦକ୍ଷେପ ଅନୁସାରେ',
      mapDetails: 'ମ୍ୟାପ୍ ବିବରଣୀ',
      traffic: 'ଟ୍ରାଫିକ୍',
      biking: 'ବାଇକିଂ',
      terrain: 'ଭୂମି',
      streetView: 'ଷ୍ଟ୍ରିଟ୍ ଭ୍ୟୁ',
      alerts: 'ସତର୍କତା',
      airQuality: 'ବାୟୁ ଗୁଣବତ୍ତା',
      satellite: 'ସାଟେଲାଇଟ୍',
      defaultMap: 'ଡିଫଲ୍ଟ',
      guestMode: 'ଅତିଥି ମୋଡ୍',
      signedInAs: 'ସାଇନ୍ ଇନ୍',
      useGps: 'ମୋର ଲୋକେସନ୍',
      chooseOnMap: 'ମ୍ୟାପ୍ ରେ ବାଛନ୍ତୁ',
      searching: 'ଖୋଜୁଛି…',
      routeLoading: 'ସର୍ବୋତ୍ତମ ରାସ୍ତା ଖୋଜୁଛି…',
      routeError: 'ରାସ୍ତା ମିଳିଲା ନାହିଁ।',
      pickDestination: 'ପ୍ରଥମେ ଗନ୍ତବ୍ୟ ବାଛନ୍ତୁ',
      sheetDirections: 'ଏଠାକୁ ରାସ୍ତା',
      sheetClose: 'ବନ୍ଦ କରନ୍ତୁ'
    }
  };

  var map = null;
  var els = {};
  var state = {
    lang: 'en',
    travelMode: 'transit',
    mapType: 'default',
    labelsEnabled: true,
    activeOverlays: { transit: true, traffic: true },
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
    locationHistory: [],
    timeline: [],
    prefs: { defaultMode: 'transit', ttsRate: 0.9, scope: 'india', units: 'km' },
    tileLayers: {},
    layerGroups: {},
    navLayer: null,
    userMarker: null,
    poiCache: new Map(),
    activeChipCats: ['all'],
    activeChipCat: 'all',
    chooseOnMap: false,
    chooseOnMapTarget: 'dest',
    editMapMode: false,
    measurePoints: [],
    measureLayer: null,
    travelTimeLayer: null,
    streetViewLayer: null,
    greenWave: { running: false, coords: [], marker: null, line: null, signals: [], startedAt: 0, lastTick: 0, progress: 0, signalStates: {} },
    signalMarkers: {},
    buildingCache: new Map(),
    trafficSignalCache: new Map(),
    trafficSignalEntries: {},
    isSpeaking: false,
    lastSpokenKey: '',
    lastSpokenAt: 0,
    lastLockedDestId: null,
    activeRec: null,
    handsFreeMode: false,
    awaitingVoiceFeedback: false,
    lastSpokenGuidance: ''
  };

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

  var LANG_LOCALES = {
    en: 'en-IN', te: 'te-IN', hi: 'hi-IN', ta: 'ta-IN', kn: 'kn-IN',
    ml: 'ml-IN', mr: 'mr-IN', bn: 'bn-IN', gu: 'gu-IN', pa: 'pa-IN',
    or: 'or-IN', ur: 'ur-IN', as: 'as-IN', brx: 'brx-IN', doi: 'doi-IN',
    kok: 'kok-IN', ks: 'ks-IN', mai: 'mai-IN', mni: 'mni-IN', ne: 'ne-NP',
    sa: 'sa-IN', sat: 'sat-IN', sd: 'sd-IN'
  };
  var LANG_NATIVE = {
    en: 'EN', te: 'తెలుగు', hi: 'हिन्दी', ta: 'தமிழ்', kn: 'ಕನ್ನಡ',
    ml: 'മലയാളം', mr: 'मराठी', bn: 'বাংলা', gu: 'ગુજરાતી', pa: 'ਪੰਜਾਬੀ',
    or: 'ଓଡ଼ିଆ', ur: 'اُردُو', as: 'অসমীয়া', brx: 'बड़ो', doi: 'डोगरी',
    kok: 'कोंकणी', ks: 'कॉशुर', mai: 'मैथिली', mni: 'মৈতৈলোন্', ne: 'नेपाली',
    sa: 'संस्कृतम्', sat: 'ᱥᱟᱱᱛᱟᱲᱤ', sd: 'سنڌي'
  };
  function getSpeechLocale(code) {
    var c = (code || state.lang || 'en').split('-')[0].toLowerCase();
    return LANG_LOCALES[c] || 'en-IN';
  }

  var labelCache = new Map();

  function getCachedLabel(rawName) {
    if (!rawName || state.lang === 'en') return rawName;
    var langMap = labelCache.get(state.lang);
    return (langMap && langMap.get(rawName)) || rawName;
  }

  async function translateDynamicLabels() {
    var lang = (state.lang || 'en').split('-')[0].toLowerCase();
    var elsToUpdate = Array.prototype.slice.call(document.querySelectorAll('.vm-poi-text[data-orig-name]'));
    var sheetTitleEl = document.getElementById('sheetTitle');
    var sheetOrig = sheetTitleEl ? (sheetTitleEl.getAttribute('data-orig-name') || sheetTitleEl.textContent || '').trim() : '';

    if (lang === 'en') {
      elsToUpdate.forEach(function (el) {
        var orig = el.getAttribute('data-orig-name') || '';
        var shortOrig = orig.length > 26 ? orig.slice(0, 24) + '…' : orig;
        var main = el.querySelector('.vm-poi-main');
        if (main) main.textContent = shortOrig;
      });
      if (sheetTitleEl && sheetOrig) sheetTitleEl.textContent = sheetOrig;
      return;
    }

    var langMap = labelCache.get(lang);
    if (!langMap) {
      langMap = new Map();
      labelCache.set(lang, langMap);
    }

    var missing = [];
    var seen = {};
    elsToUpdate.forEach(function (el) {
      var orig = el.getAttribute('data-orig-name') || '';
      if (orig && !langMap.has(orig) && !seen[orig]) {
        seen[orig] = true;
        missing.push(orig);
      }
    });
    if (sheetOrig && !langMap.has(sheetOrig) && !seen[sheetOrig]) {
      seen[sheetOrig] = true;
      missing.push(sheetOrig);
    }

    if (missing.length) {
      try {
        var res = await fetch(API_BASE + '/translate-labels', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ texts: missing.slice(0, 100), target_lang: lang })
        });
        if (res.ok) {
          var data = await res.json();
          var tr = (data && data.translations) || {};
          Object.keys(tr).forEach(function (k) {
            if (tr[k]) langMap.set(k, tr[k]);
          });
        }
      } catch (e) { /* graceful fallback */ }
    }

    elsToUpdate.forEach(function (el) {
      var orig = el.getAttribute('data-orig-name') || '';
      var translated = langMap.get(orig) || orig;
      var shortTr = translated.length > 26 ? translated.slice(0, 24) + '…' : translated;
      var main = el.querySelector('.vm-poi-main');
      if (main) main.textContent = shortTr;
    });

    if (sheetTitleEl && sheetOrig) {
      sheetTitleEl.textContent = langMap.get(sheetOrig) || sheetOrig;
    }
  }

  function applyI18n() {
    document.documentElement.lang = getSpeechLocale(state.lang);
    Array.prototype.forEach.call(document.querySelectorAll('[data-i18n]'), function (el) {
      var k = el.getAttribute('data-i18n');
      if (k) el.textContent = t(k);
    });
    Array.prototype.forEach.call(document.querySelectorAll('[data-i18n-placeholder]'), function (el) {
      var k = el.getAttribute('data-i18n-placeholder');
      if (k) el.placeholder = t(k);
    });
    if (els.languageSelect && els.languageSelect.value !== state.lang) {
      els.languageSelect.value = LANG_LOCALES[state.lang] ? state.lang : 'en';
    }
    var badge = document.getElementById('drawerLangBadge');
    if (badge) badge.textContent = LANG_NATIVE[state.lang] || state.lang.toUpperCase();
    updateAccountStatus();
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

  function syncGoogleAccountData() {
    if (!state.googleUser || !state.googleUser.email) return Promise.resolve();
    return fetch(API_BASE + '/users/sync', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        email: state.googleUser.email,
        saved_routes: state.googleUser.saved_routes || [],
        recents: state.recentSearches || [],
        contributions: state.contributions || [],
        location_history: state.locationHistory || [],
        timeline: state.timeline || []
      })
    }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
      if (!d || !state.googleUser) return;
      if (Array.isArray(d.saved_routes)) state.googleUser.saved_routes = d.saved_routes;
      if (Array.isArray(d.recents)) { state.recentSearches = d.recents; saveStorage(STORAGE_KEYS.recents, d.recents); }
      if (Array.isArray(d.contributions)) { state.contributions = d.contributions; saveStorage(STORAGE_KEYS.contributions, d.contributions); }
      if (Array.isArray(d.location_history)) { state.locationHistory = d.location_history; saveStorage(STORAGE_KEYS.locationHistory, d.location_history); }
      if (Array.isArray(d.timeline)) { state.timeline = d.timeline; saveStorage(STORAGE_KEYS.timeline, d.timeline); }
      saveStorage(STORAGE_KEYS.user, state.googleUser);
    }).catch(function () {});
  }

  function handleGoogleCredential(response) {
    var cred = (response && typeof response === 'object') ? response.credential : response;
    var p = decodeJwtPayload(cred);
    if (!cred || !p || !p.email) { showToast('Google sign-in failed'); return; }
    state.googleUser = { email: p.email, name: p.name || p.email, picture: p.picture || null, saved_routes: [] };
    try { localStorage.setItem('vaanimarg_user', JSON.stringify(state.googleUser)); } catch (e) {}
    fetch(API_BASE + '/auth/google', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ credential: cred })
    }).then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
      if (d && state.googleUser) {
        if (d.name) state.googleUser.name = d.name;
        if (d.picture) state.googleUser.picture = d.picture;
        if (Array.isArray(d.saved_routes)) state.googleUser.saved_routes = d.saved_routes;
        try { localStorage.setItem('vaanimarg_user', JSON.stringify(state.googleUser)); } catch (e) {}
        renderGoogleArea();
        syncGoogleAccountData();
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
    var displayName = getCachedLabel(rawName);
    var shortName = displayName.length > 26 ? displayName.slice(0, 24) + '…' : displayName;
    var localName = (feature && feature.local_name) ? String(feature.local_name).trim() : '';
    var showSub = localName && localName !== displayName && localName.length <= 28;
    var textHtml = shortName
      ? '<span class="vm-poi-text vm-poi-label" data-orig-name="' + escapeHtml(rawName) + '"><span class="vm-poi-main">' + escapeHtml(shortName) + '</span>' +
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
    var primaryTileUrl = window.VAANIMARG_VECTOR_TILE_URL || OSM_TILE_URL;
    state.tileLayers.osm = L.tileLayer(primaryTileUrl, {
      minZoom: 5,
      maxNativeZoom: 19,
      maxZoom: 19,
      updateWhenZooming: false,
      keepBuffer: 4,
      attribution: '&copy; OpenStreetMap contributors'
    });
    state.tileLayers.sat = L.tileLayer(SATELLITE_TILE_URL, { minZoom: 5, maxNativeZoom: 19, maxZoom: 19, updateWhenZooming: false, keepBuffer: 4, attribution: '&copy; Esri' });
    state.tileLayers.labels = L.tileLayer(SATELLITE_LABELS_URL, { minZoom: 5, maxNativeZoom: 19, maxZoom: 19, pane: 'overlayPane' });
    state.tileLayers.biking = L.tileLayer(BIKING_TILE_URL, { minZoom: 5, maxNativeZoom: 19, maxZoom: 19, opacity: 0.78 });
    state.tileLayers.terrain = L.tileLayer(TERRAIN_TILE_URL, { minZoom: 5, maxNativeZoom: 17, maxZoom: 19, opacity: 0.85 });

    var onlineTileErrorCount = 0;
    function switchToOfflineTiles() {
      if (!map) return;
      if (state.tileLayers.osm && map.hasLayer(state.tileLayers.osm)) map.removeLayer(state.tileLayers.osm);
      if (!map.hasLayer(state.tileLayers.offline)) state.tileLayers.offline.addTo(map);
    }
    state.tileLayers.osm.on('tileerror', function () {
      onlineTileErrorCount += 1;
      if (navigator.onLine === false || onlineTileErrorCount >= 4) switchToOfflineTiles();
    });
    window.addEventListener('offline', switchToOfflineTiles);
    window.addEventListener('online', function () {
      onlineTileErrorCount = 0;
      if (state.mapType !== 'satellite') applyBaseMapType(state.mapType || 'default');
    });

    state.layerGroups.bus = makeClusterGroup(14).addTo(map);
    state.layerGroups.auto = makeClusterGroup(14).addTo(map);
    state.layerGroups.signals = makeClusterGroup();
    state.layerGroups.landmarks = makeClusterGroup().addTo(map);
    state.layerGroups.chipPois = makeClusterGroup().addTo(map);
    state.layerGroups.buildings = L.layerGroup().addTo(map);
    state.layerGroups.trafficSignals = makeClusterGroup(13).addTo(map);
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
        closeFeatureModal();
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
    ['offline', 'osm', 'sat'].forEach(function (k) {
      if (state.tileLayers[k] && map.hasLayer(state.tileLayers[k])) map.removeLayer(state.tileLayers[k]);
    });
    if (type === 'satellite') {
      state.tileLayers.sat.addTo(map);
    } else if (navigator.onLine === false) {
      state.tileLayers.offline.addTo(map);
    } else {
      state.tileLayers.osm.addTo(map);
    }
    var mapEl = document.getElementById('map');
    if (mapEl) mapEl.classList.toggle('vm-map-muted', type === 'default');
    if (type === 'default') {
      fetchDefaultBuildings();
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
    // Traffic signal feature retired from frontend UI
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

  async function fetchTrafficSignals() {}
  function renderTrafficSignals() {}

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

    var autoStands = data.auto_stands || [];
    var autoCap = z < 11 ? 8 : (z <= 13 ? 16 : autoStands.length);
    var autoShown = 0;
    autoStands.forEach(function (f) {
      if (autoShown >= autoCap) return;
      if (z < 14 && !hasSpace(f)) return;
      autoShown++;
      var m = L.marker([f.lat, f.lon], { icon: labeledPoiIcon(f, 'auto_stand') });
      m.on('click', function () { openFloatingCard(f, m); });
      state.layerGroups.auto.addLayer(m);
    });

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
    var cats = (Array.isArray(state.activeChipCats) ? state.activeChipCats : []).filter(function (c) { return c !== 'traffic_signals'; });
    if (!map || !cats.length) return;
    if (chipAbort) chipAbort.abort();
    chipAbort = new AbortController();
    var b = map.getBounds();
    var zoom = Math.round(map.getZoom());
    var pois = [];
    try {
      var catParam = cats.indexOf('all') >= 0 ? 'all' : cats.join(',');
      var url = API_BASE + '/pois?min_lat=' + b.getSouth().toFixed(5) + '&max_lat=' + b.getNorth().toFixed(5) +
        '&min_lon=' + b.getWest().toFixed(5) + '&max_lon=' + b.getEast().toFixed(5) +
        '&zoom=' + zoom + '&category=' + encodeURIComponent(catParam) + '&limit=200';
      var res = await fetch(url, { signal: chipAbort.signal });
      var data = res.ok ? await res.json() : { pois: [] };
      pois = data.pois || [];
      state.layerGroups.chipPois.clearLayers();
      if (!map.hasLayer(state.layerGroups.chipPois)) state.layerGroups.chipPois.addTo(map);
      var newMarkers = [];
      pois.forEach(function (f) {
        if (f.lat == null || f.lon == null) return;
        var m = L.marker([f.lat, f.lon], { icon: labeledPoiIcon(f, cats[0]), zIndexOffset: 700 });
        m.on('click', function () { openFloatingCard(f, m); });
        newMarkers.push(m);
      });
      if (typeof state.layerGroups.chipPois.addLayers === 'function') {
        state.layerGroups.chipPois.addLayers(newMarkers);
      } else {
        newMarkers.forEach(function (m) { state.layerGroups.chipPois.addLayer(m); });
      }
      if (cats.length === 1) updateChipCount(cats[0], pois.length);
      if (!silent) showToast(pois.length + ' places found in view');
    } catch (e) {
      if (e && e.name === 'AbortError') return;
      if (!silent) showToast('Could not load places');
    }
  }

  async function filterChipCategory(cat) {
    if (!map || cat === 'traffic_signals') return;
    if (!Array.isArray(state.activeChipCats)) state.activeChipCats = [];
    if (cat === 'all') {
      state.activeChipCats = state.activeChipCats.indexOf('all') >= 0 ? [] : ['all'];
    } else {
      state.activeChipCats = state.activeChipCats.filter(function (c) { return c !== 'all' && c !== 'traffic_signals'; });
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
      var res = await fetch(API_BASE + '/places/search?q=' + encodeURIComponent(q) + '&limit=10&scope=' + encodeURIComponent(state.prefs.scope || 'india'), { signal: searchAbort.signal });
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
    } catch (e) {
      if (e && e.name === 'AbortError') return [];
      // Offline fallback: search cached stops in state.stops or IndexedDB bundle
      var ql2 = q.toLowerCase();
      var localStops = (state.stops || []).slice();
      if (!localStops.length && window.VaaniOffline) {
        try {
          var b = await window.VaaniOffline.loadBundle();
          if (b && Array.isArray(b.stops)) localStops = b.stops;
        } catch (e2) {}
      }
      return localStops.filter(function (s) {
        var hay = [s.name || '', (s.aliases || []).join(' '), s.district || ''].join(' ').toLowerCase();
        return hay.indexOf(ql2) >= 0;
      }).slice(0, 10).map(function (s) {
        return {
          name: s.name, lat: s.lat, lon: s.lon, category: s.type || 'bus_stop',
          district: s.district || '', state: s.state || 'Andhra Pradesh',
          source: 'offline_cache', place_id: s.stop_id || s.name
        };
      });
    }
  }

  function saveRecentSearch(place) {
    if (!place || !place.name || place.place_id === 'gps-current' || place.place_id === 'map-picker') return;
    var list = (state.recentSearches || []).filter(function (r) { return r.name !== place.name; });
    list.unshift({ name: place.name, lat: place.lat, lon: place.lon, category: place.category || 'place', district: place.district || '', state: place.state || '', source: place.source || '', place_id: place.place_id || '' });
    if (list.length > 15) list = list.slice(0, 15);
    state.recentSearches = list;
    saveStorage(STORAGE_KEYS.recents, list);
    syncGoogleAccountData();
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
    var nextId = place ? (place.stop_id || place.place_id || (place.name + '|' + place.lat + '|' + place.lon)) : null;
    if (nextId !== state.lastLockedDestId) state.lastLockedDestId = null;
    state.destination = place;
    if (els.destInput) els.destInput.value = place.name;
    if (els.destClear) els.destClear.hidden = !place.name;
    if (els.destSuggest) els.destSuggest.hidden = true;
    maybeAutoRoute();
  }

  var _autoRouteTimer = null;
  function maybeAutoRoute() {
    if (state.origin && state.destination && state.origin.lat != null && state.destination.lat != null) {
      openDirectionsPanel();
      clearTimeout(_autoRouteTimer);
      _autoRouteTimer = setTimeout(planRoute, 200);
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

  async function planRoute(precomputedData) {
    clearTimeout(_autoRouteTimer);
    if (!precomputedData) {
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
    }

    openDirectionsPanel();
    var sumEl = document.getElementById('nav-summary');
    if (sumEl) { sumEl.hidden = false; sumEl.innerHTML = '<span class="text-zinc-500">' + escapeHtml(t('routeLoading')) + '</span>'; }

    var data = precomputedData || null, usedFallback = false;
    if (data) {
      usedFallback = false;
    } else if (state.travelMode === 'transit' || state.travelMode === 'private_auto') {
      try {
        var r1 = await fetch(API_BASE + '/navigate', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            utterance: state.origin.name + ' to ' + state.destination.name,
            language: getSpeechLocale(state.lang),
            origin_lat: state.origin.lat, origin_lon: state.origin.lon,
            dest_lat: state.destination.lat, dest_lon: state.destination.lon,
            destination_stop_id: state.destination.stop_id || state.destination.place_id || null,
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
      // Offline routing fallback using cached bundle / Haversine so offline travel stays < 5s
      var distOffline = Math.max(0.4, Math.round(haversineKm([state.origin.lat, state.origin.lon], [state.destination.lat, state.destination.lon]) * 125) / 100);
      var isWalkOnly = state.travelMode === 'walking' || distOffline < 0.8;
      var offDur = isWalkOnly ? Math.max(2, Math.round((distOffline / 5) * 60)) : Math.max(4, Math.round((distOffline / 26) * 60));
      var offFare = isWalkOnly ? 0 : (state.travelMode === 'private_auto' ? Math.max(30, Math.round(30 + Math.max(0, distOffline - 2) * 15)) : Math.max(10, Math.round(10 + Math.max(0, distOffline - 3) * 1.6)));
      var offMode = isWalkOnly ? 'walk' : (state.travelMode === 'private_auto' ? 'private_auto' : 'rtc_bus');
      var offGeom = [[state.origin.lat, state.origin.lon], [state.destination.lat, state.destination.lon]];
      usedFallback = true;
      data = {
        status: 'ok',
        id: 'offline_fallback',
        icon: isWalkOnly ? '🚶' : '🚌',
        label: t('availableOptions') + ' (Offline)',
        distance_km: distOffline,
        duration_mins: offDur,
        total_duration_mins: offDur,
        total_fare_inr: offFare,
        geometry: offGeom,
        legs: [{
          mode: offMode,
          from: state.origin,
          to: state.destination,
          distance_km: distOffline,
          duration_mins: offDur,
          fare_inr: offFare,
          geometry: offGeom,
          steps: [{ instruction: state.origin.name + ' → ' + state.destination.name, distance_m: Math.round(distOffline * 1000) }]
        }]
      };
    }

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

    function renderActiveOption(optData) {
      if (state.navLayer) state.navLayer.clearLayers();
      var legs = optData.legs || [];
      if (!legs.length && optData.geometry) {
        legs = [{
          mode: state.travelMode === 'walking' ? 'walk' : (state.travelMode === 'private_auto' ? 'private_auto' : 'direct_road'),
          geometry: optData.geometry, steps: optData.steps || [],
          distance_km: optData.distance_km, duration_mins: optData.duration_mins,
          from: state.origin, to: state.destination
        }];
      }

      var allCoords = [], allSteps = [], legBadges = [];
      legs.forEach(function (leg, li) {
        var isRtc = leg.mode === 'rtc_bus';
        var isAuto = leg.mode === 'shared_auto' || leg.mode === 'private_auto';
        var isWalk = leg.mode === 'walk' || leg.mode === 'walking';
        var isBike = leg.mode === 'bike';
        var isCar = leg.mode === 'car';
        var color = isRtc ? '#2563EB' : (isAuto ? '#D97706' : (isWalk ? '#52525B' : (isBike ? '#4F46E5' : (isCar ? '#2563EB' : '#18181B'))));
        var dash = isAuto ? '8, 6' : (isWalk ? '4, 8' : null);
        var legDur = leg.duration_mins != null ? (Math.max(1, Math.round(leg.duration_mins)) + ' min') : '';
        var legFare = leg.fare_inr ? (' · ₹' + leg.fare_inr) : '';
        if (isRtc) legBadges.push('<span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-[#2563EB] text-white">🚌 ' + escapeHtml(t('busShort') + ' ' + legDur + legFare) + '</span>');
        else if (isAuto) legBadges.push('<span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-[#D97706] text-white">🛺 ' + escapeHtml((leg.mode === 'private_auto' ? t('privateAuto') : t('autoShort')) + ' ' + legDur + legFare) + '</span>');
        else if (isWalk) legBadges.push('<span class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-zinc-700 text-white">🚶 ' + escapeHtml(t('walkMode') + (legDur ? ' ' + legDur : '')) + '</span>');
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

      if (allCoords.length < 2 && optData.geometry) {
        var gPts = Array.isArray(optData.geometry)
          ? optData.geometry
          : (optData.geometry.coordinates ? optData.geometry.coordinates.map(function (c) { return [c[1], c[0]]; }) : []);
        if (gPts.length > 1) {
          allCoords = gPts;
          L.polyline(allCoords, { color: '#2563EB', weight: 5, opacity: 0.9 }).addTo(state.navLayer);
        }
      }
      if (allCoords.length < 2 && state.origin && state.destination && state.origin.lat != null && state.destination.lat != null) {
        allCoords = [[state.origin.lat, state.origin.lon], [state.destination.lat, state.destination.lon]];
      }
      if (allCoords.length > 1 && map) map.fitBounds(L.latLngBounds(allCoords), { padding: [60, 60] });
      state.activeRouteCoords = allCoords.slice();
      state.activeRouteSteps = [];
      legs.forEach(function (lg) {
        (lg.steps || []).forEach(function (st) {
          state.activeRouteSteps.push({
            instruction: st.instruction || st.road_name || 'Continue',
            distance_m: Number(st.distance_m || 0),
            maneuver_location: st.maneuver_location || null,
            _spoken: false
          });
        });
      });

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
          (optData.spoken_instruction_en || optData.spoken_summary ? '<div class="text-zinc-600 mt-2 text-[11.5px]">' + escapeHtml(state.lang === 'te' ? (optData.spoken_instruction_te || optData.spoken_summary || optData.spoken_instruction_en) : (state.lang === 'hi' ? (optData.spoken_instruction_hi || optData.spoken_summary || optData.spoken_instruction_en) : optData.spoken_instruction_en)) + '</div>' : '');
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
          var perKm = (lb.distance_km > 0 && lb.distance_charge_inr > 0)
            ? ' (@ ₹' + (lb.distance_charge_inr / lb.distance_km).toFixed(2) + '/km)'
            : '';
          var extraTxt = lb.extra_charges_inr > 0 ? ('Wait/Surcharge: ₹' + lb.extra_charges_inr) : 'Extra: ₹0';
          return '<div class="border border-zinc-100 rounded-lg p-2 bg-slate-50 space-y-1">' +
            '<div class="flex justify-between font-semibold text-zinc-900"><span>' + escapeHtml(lb.mode_label) + ' (' + lb.distance_km + ' km)</span><span>₹' + lb.subtotal_inr + '</span></div>' +
            '<div class="grid grid-cols-3 gap-1 text-[10px] text-zinc-600">' +
            '<span>Base: ₹' + lb.base_fare_inr + '</span>' +
            '<span>Dist' + perKm + ': ₹' + lb.distance_charge_inr + '</span>' +
            '<span>' + extraTxt + '</span>' +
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

      var repBtn = document.getElementById('replayAudio');
      if (repBtn) {
        var teT = optData.spoken_instruction_te || optData.spoken_summary || '';
        var hiT = optData.spoken_instruction_hi || optData.spoken_summary || '';
        var enT = optData.spoken_instruction_en || ('Route from ' + state.origin.name + ' to ' + state.destination.name + ', ' + (optData.total_duration_mins || optData.duration_mins || 0) + ' minutes.');
        repBtn.setAttribute('data-te-text', teT || enT);
        repBtn.setAttribute('data-hi-text', hiT || enT);
        repBtn.setAttribute('data-en-text', enT);
        repBtn.setAttribute('data-spoken-steps', JSON.stringify(optData.spoken_steps || []));
        repBtn.setAttribute('data-audio-b64', optData.tts_audio_base64 || '');
        repBtn.textContent = '🔊 ' + t('replayAudio');
        repBtn.hidden = false;
      }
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
          renderActiveOption(chosen);
        });
      });
      renderActiveOption(alternatives[defaultIdx]);
    } else {
      renderActiveOption(data);
    }

    var actRow = document.getElementById('navActionsRow');
    var waBtn = document.getElementById('navWhatsappBtn');
    var smsBtn = document.getElementById('navSmsBtn');
    var simBtn = document.getElementById('simAlightBtn');
    var saveBtn = document.getElementById('navSaveBtn');
    var routeLabel = state.origin.name + ' → ' + state.destination.name;
    var fareTxt = '₹' + (data.total_fare_inr || 0);
    var etaTxt = (data.total_duration_mins || data.duration_mins || 0) + ' min';
    var legSummary = (data.legs || []).map(function (lg) {
      var mName = lg.mode === 'rtc_bus' ? ('Bus' + (lg.route_name ? ' (' + lg.route_name + ')' : ''))
        : (lg.mode === 'shared_auto' ? 'Shared Auto'
        : (lg.mode === 'private_auto' ? 'Private Auto'
        : (lg.mode === 'walk' ? 'Walk' : lg.mode)));
      return mName + (lg.fare_inr ? ' ₹' + lg.fare_inr : '');
    }).join(' + ');
    var curPt = state.userLatLng || [state.origin.lat, state.origin.lon];
    var coordLink = 'https://maps.google.com/?q=' + Number(curPt[0]).toFixed(5) + ',' + Number(curPt[1]).toFixed(5);
    var destLink = 'https://maps.google.com/?q=' + Number(state.destination.lat).toFixed(5) + ',' + Number(state.destination.lon).toFixed(5);
    var shareMsg = 'VaaniMarg · ' + routeLabel + (legSummary ? ' · [' + legSummary + ']' : '') + ' · ETA ' + etaTxt + ' · ' + fareTxt + ' · Loc: ' + coordLink + ' · Dest: ' + destLink;
    if (actRow) actRow.hidden = false;
    if (waBtn) waBtn.href = 'https://wa.me/?text=' + encodeURIComponent(shareMsg);
    if (smsBtn) smsBtn.href = 'sms:?body=' + encodeURIComponent(shareMsg);
    if (simBtn) {
      simBtn.onclick = function () {
        triggerAlightAlert(state.destination, 350);
      };
    }
    startAlightWatch(state.destination);
    if (saveBtn) {
      saveBtn.onclick = function () {
        if (!state.googleUser) { showToast(t('signInToSave')); return; }
        saveRouteToBackend({
          route_id: 'nav-' + Date.now(), route_name: routeLabel,
          from: state.origin.name, to: state.destination.name,
          fare_inr: data.total_fare_inr || 0, duration_mins: data.total_duration_mins || data.duration_mins || 0
        }).then(function () { showToast(t('toastRouteSaved')); });
      };
    }

    // Record in Timeline
    var tl = state.timeline || [];
    tl.unshift({
      name: routeLabel, from: state.origin.name, to: state.destination.name,
      distance_km: Number(data.distance_km || 0), fare_inr: Number(data.total_fare_inr || 0),
      at: new Date().toISOString()
    });
    if (tl.length > 30) tl = tl.slice(0, 30);
    state.timeline = tl;
    saveStorage(STORAGE_KEYS.timeline, tl);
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
    if (state.editMapMode && feature) {
      state.editMapMode = false;
      openCrowdsourceModal({ lat: feature.lat, lon: feature.lon }, 'edit', feature);
      return;
    }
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

    var titleEl = document.getElementById('sheetTitle');
    var origTitle = feature.name || '';
    titleEl.setAttribute('data-orig-name', origTitle);
    titleEl.textContent = getCachedLabel(origTitle);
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
        noticeEl.textContent = 'Signal ID: ' + sigId + ' · Coords: ' + coordText + ' · Verified static OSM signal location — live municipal signal timing feed not connected.';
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
          var hay = decodeURIComponent(String(st.photo_url) + ' ' + String(st.photo_attribution || '')).toLowerCase();
          var tokens = String(st.name || feature.name || '').toLowerCase().split(/[^a-z0-9]+/).filter(function (w) { return w.length >= 3; });
          var kwMatch = /\b(bus|station|railway|temple|college|hospital|junction|complex|university|market|stand)\b/.test(hay);
          var nameMatch = tokens.some(function (tk) { return hay.indexOf(tk) !== -1; });
          if (nameMatch || kwMatch) {
            document.getElementById('fpPhotoImg').src = st.photo_url;
            document.getElementById('fpPhotoAttr').textContent = st.photo_attribution ? ('📷 ' + st.photo_attribution) : 'Wikimedia Commons';
            photoWrap.hidden = false;
          } else {
            photoWrap.hidden = true;
          }
        } else if (photoWrap) {
          photoWrap.hidden = true;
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
    document.getElementById('featureModal').hidden = true;
  }

  function openAskVaaniMargModal() {
    var html =
      '<div class="space-y-3">' +
      '<p class="text-xs text-zinc-600">Tap the mic or type in any Indian language (e.g. <em>"Samalkot station to Aditya College"</em>).</p>' +
      '<div id="aiChatLog" class="space-y-2 max-h-56 overflow-y-auto p-2.5 rounded-xl bg-[#FAFAFA] border border-zinc-200 text-xs">' +
      '<div class="p-2 rounded-xl bg-white border border-zinc-200 text-zinc-700">👋 Hi! Ask me where you want to go—I will tell you where to board, the exact ₹ fare, where to get down, and any better option.</div>' +
      '</div>' +
      '<div class="flex items-center gap-1.5">' +
      '<button id="aiVoiceBtn" type="button" aria-label="Tap to speak" class="h-10 px-3 rounded-xl border border-zinc-200 bg-white hover:bg-zinc-50 text-xs font-semibold flex items-center gap-1.5 shrink-0">🎤 <span>Speak</span></button>' +
      '<input id="aiAskInput" type="text" placeholder="e.g. Samalkot station to Aditya college" class="flex-1 min-w-0 h-10 px-3 rounded-xl border border-zinc-200 text-xs focus:outline-none focus:border-zinc-900" />' +
      '<button id="aiAskSubmit" type="button" class="h-10 px-3.5 rounded-xl bg-zinc-900 hover:bg-zinc-800 text-white text-xs font-semibold shrink-0">Send</button>' +
      '</div>' +
      '<div class="flex flex-wrap gap-1.5">' +
      '<button type="button" class="ai-sample px-2.5 py-1 rounded-full border border-zinc-200 hover:bg-zinc-50 text-[11px]">Samalkot station to Aditya college</button>' +
      '<button type="button" class="ai-sample px-2.5 py-1 rounded-full border border-zinc-200 hover:bg-zinc-50 text-[11px]">Surampalem to Rajahmundry</button>' +
      '</div>' +
      '<div id="aiActionSlot" hidden></div>' +
      '</div>';
    openFeatureModal('✨ ' + t('askVaaniMarg'), html);
    var inp = document.getElementById('aiAskInput');
    var logEl = document.getElementById('aiChatLog');
    var actionSlot = document.getElementById('aiActionSlot');
    var aiVoiceBtn = document.getElementById('aiVoiceBtn');
    var aiSessId = 'ai_' + Date.now().toString(36);

    function appendBubble(role, text) {
      if (!logEl) return;
      var div = document.createElement('div');
      div.className = role === 'user'
        ? 'ml-6 p-2.5 rounded-xl bg-zinc-900 text-white text-xs'
        : 'mr-4 p-2.5 rounded-xl bg-white border border-zinc-200 text-zinc-800 text-xs';
      div.textContent = text;
      logEl.appendChild(div);
      logEl.scrollTop = logEl.scrollHeight;
    }

    async function runAsk(overrideText) {
      var q = (overrideText != null ? overrideText : inp.value).trim();
      if (!q) return;
      inp.value = '';
      appendBubble('user', q);
      var refOrigin = state.origin && state.origin.lat != null
        ? [state.origin.lat, state.origin.lon]
        : (state.userLatLng || (map ? [map.getCenter().lat, map.getCenter().lng] : null));
      var payload = { text: q, language: state.lang, session_id: aiSessId, route_mode: 'transit' };
      if (refOrigin) { payload.user_lat = refOrigin[0]; payload.user_lon = refOrigin[1]; }

      try {
        var r = await fetch(API_BASE + '/voice/process', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        });
        var d = await r.json();
        if (!r.ok) throw new Error(d.detail || 'Could not resolve');
        var reply = d.reply_text || d.spoken_response || 'Here is what I found.';
        appendBubble('ai', reply);

        // Speak cleanly with echo-loop guard
        if (window.VaaniSpeakReply) {
          window.VaaniSpeakReply(reply, d.detected_language || state.lang, d.tts_audio_base64, d.tts_mime_type, { force: true });
        }

        if (d.route && Array.isArray(d.route.legs) && d.route.legs.length) {
          actionSlot.hidden = false;
          actionSlot.innerHTML = '<button id="aiShowOnMap" type="button" class="w-full py-2.5 rounded-xl bg-zinc-900 hover:bg-zinc-800 text-white text-xs font-semibold">Show Route on Map</button>';
          document.getElementById('aiShowOnMap').onclick = async function () {
            closeFeatureModal();
            if (d.origin) { state.origin = d.origin; if (els.originInput) els.originInput.value = d.origin.name; }
            if (d.destination) { state.destination = d.destination; if (els.destInput) els.destInput.value = d.destination.name; }
            await planRoute(d.route);
          };
        } else if (d.destination && d.destination.lat != null) {
          actionSlot.hidden = false;
          actionSlot.innerHTML = '<button id="aiShowOnMap" type="button" class="w-full py-2.5 rounded-xl bg-zinc-900 hover:bg-zinc-800 text-white text-xs font-semibold">Show Place on Map</button>';
          document.getElementById('aiShowOnMap').onclick = function () {
            closeFeatureModal();
            if (map) map.flyTo([d.destination.lat, d.destination.lon], 17);
            openBottomSheet(d.destination);
          };
        } else {
          actionSlot.hidden = true;
        }
      } catch (e) {
        appendBubble('ai', 'Sorry, I could not reach the transit guide right now.');
      }
    }

    if (aiVoiceBtn) {
      aiVoiceBtn.onclick = function () {
        if (window.VaaniStartVoiceCapture) {
          window.VaaniStartVoiceCapture(aiVoiceBtn, function (tText) {
            if (tText) runAsk(tText);
          });
        } else {
          showToast('Voice input not ready yet — type instead.');
        }
      };
    }

    document.getElementById('aiAskSubmit').onclick = function () { runAsk(); };
    inp.addEventListener('keydown', function (ev) { if (ev.key === 'Enter') runAsk(); });
    Array.prototype.forEach.call(document.querySelectorAll('.ai-sample'), function (b) {
      b.onclick = function () { runAsk(b.textContent); };
    });
  }

  function getJwtToken() {
    try { return localStorage.getItem('vaanimarg_jwt') || ''; } catch (e) { return ''; }
  }
  function setJwtToken(tok) {
    try {
      if (tok) localStorage.setItem('vaanimarg_jwt', tok);
      else localStorage.removeItem('vaanimarg_jwt');
    } catch (e) {}
  }
  async function authFetch(path, opts) {
    opts = opts || {};
    var headers = Object.assign({}, opts.headers || {});
    var tok = getJwtToken();
    if (tok) headers.Authorization = 'Bearer ' + tok;
    return fetch(API_BASE + path, Object.assign({}, opts, { headers: headers }));
  }

  async function refreshAuthAndNotifications() {
    if (!getJwtToken()) {
      state.authUser = null;
      var b = document.getElementById('notifUnreadBadge');
      if (b) b.hidden = true;
      return null;
    }
    try {
      var r = await authFetch('/auth/me');
      if (!r.ok) {
        if (r.status === 401) { setJwtToken(''); state.authUser = null; }
        return null;
      }
      var me = await r.json();
      state.authUser = me;
      var badge = document.getElementById('notifUnreadBadge');
      if (badge) {
        var u = Number(me.unread_notifications || 0);
        badge.textContent = String(u);
        badge.hidden = u <= 0;
      }
      return me;
    } catch (e) { return null; }
  }

  var CONTRIB_INTEREST_OPTIONS = [
    ['pothole', 'Potholes / Damaged Roads'],
    ['traffic_congestion', 'Traffic Congestion'],
    ['roadblock', 'Roadblocks / Diversions'],
    ['auto_stand', 'New Roads / Auto Stands'],
    ['map_correction', 'Map Corrections'],
    ['damaged_road', 'Photo Reports']
  ];

  async function openAccountRoleModal() {
    var me = await refreshAuthAndNotifications();
    if (!me) {
      var html =
        '<div class="space-y-3">' +
        '<div class="flex gap-1 bg-zinc-100 p-1 rounded-xl text-xs font-semibold">' +
        '<button type="button" id="authTabLogin" class="flex-1 py-1.5 rounded-lg bg-white text-zinc-900 shadow-sm">Sign In</button>' +
        '<button type="button" id="authTabReg" class="flex-1 py-1.5 rounded-lg text-zinc-600">Create Account</button>' +
        '</div>' +
        '<div id="authFormBody" class="space-y-2.5">' +
        '<input id="authEmail" type="email" placeholder="Email address" class="w-full px-3 py-2 rounded-xl border border-zinc-200 text-xs" />' +
        '<input id="authPass" type="password" placeholder="Password (min 6 chars)" class="w-full px-3 py-2 rounded-xl border border-zinc-200 text-xs" />' +
        '<div id="authRegFields" hidden class="space-y-2.5">' +
        '<input id="authName" type="text" placeholder="Full name" class="w-full px-3 py-2 rounded-xl border border-zinc-200 text-xs" />' +
        '<input id="authPhone" type="tel" placeholder="Mobile number (optional)" class="w-full px-3 py-2 rounded-xl border border-zinc-200 text-xs" />' +
        '<div class="p-2.5 rounded-xl bg-slate-50 border border-zinc-200 space-y-1.5">' +
        '<div class="text-[11px] font-bold text-zinc-700">Account Type</div>' +
        '<div class="flex gap-2 text-xs">' +
        '<label class="flex-1 flex items-center gap-1.5 p-2 rounded-lg bg-white border border-zinc-200 cursor-pointer"><input type="radio" name="regRole" value="traveller" checked /> <span>Traveller</span></label>' +
        '<label class="flex-1 flex items-center gap-1.5 p-2 rounded-lg bg-white border border-zinc-200 cursor-pointer"><input type="radio" name="regRole" value="contributor" /> <span>Contributor</span></label>' +
        '</div></div>' +
        '<div id="regContribBox" hidden class="space-y-2 p-2.5 rounded-xl border border-zinc-200 bg-white">' +
        '<div class="text-[11px] font-semibold text-zinc-700">Traveller access activates immediately; Contributor permissions await Admin review.</div>' +
        '<textarea id="regReason" rows="2" placeholder="Why do you want to become a Contributor? (min 15 chars)" class="w-full px-2.5 py-2 rounded-lg border border-zinc-200 text-xs"></textarea>' +
        '<div class="grid grid-cols-2 gap-1 text-[11px]">' +
        CONTRIB_INTEREST_OPTIONS.map(function (it) {
          return '<label class="flex items-center gap-1.5"><input type="checkbox" class="reg-interest" value="' + it[0] + '" /><span>' + escapeHtml(it[1]) + '</span></label>';
        }).join('') +
        '</div>' +
        '<label class="flex items-start gap-2 text-[11px] text-zinc-700"><input id="regGuidelines" type="checkbox" class="mt-0.5" /><span>I accept the Contributor Community Guidelines (accurate, verified local reports only).</span></label>' +
        '</div></div>' +
        '<button id="authSubmitBtn" type="button" class="w-full py-2.5 rounded-xl bg-zinc-900 text-white text-xs font-semibold">Sign In</button>' +
        '<div id="authMsg" class="text-[11px] text-red-600"></div>' +
        '</div></div>';
      openFeatureModal('👤 Account & Role Access', html);
      var isReg = false;
      document.getElementById('authTabLogin').onclick = function () {
        isReg = false;
        document.getElementById('authTabLogin').className = 'flex-1 py-1.5 rounded-lg bg-white text-zinc-900 shadow-sm';
        document.getElementById('authTabReg').className = 'flex-1 py-1.5 rounded-lg text-zinc-600';
        document.getElementById('authRegFields').hidden = true;
        document.getElementById('authSubmitBtn').textContent = 'Sign In';
      };
      document.getElementById('authTabReg').onclick = function () {
        isReg = true;
        document.getElementById('authTabReg').className = 'flex-1 py-1.5 rounded-lg bg-white text-zinc-900 shadow-sm';
        document.getElementById('authTabLogin').className = 'flex-1 py-1.5 rounded-lg text-zinc-600';
        document.getElementById('authRegFields').hidden = false;
        document.getElementById('authSubmitBtn').textContent = 'Create Account';
      };
      Array.prototype.forEach.call(document.querySelectorAll('input[name="regRole"]'), function (r) {
        r.onchange = function () {
          document.getElementById('regContribBox').hidden = r.value !== 'contributor';
        };
      });
      document.getElementById('authSubmitBtn').onclick = async function () {
        var msgEl = document.getElementById('authMsg');
        msgEl.textContent = '';
        var email = document.getElementById('authEmail').value.trim();
        var password = document.getElementById('authPass').value;
        try {
          if (!isReg) {
            var r = await fetch(API_BASE + '/auth/login', {
              method: 'POST', headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ email: email, password: password })
            });
            var d = await r.json();
            if (!r.ok) { msgEl.textContent = d.detail || 'Sign in failed'; return; }
            setJwtToken(d.access_token);
            await refreshAuthAndNotifications();
            showToast('Signed in as ' + d.user.name);
            openAccountRoleModal();
          } else {
            var roleSel = (document.querySelector('input[name="regRole"]:checked') || {}).value || 'traveller';
            var interests = Array.prototype.filter.call(document.querySelectorAll('.reg-interest'), function (c) { return c.checked; }).map(function (c) { return c.value; });
            var payload = {
              email: email,
              password: password,
              name: document.getElementById('authName').value.trim(),
              phone: document.getElementById('authPhone').value.trim(),
              intended_role: roleSel,
              reason: document.getElementById('regReason').value.trim(),
              contribution_interests: interests,
              guidelines_accepted: !!document.getElementById('regGuidelines').checked
            };
            var rr = await fetch(API_BASE + '/auth/register', {
              method: 'POST', headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify(payload)
            });
            var rd = await rr.json();
            if (!rr.ok) { msgEl.textContent = rd.detail || 'Registration failed'; return; }
            setJwtToken(rd.access_token);
            await refreshAuthAndNotifications();
            showToast(rd.message || 'Account created!');
            openAccountRoleModal();
          }
        } catch (e) { msgEl.textContent = 'Network error'; }
      };
      return;
    }

    var roles = me.roles || ['traveller'];
    var isContrib = roles.indexOf('contributor') >= 0 || roles.indexOf('admin') >= 0;
    var app = me.latest_application;
    var roleBadges = roles.map(function (r) {
      return '<span class="px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ' + (r === 'admin' ? 'bg-zinc-900 text-white' : (r === 'contributor' ? 'bg-blue-50 text-blue-800 border border-blue-200' : 'bg-zinc-100 text-zinc-700')) + '">' + escapeHtml(r) + '</span>';
    }).join(' ');
    var probHtml = me.contributor_probation
      ? '<div class="p-2 rounded-xl bg-amber-50 border border-amber-200 text-[11px] text-amber-900 font-semibold">Probation Active · ' + me.probation_remaining + ' of ' + me.probation_limit + ' verified submissions remaining</div>'
      : '';

    var appBlock = '';
    if (isContrib) {
      appBlock = '<div class="p-2.5 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-900 font-semibold">✓ Contributor access enabled (inherits all Traveller features).</div>';
    } else if (app && app.status === 'PENDING') {
      appBlock = '<div class="p-2.5 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900"><strong>Application Under Review</strong> · Submitted ' + escapeHtml((app.submitted_at || '').slice(0, 10)) + '</div>';
    } else if (app && app.status === 'INFO_REQUESTED') {
      appBlock =
        '<div class="p-2.5 rounded-xl bg-blue-50 border border-blue-200 text-xs text-blue-900 space-y-2">' +
        '<div><strong>More Info Requested by Admin:</strong> ' + escapeHtml(app.info_request_comments || app.admin_remarks || 'Please clarify your reason.') + '</div>' +
        '<textarea id="resubReason" rows="2" class="w-full px-2.5 py-2 rounded-lg border border-blue-200 bg-white text-xs">' + escapeHtml(app.reason || '') + '</textarea>' +
        '<button id="resubBtn" type="button" class="w-full py-2 rounded-lg bg-zinc-900 text-white text-xs font-semibold">Update &amp; Resubmit</button>' +
        '</div>';
    } else {
      var rejNote = (app && app.status === 'REJECTED')
        ? '<div class="p-2 rounded-xl bg-red-50 border border-red-200 text-[11px] text-red-900 mb-2">Previous application rejected: <strong>' + escapeHtml(app.rejection_reason || '') + '</strong>' + (app.reapply_after ? (' · Eligible after ' + escapeHtml(app.reapply_after.slice(0, 10))) : '') + '</div>'
        : '';
      appBlock = rejNote +
        '<div class="p-3 rounded-xl border border-zinc-200 bg-slate-50 space-y-2">' +
        '<div class="font-bold text-xs text-zinc-900">Become a Contributor</div>' +
        '<div class="text-[11px] text-zinc-600">Pre-filled for ' + escapeHtml(me.name) + ' (' + escapeHtml(me.email) + ')</div>' +
        '<textarea id="applyReason" rows="2" placeholder="Explain why you want to contribute road &amp; transit reports (min 15 chars)…" class="w-full px-2.5 py-2 rounded-lg border border-zinc-200 bg-white text-xs"></textarea>' +
        '<div class="grid grid-cols-2 gap-1 text-[11px]">' +
        CONTRIB_INTEREST_OPTIONS.map(function (it) {
          return '<label class="flex items-center gap-1.5"><input type="checkbox" class="apply-interest" value="' + it[0] + '" /><span>' + escapeHtml(it[1]) + '</span></label>';
        }).join('') +
        '</div>' +
        '<label class="flex items-start gap-2 text-[11px] text-zinc-700"><input id="applyGuidelines" type="checkbox" class="mt-0.5" /><span>I accept the Contributor Community Guidelines.</span></label>' +
        '<button id="applySubmitBtn" type="button" class="w-full py-2 rounded-xl bg-zinc-900 text-white text-xs font-semibold">' + ((app && app.status === 'REJECTED') ? 'Reapply as Contributor' : 'Submit Contributor Application') + '</button>' +
        '</div>';
    }

    var profileHtml =
      '<div class="space-y-3 text-xs">' +
      '<div class="p-3 rounded-xl border border-zinc-200 bg-white space-y-1">' +
      '<div class="flex items-center justify-between"><span class="font-bold text-sm text-zinc-900">' + escapeHtml(me.name) + '</span><span class="text-[10px] text-zinc-400">ID #' + escapeHtml(String(me.user_id || '')) + '</span></div>' +
      '<div class="text-zinc-600">' + escapeHtml(me.email) + '</div>' +
      '<div class="flex flex-wrap gap-1 pt-1">' + roleBadges + '</div>' +
      '<div class="pt-1.5 flex items-center gap-2">' +
      (me.phone_verified ? '<span class="text-[11px] text-emerald-700 font-semibold">✓ Mobile Verified (' + escapeHtml(me.phone || '') + ')</span>' : '<input id="verifyPhoneInp" type="tel" value="' + escapeHtml(me.phone || '') + '" placeholder="Mobile number" class="flex-1 px-2 py-1 rounded-lg border border-zinc-200 text-xs" /><button id="verifyPhoneBtn" type="button" class="px-2.5 py-1 rounded-lg bg-zinc-900 text-white text-[11px] font-semibold">Verify</button>') +
      '</div></div>' +
      probHtml +
      appBlock +
      '<button id="roleSignOutBtn" type="button" class="w-full py-2 rounded-xl border border-zinc-200 text-red-700 text-xs font-semibold hover:bg-red-50">Sign Out</button>' +
      '</div>';

    openFeatureModal('👤 Account & Role Profile', profileHtml);
    var vpBtn = document.getElementById('verifyPhoneBtn');
    if (vpBtn) {
      vpBtn.onclick = async function () {
        var ph = document.getElementById('verifyPhoneInp').value.trim();
        var r = await authFetch('/auth/verify-phone', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ phone: ph }) });
        if (r.ok) { showToast('Mobile verified!'); openAccountRoleModal(); }
        else { var d = await r.json(); showToast(d.detail || 'Invalid phone'); }
      };
    }
    var subBtn = document.getElementById('applySubmitBtn');
    if (subBtn) {
      subBtn.onclick = async function () {
        var interests = Array.prototype.filter.call(document.querySelectorAll('.apply-interest'), function (c) { return c.checked; }).map(function (c) { return c.value; });
        var r = await authFetch('/contributor-applications', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            reason: document.getElementById('applyReason').value.trim(),
            contribution_interests: interests,
            guidelines_accepted: !!document.getElementById('applyGuidelines').checked
          })
        });
        var d = await r.json();
        if (!r.ok) { showToast(d.detail || 'Submission failed'); return; }
        showToast(d.message || 'Application submitted!');
        openAccountRoleModal();
      };
    }
    var resubBtn = document.getElementById('resubBtn');
    if (resubBtn && app) {
      resubBtn.onclick = async function () {
        var r = await authFetch('/contributor-applications/' + encodeURIComponent(app.application_id) + '/resubmit', {
          method: 'PUT', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            reason: document.getElementById('resubReason').value.trim(),
            contribution_interests: app.contribution_interests && app.contribution_interests.length ? app.contribution_interests : ['pothole'],
            guidelines_accepted: true
          })
        });
        var d = await r.json();
        if (!r.ok) { showToast(d.detail || 'Resubmit failed'); return; }
        showToast('Application resubmitted!');
        openAccountRoleModal();
      };
    }
    document.getElementById('roleSignOutBtn').onclick = function () {
      setJwtToken(''); state.authUser = null; closeFeatureModal(); showToast('Signed out');
    };
  }

  async function openContributorWorkspaceModal() {
    var me = await refreshAuthAndNotifications();
    if (!me) { openAccountRoleModal(); return; }
    var roles = me.roles || [];
    var isContrib = roles.indexOf('contributor') >= 0 || roles.indexOf('admin') >= 0;
    if (!isContrib) {
      showToast('Contributor approval required. Apply in Account & Role Access.');
      openAccountRoleModal();
      return;
    }
    var c = map ? map.getCenter() : { lat: CORRIDOR_CENTER[0], lng: CORRIDOR_CENTER[1] };
    var html =
      '<div class="space-y-3 text-xs">' +
      '<div class="flex gap-1 bg-zinc-100 p-1 rounded-xl font-semibold">' +
      '<button type="button" id="cwTabSubmit" class="flex-1 py-1.5 rounded-lg bg-white text-zinc-900 shadow-sm">Submit Report</button>' +
      '<button type="button" id="cwTabHist" class="flex-1 py-1.5 rounded-lg text-zinc-600">My Contributions</button>' +
      '</div>' +
      '<div id="cwSubmitPane" class="space-y-2.5">' +
      '<select id="cwType" class="w-full px-3 py-2 rounded-xl border border-zinc-200 bg-white text-xs">' +
      '<option value="pothole">🕳️ Pothole</option><option value="damaged_road">⚠️ Damaged Road</option>' +
      '<option value="traffic_congestion">🚗 Traffic Congestion</option><option value="roadblock">🚧 Roadblock</option>' +
      '<option value="diversion">↪️ Diversion</option><option value="auto_stand">🛺 Auto Stand</option>' +
      '<option value="new_road">🛣️ New Road Suggestion</option><option value="map_correction">📍 Map Correction</option>' +
      '</select>' +
      '<textarea id="cwDesc" rows="2" placeholder="Describe the road condition or correction…" class="w-full px-3 py-2 rounded-xl border border-zinc-200 text-xs"></textarea>' +
      '<div class="grid grid-cols-2 gap-1.5">' +
      '<input id="cwLat" type="number" step="0.00001" value="' + Number(c.lat).toFixed(5) + '" class="px-2.5 py-2 rounded-xl border border-zinc-200 text-xs" />' +
      '<input id="cwLon" type="number" step="0.00001" value="' + Number(c.lng).toFixed(5) + '" class="px-2.5 py-2 rounded-xl border border-zinc-200 text-xs" />' +
      '</div>' +
      '<input id="cwPhoto" type="file" accept="image/jpeg,image/png,image/webp" class="w-full text-[11px]" />' +
      '<button id="cwSubmitBtn" type="button" class="w-full py-2.5 rounded-xl bg-zinc-900 text-white font-semibold">Submit for Verification</button>' +
      '</div>' +
      '<div id="cwHistPane" hidden class="space-y-2 max-h-64 overflow-y-auto"></div>' +
      '</div>';
    openFeatureModal('🚧 Contributor Workspace', html);
    document.getElementById('cwTabSubmit').onclick = function () {
      document.getElementById('cwSubmitPane').hidden = false;
      document.getElementById('cwHistPane').hidden = true;
    };
    document.getElementById('cwTabHist').onclick = async function () {
      document.getElementById('cwSubmitPane').hidden = true;
      var hp = document.getElementById('cwHistPane');
      hp.hidden = false;
      hp.textContent = 'Loading…';
      var r = await authFetch('/contributions/me');
      var d = r.ok ? await r.json() : { contributions: [] };
      hp.innerHTML = (d.contributions || []).map(function (it) {
        return '<div class="p-2.5 rounded-xl border border-zinc-200 bg-slate-50 space-y-1">' +
          '<div class="flex justify-between font-bold"><span>' + escapeHtml(it.contribution_type) + '</span><span>' + escapeHtml(it.verification_status) + '</span></div>' +
          '<div class="text-zinc-600">' + escapeHtml(it.description) + '</div>' +
          (it.review_remarks ? '<div class="text-[11px] text-zinc-500">Admin: ' + escapeHtml(it.review_remarks) + '</div>' : '') +
          '</div>';
      }).join('') || 'No contributions submitted yet.';
    };
    document.getElementById('cwSubmitBtn').onclick = async function () {
      var fd = new FormData();
      fd.append('contribution_type', document.getElementById('cwType').value);
      fd.append('description', document.getElementById('cwDesc').value.trim());
      fd.append('latitude', document.getElementById('cwLat').value);
      fd.append('longitude', document.getElementById('cwLon').value);
      var f = document.getElementById('cwPhoto').files[0];
      if (f) fd.append('photo', f);
      var r = await authFetch('/contributions', { method: 'POST', body: fd });
      var d = await r.json();
      if (!r.ok) { showToast(d.detail || 'Submission failed'); return; }
      showToast(d.message || 'Submitted!');
      document.getElementById('cwTabHist').click();
    };
  }

  async function openNotificationsModal() {
    var me = await refreshAuthAndNotifications();
    if (!me) { openAccountRoleModal(); return; }
    var r = await authFetch('/notifications');
    var d = r.ok ? await r.json() : { notifications: [] };
    var html = '<div class="space-y-2 max-h-72 overflow-y-auto">' +
      ((d.notifications || []).map(function (n) {
        return '<div class="p-2.5 rounded-xl border ' + (n.is_read ? 'border-zinc-200 bg-white' : 'border-zinc-900 bg-slate-50') + ' space-y-1">' +
          '<div class="flex justify-between font-bold text-xs"><span>' + escapeHtml(n.title) + '</span>' +
          (!n.is_read ? '<button type="button" data-nid="' + escapeHtml(n.notification_id) + '" class="n-read text-[10px] underline">Mark read</button>' : '') +
          '</div><div class="text-[11px] text-zinc-600">' + escapeHtml(n.message) + '</div></div>';
      }).join('') || '<p class="text-xs text-zinc-500">No notifications yet.</p>') + '</div>';
    openFeatureModal('🔔 Notifications', html);
    Array.prototype.forEach.call(document.querySelectorAll('.n-read'), function (b) {
      b.onclick = async function () {
        await authFetch('/notifications/' + encodeURIComponent(b.getAttribute('data-nid')) + '/read', { method: 'POST' });
        openNotificationsModal();
      };
    });
  }

  async function openAdminDashboardModal() {
    var me = await refreshAuthAndNotifications();
    if (!me || (me.roles || []).indexOf('admin') < 0) {
      showToast('Admin sign-in required.');
      openAccountRoleModal();
      return;
    }
    var html =
      '<div class="space-y-3 text-xs">' +
      '<div class="flex gap-1 bg-zinc-100 p-1 rounded-xl font-semibold overflow-x-auto">' +
      '<button type="button" data-atab="apps" class="adm-tab px-2.5 py-1.5 rounded-lg bg-white text-zinc-900 shadow-sm shrink-0">Requests</button>' +
      '<button type="button" data-atab="contribs" class="adm-tab px-2.5 py-1.5 rounded-lg text-zinc-600 shrink-0">Verification</button>' +
      '<button type="button" data-atab="logs" class="adm-tab px-2.5 py-1.5 rounded-lg text-zinc-600 shrink-0">Audit Logs</button>' +
      '</div>' +
      '<div id="admBody" class="space-y-2.5 max-h-[60vh] overflow-y-auto">Loading…</div>' +
      '</div>';
    openFeatureModal('⚖️ Admin Dashboard', html);
    var admBody = document.getElementById('admBody');

    async function loadAppsTab() {
      var r = await authFetch('/admin/contributor-applications');
      var d = r.ok ? await r.json() : { summary: {}, applications: [] };
      var s = d.summary || {};
      admBody.innerHTML =
        '<div class="grid grid-cols-4 gap-1.5 text-center">' +
        '<div class="p-2 rounded-xl bg-slate-50 border border-zinc-200"><div class="font-bold">' + (s.total || 0) + '</div><div class="text-[10px] text-zinc-500">Total</div></div>' +
        '<div class="p-2 rounded-xl bg-amber-50 border border-amber-200"><div class="font-bold">' + (s.pending || 0) + '</div><div class="text-[10px]">Pending</div></div>' +
        '<div class="p-2 rounded-xl bg-emerald-50 border border-emerald-200"><div class="font-bold">' + (s.approved || 0) + '</div><div class="text-[10px]">Approved</div></div>' +
        '<div class="p-2 rounded-xl bg-red-50 border border-red-200"><div class="font-bold">' + (s.rejected || 0) + '</div><div class="text-[10px]">Rejected</div></div>' +
        '</div>' +
        '<div class="space-y-1.5">' +
        ((d.applications || []).map(function (a) {
          return '<button type="button" data-appid="' + escapeHtml(a.application_id) + '" class="adm-app-item w-full text-left p-2.5 rounded-xl border border-zinc-200 hover:bg-zinc-50">' +
            '<div class="flex justify-between font-bold"><span>' + escapeHtml(a.applicant_name) + '</span><span>' + escapeHtml(a.status) + ' · ' + a.evaluation_score + '/100</span></div>' +
            '<div class="text-[11px] text-zinc-500">' + escapeHtml(a.applicant_email) + '</div></button>';
        }).join('') || '<p class="text-zinc-500">No applications yet.</p>') + '</div>';
      Array.prototype.forEach.call(admBody.querySelectorAll('.adm-app-item'), function (btn) {
        btn.onclick = async function () {
          var id = btn.getAttribute('data-appid');
          var dr = await authFetch('/admin/contributor-applications/' + encodeURIComponent(id));
          if (!dr.ok) return;
          var a = (await dr.json()).application;
          var bd = a.evaluation_breakdown || {};
          admBody.innerHTML =
            '<button type="button" id="admBackApps" class="text-[11px] underline text-zinc-600">← Back to queue</button>' +
            '<div class="p-2.5 rounded-xl border border-zinc-200 bg-slate-50 space-y-1">' +
            '<div class="font-bold">' + escapeHtml(a.applicant_name) + ' (' + escapeHtml(a.status) + ')</div>' +
            '<div class="text-[11px] text-zinc-600">' + escapeHtml(a.applicant_email) + ' · Violations: ' + (bd.verified_violations || 0) + '</div>' +
            '<div class="text-[11px]">Reason: ' + escapeHtml(a.reason) + '</div></div>' +
            '<div class="p-2.5 rounded-xl border border-zinc-200 space-y-1.5">' +
            '<div class="flex justify-between font-bold"><span>Advisory Score (Not Auto-Decided)</span><span>' + (bd.total_score || 0) + '/100 · ' + escapeHtml(bd.advisory_band || '') + '</span></div>' +
            (bd.is_new_applicant ? '<div class="text-[10px] text-blue-700 font-semibold">New Applicant — Neutral Baseline (12/20)</div>' : '') +
            (bd.criteria || []).map(function (cr) {
              var pct = Math.round((cr.score / cr.max) * 100);
              return '<div><div class="flex justify-between text-[10px]"><span>' + escapeHtml(cr.label) + '</span><span>' + cr.score + '/' + cr.max + '</span></div>' +
                '<div class="h-1.5 bg-zinc-100 rounded-full overflow-hidden"><div class="h-full bg-zinc-900" style="width:' + pct + '%"></div></div></div>';
            }).join('') + '</div>' +
            '<textarea id="admRemarks" rows="2" placeholder="Admin remarks / rejection reason (required for Reject)…" class="w-full px-2.5 py-2 rounded-xl border border-zinc-200 text-xs"></textarea>' +
            '<div class="grid grid-cols-3 gap-1.5">' +
            '<button type="button" data-dec="APPROVE" class="adm-rev-btn py-2 rounded-xl bg-emerald-700 text-white font-semibold">Approve</button>' +
            '<button type="button" data-dec="REQUEST_MORE_INFO" class="adm-rev-btn py-2 rounded-xl bg-amber-600 text-white font-semibold">More Info</button>' +
            '<button type="button" data-dec="REJECT" class="adm-rev-btn py-2 rounded-xl bg-red-600 text-white font-semibold">Reject</button>' +
            '</div>';
          document.getElementById('admBackApps').onclick = loadAppsTab;
          Array.prototype.forEach.call(admBody.querySelectorAll('.adm-rev-btn'), function (rb) {
            rb.onclick = async function () {
              var dec = rb.getAttribute('data-dec');
              var rem = document.getElementById('admRemarks').value.trim();
              var rr = await authFetch('/admin/contributor-applications/' + encodeURIComponent(id) + '/review', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ decision: dec, admin_remarks: rem, rejection_reason: dec === 'REJECT' ? rem : '' })
              });
              var rd = await rr.json();
              if (!rr.ok) { showToast(rd.detail || 'Review failed'); return; }
              showToast('Application ' + rd.status);
              loadAppsTab();
            };
          });
        };
      });
    }

    async function loadContribsTab() {
      var r = await authFetch('/admin/contributions');
      var d = r.ok ? await r.json() : { contributions: [] };
      admBody.innerHTML = (d.contributions || []).map(function (c) {
        return '<div class="p-2.5 rounded-xl border border-zinc-200 bg-white space-y-1.5">' +
          '<div class="flex justify-between font-bold"><span>' + escapeHtml(c.contribution_type) + (c.is_probation_submission ? ' (Probation)' : '') + '</span><span>' + escapeHtml(c.verification_status) + '</span></div>' +
          '<div class="text-zinc-600">' + escapeHtml(c.description) + '</div>' +
          '<div class="flex gap-1.5">' +
          '<button type="button" data-cid="' + escapeHtml(c.contribution_id) + '" data-cdec="APPROVED" class="adm-crev flex-1 py-1.5 rounded-lg bg-zinc-900 text-white text-[11px] font-semibold">Approve</button>' +
          '<button type="button" data-cid="' + escapeHtml(c.contribution_id) + '" data-cdec="FLAGGED" class="adm-crev flex-1 py-1.5 rounded-lg border border-amber-300 text-amber-800 text-[11px] font-semibold">Flag</button>' +
          '<button type="button" data-cid="' + escapeHtml(c.contribution_id) + '" data-cdec="REJECTED" class="adm-crev flex-1 py-1.5 rounded-lg border border-red-300 text-red-700 text-[11px] font-semibold">Reject</button>' +
          '</div></div>';
      }).join('') || 'No contributions in queue.';
      Array.prototype.forEach.call(admBody.querySelectorAll('.adm-crev'), function (b) {
        b.onclick = async function () {
          var rr = await authFetch('/admin/contributions/' + encodeURIComponent(b.getAttribute('data-cid')) + '/review', {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ decision: b.getAttribute('data-cdec'), remarks: 'Reviewed by Admin' })
          });
          if (rr.ok) { showToast('Updated!'); loadContribsTab(); }
        };
      });
    }

    async function loadLogsTab() {
      var r = await authFetch('/admin/audit-logs');
      var d = r.ok ? await r.json() : { logs: [] };
      admBody.innerHTML = (d.logs || []).map(function (l) {
        return '<div class="p-2 rounded-lg border border-zinc-200 bg-slate-50"><strong>' + escapeHtml(l.action) + '</strong> · ' + escapeHtml(l.user_email) + '<div class="text-[10px] text-zinc-400">' + escapeHtml(l.target) + ' · ' + escapeHtml(l.timestamp) + '</div></div>';
      }).join('') || 'No logs.';
    }

    Array.prototype.forEach.call(document.querySelectorAll('.adm-tab'), function (tb) {
      tb.onclick = function () {
        var tname = tb.getAttribute('data-atab');
        if (tname === 'apps') loadAppsTab();
        else if (tname === 'contribs') loadContribsTab();
        else loadLogsTab();
      };
    });
    loadAppsTab();
  }

  function openCrowdsourceModal(customLatLng, modeType, existingPlace) {
    var c = customLatLng || (map ? map.getCenter() : { lat: CORRIDOR_CENTER[0], lng: CORRIDOR_CENTER[1] });
    var lat = Number(c.lat), lon = Number(c.lng != null ? c.lng : c.lon);
    var isEdit = modeType === 'edit';
    var isBiz = modeType === 'business';
    var ex = existingPlace || {};
    var savedJwt = '';
    try { savedJwt = localStorage.getItem('vaanimarg_jwt') || ''; } catch (e) {}

    var editMarker = null;
    if (map) {
      editMarker = L.marker([lat, lon], { draggable: true, zIndexOffset: 990 }).addTo(map);
      editMarker.on('dragend', function () {
        var ll = editMarker.getLatLng();
        lat = ll.lat; lon = ll.lng;
        var pinEl = document.getElementById('csPinCoords');
        if (pinEl) pinEl.textContent = lat.toFixed(5) + ', ' + lon.toFixed(5);
      });
    }

    var html =
      '<div class="space-y-2.5">' +
      '<div class="flex items-center justify-between text-[11px] text-zinc-600 bg-slate-50 border border-zinc-200 rounded-xl px-2.5 py-1.5">' +
      '<span>Pin: <strong id="csPinCoords">' + lat.toFixed(5) + ', ' + lon.toFixed(5) + '</strong></span>' +
      '<button id="csPickOnMap" type="button" class="px-2 py-0.5 rounded-lg bg-white border border-zinc-200 font-semibold text-zinc-900 hover:bg-zinc-100">📍 Pick on Map</button></div>' +
      '<input id="csName" type="text" value="' + escapeHtml(ex.name || '') + '" placeholder="' + (isEdit ? 'Updated place name' : (isBiz ? 'Business / Auto Stand name' : 'Place / Landmark name')) + '" class="w-full px-3 py-2 rounded-xl border border-zinc-200 text-xs" />' +
      '<input id="csAlias" type="text" value="' + escapeHtml(ex.local_name || '') + '" placeholder="Local / Telugu alias (optional)" class="w-full px-3 py-2 rounded-xl border border-zinc-200 text-xs" />' +
      '<select id="csType" class="w-full px-3 py-2 rounded-xl border border-zinc-200 text-xs bg-white">' +
      '<option value="auto_stand">🛺 Auto Stand</option><option value="bus_stop">🚌 Bus Stop</option><option value="marketplace">🏪 Market / Shop</option><option value="hospital">🏥 Hospital</option><option value="college">🎓 College</option><option value="temple">🛕 Temple</option><option value="place">📍 Landmark</option>' +
      '</select>' +
      '<div class="grid grid-cols-2 gap-2">' +
      '<input id="csFare" type="number" value="' + escapeHtml(ex.fare_inr != null ? String(ex.fare_inr) : '15') + '" placeholder="Fare ₹" class="px-3 py-2 rounded-xl border border-zinc-200 text-xs" />' +
      '<input id="csCutoff" type="text" value="' + escapeHtml(ex.cutoff_time || '19:30') + '" placeholder="Cutoff (19:30)" class="px-3 py-2 rounded-xl border border-zinc-200 text-xs" />' +
      '</div>' +
      '<textarea id="csNotes" rows="2" placeholder="Notes / nearby landmark (optional)" class="w-full px-3 py-2 rounded-xl border border-zinc-200 text-xs">' + escapeHtml(ex.notes || '') + '</textarea>' +
      '<button id="csSubmitBtn" type="button" class="w-full py-2.5 rounded-xl bg-zinc-900 text-white text-xs font-semibold">' + (isEdit ? 'Save Map Edit' : 'Submit Place') + '</button>' +
      '<div id="csMsg" class="text-[11px] text-zinc-600"></div></div>';
    openFeatureModal(isEdit ? '✏️ ' + t('editMap') : (isBiz ? '🏪 ' + t('addBusiness') : '➕ ' + t('addMissingPlace')), html);

    if (ex.category) {
      var sel = document.getElementById('csType');
      if (sel && Array.prototype.some.call(sel.options, function (o) { return o.value === ex.category; })) sel.value = ex.category;
    }

    var fmClose = document.getElementById('featureModalClose');
    var origClose = fmClose.onclick;
    fmClose.onclick = function () {
      if (editMarker && map) map.removeLayer(editMarker);
      if (origClose) origClose();
    };

    document.getElementById('csPickOnMap').onclick = function () {
      if (!map) return;
      showToast('Click anywhere on the map to set coordinates (or drag the pin).');
      map.once('click', function (ev) {
        lat = ev.latlng.lat; lon = ev.latlng.lng;
        if (editMarker) editMarker.setLatLng([lat, lon]);
        var pinEl = document.getElementById('csPinCoords');
        if (pinEl) pinEl.textContent = lat.toFixed(5) + ', ' + lon.toFixed(5);
      });
    };

    document.getElementById('csSubmitBtn').onclick = async function () {
      var name = document.getElementById('csName').value.trim();
      if (!name) { document.getElementById('csName').focus(); return; }
      var aliasVal = document.getElementById('csAlias').value.trim();
      var catVal = document.getElementById('csType').value;
      var notesVal = document.getElementById('csNotes').value.trim();
      var headers = { 'Content-Type': 'application/json' };
      if (savedJwt) headers.Authorization = 'Bearer ' + savedJwt;

      var endpoint = isEdit ? (API_BASE + '/map/edit') : (API_BASE + '/crowdsource');
      var bodyPayload = {
        name: name, lat: lat, lon: lon,
        aliases: aliasVal ? [aliasVal] : [],
        type: catVal,
        fare_inr: Number(document.getElementById('csFare').value || 15),
        cutoff_time: document.getElementById('csCutoff').value || '19:30',
        notes: notesVal
      };
      if (isEdit && (ex.stop_id || ex.id || ex.place_id)) {
        bodyPayload.stop_id = ex.stop_id || ex.id || ex.place_id;
      }

      try {
        var r = await fetch(endpoint, { method: 'POST', headers: headers, body: JSON.stringify(bodyPayload) });
        if (!r.ok) {
          var errD = await r.json().catch(function () { return {}; });
          document.getElementById('csMsg').textContent = r.status + ': ' + (errD.detail || 'Could not save.');
          return;
        }
        var d = await r.json();
        if (editMarker && map) map.removeLayer(editMarker);

        var newFeat = { id: (d.stop && d.stop.stop_id) || ('user-' + Date.now()), name: name, local_name: aliasVal, category: catVal, lat: lat, lon: lon, source: isEdit ? 'community_edit' : 'community_crowdsource' };
        if (map && state.layerGroups.landmarks) {
          var newM = L.marker([lat, lon], { icon: labeledPoiIcon(newFeat, catVal), zIndexOffset: 750 });
          newM.on('click', function () { openFloatingCard(newFeat, newM); });
          state.layerGroups.landmarks.addLayer(newM);
        }

        var contribs = state.contributions || [];
        contribs.unshift({ name: name, lat: lat, lon: lon, type: catVal, action: isEdit ? 'edit' : 'add', at: new Date().toISOString() });
        state.contributions = contribs;
        saveStorage(STORAGE_KEYS.contributions, contribs);
        syncGoogleAccountData();
        closeFeatureModal();
        showToast(isEdit ? 'Map edit saved!' : 'Place added to map!');
        fetchMapFeatures();
      } catch (e) {
        document.getElementById('csMsg').textContent = 'Could not submit right now.';
      }
    };
  }

  var _alightWatchId = null;
  var _alightTriggeredFor = null;

  async function triggerAlightAlert(dest, distM) {
    var banner = document.getElementById('alightBanner');
    var bannerTxt = document.getElementById('alightBannerText');
    var msg = t('alightAlert500m') + ' (' + Math.round(distM) + 'm)';
    if (banner && bannerTxt) {
      bannerTxt.textContent = msg;
      banner.hidden = false;
    }
    var playedOfflineChime = false;
    if (window.VaaniOffline) {
      try {
        var bundle = await window.VaaniOffline.loadBundle();
        if (bundle && bundle.chime_wav_base64) {
          var chime = new Audio('data:audio/wav;base64,' + bundle.chime_wav_base64);
          chime.play().catch(function () {});
          playedOfflineChime = true;
        }
      } catch (e) {}
    }
    if (!playedOfflineChime) {
      try {
        var Ctx = window.AudioContext || window.webkitAudioContext;
        if (Ctx) {
          var ctx = new Ctx();
          var osc = ctx.createOscillator();
          var gain = ctx.createGain();
          osc.type = 'sine';
          osc.frequency.value = 880;
          gain.gain.value = 0.08;
          osc.connect(gain);
          gain.connect(ctx.destination);
          osc.start();
          setTimeout(function () { osc.stop(); ctx.close().catch(function () {}); }, 250);
        }
      } catch (e) {}
    }
    if ('speechSynthesis' in window) {
      try {
        if (state.activeRec) {
          try { state.activeRec.abort(); } catch (e) {}
          state.activeRec = null;
        }
        state.isSpeaking = true;
        var u = new SpeechSynthesisUtterance(t('alightAlert500m'));
        u.lang = getSpeechLocale(state.lang);
        u.onend = function () { state.isSpeaking = false; };
        u.onerror = function () { state.isSpeaking = false; };
        window.speechSynthesis.speak(u);
      } catch (e) { state.isSpeaking = false; }
    }
  }

  function startAlightWatch(dest) {
    if (_alightWatchId != null && navigator.geolocation) {
      navigator.geolocation.clearWatch(_alightWatchId);
      _alightWatchId = null;
    }
    _alightTriggeredFor = null;
    var banner = document.getElementById('alightBanner');
    if (banner) banner.hidden = true;
    if (!dest || dest.lat == null || !navigator.geolocation) return;
    _alightWatchId = navigator.geolocation.watchPosition(function (pos) {
      var dM = haversineKm([pos.coords.latitude, pos.coords.longitude], [dest.lat, dest.lon]) * 1000.0;
      if (dM <= 500 && _alightTriggeredFor !== dest.name) {
        _alightTriggeredFor = dest.name;
        triggerAlightAlert(dest, dM);
      }
    }, function () {}, { enableHighAccuracy: true, maximumAge: 5000 });
  }

  function openOnboardingTour() {
    var steps = [
      { icon: '🎤', title: t('tour1Title'), body: t('tour1Body') },
      { icon: '🚌', title: t('tour2Title'), body: t('tour2Body') },
      { icon: '📥', title: t('tour3Title'), body: t('tour3Body') },
      { icon: '🌐', title: t('tour4Title'), body: t('tour4Body') }
    ];
    var idx = 0;
    function renderTour() {
      var s = steps[idx];
      var stepLabel = t('tourStepOf').replace('{{n}}', String(idx + 1)).replace('{{total}}', String(steps.length));
      var html = '<div class="space-y-3">' +
        '<div class="text-3xl text-center">' + s.icon + '</div>' +
        '<div class="text-sm font-bold text-zinc-900 text-center">' + escapeHtml(s.title) + '</div>' +
        '<p class="text-xs text-zinc-600 text-center leading-relaxed">' + escapeHtml(s.body) + '</p>' +
        '<div class="flex items-center justify-between pt-2">' +
        '<span class="text-[11px] text-zinc-600">' + escapeHtml(stepLabel) + '</span>' +
        '<div class="flex gap-2">' +
        (idx > 0 ? '<button id="tourPrev" type="button" class="px-3 py-1.5 rounded-lg border border-zinc-200 text-xs font-semibold">' + escapeHtml(t('tourBack')) + '</button>' : '') +
        '<button id="tourNext" type="button" class="px-3.5 py-1.5 rounded-lg bg-zinc-900 text-white text-xs font-semibold">' + escapeHtml(idx === steps.length - 1 ? t('tourDone') : t('tourNext')) + '</button>' +
        '</div></div></div>';
      openFeatureModal(t('tourTitle'), html);
      var p = document.getElementById('tourPrev');
      if (p) p.onclick = function () { idx--; renderTour(); };
      var n = document.getElementById('tourNext');
      if (n) n.onclick = function () { if (idx < steps.length - 1) { idx++; renderTour(); } else closeFeatureModal(); };
    }
    renderTour();
  }

  function handleDrawerMenu(action) {
    closeDrawer();
    if (action === 'role_account') {
      openAccountRoleModal();
      return;
    }
    if (action === 'contributor_workspace') {
      openContributorWorkspaceModal();
      return;
    }
    if (action === 'notifications') {
      openNotificationsModal();
      return;
    }
    if (action === 'admin_dashboard') {
      openAdminDashboardModal();
      return;
    }
    if (action === 'replay_tour') {
      openOnboardingTour();
      return;
    }
    if (action === 'admin_audit') {
      var tok = localStorage.getItem('vaanimarg_jwt') || '';
      var body = '<div class="space-y-2.5">' +
        '<input id="adminJwtInput" type="password" value="' + escapeHtml(tok) + '" placeholder="Paste Admin JWT Bearer token…" class="w-full px-3 py-2 rounded-xl border border-zinc-200 text-xs" />' +
        '<button id="loadAuditBtn" type="button" class="w-full py-2 rounded-xl bg-zinc-900 text-white text-xs font-semibold">Load Audit Logs</button>' +
        '<div id="auditLogList" class="space-y-1.5 max-h-60 overflow-y-auto text-[11px] text-zinc-600"></div></div>';
      openFeatureModal('🛡️ ' + t('adminAuditLog'), body);
      document.getElementById('loadAuditBtn').onclick = async function () {
        var tkn = document.getElementById('adminJwtInput').value.trim();
        localStorage.setItem('vaanimarg_jwt', tkn);
        var listEl = document.getElementById('auditLogList');
        listEl.textContent = 'Loading…';
        try {
          var r = await fetch(API_BASE + '/admin/audit-logs', { headers: { Authorization: 'Bearer ' + tkn } });
          var d = await r.json();
          if (!r.ok) { listEl.textContent = (r.status === 403 ? '403 Forbidden: Admin role required.' : (d.detail || 'Unauthorized')); return; }
          listEl.innerHTML = (d.logs || []).map(function (l) {
            return '<div class="p-2 rounded-lg border border-zinc-200 bg-slate-50"><strong>' + escapeHtml(l.action) + '</strong> · ' +
              escapeHtml(l.user_email) + ' (' + escapeHtml(l.role) + ')<div class="text-[10px] text-zinc-400">' + escapeHtml(l.target) + ' · ' + escapeHtml(l.timestamp) + '</div></div>';
          }).join('') || 'No audit logs yet.';
        } catch (e) { listEl.textContent = 'Failed to fetch audit logs.'; }
      };
      return;
    }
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
        var sessionId = 'vm_' + Date.now().toString(36);
        var url = location.origin + location.pathname + '?lat=' + pos.coords.latitude.toFixed(6) + '&lon=' + pos.coords.longitude.toFixed(6) + '&live_session=' + sessionId;
        var lh = state.locationHistory || [];
        lh.unshift({ lat: pos.coords.latitude, lon: pos.coords.longitude, session: sessionId, at: new Date().toISOString() });
        state.locationHistory = lh.slice(0, 20);
        saveStorage(STORAGE_KEYS.locationHistory, state.locationHistory);
        syncGoogleAccountData();
        document.getElementById('featureModalBody').innerHTML =
          '<input id="shareLocUrl" readonly value="' + escapeHtml(url) + '" class="w-full px-3 py-2 rounded-xl border border-zinc-200 text-xs bg-slate-50" />' +
          '<div class="flex flex-wrap gap-2">' +
          '<button id="copyLocBtn" type="button" class="flex-1 py-2 px-3 rounded-xl bg-zinc-900 text-white font-semibold">Copy Link</button>' +
          '<a href="https://wa.me/?text=' + encodeURIComponent('My live VaaniMarg location: ' + url) + '" target="_blank" rel="noopener" class="flex-1 py-2 px-3 rounded-xl border border-zinc-200 text-center font-semibold">WhatsApp</a>' +
          '<button id="moreLocBtn" type="button" class="py-2 px-3 rounded-xl border border-zinc-200 font-semibold">More Apps</button></div>';
        document.getElementById('copyLocBtn').onclick = function () { navigator.clipboard.writeText(url); showToast('Link copied!'); };
        document.getElementById('moreLocBtn').onclick = function () {
          if (navigator.share) navigator.share({ title: 'VaaniMarg Live Location', url: url }).catch(function () {});
          else { navigator.clipboard.writeText(url); showToast('Link copied!'); }
        };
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
      var routeParam = (state.origin && state.destination)
        ? '&route=' + encodeURIComponent(state.origin.name + '|' + state.destination.name)
        : '';
      var sUrl = location.origin + location.pathname + '?lat=' + c.lat.toFixed(5) + '&lon=' + c.lng.toFixed(5) + '&z=' + z + routeParam;
      var iframe = '<iframe src="' + sUrl + '" width="600" height="450" style="border:0;" loading="lazy"></iframe>';
      openFeatureModal('🔗 ' + t('shareEmbed'),
        '<label class="font-semibold">Share Link</label><input readonly value="' + escapeHtml(sUrl) + '" class="w-full px-3 py-2 rounded-xl border border-zinc-200 bg-slate-50" />' +
        '<label class="font-semibold">Embed HTML</label><textarea readonly rows="3" class="w-full px-3 py-2 rounded-xl border border-zinc-200 bg-slate-50">' + escapeHtml(iframe) + '</textarea>' +
        '<div class="flex flex-wrap gap-2">' +
        '<button id="copyShareBtn" type="button" class="flex-1 py-2 px-3 rounded-xl bg-zinc-900 text-white font-semibold">Copy Link</button>' +
        '<a href="https://wa.me/?text=' + encodeURIComponent('VaaniMarg Map: ' + sUrl) + '" target="_blank" rel="noopener" class="flex-1 py-2 px-3 rounded-xl border border-zinc-200 text-center font-semibold">WhatsApp</a>' +
        '<button id="moreShareBtn" type="button" class="py-2 px-3 rounded-xl border border-zinc-200 font-semibold">More Apps</button></div>');
      document.getElementById('copyShareBtn').onclick = function () { navigator.clipboard.writeText(sUrl); showToast('Link copied!'); };
      document.getElementById('moreShareBtn').onclick = function () {
        if (navigator.share) navigator.share({ title: 'VaaniMarg', url: sUrl }).catch(function () {});
        else { navigator.clipboard.writeText(sUrl); showToast('Link copied!'); }
      };
    } else if (action === 'print') {
      window.print();
    } else if (action === 'add_place') {
      openCrowdsourceModal(null, 'place');
    } else if (action === 'add_business') {
      openCrowdsourceModal(null, 'business');
    } else if (action === 'feedback') {
      openVoiceFeedbackModal(false);
    } else if (action === 'edit_map') {
      state.editMapMode = true;
      showToast('Click any existing marker or anywhere on the map to edit details & coordinates.');
    } else if (action === 'tips' || action === 'help' || action === 'consumer_info') {
      openFeatureModal('💡 VaaniMarg Guide',
        '<div class="space-y-2">' +
        '<div class="p-2.5 rounded-xl bg-slate-50 border border-zinc-200"><div class="font-bold">🎤 Telugu &amp; English Voice</div><p class="text-zinc-600 mt-0.5">Tap the mic and say e.g. "Samalkot station nundi Aditya college ki ela vellali?"</p></div>' +
        '<div class="p-2.5 rounded-xl bg-slate-50 border border-zinc-200"><div class="font-bold">🛰️ Satellite &amp; Street Maps</div><p class="text-zinc-600 mt-0.5">Open Layers → Satellite for house-level roofs (zoom 20).</p></div>' +
        '<div class="p-2.5 rounded-xl bg-slate-50 border border-zinc-200"><div class="font-bold">ℹ️ Data Sources</div><p class="text-zinc-600 mt-0.5">OpenStreetMap (867,798 India places), APSRTC Corridor GTFS, OSRM, Open-Meteo AQI &amp; Weather.</p></div></div>');
    } else if (action === 'language') {
      var langOpts = Object.keys(LANG_LOCALES).map(function (code) {
        return '<option value="' + code + '">' + code.toUpperCase() + ' · ' + escapeHtml(LANG_NATIVE[code] || code) + '</option>';
      }).join('');
      openFeatureModal('🌐 ' + t('languageLabel'),
        '<label class="block font-semibold mb-1.5">Select Interface &amp; Voice Language</label>' +
        '<select id="drawerLangSelect" class="w-full px-3 py-2.5 rounded-xl border border-zinc-200 bg-white text-xs font-semibold">' + langOpts + '</select>' +
        '<button id="applyDrawerLangBtn" type="button" class="w-full py-2.5 rounded-xl bg-zinc-900 text-white text-xs font-semibold mt-2">Apply Language</button>');
      var dlSel = document.getElementById('drawerLangSelect');
      if (dlSel) dlSel.value = state.lang;
      document.getElementById('applyDrawerLangBtn').onclick = function () {
        state.lang = LANG_LOCALES[dlSel.value] ? dlSel.value : 'en';
        saveStorage(STORAGE_KEYS.lang, state.lang);
        applyI18n();
        if (state.activeRec) { try { state.activeRec.abort(); } catch (e) {} }
        if (window.speechSynthesis && window.speechSynthesis.speaking) window.speechSynthesis.cancel();
        translateDynamicLabels();
        closeFeatureModal();
        showToast('Language: ' + (LANG_NATIVE[state.lang] || state.lang));
      };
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

  // Retired 108 Green-Wave simulation UI removed; /api/signals remains active.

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
      languageSelect: document.getElementById('languageSelect')
    };

    var savedLang = localStorage.getItem(STORAGE_KEYS.lang) || 'en';
    state.lang = LANG_LOCALES[savedLang] ? savedLang : 'en';
    state.googleUser = loadStorage(STORAGE_KEYS.user, null);
    state.recentSearches = loadStorage(STORAGE_KEYS.recents, []);
    state.contributions = loadStorage(STORAGE_KEYS.contributions, []);
    state.locationHistory = loadStorage(STORAGE_KEYS.locationHistory, []);
    state.timeline = loadStorage(STORAGE_KEYS.timeline, []);
    state.prefs = Object.assign(state.prefs, loadStorage(STORAGE_KEYS.prefs, {}));
    state.travelMode = state.prefs.defaultMode || 'transit';

    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.register('./sw.js').catch(function () {});
    }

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

    // Voice mic on main search pill -> /api/voice/process with fallback to /api/navigate/multimodal -> /api/navigate + Web Speech TTS
    function abortActiveRecognition() {
      if (state.activeMediaRecorder && state.activeMediaRecorder.state !== 'inactive') {
        state.suppressMediaUpload = true;
        try { state.activeMediaRecorder.stop(); } catch (e) {}
      }
      if (state.activeRec) {
        try { state.activeRec.abort(); } catch (e) {}
        state.activeRec = null;
      }
      var vb = document.getElementById('mainVoiceBtn');
      if (vb) vb.classList.remove('mic-listening');
      var bvb = document.getElementById('bottomVoiceBtn');
      if (bvb) bvb.classList.remove('mic-listening');
      var avb = document.getElementById('aiVoiceBtn');
      if (avb) avb.classList.remove('bg-zinc-900', 'text-white');
    }

    function finishSpeaking() {
      state.isSpeaking = false;
      if (state.handsFreeMode && !state.activeRec) {
        setTimeout(function () {
          if (state.handsFreeMode && !state.isSpeaking && !state.activeRec) {
            startVoiceRecognition(bottomVoiceBtn || voiceBtn);
          }
        }, 450);
      }
    }

    function speakVoiceReply(txt, langCode, audioB64, mimeType, opts) {
      opts = opts || {};
      var force = !!opts.force;
      var destId = opts.destId || null;

      // Lock destination so TTS only auto-speaks when destination actually changes
      if (!force && destId && state.lastLockedDestId && destId === state.lastLockedDestId) {
        return;
      }

      // Deduplicate repeated guidance within 4s cooldown unless explicitly replayed
      var key = (langCode || state.lang) + '|' + (txt || '');
      var now = Date.now();
      if (!force && txt && key === state.lastSpokenKey && (now - state.lastSpokenAt) < 4000) {
        return;
      }
      if (txt) {
        state.lastSpokenKey = key;
        state.lastSpokenAt = now;
        if (opts.rememberGuidance !== false) state.lastSpokenGuidance = txt;
      }
      if (destId) state.lastLockedDestId = destId;

      // Pause/abort mic recognition BEFORE speaking to prevent TTS <-> mic feedback loop
      abortActiveRecognition();
      state.isSpeaking = true;

      function speakViaBrowser() {
        if (txt && 'speechSynthesis' in window) {
          try {
            window.speechSynthesis.cancel();
            var u = new SpeechSynthesisUtterance(txt);
            u.lang = getSpeechLocale(langCode || state.lang);
            u.rate = state.prefs.ttsRate || 0.95;
            u.pitch = 1.0;
            u.onend = finishSpeaking;
            u.onerror = finishSpeaking;
            window.speechSynthesis.speak(u);
            setTimeout(function () { if (state.isSpeaking) finishSpeaking(); }, 18000);
            return;
          } catch (e) {}
        }
        finishSpeaking();
      }

      if (audioB64) {
        try {
          var audio = new Audio('data:' + (mimeType || 'audio/wav') + ';base64,' + audioB64);
          audio.onended = finishSpeaking;
          audio.onerror = speakViaBrowser;
          var playPromise = audio.play();
          if (playPromise && typeof playPromise.catch === 'function') {
            playPromise.catch(speakViaBrowser);
          }
          return;
        } catch (e) {}
      }
      speakViaBrowser();
    }
    window.VaaniSpeakReply = speakVoiceReply;

    async function submitVoiceFeedback(fbText, ratingVal) {
      var payload = {
        text: (fbText || '').trim(),
        rating: ratingVal || null,
        route_summary: (state.origin && state.destination) ? (state.origin.name + ' -> ' + state.destination.name) : null,
        language: state.lang,
        timestamp: new Date().toISOString(),
        user_email: state.googleUser ? state.googleUser.email : null
      };
      try {
        await fetch(API_BASE + '/feedback', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        });
      } catch (e) {
        var offlineFb = loadStorage('vaanimarg_offline_feedback', []);
        offlineFb.unshift(payload);
        saveStorage('vaanimarg_offline_feedback', offlineFb.slice(0, 30));
      }
      showToast('Thank you for your feedback!');
      speakVoiceReply('Thank you for your feedback! It helps us improve VaaniMarg.', state.lang, null, null, { force: true, rememberGuidance: false });
    }

    function openVoiceFeedbackModal(autoSpeakPrompt) {
      var selectedRating = 5;
      var html =
        '<div class="space-y-3">' +
        '<p class="text-xs text-zinc-600">Tap a star rating or speak your feedback aloud.</p>' +
        '<div id="fbStars" class="flex items-center gap-1.5">' +
        [1, 2, 3, 4, 5].map(function (n) {
          return '<button type="button" data-star="' + n + '" class="fb-star w-9 h-9 rounded-xl border border-zinc-200 text-base ' + (n <= 5 ? 'bg-zinc-900 text-white' : 'bg-white') + '">★</button>';
        }).join('') +
        '</div>' +
        '<textarea id="fbTextInput" rows="3" placeholder="Tell us how your trip or guidance went…" class="w-full px-3 py-2 rounded-xl border border-zinc-200 text-xs"></textarea>' +
        '<div class="flex gap-2">' +
        '<button id="fbSpeakBtn" type="button" class="px-3 py-2 rounded-xl border border-zinc-200 text-xs font-semibold hover:bg-zinc-50">🎤 Speak Feedback</button>' +
        '<button id="fbSubmitBtn" type="button" class="flex-1 py-2 rounded-xl bg-zinc-900 text-white text-xs font-semibold">Submit Feedback</button>' +
        '</div></div>';
      openFeatureModal('🎙️ ' + t('giveFeedback'), html);
      Array.prototype.forEach.call(document.querySelectorAll('.fb-star'), function (b) {
        b.onclick = function () {
          selectedRating = parseInt(b.getAttribute('data-star'), 10);
          Array.prototype.forEach.call(document.querySelectorAll('.fb-star'), function (x) {
            var v = parseInt(x.getAttribute('data-star'), 10);
            x.className = 'fb-star w-9 h-9 rounded-xl border border-zinc-200 text-base ' + (v <= selectedRating ? 'bg-zinc-900 text-white' : 'bg-white text-zinc-400');
          });
        };
      });
      document.getElementById('fbSpeakBtn').onclick = function () {
        state.awaitingVoiceFeedback = true;
        startVoiceRecognition(document.getElementById('fbSpeakBtn'));
      };
      document.getElementById('fbSubmitBtn').onclick = async function () {
        var txt = document.getElementById('fbTextInput').value;
        closeFeatureModal();
        await submitVoiceFeedback(txt, selectedRating);
      };
      if (autoSpeakPrompt) {
        state.awaitingVoiceFeedback = true;
        speakVoiceReply("How was your guidance? You can say 'good', 'needs improvement', or tell me what went wrong.", state.lang, null, null, { force: true, rememberGuidance: false });
      }
    }

    var Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
    var voiceBtn = document.getElementById('mainVoiceBtn');
    var bottomVoiceBtn = document.getElementById('bottomVoiceBtn');
    var bottomVoiceLabel = document.getElementById('bottomVoiceLabel');
    var voiceSessionId = 'vm_' + Math.random().toString(36).slice(2, 10);

    async function handleVoiceTranscript(text) {
      if (!text) return;
      if (bottomVoiceLabel) bottomVoiceLabel.textContent = text;
      document.getElementById('mainSearchInput').value = text;
      document.getElementById('mainSearchClear').hidden = false;

      if (state.awaitingVoiceFeedback) {
        state.awaitingVoiceFeedback = false;
        var fbInput = document.getElementById('fbTextInput');
        if (fbInput) fbInput.value = text;
        closeFeatureModal();
        var ratingGuess = /\b(good|great|awesome|nice|super|excellent|5)\b/i.test(text) ? 5 : (/\b(bad|poor|wrong|slow|1)\b/i.test(text) ? 2 : 4);
        await submitVoiceFeedback(text, ratingGuess);
        return;
      }

      var cmd = text.trim().toLowerCase();
      if (/^(stop|cancel|clear|quiet|shut up)\b/.test(cmd)) {
        state.handsFreeMode = false;
        var hfBtn = document.getElementById('handsFreeToggleBtn');
        if (hfBtn) { hfBtn.setAttribute('aria-pressed', 'false'); hfBtn.classList.remove('bg-zinc-900', 'text-white'); }
        if ('speechSynthesis' in window) window.speechSynthesis.cancel();
        state.isSpeaking = false;
        state.origin = null; state.destination = null;
        if (els.originInput) els.originInput.value = '';
        if (els.destInput) els.destInput.value = '';
        clearNavigation();
        showToast('Stopped & cleared');
        return;
      }
      if (/\b(repeat|say again|replay)\b/.test(cmd)) {
        var rep = state.lastSpokenGuidance || 'No active route guidance yet.';
        speakVoiceReply(rep, state.lang, null, null, { force: true });
        return;
      }
      if (/\b(open saved|my saved|saved places|saved routes)\b/.test(cmd)) {
        setActiveRailTab('railSavedBtn');
        handleDrawerMenu('saved');
        speakVoiceReply('Opening your saved places.', state.lang, null, null, { force: true, rememberGuidance: false });
        return;
      }
      if (/\b(open recents|recent locations|recents)\b/.test(cmd)) {
        setActiveRailTab('railRecentsBtn');
        handleDrawerMenu('recents');
        speakVoiceReply('Opening your recent searches.', state.lang, null, null, { force: true, rememberGuidance: false });
        return;
      }
      if (/\b(open transport|open directions|directions)\b/.test(cmd)) {
        setActiveRailTab('railTransportBtn');
        openDirectionsPanel();
        speakVoiceReply('Transport and directions panel is open.', state.lang, null, null, { force: true, rememberGuidance: false });
        return;
      }
      if (/\b(open menu|more options|open drawer)\b/.test(cmd)) {
        setActiveRailTab('railMoreBtn');
        openDrawer();
        speakVoiceReply('Opening menu.', state.lang, null, null, { force: true, rememberGuidance: false });
        return;
      }
      if (/\b(ask vaanimarg|ask ai)\b/.test(cmd)) {
        setActiveRailTab('railAskBtn');
        openAskVaaniMargModal();
        speakVoiceReply('Ask VaaniMarg is ready. How can I help?', state.lang, null, null, { force: true, rememberGuidance: false });
        return;
      }
      if (/\b(feedback|rate this|give feedback)\b/.test(cmd)) {
        openVoiceFeedbackModal(true);
        return;
      }

      var refOrigin = state.origin && state.origin.lat != null
        ? [state.origin.lat, state.origin.lon]
        : (state.userLatLng || (map ? [map.getCenter().lat, map.getCenter().lng] : null));
      var payload = {
        text: text,
        language: state.lang,
        session_id: voiceSessionId,
        route_mode: (state.travelMode === 'transit' || state.travelMode === 'private_auto' || state.travelMode === 'driving') ? state.travelMode : 'transit'
      };
      if (refOrigin) {
        payload.user_lat = refOrigin[0];
        payload.user_lon = refOrigin[1];
        payload.origin_lat = refOrigin[0];
        payload.origin_lon = refOrigin[1];
      }

      async function applyVoiceProcessResult(vd) {
        if (!vd || vd.status === 'fallback') return false;
        var replyTxt = vd.reply_text || vd.spoken_response || '';
        var vIntent = vd.intent || '';

        if (vIntent === 'toggle_layer' && vd.action && vd.action.payload && vd.action.payload.category) {
          await filterChipCategory(vd.action.payload.category);
          speakVoiceReply(replyTxt, vd.detected_language, vd.tts_audio_base64, vd.tts_mime_type, { force: true });
          return true;
        }
        if (vIntent === 'navigate' && vd.route && Array.isArray(vd.route.legs) && vd.route.legs.length) {
          if (vd.origin) { state.origin = vd.origin; if (els.originInput) els.originInput.value = vd.origin.name || ''; }
          if (vd.destination) { state.destination = vd.destination; if (els.destInput) els.destInput.value = vd.destination.name || ''; }
          await planRoute(vd.route);
          var vDestId = vd.destination ? (vd.destination.stop_id || vd.destination.place_id || vd.destination.name) : null;
          var fullReply = state.handsFreeMode
            ? (replyTxt + " Say 'repeat' to hear again, 'saved' to open saved places, 'feedback' to share how it went, or name a new destination.")
            : replyTxt;
          speakVoiceReply(fullReply, vd.detected_language, vd.tts_audio_base64, vd.tts_mime_type, { destId: vDestId, force: true });
          return true;
        }
        if (vd.destination && vd.destination.lat != null) {
          if (map) map.flyTo([vd.destination.lat, vd.destination.lon], 17);
          openBottomSheet(vd.destination);
          var vSingleId = vd.destination.stop_id || vd.destination.place_id || vd.destination.name;
          speakVoiceReply(replyTxt, vd.detected_language, vd.tts_audio_base64, vd.tts_mime_type, { destId: vSingleId, force: true });
          return true;
        }
        if (replyTxt) {
          showToast(replyTxt);
          speakVoiceReply(replyTxt, vd.detected_language, vd.tts_audio_base64, vd.tts_mime_type, { force: true });
          return true;
        }
        return false;
      }

      try {
        var vRes = await fetch(API_BASE + '/voice/process', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        });
        if (vRes.ok) {
          var vd = await vRes.json();
          if (await applyVoiceProcessResult(vd)) return;
        }
      } catch (e) {}

      // Fallback to /api/navigate then places search
      try {
        var nRes = await fetch(API_BASE + '/navigate', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            utterance: text,
            language: getSpeechLocale(state.lang),
            origin_lat: refOrigin ? refOrigin[0] : null,
            origin_lon: refOrigin ? refOrigin[1] : null,
            route_mode: payload.route_mode
          })
        });
        if (nRes.ok) {
          var nd = await nRes.json();
          if (nd.legs && nd.legs.length) {
            if (nd.origin) { state.origin = nd.origin; if (els.originInput) els.originInput.value = nd.origin.name || ''; }
            if (nd.destination) { state.destination = nd.destination; if (els.destInput) els.destInput.value = nd.destination.name || ''; }
            await planRoute(nd);
            var nDestId = nd.destination ? (nd.destination.stop_id || nd.destination.place_id || nd.destination.name) : null;
            speakVoiceReply(state.lang === 'te' ? (nd.spoken_instruction_te || nd.spoken_instruction_en) : nd.spoken_instruction_en, state.lang, null, null, { destId: nDestId });
            return;
          }
        }
      } catch (e) {}

      searchPlaces(text).then(function (hits) {
        if (hits.length) { map.flyTo([hits[0].lat, hits[0].lon], 17); openBottomSheet(hits[0]); }
        else { showToast(t('routeError')); }
      });
    }

    function startBrowserSpeechRecognition(activeBtn, customOnResult) {
      if (!Rec) { showToast('Voice input not supported in this browser — type instead'); return; }
      if (state.activeRec) {
        abortActiveRecognition();
        if (bottomVoiceBtn) bottomVoiceBtn.classList.remove('mic-listening');
        if (bottomVoiceLabel) bottomVoiceLabel.textContent = t('askVaaniMarg');
        return;
      }
      if ('speechSynthesis' in window) window.speechSynthesis.cancel();
      state.isSpeaking = false;
      state.lastLockedDestId = null;

      var rec = new Rec();
      state.activeRec = rec;
      rec.continuous = false;
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      rec.lang = getSpeechLocale(state.lang);
      rec.onstart = function () {
        if (voiceBtn) voiceBtn.classList.add('mic-listening');
        if (bottomVoiceBtn) bottomVoiceBtn.classList.add('mic-listening');
        if (activeBtn && activeBtn.id === 'aiVoiceBtn') activeBtn.classList.add('bg-zinc-900', 'text-white');
        if (bottomVoiceLabel) bottomVoiceLabel.textContent = 'Listening (' + rec.lang + ')…';
        showToast('🎤 Listening (' + rec.lang + ')…');
      };
      rec.onend = function () {
        if (state.activeRec === rec) state.activeRec = null;
        if (voiceBtn) voiceBtn.classList.remove('mic-listening');
        if (bottomVoiceBtn) bottomVoiceBtn.classList.remove('mic-listening');
        if (activeBtn && activeBtn.id === 'aiVoiceBtn') activeBtn.classList.remove('bg-zinc-900', 'text-white');
        if (bottomVoiceLabel) bottomVoiceLabel.textContent = t('askVaaniMarg');
      };
      rec.onerror = function (ev) {
        if (state.activeRec === rec) state.activeRec = null;
        if (voiceBtn) voiceBtn.classList.remove('mic-listening');
        if (bottomVoiceBtn) bottomVoiceBtn.classList.remove('mic-listening');
        if (activeBtn && activeBtn.id === 'aiVoiceBtn') activeBtn.classList.remove('bg-zinc-900', 'text-white');
        if (bottomVoiceLabel) bottomVoiceLabel.textContent = t('askVaaniMarg');
        var errCode = (ev && ev.error) || 'unknown';
        if (errCode === 'not-allowed' || errCode === 'service-not-allowed') {
          showToast('Microphone permission denied. Allow mic access in browser settings.');
        } else if (errCode === 'no-speech') {
          showToast('No speech detected. Tap the mic and try again.');
        } else if (errCode === 'audio-capture') {
          showToast('No microphone found on this device.');
        } else if (errCode === 'network') {
          showToast('Speech recognition network error. Check your connection or type instead.');
        } else if (errCode !== 'aborted') {
          showToast('Voice error (' + errCode + '). Please try again.');
        }
      };
      rec.onresult = async function (ev) {
        if (state.isSpeaking) return;
        try { rec.abort(); } catch (e) {}
        if (state.activeRec === rec) state.activeRec = null;
        if (voiceBtn) voiceBtn.classList.remove('mic-listening');
        if (bottomVoiceBtn) bottomVoiceBtn.classList.remove('mic-listening');
        if (activeBtn && activeBtn.id === 'aiVoiceBtn') activeBtn.classList.remove('bg-zinc-900', 'text-white');
        var text = ev.results && ev.results[0] && ev.results[0][0] ? ev.results[0][0].transcript : '';
        if (typeof customOnResult === 'function') await customOnResult(text);
        else await handleVoiceTranscript(text);
      };
      try {
        rec.start();
      } catch (e) {
        if (state.activeRec === rec) state.activeRec = null;
        if (voiceBtn) voiceBtn.classList.remove('mic-listening');
        if (bottomVoiceBtn) bottomVoiceBtn.classList.remove('mic-listening');
        if (activeBtn && activeBtn.id === 'aiVoiceBtn') activeBtn.classList.remove('bg-zinc-900', 'text-white');
        if (bottomVoiceLabel) bottomVoiceLabel.textContent = t('askVaaniMarg');
        showToast('Could not start microphone.');
      }
    }

    async function startVoiceRecognition(activeBtn, customOnResult) {
      if (state.activeMediaRecorder && state.activeMediaRecorder.state !== 'inactive') {
        state.suppressMediaUpload = false;
        try { state.activeMediaRecorder.stop(); } catch (e) {}
        return;
      }
      if (state.activeRec) {
        abortActiveRecognition();
        if (bottomVoiceLabel) bottomVoiceLabel.textContent = t('askVaaniMarg');
        return;
      }
      if ('speechSynthesis' in window) window.speechSynthesis.cancel();
      state.isSpeaking = false;
      state.lastLockedDestId = null;

      var canMediaRec = navigator.onLine !== false && navigator.mediaDevices && navigator.mediaDevices.getUserMedia && typeof window.MediaRecorder !== 'undefined';
      if (!canMediaRec) {
        startBrowserSpeechRecognition(activeBtn, customOnResult);
        return;
      }

      try {
        var stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        var mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
          ? 'audio/webm;codecs=opus'
          : (MediaRecorder.isTypeSupported('audio/webm') ? 'audio/webm' : (MediaRecorder.isTypeSupported('audio/mp4') ? 'audio/mp4' : ''));
        var recorder = mimeType ? new MediaRecorder(stream, { mimeType: mimeType }) : new MediaRecorder(stream);
        var chunks = [];
        var silenceTimer = null;
        var audioCtx = null;
        state.activeMediaRecorder = recorder;
        state.suppressMediaUpload = false;

        if (voiceBtn) voiceBtn.classList.add('mic-listening');
        if (bottomVoiceBtn) bottomVoiceBtn.classList.add('mic-listening');
        if (activeBtn && activeBtn.id === 'aiVoiceBtn') activeBtn.classList.add('bg-zinc-900', 'text-white');
        if (bottomVoiceLabel) bottomVoiceLabel.textContent = 'Listening (' + getSpeechLocale(state.lang) + ')…';
        showToast('🎤 Listening (' + getSpeechLocale(state.lang) + ')…');

        // ~1.5s silence auto-stop via Web Audio AnalyserNode
        try {
          var AudioCtx = window.AudioContext || window.webkitAudioContext;
          if (AudioCtx) {
            audioCtx = new AudioCtx();
            var src = audioCtx.createMediaStreamSource(stream);
            var analyser = audioCtx.createAnalyser();
            analyser.fftSize = 512;
            src.connect(analyser);
            var buf = new Uint8Array(analyser.fftSize);
            var startedAt = Date.now();
            var lastLoudAt = startedAt;
            var heardSpeech = false;
            silenceTimer = setInterval(function () {
              if (!state.activeMediaRecorder || state.activeMediaRecorder.state === 'inactive') return;
              analyser.getByteTimeDomainData(buf);
              var peak = 0;
              for (var i = 0; i < buf.length; i++) {
                var d = Math.abs(buf[i] - 128);
                if (d > peak) peak = d;
              }
              var now = Date.now();
              if (peak > 12) { heardSpeech = true; lastLoudAt = now; }
              if ((heardSpeech && (now - lastLoudAt >= 1500)) || (now - startedAt >= 10000)) {
                try { recorder.stop(); } catch (e) {}
              }
            }, 120);
          }
        } catch (e) {}

        recorder.ondataavailable = function (ev) {
          if (ev.data && ev.data.size > 0) chunks.push(ev.data);
        };
        recorder.onstop = async function () {
          if (silenceTimer) clearInterval(silenceTimer);
          if (audioCtx) { try { audioCtx.close(); } catch (e) {} }
          stream.getTracks().forEach(function (tr) { try { tr.stop(); } catch (e) {} });
          if (state.activeMediaRecorder === recorder) state.activeMediaRecorder = null;
          if (voiceBtn) voiceBtn.classList.remove('mic-listening');
          if (bottomVoiceBtn) bottomVoiceBtn.classList.remove('mic-listening');
          if (activeBtn && activeBtn.id === 'aiVoiceBtn') activeBtn.classList.remove('bg-zinc-900', 'text-white');
          if (bottomVoiceLabel) bottomVoiceLabel.textContent = t('askVaaniMarg');

          if (state.suppressMediaUpload || !chunks.length || state.isSpeaking) return;
          var blob = new Blob(chunks, { type: mimeType || 'audio/webm' });
          var ext = (mimeType && mimeType.indexOf('mp4') !== -1) ? 'mp4' : 'webm';
          var fd = new FormData();
          fd.append('audio', blob, 'voice.' + ext);
          fd.append('language', state.lang);
          fd.append('session_id', voiceSessionId);
          fd.append('route_mode', (state.travelMode === 'transit' || state.travelMode === 'private_auto' || state.travelMode === 'driving') ? state.travelMode : 'transit');
          var refOrig = state.origin && state.origin.lat != null
            ? [state.origin.lat, state.origin.lon]
            : (state.userLatLng || (map ? [map.getCenter().lat, map.getCenter().lng] : null));
          if (refOrig) {
            fd.append('user_lat', String(refOrig[0]));
            fd.append('user_lon', String(refOrig[1]));
            fd.append('origin_lat', String(refOrig[0]));
            fd.append('origin_lon', String(refOrig[1]));
          }
          try {
            var vpRes = await fetch(API_BASE + '/voice/process', { method: 'POST', body: fd });
            if (vpRes.ok) {
              var vpData = await vpRes.json();
              var transcript = (vpData.transcript || vpData.query || '').trim();
              if (vpData.status !== 'fallback' && transcript) {
                if (bottomVoiceLabel) bottomVoiceLabel.textContent = transcript;
                document.getElementById('mainSearchInput').value = transcript;
                document.getElementById('mainSearchClear').hidden = false;
                if (typeof customOnResult === 'function') {
                  await customOnResult(transcript);
                  return;
                }
                if (state.awaitingVoiceFeedback) {
                  await handleVoiceTranscript(transcript);
                  return;
                }
                var replyTxt = vpData.reply_text || vpData.spoken_response || '';
                if (vpData.intent === 'navigate' && vpData.route && Array.isArray(vpData.route.legs) && vpData.route.legs.length) {
                  if (vpData.origin) { state.origin = vpData.origin; if (els.originInput) els.originInput.value = vpData.origin.name || ''; }
                  if (vpData.destination) { state.destination = vpData.destination; if (els.destInput) els.destInput.value = vpData.destination.name || ''; }
                  await planRoute(vpData.route);
                  var destId = vpData.destination ? (vpData.destination.stop_id || vpData.destination.place_id || vpData.destination.name) : null;
                  speakVoiceReply(replyTxt, vpData.detected_language, vpData.tts_audio_base64, vpData.tts_mime_type, { destId: destId, force: true });
                  return;
                }
                if (replyTxt) {
                  speakVoiceReply(replyTxt, vpData.detected_language, vpData.tts_audio_base64, vpData.tts_mime_type, { force: true });
                  return;
                }
              }
            }
          } catch (e) {}
          // Graceful fallback to browser SpeechRecognition if Gemini/ASR not configured or offline
          startBrowserSpeechRecognition(activeBtn, customOnResult);
        };
        recorder.start(250);
      } catch (err) {
        if (err && (err.name === 'NotAllowedError' || err.name === 'PermissionDeniedError')) {
          showToast('Microphone permission denied. Allow mic access in browser settings.');
          return;
        }
        startBrowserSpeechRecognition(activeBtn, customOnResult);
      }
    }
    window.VaaniStartVoiceCapture = startVoiceRecognition;

    if (voiceBtn) voiceBtn.onclick = function () { startVoiceRecognition(voiceBtn); };
    if (bottomVoiceBtn) bottomVoiceBtn.onclick = function () { startVoiceRecognition(bottomVoiceBtn); };
    var talkBtn = document.getElementById('talkWithMeBtn');
    if (talkBtn) {
      talkBtn.addEventListener('click', function () {
        showToast('Call VaaniMarg AI: 08047286832');
      });
    }
    var hfToggleBtn = document.getElementById('handsFreeToggleBtn');
    if (hfToggleBtn) {
      hfToggleBtn.onclick = function () {
        state.handsFreeMode = !state.handsFreeMode;
        hfToggleBtn.setAttribute('aria-pressed', state.handsFreeMode ? 'true' : 'false');
        hfToggleBtn.classList.toggle('bg-zinc-900', state.handsFreeMode);
        hfToggleBtn.classList.toggle('text-white', state.handsFreeMode);
        if (state.handsFreeMode) {
          speakVoiceReply('Hands-free mode is on. Where would you like to go?', state.lang, null, null, { force: true, rememberGuidance: false });
        } else {
          abortActiveRecognition();
          if ('speechSynthesis' in window) window.speechSynthesis.cancel();
          state.isSpeaking = false;
          showToast('Hands-free mode off');
        }
      };
    }

    // Left Floating Icon Rail
    function setActiveRailTab(activeId) {
      Array.prototype.forEach.call(document.querySelectorAll('#leftIconRail .rail-btn'), function (b) {
        var on = b.id === activeId;
        b.classList.toggle('bg-[#18181B]', on);
        b.classList.toggle('text-white', on);
        b.classList.toggle('text-[#18181B]', !on);
      });
    }
    var rAsk = document.getElementById('railAskBtn');
    var rTr = document.getElementById('railTransportBtn');
    var rSav = document.getElementById('railSavedBtn');
    var rRec = document.getElementById('railRecentsBtn');
    var rMor = document.getElementById('railMoreBtn');
    if (rAsk) rAsk.onclick = function () {
      var fm = document.getElementById('featureModal');
      var isAskOpen = fm && !fm.hidden && document.getElementById('aiChatLog');
      if (isAskOpen) {
        closeFeatureModal();
        setActiveRailTab(null);
      } else {
        setActiveRailTab('railAskBtn');
        openAskVaaniMargModal();
      }
    };
    if (rTr) rTr.onclick = function () { setActiveRailTab('railTransportBtn'); openDirectionsPanel(); };
    if (rSav) rSav.onclick = function () { setActiveRailTab('railSavedBtn'); handleDrawerMenu('saved'); };
    if (rRec) rRec.onclick = function () { setActiveRailTab('railRecentsBtn'); handleDrawerMenu('recents'); };
    if (rMor) rMor.onclick = function () { setActiveRailTab('railMoreBtn'); openDrawer(); };

    // Category chips
    document.getElementById('drawerAskAi').onclick = function () { closeDrawer(); openAskVaaniMargModal(); };
    Array.prototype.forEach.call(document.querySelectorAll('.cat-chip'), function (b) {
      b.onclick = function () { filterChipCategory(b.getAttribute('data-chip-cat')); };
    });
    var categoryChipsExpanded = true;
    var chipsToggleBtn = document.getElementById('chipsScrollRight');
    var secondaryChipsEl = document.getElementById('secondaryCategoryChips');
    if (chipsToggleBtn && secondaryChipsEl) {
      var chipExpandTimer = null;

      function measureSecondaryWidth() {
        var prevWidth = secondaryChipsEl.style.width;
        var prevTrans = secondaryChipsEl.style.transition;
        secondaryChipsEl.style.transition = 'none';
        secondaryChipsEl.style.width = 'auto';
        var w = Math.ceil(secondaryChipsEl.scrollWidth);
        secondaryChipsEl.style.width = prevWidth;
        void secondaryChipsEl.offsetWidth;
        secondaryChipsEl.style.transition = prevTrans;
        return w;
      }

      function setSecondaryChipsInteractive(enabled) {
        var btns = secondaryChipsEl.querySelectorAll('.cat-chip');
        Array.prototype.forEach.call(btns, function (btn) {
          btn.disabled = !enabled;
          if (enabled) {
            btn.removeAttribute('tabindex');
            btn.removeAttribute('aria-hidden');
          } else {
            btn.setAttribute('tabindex', '-1');
            btn.setAttribute('aria-hidden', 'true');
          }
        });
      }

      function setCategoryChipsExpanded(expanded) {
        categoryChipsExpanded = !!expanded;
        clearTimeout(chipExpandTimer);

        if (categoryChipsExpanded) {
          var targetW = measureSecondaryWidth();
          secondaryChipsEl.classList.remove('is-collapsed');
          secondaryChipsEl.classList.add('is-expanded');
          secondaryChipsEl.setAttribute('aria-hidden', 'false');
          secondaryChipsEl.style.width = targetW + 'px';
          setSecondaryChipsInteractive(true);
          chipsToggleBtn.setAttribute('aria-expanded', 'true');
          chipsToggleBtn.setAttribute('aria-label', 'Collapse extra categories');
          chipsToggleBtn.title = 'Collapse extra categories';
          chipExpandTimer = setTimeout(function () {
            if (categoryChipsExpanded) secondaryChipsEl.style.width = 'auto';
          }, 470);
        } else {
          var currentW = Math.ceil(secondaryChipsEl.getBoundingClientRect().width) || measureSecondaryWidth();
          secondaryChipsEl.style.width = currentW + 'px';
          void secondaryChipsEl.offsetWidth;
          secondaryChipsEl.classList.remove('is-expanded');
          secondaryChipsEl.classList.add('is-collapsed');
          secondaryChipsEl.setAttribute('aria-hidden', 'true');
          secondaryChipsEl.style.width = '0px';
          setSecondaryChipsInteractive(false);
          chipsToggleBtn.setAttribute('aria-expanded', 'false');
          chipsToggleBtn.setAttribute('aria-label', 'Expand extra categories');
          chipsToggleBtn.title = 'Expand extra categories';
        }
      }

      // Recalculate expanded width if counts or translated labels change dynamically
      if (typeof MutationObserver !== 'undefined') {
        var chipObs = new MutationObserver(function () {
          if (categoryChipsExpanded && secondaryChipsEl.style.width !== 'auto') {
            secondaryChipsEl.style.width = measureSecondaryWidth() + 'px';
          }
        });
        chipObs.observe(secondaryChipsEl, { childList: true, characterData: true, subtree: true });
      }

      chipsToggleBtn.onclick = function () {
        setCategoryChipsExpanded(!categoryChipsExpanded);
      };
    }

    // Drawer menu items
    Array.prototype.forEach.call(document.querySelectorAll('.drawer-item'), function (b) {
      b.onclick = function () { handleDrawerMenu(b.getAttribute('data-menu')); };
    });

    // Language dropdown & Google Profile
    if (els.languageSelect) {
      els.languageSelect.onchange = function () {
        state.lang = LANG_LOCALES[els.languageSelect.value] ? els.languageSelect.value : 'en';
        saveStorage(STORAGE_KEYS.lang, state.lang);
        applyI18n();
        if (state.recognition) state.recognition.lang = getSpeechLocale(state.lang);
        if (window.speechSynthesis && window.speechSynthesis.speaking) {
          window.speechSynthesis.cancel();
        }
        translateDynamicLabels();
      };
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
      state.lastLockedDestId = null; state.lastSpokenKey = ''; state.lastSpokenAt = 0;
      els.originInput.value = ''; els.destInput.value = '';
      clearNavigation();
    };
    var activeAudioEl = null;
    document.getElementById('replayAudio').onclick = function () {
      var btn = document.getElementById('replayAudio');
      var isSpeaking = ('speechSynthesis' in window && window.speechSynthesis.speaking) || (activeAudioEl && !activeAudioEl.paused);
      if (isSpeaking) {
        if ('speechSynthesis' in window) window.speechSynthesis.cancel();
        if (activeAudioEl) { activeAudioEl.pause(); activeAudioEl = null; }
        state.isSpeaking = false;
        btn.textContent = '🔊 ' + t('replayAudio');
        return;
      }
      if (state.activeRec) {
        try { state.activeRec.abort(); } catch (e) {}
        state.activeRec = null;
      }
      state.isSpeaking = true;
      var b64 = btn.getAttribute('data-audio-b64');
      if (b64) {
        try {
          activeAudioEl = new Audio('data:audio/wav;base64,' + b64);
          btn.textContent = t('stopAudio');
          activeAudioEl.onended = function () { activeAudioEl = null; state.isSpeaking = false; btn.textContent = '🔊 ' + t('replayAudio'); };
          activeAudioEl.play().catch(function () { activeAudioEl = null; state.isSpeaking = false; btn.textContent = '🔊 ' + t('replayAudio'); });
          return;
        } catch (e) { activeAudioEl = null; }
      }
      var stepsJson = btn.getAttribute('data-spoken-steps');
      var stepList = [];
      try { stepList = stepsJson ? JSON.parse(stepsJson) : []; } catch (e) { stepList = []; }
      var fallbackTxt = state.lang === 'te'
        ? btn.getAttribute('data-te-text')
        : (state.lang === 'hi' ? btn.getAttribute('data-hi-text') : btn.getAttribute('data-en-text'));
      if (!stepList.length && fallbackTxt) stepList = [fallbackTxt];
      if (stepList.length && 'speechSynthesis' in window) {
        window.speechSynthesis.cancel();
        btn.textContent = t('stopAudio');
        var i = 0;
        function speakNext() {
          if (i >= stepList.length) { state.isSpeaking = false; btn.textContent = '🔊 ' + t('replayAudio'); return; }
          var u = new SpeechSynthesisUtterance(stepList[i++]);
          u.lang = getSpeechLocale(state.lang);
          u.rate = state.prefs.ttsRate || 0.9;
          u.onend = speakNext;
          u.onerror = function () { state.isSpeaking = false; btn.textContent = '🔊 ' + t('replayAudio'); };
          window.speechSynthesis.speak(u);
        }
        speakNext();
      } else {
        state.isSpeaking = false;
      }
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

    // Bottom-right controls & Street Strip
    document.getElementById('zoomIn').onclick = function () { map.zoomIn(); };
    document.getElementById('zoomOut').onclick = function () { map.zoomOut(); };
    document.getElementById('currentLocation').onclick = function () { useGps('origin'); };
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
        openCrowdsourceModal(e.latlng, 'edit', null);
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

    // Load stops & signals
    var stopsPayload = await loadJSON(['./data/stops.json', API_BASE + '/stops', '../data/stops.json']);
    state.stops = Array.isArray(stopsPayload) ? stopsPayload : (stopsPayload && stopsPayload.stops) || [];
    state.stops.forEach(function (s) { state.stopsById[s.stop_id] = s; });
    state.signalsDoc = await loadJSON(['./data/signals.json', API_BASE + '/signals', '../data/signals.json']);

    map.on('moveend', debounce(function () {
      fetchMapFeatures();
      fetchDefaultBuildings();
      if (Array.isArray(state.activeChipCats) && state.activeChipCats.length) loadActiveChipPois(true);
      if (state.activeOverlays.streetview) renderStreetViewOverlay();
    }, 350));
    fetchMapFeatures();
    loadActiveChipPois(true);

    // =====================================================================
    // Live GPS Tracking & Google Maps-Style "Start" Driving Mode
    // =====================================================================
    function computeBearingDeg(lat1, lon1, lat2, lon2) {
      var toRad = Math.PI / 180;
      var p1 = lat1 * toRad, p2 = lat2 * toRad;
      var dl = (lon2 - lon1) * toRad;
      var y = Math.sin(dl) * Math.cos(p2);
      var x = Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl);
      return ((Math.atan2(y, x) * 180 / Math.PI) + 360) % 360;
    }

    function driveArrowIcon(headingDeg) {
      var rot = Number.isFinite(headingDeg) ? headingDeg : 0;
      return L.divIcon({
        className: 'vm-drive-arrow',
        html: '<div style="width:32px;height:32px;display:flex;align-items:center;justify-content:center;position:relative;">' +
          '<span style="position:absolute;inset:2px;border-radius:9999px;background:rgba(37,99,235,0.22);"></span>' +
          '<svg width="24" height="24" viewBox="0 0 24 24" style="transform:rotate(' + rot + 'deg);filter:drop-shadow(0 2px 4px rgba(0,0,0,0.35));">' +
          '<polygon points="12,2 20,20 12,16 4,20" fill="#2563EB" stroke="#FFFFFF" stroke-width="2"/></svg></div>',
        iconSize: [32, 32],
        iconAnchor: [16, 16]
      });
    }

    function stopDrivingMode() {
      state.isDrivingMode = false;
      if (state.driveWatchId != null && navigator.geolocation) {
        try { navigator.geolocation.clearWatch(state.driveWatchId); } catch (e) {}
        state.driveWatchId = null;
      }
      if (state.driveUserMarker && map) { map.removeLayer(state.driveUserMarker); state.driveUserMarker = null; }
      if (state.driveTraveledLine && map) { map.removeLayer(state.driveTraveledLine); state.driveTraveledLine = null; }
      if (state.driveRemainingLine && map) { map.removeLayer(state.driveRemainingLine); state.driveRemainingLine = null; }
      var bEl = document.getElementById('driveNavBanner'); if (bEl) bEl.hidden = true;
      var rEl = document.getElementById('driveRecenterBtn'); if (rEl) rEl.hidden = true;
      var botEl = document.getElementById('driveBottomBar'); if (botEl) botEl.hidden = true;
      var vPill = document.getElementById('bottomVoicePill'); if (vPill) vPill.hidden = false;
      if (state.activeRouteCoords && state.activeRouteCoords.length > 1 && map) {
        map.fitBounds(L.latLngBounds(state.activeRouteCoords), { padding: [60, 60] });
      }
    }

    async function rerouteFromLivePos(lat, lon) {
      if (!state.destination || state.destination.lat == null) return;
      state.lastRerouteAt = Date.now();
      try {
        var r = await fetch(API_BASE + '/directions', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            origin_lat: lat,
            origin_lon: lon,
            dest_lat: state.destination.lat,
            dest_lon: state.destination.lon,
            mode: state.travelMode === 'walking' ? 'walking' : 'driving'
          })
        });
        if (!r.ok) return;
        var d = await r.json();
        if (Array.isArray(d.geometry) && d.geometry.length > 1) {
          state.activeRouteCoords = d.geometry;
          state.activeRouteSteps = (d.steps || []).map(function (st) {
            return { instruction: st.instruction || 'Continue', distance_m: Number(st.distance_m || 0), maneuver_location: st.maneuver_location || null, _spoken: false };
          });
          showToast('Rerouting…');
        }
      } catch (e) {}
    }

    function onDriveGps(pos) {
      if (!state.isDrivingMode || !map) return;
      var lat = pos.coords.latitude;
      var lon = pos.coords.longitude;
      var heading = (pos.coords.heading != null && !isNaN(pos.coords.heading)) ? pos.coords.heading : null;
      if (heading == null && state.drivePrevLatLng) {
        var movedKm = haversineKm(state.drivePrevLatLng, [lat, lon]);
        if (movedKm > 0.005) heading = computeBearingDeg(state.drivePrevLatLng[0], state.drivePrevLatLng[1], lat, lon);
      }
      state.drivePrevLatLng = [lat, lon];

      if (!state.driveUserMarker) {
        state.driveUserMarker = L.marker([lat, lon], { icon: driveArrowIcon(heading || 0), zIndexOffset: 1200 }).addTo(map);
      } else {
        state.driveUserMarker.setLatLng([lat, lon]);
        if (heading != null) state.driveUserMarker.setIcon(driveArrowIcon(heading));
      }

      if (!state.driveUserPanned) {
        map.panTo([lat, lon], { animate: true });
      }

      var coords = state.activeRouteCoords || [];
      if (coords.length > 1) {
        var bestIdx = 0;
        var bestDistKm = Infinity;
        for (var i = 0; i < coords.length; i++) {
          var dKm = haversineKm([lat, lon], coords[i]);
          if (dKm < bestDistKm) { bestDistKm = dKm; bestIdx = i; }
        }
        var traveled = coords.slice(0, bestIdx + 1);
        var remaining = [[lat, lon]].concat(coords.slice(bestIdx));

        if (state.driveTraveledLine) map.removeLayer(state.driveTraveledLine);
        if (state.driveRemainingLine) map.removeLayer(state.driveRemainingLine);
        if (traveled.length > 1) {
          state.driveTraveledLine = L.polyline(traveled, { color: '#94A3B8', weight: 4, opacity: 0.55 }).addTo(map);
        }
        if (remaining.length > 1) {
          state.driveRemainingLine = L.polyline(remaining, { color: '#2563EB', weight: 6, opacity: 0.95 }).addTo(map);
        }

        var remKm = 0;
        for (var j = 1; j < remaining.length; j++) remKm += haversineKm(remaining[j - 1], remaining[j]);
        var remMins = Math.max(1, Math.round(remKm / 0.45));
        var etaEl = document.getElementById('driveEta');
        var distEl = document.getElementById('driveRemDist');
        if (etaEl) etaEl.textContent = remMins + ' min';
        if (distEl) distEl.textContent = remKm.toFixed(1) + ' km';

        // Off-route check (> 60 meters) with 10s cooldown
        if (bestDistKm > 0.06 && (Date.now() - (state.lastRerouteAt || 0)) >= 10000) {
          rerouteFromLivePos(lat, lon);
        }
      }

      // Upcoming turn instruction + voice prompt within 100-250m
      var turnTextEl = document.getElementById('driveTurnText');
      var turnDistEl = document.getElementById('driveTurnDist');
      var steps = state.activeRouteSteps || [];
      for (var sIdx = 0; sIdx < steps.length; sIdx++) {
        var st = steps[sIdx];
        if (!st.maneuver_location || st._spokenDone) continue;
        var stDistM = Math.round(haversineKm([lat, lon], st.maneuver_location) * 1000);
        if (stDistM < 25) { st._spokenDone = true; continue; }
        if (turnTextEl) turnTextEl.textContent = 'In ' + stDistM + 'm, ' + st.instruction;
        if (turnDistEl) turnDistEl.textContent = stDistM + ' m ahead';
        if (stDistM <= 250 && stDistM >= 80 && !st._spoken) {
          st._spoken = true;
          speakVoiceReply('In ' + stDistM + ' meters, ' + st.instruction, state.lang, null, null, { force: true, rememberGuidance: false });
        }
        break;
      }

      // Arrival within 30 meters
      var destPt = (state.destination && state.destination.lat != null)
        ? [state.destination.lat, state.destination.lon]
        : (coords.length ? coords[coords.length - 1] : null);
      if (destPt && haversineKm([lat, lon], destPt) <= 0.03) {
        showToast('You have arrived at your destination');
        speakVoiceReply('You have arrived at your destination.', state.lang, null, null, { force: true, rememberGuidance: false });
        stopDrivingMode();
      }
    }

    function startDrivingMode() {
      if (!map || !state.activeRouteCoords || state.activeRouteCoords.length < 2) {
        showToast('Calculate a route first');
        return;
      }
      state.isDrivingMode = true;
      state.driveUserPanned = false;
      state.lastRerouteAt = 0;
      var dirPanel = document.getElementById('directionsPanel');
      if (dirPanel) dirPanel.hidden = true;
      var vPill = document.getElementById('bottomVoicePill');
      if (vPill) vPill.hidden = true;
      var bEl = document.getElementById('driveNavBanner');
      if (bEl) bEl.hidden = false;
      var botEl = document.getElementById('driveBottomBar');
      if (botEl) botEl.hidden = false;

      var startPt = state.userLatLng || state.activeRouteCoords[0];
      map.setView(startPt, 16, { animate: true });
      onDriveGps({ coords: { latitude: startPt[0], longitude: startPt[1], heading: null } });

      if (navigator.geolocation) {
        state.driveWatchId = navigator.geolocation.watchPosition(
          onDriveGps,
          function () { showToast('Waiting for GPS signal…'); },
          { enableHighAccuracy: true, maximumAge: 1000, timeout: 10000 }
        );
      } else {
        showToast('Live GPS not supported in this browser');
      }
    }

    var startDriveBtn = document.getElementById('startDriveBtn');
    if (startDriveBtn) startDriveBtn.onclick = startDrivingMode;
    var stopDriveBtn = document.getElementById('stopDriveBtn');
    if (stopDriveBtn) stopDriveBtn.onclick = stopDrivingMode;
    var driveRecenterBtn = document.getElementById('driveRecenterBtn');
    if (driveRecenterBtn) {
      driveRecenterBtn.onclick = function () {
        state.driveUserPanned = false;
        driveRecenterBtn.hidden = true;
        if (state.drivePrevLatLng && map) map.panTo(state.drivePrevLatLng, { animate: true });
      };
    }
    map.on('dragstart', function () {
      if (state.isDrivingMode) {
        state.driveUserPanned = true;
        var rEl = document.getElementById('driveRecenterBtn');
        if (rEl) rEl.hidden = false;
      }
    });

    // URL deep-link support (?lat=...&lon=...&z=...&live_session=...&route=...)
    var qp = new URLSearchParams(location.search);
    if (qp.get('lat') && qp.get('lon')) {
      var qlat = parseFloat(qp.get('lat')), qlon = parseFloat(qp.get('lon')), qz = parseInt(qp.get('z') || '16', 10);
      if (!isNaN(qlat) && !isNaN(qlon)) {
        map.setView([qlat, qlon], qz);
        if (qp.get('live_session') || qp.get('share') === 'live') {
          L.marker([qlat, qlon], { icon: userGpsIcon(), zIndexOffset: 950 })
            .addTo(map)
            .bindPopup('<strong>📍 Shared Live Location</strong><br><small>' + qlat.toFixed(5) + ', ' + qlon.toFixed(5) + '</small>')
            .openPopup();
        }
      }
    }
    if (qp.get('route')) {
      var parts = qp.get('route').split('|');
      if (parts.length === 2 && parts[0] && parts[1]) {
        Promise.all([searchPlaces(parts[0]), searchPlaces(parts[1])]).then(function (resArr) {
          if (resArr[0] && resArr[0][0]) setOrigin(resArr[0][0]);
          if (resArr[1] && resArr[1][0]) setDestination(resArr[1][0]);
        });
      }
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
