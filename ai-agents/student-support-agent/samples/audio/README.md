# Sample voice inputs

These files let you test the voice pipeline without a microphone. The default
`sidecar` transcriber reads `<name>.wav.txt` instead of the audio file, so the
`.wav` file does not need to exist:

```bash
python -m support_agent voice --student BIT2023CS045 samples/audio/attendance_question.wav
python -m support_agent voice --student BIT2023CS045 samples/audio/noisy_question.wav
```

A first line such as `confidence: 0.31` sets the transcript's confidence.

For real speech, record a `.wav` file and run with `--stt whisper` (needs
`pip install -e ".[voice]"`).
