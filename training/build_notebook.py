"""Generate a standalone Kaggle notebook with synthetic, local Jarvis data."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
rows = []
actions = {
    "explode": ("explode the model", "separate its pieces", "éclate le modèle", "Pull the hologram apart"),
    "assemble": ("assemble the model", "put its pieces back", "remonte le modèle", "Restore the disassembled model"),
    "clear": ("clear the board", "remove all the cards", "vide le tableau", "Wipe the whole stage"),
    "reset": ("reset the ring", "center the orb", "recentre l’anneau", "Return the floating circle to the middle"),
}
for action, (english, alternate, french, held_out) in actions.items():
    for phrase in (english, alternate, french):
        for pattern in ("{}", "Jarvis, {}", "Please {}", "{} now", "Could you {}?", "Can you {}?",
                        "{} for me", "{} when ready", "I want you to {}", "Quickly, {}", "S’il te plaît, {}"):
            rows.append((pattern.format(phrase), {"a": action}))
test = [(phrases[-1], {"a": action}) for action, phrases in actions.items()]
subjects = ("study plan", "science notes", "reading list", "homework", "budget", "weekly schedule",
            "plan de révision", "notes de science", "liste de lecture", "devoirs", "budget mensuel", "programme")
for task, phrases in {
    "present": ("Show a panel titled {0} with body {1}", "Affiche un panneau {0} contenant {1}"),
    "add_card": ("Create a card titled {0} saying {1}", "Ajoute une carte {0} avec le texte {1}"),
}.items():
    for title in subjects:
        for body in ("one", "two items", "meet at five", "trois étapes", "à finir demain", "lire dix pages",
                     "bring notes", "check the calendar", "vérifier les exemples"):
            target = {"a": task, "title": title, "body": body}
            rows.extend((phrase.format(title, body), target) for phrase in phrases)
    test.extend([
        (f"Use the {('large panel' if task == 'present' else 'small card')}. Header: Telescope. Text: Venus at dusk.",
         {"a": task, "title": "Telescope", "body": "Venus at dusk"}),
    ])

# Include explicit 3D primitives so the next adapter can design board parts.
for shape in ("box", "sphere", "cylinder", "cone", "pyramid", "wedge", "torus"):
    for color, hex_color in (("red", "#ff0000"), ("blue", "#0000ff"), ("green", "#00ff00")):
        for height in (1, 2, 3):
            obj = {"a": "make3d", "name": shape, "parts": [
                {"shape": shape, "size": [1, height, 1], "color": hex_color}]}
            rows.append((f"Build a {color} {shape} named {shape} of size 1 by {height} by 1.", obj))
    test.append((f"Model one blue {shape}. Name it {shape}, width 1, height 4, depth 1.",
                 {"a": "make3d", "name": shape, "parts": [
                     {"shape": shape, "size": [1, 4, 1], "color": "#0000ff"}]}))

cells = []
def code(source):
    cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
                  "source": source.splitlines(keepends=True)})

code('%pip install -q "transformers>=5.3,<6" "peft>=0.18,<1" "accelerate>=1.10,<2" "bitsandbytes>=0.48,<1"')
code(f"TRAIN_ROWS = {rows!r}\nTEST_ROWS = {test!r}")
code('''import json
from pathlib import Path
import torch
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, Trainer, TrainingArguments

assert torch.cuda.is_available(), "Enable a Kaggle GPU before running."
model_id = "Qwen/Qwen3.5-4B"
tokenizer = AutoTokenizer.from_pretrained(model_id)
model = AutoModelForCausalLM.from_pretrained(
    model_id, device_map={"": 0}, dtype=torch.float16,
    quantization_config=BitsAndBytesConfig(
        load_in_4bit=True, bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.float16, bnb_4bit_use_double_quant=True,
    ),
)
model.config.use_cache = False
model = prepare_model_for_kbit_training(model)
model = get_peft_model(model, LoraConfig(
    r=160, lora_alpha=160, target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                                         "gate_proj", "up_proj", "down_proj"],
    task_type="CAUSAL_LM",
))
trainable, total = model.get_nb_trainable_parameters()
print(f"{trainable:,} trainable adapter parameters out of {total:,}")
assert trainable > 100_000_000, "This adapter does not meet the requested parameter count."
''')
code('''SYSTEM = (
    "Translate the user request to a JSON object for the Jarvis board. "
    "Use the action key a. Actions: explode, assemble, clear, reset, present, add_card, make3d. For make3d give name and parts with shape, size, color. "
    "For present and add_card include title and body. Reply only with JSON."
)

def prompt(text):
    return tokenizer.apply_chat_template(
        [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}],
        tokenize=False, add_generation_prompt=True, enable_thinking=False,
    )

def example(row):
    text, target = row
    prefix = tokenizer.encode(prompt(text), add_special_tokens=False)
    output = tokenizer.encode(json.dumps(target, ensure_ascii=False), add_special_tokens=False)
    output += [tokenizer.eos_token_id]
    return {"input_ids": prefix + output, "labels": [-100] * len(prefix) + output}

def collate(batch):
    size = max(len(row["input_ids"]) for row in batch)
    def pad(key, value):
        return torch.tensor([row[key] + [value] * (size - len(row[key])) for row in batch])
    return {"input_ids": pad("input_ids", tokenizer.pad_token_id), "labels": pad("labels", -100),
            "attention_mask": torch.tensor([[1] * len(row["input_ids"]) +
                                            [0] * (size - len(row["input_ids"])) for row in batch])}

@torch.no_grad()
def evaluate():
    model.eval()
    valid = action = exact = generated = 0
    for text, target in TEST_ROWS:
        inputs = tokenizer(prompt(text), add_special_tokens=False, return_tensors="pt").to("cuda:0")
        output = model.generate(**inputs, max_new_tokens=100, do_sample=False)
        tokens = output[0, inputs.input_ids.shape[1]:]
        generated += len(tokens)
        try:
            result = json.loads(tokenizer.decode(tokens, skip_special_tokens=True))
        except ValueError:
            continue
        if isinstance(result, dict):
            valid += 1
            action += result.get("a") == target["a"]
            exact += result == target
    return {"examples": len(TEST_ROWS), "valid_json": valid, "correct_action": action,
            "exact_match": exact, "generated_tokens": generated}

with model.disable_adapter():
    before = evaluate()

out = Path("/kaggle/working/jarvis-lora")
trainer = Trainer(
    model=model, train_dataset=[example(row) for row in TRAIN_ROWS], data_collator=collate,
    args=TrainingArguments(output_dir=str(out / "checkpoints"), num_train_epochs=2,
                           per_device_train_batch_size=1, gradient_accumulation_steps=8,
                           learning_rate=1e-4, optim="paged_adamw_8bit", save_strategy="no",
                           logging_steps=10, report_to=[], seed=42),
)
trainer.train()
after = evaluate()
model.save_pretrained(out)
tokenizer.save_pretrained(out)
metrics = {"trainable_parameters": trainable, "training_examples": len(TRAIN_ROWS),
           "before": before, "after": after}
(out / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\\n")
print(json.dumps(metrics, indent=2))
''')
notebook = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3",
            "language": "python", "name": "python3"}}, "nbformat": 4, "nbformat_minor": 2}
(ROOT / "jarvis_kaggle.ipynb").write_text(json.dumps(notebook, ensure_ascii=False, indent=1) + "\n")
