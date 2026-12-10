// Import a library's details from its Google Business Profile (GBP).
//
// Ownership: the owner signs in to Google with the SAME email as their SeatSathi
// account and grants the "manage your business listings" permission. Google then
// returns only the profiles that account owns or manages — that is the proof.
//
// Needs Google's approval of the Business Profile API for the Firebase project
// (see README → "Google Business Profile import"). Until then Google answers with
// quota 0 and the owner sees a clear message; in demo mode everything is simulated.
import { store } from "./store.js";

const ACC = "https://mybusinessaccountmanagement.googleapis.com/v1";
const INFO = "https://mybusinessbusinessinformation.googleapis.com/v1";
const V4 = "https://mybusiness.googleapis.com/v4";
const READ = "name,title,storefrontAddress,phoneNumbers,regularHours,latlng,profile,categories,websiteUri,metadata,openInfo";

export class GbpError extends Error {
  constructor(code, message) { super(message); this.code = code; }
}

const MESSAGES = {
  "not-approved": "Google hasn't switched on Business Profile access for SeatSathi yet. Fill the form by hand for now — you can link your profile later from Library settings.",
  "email-mismatch": "Use the Google account with the same email as your SeatSathi login. Profiles managed from a different email can't be linked.",
  "no-locations": "This Google account doesn't own or manage any Business Profile. Check you picked the right account, or fill the form by hand.",
  "popup": "The Google window was closed before finishing.",
  "auth": "Google sign-in expired. Try again.",
};
export const gbpMessage = (e) => MESSAGES[e?.code] || e?.message || "Couldn't reach Google. Try again.";

async function call(token, url) {
  const r = await fetch(url, { headers: { Authorization: `Bearer ${token}` } });
  if (r.ok) return r.json();
  let msg = r.statusText;
  try { msg = (await r.json()).error?.message || msg; } catch {}
  if (r.status === 429 || /quota|has not been used|is disabled|SERVICE_DISABLED|not available to this consumer/i.test(msg)) throw new GbpError("not-approved", msg);
  if (r.status === 401) throw new GbpError("auth", msg);
  throw new GbpError(r.status === 403 ? "forbidden" : "http", msg);
}

// Step 1 — sign in to Google with business permission (same email enforced in store.js)
export async function connect() {
  try { return await store.googleBusinessToken(); }
  catch (e) {
    if (/popup-closed|cancelled-popup|popup-blocked/.test(e.code || "")) throw new GbpError("popup", e.message);
    throw e;
  }
}

// Step 2 — every location this Google account owns or manages
export async function listLocations(session) {
  if (session.demo) return DEMO_LOCATIONS;
  const accounts = (await call(session.token, `${ACC}/accounts?pageSize=20`)).accounts || [];
  const out = [];
  for (const a of accounts) {
    let pageToken = "";
    do {
      const j = await call(session.token, `${INFO}/${a.name}/locations?pageSize=100&readMask=${READ}${pageToken ? `&pageToken=${pageToken}` : ""}`);
      (j.locations || []).forEach((l) => out.push({ ...l, account: a.name }));
      pageToken = j.nextPageToken || "";
    } while (pageToken);
  }
  if (!out.length) throw new GbpError("no-locations", "");
  return out;
}

// Step 3 — turn one location into SeatSathi library fields (+ photos, facilities, rating)
export async function importLocation(session, loc) {
  const base = fromLocation(loc);
  let photos = [], attrs = [], rating = null;
  if (session.demo) {
    photos = loc._demoPhotos || []; attrs = loc._demoAttrs || []; rating = loc._demoRating || null;
  } else {
    const path = `${loc.account}/${loc.name}`; // accounts/x/locations/y
    const [m, a, rv] = await Promise.allSettled([
      call(session.token, `${V4}/${path}/media?pageSize=50`),
      call(session.token, `${INFO}/${loc.name}/attributes`),
      call(session.token, `${V4}/${path}/reviews?pageSize=1`),
    ]);
    if (m.status === "fulfilled") {
      photos = (m.value.mediaItems || []).filter((x) => x.mediaFormat !== "VIDEO" && x.googleUrl)
        .sort((x, y) => (x.locationAssociation?.category === "COVER" ? -1 : 0) - (y.locationAssociation?.category === "COVER" ? -1 : 0))
        .slice(0, 12).map((x) => ({ url: x.googleUrl, thumb: x.thumbnailUrl || x.googleUrl, category: x.locationAssociation?.category || "" }));
    }
    if (a.status === "fulfilled") attrs = (a.value.attributes || []).filter((x) => (x.values || []).includes(true)).map((x) => x.name);
    if (rv.status === "fulfilled" && rv.value.totalReviewCount) rating = { value: rv.value.averageRating, count: rv.value.totalReviewCount };
  }
  const facilities = [...new Set([...facilitiesFromAttrs(attrs), ...facilitiesFromText(`${base.about} ${base.hours}`)])];
  return {
    ...base, facilities, photos,
    gbp: {
      location: loc.name, account: loc.account, title: loc.title || "", placeId: loc.metadata?.placeId || "",
      mapsUri: loc.metadata?.mapsUri || "", category: loc.categories?.primaryCategory?.displayName || "",
      verified: loc.metadata?.hasVoiceOfMerchant !== false, verifiedEmail: session.email,
      googleRating: rating?.value ?? null, googleReviews: rating?.count ?? 0, syncedAt: Date.now(),
    },
  };
}

export function fromLocation(loc) {
  const a = loc.storefrontAddress || {};
  const lines = (a.addressLines || []).filter(Boolean);
  const city = a.locality || a.administrativeArea || "";
  const area = a.sublocality || (lines.length > 1 ? lines[lines.length - 1] : "") || "";
  const address = [...new Set([...lines, a.sublocality, city].filter(Boolean))].join(", ") + (a.postalCode ? ` ${a.postalCode}` : "");
  const phone = String(loc.phoneNumbers?.primaryPhone || "").replace(/\D/g, "").slice(-10);
  return {
    name: loc.title || "", phone, address, area, city,
    lat: loc.latlng?.latitude ?? null, lng: loc.latlng?.longitude ?? null,
    hours: hoursText(loc.regularHours), about: (loc.profile?.description || "").slice(0, 400),
    website: loc.websiteUri || "",
  };
}

// ── Opening hours → one readable line ──
const DAYS = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"];
const SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const mins = (t) => (t?.hours || 0) * 60 + (t?.minutes || 0);
function clock(m) {
  if (m >= 1440) m = 0;
  const h = Math.floor(m / 60), mm = m % 60, ap = h < 12 ? "AM" : "PM", h12 = h % 12 || 12;
  return `${h12}${mm ? ":" + String(mm).padStart(2, "0") : ""} ${ap}`;
}
export function hoursText(rh) {
  const periods = rh?.periods || [];
  if (!periods.length) return "";
  const byDay = Object.fromEntries(DAYS.map((d) => [d, []]));
  for (const p of periods) {
    const o = mins(p.openTime), c = p.closeTime ? mins(p.closeTime) : 1440;
    const allDay = o === 0 && (c === 1440 || (c === 0 && p.closeDay && p.closeDay !== p.openDay));
    if (byDay[p.openDay]) byDay[p.openDay].push(allDay ? "24 hours" : `${clock(o)} – ${clock(c)}`);
  }
  const text = DAYS.map((d) => byDay[d].join(", ") || "Closed");
  if (text.every((t) => t === "24 hours")) return "Open 24×7";
  if (text.every((t) => t === text[0])) return text[0];
  const groups = [];
  text.forEach((t, i) => { const g = groups[groups.length - 1]; if (g && g.t === t) g.to = i; else groups.push({ t, from: i, to: i }); });
  return groups.map((g) => `${SHORT[g.from]}${g.to > g.from ? "–" + SHORT[g.to] : ""} ${g.t === "Closed" ? "closed" : g.t}`).join(", ");
}

// ── Facilities: from Google attributes and from the owner's own description ──
function facilitiesFromAttrs(names) {
  const map = [[/wi_?fi/, "Wi-Fi"], [/restroom|toilet/, "Washroom"], [/parking/, "Parking"], [/air_condition/, "AC"]];
  const out = [];
  for (const n of names) for (const [re, f] of map) if (re.test(n)) out.push(f);
  return out;
}
function facilitiesFromText(t) {
  const map = [[/\bA\.?C\.?\b|air[- ]?condition/i, "AC"], [/wi-?fi|internet/i, "Wi-Fi"], [/locker/i, "Personal locker"], [/cctv|camera/i, "CCTV"],
    [/\bRO\b|purified water|drinking water/i, "Drinking water (RO)"], [/girls|ladies|women/i, "Separate girls' section"],
    [/24\s*[x×*\/]\s*7|24 hours|open 24/i, "Open 24×7"], [/power backup|inverter|generator/i, "Power backup"], [/parking/i, "Parking"],
    [/charging/i, "Charging point"], [/newspaper|magazine/i, "Newspapers & magazines"], [/silent|pin[- ]drop/i, "Silent zone"],
    [/discussion room/i, "Discussion room"], [/tea|coffee/i, "Tea/coffee"], [/socket|plug point/i, "Power socket at desk"]];
  return map.filter(([re]) => re.test(t)).map(([, f]) => f);
}

// ── Demo mode: a realistic pretend profile so the whole flow can be tried ──
const svgPhoto = (bg, desk, lamp) => "data:image/svg+xml;utf8," + encodeURIComponent(
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 260"><rect width="400" height="260" fill="${bg}"/><rect y="190" width="400" height="70" fill="#00000014"/>` +
  [0, 1, 2].map((r) => [0, 1, 2, 3].map((c) => `<g transform="translate(${30 + c * 90 + r * 6},${70 + r * 52})"><rect width="72" height="10" rx="2" fill="${desk}"/><rect x="6" y="10" width="4" height="26" fill="${desk}"/><rect x="62" y="10" width="4" height="26" fill="${desk}"/><circle cx="58" cy="-6" r="5" fill="${lamp}"/><rect x="56" y="-6" width="2" height="6" fill="${desk}"/></g>`).join("")).join("") +
  `</svg>`);
const DEMO_LOCATIONS = [
  {
    name: "locations/demo-1", account: "accounts/demo", title: "Shiksha Self Study Library",
    storefrontAddress: { addressLines: ["2nd floor, Gaurav Tower", "Sector 7"], sublocality: "Mansarovar", locality: "Jaipur", postalCode: "302020" },
    phoneNumbers: { primaryPhone: "+91 98290 11122" }, latlng: { latitude: 26.8586, longitude: 75.7605 },
    regularHours: { periods: DAYS.map((d) => ({ openDay: d, openTime: { hours: 6 }, closeDay: d, closeTime: { hours: 22, minutes: 30 } })) },
    profile: { description: "Fully air-conditioned self study library with 60 individual desks, personal lockers, RO drinking water, power backup and a separate girls' section. Wi-Fi and charging point at every desk. CCTV secured." },
    categories: { primaryCategory: { displayName: "Library" } },
    metadata: { placeId: "demo-place-1", mapsUri: "https://maps.google.com/", hasVoiceOfMerchant: true },
    _demoPhotos: [svgPhoto("#dfe7e1", "#7b8a80", "#e2b357"), svgPhoto("#e8e3d8", "#8a7d68", "#f0c46a"), svgPhoto("#dde3ea", "#6f7d8c", "#e2b357")]
      .map((u, i) => ({ url: u, thumb: u, category: i === 0 ? "COVER" : "INTERIOR" })),
    _demoAttrs: ["attributes/has_wi_fi", "attributes/has_restroom"], _demoRating: { value: 4.7, count: 86 },
  },
  {
    name: "locations/demo-2", account: "accounts/demo", title: "Shiksha Library – Branch 2",
    storefrontAddress: { addressLines: ["Plot 44, Tonk Road"], sublocality: "Durgapura", locality: "Jaipur", postalCode: "302018" },
    phoneNumbers: { primaryPhone: "+91 98290 11133" }, latlng: { latitude: 26.8456, longitude: 75.7938 },
    regularHours: { periods: DAYS.map((d) => ({ openDay: d, openTime: {}, closeDay: d, closeTime: { hours: 24 } })) },
    profile: { description: "24x7 reading room near Durgapura with Wi-Fi and parking." },
    categories: { primaryCategory: { displayName: "Study center" } },
    metadata: { placeId: "demo-place-2", mapsUri: "https://maps.google.com/", hasVoiceOfMerchant: true },
    _demoPhotos: [svgPhoto("#e4e8de", "#6d7a63", "#e2b357")].map((u) => ({ url: u, thumb: u, category: "COVER" })),
  },
];
