# Module 13: Daily clips → your YouTube channel (your channel)

## What it does
Every day (default **3:00 AM**) Chotuu:
1. **Creators.** If fewer than 20 are approved, it searches the web for GTA 6 creators who **publicly allow clipping**
   (clipping programs, "clips welcome" statements) and sends you **one card** with the list and proof links.
   **Only creators you tick are ever clipped.** It searches again at most once a week.
2. **Picks the best new videos/streams** (last 48 h, most views, one per creator) from approved creators.
3. **Cuts the most exciting 5-minute stretches** (16:9, 1080p, subtitles, title at the start), with your clipper.
4. **Uploads** them to your channel (title, description crediting the creator + link to the original, tags).
5. **Asks once** (phone ping): *"Publish N videos?"* Uploads go in as **private**; tap **Allow** to make them all
   public, or leave them private and publish in YouTube Studio.
6. Posts a report as a new chat **"🎬 Daily clips — date"** with every video playable, plus a "done" ping.

If the PC was off at 3 AM, it runs as soon as Chotuu starts that day.

## One-time setup (≈10 minutes, only you can do it)

### A. Connect YouTube
YouTube only lets apps upload after you sign in through a free Google "API key". Steps:
1. Go to **console.cloud.google.com** → top bar **Select a project → New project** → name it `Chotuu` → Create.
2. Left menu **APIs & Services → Library** → search **YouTube Data API v3** → **Enable**.
3. **APIs & Services → OAuth consent screen** → *External* → app name `Chotuu`, your email → Save.
   Under **Test users** add your own Google account (the one that owns your channel).
4. **APIs & Services → Credentials → Create credentials → OAuth client ID** → type **Desktop app** → Create →
   **Download JSON**.
5. Save that file as **`F:\local_ai_system\data\youtube\client_secret.json`** (create the `youtube` folder).
6. In PowerShell:
   ```
   cd F:\gta6-clipper
   venv\Scripts\python.exe youtube_upload.py auth
   ```
   A browser opens → pick **your** channel → Allow. It prints the channel name. Done for good.
   (The sign-in is stored in `data\youtube\token.json`. Delete it to disconnect.)

### B. Phone pings
Same ntfy app as Autopilot (Module 12): approvals and the "done" message arrive there.

### C. Approve creators
Press **Run now** (theme button → **Automations**) or wait for tomorrow. When the creator card appears, tick
the ones you're happy with. Approved creators are remembered in `data\clip_creators.json`. Edit that file to change
someone's `"status"` to `"approved"` or `"rejected"`.

## Controls
Theme button → **Automations**: switch it on/off, change the time, **Run now**, and see creators / YouTube status /
uploads today.

## Settings: `F:\local_ai_system\data\clip_daily.json`
| Setting | Default | Meaning |
|---|---|---|
| `videos_per_day` | 3 | Source streams/videos clipped per day |
| `clips_per_video` | 2 | Videos made from each |
| `seconds` | 300 | Length of each video (180–420 = 3–7 min) |
| `quality` | `upload` | `upload` ≈ 550 MB per 5 min (uploads fast; YouTube re-encodes anyway) · `high` ≈ 850 MB · `max` ≈ 1.4 GB |
| `games` | GTA 6 + Cyberpunk 2077 | Per game: `target` creators, `videos_per_day`, title `words` (only matching videos are clipped), `tags` |
| `max_uploads_per_day` | 6 | YouTube's default API quota allows ~6 uploads/day. Ask Google for more quota to raise it |
| `privacy` | `private` | `public` = goes live with no approval step |
| `max_age_hours` | 48 | Only videos/streams from the last 2 days |
| `min_source_minutes` | 10 | Skip short source videos |
| `tags` | GTA 6 tags | Added to every upload (plus the creator's name) |

Video look & quality: `F:\gta6-clipper\config.yaml` (`format`, `long`, `render`, `subtitles`).

## Logs
- `data\clip_uploads.csv`: every upload (date, creator, title, source, YouTube link, privacy)
- `data\clip_state.json`: source videos already clipped (never clipped twice)
- `data\chotuu.log`: details if something fails

## Good to know
- **Permission:** only clip creators whose clipping policy allows it, and keep their credit/link in the description.
  The finder only adds creators with a proof link, but **you** are the one approving. Check the proof if unsure.
- **YouTube "reused content":** channels made only of other people's clips can be refused monetisation. Long
  highlights with subtitles, good titles and your own intro/commentary help.
- A stream that's **still live** is skipped until it's finished (its full replay gives better highlights).

## Files
| File | What it does |
|---|---|
| `backend\services\clip_daily.py` | The daily job: creators, finding videos, clipping, uploading |
| `backend\services\automations.py` | The scheduler (`data\automations.json`) |
| `F:\gta6-clipper\youtube_upload.py` | Uploads / publishes on YouTube |

## Watching a run (what "0 steps" means)
Press **Run now** and watch the bar at the top ("Autopilot · N steps · M min") and the chat **"🎬 Daily clips — date"**.
Each stage is a step: checking creators, clipping a video, uploading each clip, publishing. A run takes roughly 15–25
minutes per source video: ~5 min to make each 5-minute video, then upload time (about 1 min per 50 MB on a
10 Mbps connection). Files appear in `F:\gta6-clipper\out`; uploads are listed in `data\clip_uploads.csv` as they finish.
Everything Chotuu starts (clipper, uploader) now stops when Chotuu stops, so restarting can't leave a hidden
clipper running.

## Shorts, subtitles and quality rules (updated 29 Nov 2026)
- **Shorts only.** Vertical 1080×1920, 22–58 seconds each, with `#Shorts` in the title. (Long 16:9 videos are still possible:
  set `"format": "long"` in `data\clip_daily.json`.) YouTube's upload limit is about **6 a day** in total.
- **Meaningful, never cut in half** (`F:\gta6-clipper\clipper\smart.py`). The clipper finds loud moments, listens to each, builds the
  clip from **whole sentences** (starts on a fresh sentence, ends on a finished one), drops dead air and idle chat, and asks
  Chotuu's AI to rate it 0–10 (makes sense alone? funny/exciting? a beginning and an end?). Only 6+ is kept, and the AI writes
  the title. **Fewer good Shorts beat many random ones**: if nothing is good enough, nothing is made. Pickiness:
  `shorts.min_score` in `F:\gta6-clipper\config.yaml`.
- **Only your subtitles show.** The bottom 14% of the source picture, where creators' own captions live, is cut away
  (`render.source_sub_crop`; 0 turns it off). A little of the bottom edge is lost.
- **1080p minimum.** Videos below 1080p are skipped when choosing and again after download; the best quality up to 1440p is fetched.
- **Audio fades** in and out so a Short never starts or stops with a click.
- Every run writes into its own folder `F:\gta6-clipper\out\run_<time>`, so runs and tests can never mix.

## The status bar (click it)
While a job runs, the bar at the top is clickable. Open it to see: what it's doing right now, the stage (Checking → Making Shorts →
Uploading → Publishing), counters (videos done, Shorts made, uploaded), time so far, **time left** (counts down live; learned from
earlier runs, stored in `data\clip_timing.json`) and a timed activity log. **Stop** and **Open its chat** are inside.