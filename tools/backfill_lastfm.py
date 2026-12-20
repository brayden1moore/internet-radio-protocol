"""Fill in Last.fm play counts (and tags) that were missed while Last.fm
refused lookups (it started requiring Pro around Dec 1, 2026).

    LASTFM_KEY=... python3 tools/backfill_lastfm.py              # since 2026-12-01
    LASTFM_KEY=... python3 tools/backfill_lastfm.py 2026-11-28   # since another date

Run from the internet-radio-protocol folder on the server. Looks up each
song once, updates every play of it, re-files its genre category if it
had no tags before, clears the "no tags" artist cache entries saved during
the outage, and rolls the station stats up again. Stops if Last.fm errors.
"""
import sys
import time
import sqlite3
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import poll
import genres
import station_stats
from artist_tags import artist_top_tags

SINCE = sys.argv[1] if len(sys.argv) > 1 else "2026-12-01"


def main():
    if not poll.LASTFM_KEY:
        sys.exit("No LASTFM_KEY (set it in the environment, as irp-poller.service does).")
    conn = sqlite3.connect(poll.DB_PATH)
    gone = conn.execute("DELETE FROM artist_tag_cache WHERE COALESCE(tags, '') = '' AND fetched >= ?",
                        (SINCE,)).rowcount
    conn.commit()
    print(f"cleared {gone} empty artist-tag cache entries from the outage")

    songs = conn.execute(
        "SELECT artist, title, MAX(acr_genres), MAX(lf_tags) FROM plays"
        " WHERE matched = 1 AND lf_playcount IS NULL AND ts >= ?"
        " AND TRIM(COALESCE(artist, '')) != '' AND TRIM(COALESCE(title, '')) != ''"
        " GROUP BY artist, title", (SINCE,)).fetchall()
    print(f"{len(songs)} songs to look up since {SINCE}")
    found = 0
    for i, (artist, title, acr_genres, old_tags) in enumerate(songs, 1):
        lf = poll.lastfm(artist, title)
        time.sleep(0.25)
        if lf is None:
            # make sure it's "not found", not Last.fm failing again
            probe = poll.lastfm("Rodriguez", "Sugar Man")
            if probe is None:
                sys.exit(f"Last.fm stopped answering after {i} songs; nothing more changed.")
            continue
        found += 1
        tags = old_tags or (", ".join(lf["tags"][:5]) if lf["tags"] else None)
        if not tags and not acr_genres:
            tags = artist_top_tags(artist, conn, poll.LASTFM_KEY)
        category, categories = genres.resolve_row(acr_genres, tags)
        conn.execute(
            "UPDATE plays SET lf_playcount = ?, lf_listeners = ?, lf_tags = COALESCE(lf_tags, ?),"
            " category = COALESCE(category, ?), categories = COALESCE(categories, ?)"
            " WHERE matched = 1 AND lf_playcount IS NULL AND ts >= ? AND artist = ? AND title = ?",
            (lf["playcount"], lf["listeners"], tags, category, categories, SINCE, artist, title))
        if i % 50 == 0:
            conn.commit()
            print(f"  {i}/{len(songs)} ({found} found)", flush=True)
    conn.commit()
    roll = station_stats.recompute(conn)
    print(f"done: {found}/{len(songs)} songs found on Last.fm; rolled up {roll['stations']} stations")


if __name__ == "__main__":
    main()
