GRABBR: save videos & audio from social media
==============================================

Works with YouTube, TikTok, Instagram, X/Twitter, Facebook, Snapchat and 1000+ other sites.
Video from 360p up to 4K (MP4), or audio only (MP3 320/192/128, or M4A).
There are two ways to use it, and both use the same app:
  A) INSTALLED: runs on your computer. Works best, including 4K and YouTube.
  B) ONLINE: put it on a free website once, then open it from any phone or browser
     with nothing to install. See "ONLINE VERSION" at the bottom.

FIRST-TIME SETUP (once)
-----------------------
1. Install Python (free): https://www.python.org/downloads/
   Windows: on the first install screen, TICK "Add python.exe to PATH".
2. Unzip this folder somewhere permanent (e.g. Documents\Grabbr).

START IT
--------
Windows: double-click  "Start Grabbr (Windows).bat"
Mac:     double-click  "Start Grabbr (Mac).command"
         (first time: right-click > Open, because macOS blocks unknown files)

The first start takes a minute or two while it installs its parts. After that it opens
straight to http://localhost:8765 in your browser. Keep the black window open while you use it.

USE IT
------
Copy a link (Share > Copy link in any app) > Paste > Get video > pick quality > Download.
Files are saved to:  Downloads/Grabbr   (change this in Settings)

ON YOUR PHONE
-------------
Run "Start with phone access (Windows).bat" (Mac: run ./start.sh --lan in Terminal).
The window shows an address like http://192.168.1.5:8765. Open it on your phone
(same Wi-Fi) and downloads save straight to the phone.

IF SOMETHING STOPS WORKING
--------------------------
- Settings > Update. Sites change all the time and engine updates fix most problems.
  Then close and restart Grabbr.
- "Needs login" / private posts (common on Instagram & Facebook): Settings > "Use my login
  from" > pick the browser you're logged in with. On Windows, fully close Chrome/Edge first,
  or use Firefox, which works most reliably.
- Snapchat: only public Spotlight/Story links work. Private snaps can't be downloaded.

ONLINE VERSION (no install, use from anywhere)
----------------------------------------------
You set this up once (about 15 minutes). After that you just open your link, e.g.
https://grabbr-xxxx.onrender.com, and enter your password.

1. Make a free GitHub account: https://github.com/signup
2. Click "+" (top right) > New repository > name it "grabbr" > choose Private > Create.
3. On the new repo page click "uploading an existing file". Open the unzipped grabbr folder,
   select EVERYTHING inside it (app.py, Dockerfile, render.yaml, static folder, etc.),
   drag it onto the page, then click "Commit changes".
4. Make a free Render account at https://render.com and choose "Sign in with GitHub".
5. In Render: New > Blueprint > pick your "grabbr" repo (allow access if asked).
6. It asks for ACCESS_PASSWORD. Choose a password; this keeps strangers off your site.
   Click Apply / Deploy. The first build takes about 5 minutes.
7. Open the service. Your link is at the top (…onrender.com). Bookmark it and, on your phone,
   use "Add to Home screen" so it opens like an app.

Good to know about the free online version:
- It sleeps after 15 minutes of no use, so the first visit takes about a minute to wake up.
- Quality is capped at 1080p to save bandwidth (the free plan includes about 5 GB a month).
  To change it, go to Render > Environment > MAX_HEIGHT (e.g. 2160 for 4K).
- Files are deleted from the server 30 minutes after they're ready, so save them right away.
- YouTube often blocks cloud servers. If a YouTube link fails online, use the installed version.
  TikTok, X, Facebook and most others usually work online. Instagram sometimes needs a login.
- To update the download engine online: Render > Manual Deploy > "Clear build cache & deploy".
- Advanced: to use your logins online, export a cookies.txt with a browser extension and
  paste its contents into a Render environment variable named COOKIES_TXT. Only do this on a
  private repo, because it gives the server access to those accounts.

Only download content you have the right to save, such as your own videos, content the creator
allows to be downloaded, or videos for personal offline viewing.
