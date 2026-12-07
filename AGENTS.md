# AGENTS.md

Instructions for coding agents working on the MEI encodings in this repository.

## Related files

For each source (e.g. `1681_Mutij`, `1700_Sherard`, `1735_Walsh`) of a sonata there can be three related MEI files:

| Role | Path pattern | Notes |
|---|---|---|
| **Part** | `MEI/Corelli_opX_noY_<source>_<Part>.mei` | Transcription of the single part as printed/copied. Single staff (`n="1"`). |
| **Score** (reference) | `MEI/synthetic_scores/Corelli_opX_noY_<source>_score.mei` (Sherard: `..._Vln2_w-score-1735Walsh.mei`) | Synthetic score. **Reference for xml:ids.** |
| **Score with system breaks** | `MEI/synthetic_scores/with_system_breaks_per_part/..._w-system-breaks-<Part>.mei` | Same score with the `sb`/`pb` of one part; measures may be split at system ends (continuation measures without `@n`, `metcon="false"`). |

Staff of the part within the scores (determine it by note alignment for new files, do not trust labels).
All scores use the standard order Violino primo = 1, Violino secondo = 2, Violoncello = 3; keep it for new files:

| Source | Part | Score staff | Score-with-breaks staff |
|---|---|---|---|
| 1681 Mutij | Vln2 | 2 | 2 |
| 1700 Sherard | Vln2 | 2 | 2 |
| 1735 Walsh | Vln2 | 2 | 2 |

**File names contain no spaces**: `Corelli_op<N>_no<N>_<year>_<source>_<part|score>[_<qualifier>].mei`
(underscores between fields, hyphens inside a field such as `w-system-breaks-Vln2`). Keep this scheme for new files.

## Rules

Whenever you create or change one of these related files, keep them in sync:

1. **xml:ids: the score (without breaks) is the reference.** Corresponding elements in the score with system
   breaks carry the *same* xml:id. Elements that exist only there (continuation measures and their
   `staff`/`layer`, `sb`, `pb`, extra `accid`) keep their own ids. An id must never denote different
   elements in two files of the same source.
2. **Missing xml:ids** are filled with the id of the matching element in the sister file (`--fill-ref`), not newly invented.
3. **Part ↔ score: reciprocal `@corresp`.** Every linkable element of the part points to its counterpart(s) in the
   score (without breaks), and the score's corresponding staff points back. Values are relative URIs,
   e.g. `synthetic_scores/Corelli_op1_no2_1681_Mutij_score.mei#n1i1qj64` (part → score)
   and `../Corelli_op1_no2_1681_Mutij_Vln2.mei#n1ka9422` (score → part). A `multiRest` points to all
   score rests it covers. Not linked: `sb`, `pb`, `annot`, `pgHead`, `rend`, header.
   **Timing:** set `@corresp` only once file paths and names are final (the links contain the paths);
   until then keep the files free of `@corresp`. Align xml:ids (rules 1–2) right away. To take links out
   again use `mei_corresp.py ... --remove`; after a rename, re-running the script drops links to files that
   no longer exist.
4. **Always dry-run first** and show the user every reported content difference (pitch, duration, rest
   encoding, ties/slurs present in only one file) **before** writing. Do not change musical content to make
   files match unless the user decides which reading is correct; ids of content-differing events at the same
   position may be aligned with `--override OLD=NEW`.
5. Preserve formatting: the scripts edit attributes textually; do not re-serialize files with an XML library.
6. After writing, verify: `xmllint --noout <files>`, no duplicate ids, no dangling `startid`/`endid`/`plist`,
   every `@corresp` reciprocal.

## Tools

Requires Python 3 with `lxml`. Run from `MEI/`:

```sh
# 1. align ids of the score with breaks to the score (dry run, then --write)
python3 ../tools/mei_align_ids.py synthetic_scores/<score>.mei synthetic_scores/with_system_breaks_per_part/<score-w-breaks>.mei [--staff-map 1=2,2=1,3=3] [--fill-ref] [--override OLD=NEW] [--write]

# 2. reciprocal @corresp between part and score (dry run, then --write); re-running replaces existing links
python3 ../tools/mei_corresp.py <part>.mei synthetic_scores/<score>.mei --part-staff 1 --score-staff <n> [--write | --remove]
```

Order: first step 1, then step 2. Both scripts report everything they could not match; read the report.
