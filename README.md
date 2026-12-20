# BNG Foods – Order Website

स्वाद की पहचान · The Real Taste of Bharat

Online ordering site for BNG Foods spices. Customers choose products and pack sizes, and the order is sent to BNG Foods on WhatsApp. Bulk / wholesale enquiries are sent the same way.

## Files

| File | What it is |
|---|---|
| `index.html` | The website (design and ordering logic). Usually no need to edit. |
| `store.json` | **All products, prices, pack sizes, contact details and order settings.** Edit this file to update the site. |
| `images/` | Logo, product pack photos, header background, gallery photos/videos. |
| `images/certificates/` | Photos or PDFs of your FSSAI, GST, Udyam and Gumasta certificates (page 1 only, personal details hidden). |

## Pages

The site has four pages, linked in the menu under the header (and in the footer):

| Page | Link | What it shows |
|---|---|---|
| Shop | `yoursite/` | Products, cart, bulk enquiry (as before) |
| Behind the Masala | `yoursite/#gallery` | Photos, videos and reels of your machines, grinding and packing |
| Certificates | `yoursite/#certificates` | FSSAI, GST, Udyam and Gumasta certificates with Verify links |
| Careers | `yoursite/#careers` | Job openings and an application form |

You can share these links directly, e.g. on WhatsApp or Instagram.
All forms (checkout, bulk enquiry, job application) ask for **Pincode** and **City**. Typing the pincode fills in the city automatically.

## Manage products from a Google Sheet (recommended)

Instead of editing `store.json`, you can manage everything from **BNG-Foods-Website-Sheet** (Google Sheets):
prices, pack sizes, new products, hiding products, WhatsApp number, phone, email and badges.

1. Upload `BNG-Foods-Website-Sheet.xlsx` to Google Drive → open it → **File → Save as Google Sheets**.
2. **File → Share → Publish to web** → choose the **Products** tab and **Comma-separated values (.csv)** → **Publish** → copy the link.
3. Do the same for the **Settings**, **Gallery** and **Careers** tabs.
4. Paste the links into `store.json`:
   `"sheetProductsCsv"`, `"sheetSettingsCsv"`, `"sheetGalleryCsv"`, `"sheetCareersCsv"` and upload `store.json` to GitHub.

From then on, edit the Google Sheet. The website picks up changes within about 5 minutes (Google refreshes published sheets every few minutes).
New product photos: upload them to the `images` folder on GitHub and type the file name in the sheet's Image column.
If the sheet can't be reached, the site uses the products in `store.json` as a backup.

## Common changes (edit `store.json`)

**Change a price** – find the product and change the number after the pack size:

```json
["500 g", 180, "images/turmeric-500.jpg"]
```

**Add a pack size** – add another line inside `packs`:

```json
["1 kg", 340, "images/turmeric-1kg.jpg"]
```

The photo is optional. Without it, a coloured block is shown.

**Add a new product** – copy an existing product block and change the values:

```json
{"id": "garam-masala", "cat": "Spice Powders",
 "keywords": ["garam masala", "masala", "गरम मसाला"],
 "name": "Garam Masala", "hindi": "गरम मसाला",
 "desc": "Our signature blend of whole spices.", "color": "#5c3a21",
 "packs": [["100 g", 60, "images/garam-100.jpg"], ["200 g", 110, "images/garam-200.jpg"]]}
```

- `id` must be unique, lowercase, with no spaces.
- `cat` is the category. A new category name automatically creates a new tab.
- `keywords` are extra search words (Hindi, English, Hinglish).
- Put new photos in the `images` folder.

**Contact, order settings and badges** – edit the `shop` section at the top:

- `whatsapp` – country code + number, no spaces or + (e.g. `917805003225`)
- `phoneDisplay`, `email`
- `minOrder` (in ₹, 0 = no minimum)
- `whatsappApiKey`, `orderEmailKey` – automatic order sending (see below)
- `instagram`, `youtube`, `facebook` – page links for the Behind the Masala page
- `badges` – the quality points shown under the header

After editing, check the file is valid JSON (every item separated by a comma, no comma after the last item). You can paste it into https://jsonlint.com to check.

## Behind the Masala (photos, videos, reels)

Add one entry per photo or video, in the sheet's **Gallery** tab or in `store.json` → `gallery`:

```json
{"src": "https://www.instagram.com/reel/XXXXXXX/", "title": "Grinding in our unit", "hindi": "हमारी यूनिट में पिसाई"}
```

`src` can be:
- a YouTube link, a YouTube **Shorts** link, an **Instagram reel / post** link or a **Facebook** video/reel link (the post must be public)
- a photo file name from the `images` folder (`machine-1.jpg`)
- a short video file (`.mp4`). Keep files under ~20 MB; for longer videos use YouTube.

Optional: `"cover": "machine-cover.jpg"` (photo shown before an Instagram/Facebook video plays), `"wide": true` (wide photo), `"show": false` (hide).
Photos / Videos / Reels filter buttons appear automatically.
Add your Instagram / YouTube / Facebook page links in the Settings tab (or `shop.instagram`, `shop.youtube`, `shop.facebook`) to show Follow buttons.

## Certificates

1. Take a clear photo or scan of each certificate (JPG). Before uploading, cover anything you don't want public, such as an Aadhaar or PAN number or home address.
2. Upload to `images/certificates/` with these names: `fssai.jpg`, `gst.jpg`, `udyam.jpg`, `gumasta.jpg`. (A PDF also works: change `file` in `store.json` to e.g. `images/certificates/gst.pdf`.)
3. Enter the numbers in the sheet's **Settings** tab (FSSAI Registration No., GSTIN, Udyam Registration No., Gumasta / Shop Act No.) or in `store.json` → `certificates` → `number`.

Until a photo is uploaded the card says "Certificate copy coming soon". The FSSAI number is shown on the shop page and all numbers in the footer.

## Careers

Add a row in the sheet's **Careers** tab (or `store.json` → `careers`) and set **Show on Website** to Yes. Set it to No when the job is filled.
Two example jobs (Machine Operator, Packing Staff) are already there, hidden.
Applications arrive the same way as orders (WhatsApp / email). Applicants are asked to send their resume on WhatsApp afterwards.

## Automatic order sending (no customer action needed)

When a customer taps **Place order**, the site can send the order to you automatically and show
"आपका ऑर्डर मिल गया है! BNG Foods टीम आपको कॉल करेगी". Set up one or both (free):

**WhatsApp to your own number – CallMeBot**
1. Go to https://www.callmebot.com/blog/free-api-whatsapp-messages/
2. Follow the steps: save their number in your phone and send them the activation message from your business WhatsApp.
3. You receive an **API key** on WhatsApp.
4. Put it in `store.json` → `"whatsappApiKey": "YOUR-KEY"`

**Email to your inbox – Web3Forms**
1. Go to https://web3forms.com and enter `Contact.bngfoods@gmail.com`.
2. You receive an **Access Key** by email.
3. Put it in `store.json` → `"orderEmailKey": "YOUR-KEY"`

If neither key is set (or sending fails), customers get a one-tap **Send on WhatsApp** button instead.

## Testing locally

Do not double-click `index.html` – products will not load from a file on disk. Upload the site, or run a local server in this folder:

```
python3 -m http.server 8000
```

then open http://localhost:8000

## Hosting

Works on any static host: GitHub Pages, Netlify, Cloudflare Pages, or any web hosting.

---

## Version 2 – what's new (mobile-first redesign)

| Feature | Where to change it |
|---|---|
| **Hero section** with your packs, big Hindi tagline and quick stats (products, licences, bulk pack size, vegetarian) | Stats are worked out automatically. To set your own, add `"stats"` inside `"shop"` in `store.json`, e.g. `"stats": [{"value": 10, "suffix": "+", "label": "Years", "hindi": "साल"}]` |
| **Moving badge strip** | Uses the same badges as before (`shop.badges` / Google Sheet) |
| **Bottom menu on phones** with WhatsApp in the middle | Automatic |
| **Cart bar** at the bottom of the screen + cart icon with a count in the header | Automatic |
| **English / हिंदी switch** (EN/हिं button in the header) | Automatic; remembers the customer's choice |
| **"Order again"** – a returning customer can repeat their last order in one tap | Automatic (remembered on their phone) |
| **Recipes** | `"recipes"` list at the end of `store.json`. `"product"` is the product id it links to. Delete the list to hide the section |
| **Customer reviews** | Hidden until you add them to `"reviews"` in `store.json`. Use only real reviews, with the customer's permission:<br>`"reviews": [{"name": "Ramesh Kirana Store", "place": "Patna", "stars": 5, "text": "Good colour and taste, customers ask for it again.", "source": "WhatsApp"}]` |
| **Install as an app** ("Install app" button in the footer on Android / Chrome) | `manifest.webmanifest`, `sw.js`, icons in `images/` |
| **Link preview** on WhatsApp / Instagram / Facebook | `images/og-image.jpg`. The page assumes the address **https://bngfoods.in** – if your domain is different, change the `og:url`, `og:image` and JSON-LD links near the top of `index.html` |

Images were re-compressed with the **same file names**, so the Google Sheet's Image column keeps working.
After you change files on GitHub, phones that installed the app pick up the new version on their next visit.

---

## Google (SEO) pages – built automatically

Besides the shop page, the website has separate pages that Google can list in search results:

| Page | Address | What it's for |
|---|---|---|
| All products | `bngfoods.in/products/` | Every live product, by category |
| Category | `bngfoods.in/products/spice-powders/` etc. | Searches like "spice powders manufacturer Ujjain" |
| Product | `bngfoods.in/products/turmeric-powder/` etc. | One page per live product: Hindi name, pack sizes, prices, WhatsApp order |
| Bulk | `bngfoods.in/bulk-spices/` | Searches like "bulk spices supplier MP": bulk price list, FAQs |
| `sitemap.xml`, `robots.txt` | | Tell Google which pages exist |

**You don't edit these pages.** They are built from your Google Sheet by `tools/build_pages.py`,
which GitHub runs automatically every 6 hours (`.github/workflows/build-pages.yml`).
When you switch a product on (Show = Yes + price), its page appears at the next run; switch it off and the page is removed.
To update straight away: GitHub → **Actions** → **Build product pages** → **Run workflow**.

Business address and website address used on these pages: `store.json` → `shop.address` and `shop.siteUrl`.
Add your Google Maps link in `shop.address.mapsUrl` once your Google Business Profile is set up.

---

## Brochure (उत्पाद सूची / Product Catalogue) – `bngfoods.in/brochure/`

Hindi + English catalogue for the sales team and the website. **No prices are shown.**
It reads the same Google Sheet as the shop, so there is nothing extra to update.

| Sheet column (Products tab, far right) | What it does |
|---|---|
| `Brochure (Yes/No)` | Yes = product is in the brochure. Does not affect the website. |
| `Brochure Hindi Text` | Hindi story: where it comes from, how it is cleaned and ground |
| `Brochure English Text` | Same in English. Blank = uses Description |
| `Brochure Image` | Optional sharper photo for the brochure only (e.g. `brochure/turmeric-powder.jpg` in `images/brochure/`). Blank = uses Image |

- Pack sizes shown = rows with Show on Website = Yes (if none, all pack sizes listed).
- Photo = the Image of the first live pack. Special = Yes adds the gold "Special" label.
- Contact details, badges and FSSAI/GST/Udyam numbers come from the Settings tab / `store.json`.
- Cover photo and contact-page banner: Settings tab → **Brochure Cover Image** / **Brochure Banner Image** (file names in `images/`), backup `shop.brochureCover` / `shop.brochureBanner` in `store.json`. To change the photo, upload a new file and type its name there.
- Extra phone numbers for the brochure only: Settings tab → **Brochure Phone Numbers** (comma-separated), backup `shop.brochurePhones` in `store.json`. They are not shown on the website.
- **Download Brochure** button → choose **Save as PDF** to get an A4 file to send on WhatsApp or print. The shop page links here with a "Download Brochure" button under the main heading and in the footer.
- Up to 3 products per A4 page; each category starts on a new page.
- Do not start any new column name with Category, Product, Hindi, Description, Pack, Price, Image, Full Photo, Special, Search or Show – the website reads columns by these words.

---

## Version 3 – new design (December 2026)

| Page | Link | What it shows |
|---|---|---|
| Home | `yoursite/` | Changing spice header, Call / WhatsApp / Email / Catalogue buttons, products with cart |
| About Us | `yoursite/#about` | About BNG Foods and "Why choose BNG Foods" |
| Bulk Orders | `yoursite/#bulk` | Pick items + quantity → enquiry opens in WhatsApp. "Other" opens a text box |
| Behind the Masala | `yoursite/#gallery` | Photos, videos, reels (Gallery tab of the sheet) |
| Licences | `yoursite/#certificates` | FSSAI, GST, Udyam, Gumasta with View / Verify buttons |
| Careers | `yoursite/#careers` | Jobs from the Careers tab, apply on WhatsApp |
| Contact | `yoursite/#contact` | Phone, WhatsApp, email, address with directions |

New in the Google Sheet (all optional):
- **Settings → Catalogue Link**: where every "Download Catalogue" button goes (`brochure/`, a PDF file name in `images`, or any https:// link).
- **Products → Show in Header (Yes/No)** and **Header Photo**: leave empty to keep the 4 standard header slides (set in `store.json` → `heroSlides`).
- **WhatsApp Number**: type the 10-digit number; the website adds +91 itself.

## Link-preview pictures (WhatsApp / Facebook / Instagram / X)

Each product page shows a wide 1200 × 630 picture when its link is shared. These are in `images/og/`, named after the page link,
e.g. `images/og/turmeric-powder.jpg` for `bngfoods.in/products/turmeric-powder/`.
For a **new product**, add a 1200 × 630 JPG with the same name as its page (e.g. `images/og/garam-masala.jpg`).
Until you do, its link shows the main banner (`images/og-image.jpg`), which still looks fine.
After changing a picture, paste the link into the Facebook Sharing Debugger and click "Scrape Again" to refresh old previews.
