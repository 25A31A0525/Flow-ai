/* ==========================================================================
   FIXFLOW AI — Frontend Logic, Telugu/English i18n, AI Preview & Charts
   ========================================================================== */

// Automatically include CSRF token on all same-origin non-GET fetch calls
(function attachCsrfToFetch() {
  const origFetch = window.fetch;
  window.fetch = function (input, init) {
    const opts = Object.assign({}, init || {});
    const method = (opts.method || "GET").toUpperCase();
    const meta = document.querySelector('meta[name="csrf-token"]');
    if (meta && !["GET", "HEAD", "OPTIONS"].includes(method)) {
      const headers = new Headers(opts.headers || {});
      if (!headers.has("X-CSRF-Token")) {
        headers.set("X-CSRF-Token", meta.getAttribute("content") || "");
      }
      opts.headers = headers;
    }
    return origFetch.call(this, input, opts);
  };
})();

const TRANSLATIONS = {
  en: {
    brand_tagline: "Detect. Analyse. Assign. Resolve.",
    nav_home: "Home",
    nav_features: "Features",
    nav_how_it_works: "How It Works",
    nav_track: "Track Complaint",
    nav_map: "Live Problem Map",
    map_title: "Live Problem Map",
    map_sub: "Explore reported civic issues with valid GPS/map coordinates on OpenStreetMap.",
    map_total_label: "Complaints on Map",
    nav_login: "Login",
    nav_register: "Register",
    nav_dashboard: "Citizen Dashboard",
    nav_submit: "Submit Complaint",
    nav_admin: "Admin Console",
    nav_logout: "Logout",
    nav_menu_citizen: "Citizen Portal",
    nav_menu_admin: "Administration",
    ai_ready: "Gemini AI Ready",
    ai_fallback: "Rule-Based Fallback Mode",

    // Landing Page
    hero_badge: "AI-Powered Civic Infrastructure Triage",
    hero_title_1: "Smarter Public Issue Resolution.",
    hero_title_2: "Detect. Analyse. Assign. Resolve.",
    hero_desc:
      "FIXFLOW AI empowers citizens to report potholes, garbage overflow, broken streetlights, water leaks, and drainage issues—using AI triage to estimate severity, explain reasoning, and route complaints to the right municipal department.",
    hero_cta_report: "Report an Issue",
    hero_cta_track: "Track Complaint ID",
    hero_cta_admin: "Admin Analytics",
    features_title: "Built for Rapid Civic Response",
    features_sub: "End-to-end complaint lifecycle from citizen capture to data-driven municipal resolution.",
    f1_title: "AI Complaint & Vision Analysis",
    f1_desc: "Analyses descriptions and uploaded photos via Google Gemini on the backend, with a transparent rule-based fallback when offline.",
    f2_title: "Severity Estimation",
    f2_desc: "Automatically classifies urgency into Low, Medium, High, or Critical with clear, explainable reasoning.",
    f3_title: "Smart Department Routing",
    f3_desc: "Maps potholes, sanitation, water supply, electrical, and drainage complaints directly to the recommended department.",
    f4_title: "Live Complaint Tracking",
    f4_desc: "Every report gets a unique FXF tracking ID with a 5-stage progress stepper and full audit history.",
    f5_title: "Admin Analytics Console",
    f5_desc: "Real-time SQLite charts for category, status, severity distribution, and department resolution rates.",
    f6_title: "English & Telugu Support",
    f6_desc: "Instant bilingual interface toggle so citizens can report and track civic issues comfortably.",
    how_title: "How FIXFLOW AI Works",
    how_sub: "Four automated stages turn raw citizen reports into accountable civic action.",
    step1_title: "Detect",
    step1_desc: "Citizens submit issue details, location, category, and optional photo evidence.",
    step2_title: "Analyse",
    step2_desc: "Backend AI evaluates text & image to detect category, severity, and next steps.",
    step3_title: "Assign",
    step3_desc: "System recommends the responsible civic department for streamlined triage.",
    step4_title: "Resolve",
    step4_desc: "Admins update status, add resolution notes, and citizens track progress live.",

    // Auth
    login_title: "Sign In to FIXFLOW AI",
    login_sub: "Access your citizen complaint portal or municipal admin console.",
    tab_citizen: "Citizen Login",
    tab_admin: "Admin Login",
    label_email: "Email Address",
    label_password: "Password",
    label_fullname: "Full Name",
    label_phone: "Phone Number (Optional)",
    label_confirm_password: "Confirm Password",
    btn_signin: "Sign In",
    btn_create_account: "Create Citizen Account",
    register_title: "Create Citizen Account",
    register_sub: "Register to submit infrastructure complaints and track resolution.",

    // Citizen Dashboard
    dash_title: "Citizen Dashboard",
    dash_sub: "Monitor your submitted complaints and live civic resolution updates.",
    stat_total: "Total Complaints",
    stat_pending: "Pending",
    stat_in_progress: "In Progress",
    stat_resolved: "Resolved",
    stat_high_priority: "High / Critical",
    btn_new_complaint: "Submit New Complaint",
    recent_history: "Your Complaint History",
    demo_showcase_title: "Sample Demonstration Complaints (Demo Data)",
    th_code: "Complaint ID",
    th_title: "Issue Title",
    th_category: "Category",
    th_severity: "Severity",
    th_department: "Department",
    th_status: "Status",
    th_actions: "Actions",
    btn_track: "Track",

    // Submit Complaint
    submit_title: "Report Public Infrastructure Issue",
    submit_sub: "Write in English, Telugu (తెలుగు), or Telugu in English letters (Tenglish). AI detects spelling mistakes, understands intent, extracts details, and asks for clarification if anything is ambiguous.",
    label_complaint_title: "Complaint Title",
    label_location: "Location / Landmark",
    label_category: "Problem Category",
    label_description: "Problem Description (English / తెలుగు / Tenglish)",
    hint_multilingual: "Spelling mistakes and Telugu transliteration are automatically corrected and shown side-by-side for your confirmation.",
    label_image: "Upload Photo Evidence (Optional, Max 5 MB)",
    btn_preview_ai: "Step 1: Analyse & Review",
    btn_submit_complaint: "Submit Complaint",
    ai_panel_title: "AI Understanding & Confirmation",
    ai_panel_sub: "Review spelling corrections, language normalization, confidence, and department routing before submitting.",
    ai_empty_title: "Step 1 Required Before Submission",
    ai_empty_desc: "Click Step 1: Analyse & Review to inspect spelling corrections, Telugu/English normalization, AI confidence, and confirm final details.",
    label_confidence: "AI Confidence Indicator",
    clarification_heading: "Clarification Needed (Uncertain Classification)",
    label_corrections: "Detected Spelling / Transliteration Corrections",
    label_original_desc: "Original Description",
    label_corrected_desc: "Corrected Description (Editable)",
    label_corrected_confirmed: "Corrected / Confirmed Description",
    confirm_checkbox_text: "I have reviewed the side-by-side corrected description, AI confidence, and department recommendation, and confirm final submission.",
    btn_confirm_submit: "Step 2: Confirm & Submit Complaint",

    // Tracking
    track_title: "Track Complaint Status",
    track_sub: "Enter your unique FIXFLOW complaint ID to inspect live progress and timeline updates.",
    btn_search: "Search",
    status_history: "Status & Audit History",
    ai_report: "AI Triage Assessment",
    resolution_notes: "Administrator Resolution Notes",

    // Admin
    admin_title: "Administrator Operations Console",
    admin_sub: "Triage incoming complaints, assign departments, update statuses, and inspect real-time analytics.",
    chart_category: "Complaints by Category",
    chart_status: "Complaints by Status",
    chart_severity: "Severity Distribution",
    chart_resolution: "Resolution & Department Stats",
    all_records: "All Complaint Records",
    btn_filter: "Apply Filters",
    btn_reset: "Reset",
    btn_manage: "Manage",
    modal_manage_title: "Manage Complaint",
    btn_save_update: "Save Status & Assignment",
    btn_cancel: "Cancel",
  },
  te: {
    brand_tagline: "గుర్తించండి. విశ్లేషించండి. కేటాయించండి. పరిష్కరించండి.",
    nav_home: "హోమ్",
    nav_features: "ఫీచర్లు",
    nav_how_it_works: "ఎలా పనిచేస్తుంది",
    nav_track: "ఫిర్యాదు ట్రాకింగ్",
    nav_map: "లైవ్ సమస్యల మ్యాప్",
    map_title: "లైవ్ సమస్యల మ్యాప్",
    map_sub: "చెల్లుబాటు అయ్యే GPS/మ్యాప్ స్థానాలతో నివేదించబడిన సమస్యలను OpenStreetMap లో చూడండి.",
    map_total_label: "మ్యాప్‌లో ఉన్న ఫిర్యాదులు",
    nav_login: "లాగిన్",
    nav_register: "నమోదు",
    nav_dashboard: "పౌర డాష్‌బోర్డ్",
    nav_submit: "ఫిర్యాదు నమోదు",
    nav_admin: "అడ్మిన్ కన్సోల్",
    nav_logout: "లాగౌట్",
    nav_menu_citizen: "పౌర పోర్టల్",
    nav_menu_admin: "పరిపాలన",
    ai_ready: "జెమిని AI సిద్ధంగా ఉంది",
    ai_fallback: "రూల్-బేస్డ్ ఫాల్‌బ్యాక్ మోడ్",

    // Landing Page
    hero_badge: "AI ఆధారిత ప్రజా మౌలిక సదుపాయాల పరిష్కార వేదిక",
    hero_title_1: "మెరుగైన ప్రజా సమస్యల పరిష్కారం.",
    hero_title_2: "గుర్తించండి. విశ్లేషించండి. కేటాయించండి. పరిష్కరించండి.",
    hero_desc:
      "రోడ్డు గుంతలు, చెత్త నిండడం, పనిచేయని వీధి దీపాలు, నీటి లీకేజీ మరియు డ్రైనేజీ సమస్యలను పౌరులు సులభంగా నివేదించవచ్చు. AI తీవ్రతను అంచనా వేసి సంబంధిత విభాగానికి సిఫార్సు చేస్తుంది.",
    hero_cta_report: "సమస్యను నివేదించండి",
    hero_cta_track: "ఫిర్యాదు ట్రాక్ చేయండి",
    hero_cta_admin: "అడ్మిన్ అనలిటిక్స్",
    features_title: "వేగవంతమైన పౌర స్పందన కోసం రూపొందించబడింది",
    features_sub: "పౌర నివేదిక నుండి పరిష్కారం వరకు పూర్తి పారదర్శక ప్రక్రియ.",
    f1_title: "AI ఫిర్యాదు & ఫోటో విశ్లేషణ",
    f1_desc: "బ్యాక్‌ఎండ్‌లో Google Gemini ద్వారా వివరణ మరియు ఫోటోలను విశ్లేషిస్తుంది; API అందుబాటులో లేనప్పుడు రూల్-బేస్డ్ ఫాల్‌బ్యాక్ పనిచేస్తుంది.",
    f2_title: "తీవ్రత అంచనా",
    f2_desc: "సమస్య తీవ్రతను తక్కువ, మధ్యస్థం, అధికం లేదా అత్యవసరంగా వర్గీకరించి కారణాన్ని వివరిస్తుంది.",
    f3_title: "విభాగ కేటాయింపు",
    f3_desc: "రోడ్లు, పారిశుద్ధ్యం, నీటి సరఫరా, విద్యుత్ మరియు డ్రైనేజీ విభాగాలకు ఆటోమేటిక్ సిఫార్సు.",
    f4_title: "లైవ్ ఫిర్యాదు ట్రాకింగ్",
    f4_desc: "ప్రతి ఫిర్యాదుకు ప్రత్యేక FXF ID మరియు 5-దశల పురోగతి చరిత్ర లభిస్తుంది.",
    f5_title: "అడ్మిన్ అనలిటిక్స్ కన్సోల్",
    f5_desc: "SQLite డేటాబేస్ ఆధారిత రియల్-టైమ్ చార్టులు మరియు విభాగ గణాంకాలు.",
    f6_title: "తెలుగు & ఇంగ్లీష్ మద్దతు",
    f6_desc: "పౌరుల సౌకర్యం కోసం తక్షణ ద్విభాషా ఇంటర్‌ఫేస్.",
    how_title: "FIXFLOW AI ఎలా పనిచేస్తుంది",
    how_sub: "నాలుగు దశలలో పౌర సమస్యలను వేగంగా పరిష్కరించండి.",
    step1_title: "గుర్తించండి",
    step1_desc: "పౌరులు సమస్య వివరాలు, ప్రదేశం, వర్గం మరియు ఫోటోను సమర్పిస్తారు.",
    step2_title: "విశ్లేషించండి",
    step2_desc: "AI వివరణను విశ్లేషించి వర్గం, తీవ్రత మరియు తదుపరి చర్యలను అందిస్తుంది.",
    step3_title: "కేటాయించండి",
    step3_desc: "సంబంధిత మున్సిపల్ విభాగానికి సమస్యను సిఫార్సు చేస్తుంది.",
    step4_title: "పరిష్కరించండి",
    step4_desc: "అధికారులు స్థితిని నవీకరిస్తారు, పౌరులు లైవ్‌లో ట్రాక్ చేస్తారు.",

    // Auth
    login_title: "FIXFLOW AI లోకి లాగిన్ అవ్వండి",
    login_sub: "మీ పౌర పోర్టల్ లేదా అడ్మిన్ కన్సోల్‌ను యాక్సెస్ చేయండి.",
    tab_citizen: "పౌర లాగిన్",
    tab_admin: "అడ్మిన్ లాగిన్",
    label_email: "ఇమెయిల్ చిరునామా",
    label_password: "పాస్‌వర్డ్",
    label_fullname: "పూర్తి పేరు",
    label_phone: "ఫోన్ నంబర్ (ఐచ్ఛికం)",
    label_confirm_password: "పాస్‌వర్డ్ నిర్ధారించండి",
    btn_signin: "లాగిన్",
    btn_create_account: "పౌర ఖాతా సృష్టించండి",
    register_title: "కొత్త పౌర ఖాతా నమోదు",
    register_sub: "సమస్యలను నివేదించడానికి మరియు ట్రాక్ చేయడానికి నమోదు చేసుకోండి.",

    // Citizen Dashboard
    dash_title: "పౌర డాష్‌బోర్డ్",
    dash_sub: "మీరు నమోదు చేసిన ఫిర్యాదులు మరియు పరిష్కార స్థితిని చూడండి.",
    stat_total: "మొత్తం ఫిర్యాదులు",
    stat_pending: "పెండింగ్‌లో ఉన్నాయి",
    stat_in_progress: "పురోగతిలో ఉన్నాయి",
    stat_resolved: "పరిష్కరించబడినవి",
    stat_high_priority: "అధిక / అత్యవసర",
    btn_new_complaint: "కొత్త ఫిర్యాదు నమోదు",
    recent_history: "మీ ఫిర్యాదుల చరిత్ర",
    demo_showcase_title: "నమూనా డెమో ఫిర్యాదులు (Demo Data)",
    th_code: "ఫిర్యాదు ID",
    th_title: "సమస్య శీర్షిక",
    th_category: "వర్గం",
    th_severity: "తీవ్రత",
    th_department: "విభాగం",
    th_status: "స్థితి",
    th_actions: "చర్యలు",
    btn_track: "ట్రాక్",

    // Submit Complaint
    submit_title: "ప్రజా సమస్యను నివేదించండి",
    submit_sub: "ఇంగ్లీష్, తెలుగు లేదా ఆంగ్ల అక్షరాలలో తెలుగులో (Tenglish) రాయండి. AI అక్షర దోషాలను సరిదిద్ది, ఉద్దేశ్యాన్ని గుర్తించి, అస్పష్టంగా ఉంటే వివరణ అడుగుతుంది.",
    label_complaint_title: "ఫిర్యాదు శీర్షిక",
    label_location: "ప్రదేశం / ల్యాండ్‌మార్క్",
    label_category: "సమస్య వర్గం",
    label_description: "సమస్య వివరణ (English / తెలుగు / Tenglish)",
    hint_multilingual: "అక్షర దోషాలు మరియు తెలుగు ట్రాన్స్‌లిటరేషన్ స్వయంచాలకంగా సరిదిద్దబడి పక్కపక్కనే చూపబడతాయి.",
    label_image: "ఫోటో అప్‌లోడ్ చేయండి (ఐచ్ఛికం, గరిష్టంగా 5 MB)",
    btn_preview_ai: "దశ 1: విశ్లేషించండి & సమీక్షించండి",
    btn_submit_complaint: "ఫిర్యాదు సమర్పించండి",
    ai_panel_title: "AI అవగాహన & నిర్ధారణ",
    ai_panel_sub: "సమర్పించే ముందు సరిదిద్దిన వివరణ, విశ్వాస స్థాయి మరియు విభాగాన్ని నిర్ధారించండి.",
    ai_empty_title: "సమర్పించే ముందు దశ 1 అవసరం",
    ai_empty_desc: "అక్షర సవరణలు, భాషా విశ్లేషణ మరియు AI విశ్వాస స్థాయిని చూడటానికి దశ 1 బటన్‌పై క్లిక్ చేయండి.",
    label_confidence: "AI విశ్వాస స్థాయి (Confidence)",
    clarification_heading: "స్పష్టత అవసరం (వర్గీకరణ అనిశ్చితంగా ఉంది)",
    label_corrections: "గుర్తించిన అక్షర / ట్రాన్స్‌లిటరేషన్ సవరణలు",
    label_original_desc: "అసలు వివరణ",
    label_corrected_desc: "సరిదిద్దిన వివరణ (మార్చవచ్చు)",
    label_corrected_confirmed: "సరిదిద్దిన / నిర్ధారించిన వివరణ",
    confirm_checkbox_text: "సరిదిద్దిన వివరణ, AI విశ్వాస స్థాయి మరియు విభాగ సిఫార్సును నేను పరిశీలించి తుది సమర్పణకు నిర్ధారిస్తున్నాను.",
    btn_confirm_submit: "దశ 2: నిర్ధారించి సమర్పించండి",

    // Tracking
    track_title: "ఫిర్యాదు స్థితిని ట్రాక్ చేయండి",
    track_sub: "లైవ్ పురోగతిని చూడటానికి మీ ప్రత్యేక FIXFLOW ID ని నమోదు చేయండి.",
    btn_search: "వెతకండి",
    status_history: "స్థితి & నవీకరణ చరిత్ర",
    ai_report: "AI విశ్లేషణ నివేదిక",
    resolution_notes: "అధికారి పరిష్కార గమనికలు",

    // Admin
    admin_title: "అడ్మినిస్ట్రేటర్ ఆపరేషన్స్ కన్సోల్",
    admin_sub: "ఫిర్యాదులను పరిశీలించండి, విభాగాలను కేటాయించండి, స్థితిని నవీకరించండి.",
    chart_category: "వర్గం వారీగా ఫిర్యాదులు",
    chart_status: "స్థితి వారీగా ఫిర్యాదులు",
    chart_severity: "తీవ్రత పంపిణీ",
    chart_resolution: "పరిష్కార & విభాగ గణాంకాలు",
    all_records: "అన్ని ఫిర్యాదుల రికార్డులు",
    btn_filter: "ఫిల్టర్ చేయండి",
    btn_reset: "రీసెట్",
    btn_manage: "నిర్వహించండి",
    modal_manage_title: "ఫిర్యాదు నిర్వహణ",
    btn_save_update: "స్థితిని సేవ్ చేయండి",
    btn_cancel: "రద్దు చేయండి",
  },
};

function getSavedLang() {
  return localStorage.getItem("fixflow_lang") === "te" ? "te" : "en";
}

function applyLanguage(lang) {
  const dict = TRANSLATIONS[lang] || TRANSLATIONS.en;
  localStorage.setItem("fixflow_lang", lang);
  document.documentElement.lang = lang === "te" ? "te" : "en";

  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    if (dict[key]) {
      el.textContent = dict[key];
    }
  });

  document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
    const key = el.getAttribute("data-i18n-placeholder");
    if (dict[key]) {
      el.setAttribute("placeholder", dict[key]);
    }
  });

  document.querySelectorAll(".lang-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.getAttribute("data-lang") === lang);
  });
}

function initLanguageSwitcher() {
  const saved = getSavedLang();
  applyLanguage(saved);
  document.querySelectorAll(".lang-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      applyLanguage(btn.getAttribute("data-lang"));
    });
  });
}

function initSidebar() {
  const sidebar = document.getElementById("appSidebar");
  const backdrop = document.getElementById("sidebarBackdrop");
  const openBtn = document.getElementById("mobileMenuBtn");

  if (!sidebar || !openBtn) return;

  const closeMenu = () => {
    sidebar.classList.remove("open");
    if (backdrop) backdrop.classList.remove("open");
  };

  openBtn.addEventListener("click", () => {
    sidebar.classList.toggle("open");
    if (backdrop) backdrop.classList.toggle("open");
  });

  if (backdrop) {
    backdrop.addEventListener("click", closeMenu);
  }
}

function initAlerts() {
  document.querySelectorAll(".alert-close").forEach((btn) => {
    btn.addEventListener("click", () => {
      const alert = btn.closest(".alert");
      if (alert) alert.remove();
    });
  });
}

function showToast(message, type = "info") {
  let stack = document.getElementById("dynamicToastStack");
  if (!stack) {
    stack = document.createElement("div");
    stack.id = "dynamicToastStack";
    stack.className = "flash-stack";
    const container = document.querySelector(".page-content") || document.body;
    container.prepend(stack);
  }
  const div = document.createElement("div");
  div.className = `alert alert-${type}`;
  div.innerHTML = `<span></span><button type="button" class="alert-close" aria-label="Close">&times;</button>`;
  div.querySelector("span").textContent = message;
  div.querySelector(".alert-close").addEventListener("click", () => div.remove());
  stack.appendChild(div);
  setTimeout(() => div.remove(), 6000);
}

/* --------------------------------------------------------------------------
   Complaint Submission: Image Preview, Multilingual AI Review & Confirmation
   -------------------------------------------------------------------------- */
function initComplaintForm() {
  const form = document.getElementById("complaintForm");
  if (!form) return;

  const imageInput = document.getElementById("imageInput");
  const previewBox = document.getElementById("imagePreviewBox");
  const previewImg = document.getElementById("imagePreviewImg");
  const uploadLabel = document.getElementById("uploadFileName");
  const previewBtn = document.getElementById("previewAiBtn");
  const aiResultBox = document.getElementById("aiPreviewResult");
  const aiEmptyBox = document.getElementById("aiPreviewEmpty");

  const descInput = document.getElementById("descriptionInput");
  const titleInput = document.getElementById("titleInput");
  const locationInput = document.getElementById("locationInput");
  const categoryInput = document.getElementById("categoryInput");
  const correctedHidden = document.getElementById("correctedDescriptionHidden");
  const confirmedHidden = document.getElementById("userConfirmedHidden");

  const correctedEdit = document.getElementById("aiCorrectedDescEdit");
  const reanalyzeEditedBtn = document.getElementById("reanalyzeEditedBtn");
  const applyClarificationBtn = document.getElementById("applyClarificationBtn");
  const clarificationReplyInput = document.getElementById("clarificationReplyInput");
  const applyLocationBtn = document.getElementById("applyLocationBtn");
  const confirmCheck = document.getElementById("confirmCheckInput");
  const finalSubmitBtn = document.getElementById("finalSubmitBtn");

  let lastExtractedLocation = "";

  if (imageInput && previewBox && previewImg) {
    imageInput.addEventListener("change", () => {
      const file = imageInput.files && imageInput.files[0];
      if (!file) {
        previewBox.style.display = "none";
        if (uploadLabel) uploadLabel.textContent = "Click to choose PNG, JPG, JPEG, or WEBP (max 5 MB)";
        return;
      }
      if (file.size > 5 * 1024 * 1024) {
        showToast("Selected image exceeds the 5 MB limit.", "danger");
        imageInput.value = "";
        previewBox.style.display = "none";
        return;
      }
      if (uploadLabel) uploadLabel.textContent = `${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
      const reader = new FileReader();
      reader.onload = (e) => {
        previewImg.src = e.target.result;
        previewBox.style.display = "block";
      };
      reader.readAsDataURL(file);
    });
  }

  function renderAiReview(a, preserveEditedText = false) {
    if (aiEmptyBox) aiEmptyBox.style.display = "none";
    if (!aiResultBox) return;
    aiResultBox.style.display = "block";

    document.getElementById("aiPrevMode").textContent = a.analysis_label || "Analysis Engine";
    document.getElementById("aiPrevLang").textContent = a.detected_language || "English";

    const classBadge = document.getElementById("aiPrevClassStatus");
    classBadge.textContent = a.classification_status || "AI Suggested";
    classBadge.className = a.is_ambiguous ? "badge badge-critical" : "badge badge-submitted";

    // Confidence Indicator (never invent score when null/Uncertain)
    const level = a.confidence_level || "Uncertain";
    const hasPct = typeof a.confidence_percent === "number";
    const confBar = document.getElementById("aiPrevConfBar");
    if (hasPct) {
      document.getElementById("aiPrevConfText").textContent = `${a.confidence_percent}% (${level})`;
      confBar.style.width = `${a.confidence_percent}%`;
    } else {
      document.getElementById("aiPrevConfText").textContent = `${level} (Clarification Needed)`;
      confBar.style.width = "18%";
    }
    confBar.className = `confidence-fill ${level === "High" ? "high" : (level === "Medium" ? "medium" : "low")}`;

    // Potential Duplicate Notice
    const dupBox = document.getElementById("aiDuplicateBox");
    if (dupBox) {
      if (a.potential_duplicate) {
        const d = a.potential_duplicate;
        dupBox.style.display = "block";
        document.getElementById("aiDupSimBadge").textContent = `${d.similarity_percent}% Match`;
        document.getElementById("aiDupSummary").textContent =
          `Matches active complaint ${d.main_complaint_code} ("${d.main_title}") at ${d.main_location} (${d.main_report_count} report(s) so far).`;
      } else {
        dupBox.style.display = "none";
      }
    }

    // Ambiguity / Medium Confidence Clarification Box
    const clarBox = document.getElementById("aiClarificationBox");
    if (a.clarification_question) {
      clarBox.style.display = "block";
      document.getElementById("aiClarificationQuestion").textContent = a.clarification_question;
    } else {
      clarBox.style.display = "none";
    }

    // Spelling / Transliteration Correction Chips
    const corrWrap = document.getElementById("aiCorrectionsWrap");
    const corrChips = document.getElementById("aiCorrectionChips");
    const corrs = a.spelling_corrections || [];
    if (corrs.length > 0) {
      corrWrap.style.display = "block";
      corrChips.innerHTML = "";
      corrs.forEach((c) => {
        const chip = document.createElement("span");
        chip.className = "correction-chip";
        const origSpan = document.createElement("span");
        origSpan.className = "orig";
        origSpan.textContent = c.original;
        const arrow = document.createTextNode(" → ");
        const fixedSpan = document.createElement("span");
        fixedSpan.className = "fixed";
        fixedSpan.textContent = c.corrected;
        chip.appendChild(origSpan);
        chip.appendChild(arrow);
        chip.appendChild(fixedSpan);
        corrChips.appendChild(chip);
      });
    } else {
      corrWrap.style.display = "none";
    }

    // Side-by-side Original vs Editable Corrected
    document.getElementById("aiOrigDesc").textContent = descInput.value.trim() || a.original_description || "";
    if (!preserveEditedText && correctedEdit) {
      correctedEdit.value = a.corrected_description || descInput.value.trim();
    }
    if (correctedHidden && correctedEdit) {
      correctedHidden.value = correctedEdit.value;
    }

    // Extracted Understanding
    const catEl = document.getElementById("aiPrevCategory");
    catEl.textContent = a.detected_category;
    catEl.style.color = a.is_ambiguous ? "#fb7185" : "#ffffff";

    const prioVal = a.priority || a.severity || "Medium";
    const sevBadge = document.getElementById("aiPrevSeverity");
    sevBadge.textContent = prioVal;
    sevBadge.className = `badge badge-${prioVal.toLowerCase()}`;
    const prioReasonEl = document.getElementById("aiPrevPriorityReason");
    if (prioReasonEl) {
      prioReasonEl.textContent = a.priority_reason || "—";
    }

    document.getElementById("aiPrevIntent").textContent = a.extracted_intent || "—";
    document.getElementById("aiPrevDept").textContent = a.recommended_department || "—";
    document.getElementById("aiPrevReasoning").textContent = a.reasoning || "";

    lastExtractedLocation = (a.extracted_location || "").trim();
    const locEl = document.getElementById("aiPrevLocation");
    if (lastExtractedLocation) {
      locEl.textContent = lastExtractedLocation;
      if (applyLocationBtn) applyLocationBtn.style.display = "inline-flex";
      if (locationInput && !locationInput.value.trim()) {
        locationInput.value = lastExtractedLocation;
      }
    } else {
      locEl.textContent = locationInput.value.trim() || "Not detected in description (please enter in Location field)";
      if (applyLocationBtn) applyLocationBtn.style.display = "none";
    }

    const stepsUl = document.getElementById("aiPrevSteps");
    stepsUl.innerHTML = "";
    if ((a.next_steps || []).length > 0) {
      a.next_steps.forEach((step) => {
        const li = document.createElement("li");
        li.textContent = step;
        stepsUl.appendChild(li);
      });
    } else {
      const li = document.createElement("li");
      li.style.color = "#fbbf24";
      li.textContent = "Definitive solution withheld until clarification is provided (Low / Uncertain confidence).";
      stepsUl.appendChild(li);
    }

    // Reset confirmation checkbox on every new analysis so user explicitly confirms
    const gateBox = document.getElementById("confirmGateBox");
    const confirmText = document.getElementById("confirmCheckText");
    if (confirmCheck) confirmCheck.checked = false;
    if (finalSubmitBtn) finalSubmitBtn.disabled = true;
    if (confirmedHidden) confirmedHidden.value = "false";

    if (a.is_ambiguous) {
      gateBox.classList.add("uncertain");
      confirmText.textContent =
        "Classification is currently UNCERTAIN. I recommend answering the clarification prompt above first—or check here to confirm manual administrator triage.";
    } else {
      gateBox.classList.remove("uncertain");
      applyLanguage(getSavedLang());
    }
  }

  async function runAnalysis(descriptionText, preserveEditedText = false) {
    const title = titleInput.value.trim();
    const location = locationInput.value.trim();
    const category = categoryInput.value;

    if (descriptionText.length < 6) {
      showToast("Please enter a complaint description (6+ characters) before running AI analysis.", "warning");
      return;
    }

    const origHtml = previewBtn ? previewBtn.innerHTML : "";
    if (previewBtn) {
      previewBtn.disabled = true;
      previewBtn.innerHTML = `<span class="spinner"></span> Analysing...`;
    }

    try {
      const fd = new FormData();
      fd.append("title", title);
      fd.append("description", descriptionText);
      fd.append("location", location);
      fd.append("category", category);
      if (imageInput && imageInput.files && imageInput.files[0]) {
        fd.append("image", imageInput.files[0]);
      }

      const res = await fetch("/api/analyze-preview", {
        method: "POST",
        body: fd,
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || "Could not analyze complaint.", "danger");
        return;
      }
      renderAiReview(data.analysis, preserveEditedText);
    } catch (err) {
      showToast("Network error while running AI analysis.", "danger");
    } finally {
      if (previewBtn) {
        previewBtn.disabled = false;
        previewBtn.innerHTML = origHtml;
      }
    }
  }

  if (previewBtn) {
    previewBtn.addEventListener("click", () => {
      runAnalysis(descInput.value.trim(), false);
    });
  }

  if (reanalyzeEditedBtn && correctedEdit) {
    reanalyzeEditedBtn.addEventListener("click", () => {
      const edited = correctedEdit.value.trim();
      if (edited.length < 6) {
        showToast("Edited description must be at least 6 characters.", "warning");
        return;
      }
      runAnalysis(edited, true);
    });
  }

  if (applyClarificationBtn && clarificationReplyInput) {
    applyClarificationBtn.addEventListener("click", () => {
      const extra = clarificationReplyInput.value.trim();
      if (extra.length < 3) {
        showToast("Please enter a brief clarification detail first.", "warning");
        return;
      }
      const combined = `${descInput.value.trim()}. Clarification: ${extra}`;
      descInput.value = combined;
      clarificationReplyInput.value = "";
      runAnalysis(combined, false);
    });
  }

  if (applyLocationBtn && locationInput) {
    applyLocationBtn.addEventListener("click", () => {
      if (lastExtractedLocation) {
        locationInput.value = lastExtractedLocation;
        showToast(`Location updated to: ${lastExtractedLocation}`, "success");
      }
    });
  }

  if (correctedEdit && correctedHidden) {
    correctedEdit.addEventListener("input", () => {
      correctedHidden.value = correctedEdit.value;
    });
  }

  if (confirmCheck && finalSubmitBtn && confirmedHidden) {
    confirmCheck.addEventListener("change", () => {
      finalSubmitBtn.disabled = !confirmCheck.checked;
      confirmedHidden.value = confirmCheck.checked ? "true" : "false";
    });
  }

  if (finalSubmitBtn) {
    finalSubmitBtn.addEventListener("click", () => {
      if (!confirmCheck || !confirmCheck.checked) {
        showToast("Please check the confirmation box before submitting.", "warning");
        return;
      }
      if (titleInput.value.trim().length < 5) {
        showToast("Please enter a Complaint Title (at least 5 characters).", "danger");
        titleInput.focus();
        return;
      }
      if (locationInput.value.trim().length < 3) {
        showToast("Please enter a Location / Landmark (at least 3 characters).", "danger");
        locationInput.focus();
        return;
      }
      if (correctedEdit && correctedHidden) {
        correctedHidden.value = correctedEdit.value.trim() || descInput.value.trim();
      }
      confirmedHidden.value = "true";
      form.submit();
    });
  }

  // Prevent accidental Enter-key form submit before confirmation
  form.addEventListener("submit", (e) => {
    if (!confirmedHidden || confirmedHidden.value !== "true") {
      e.preventDefault();
      runAnalysis(descInput.value.trim(), false);
      showToast("Please review the AI analysis and confirm before final submission.", "info");
    }
  });

  // Restore server-returned review state if present
  const initialReviewEl = document.getElementById("initialReviewAnalysis");
  if (initialReviewEl) {
    try {
      const initialData = JSON.parse(initialReviewEl.textContent);
      renderAiReview(initialData, Boolean(correctedHidden && correctedHidden.value));
    } catch (e) {
      console.error("Could not parse initialReviewAnalysis", e);
    }
  }
}

/* --------------------------------------------------------------------------
   SVG Analytics Charts (Zero external dependencies, crisp dark theme)
   -------------------------------------------------------------------------- */
function renderHorizontalBarChart(containerId, dataMap, palette) {
  const el = document.getElementById(containerId);
  if (!el) return;
  const entries = Object.entries(dataMap || {});
  const maxVal = Math.max(1, ...entries.map(([, v]) => v));

  el.innerHTML = "";
  const wrap = document.createElement("div");
  wrap.style.display = "flex";
  wrap.style.flexDirection = "column";
  wrap.style.gap = "11px";

  entries.forEach(([label, val], idx) => {
    const color = palette[idx % palette.length];
    const pct = Math.round((val / maxVal) * 100);
    const row = document.createElement("div");
    row.innerHTML = `
      <div style="display:flex;justify-content:space-between;font-size:0.82rem;margin-bottom:4px;">
        <span style="color:#cbd5e1;font-weight:600;"></span>
        <span style="color:#ffffff;font-weight:700;">${val}</span>
      </div>
      <div style="height:10px;background:rgba(10,20,40,0.9);border-radius:999px;overflow:hidden;border:1px solid rgba(148,163,184,0.1);">
        <div style="width:${pct}%;height:100%;background:${color};border-radius:999px;transition:width 0.55s ease;"></div>
      </div>
    `;
    row.querySelector("span").textContent = label;
    wrap.appendChild(row);
  });
  el.appendChild(wrap);
}

function renderDonutChart(containerId, dataMap, colorMap) {
  const el = document.getElementById(containerId);
  if (!el) return;
  const entries = Object.entries(dataMap || {});
  const total = entries.reduce((acc, [, v]) => acc + v, 0);

  const size = 176;
  const stroke = 24;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  let offset = 0;

  let arcs = "";
  if (total === 0) {
    arcs = `<circle cx="${size / 2}" cy="${size / 2}" r="${radius}" fill="none" stroke="rgba(148,163,184,0.2)" stroke-width="${stroke}" />`;
  } else {
    entries.forEach(([label, val]) => {
      if (val <= 0) return;
      const dash = (val / total) * circumference;
      const color = colorMap[label] || "#3b82f6";
      arcs += `<circle cx="${size / 2}" cy="${size / 2}" r="${radius}" fill="none" stroke="${color}" stroke-width="${stroke}" stroke-dasharray="${dash} ${circumference - dash}" stroke-dashoffset="${-offset}" transform="rotate(-90 ${size / 2} ${size / 2})" />`;
      offset += dash;
    });
  }

  let legendHtml = "";
  entries.forEach(([label, val]) => {
    const pct = total > 0 ? Math.round((val / total) * 100) : 0;
    const color = colorMap[label] || "#3b82f6";
    legendHtml += `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;font-size:0.82rem;padding:4px 0;">
        <span style="display:inline-flex;align-items:center;gap:8px;color:#cbd5e1;">
          <span style="width:10px;height:10px;border-radius:3px;background:${color};display:inline-block;"></span>
          ${label}
        </span>
        <span style="font-weight:700;color:#fff;">${val} <span style="color:#64748b;font-weight:500;">(${pct}%)</span></span>
      </div>
    `;
  });

  el.innerHTML = `
    <div style="display:flex;flex-wrap:wrap;align-items:center;gap:22px;">
      <div style="position:relative;width:${size}px;height:${size}px;flex-shrink:0;">
        <svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}">
          ${arcs}
        </svg>
        <div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;pointer-events:none;">
          <div style="font-size:1.65rem;font-weight:800;color:#fff;line-height:1;">${total}</div>
          <div style="font-size:0.72rem;color:#94a3b8;text-transform:uppercase;letter-spacing:0.05em;">Total</div>
        </div>
      </div>
      <div style="flex:1;min-width:170px;">${legendHtml}</div>
    </div>
  `;
}

function renderSeverityColumns(containerId, dataMap) {
  const el = document.getElementById(containerId);
  if (!el) return;
  const order = ["Low", "Medium", "High", "Critical"];
  const colors = {
    Low: "#10b981",
    Medium: "#f59e0b",
    High: "#fb923c",
    Critical: "#f43f5e",
  };
  const maxVal = Math.max(1, ...order.map((k) => dataMap[k] || 0));

  let cols = "";
  order.forEach((sev) => {
    const val = dataMap[sev] || 0;
    const h = Math.max(8, Math.round((val / maxVal) * 140));
    cols += `
      <div style="flex:1;display:flex;flex-direction:column;align-items:center;gap:8px;">
        <span style="font-size:0.9rem;font-weight:800;color:#fff;">${val}</span>
        <div style="width:100%;max-width:54px;height:145px;background:rgba(10,20,40,0.85);border-radius:10px;display:flex;align-items:flex-end;padding:4px;border:1px solid rgba(148,163,184,0.12);">
          <div style="width:100%;height:${val === 0 ? 4 : h}px;background:${colors[sev]};border-radius:7px;transition:height 0.55s ease;"></div>
        </div>
        <span style="font-size:0.78rem;font-weight:700;color:${colors[sev]};">${sev}</span>
      </div>
    `;
  });

  el.innerHTML = `<div style="display:flex;align-items:flex-end;gap:14px;padding-top:10px;">${cols}</div>`;
}

function renderResolutionStats(containerId, analytics) {
  const el = document.getElementById(containerId);
  if (!el) return;
  const rate = analytics.resolution_rate || 0;
  const resolved = analytics.resolved || 0;
  const total = analytics.total || 0;

  const deptEntries = Object.entries(analytics.by_department || {});
  const maxDept = Math.max(1, ...deptEntries.map(([, v]) => v));

  let deptRows = "";
  deptEntries.forEach(([dept, count]) => {
    const pct = Math.round((count / maxDept) * 100);
    const shortDept = dept.replace(" Department", "");
    deptRows += `
      <div style="margin-bottom:8px;">
        <div style="display:flex;justify-content:space-between;font-size:0.78rem;margin-bottom:3px;">
          <span style="color:#cbd5e1;">${shortDept}</span>
          <span style="color:#22d3ee;font-weight:700;">${count}</span>
        </div>
        <div style="height:6px;background:rgba(10,20,40,0.9);border-radius:999px;overflow:hidden;">
          <div style="width:${pct}%;height:100%;background:linear-gradient(90deg,#2563eb,#06b6d4);border-radius:999px;"></div>
        </div>
      </div>
    `;
  });

  el.innerHTML = `
    <div style="display:flex;align-items:center;justify-content:space-between;padding:12px 14px;border-radius:12px;background:rgba(16,185,129,0.08);border:1px solid rgba(16,185,129,0.25);margin-bottom:14px;">
      <div>
        <div style="font-size:0.76rem;color:#94a3b8;font-weight:600;">Overall Resolution Rate</div>
        <div style="font-size:1.55rem;font-weight:800;color:#34d399;">${rate}%</div>
      </div>
      <div style="text-align:right;font-size:0.82rem;color:#cbd5e1;">
        <div><strong>${resolved}</strong> / ${total}</div>
        <div style="color:#94a3b8;font-size:0.74rem;">Complaints Resolved</div>
      </div>
    </div>
    <div>${deptRows}</div>
  `;
}

function renderAllAdminCharts(analytics) {
  if (!analytics) return;
  renderHorizontalBarChart("chartCategory", analytics.by_category, [
    "#3b82f6",
    "#06b6d4",
    "#818cf8",
    "#f59e0b",
    "#10b981",
    "#94a3b8",
  ]);
  renderDonutChart("chartStatus", analytics.by_status, {
    Submitted: "#60a5fa",
    "Under Review": "#818cf8",
    Assigned: "#22d3ee",
    "In Progress": "#f59e0b",
    Resolved: "#10b981",
  });
  renderSeverityColumns("chartSeverity", analytics.by_severity);
  renderResolutionStats("chartResolution", analytics);
}

/* --------------------------------------------------------------------------
   Admin Modal & Live Update
   -------------------------------------------------------------------------- */
function initAdminConsole() {
  const dataEl = document.getElementById("adminAnalyticsData");
  if (dataEl) {
    try {
      const analytics = JSON.parse(dataEl.textContent);
      renderAllAdminCharts(analytics);
    } catch (e) {
      console.error("Failed to parse analytics JSON", e);
    }
  }

  const modal = document.getElementById("adminModal");
  const closeModalBtn = document.getElementById("closeAdminModal");
  const cancelModalBtn = document.getElementById("cancelAdminModal");
  const updateForm = document.getElementById("adminUpdateForm");

  if (!modal) return;

  const closeModal = () => modal.classList.remove("open");
  if (closeModalBtn) closeModalBtn.addEventListener("click", closeModal);
  if (cancelModalBtn) cancelModalBtn.addEventListener("click", closeModal);
  modal.addEventListener("click", (e) => {
    if (e.target === modal) closeModal();
  });

  document.querySelectorAll(".btn-open-manage").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const code = btn.getAttribute("data-code");
      if (!code) return;
      await openManageModal(code, modal);
    });
  });

  document.querySelectorAll(".btn-separate-dup").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const code = btn.getAttribute("data-code");
      if (!code) return;
      const orig = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = `<span class="spinner"></span> Separating...`;
      try {
        const res = await fetch(`/api/admin/complaints/${encodeURIComponent(code)}/separate`, {
          method: "POST",
        });
        const data = await res.json();
        if (!res.ok) {
          showToast(data.error || "Failed to separate duplicate complaint.", "danger");
          btn.disabled = false;
          btn.innerHTML = orig;
          return;
        }
        showToast(data.message || `Separated ${code} into an independent complaint.`, "success");
        setTimeout(() => window.location.reload(), 650);
      } catch (err) {
        showToast("Network error while separating duplicate.", "danger");
        btn.disabled = false;
        btn.innerHTML = orig;
      }
    });
  });

  document.querySelectorAll(".btn-ack-alert").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const alertId = btn.getAttribute("data-alert-id");
      if (!alertId) return;
      btn.disabled = true;
      try {
        const res = await fetch(`/api/admin/alerts/${encodeURIComponent(alertId)}/acknowledge`, {
          method: "POST",
        });
        const data = await res.json();
        if (!res.ok) {
          showToast(data.error || "Could not acknowledge alert.", "danger");
          btn.disabled = false;
          return;
        }
        showToast(data.message || "Alert acknowledged.", "success");
        setTimeout(() => window.location.reload(), 500);
      } catch (err) {
        showToast("Network error acknowledging alert.", "danger");
        btn.disabled = false;
      }
    });
  });

  document.querySelectorAll(".btn-reopen-complaint").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const code = btn.getAttribute("data-code");
      if (!code) return;
      btn.disabled = true;
      try {
        const res = await fetch(`/api/admin/complaints/${encodeURIComponent(code)}/reopen`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ status: "Under Review" }),
        });
        const data = await res.json();
        if (!res.ok) {
          showToast(data.error || "Could not reopen complaint.", "danger");
          btn.disabled = false;
          return;
        }
        showToast(data.message || `Reopened ${code}`, "success");
        setTimeout(() => window.location.reload(), 550);
      } catch (err) {
        showToast("Network error reopening complaint.", "danger");
        btn.disabled = false;
      }
    });
  });

  if (updateForm) {
    updateForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const code = document.getElementById("modalComplaintCode").value;
      const status = document.getElementById("modalStatus").value;
      const priorityEl = document.getElementById("modalPriority");
      const priorityReasonEl = document.getElementById("modalPriorityReason");
      const assigned_department = document.getElementById("modalDepartment").value;
      const resolution_notes = document.getElementById("modalNotes").value;
      const compImgInput = document.getElementById("modalCompletionImage");
      const saveBtn = document.getElementById("modalSaveBtn");

      const orig = saveBtn.innerHTML;
      saveBtn.disabled = true;
      saveBtn.innerHTML = `<span class="spinner"></span> Saving...`;

      try {
        let fetchOpts;
        if (compImgInput && compImgInput.files && compImgInput.files.length > 0) {
          const fd = new FormData();
          fd.append("status", status);
          fd.append("priority", priorityEl ? priorityEl.value : "");
          fd.append("priority_reason", priorityReasonEl ? priorityReasonEl.value.trim() : "");
          fd.append("assigned_department", assigned_department);
          fd.append("resolution_notes", resolution_notes);
          fd.append("completion_image", compImgInput.files[0]);
          fetchOpts = { method: "POST", body: fd };
        } else {
          fetchOpts = {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              status,
              priority: priorityEl ? priorityEl.value : "",
              priority_reason: priorityReasonEl ? priorityReasonEl.value.trim() : "",
              assigned_department,
              resolution_notes,
            }),
          };
        }
        const res = await fetch(`/api/admin/complaints/${encodeURIComponent(code)}/update`, fetchOpts);
        const data = await res.json();
        if (!res.ok) {
          showToast(data.error || "Failed to update complaint.", "danger");
          return;
        }

        // Update table row dynamically
        const row = document.querySelector(`tr[data-code="${code}"]`);
        if (row && data.complaint) {
          const statusCell = row.querySelector(".cell-status");
          const deptCell = row.querySelector(".cell-dept");
          const prioCell = row.querySelector(".cell-priority");
          if (statusCell) {
            const cls = "badge-" + data.complaint.status.toLowerCase().replace(/\s+/g, "-");
            statusCell.innerHTML = `<span class="badge ${cls}">${data.complaint.status}</span>`;
          }
          if (deptCell) {
            deptCell.textContent = data.complaint.assigned_department;
          }
          if (prioCell) {
            const p = data.complaint.priority || data.complaint.severity;
            prioCell.innerHTML = `<span class="badge badge-${p.toLowerCase()}">${p}</span><div style="font-size:0.7rem;color:var(--text-muted);max-width:210px;margin-top:3px;"></div>`;
            prioCell.querySelector("div").textContent = data.complaint.priority_reason || "";
          }
        }

        // Update KPI cards & charts dynamically from live SQLite response
        if (data.analytics) {
          const setMetric = (id, val) => {
            const node = document.getElementById(id);
            if (node) node.textContent = val;
          };
          setMetric("kpiTotal", data.analytics.total);
          setMetric("kpiPending", data.analytics.pending + data.analytics.in_progress);
          setMetric("kpiResolved", data.analytics.resolved);
          setMetric("kpiHighPriority", data.analytics.high_priority);
          renderAllAdminCharts(data.analytics);
        }

        closeModal();
        showToast(data.message || `Updated ${code}`, "success");
      } catch (err) {
        showToast("Network error while saving update.", "danger");
      } finally {
        saveBtn.disabled = false;
        saveBtn.innerHTML = orig;
      }
    });
  }
}

async function openManageModal(code, modal) {
  try {
    const res = await fetch(`/api/complaints/${encodeURIComponent(code)}`);
    const data = await res.json();
    if (!res.ok || !data.complaint) {
      showToast(data.error || "Could not load complaint details.", "danger");
      return;
    }
    const c = data.complaint;
    document.getElementById("modalComplaintCode").value = c.complaint_code;
    document.getElementById("modalTitleText").textContent = `${c.complaint_code} — ${c.title}`;
    document.getElementById("modalMetaText").textContent = `${c.category} • ${c.location} • Severity: ${c.severity}`;
    const origDescEl = document.getElementById("modalOrigDescText");
    if (origDescEl) origDescEl.textContent = c.original_description || c.description;
    document.getElementById("modalDescText").textContent = c.corrected_description || c.description;
    const langBadge = document.getElementById("modalLangBadge");
    if (langBadge) langBadge.textContent = c.detected_language || "English";
    const confBadge = document.getElementById("modalConfBadge");
    if (confBadge) {
      const confLabel = typeof c.confidence_percent === "number" ? `${c.confidence_percent}%` : (c.confidence_level || "Uncertain");
      confBadge.textContent = `${confLabel} • ${c.classification_status || "Confirmed"}`;
    }
    const intentEl = document.getElementById("modalIntentText");
    if (intentEl) intentEl.textContent = c.extracted_intent ? `Intent: ${c.extracted_intent}` : "";
    document.getElementById("modalAiText").textContent = `${c.ai_reasoning} (Recommended: ${c.recommended_department})`;
    document.getElementById("modalStatus").value = c.status;
    const modalPrio = document.getElementById("modalPriority");
    if (modalPrio) modalPrio.value = c.priority || c.severity || "Medium";
    const modalPrioReason = document.getElementById("modalPriorityReason");
    if (modalPrioReason) modalPrioReason.value = c.priority_reason || "";
    document.getElementById("modalDepartment").value = c.assigned_department;
    document.getElementById("modalNotes").value = c.resolution_notes || "";

    const imgWrap = document.getElementById("modalImageWrap");
    const imgEl = document.getElementById("modalImageEl");
    if (c.image_url) {
      imgEl.src = c.image_url;
      imgWrap.style.display = "block";
    } else {
      imgWrap.style.display = "none";
    }

    modal.classList.add("open");
  } catch (err) {
    showToast("Unable to load complaint details.", "danger");
  }
}

/* --------------------------------------------------------------------------
   Login Mode Tabs & Demo Quick Fill
   -------------------------------------------------------------------------- */
function initLoginPage() {
  const modeInput = document.getElementById("loginModeInput");
  const tabs = document.querySelectorAll(".mode-tab[data-login-mode]");
  if (modeInput && tabs.length) {
    tabs.forEach((tab) => {
      tab.addEventListener("click", () => {
        const mode = tab.getAttribute("data-login-mode");
        modeInput.value = mode;
        tabs.forEach((t) => t.classList.toggle("active", t === tab));
      });
    });
  }

  document.querySelectorAll(".btn-demo-fill").forEach((btn) => {
    btn.addEventListener("click", () => {
      const email = btn.getAttribute("data-email");
      const pass = btn.getAttribute("data-pass");
      const mode = btn.getAttribute("data-mode");
      const emailEl = document.getElementById("loginEmail");
      const passEl = document.getElementById("loginPassword");
      if (emailEl) emailEl.value = email;
      if (passEl) passEl.value = pass;
      if (modeInput && mode) {
        modeInput.value = mode;
        tabs.forEach((t) => t.classList.toggle("active", t.getAttribute("data-login-mode") === mode));
      }
    });
  });
}

/* --------------------------------------------------------------------------
   Citizen Feedback & Star Rating Form (/tracking)
   -------------------------------------------------------------------------- */
function initFeedbackForm() {
  const form = document.getElementById("citizenFeedbackForm");
  if (!form) return;

  const ratingInput = document.getElementById("feedbackRatingInput");
  const ratingLabel = document.getElementById("ratingLabelText");
  const starBtns = form.querySelectorAll(".star-btn");
  const feedbackTextEl = document.getElementById("feedbackTextInput");
  const stillExistsEl = document.getElementById("stillExistsCheck");
  const submitBtn = document.getElementById("submitFeedbackBtn");

  const labels = {
    1: "1 / 5 — Very Dissatisfied",
    2: "2 / 5 — Dissatisfied",
    3: "3 / 5 — Acceptable",
    4: "4 / 5 — Satisfied",
    5: "5 / 5 — Very Satisfied",
  };

  starBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const val = Number(btn.getAttribute("data-rating"));
      ratingInput.value = String(val);
      starBtns.forEach((b) => {
        b.classList.toggle("active", Number(b.getAttribute("data-rating")) <= val);
      });
      if (ratingLabel) ratingLabel.textContent = labels[val] || `${val} / 5`;
    });
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const code = form.getAttribute("data-code");
    const rating = Number(ratingInput.value);
    const feedback_text = feedbackTextEl ? feedbackTextEl.value.trim() : "";
    const problem_still_exists = stillExistsEl ? stillExistsEl.checked : false;

    if (!rating || rating < 1 || rating > 5) {
      showToast("Please select a star rating from 1 to 5.", "warning");
      return;
    }
    if (problem_still_exists && feedback_text.length < 5) {
      showToast("Please describe what problem still exists (at least 5 characters).", "warning");
      return;
    }

    const orig = submitBtn.innerHTML;
    submitBtn.disabled = true;
    submitBtn.innerHTML = `<span class="spinner"></span> Submitting...`;

    try {
      const res = await fetch(`/api/complaints/${encodeURIComponent(code)}/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ rating, feedback_text, problem_still_exists }),
      });
      const data = await res.json();
      if (!res.ok) {
        showToast(data.error || "Could not submit feedback.", "danger");
        submitBtn.disabled = false;
        submitBtn.innerHTML = orig;
        return;
      }
      showToast(data.message || "Thank you for your feedback!", "success");
      setTimeout(() => window.location.reload(), 650);
    } catch (err) {
      showToast("Network error submitting feedback.", "danger");
      submitBtn.disabled = false;
      submitBtn.innerHTML = orig;
    }
  });
}

/* --------------------------------------------------------------------------
   Verification Evidence, Appeals & Admin Review Console
   -------------------------------------------------------------------------- */
function initVerificationControls() {
  const evidenceForm = document.getElementById("citizenEvidenceForm");
  if (evidenceForm) {
    evidenceForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const code = evidenceForm.getAttribute("data-code");
      const btn = document.getElementById("submitEvidenceBtn");
      const orig = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = `<span class="spinner"></span> Submitting...`;
      try {
        const res = await fetch(`/api/complaints/${encodeURIComponent(code)}/evidence`, {
          method: "POST",
          body: new FormData(evidenceForm),
        });
        const data = await res.json();
        if (!res.ok) {
          showToast(data.error || "Could not submit evidence.", "danger");
          btn.disabled = false;
          btn.innerHTML = orig;
          return;
        }
        showToast(data.message || "Evidence uploaded.", "success");
        setTimeout(() => window.location.reload(), 650);
      } catch (err) {
        showToast("Network error while submitting evidence.", "danger");
        btn.disabled = false;
        btn.innerHTML = orig;
      }
    });
  }

  const appealForm = document.getElementById("citizenAppealForm");
  if (appealForm) {
    appealForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const code = appealForm.getAttribute("data-code");
      const reasonEl = document.getElementById("appealReasonInput");
      if (!reasonEl || reasonEl.value.trim().length < 10) {
        showToast("Please explain your appeal reason (at least 10 characters).", "warning");
        return;
      }
      const btn = document.getElementById("submitAppealBtn");
      const orig = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = `<span class="spinner"></span> Submitting...`;
      try {
        const res = await fetch(`/api/complaints/${encodeURIComponent(code)}/appeal`, {
          method: "POST",
          body: new FormData(appealForm),
        });
        const data = await res.json();
        if (!res.ok) {
          showToast(data.error || "Could not submit appeal.", "danger");
          btn.disabled = false;
          btn.innerHTML = orig;
          return;
        }
        showToast(data.message || "Appeal submitted.", "success");
        setTimeout(() => window.location.reload(), 650);
      } catch (err) {
        showToast("Network error while submitting appeal.", "danger");
        btn.disabled = false;
        btn.innerHTML = orig;
      }
    });
  }
}

function initAdminVerificationConsole() {
  document.querySelectorAll(".btn-verify-action").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const code = btn.getAttribute("data-code");
      const action = btn.getAttribute("data-action");
      const card = btn.closest(".verification-review-card");
      const reasonInput = card ? card.querySelector(".ver-reason-input") : null;
      const reason = reasonInput ? reasonInput.value.trim() : "";

      if (action === "reject" && reason.length < 5) {
        showToast("Please enter a mandatory rejection reason (at least 5 characters).", "warning");
        if (reasonInput) reasonInput.focus();
        return;
      }

      const orig = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = `<span class="spinner"></span> Saving...`;
      try {
        const res = await fetch(`/api/admin/complaints/${encodeURIComponent(code)}/verify`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action, reason }),
        });
        const data = await res.json();
        if (!res.ok) {
          showToast(data.error || "Verification update failed.", "danger");
          btn.disabled = false;
          btn.innerHTML = orig;
          return;
        }
        showToast(data.message || "Verification status updated.", "success");
        setTimeout(() => window.location.reload(), 550);
      } catch (err) {
        showToast("Network error updating verification status.", "danger");
        btn.disabled = false;
        btn.innerHTML = orig;
      }
    });
  });
}

document.addEventListener("DOMContentLoaded", () => {
  initLanguageSwitcher();
  initSidebar();
  initAlerts();
  initComplaintForm();
  initAdminConsole();
  initLoginPage();
  initFeedbackForm();
  initVerificationControls();
  initAdminVerificationConsole();
  initCitizenNotifications();
  initVerifyAccountPage();
  initAdminSecurityConsole();
});

/* --------------------------------------------------------------------------
   Citizen In-App Notifications (/dashboard)
   -------------------------------------------------------------------------- */
function initCitizenNotifications() {
  const markAllBtn = document.getElementById("markAllNotifsReadBtn");
  if (markAllBtn) {
    markAllBtn.addEventListener("click", async () => {
      markAllBtn.disabled = true;
      try {
        const res = await fetch("/api/notifications/read", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({}),
        });
        if (res.ok) {
          showToast("All notifications marked as read.", "success");
          setTimeout(() => window.location.reload(), 400);
        } else {
          markAllBtn.disabled = false;
        }
      } catch (err) {
        markAllBtn.disabled = false;
      }
    });
  }

  document.querySelectorAll(".btn-mark-notif-read").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const nid = btn.getAttribute("data-notif-id");
      if (!nid) return;
      btn.disabled = true;
      try {
        const res = await fetch("/api/notifications/read", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ notification_id: Number(nid) }),
        });
        if (res.ok) {
          setTimeout(() => window.location.reload(), 300);
        } else {
          btn.disabled = false;
        }
      } catch (err) {
        btn.disabled = false;
      }
    });
  });
}

/* --------------------------------------------------------------------------
   OTP Verification Resend Handler (/verify-account)
   -------------------------------------------------------------------------- */
function initVerifyAccountPage() {
  document.querySelectorAll(".btn-resend-otp").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const channel = btn.getAttribute("data-channel");
      if (!channel) return;
      const orig = btn.textContent;
      btn.disabled = true;
      btn.textContent = "Sending...";
      try {
        const res = await fetch("/api/auth/resend-otp", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ channel }),
        });
        const data = await res.json();
        if (!res.ok) {
          showToast(data.error || "Could not resend OTP.", "danger");
          btn.disabled = false;
          btn.textContent = orig;
          return;
        }
        showToast(data.message || "New OTP issued.", "success");
        if (data.dev_otp) {
          const el = document.getElementById(channel === "email" ? "devEmailOtpText" : "devMobileOtpText");
          if (el) el.textContent = data.dev_otp;
        }
        btn.disabled = false;
        btn.textContent = orig;
      } catch (err) {
        showToast("Network error while resending OTP.", "danger");
        btn.disabled = false;
        btn.textContent = orig;
      }
    });
  });
}

/* --------------------------------------------------------------------------
   Admin Account Security & Trust Review (/admin)
   -------------------------------------------------------------------------- */
function initAdminSecurityConsole() {
  document.querySelectorAll(".btn-acct-action").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const userId = btn.getAttribute("data-user-id");
      const action = btn.getAttribute("data-action");
      const row = btn.closest("tr");
      const reasonInput = row ? row.querySelector(".acct-reason-input") : null;
      const reason = reasonInput ? reasonInput.value.trim() : "";

      if (action === "suspend" && reason.length < 5) {
        showToast("Please provide a suspension reason (minimum 5 characters).", "warning");
        if (reasonInput) reasonInput.focus();
        return;
      }

      const orig = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = `<span class="spinner"></span>`;
      try {
        const res = await fetch(`/api/admin/users/${encodeURIComponent(userId)}/action`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action, reason }),
        });
        const data = await res.json();
        if (!res.ok) {
          showToast(data.error || "Account update failed.", "danger");
          btn.disabled = false;
          btn.innerHTML = orig;
          return;
        }
        showToast(data.message || "Account updated.", "success");
        setTimeout(() => window.location.reload(), 550);
      } catch (err) {
        showToast("Network error updating account.", "danger");
        btn.disabled = false;
        btn.innerHTML = orig;
      }
    });
  });

  const modal = document.getElementById("userActivityModal");
  const closeBtn = document.getElementById("closeUserActivityModal");
  if (closeBtn && modal) {
    closeBtn.addEventListener("click", () => modal.classList.remove("open"));
    modal.addEventListener("click", (e) => {
      if (e.target === modal) modal.classList.remove("open");
    });
  }

  document.querySelectorAll(".btn-view-acct-activity").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const userId = btn.getAttribute("data-user-id");
      if (!userId || !modal) return;
      try {
        const res = await fetch(`/api/admin/users/${encodeURIComponent(userId)}/activity`);
        const data = await res.json();
        if (!res.ok) {
          showToast(data.error || "Could not load account activity.", "danger");
          return;
        }
        const a = data.account;
        document.getElementById("acctModalTitle").textContent = `${a.full_name} — Security Activity`;
        document.getElementById("acctModalMeta").textContent = `${a.masked_email} • ${a.masked_phone} • Status: ${a.account_status} • Trust: ${a.trust_level} (${a.trust_score})`;
        const body = document.getElementById("acctModalBody");
        body.innerHTML = "";

        const addSection = (title, items, fmtFn) => {
          const card = document.createElement("div");
          card.style.cssText = "background:rgba(10,20,40,0.72);border:1px solid var(--border-subtle);border-radius:10px;padding:10px 12px;";
          const h = document.createElement("div");
          h.style.cssText = "font-size:0.76rem;text-transform:uppercase;color:var(--cyan-400);font-weight:700;margin-bottom:6px;";
          h.textContent = title;
          card.appendChild(h);
          if (!items || !items.length) {
            const empty = document.createElement("div");
            empty.style.cssText = "font-size:0.8rem;color:var(--text-muted);";
            empty.textContent = "None recorded.";
            card.appendChild(empty);
          } else {
            items.forEach((it) => {
              const row = document.createElement("div");
              row.style.cssText = "font-size:0.8rem;color:#cbd5e1;padding:4px 0;border-bottom:1px solid rgba(148,163,184,0.1);";
              row.textContent = fmtFn(it);
              card.appendChild(row);
            });
          }
          body.appendChild(card);
        };

        addSection(
          "Account Security Events",
          data.security_logs,
          (it) => `[${it.created_at}] ${it.event_type} (${it.status}) — ${it.details}`
        );
        addSection(
          "Suspicious Activity Signals",
          data.suspicious_logs,
          (it) => `[${it.created_at}] ${it.reason_code} (${it.severity}) — ${it.details}`
        );
        addSection(
          "Admin Audit Actions",
          data.audit_logs,
          (it) => `[${it.created_at}] ${it.action_type} (${it.previous_state} → ${it.new_state}) by ${it.admin_name}: ${it.reason}`
        );
        modal.classList.add("open");
      } catch (err) {
        showToast("Network error loading account activity.", "danger");
      }
    });
  });
}
