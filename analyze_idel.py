#!/usr/bin/env python3
"""
Post-upload performance & SEO improvement analyzer for IDEL ANIMATIONS.
Benchmarks every published Short against proven ROBLOX OING winning metrics.
"""

import os
import re
import json
from collections import Counter
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MANIFEST_FILE = os.path.join(BASE_DIR, "manifest_idel.json")
LOCAL_TOKEN_JSON = os.path.expanduser("~/idel_youtube_token.json")

# Proven benchmarks from ROBLOX OING audit (45 videos, 17 winners >=1k views)
BENCH_DUR_MIN = 30
BENCH_DUR_MAX = 65
BENCH_LIKE_RATE = 1.15  # %
BENCH_TITLE_LEN = 55.6
BENCH_HOURS_UTC = set(range(18, 24))  # 23:30-05:29 IST (US prime)


def iso_dur_sec(d):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    if not m:
        return 0
    return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)


def get_yt():
    tj = json.load(open(LOCAL_TOKEN_JSON))
    creds = Credentials(
        token=None,
        refresh_token=tj["refresh_token"],
        token_uri=tj.get("token_uri", "https://oauth2.googleapis.com/token"),
        client_id=tj["client_id"],
        client_secret=tj["client_secret"],
        scopes=tj["scopes"],
    )
    return build("youtube", "v3", credentials=creds)


def main():
    yt = get_yt()
    ch = yt.channels().list(mine=True, part="snippet,statistics,contentDetails").execute()["items"][0]
    st_ch = ch["statistics"]
    print(f"=== {ch['snippet']['title']} ({ch['id']}) ===")
    print(f"Subs: {st_ch.get('subscriberCount')} | Views: {st_ch.get('viewCount')} | Videos: {st_ch.get('videoCount')}\n")

    manifest = json.load(open(MANIFEST_FILE))
    meta_by_id = {e["youtube_id"]: e for e in manifest.get("schedule", []) if e.get("youtube_id")}

    pl_id = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    vids = []
    tok = None
    while True:
        r = yt.playlistItems().list(playlistId=pl_id, part="snippet", maxResults=50, pageToken=tok).execute()
        vids.extend(i["snippet"]["resourceId"]["videoId"] for i in r.get("items", []))
        tok = r.get("nextPageToken")
        if not tok:
            break

    if not vids:
        print("No videos uploaded yet. Run publish_idel.py first, then re-run analyze_idel.py after 12-24h.")
        return

    items = []
    for i in range(0, len(vids), 50):
        vr = yt.videos().list(id=",".join(vids[i:i + 50]), part="snippet,statistics,contentDetails,status").execute()
        items.extend(vr.get("items", []))

    rows = []
    for v in items:
        s = v["snippet"]
        st = v["statistics"]
        views = int(st.get("viewCount", 0))
        likes = int(st.get("likeCount", 0))
        comments = int(st.get("commentCount", 0))
        dur = iso_dur_sec(v["contentDetails"]["duration"])
        pub = s["publishedAt"]
        hr_utc = int(pub[11:13])
        me = meta_by_id.get(v["id"], {})
        rows.append({
            "id": v["id"],
            "title": s["title"],
            "views": views,
            "likes": likes,
            "comments": comments,
            "like_rate": (likes / views * 100) if views else 0.0,
            "dur": dur,
            "pub": pub[:16].replace("T", " "),
            "hr_utc": hr_utc,
            "privacy": v["status"]["privacyStatus"],
            "source": me.get("source_account", "?"),
            "ig_views": me.get("ig_views", "?"),
            "tags_n": len(s.get("tags", [])),
            "lang": s.get("defaultAudioLanguage"),
        })

    rows.sort(key=lambda x: -x["views"])
    print("Rank | Views  | Like% | Cmt | Dur | HourUTC | Source          | IG Views | Title")
    print("-" * 105)
    for i, r in enumerate(rows, 1):
        print(
            f"{i:4d} | {r['views']:6,d} | {r['like_rate']:4.2f}% | {r['comments']:3d} | "
            f"{r['dur']:3d}s | {r['hr_utc']:2d}:00   | {r['source']:15s} | {r['ig_views']:>8s} | {r['title'][:45]}"
        )

    # Diagnostic & improvement recommendations
    print("\n=== DIAGNOSTICS & IMPROVEMENTS ===")
    issues = []
    titles = Counter(r["title"].lower().strip() for r in rows)
    dups = [t for t, c in titles.items() if c > 1]
    if dups:
        issues.append(f"DUPLICATE TITLES FOUND ({len(dups)}): {dups[:3]} — rename immediately to avoid spam suppression.")
    zero_v = [r for r in rows if r["views"] == 0]
    if len(zero_v) >= 3:
        issues.append(f"{len(zero_v)}/{len(rows)} videos at 0 views — pause uploads, inspect hooks/retention/account status.")
    bad_dur = [r for r in rows if not (BENCH_DUR_MIN <= r["dur"] <= BENCH_DUR_MAX)]
    if bad_dur:
        issues.append(f"{len(bad_dur)} videos outside winning {BENCH_DUR_MIN}-{BENCH_DUR_MAX}s window.")
    bad_hr = [r for r in rows if r["hr_utc"] not in BENCH_HOURS_UTC]
    if bad_hr:
        issues.append(f"{len(bad_hr)} videos published outside US prime window (18:00-23:59 UTC / 23:30-05:29 IST).")
    seeded = [r for r in rows if r["views"] >= 100]
    if seeded:
        avg_lr = sum(r["like_rate"] for r in seeded) / len(seeded)
        if avg_lr < BENCH_LIKE_RATE:
            issues.append(f"Avg like rate {avg_lr:.2f}% is below ROBLOX OING winner benchmark ({BENCH_LIKE_RATE:.2f}%) — tighten first 3s hook & twist ending.")
        else:
            print(f"OK: Avg like rate {avg_lr:.2f}% beats benchmark ({BENCH_LIKE_RATE:.2f}%).")
    bad_lang = [r for r in rows if r["lang"] != "en-US"]
    if bad_lang:
        issues.append(f"{len(bad_lang)} videos missing en-US defaultAudioLanguage.")
    if not issues:
        print("All SEO & performance checks look healthy vs ROBLOX OING benchmarks!")
    else:
        for item in issues:
            print(f"- [FIX] {item}")


if __name__ == "__main__":
    main()
