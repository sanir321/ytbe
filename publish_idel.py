#!/usr/bin/env python3
"""
Autonomous Daily YouTube Shorts Publisher for IDEL ANIMATIONS
Channel ID: UCuU_fcgBDprm-VZC9wqgOmw
- Cookie-free anonymous yt-dlp downloads
- Queue sorted by highest Instagram reach (views) first
- Full standalone Shorts only (NO Part 1/2 splitting)
- Explicit US-English audio/title language (en-US) and Gaming category (20)
- Strict Channel ID safety lock
"""

import os
import re
import sys
import json
import argparse
import subprocess
from datetime import datetime, timezone

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

CHANNEL_ID_LOCK = "UCuU_fcgBDprm-VZC9wqgOmw"
CHANNEL_NAME = "IDEL ANIMATIONS"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MANIFEST_FILE = os.path.join(BASE_DIR, "manifest_idel.json")
TMP_DIR = os.path.join(BASE_DIR, "tmp_idel")
LOCAL_TOKEN_JSON = os.path.expanduser("~/idel_youtube_token.json")

SCOPES = [
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]

DEFAULT_TAGS = [
    "roblox",
    "roblox shorts",
    "roblox story",
    "in this town",
    "roblox animation",
    "what if",
    "roblox storytime",
    "gaming shorts",
    "shorts",
    "viral",
    "fyp",
]

SPAM_PATTERNS = [
    r"want to make ai[^.!?\n]*",
    r"comment\s+[“”\"'`„][^”\"'`]+[”\"'`]?",
    r"comment\s+\S+\s+for\s+[^.!?\n]*",
    r"follow\s+(?:me|my|@?\S+)[^.!?\n]*",
    r"link in bio[^.!?\n]*",
    r"dm\s+me[^.!?\n]*",
    r"subscribe[^.!?\n]*",
    r"https?://\S+",
    r"@\w+",
    r"#\w+",
]


def load_manifest(path=MANIFEST_FILE):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_manifest(data, path=MANIFEST_FILE):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def get_youtube_client():
    client_id = os.environ.get("YT_CLIENT_ID")
    client_secret = os.environ.get("YT_CLIENT_SECRET")
    refresh_token = os.environ.get("IDEL_YT_REFRESH_TOKEN")

    if client_id and client_secret and refresh_token:
        print("[AUTH] Using GitHub Secrets for IDEL ANIMATIONS...")
        creds = Credentials(
            token=None,
            refresh_token=refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=client_id,
            client_secret=client_secret,
            scopes=SCOPES,
        )
    elif os.path.exists(LOCAL_TOKEN_JSON):
        print(f"[AUTH] Using local token file {LOCAL_TOKEN_JSON}...")
        with open(LOCAL_TOKEN_JSON, "r", encoding="utf-8") as f:
            t = json.load(f)
        creds = Credentials(
            token=None,
            refresh_token=t["refresh_token"],
            token_uri=t.get("token_uri", "https://oauth2.googleapis.com/token"),
            client_id=t["client_id"],
            client_secret=t["client_secret"],
            scopes=t.get("scopes", SCOPES),
        )
    else:
        raise ValueError("Missing credentials! Set YT_CLIENT_ID, YT_CLIENT_SECRET, IDEL_YT_REFRESH_TOKEN.")

    creds.refresh(Request())
    yt = build("youtube", "v3", credentials=creds)

    ch_resp = yt.channels().list(part="snippet", mine=True).execute()
    items = ch_resp.get("items", [])
    if not items:
        raise ValueError("FATAL: Authenticated Google account has no YouTube channel.")
    cur_id = items[0]["id"]
    cur_title = items[0]["snippet"]["title"]
    if cur_id != CHANNEL_ID_LOCK:
        raise ValueError(
            f"FATAL: Authenticated channel is '{cur_title}' ({cur_id}), "
            f"expected '{CHANNEL_NAME}' ({CHANNEL_ID_LOCK})! Aborting."
        )
    print(f"[AUTH] Safety lock verified: {cur_title} ({cur_id})")
    return yt


def clean_ig_title(raw_caption, fallback_account=""):
    """Turn an Instagram caption into a clean, spam-free US-English Shorts title."""
    text = (raw_caption or "").strip()
    # Use first non-empty line as the hook
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    hook = lines[0] if lines else ""
    # Remove promo spam, links, mentions, hashtags
    for pat in SPAM_PATTERNS:
        hook = re.sub(pat, "", hook, flags=re.IGNORECASE)
    hook = re.sub(r"\s+", " ", hook).strip(" -–—|:.,;!?\"'")

    # Ignore useless generic titles like "Video by goopie.yt"
    if len(hook) < 6 or hook.lower().startswith("video by "):
        hook = "In This Town, One Rule Changes Everything"

    suffix = " #Shorts"
    max_len = 100 - len(suffix)
    if len(hook) > max_len:
        hook = hook[:max_len].rsplit(" ", 1)[0].rstrip(" -–—|:.,;")
    return f"{hook}{suffix}"


def download_reel_anonymous(url, reel_id):
    """Download Instagram reel anonymously (zero cookies) and fetch info JSON."""
    os.makedirs(TMP_DIR, exist_ok=True)
    out_tmpl = os.path.join(TMP_DIR, f"raw_{reel_id}.%(ext)s")
    raw_mp4 = os.path.join(TMP_DIR, f"raw_{reel_id}.mp4")
    info_json = os.path.join(TMP_DIR, f"raw_{reel_id}.info.json")

    for p in (raw_mp4, info_json):
        if os.path.exists(p):
            os.remove(p)

    cmd = [
        "yt-dlp",
        "--no-warnings",
        "-f", "bestvideo+bestaudio/best",
        "--merge-output-format", "mp4",
        "--write-info-json",
        "-o", out_tmpl,
        url,
    ]
    print(f"[DOWNLOAD] Anonymous yt-dlp: {url}")
    subprocess.run(cmd, check=True, timeout=180)

    if not os.path.exists(raw_mp4):
        raise FileNotFoundError(f"Downloaded file not found: {raw_mp4}")

    caption = ""
    if os.path.exists(info_json):
        try:
            with open(info_json, "r", encoding="utf-8") as f:
                meta = json.load(f)
            caption = meta.get("description") or meta.get("title") or ""
        except Exception:
            pass
    return raw_mp4, caption


def has_audio_stream(video_path):
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_type", "-of", "csv=p=0", video_path],
        capture_output=True, text=True,
    )
    return bool(res.stdout.strip())


def transform_video(raw_path, reel_id):
    """Clean 1080x1920 vertical re-encode with subtle transform, stripped metadata, no watermarks."""
    out_path = os.path.join(TMP_DIR, f"idel_{reel_id}.mp4")
    vf = (
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,"
        "eq=contrast=1.03:saturation=1.05"
    )
    cmd = [
        "ffmpeg", "-y", "-i", raw_path,
        "-map_metadata", "-1",
        "-vf", vf,
    ]
    if has_audio_stream(raw_path):
        cmd.extend(["-af", "atempo=1.02", "-c:a", "aac", "-b:a", "128k", "-ar", "44100"])
    else:
        cmd.extend(["-an"])
    cmd.extend([
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        out_path,
    ])
    print(f"[FFMPEG] Processing clean 1080x1920 Short -> {out_path}")
    subprocess.run(cmd, check=True, timeout=300)
    return out_path


def upload_short(yt, video_path, title, description, tags, privacy="public"):
    body = {
        "snippet": {
            "title": title[:100],
            "description": description,
            "tags": tags,
            "categoryId": "20",  # Gaming
            "defaultLanguage": "en-US",
            "defaultAudioLanguage": "en-US",
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True, chunksize=5 * 1024 * 1024)
    print(f"[YOUTUBE] Uploading '{title}' ({os.path.getsize(video_path) / (1024 * 1024):.1f} MB)...")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            print(f"[YOUTUBE] Progress: {int(status.progress() * 100)}%")
    vid = resp["id"]
    url = f"https://youtube.com/shorts/{vid}"
    print(f"[YOUTUBE SUCCESS] Live: {url}")
    return vid, url


def commit_and_push_manifest(manifest_path, day_num):
    if not os.environ.get("GITHUB_ACTIONS"):
        print("[GIT] Running locally; skipping auto-commit.")
        return
    subprocess.run(["git", "config", "user.name", "github-actions[bot]"], check=True)
    subprocess.run(["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"], check=True)
    subprocess.run(["git", "add", manifest_path], check=True)
    res = subprocess.run(["git", "commit", "-m", f"chore(idel): publish Day {day_num} [skip ci]"])
    if res.returncode == 0:
        subprocess.run(["git", "pull", "--rebase"], check=True)
        subprocess.run(["git", "push"], check=True)
        print("[GIT] Manifest pushed.")


def main():
    parser = argparse.ArgumentParser(description="IDEL ANIMATIONS Daily Shorts Publisher")
    parser.add_argument("--day", default="auto", help="Specific day number or 'auto'")
    parser.add_argument("--privacy", default="public", choices=["public", "unlisted", "private"])
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true", help="Ignore daily 1/day throttle")
    args = parser.parse_args()

    manifest = load_manifest()
    schedule = manifest.get("schedule", [])

    if args.day == "auto":
        today_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if not args.force and any(
            (e.get("published_at") or "").startswith(today_utc)
            for e in schedule if e.get("status") == "published"
        ):
            print(f"[THROTTLE] Already published today ({today_utc}) on {CHANNEL_NAME}. Skipping.")
            return 0
        candidates = [e for e in schedule if e.get("status") == "queued" and not e.get("youtube_id")]
    else:
        day_num = int(args.day)
        candidates = [e for e in schedule if e.get("day") == day_num]

    if not candidates:
        print("[INFO] No queued reels left in manifest_idel.json.")
        return 0

    if args.dry_run:
        e = candidates[0]
        print(f"[DRY-RUN] Next up: Day {e['day']} | {e['ig_views']} IG views | {e['source_account']} | {e['instagram_url']} | {e['scheduled_time']}")
        return 0

    yt = get_youtube_client()
    published = False
    dirty = False

    for entry in candidates:
        day_num = entry["day"]
        url = entry["instagram_url"]
        reel_id = entry["reel_id"]
        print(f"\n=== IDEL ANIMATIONS Day {day_num} ({entry['ig_views']} IG views | @{entry['source_account']}) ===")
        raw_mp4 = None
        out_mp4 = None
        try:
            raw_mp4, caption = download_reel_anonymous(url, reel_id)
            title = entry.get("title") or clean_ig_title(caption, entry["source_account"])
            description = (
                f"{title}\n\n"
                f"What would YOU do if you lived in this town? Comment your choice below! 👇\n\n"
                f"🔔 Subscribe for daily Roblox story Shorts with insane plot twists!\n\n"
                f"#roblox #robloxshorts #robloxstories #inthistown #shorts #gaming #animation #viral"
            )
            out_mp4 = transform_video(raw_mp4, reel_id)
            v_id, v_url = upload_short(yt, out_mp4, title, description, DEFAULT_TAGS, privacy=args.privacy)
            entry["title"] = title
            entry["youtube_id"] = v_id
            entry["published_url"] = v_url
            entry["published_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            entry["status"] = "published"
            save_manifest(manifest)
            published = True
            dirty = True
            commit_and_push_manifest(MANIFEST_FILE, day_num)
            break
        except Exception as exc:
            print(f"[ERROR] Day {day_num} ({reel_id}) failed: {exc}")
            entry["status"] = "unavailable"
            entry["error"] = str(exc)[:240]
            save_manifest(manifest)
            dirty = True
            if args.day != "auto":
                raise
        finally:
            for p in (raw_mp4, out_mp4, os.path.join(TMP_DIR, f"raw_{reel_id}.info.json")):
                if p and os.path.exists(p):
                    try:
                        os.remove(p)
                    except Exception:
                        pass

    if not published:
        if dirty:
            commit_and_push_manifest(MANIFEST_FILE, "unavailable-skip")
        raise RuntimeError("No downloadable reel succeeded in manifest_idel.json.")
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
