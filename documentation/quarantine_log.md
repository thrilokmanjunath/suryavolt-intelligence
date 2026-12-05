# Validation and quarantine log

Rows read: 5,658,105. Rows kept: 5,650,711. Rows removed: 7,394. Nothing was interpolated.

| Rule | Rows | Action |
|---|---|---|
| Rows out of time order (late uploads) | 14 | sorted; no rows changed |
| Clock reset (rows stamped 2000-01-01) inside a contiguous run | 240 | SV-0054: re-anchored to 2025-10-19 09:40:00 .. 2025-10-20 05:35:00 |
| Timestamps outside the study window, not recoverable | 0 | quarantined |
| Exact duplicate rows | 7,386 | dropped |
| Same timestamp, different readings | 8 | kept first reading in file order, others quarantined |
| Impossible state of charge (e.g. 255 %) | 86 | value blanked, row kept |
| Impossible battery temperature (e.g. -40 °C) | 113 | value blanked, row kept |
| Undocumented fw 1.x error codes (17, 33) | 235 | kept as RAW_n; never mapped to a meaning |

Privacy: No installation coordinates (area names only); No raw 5-minute telemetry (daily aggregates only); No customer names or contact details exist in the source data; Device identifiers are fleet IDs, not customer identity.
