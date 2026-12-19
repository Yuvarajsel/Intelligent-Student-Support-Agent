# SPEC-02: Chunks lose and mislabel policy text

| | |
|---|---|
| Type | Bug |
| Level | Medium |
| Area | RAG |
| Tests | `tests/test_spec_02_chunking.py` |
| Start in | `rag/chunker.py` |

## Problem

Three reports from testing:

- Asking *"When is my hall ticket released after I pay?"* never finds the Fee
  Policy section on hall ticket withholding, although the text is in
  `data/documents/fee_policy.md`.
- Answers cite the wrong section, for example a condonation rule cited as
  *Examination Eligibility*.
- Some retrieved passages start in the middle of a word.

Try `python -m support_agent search "hall ticket withheld fee dues"` to see it.

## Required behaviour

1. No text is lost: every sentence under every heading appears in at least one chunk.
2. A chunk **must** contain text from exactly one section (one heading), and its
   `section` **must** be that heading. Text under the document title (`# ...`)
   counts as its own section.
3. Chunk ids keep the form `<source>#<slugify(section)>:<n>`, where `n` counts
   from 0 within each section.
4. A chunk is at most `max_chars` characters. Chunks end at sentence boundaries
   (use `rag.text.split_sentences`). Only a single sentence longer than
   `max_chars` may be split, between words.
5. Overlap: a chunk that follows another chunk of the same section **must**
   begin with the previous chunk's last whole sentences, up to `overlap`
   characters in total. If the last sentence alone is longer than `overlap`,
   there is no overlap. Overlap never crosses into another section, and every
   chunk must contain at least one new sentence.

## Acceptance criteria

- All tests in `test_spec_02_chunking.py` pass.
- The `search` command above returns `fee_policy#5-hall-ticket-withholding:0`.
- `DESIGN.md` explains your chunk size and overlap choice for these documents.
