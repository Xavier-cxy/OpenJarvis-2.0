# OpenJarvis 2.0

Jarvis is a free, open-source personal AI assistant that runs on a laptop: local Qwen models with optional free Gemini/NVIDIA fallbacks, a hand-tracked hologram board, voice chat, screen understanding (LumaDeck), persistent project memory, approval-gated tasks with an emergency stop, and a desktop Command Centre.

This repository is the published Jarvis 2.0 source. The original handoff/roadmap is [JARVIS-HANDOFF.md](JARVIS-HANDOFF.md); the detailed French setup guide follows below.

## Repository layout

- `jarvis_mac.py`, `agent_task.py`, `memory.py` — launchers and local agents.
- `integrations/`, `modes/`, `routing/`, `phone/`, `training/` — Jarvis features, local routers, phone/Slack bridge, Kaggle notebooks.
- `ui_v2/` — the local web UI (API, screens, voice, comms, static assets).
- `interface/`, `packaging/`, `patches/` — Command Centre assets, native app build scripts, and documented patches for a compatible OpenJarvis/barehands checkout.
- `models/voice/tiny.pt` — bundled 72 MB Whisper tiny model for local speech-to-text; see [models/voice/README.md](models/voice/README.md).
- `components/openjarvis/` — snapshot of the custom files layered on top of upstream `open-jarvis/OpenJarvis` (fallback engine, tools, routing, frontend Command Centre, spatial viewer).
- `components/barehands/` — snapshot of the customized hologram stage (upstream: `jaredrhod/barehands`, AGPL-3.0).
- `components/jarvis-workspace/` — small local self-improvement utilities.
- `tests/` — 95 tests covering UI v2, voice, fallbacks, memory, routing and agents.

## Quick start

```sh
# 1. Install into a compatible OpenJarvis checkout (see handoff for details)
sh install-demo.sh --check
sh install-demo.sh

# 2. Run
python3 jarvis_mac.py normal          # terminal chat
python3 jarvis_mac.py holo            # hologram board
python3 jarvis_mac.py centre          # desktop Command Centre -> http://127.0.0.1:8766/centre

# 3. Verify (95 tests)
PYTHONDONTWRITEBYTECODE=1 ~/OpenJarvis/.venv/bin/python -m unittest discover -s tests -v
```

### What's included

- **Natural voice**: supported `say` prosody commands (`[[rate]]`, `[[slnc]]`) for micro-pauses and gentle rate variation, tone-based pacing, and an optional local neural backend (`JARVIS_TTS=piper` plus `JARVIS_PIPER_MODEL`). No cloud speech service.
- **Companion**: an in-browser orb and a real always-on-top desktop window (`packaging/companion_window.py`) that can drag, talk, listen and click (with approval).
- **Text and call**: verified contacts with per-action approval; iMessage send/read and FaceTime initiation via macOS automation (no API key, $0).
- **Agents**: four role-based agents (scout, builder, critic, operator) with explicit permission lists. "Ask the team" runs them against the local model and adds a critic review; consequential actions always require approval.
- **UI**: a Grok-style monochrome chat layout — minimal left sidebar, recent chats, centered greeting and a bottom "Ask anything" composer. No proprietary assets or branding are copied.

Secrets are never committed: copy `.env.example` to your local OpenJarvis `.env` and fill in your own keys.

## Credits and licence

This project's own code is Apache-2.0 (see [LICENSE](LICENSE)). It builds on `open-jarvis/OpenJarvis` (Apache-2.0), `jaredrhod/barehands` (AGPL-3.0) and `EricTechPro/jarvis` (reference only). See [NOTICE](NOTICE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Keep all original attribution.

## Honest limitations

The 95-test suite passes. Webcam gesture reliability, live microphone latency and cloud free-tier quotas still need real-hardware checks; see the handoff and the notes at the end of this file.

---

# Jarvis sur ce Mac

Le [document de reprise](JARVIS-HANDOFF.md) contient le texte d’origine et la feuille de route. Le code en cours utilise les installations locales `~/OpenJarvis` et `~/barehands`.

## Démarrer

```sh
cd ~/Documents/ChatGPT/Jarvis
python3 jarvis_mac.py normal
```

Le mode `voice` lance le chat vocal fourni par OpenJarvis. Le mode `holo` ouvre le tableau dans le navigateur et démarre barehands au besoin. Si le lanceur a démarré le serveur, laisse ce terminal ouvert et lance le chat depuis un autre terminal.

```sh
cd ~/Documents/ChatGPT/Jarvis
python3 jarvis_mac.py holo
```

Pour envoyer un château au tableau sans appeler de modèle IA, exécute `python3 jarvis_mac.py demo` dans un deuxième terminal.

Dans le chat, essaie « Construis un château en 3D avec une base, un toit en pyramide et quatre tours », puis « Éclate le modèle ». Tu peux aussi utiliser `E` dans le tableau. La vue de rendu sans suivi caméra s’ouvre avec `python3 jarvis_mac.py holo --overlay`.

## Jarvis LumaDeck

Dans le chat normal ou vocal, « Open Calculator » ouvre la calculatrice. « Open TextEdit and type Garden plan » ouvre le texte dans un nouveau document. « Click the Clear button in Calculator » cherche un bouton accessible par son nom. Tape `/mac` pour afficher les applications et commandes disponibles. Ces commandes sont traitées sur le Mac. Le terminal peut demander les autorisations macOS Automatisation ou Accessibilité. L’ancien raccourci `clicky` fonctionne aussi.

```sh
python3 jarvis_mac.py lumadeck "À quoi sert cette fenêtre ?"
```

Après confirmation, Jarvis capture l’écran principal, transmet la capture à Gemini et lit la réponse avec la voix de macOS. Il faut une clé Gemini dans la configuration existante et l’autorisation Enregistrement de l’écran pour le terminal utilisé. L’option `lumadeck --voice` utilise le moteur de transcription configuré dans OpenJarvis et s’arrête au silence. Le raccourci global et le pointage à l’écran restent à implémenter.

## Vérifier

```sh
cd ~/Documents/ChatGPT/Jarvis
PYTHONDONTWRITEBYTECODE=1 ~/OpenJarvis/.venv/bin/python -m unittest discover -s tests -v
```

Ces tests utilisent des réponses simulées pour les fournisseurs et démarrent un serveur barehands sur un port local temporaire. Le [correctif 3D](patches/openjarvis.patch) documente le changement déjà appliqué à la copie locale.

Le routeur historique du tableau obtient 91,4 % sur les 840 formulations réservées par son script d’évaluation. Les 19 détecteurs supplémentaires sont décrits ci-dessous. La reconnaissance des gestes et la latence restent à mesurer à la webcam.

## Crédits

OpenJarvis est sous licence Apache-2.0. Le tableau holographique utilise barehands (AGPL-3.0 ou ultérieure), par Jared Rhodenizer. Le projet EricTechPro/jarvis sert de référence pour le futur mode Jarvis LumaDeck. Les sources et licences sont disponibles dans les projets d’origine. [OpenJarvis](https://github.com/open-jarvis/OpenJarvis) · [barehands](https://github.com/jaredrhod/barehands) · [EricTechPro/jarvis](https://github.com/EricTechPro/jarvis)

## Routeurs et entraînement

```sh
~/OpenJarvis/.venv/bin/python routing/train.py --train
~/OpenJarvis/.venv/bin/python routing/train.py "explose le modèle"
```

Les 19 détecteurs spécialisés partagent un extracteur de caractéristiques et chacun a ses propres poids. Ils s’ajoutent au routeur historique du tableau. L’entraînement utilise 149 formulations. Le meilleur classement passe de 39 à 40 réponses correctes sur les 40 exemples synthétiques utilisés pendant les réglages. Sur six nouvelles formulations autour de la voix et de l’écran, cinq obtiennent la bonne classe et deux dépassent le seuil nécessaire pour fournir une indication. Les scores ne sont pas des probabilités calibrées. Le chat installé consulte les 19 détecteurs à chaque demande. Une intention assez nette fournit une indication au modèle. Pour trois commandes simples du tableau, un accord avec le routeur historique permet une exécution locale. Jarvis LumaDeck utilise les indications de longueur et accepte --quiet pour afficher la réponse en silence.

Le [notebook du tableau](training/jarvis_kaggle.ipynb) adapte Qwen3.5-4B aux commandes du tableau. Sur Kaggle, la version 2 a entraîné 212 336 640 paramètres. Sur 13 commandes synthétiques réservées, le nombre de réponses JSON exactement attendues passe de 0 à 13. Ce test porte sur le format et le contenu des commandes du tableau.

Le [notebook des spécialistes](training/jarvis-specialists.ipynb) entraîne deux adaptateurs indépendants. Le premier classe des situations de consentement, de correction et d’incertitude. Le second calcule si deux tâches successives tiennent dans un créneau. Chacun produit son propre fichier `metrics.json` avec le nombre de paramètres et les résultats avant et après entraînement. Sur les tests réservés, les correspondances exactes passent de 3 à 6 sur 7 pour le jugement et de 0 à 5 sur 8 pour la planification. Ces adaptateurs sont enregistrés sur Kaggle. Le chat Gemini utilise les règles locales et la mémoire de projet.

Dans le chat du terminal, `/model` affiche les fournisseurs configurés par ordre de priorité. Après une réponse, la commande indique aussi le dernier fournisseur ayant répondu avec succès. Sur ce Mac, l’ordre configuré est Ollama, puis Gemini, puis NVIDIA.

## Réglages holographiques et Jarvis LumaDeck

Le suivi de la séparation des pièces est lissé dans le temps. Les paramètres facultatifs `scrubStart`, `scrubRange`, `scrubSmooth` et `clapOpenMs` se règlent dans l’URL de la scène. Les valeurs par défaut sont 18 px, 220 px, 55 ms et 250 ms. Les gestes restent à valider à la webcam.

```sh
python3 jarvis_mac.py lumadeck --region --detail "Comment utiliser ce contrôle ?"
```

Cette commande permet de sélectionner une zone de l’écran et demande une réponse détaillée.

### Slack et suivi d’écran

Crée une application dans ton espace Slack à partir de [ce manifeste](phone/slack-manifest.json). Installe-la et configure son jeton bot, son jeton d’application Socket Mode avec la portée `connections:write` et ton identifiant de membre dans `~/OpenJarvis/.env`, sous les noms `SLACK_BOT_TOKEN`, `SLACK_APP_TOKEN` et `JARVIS_SLACK_OWNER`. Lance `python3 jarvis_mac.py slack` et ouvre la conversation privée avec Jarvis sur ton téléphone. Le Mac doit rester éveillé avec le processus actif. Le nettoyage Gmail nécessite le connecteur Gmail autorisé sur le Mac. Envoie « clean up my email junk » pour demander un aperçu.

Jarvis LumaDeck accepte `python3 jarvis_mac.py lumadeck --region --follow-up` pour poser plusieurs questions sur la même capture. Une ligne vide termine la conversation.

### Conversation naturelle

Dans le chat normal ou vocal, demande par exemple « Vérifie si le tableau holographique s’ouvre » ou « Mes vidéos ont 100, 120 et 400 vues. Laquelle dépasse le plus la médiane ? ». L’agent peut choisir l’outil à partir de la demande. Les corrections restent dans l’historique de la conversation. Pour tester, corrige ensuite « 400 » en « 240 » et vérifie que le nouveau résultat est 2 fois la médiane.

## Conversation, mémoire et apprentissage

Tape `/social` pour voir les réglages. Le chat normal ou vocal, LumaDeck et le gestionnaire des messages privés Slack utilisent le même projet. Une question contenant des mots pertinents peut transmettre au fournisseur du modèle jusqu’à deux extraits de ce projet. Les commandes de mémoire et les exercices sont traités localement. Les réglages de catégorie concernent les enregistrements du projet. La mémoire native d’OpenJarvis et l’historique du chat ont leur propre configuration.

- `/project jardin`, puis `/event Présentation du jardin vendredi` enregistre un événement attribué au canal utilisé. `/export` affiche les enregistrements du projet en JSON, `/expire ID JOURS` fixe leur échéance et `/forget ID` supprime une entrée.
- `Teach me Python` commence un exercice. La progression se conserve lorsque `/answer` reçoit une bonne réponse. En cas d’erreur, Jarvis reste sur le même concept.
- `Create a text skill tidy to trim then uppercase` crée et teste une recette. Une demande telle que « trim then uppercase this text: basil » peut aussi créer puis réutiliser automatiquement une recette testée. `use my tidy skill on basil` l’applique. `/skills-local tidy` affiche la version, les opérations, les exemples et les permissions.
- Les suggestions à l’ouverture du chat sont désactivées par défaut. Pour un suivi de présentation, utilise `/event YYYY-MM-DD presentation`, `/checkins topic presentations`, puis `/checkins on`. La suggestion peut apparaître de un à sept jours après la date indiquée, pendant les heures autorisées. `/checkins pause` suspend les suggestions. `/checkins off` les désactive.

[Architecture, état initial et plan de développement](SOCIAL-ARCHITECTURE.md)

## Desktop command centre

Run `python3 jarvis_mac.py centre` in this directory, then open <http://127.0.0.1:8766/centre>. Keep the terminal open while using the dashboard. Ctrl+C stops the server. The launcher uses the installed OpenJarvis checkout and the same project database as terminal chat.

The team review, visual explanation, image analysis, code review and translation controls send the inputs you select to the configured fallback providers. Team review makes four successive requests and displays each response. Project exports and GLB downloads stay in your browser until you choose to share them. The Studio tab links to the spatial viewer, which can import both formats.

To reapply this dashboard to a compatible OpenJarvis checkout with its existing Jarvis integrations installed, run `sh interface/install.sh ~/OpenJarvis`. This rebuilds the web assets and the on-device Apple Vision helper. It requires the frontend’s supported Node/npm versions and the Mac developer tools.

In **Vision**, choose **Read image on this Mac** to recognize text and obtain tentative image labels locally. **Analyze selected image** sends the preview to the configured vision provider and can return local observations if the provider is unavailable. In **Team**, running the same assignment again after a failed step resumes from the last successful role while that workspace stays open.

## Open Jarvis from Finder

Open **Jarvis Command Centre** for the native conversation window. Type and press Return, or click **Talk**, speak, then click **Stop and send**. **Cancel** discards a recording. The microphone is active only when recording. Spoken turns are transcribed locally with the installed Whisper model, and the transcript goes to the configured Jarvis provider for a reply when inference is needed.

Open the sidebar for **Library**, which shows permitted records in the active project, or **Parameters** to change spoken playback and open advanced controls. The conversation window keeps recent messages in memory. Explicitly saved project notes persist across launches.

LumaDeck shares the same local voice module. Run `python3 jarvis_mac.py lumadeck --voice --follow-up` for spoken screen questions and follow-ups. LumaDeck asks before sharing the screen with its vision provider.

Download the packaged Mac app from <http://127.0.0.1:8766/Jarvis-Command-Centre.zip> while the advanced service is running, or extract the workspace ZIP. This build uses the OpenJarvis runtime, Whisper installation and configured providers on this Mac. Rebuild it with `sh packaging/build-native.sh`.

## Demo v1 (local, no cloud spend)

From this directory, run `bash install-demo.sh --check` to verify prerequisites, then `bash install-demo.sh` once to create the OpenJarvis venv, ensure `qwen3.5:4b` is present and normalise the configuration. Run `bash demo-v1.sh` for a short end-to-end demonstration; it makes no paid provider calls and cleans up its own server and model.

The demo covers four things: speech synthesis with `say` followed by local Whisper transcription; the fallback engine limited to local Qwen with `FALLBACK_ORDER=ollama`; preferences that survive a separate process via `memory.py`; and one supervised agent task with an approval prompt, a JSON-lines activity log and an emergency stop. The configured provider order is `ollama,gemini,nvidia`, but Gemini and NVIDIA failover is not exercised by the demo. The hand-tracked hologram board is part of the same setup: `python3 jarvis_mac.py holo` starts it on port 8794, and `~/myproject` uses 8795 so the two do not collide.

Individual commands:

```bash
~/OpenJarvis/.venv/bin/python memory.py
~/OpenJarvis/.venv/bin/python memory.py style brief
~/OpenJarvis/.venv/bin/python memory.py language french
~/OpenJarvis/.venv/bin/python agent_task.py run
python3 agent_task.py stop
python3 agent_task.py resume
python3 agent_task.py log 20
python3 jarvis_mac.py holo
python3 jarvis_mac.py demo
PYTHONDONTWRITEBYTECODE=1 ~/OpenJarvis/.venv/bin/python -m unittest discover -s tests
```

The activity log is `~/.openjarvis/agent-activity.log` (mode `0600`). Preferences live in `~/.openjarvis/personal/workspace.db` (directory `0700`, file `0600`) and can be moved with `JARVIS_PERSONAL_DB`.

Known limits: Gemini/NVIDIA failover is configured but not exercised by the demo; live microphone input and webcam gesture reliability need hardware checks; the task plan in `agent_task.py` is fixed rather than generated by the model; three.js and MediaPipe load from a CDN on the first hologram session. The full 21-part roadmap is separate from Demo v1.
