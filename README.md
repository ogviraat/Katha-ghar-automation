# Katha Ghar — Cloud Reel Automation (GitHub Actions + Zapier)

MacBook band hone par bhi **roz 8:47 PM IST** par cloud me `1080x1920` Design D (`किताब का पन्ना`) Hindi reel banakar ek saath sabhi profiles par post karne wala poora automation:

- **Instagram (4):** `@kathaaghar`, `@og_viraatgupta`, `@viraatgupta1111`, `@aanganaaii`
- **Facebook Pages (4):** `Katha Ghar`, `ViraatGupta`, `Aangan`, `Kahani Suno`
- **YouTube (1):** `Katha Ghar` (`@kathaghar2`)

## Content Phases (`data/content_queue.json`)
1. **Phase 1 (Items 1–15):** Aapki khud ki likhi kshanikayein, nazmein aur sher (Google Docs & Keep se).
2. **Phase 2 (Items 16–18):** `"डाकिया"` — 3-part multi-part kahani aapki shaili me.
3. **Phase 3 (Items 19–20+):** `"नीम वाला मकान"` — lamba dharavahik upanyaas (aap ya AI naye adhyay aage jodte ja sakte hain).

## 3-Minute GitHub Setup (MacBook band hone par bhi chalane ke liye)

1. **GitHub account banayein** (agar nahi hai): `https://github.com/signup` par free account banayein.
2. **Public repository banayein:** e.g. `katha-ghar-automation`
   - *Public kyun?* Taaki GitHub Release ka `.mp4` CDN link Instagram, Facebook aur YouTube servers bina login ke read kar sakein. Code me koi password ya secret nahi hai.
3. **GitHub Secret add karein:**
   - Repo me **Settings → Secrets and variables → Actions → New repository secret** par jayein:
   - **Name:** `ZAPIER_WEBHOOK_URL`
   - **Value:** `https://hooks.zapier.com/hooks/catch/29620838/ClXF1fZMFb4wfdsQW/`
4. **Is folder ko push karein:**
   ```bash
   cd /Users/viraat/.gemini/antigravity/scratch/katha-ghar-automation
   git init
   git branch -M main
   git add .
   git commit -m "feat: initial Katha Ghar cloud reel automation"
   git remote add origin https://github.com/<YOUR_USERNAME>/katha-ghar-automation.git
   git push -u origin main
   ```
5. **Test & Verify:**
   - GitHub par **Actions → Katha Ghar Daily Reel → Run workflow** click karein (`dry_run: true` se test kar sakte hain, aur `dry_run: false` se seedha live post!).
   - Uske baad **roz 8:47 PM IST** (`15:17 UTC`) par ye apne aap chalega — chahe MacBook band ho!

## Background Music (Optional)
Agar aap halka instrumental BGM chahte hain, to royalty-free MP3 ko `assets/bgm.mp3` naam se save karke repo me push kar dein — `render_reel.py` automatically use kar lega.
