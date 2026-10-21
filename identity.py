"""Pure identity helpers for Alnor RF devices."""
from __future__ import annotations

from typing import Any


def deduplicate_rf_devices(
    devices: dict[int, dict[str, Any]],
    uids: list[int],
    previous_rf_map: dict[str, int],
) -> tuple[list[int], list[tuple[str, int, int]]]:
    """Keep one UID per RF address and remove stale duplicate device rows.

    The previously stored UID identifies the old binding. If the same RF
    address is now also reported at another UID, the other UID wins. Without a
    stored mapping (for example on the first setup), the last UID in the order
    reported by BRDG wins.

    Returns the filtered UID list and ``(rf_id, removed_uid, kept_uid)`` tuples.
    ``devices`` is updated in place so subsequent platform setup sees only the
    active binding.
    """
    rf_groups: dict[str, list[int]] = {}
    for candidate_uid, candidate in devices.items():
        if rf_id := candidate.get("rf_unique_id"):
            rf_groups.setdefault(str(rf_id), []).append(int(candidate_uid))

    removals: list[tuple[str, int, int]] = []
    filtered_uids = list(uids)
    for rf_id, candidate_uids in rf_groups.items():
        if len(candidate_uids) < 2:
            continue

        candidate_set = set(candidate_uids)
        ordered_candidates = [uid for uid in filtered_uids if uid in candidate_set]
        if not ordered_candidates:
            ordered_candidates = candidate_uids

        old_uid = previous_rf_map.get(rf_id)
        replacements = [uid for uid in ordered_candidates if uid != old_uid]
        keep_uid = replacements[-1] if replacements else ordered_candidates[-1]

        for stale_uid in candidate_uids:
            if stale_uid == keep_uid:
                continue
            devices.pop(stale_uid, None)
            removals.append((rf_id, stale_uid, keep_uid))

        filtered_uids = [
            uid
            for uid in filtered_uids
            if uid == keep_uid or uid not in candidate_set
        ]

    return filtered_uids, removals
