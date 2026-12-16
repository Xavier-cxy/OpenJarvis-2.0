# Experimental speech model (not bundled)

`voice-small.pt` (~922 MB) is a local fine-tuning experiment built by `training/train_voice.py`. It is **not committed**: it exceeds GitHub's 100 MB file limit and the metrics in `voice-metrics.json` show no measured gain over the bundled Whisper tiny model.

The shipped voice pipeline uses [`../voice/tiny.pt`](../voice/README.md) instead. To regenerate the experiment locally:

```sh
~/OpenJarvis/.venv/bin/python training/train_voice.py <path-to-whisper-small.pt> models/speech
```

No API keys or pretrained weights are stored in this repository.
