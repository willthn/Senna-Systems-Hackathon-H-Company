# Call audio

One folder per call with its script.json. Drop 01.mp3, 02.mp3... in turn order for turns that have an "audio" field ("controller" turns have no file: the presenter speaks live, and the radio filter is applied by the front-end).

Voices are generated with ElevenLabs **Eleven v4** via the text-to-dialogue API (English); the voice of each character is set in voices.json. Post-processing with ffmpeg: silence trim, per-character atempo from voices.json (1.15, Senna 1.10), loudnorm -16 LUFS, mono 44.1 kHz 128 kbps.

Prereqs: `brew install ffmpeg` and `audio/.env` with `ELEVENLABS_API_KEY` and `GLADIA_API_KEY` (never committed).

Commands: `python3 audio/voices.py generate` (final mp3s), `tempo` (tempo comparison), `compare` (model/voice comparison), `verify` (Gladia transcription check), `listen` (local listening page in `audio/_compare/`), `record` (controller voice, local only — `record --mic 2` selects the MacBook Pro mic). Working files live in `audio/_compare/`, `audio/_raw/` and `audio/_controller/` (all gitignored).

`audio/gladia.json` holds the Gladia transcription rules shared with the live controller session (W4, solaria-1 model). `python3 audio/voices.py record` records the controller's voice locally into `audio/_controller/` (never committed).
