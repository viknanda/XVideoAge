# X Video Age

Check how old an embedded X/Twitter video really is—available both as **Apple Shortcuts** (no Xcode required) and as a **native iOS Share Extension**.

---

## Apple Shortcuts (No Xcode Required)

Two versions live in [`shortcut/`](shortcut/):

### Option 1: [`shortcut/v1/Video Age.shortcut`](shortcut/v1/Video%20Age.shortcut) — Zero API Key
- Extracts the Tweet ID, fetches public post metadata from `api.fxtwitter.com`, and decodes 64-bit Twitter/X Snowflakes (video media ID, quoted post, or post ID) with instant offline fallback.
- Shows a native iOS Alert with a color-coded freshness badge, dates, author handle, recycled-video warning (`>= 1d` older than post), and Community Notes.
- Includes an optional **OK** button to open a manual **Google Lens** search on the video thumbnail in a new Safari tab.
- **Prerequisites:**
  - No API key required.
  - You should be **signed in to your Google account in Safari** for the best Google Lens / AI Overview results.

### Option 2: [`shortcut/v2/Video Age.shortcut`](shortcut/v2/Video%20Age.shortcut) — Built-in Web Date Check
- Runs **Gemini Flash + Google Search Grounding** directly inside the Shortcut on the video thumbnail and caption—surfacing the earliest web appearance right in the initial one-tap Alert (no extra Safari tab).
- Web Search dates take priority over X's post/media Snowflake for the freshness badge and recycled-video indicator.
- **Prerequisites:**
  - You need your own **Google AI Studio Gemini API key** with **Google Cloud Billing enabled** (Google Search grounding requires a billed tier).
  - **You are responsible for your own API usage and cost management** (setting a low Google Cloud budget alert is recommended).
  - When importing the Shortcut, iOS will prompt you once for your Gemini API key (you can also leave it blank to skip the web check and fall back to Snowflake/FxTwitter).

### Rebuild or Sign Locally
```bash
# Build and validate both v1 and v2
python3 shortcut/build_shortcut.py --version all

# Build and sign for public sharing (or use people-who-know-me for personal use)
python3 shortcut/build_shortcut.py --version all --sign --sign-mode anyone
```

---

## iOS Share Extension (Xcode)

A lightweight, zero-dependency iOS Share Extension that floats a compact, color-coded age overlay over the official X app.

### How it works

1. **Share from X** → Tap **Video Age** in the iOS Share Sheet.
2. **Original age detection** (no X API key required):
   - Fetches public embed metadata from X's syndication endpoint (`cdn.syndication.twimg.com`) with `api.fxtwitter.com` as a fallback.
   - Decodes 64-bit Twitter/X Snowflake IDs for:
     - `source_status_id_str` (when a post embeds a video from an older tweet)
     - The video's own media Snowflake ID (when the video file was originally uploaded to X)
     - Quoted-post videos
   - Falls back instantaneously to the post's Snowflake timestamp if offline.
3. **Color-coded overlay**:
   - **Green** (`< 7d`): Fresh
   - **Blue** (`7d – 3mo`): Recent
   - **Amber** (`3mo – 1y`): Months Old
   - **Red** (`1y+`): Old Video
   - Automatically flags **Recycled videos** when the embedded video is > 7 days older than the post sharing it.

### Install on your iPhone (2 minutes)

1. Open `XVideoAge.xcodeproj` in **Xcode**.
2. Select both targets (**XVideoAge** and **XVideoAgeShare**) → **Signing & Capabilities** → choose your Apple ID under **Team** (free Apple ID works).
3. If needed, make the Bundle Identifier unique (e.g. `com.<yourname>.XVideoAge` and `com.<yourname>.XVideoAge.Share`).
4. Connect your iPhone and press **Run (⌘R)** on the **XVideoAge** scheme.
5. In the X app, tap **Share** on any video post → tap **Video Age** (tap **Edit Actions…** to pin it to the top).

### Run unit tests

```bash
swift test
```
