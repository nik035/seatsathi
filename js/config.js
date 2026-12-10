// ─────────────────────────────────────────────────────────────
// SeatSathi configuration
// 1. Paste your Firebase web-app config below (see README → "Connect Firebase").
//    While apiKey is empty the site runs in DEMO MODE: everything works,
//    but data is saved only in the visitor's own browser.
// 2. Put your Google email in ADMIN_EMAILS to unlock the admin dashboard.
//    (Use the same email in firestore.rules.)
// ─────────────────────────────────────────────────────────────

export const firebaseConfig = {
  apiKey: "AIzaSyAt-fxW7CHPP1s_L5gvn3fOgpk7Ylvj4cI",
  authDomain: "seatsathi-c337a.firebaseapp.com",
  projectId: "seatsathi-c337a",
  storageBucket: "seatsathi-c337a.firebasestorage.app",
  messagingSenderId: "989185095374",
  appId: "1:989185095374:web:a2fc905e6ada16c4a1029f",
  measurementId: "G-V463QH5PTP"
};

export const ADMIN_EMAILS = [
  "nikhileshbad07@gmail.com"
];

export const APP_NAME = "SeatSathi";

// Days before the due date when a member is shown as "due soon"
export const DUE_SOON_DAYS = 3;

// Cities with pre-built news feeds (the GitHub Action refreshes these every 3 hours)
export const NEWS_CITIES = [
  "Jaipur", "Lucknow", "Delhi", "Mumbai", "Kota", "Patna", "Prayagraj", "Indore",
  "Bhopal", "Varanasi", "Kanpur", "Bengaluru", "Hyderabad", "Chennai", "Kolkata",
  "Pune", "Ahmedabad", "Chandigarh", "Dehradun", "Jodhpur", "Udaipur", "Ajmer",
  "Bikaner", "Gorakhpur", "Agra", "Noida", "Gurugram", "Ranchi", "Bhubaneswar", "Guwahati"
];
export const NEWS_COUNTRIES = [
  "India", "United States", "China", "United Kingdom", "Russia", "Pakistan",
  "Bangladesh", "Nepal", "Japan", "Australia", "Canada", "Israel", "Ukraine", "Sri Lanka"
];
export const NEWS_TOPICS = ["Economy", "Science", "Sports", "Government schemes", "Defence", "Environment", "Exams and jobs"];
export const NEWS_STATES = [
  "Rajasthan", "Uttar Pradesh", "Bihar", "Madhya Pradesh", "Delhi NCR", "Maharashtra",
  "Haryana", "Uttarakhand", "Jharkhand", "Gujarat", "Punjab", "Odisha"
];

// ─────────────────────────────────────────────────────────────
// Search engines (SEO)
// SITE_URL: the public address of the site, no trailing slash. Change it if you
// move to your own domain — every SEO page, the sitemap and share links follow it.
// GOOGLE_SITE_VERIFICATION: the content="…" value of the meta tag Google Search
// Console gives you (HTML tag method). Leave empty until you have one.
// SEO_HUBS: well-known student areas that get their own page per city
// ("library in Laxmi Nagar"). A hub page is kept out of Google (noindex) until at
// least one library there is listed, so it never shows an empty page in search.
// ─────────────────────────────────────────────────────────────
export const SITE_URL = "https://nik035.github.io/seatsathi";
export const GOOGLE_SITE_VERIFICATION = "";
export const SEO_HUBS = {
  "Delhi": ["Mukherjee Nagar", "Laxmi Nagar", "Old Rajinder Nagar", "Karol Bagh"],
  "Kota": ["Talwandi", "Rajeev Gandhi Nagar", "Landmark City"],
  "Jaipur": ["Gopalpura", "Malviya Nagar", "Mansarovar", "Vaishali Nagar"],
  "Lucknow": ["Aliganj", "Kapoorthala", "Gomti Nagar"],
  "Patna": ["Musallahpur", "Boring Road"],
  "Prayagraj": ["Katra", "Civil Lines"],
  "Indore": ["Bhawarkua", "Vijay Nagar"]
};

// ─────────────────────────────────────────────────────────────
// Google Business Profile import (owners fill their library from Google)
// "admins" — only ADMIN_EMAILS see the button (use this to test with your own profile)
// "all"    — every library owner sees it (switch to this once Google approves API access)
// "off"    — hidden
// Demo mode always shows it, with a pretend profile. See README → "Google Business Profile import".
// ─────────────────────────────────────────────────────────────
export const GBP_IMPORT = "admins";
// Public contact email shown on the privacy page (Google asks for one before approving Business Profile access)
export const CONTACT_EMAIL = "";
