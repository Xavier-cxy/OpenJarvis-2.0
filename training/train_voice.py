"""Fine-tune Whisper Small on generated Mac speech, without microphone or network access."""
import argparse
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import wave

import numpy as np
import torch
import torch.nn.functional as F
import whisper
from whisper.tokenizer import get_tokenizer

CHECKSUM = "9ecf779972d90ba49c06d968637d720dd632c55bbf19d441fb42bf17a411e794"
TRAIN = ["Open my daily briefing.", "Show the garden project.", "Read the light sensor.",
         "Open the spatial workspace.", "Label the mint plants.", "Show the next lesson."]
TEST = ["Open the garden briefing.", "Show the next project.", "Read the garden sensor."]


def recording(text, destination, rate):
    subprocess.run(["/usr/bin/say","--file-format=WAVE","--data-format=LEI16@16000",
                    "-r",str(rate),"-o",str(destination),text],check=True)
    with wave.open(str(destination)) as f:
        samples=np.frombuffer(f.readframes(f.getnframes()),dtype="<i2").astype(np.float32)/32768
    return torch.from_numpy(samples)


def metrics(model, examples):
    model.eval()
    results = []
    with torch.inference_mode():
        for audio, text in examples:
            decoded = model.transcribe(audio,language="en",fp16=False,temperature=0,
                                       condition_on_previous_text=False)["text"].strip()
            results.append({"expected":text,"decoded":decoded})
    norm=lambda s:" ".join("".join(c for c in s.lower() if c.isalnum() or c.isspace()).split())
    return {"exact":sum(norm(r["expected"])==norm(r["decoded"]) for r in results),"samples":results}


def main(base, destination):
    digest=hashlib.sha256()
    with base.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            digest.update(chunk)
    if digest.hexdigest()!=CHECKSUM:
        raise ValueError("Base checkpoint checksum mismatch")
    torch.manual_seed(42)
    torch.set_num_threads(3)
    model=whisper.load_model(str(base),device="cpu").float()
    tokenizer=get_tokenizer(True,language="en",task="transcribe")
    count=sum(p.numel() for p in model.parameters() if p.requires_grad)
    assert count>=200_000_000
    print(f"{count:,} trainable speech parameters",flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"speech.wav"
        test=[(recording(t,path,164),t) for t in TEST]
        before=metrics(model,test)
        print("Held out before:",before["exact"],flush=True)
        optimizer=torch.optim.SGD(model.parameters(),lr=0.0001,foreach=False)
        losses=[]
        for i,text in enumerate(TRAIN):
            audio=recording(text,path,185)
            mel=whisper.log_mel_spectrogram(F.pad(audio,(0,3200))).unsqueeze(0)
            # Train on actual speech frames; restore the full positional buffer for standard inference.
            position=model.encoder.positional_embedding
            model.encoder.positional_embedding=position[:(mel.shape[-1]+1)//2]
            try:
                model.train()
                prefix=list(tokenizer.sot_sequence_including_notimestamps)
                ids=torch.tensor([prefix+tokenizer.encode(" "+text)+[tokenizer.eot]])
                logits=model(mel,ids[:,:-1])
                loss=F.cross_entropy(logits[:,len(prefix)-1:].reshape(-1,logits.size(-1)),ids[:,len(prefix):].reshape(-1))
                optimizer.zero_grad(set_to_none=True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(),1.0)
                optimizer.step()
                losses.append(loss.item())
                print("step",i+1,"loss",round(loss.item(),4),flush=True)
            finally:
                model.encoder.positional_embedding=position
        optimizer.zero_grad(set_to_none=True)
        after=metrics(model,test)
        destination.mkdir(parents=True,exist_ok=True)
        report={"base_sha256":CHECKSUM,"trainable_parameters":count,"training_examples":TRAIN,
                "losses":losses,"before":before,"after":after}
        with tempfile.NamedTemporaryFile(dir=destination,delete=False) as f:
            torch.save({"dims":asdict(model.dims),"model_state_dict":model.state_dict()},f)
        os.replace(f.name,destination/"voice-small.pt")
        (destination/"voice-metrics.json").write_text(json.dumps(report,indent=2)+"\n")
        print("Held out after:",after["exact"],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    main(args.base,args.output)
