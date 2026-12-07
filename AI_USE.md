# Declaration: Use of AI tools

Parts of the work on this repository were carried out with the AI coding assistant Claude Code (Anthropic, model Claude Opus 5.5), used under the direction of the encoder:

- the Python scripts in `tools/` (`mei_align_ids.py`, `mei_corresp.py`),
- the alignment of xml:ids between the related MEI files of a source (part, score, score with system breaks),
- reciprocal `@corresp` linking between parts and scores,
- consistency checks across the files (e.g. diverging pitches, rest encodings, ties) and batch edits such as staff order and the attachment of tempo marks.

All musical and editorial decisions were made, and all results checked, by the encoder, who is solely responsible for the content. The transcriptions themselves were done manually by the author. Commits made with Claude Code are marked by a `Co-Authored-By: Claude` trailer; the software used is also documented in each MEI file (`encodingDesc/appInfo`).
