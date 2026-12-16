"""board_router - a ~1,000,000-parameter neural network, written from scratch with NumPy.

Task: read a short request (English or French) and decide what the hologram board should do:
present / add_card / make3d / explode / assemble / clear / reset / chat (do nothing on the board).

Usage (from ~/OpenJarvis):
    uv run python neurons/board_router.py train
    uv run python neurons/board_router.py predict "make me a 3d castle"
    uv run python neurons/board_router.py chat      # type requests, see predictions
"""

from __future__ import annotations

import os
import random
import sys
import zlib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
WEIGHTS = os.path.join(HERE, "board_router.npz")
CLASSES = ["present", "add_card", "make3d", "explode", "assemble", "clear", "reset", "chat"]
F, H1, H2 = 2048, 416, 400          # input features, hidden layer sizes  -> about 1.0M weights
C = len(CLASSES)

# ----------------------------------------------------------------------- data
NOUNS = ["house", "rocket", "robot", "tree", "car", "castle", "spaceship", "tower", "bridge", "boat",
         "airplane", "dog", "city", "lighthouse", "windmill", "train", "snowman", "satellite", "truck", "pyramid"]
NOUNS_FR = ["maison", "fusée", "robot", "arbre", "voiture", "château", "vaisseau", "tour", "pont", "bateau"]
TOPICS = ["my plan for today", "the study schedule", "a list of project ideas", "the shopping list", "my goals for the week",
          "the steps to learn python", "the meeting agenda", "a summary of this idea", "the budget", "my to-do list",
          "the pros and cons", "the project roadmap", "mon plan de la journée", "la liste des courses", "mes objectifs"]
NOTES = ["call mom at 5", "buy batteries", "finish the essay", "drink water", "email the teacher", "back up the project",
         "appeler maman", "acheter du pain", "finir le rapport", "test the new model"]
CHAT = ["what's the weather like", "how are you", "tell me a joke", "explain how neurons learn", "what time is it",
        "help me with my homework", "who made you", "write an email to my teacher", "what is python", "translate hello to spanish",
        "comment ça va", "raconte-moi une blague", "c'est quoi un réseau de neurones", "quelle heure est-il",
        "give me advice for my exam", "what is the capital of france", "how do i fix this error", "thanks, that was great",
        "can you explain recursion", "summarize this paragraph for me", "what should i eat tonight", "merci beaucoup",
        "how does gradient descent work", "write a poem about the sea", "what's two plus two", "bonjour jarvis", "hello", "good morning"]
CHAT_T = ["what is a {n}", "how does a {n} work", "tell me a fact about a {n}", "why is a {n} shaped like that",
          "qu'est-ce qu'un {f}", "comment fonctionne un {f}", "who invented the {n}", "how much does a {n} cost"]

# (templates, filler-kind). The last two templates of each class are HELD OUT for the fair test.
SPEC = {
    "present": (["put {t} on the board", "show me {t}", "display {t}", "write {t} on the screen", "give me {t} as a panel",
                 "pull up {t}", "montre-moi {t}", "affiche {t} sur le tableau", "mets {t} sur l'écran",
                 "i want to see {t} up there", "can you lay out {t} for me"], "t"),
    "add_card": (["add a note: {c}", "make a card that says {c}", "remind me about {c} on a card", "pin {c}", "note {c}",
                  "ajoute une note {c}", "épingle {c}", "stick a card on the board: {c}", "jot down {c}"], "c"),
    "make3d": (["make me a 3d {n}", "build a {n} in 3d", "draw a {n}", "create a 3d model of a {n}", "i want to see a {n} in 3d",
                "can you make a {n} hologram", "fais-moi un {f} en 3d", "construis un {f}", "dessine un {f} en 3d",
                "show me a {n} in 3d", "i'd like a 3d {n}", "generate a {n}", "sketch a {n} in 3d", "design a {n}",
                "fais un {f} en 3d", "i need a 3d {n}", "make a {n}",
                "model a {n} for me", "let's build a {n}"], "n"),
    "explode": (["explode it", "pull it apart", "blow it up", "break it into parts", "show the parts", "separate the pieces",
                 "explose-le", "sépare les pièces", "démonte-le", "take it apart", "show me the inside parts"], None),
    "assemble": (["put it back together", "rebuild it", "assemble it", "reassemble", "put the pieces back", "remonte-le",
                  "rassemble les pièces", "reconstruis-le", "put it together again", "fuse the parts back", "regroupe les pièces",
                  "recompose it", "bring the pieces together", "make it whole again",
                  "snap it back together", "close it up again"], None),
    "clear": (["clear the board", "wipe everything", "remove everything", "clean the screen", "get rid of all of it",
               "delete everything on the board", "efface tout", "nettoie l'écran", "vide le tableau",
               "erase it all", "empty the board", "remove all the cards", "start over with nothing on screen",
               "vide l'écran", "supprime tout", "clear everything", "wipe the board clean",
               "start with a blank board", "wipe it all away"], None),
    "reset": (["reset the ring", "center the ring", "bring the ring back", "reset the stage", "put the ring in the middle",
               "remets l'anneau au centre", "réinitialise la scène", "ring to the center", "bring back the ring"], None),
}


def _fill(tpl, rng):
    return tpl.format(n=rng.choice(NOUNS), f=rng.choice(NOUNS_FR), t=rng.choice(TOPICS), c=rng.choice(NOTES))


def _noise(s, rng):
    s = list(s)
    if len(s) > 4 and rng.random() < 0.25:
        i = rng.randrange(len(s) - 1)
        s[i], s[i + 1] = s[i + 1], s[i]
    if len(s) > 4 and rng.random() < 0.15:
        del s[rng.randrange(len(s))]
    out = "".join(s)
    if rng.random() < 0.3:
        out = out.capitalize()
    if rng.random() < 0.2:
        out += rng.choice(["", "?", "!", " please", " s'il te plaît", " now", " jarvis"])
    return out


def make_data(n_per_class=420, seed=0):
    rng = random.Random(seed)
    train, held = [], []
    for ci, name in enumerate(CLASSES):
        if name == "chat":
            seen = CHAT[:-5] ; unseen = CHAT[-5:]
            tmpl_seen, tmpl_unseen = CHAT_T[:-2], CHAT_T[-2:]
            for _ in range(n_per_class):
                if rng.random() < 0.55:
                    s = _fill(rng.choice(tmpl_seen), rng)
                else:
                    s = rng.choice(seen)
                train.append((_noise(s, rng), ci))
            for _ in range(n_per_class // 4):
                s = _fill(rng.choice(tmpl_unseen), rng) if rng.random() < 0.5 else rng.choice(unseen)
                held.append((_noise(s, rng), ci))
            continue
        tmpls, _kind = SPEC[name]
        cut = len(tmpls) - 2
        for _ in range(n_per_class):
            train.append((_noise(_fill(rng.choice(tmpls[:cut]), rng), rng), ci))
        for _ in range(n_per_class // 4):
            held.append((_noise(_fill(rng.choice(tmpls[cut:]), rng), rng), ci))
    rng.shuffle(train); rng.shuffle(held)
    return train, held


# ------------------------------------------------------------------- features
def featurize(texts):
    X = np.zeros((len(texts), F), dtype=np.float32)
    for r, t in enumerate(texts):
        s = " " + t.lower().strip() + " "
        for n in (2, 3, 4, 5):
            for i in range(len(s) - n + 1):
                X[r, zlib.crc32(s[i:i + n].encode()) % F] = 1.0
        nrm = np.sqrt(X[r].sum()) or 1.0
        X[r] /= nrm
    return X


# -------------------------------------------------------------------- network
class Net:
    def __init__(self, rng=None):
        rng = rng or np.random.default_rng(0)
        he = lambda i, o: (rng.standard_normal((i, o)) * np.sqrt(2.0 / i)).astype(np.float32)
        self.P = {"W1": he(F, H1), "b1": np.zeros(H1, np.float32), "W2": he(H1, H2), "b2": np.zeros(H2, np.float32),
                  "W3": he(H2, C), "b3": np.zeros(C, np.float32)}

    def count(self):
        return int(sum(v.size for v in self.P.values()))

    def forward(self, X, drop=0.0, rng=None):
        P = self.P
        a1 = np.maximum(X @ P["W1"] + P["b1"], 0)
        mask = None
        if drop > 0:
            mask = (rng.random(a1.shape) > drop).astype(np.float32) / (1 - drop)
            a1 = a1 * mask
        a2 = np.maximum(a1 @ P["W2"] + P["b2"], 0)
        z = a2 @ P["W3"] + P["b3"]
        z -= z.max(1, keepdims=True)
        e = np.exp(z)
        return e / e.sum(1, keepdims=True), (X, a1, a2, mask)

    def backward(self, probs, y, cache):
        X, a1, a2, mask = cache
        P = self.P
        N = len(y)
        d3 = probs.copy(); d3[np.arange(N), y] -= 1; d3 /= N
        g = {"W3": a2.T @ d3, "b3": d3.sum(0)}
        d2 = (d3 @ P["W3"].T) * (a2 > 0)
        g["W2"], g["b2"] = a1.T @ d2, d2.sum(0)
        d1 = d2 @ P["W2"].T
        if mask is not None:
            d1 = d1 * mask
        d1 = d1 * (a1 > 0)
        g["W1"], g["b1"] = X.T @ d1, d1.sum(0)
        return g

    def predict(self, X):
        return self.forward(X)[0]

    def save(self, path=WEIGHTS):
        np.savez_compressed(path, **self.P)

    @classmethod
    def load(cls, path=WEIGHTS):
        n = cls()
        data = np.load(path)
        n.P = {k: data[k] for k in n.P}
        return n


def train(epochs=30, lr=0.003, batch=64, seed=0):
    train_set, held = make_data(seed=seed)
    Xtr = featurize([t for t, _ in train_set]); ytr = np.array([c for _, c in train_set])
    Xho = featurize([t for t, _ in held]); yho = np.array([c for _, c in held])
    net = Net(np.random.default_rng(seed))
    rng = np.random.default_rng(seed + 1)
    m = {k: np.zeros_like(v) for k, v in net.P.items()}
    v = {k: np.zeros_like(x) for k, x in net.P.items()}
    t = 0
    print(f"Network: {net.count():,} trainable weights ({F} -> {H1} -> {H2} -> {C})")
    print(f"Training sentences: {len(ytr)}   |   held-out test (unseen phrasings): {len(yho)}")
    for ep in range(1, epochs + 1):
        order = rng.permutation(len(ytr))
        loss_sum = 0.0
        for s in range(0, len(order), batch):
            idx = order[s:s + batch]
            probs, cache = net.forward(Xtr[idx], drop=0.2, rng=rng)
            loss_sum += -np.log(probs[np.arange(len(idx)), ytr[idx]] + 1e-9).sum()
            g = net.backward(probs, ytr[idx], cache)
            t += 1
            for k in net.P:
                m[k] = 0.9 * m[k] + 0.1 * g[k]
                v[k] = 0.999 * v[k] + 0.001 * g[k] ** 2
                mh = m[k] / (1 - 0.9 ** t); vh = v[k] / (1 - 0.999 ** t)
                net.P[k] -= lr * mh / (np.sqrt(vh) + 1e-8)
        if ep % 5 == 0 or ep == 1:
            tr = (net.predict(Xtr).argmax(1) == ytr).mean()
            ho = (net.predict(Xho).argmax(1) == yho).mean()
            print(f"epoch {ep:2d}  loss {loss_sum / len(ytr):.3f}  train acc {tr:.1%}  held-out acc {ho:.1%}")
    pred = net.predict(Xho).argmax(1)
    print("\nHeld-out accuracy by class:")
    for ci, name in enumerate(CLASSES):
        sel = yho == ci
        print(f"  {name:9s} {(pred[sel] == ci).mean():6.1%}  ({sel.sum()} sentences)")
    net.save()
    print(f"\nSaved weights to {WEIGHTS}")
    return net


def classify(net, text):
    p = net.predict(featurize([text]))[0]
    order = np.argsort(-p)
    return [(CLASSES[i], float(p[i])) for i in order[:3]]


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "train"
    if cmd == "train":
        train()
    elif cmd == "predict":
        net = Net.load()
        for name, p in classify(net, " ".join(sys.argv[2:])):
            print(f"{name:9s} {p:6.1%}")
    elif cmd == "chat":
        net = Net.load()
        print("Type a request (blank line to quit).")
        while True:
            try:
                line = input("> ").strip()
            except EOFError:
                break
            if not line:
                break
            print("   " + "   ".join(f"{n} {p:.0%}" for n, p in classify(net, line)))
