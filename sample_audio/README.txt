Put audio files you want to compare here (.wav / .mp3 / .flac / .m4a / .ogg / .aac / .opus).

Usage:
  1. Recommended: Double-click `VoiceEvalLab.exe` (Windows) or `VoiceEvalLab.app` (macOS),
     then drag-and-drop audio files directly into the desktop app.
  2. CLI quick folder mode: Drop files into `sample_audio/` (optional: name the original
     reference voice `source.wav` / `src.mp3`, add optional `text.txt` and `hotwords.txt`),
     then run `python run_easy.py`.

Note: Audio files inside `sample_audio/` are ignored by Git (`.gitignore`) and stay strictly local.
