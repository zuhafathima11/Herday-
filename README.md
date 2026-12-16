# HerDay: less pain, better mood, more you

**Instagram:** [@herday123456](https://www.instagram.com/herday123456/)
**Watch the reels here (no login needed):** [`output/`](output/): `herday_ep01.mp4` … `herday_ep05.mp4`

**Niche:** short reels that explain period cramps and period mood with real science, for her and everyone around her.
Recurring cast: **Crampy** (the villain cramp, smug voice) vs **Didi** (calm big-sister narrator) and **Uma** (the uterus), with a live **Pain-o-Meter** and a section progress bar.

## One command
```bash
pip install -r requirements.txt     # needs ffmpeg installed
python make.py                      # → output/herday_ep01.mp4
python make.py episodes/ep02.txt    # any episode
python make.py --preview            # silent voices, quick visual check
```
Pipeline: episode script → edge-tts voices (two characters) → procedurally drawn scenes + word-by-word captions → synth music under the voice → 1080×1920 H.264/AAC MP4.

## Posts itself to Instagram every day
`.github/workflows/daily-reel.yml` runs daily at **18:11 IST**:

1. **render**: picks the next unposted episode, renders it, checks Reels specs (1080×1920, H.264, AAC, 3–90 s)
2. **host**: publishes the MP4 to this repo's GitHub Pages site so Instagram can fetch it
3. **post**: refreshes the Instagram token, publishes the Reel via the official Instagram Graph API, then commits the MP4 to `output/` and logs it in `state/posted.json`

When every episode has been posted it repeats the one posted longest ago (set `ON_EMPTY: skip` in the workflow to stop instead). Add `episodes/ep06.txt` and it goes next.

### One-time setup (about 15 minutes)
1. **Instagram account** must be a Professional account (Creator or Business): Instagram app → Settings → Account type.
2. **Meta app**: at developers.facebook.com create an app → add the **Instagram** product → *API setup with Instagram login* → add your Instagram account → **Generate token**. Grant `instagram_business_basic` and `instagram_business_content_publish`. This token lasts 60 days.
3. **Repo secrets** (Settings → Secrets and variables → Actions → New repository secret):
   - `IG_ACCESS_TOKEN`: the token from step 2 (required)
   - `IG_USER_ID`: your Instagram account ID shown next to the token (optional; looked up automatically)
   - `GH_PAT`: optional but recommended. A fine-grained GitHub token for this repo with **Secrets: Read and write**. The workflow uses it to refresh the Instagram token every run so it never expires.
4. **GitHub Pages**: Settings → Pages → Source: **GitHub Actions**. The repo must be public (free plan).
5. **Test it**: Actions → *HerDay daily reel* → Run workflow. Tick **dry_run** first to only render; untick it to post for real.

Optional repository *variables*: `IG_API_HOST` (default `graph.instagram.com`; use `graph.facebook.com` if you set up Facebook Login instead) and `IG_API_VERSION` (default `v26.0`).

## Safety
- Health facts are written by a human in `episodes/`; the build **fails** if a script contains a drug dose.
- Every video carries "Not medical advice. Severe pain? See a doctor."
- Product lines stay with comfort and support; no claims that products treat or prevent cramps.

## Secrets
No keys in the repo. Secrets live in GitHub Actions secrets; for local runs use `.env` (see `.env.example`), which is in `.gitignore`.

## Episodes
| File | Topic |
|---|---|
| `episodes/ep01.txt` | Meet Crampy: what cramps are, what helps, red flags |
| `episodes/ep02.txt` | The science: lining, prostaglandins, less oxygen = pain |
| `episodes/ep03.txt` | Why your mood drops: estrogen, progesterone, serotonin |
| `episodes/ep04.txt` | 3 period myths, busted |
| `episodes/ep05.txt` | Day 1 survival plan: morning, afternoon, night |

Each has an `epNN.caption.txt` with its Instagram caption.
Script format: `SECTION [scene:arg] | SPEAKER: line`. Scenes: hook, villain, crowd, shed, pg, pgsq, vessel, hormones, mood, myth, helps, products, time, redflag, brand, phone.

Font: Poppins (SIL Open Font License, see `assets/fonts/Poppins-OFL.txt`).
