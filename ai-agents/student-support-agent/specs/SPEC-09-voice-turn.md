# SPEC-09: Robust voice turns

| | |
|---|---|
| Type | Feature |
| Level | Medium |
| Area | Voice AI (STT and TTS) |
| Tests | `tests/test_spec_09_voice.py` |
| Start in | `voice/pipeline.py`, `voice/stt.py`, `voice/tts.py` |

## Problem

The voice pipeline passes whatever speech-to-text returns straight to the agent,
then reads the text reply aloud, markdown and citation ids included ("open
square bracket academic underscore regulations hash..."). Background noise
produces nonsense queries, and any audio error crashes the session.

Try it offline with the sidecar transcripts in `samples/audio/`:

```bash
python -m support_agent voice --student BIT2023CS045 samples/audio/attendance_question.wav
```

## Required behaviour

**`to_speakable(text, source_titles, max_words=60)`**

1. Remove markdown: heading marks, bullet and number markers, `**`, `__`, `*`
   and backticks. Each line becomes a sentence; add a full stop to a line that
   does not end with `.`, `!`, `?` or `:`.
2. Links `[text](url)` keep only `text`.
3. A citation `[source#section:n]` becomes `, according to the <title>` using
   `source_titles`, or is removed if the source is unknown.
4. If the result is longer than `max_words`, keep as many whole sentences as
   fit, then add `I've put the full details in the text reply.` Shorter
   replies are returned without that note.

**`VoiceSession.handle_audio`**

5. If transcription raises, return status `stt_error` and speak `STT_ERROR_REPLY`.
6. If the transcript is empty or its confidence is below `min_confidence`, do
   **not** call the agent. Speak `REPROMPT_REPLY` (status `reprompt`). The
   second unheard turn in a row speaks `FALLBACK_TO_TEXT_REPLY` (status
   `fallback_to_text`). A successful turn resets the count.
7. Otherwise pass the transcript to `agent.run_turn` and speak
   `to_speakable(reply)`. The status is the agent's status. `reply_text` keeps
   the full text reply.
8. If speech synthesis raises, return status `tts_error` with `audio_path=None`.
   The text reply is still returned.
9. Approvals work by voice: *"yes go ahead"* and *"no thanks"* go through the
   same approval logic as text.

## Acceptance criteria

- All tests in `test_spec_09_voice.py` pass.
- Run at least one real spoken query, using Whisper or the browser Web Speech
  API for STT and edge-tts or pyttsx3 for TTS, and save its trace in `logs/`.
