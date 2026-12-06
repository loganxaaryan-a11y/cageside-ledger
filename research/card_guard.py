"""Fail-closed comparison of a saved UFC card against a sourced observation.

This is a guard, not a UFC scraper or prediction publisher. Supply a reviewed
JSON observation whose bouts are in official top-to-bottom card order. Do not
treat an arbitrary JSON file or URL string as independently verified evidence.
"""
import argparse
import csv
import json
import re
import sys
import unicodedata
from pathlib import Path


def key(name):
    ascii_name = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", ascii_name.lower())


def pairing(row):
    a, b = (row.get("fighter_a") or "").strip(), (row.get("fighter_b") or "").strip()
    if not a or not b or key(a) == key(b):
        raise ValueError("Missing, duplicate or invalid fighters in a pairing")
    return tuple(sorted((key(a), key(b))))


def validated(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("Empty or missing card; refusing to interpret as cancellations")
    pairs = {}
    for position, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError("Every bout must be an object")
        pair = pairing(row)
        if pair in pairs:
            raise ValueError("Duplicate pairing in card")
        rounds = str(row.get("scheduled_rounds") or "").strip()
        if rounds not in ("", "3", "5"):
            raise ValueError("Unknown scheduled rounds for bout " + str(position))
        pairs[pair] = (position, row)
    return pairs


def compare(saved, observation):
    if not isinstance(observation, dict) or not observation.get("event_id"):
        raise ValueError("Observation requires an explicit event_id")
    if not observation.get("observed_at") or not observation.get("source_url"):
        raise ValueError("Observation requires timestamp and evidence URL")
    if not observation.get("first_bout_at"):
        raise ValueError("Observation requires first_bout_at")
    before = validated(saved)
    after = validated(observation.get("bouts"))
    removed = [
        {"fighters": [r["fighter_a"], r["fighter_b"]], "old_position": pos}
        for pair, (pos, r) in before.items() if pair not in after
    ]
    added = [
        {"fighters": [r["fighter_a"], r["fighter_b"]], "new_position": pos}
        for pair, (pos, r) in after.items() if pair not in before
    ]
    moved, rounds = [], []
    for pair in before.keys() & after.keys():
        old_pos, old = before[pair]
        new_pos, new = after[pair]
        names = [old["fighter_a"], old["fighter_b"]]
        if old_pos != new_pos:
            moved.append({"fighters": names, "old_position": old_pos, "new_position": new_pos})
        old_rounds = str(old.get("scheduled_rounds") or "").strip()
        new_rounds = str(new.get("scheduled_rounds") or "").strip()
        if not old_rounds or not new_rounds or old_rounds != new_rounds:
            rounds.append({"fighters": names, "saved": old_rounds or None,
                           "observed": new_rounds or None})
    moved.sort(key=lambda item: item["new_position"])
    rounds.sort(key=lambda item: item["fighters"])
    # Pair deletion alone is NOT evidence of cancellation or replacement.
    conflict = bool(removed or added or moved or rounds)
    return {
        "event_id": observation["event_id"],
        "observed_at": observation["observed_at"],
        "source_url": observation["source_url"],
        "saved_count": len(before),
        "observed_count": len(after),
        "retained": len(before.keys() & after.keys()),
        "added": added,
        "removed_unconfirmed": removed,
        "order_changes": moved,
        "rounds_to_verify": rounds,
        "status": "review_required" if conflict else "pairings_match",
        "publishable": False,  # This guard NEVER authorizes a forecast or deployment.
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--saved", default="research/card.csv")
    parser.add_argument("--observation", required=True,
                        help="Reviewed JSON; must include event_id, source_url, observed_at, "
                             "first_bout_at and ordered bouts")
    parser.add_argument("--report", help="Optional output JSON file")
    args = parser.parse_args()
    try:
        with open(args.saved, newline="", encoding="utf-8-sig") as handle:
            saved = list(csv.DictReader(handle))
        obs = json.loads(Path(args.observation).read_text(encoding="utf-8"))
        report = compare(saved, obs)
        rendered = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
        if args.report:
            Path(args.report).write_text(rendered, encoding="utf-8")
        print(rendered, end="")
        return 0 if report["status"] == "pairings_match" else 2
    except (ValueError, KeyError, OSError, json.JSONDecodeError) as exc:
        print("Card verification failed (no update permitted): " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
