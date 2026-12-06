"""AniList ids from Wikidata's "AniList manga ID" (P8731), under the strict check (stage 8a, after --spread).

    python3 export/wikidata_anilist.py <artifact> <pipeline db> [--dry-run]

Design: docs/superpowers/specs/2026-12-04-catalogue-upkeep-design.md, Part 3 and "Decided 2026-12-06" (the
opentome-upkeep-live debate). Only for a work with no AniList id on any line; only its main lines with no id and
no unbind pin; never replaces an id. A line binds only when every rule in judge() passes.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from resolve_anilist import key  # noqa: E402

FORMAT_OF = {"manga": "MANGA", "manhwa": "MANGA", "manhua": "MANGA", "light_novel": "NOVEL", "novel": "NOVEL"}


def _anilist_titles(m):
    t = m.get("title") or {}
    return {key(x) for x in [t.get("romaji"), t.get("english"), t.get("native")] + list(m.get("synonyms") or [])
            if x and key(x)}


def judge(work, lines, item_ids, media, taken):
    """work: {"id", "titles": [str], "year": int or None}; lines: the work's lines ({"tome_id", "name", "medium",
    "volume_count", "is_main", "anilist_id", "pinned"}); item_ids: the item's P8731 values, deprecated dropped;
    media: AniList's MANGA-type entry for the one id, or None; taken: ids another work carries or claims.
    -> [(tome_id, anilist_id or None, reason)] for each main line without an id, sorted by tome_id. Reasons:
    bound | no-id | several-ids | not-manga | taken | year | pinned | format | title | volumes."""
    offered = sorted((l for l in lines if l["is_main"] and l["anilist_id"] is None), key=lambda l: l["tome_id"])
    why = None
    if not item_ids:
        why = "no-id"
    elif len(item_ids) > 1:
        why = "several-ids"
    elif media is None:
        why = "not-manga"
    elif item_ids[0] in taken:
        why = "taken"
    else:
        start = (media.get("startDate") or {}).get("year")
        if start is None or work.get("year") is None or abs(start - work["year"]) > 1:
            why = "year"
    if why:
        return [(l["tome_id"], None, why) for l in offered]
    aid, fmt, vols = item_ids[0], media.get("format"), media.get("volumes")
    names = _anilist_titles(media)
    work_keys = {key(t) for t in work["titles"] if t and key(t)}
    largest = max((l["volume_count"] or 0 for l in lines if l["is_main"] and FORMAT_OF.get(l["medium"]) == fmt),
                  default=0)
    out = []
    for l in offered:
        if l["pinned"]:
            out.append((l["tome_id"], None, "pinned"))
        elif FORMAT_OF.get(l["medium"]) != fmt:
            out.append((l["tome_id"], None, "format"))
        elif not names & (work_keys | {key(l["name"] or "")}):
            out.append((l["tome_id"], None, "title"))
        elif vols is not None and vols != largest:
            out.append((l["tome_id"], None, "volumes"))
        else:
            out.append((l["tome_id"], aid, "bound"))
    return out
