# Speech model

`voice-small.pt` (~922 MB) is generated locally by `training/train_voice.py` and is **not committed** — it exceeds GitHub's 100 MB file limit. `voice-metrics.json` records the exact training result and is committed.

To regenerate it on this Mac:

```sh
~/OpenJarvis/.venv/bin/python training/train_voice.py <path-to-whisper-small.pt> models/speech
```

The base Whisper Small weights must be obtained separately; no pretrained weights or API keys are stored in this repository. Voice features fall back to the configured OpenJarvis speech engine when the local model is absent.
