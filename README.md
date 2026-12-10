# SeatSathi

**Live site:** https://nik035.github.io/seatsathi/

A platform for self-study libraries — the reading halls that rent desks to students preparing for exams.

- **Students** find libraries near them, see which desks are free on a live seat map, book the exact seat, pay the owner directly by UPI or bank transfer, get fee-due reminders and a digital membership card, and can subscribe to a last-24-hours current affairs feed (my area / city / country / world / exam topics).
- **Owners** list their library (location pin, facilities, plans and fees, seat layout, UPI and bank details), import their existing students, see the whole hall at a glance (paid / due soon / due / overdue / free), confirm payments, send one-tap WhatsApp or SMS reminders, free seats of non-payers (manually or automatically), post notices, manage a waitlist and download monthly reports.
- **Admin** (you) sees sign-ups, libraries, seats, occupancy, online bookings, fees processed, daily visitors and a per-city breakdown, and can suspend a library.

It runs entirely on free tiers: **GitHub Pages** for hosting, **Firebase** (Firestore + Authentication) for data and Google sign-in, and a scheduled **GitHub Action** that pulls Google News every 3 hours.

---

## Demo mode vs live mode

Until you add Firebase keys, the site runs in **demo mode**: everything works, with sample libraries and one-click demo accounts (student, owner, admin), but data is stored only in each visitor's own browser. Once you finish the steps below, it becomes a real shared database with real logins.

## Connect Firebase

About 10 minutes, all free (Spark plan — no card needed).

1. **Create a project** — go to https://console.firebase.google.com → *Add project* → name it `seatsathi` → you can switch Google Analytics off → *Create*.
2. **Add a web app** — on the project home, click the `</>` (Web) icon → nickname `seatsathi-web` → *Register app*. Firebase shows a `firebaseConfig = { ... }` block. Keep that tab open.
3. **Turn on sign-in** — left menu *Build → Authentication → Get started*:
   - *Sign-in method* tab → enable **Google** (pick your support email) and **Email/Password**.
   - *Settings* tab → *Authorized domains* → *Add domain* → `nik035.github.io`.
4. **Create the database** — *Build → Firestore Database → Create database* → choose location **asia-south1 (Mumbai)** → start in **production mode**.
5. **Add the security rules** — in Firestore, open the *Rules* tab, replace everything with the contents of [`firestore.rules`](firestore.rules), change `YOUR_ADMIN_EMAIL@gmail.com` to your Google email, and click *Publish*.
6. **Paste the keys into the site** — edit [`js/config.js`](js/config.js) on GitHub (pencil icon):
   - copy the values from step 2 into `FIREBASE_CONFIG`,
   - put your email in `ADMIN_EMAILS`, e.g. `ADMIN_EMAILS = ["you@gmail.com"]`,
   - *Commit changes*. The site redeploys in about a minute.

   The Firebase web config is meant to be public — access is controlled by the security rules, not by hiding the key.
7. **Sign in** at the live site with that Google account → you'll land on the **Admin** dashboard.

> If Firebase asks you to create an index when a page loads, click the link in the browser console — it creates it in one click. (The app is written to avoid needing any.)

## How the pieces fit

| Piece | Where | Notes |
|---|---|---|
| Website | `index.html`, `css/`, `js/` | Plain HTML/CSS/JS modules, no build step |
| Data & login | Firebase Firestore + Auth | `js/store.js` talks to Firebase, or to the browser in demo mode |
| Security | `firestore.rules` | Students can only see their own bookings; owners only their library's members and payments; seat occupancy is public with no personal data |
| Current affairs | `scripts/fetch_news.py` | Google News RSS, last 24 h, for 30 cities, 14 countries, India, World and 7 exam topics. Edit the lists in `js/config.js` |
| Deploy | `.github/workflows/deploy.yml` | Publishes to GitHub Pages on every push and every 3 hours (news + SEO pages); retries once if GitHub's Pages service hiccups |
| Maps | OpenStreetMap + Leaflet | Free, no API key |

"My area" news and custom searches query Google News live through a public relay; if that relay is busy, the page falls back to the student's city feed.

### Data model (Firestore)

- `users/{uid}` — role (`student` / `owner`), name, phone, city, area, location, exam, news subscription
- `libraries/{id}` — owner, address, pin, hours, plans, facilities, seats and layout, UPI and bank, fee rules, notices
- `libraries/{id}/seats/{seatNo}` — `held` (booked, awaiting payment) or `taken`
- `libraries/{id}/waitlist/{uid}`
- `memberships/{id}` — student ↔ seat, plan, fee, joined on, next due date, status
- `payments/{id}` — amount, method, UTR, `claimed` → `confirmed` / `rejected`
- `reviews/{id}`, `visits/{id}` (one anonymous record per browser per day)

### How fees work

- When a booking's payment is confirmed, the next due date is set from the library's rule: **on the joining date each month**, or **a fixed day for everyone** (e.g. the 5th).
- Status: *Paid* → *Due soon* (3 days before) → *Due* (within the grace period) → *Overdue*.
- If the owner sets "free overdue seats automatically after N days", those seats are released the next time the owner opens the dashboard.

## Google Business Profile import

Owners can fill their whole listing from Google instead of typing it: **Library settings → Import from Google** (also on the *Add your library* form).

**How ownership is checked.** The owner signs in to Google with the **same email as their SeatSathi login** and allows "manage your business listings". Google then returns only the Business Profiles that account owns or manages, so nobody can import someone else's library. A different Google email is refused. A profile already linked to another SeatSathi account can't be linked again, and the database rules only accept a link carrying the owner's own verified login email.

**What comes across:** name, address, area, city, map pin, phone, opening hours, description, photos (cover first), category, Google Maps link and, where Google allows it, the Google rating. Facilities such as AC, Wi-Fi, lockers, RO water, CCTV and 24×7 are ticked from the profile's attributes and description. The owner still adds seats, plans and fees, and their UPI ID, because Google doesn't hold those. Students then see the photos, a **Verified on Google** badge and the Google rating, and the public library page uses the cover photo as its link preview. Google photo links change over time, so owners should tap **Sync from Google** every few weeks; broken photos hide themselves.

**Turning it on.** Google keeps the Business Profile API closed until it approves your project. Until then calls fail with quota 0, so the button is shown only to admins (`GBP_IMPORT = "admins"`). Demo mode always shows it with a pretend profile.

1. **Qualify.** You must manage a Business Profile that has been verified and active for 60+ days and lists a website. It can be a client's profile: ask a partner library (for example one already on SeatSathi) to add your Google account as a **Manager** (Business Profile → ⋮ → Business Profile settings → People and access). They can list their SeatSathi page as the website.
2. **Find your project number.** In the [Google Cloud console](https://console.cloud.google.com/), open the project `seatsathi-c337a` (the same one as Firebase) and copy the **Project number** from the dashboard.
3. **Apply.** Use the [GBP API contact form](https://support.google.com/business/contact/api_default) and choose **Application for Basic API Access**. Apply with the email that is owner/manager on that profile and explain the use: "library owners import their own listing into SeatSathi, read-only". Google reviews within about 14 days. To check the status, look at the Business Profile API quotas in the Cloud console: 0 means pending, 300 per minute means approved.
4. **After approval, enable** in the same project: *My Business Account Management API*, *My Business Business Information API* and *Google My Business API* (needed for photos and rating).
5. **Allow the permission.** In the Cloud console go to *Google Auth Platform → Data access → Add or remove scopes* and add `https://www.googleapis.com/auth/business.manage`. While the app is in **Testing**, add each owner's email under *Audience → Test users* (up to 100). To open it to everyone, publish the app and complete Google's verification. That needs this site's privacy page (`/privacy/`, set `CONTACT_EMAIL` in `js/config.js`) and a domain you own, so plan a custom domain before going wide.
6. **Re-publish `firestore.rules`** (it now checks the Google link), then set `GBP_IMPORT = "all"` in `js/config.js`.

**Honest limits.** The check runs in the owner's browser. A technically skilled owner could still write a fake badge onto their own listing; it carries only their own email, so it's traceable. Full server-side verification needs a Firebase Cloud Function (Blaze pay-as-you-go plan). Google ratings may need a separate allowlist from Google even after approval; the import works without them.

## Search engines (SEO)

The app screens live behind `#/` links, which Google treats as one page. So every deploy (on each push and every 3 hours) also runs `scripts/build_seo.py`, which reads the **public** listing data from Firestore and writes real pages:

| Page | Example URL | Targets |
|---|---|---|
| Library near me | `/library-near-me/` | "library near me for self study", "study library near me", "reading room near me", "ac library near me" |
| City | `/libraries/jaipur/` | "library in Jaipur", "self study library in Jaipur" |
| Area | `/libraries/delhi/laxmi-nagar/` | "library in Laxmi Nagar" |
| Each library | `/library/<name-area-city>/` | the library's own name + "library in <area>" (schema.org `Library` with address, geo, fees, rating) |
| Owners | `/for-library-owners/` | "library management software for self study library" |
| Current affairs | `/current-affairs/lucknow/`, `/current-affairs/rajasthan/` | "Lucknow news today", "Rajasthan current affairs" |

Also generated: `sitemap.xml`, `robots.txt`, `404.html`, breadcrumbs and FAQ structured data, a share image (`og.png`), and crawlable content inside the home page.

- City pages exist for every city in `NEWS_CITIES` plus any city where a library is listed. Area pages are created for every area that has a listing, plus the student hubs in `SEO_HUBS`; a hub page stays **noindex** until its first library is listed, so Google never shows an empty page.
- Numbers on the pages (libraries, free seats, fees from, 24×7, AC) come from live listings and refresh every 3 hours.
- The app sets page titles per screen and remembers the visitor's city, so the home and search screens say "study in Jaipur" for someone in Jaipur.
- If you move to your own domain, change `SITE_URL` in `js/config.js`.

### Get indexed by Google

1. Open [Google Search Console](https://search.google.com/search-console) → *Add property* → **URL prefix** → `https://nik035.github.io/seatsathi/`.
2. Choose **HTML tag**, copy only the `content="…"` value into `GOOGLE_SITE_VERIFICATION` in `js/config.js`, commit, wait for the deploy, then click *Verify*. (Or download Google's `google….html` file and add it to the repo root — the deploy publishes it.)
3. In Search Console → *Sitemaps*, submit `sitemap.xml`.

Notes: `robots.txt` only takes effect at a domain's root, so on `nik035.github.io/seatsathi` submit the sitemap through Search Console as above. For "library near me" searches, Google mostly shows the map pack, which is driven by each library's **Google Business Profile** — ask owners to add their SeatSathi page link to their profile.

## Honest limits and what to add next

- **Reminders open WhatsApp/SMS with the message ready; the owner taps send.** Fully automatic SMS/WhatsApp needs a paid provider (MSG91, Gupshup, Twilio — roughly ₹0.15–0.25 per SMS) plus a small server such as a Firebase Cloud Function (needs the Blaze pay-as-you-go plan).
- **Payments go straight to the owner, so the owner confirms them by checking their UPI app.** Automatic confirmation would need a gateway like Razorpay or Cashfree with split settlements to each owner.
- **Phone-number OTP login** needs Firebase's Blaze plan; Google and email login are free.
- **Shift sharing** (one desk used by a morning and an evening student) is handled as separate plans today; a per-shift seat map is a natural next step.
- Other ideas: attendance via QR scan at the door, locker add-ons, referral discounts, owner payouts/GST invoices, Hindi language toggle, push notifications (installable app).
