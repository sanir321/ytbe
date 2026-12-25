#!/usr/bin/env python3
"""
Autonomous Daily YouTube Shorts Publisher for ROBLOX OING
Channel ID: UC_Jngx7J4YyWaeD18FyEniw
Fixed & SEO-tuned:
- Cookie-free anonymous yt-dlp downloads
- Strict Channel ID Safety Lock
- Full standalone Shorts only (NO Part 1/2/3 splitting, NO ugly overlays/watermarks)
- Hard promo-spam stripper + duplicate-title blocker
- Explicit en-US audio/title language & Gaming (20) category
- Winning 12-tag set + 5 clean hashtags
- Auto-skips unavailable reels instead of crashing
"""

import os
import re
import sys
import json
import math
import argparse
import subprocess
from datetime import datetime, timezone

from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

CHANNEL_ID_LOCK = "UC_Jngx7J4YyWaeD18FyEniw"
CHANNEL_NAME = "ROBLOX OING"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MANIFEST_FILE = os.path.join(BASE_DIR, "manifest.json")
TMP_DIR = os.path.join(BASE_DIR, "tmp_roblox")
LOCAL_TOKEN_JSON = os.path.expanduser("~/youtube_token.json")

SCOPES = [
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]

DEFAULT_TAGS = [
    "roblox",
    "roblox shorts",
    "roblox story",
    "robloxstory",
    "in this town",
    "roblox animation",
    "what if",
    "whatif",
    "alternateuniverse",
    "robloxedit",
    "gaming",
    "shorts",
]

SPAM_PATTERNS = [
    r"https?://\S+",
    r"\b(?:www\.)?[a-z0-9-]+\.[a-z]{2,}(?:/\S*)?",
    r"@\w+",
    r"#\w+",
    r"want to make.*",
    r"how to make.*",
    r"comment\s+[“”\"'`„].*",
    r"comment\s+\S+\s+for\s+.*",
    r"follow\s+(?:me|my|@?\S+).*",
    r"yt\s*[-–—:]\s*.*",
    r"link in bio.*",
    r"check\s+(?:my\s+)?bio.*",
    r"play\s+(?:as|now|on).*",
    r"dm\s+me.*",
    r"subscribe.*",
    r"^\s*part\s*\d+\s*[:\-–—]\s*",
    r"\(?\s*part\s*\d+(?:\s*/\s*\d+|\s*finale)?\s*\)?",
]

MAX_SHORT_DURATION_S = 65.0
MIN_SHORT_DURATION_S = 15.0

FALLBACK_HOOKS = [
    "In This Town, One Rule Changes Everything",
    "In This Town, Nobody Breaks This Secret Rule",
    "What Happens If You Break This Town's Rule?",
    "In This Town, Every Choice Has a Price",
    "This Town Has the Wildest Rule on Roblox",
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
    refresh_token = os.environ.get("YT_REFRESH_TOKEN")

    if client_id and client_secret and refresh_token:
        print("[AUTH] Using GitHub Secrets for ROBLOX OING...")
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
        raise ValueError("Missing credentials! Set YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN.")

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


def clean_ig_title(raw_caption, day_num=1, used_titles=None):
    used_lower = {t.lower().strip() for t in (used_titles or set()) if t}
    text = (raw_caption or "").strip()
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    hook = lines[0] if lines else ""

    # Use only the first clean clause before a pipe divider
    hook = re.split(r"\s*\|\s*", hook, maxsplit=1)[0]
    for pat in SPAM_PATTERNS:
        hook = re.sub(pat, "", hook, flags=re.IGNORECASE)
    hook = re.sub(r"\s+", " ", hook).strip(" -–—|:.,;!\"'")

    if len(hook) < 8 or hook.lower().startswith("video by "):
        hook = FALLBACK_HOOKS[(day_num - 1) % len(FALLBACK_HOOKS)]

    suffix = " #Shorts"
    max_hook_len = 68 - len(suffix)
    if len(hook) > max_hook_len:
        hook = hook[:max_hook_len].rsplit(" ", 1)[0].rstrip(" -–—|:.,;")

    candidate = f"{hook}{suffix}"
    if candidate.lower().strip() in used_lower:
        alt_base = FALLBACK_HOOKS[(day_num - 1) % len(FALLBACK_HOOKS)]
        candidate = f"{alt_base} #{day_num}{suffix}"
    return candidate[:100]


def build_seo_description(title):
    clean_hook = title.replace("#Shorts", "").strip()
    return (
        f"{clean_hook}\n\n"
        f"What would YOU do if you lived in this town? Comment your choice below! 👇\n\n"
        f"Daily Roblox story Shorts with insane rules, mystery twists, and unexpected endings. "
        f"Subscribe to ROBLOX OING for a fresh story every day!\n\n"
        f"#Roblox #RobloxShorts #RobloxStories #InThisTown #Gaming"
    )


def download_reel_anonymous(url, reel_id):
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


def probe_media(video_path):
    dur_res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", video_path],
        capture_output=True, text=True,
    )
    try:
        dur = round(float(dur_res.stdout.strip()), 1)
    except Exception:
        dur = 0.0
    aud_res = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_type", "-of", "csv=p=0", video_path],
        capture_output=True, text=True,
    )
    return dur, bool(aud_res.stdout.strip())


def find_silence_points(video_path, noise_db="-32dB", min_dur=0.25):
    cmd = [
        "ffmpeg", "-i", video_path,
        "-af", f"silencedetect=noise={noise_db}:d={min_dur}",
        "-f", "null", "-",
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    points = []
    start = None
    for line in (res.stderr or "").splitlines():
        ms = re.search(r"silence_start:\s*([0-9.]+)", line)
        me = re.search(r"silence_end:\s*([0-9.]+)", line)
        if ms:
            start = float(ms.group(1))
        elif me and start is not None:
            end = float(me.group(1))
            points.append(round((start + end) / 2.0, 2))
            start = None
    return points


def compute_smart_cuts(raw_path, raw_dur, target_len=40.0, max_cuts=3):
    n_cuts = min(max_cuts, max(2, math.ceil(raw_dur / target_len)))
    ideal = [raw_dur * i / n_cuts for i in range(1, n_cuts)]
    silences = find_silence_points(raw_path)
    boundaries = [0.0]
    for t in ideal:
        near = [p for p in silences if abs(p - t) <= 6.0 and p > boundaries[-1] + 15.0 and p < raw_dur - 15.0]
        snap = min(near, key=lambda p: abs(p - t)) if near else round(t, 2)
        boundaries.append(snap)
    boundaries.append(round(raw_dur, 2))
    return [(round(boundaries[i], 2), round(boundaries[i + 1] - boundaries[i], 2)) for i in range(len(boundaries) - 1)]


def transform_video(raw_path, reel_id, start_s=None, duration_s=None):
    suffix = f"_s{int(start_s)}" if start_s is not None else ""
    out_path = os.path.join(TMP_DIR, f"roblox_{reel_id}{suffix}.mp4")
    dur, has_audio = probe_media(raw_path)
    vf = (
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,"
        "eq=contrast=1.03:saturation=1.05"
    )
    cmd = ["ffmpeg", "-y"]
    if start_s is not None:
        cmd.extend(["-ss", f"{start_s:.2f}"])
    cmd.extend(["-i", raw_path])
    if duration_s is not None:
        cmd.extend(["-t", f"{duration_s:.2f}"])
    cmd.extend(["-map_metadata", "-1", "-vf", vf])
    if has_audio:
        af = (
            "atempo=1.02,"
            "areverse,silenceremove=start_periods=1:start_threshold=-40dB:start_silence=0.15,areverse"
        )
        cmd.extend(["-af", af, "-c:a", "aac", "-b:a", "128k", "-ar", "44100"])
    else:
        cmd.extend(["-an"])
    cmd.extend([
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_path,
    ])
    print(f"[FFMPEG] Processing {dur}s clean 1080x1920 Short -> {out_path}")
    subprocess.run(cmd, check=True, timeout=300)
    out_dur, _ = probe_media(out_path)
    return out_path, out_dur


def upload_short(yt, video_path, title, description, tags, privacy="public", publish_at=None):
    status = {
        "privacyStatus": "private" if publish_at else privacy,
        "selfDeclaredMadeForKids": False,
    }
    if publish_at:
        status["publishAt"] = publish_at
    body = {
        "snippet": {
            "title": title[:100],
            "description": description,
            "tags": tags,
            "categoryId": "20",  # Gaming
            "defaultLanguage": "en-US",
            "defaultAudioLanguage": "en-US",
        },
        "status": status,
    }
    media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True, chunksize=5 * 1024 * 1024)
    print(f"[YOUTUBE] Uploading '{title}' ({os.path.getsize(video_path) / (1024 * 1024):.1f} MB)...")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        st, resp = req.next_chunk()
        if st:
            print(f"[YOUTUBE] Progress: {int(st.progress() * 100)}%")
    vid = resp["id"]
    url = f"https://youtube.com/shorts/{vid}"
    print(f"[YOUTUBE SUCCESS] Live: {url}")
    return vid, url


def commit_and_push_manifest(manifest_path, label):
    if not os.environ.get("GITHUB_ACTIONS"):
        print("[GIT] Running locally; skipping auto-commit.")
        return
    subprocess.run(["git", "config", "user.name", "github-actions[bot]"], check=True)
    subprocess.run(["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"], check=True)
    subprocess.run(["git", "add", manifest_path], check=True)
    res = subprocess.run(["git", "commit", "-m", f"chore(roblox): {label} [skip ci]"])
    if res.returncode == 0:
        subprocess.run(["git", "pull", "--rebase"], check=True)
        subprocess.run(["git", "push"], check=True)
        print("[GIT] Manifest pushed.")


def main():
    parser = argparse.ArgumentParser(description="ROBLOX OING Daily Shorts Publisher")
    parser.add_argument("--day", default="auto", help="Specific day number or 'auto'")
    parser.add_argument("--privacy", default="public", choices=["public", "unlisted", "private"])
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true", help="Ignore strict 1/day throttle")
    args = parser.parse_args()

    manifest = load_manifest()
    schedule = manifest.get("schedule", [])
    used_titles = {e.get("title") for e in schedule if e.get("status") == "published" and e.get("title")}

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
        print("[INFO] No queued items left in manifest.json.")
        return 0

    if args.dry_run:
        e = candidates[0]
        print(f"[DRY-RUN] Next up: Day {e['day']} | {e.get('source_account','local')} | {e.get('instagram_url', e.get('video_file'))} | {e.get('scheduled_time')}")
        return 0

    yt = get_youtube_client()
    published = False
    dirty = False

    for entry in candidates:
        day_num = entry["day"]
        ig_url = entry.get("instagram_url")
        reel_id = entry.get("reel_id") or f"day{day_num}"
        print(f"\n=== ROBLOX OING Day {day_num} ({entry.get('source_account', 'local')}) ===")
        raw_mp4 = None
        out_mp4 = None
        try:
            if ig_url:
                raw_mp4, caption = download_reel_anonymous(ig_url, reel_id)
                raw_dur, _ = probe_media(raw_mp4)
                if 0 < raw_dur < MIN_SHORT_DURATION_S:
                    raise ValueError(f"Duration {raw_dur}s too short (<{int(MIN_SHORT_DURATION_S)}s)")

                start_s = entry.get("clip_start_s")
                seg_dur = entry.get("clip_duration_s")
                if start_s is None and raw_dur > MAX_SHORT_DURATION_S:
                    cuts = compute_smart_cuts(raw_mp4, raw_dur, target_len=40.0, max_cuts=3)
                    start_s, seg_dur = cuts[0]
                    print(f"[SLICE] Long reel ({raw_dur}s) -> {len(cuts)} silence-snapped standalone Shorts: {cuts}")
                    insert_pos = schedule.index(entry) + 1
                    next_day = max((x.get("day", 0) for x in schedule), default=day_num) + 1
                    for ci, (cs, cd) in enumerate(cuts[1:], start=1):
                        slice_entry = {
                            "day": next_day + (ci - 1),
                            "type": "clean_instagram_reel",
                            "source_account": entry.get("source_account"),
                            "reel_id": reel_id,
                            "instagram_url": ig_url,
                            "scheduled_time": entry.get("scheduled_time"),
                            "clip_start_s": cs,
                            "clip_duration_s": cd,
                            "status": "queued",
                            "title": None,
                            "youtube_id": None,
                            "published_url": None,
                            "published_at": None,
                        }
                        schedule.insert(insert_pos + (ci - 1), slice_entry)
                    manifest["total_days"] = len(schedule)

                title = clean_ig_title(caption, day_num=day_num, used_titles=used_titles)
                description = build_seo_description(title)
                out_mp4, out_dur = transform_video(raw_mp4, reel_id, start_s=start_s, duration_s=seg_dur)
                entry["ig_caption_snippet"] = (caption or "")[:160]
                entry["duration_s"] = out_dur
            else:
                local_path = os.path.join(BASE_DIR, entry.get("video_file", ""))
                if not os.path.exists(local_path):
                    raise FileNotFoundError(f"Local video missing: {local_path}")
                out_mp4 = local_path
                title = entry.get("title") or clean_ig_title("", day_num=day_num, used_titles=used_titles)
                description = entry.get("description") or build_seo_description(title)

            v_id, v_url = upload_short(yt, out_mp4, title, description, DEFAULT_TAGS, privacy=args.privacy)
            now_dt = datetime.now(timezone.utc)
            entry["title"] = title
            entry["tags_count"] = len(DEFAULT_TAGS)
            entry["publish_hour_utc"] = now_dt.hour
            entry["youtube_id"] = v_id
            entry["published_url"] = v_url
            entry["published_at"] = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
            entry["privacy"] = args.privacy
            entry["status"] = "published"
            save_manifest(manifest)
            published = True
            dirty = True
            commit_and_push_manifest(MANIFEST_FILE, f"publish Day {day_num}")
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
            if ig_url:
                for p in (raw_mp4, out_mp4, os.path.join(TMP_DIR, f"raw_{reel_id}.info.json")):
                    if p and os.path.exists(p):
                        try:
                            os.remove(p)
                        except Exception:
                            pass

    if not published:
        if dirty:
            commit_and_push_manifest(MANIFEST_FILE, "skip unavailable reels")
        raise RuntimeError("No downloadable reel succeeded in manifest.json.")
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
