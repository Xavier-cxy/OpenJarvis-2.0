# Fine-tuning plan — small QLoRA specialists (plan only, not built)

This is a plan for future work. No adapter is trained, installed or enabled by Demo v2. Everything below uses free Kaggle GPU time and open-weight models; nothing here requires buying a service.

## What this is not

These adapters are **not from-scratch models**. They are small LoRA/QLoRA adapters on top of existing open-weight Qwen base models already used by Jarvis. The base model stays available as the fallback. An adapter is only enabled after it beats that base model on a held-out test set.

## Why

The local `training/` folder already contains notebook builders for four goals:
- `training/jarvis_kaggle.ipynb` — board and 3D command formatting on Qwen3.5-4B.
- `training/jarvis-judgment.ipynb` — consent, correction and uncertainty classification.
- `training/jarvis-planning.ipynb` — whether two tasks fit a time slot.
- `training/jarvis-specialists.ipynb` — combined specialists.
- `training/train_voice.py` — Whisper-small experiment on synthetic speech (currently blocked: `torch`/`whisper` are not in the app venv; the 922 MB checkpoint shows no measured gain and is not part of Demo v2).

## Constraints

- 8 GB Intel Mac: no local training. Training runs on free Kaggle/Colab GPUs only.
- $0 budget: no paid API tier, no paid hosted training, no cloud GPU purchase.
- Secrets stay in `~/OpenJarvis/.env`; nothing is printed or committed.
- AGPL/Apache attribution from `NOTICE` stays intact.

## Steps

1. **Dataset.** Generate 500–3,000 examples per specialist from `training/` builders. Keep a held-out set with phrasings never seen in training (English and French, typos and filler). Validate JSON targets with a script; reject invalid rows.
2. **Notebook.** Use `unsloth` + `trl` + `datasets` on a free Kaggle T4/P100. QLoRA 4-bit, rank 32 first (about 50 M trainable parameters), rank 64 only if the evaluation improves. Record `model.print_trainable_parameters()` in the notebook output.
3. **Baseline first.** Before training, run the held-out set through the **base** Qwen model and store scores: valid-JSON rate, correct-action rate, tokens used, latency.
4. **Train.** Two epochs, small batch, gradient accumulation, held-out validation each epoch. Save checkpoints, not just the final adapter.
5. **Evaluate.** Run the same held-out set through each adapter and the base. Enable only if the adapter wins on accuracy **and** uses no more tokens than the base. Report both numbers, including failures and regressions.
6. **Export.** Convert the winning adapter to GGUF and load it in Ollama on the Mac as a separate named model (for example `jarvis-board`). Keep the base available as fallback.
7. **Wire in.** Add the adapter as a selectable base model in `ui_v2/models.py` only after step 5 passes. The Jarvis profile system stays the same: name, base model, system prompt, tools, tone, memory scope.
8. **Rollback.** Keep the previous base model name in settings so one click restores it. Never remove the base model or overwrite an enabled adapter without keeping the old file.

## Gate before enabling

| Check | Required |
|---|---|
| Held-out accuracy vs base | Strictly better |
| Tokens used vs base | Equal or lower |
| Valid JSON rate | 100% on the command-formatting set |
| Hallucinated actions | Zero |
| Secrets in adapter or logs | Zero |
| Source/license of training data | Recorded |

If any row fails, the adapter stays disabled and the base remains active. No claim of "human-level", "from-scratch" or "indistinguishable" is permitted.

## Reporting

For each experiment keep a row with date, dataset size, rank, epochs, base score, adapter score, tokens and the decision. Update `BLUEPRINT-AUDIT.md` with honest numbers when a specialist is actually enabled.
