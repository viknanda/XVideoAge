# X Video Age

Check how old an embedded X/Twitter video really is—right from the iOS/macOS Share Sheet using **Apple Shortcuts**. Adding either `.shortcut` file to your Apple Account automatically syncs it across your iPhone, iPad, and Mac.

---

## Apple Shortcuts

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
  - When importing the Shortcut, iOS/macOS will prompt you once for your Gemini API key (you can also leave it blank to skip the web check and fall back to Snowflake/FxTwitter).

---

## How it works

1. **Share from X** → Tap **Video Age** in the Share Sheet.
2. **Original age detection** (no X API key required):
   - Fetches public post metadata (`api.fxtwitter.com`, or `cdn.syndication.twimg.com` in the Swift core) to find the video thumbnail / source ID and any quoted post.
   - Decodes 64-bit Twitter/X Snowflake IDs for:
     - `source_status_id_str` / video media Snowflake ID (when the video file was originally uploaded to X)
     - Quoted-post videos
   - In **v2**, optionally queries **Gemini Flash + Google Search Grounding** for an earlier web appearance and prioritizes that date.
   - Falls back instantaneously to the post's Snowflake timestamp if offline.
3. **Color-coded verdict**:
   - **Green** (`< 7d`): Today / Seems Fresh...
   - **Blue** (`7d – 3mo`): Recent
   - **Amber** (`3mo – 1y`): Months Old / Aging
   - **Red** (`1y+`): Old Video
   - Automatically flags **Recycled videos** when the underlying video is older than the post sharing it.

---

## Rebuild or Sign Locally

```bash
# Build and validate both v1 and v2
python3 shortcut/build_shortcut.py --version all

# Build and sign for public sharing (or use people-who-know-me for personal use)
python3 shortcut/build_shortcut.py --version all --sign --sign-mode anyone
```

---

## Android App (`android/`)

A lightweight, zero-dependency Kotlin app that adds **Video Age** to the Android Share Sheet (`ACTION_SEND`) and renders a floating verdict dialog right over the X app:

- **v1 mode (default, no API key):** Decodes Snowflakes + fetches FxTwitter, with an optional **Google Lens** button that opens in your browser (sign in to Google in your browser for best results).
- **v2 mode (optional Gemini API key):** Open the **Video Age** app from your app drawer, toggle **Enable v2 Web Date Check (Gemini)** ON, and enter your Google AI Studio Gemini API key (requires **Google Cloud Billing enabled**; you are responsible for your own usage & cost management). Tap **Revert to v1 (Clear Key)** anytime to switch back.

### Install APK (No Local Build Required)
1. Open the repository's **Actions** tab → latest **Android CI** run → download the **`XVideoAge-debug-apk`** artifact.
2. Unzip and tap the `.apk` on your Android phone to install (allow *"Install unknown apps"* if prompted).
3. In the **X** app, tap **Share → Video Age** on any video post.

### Build & Test Android Locally (requires JDK 17 + Android SDK)
```bash
cd android
gradle test
gradle assembleDebug
```
GitHub Actions (`.github/workflows/android.yml`) also runs unit tests and builds the debug APK automatically on push.
