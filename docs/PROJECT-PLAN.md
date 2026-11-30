> Internal team plan, former `README.md` (kept unchanged below). The public presentation of the project is now the [README](../README.md).

# Senna : copilote IA du poste de commande centralisé (PCC)

Hackathon H Company x 42AI, Paris, 7 et 8 novembre 2026. Rendu : **dimanche 14 h 00**.

Senna écoute un appel de conducteur, retrouve la procédure, guide le régulateur, propose les actions et les fait exécuter par des agents computer use (H Company) dans les logiciels du PCC. Il bloque un ordre dangereux du régulateur.

Ce fichier est la référence commune pour les humains et pour Devin, qui écrit tout le code. **Toute session lit ce fichier en entier avant de coder.**

---

## 1. Règles du hackathon et critères de notation

| Critère | Poids | Ce qu'on en déduit |
|---|---|---|
| Usage du computer use | 25 % | Les agents H agissent (pas seulement lire) dans plusieurs logiciels, en parallèle, visibles en direct dans le cockpit |
| Exécution technique et fiabilité | 25 % | Chaque action est vérifiée dans l'état du logiciel, budget de temps, relance, plan de secours, visibles à l'écran |
| Utilité et impact | 20 % | Cas réel (PCC de Emirates), why now : accident d'Urda (28 oct. 2026) |
| Originalité | 15 % | Senna intercepte une erreur humaine |
| UX et contrôle utilisateur | 10 % | Autoriser / Modifier / Refuser, validation avant chaque clic final, bouton Arrêter l'agent |
| Clarté de la démo | 5 % | Scénario déterministe, répété, vidéo de secours |

Technos partenaires (au moins 4 sur 5) : **H Company, Gladia, Linkup, Devin** (obligatoires pour nous), **Stripe** (bonus).

Interdit : réutiliser du code Senna existant. Autorisé : les décors (dépôts séparés) et les contenus (audio, procédures, données).

---

## 2. Les décors (déjà en ligne, ne pas modifier depuis ce repo)

| Décor | URL | Lecture pour Senna | Actions pour les agents H |
|---|---|---|---|
| SAEIV régulation | `https://saeiv-production.up.railway.app` | `GET /api/state` | Menu Régulation : Retenue à quai, Terminus partiel, Annuler un ordre. Ressources > Rechercher un véhicule. Acquitter une alarme |
| SIV (information voyageurs) | `SIV_URL` (à compléter) | `GET /api/state` | Messages Ligne > modèle > supports > bornes > Envoyer, Supprimer |
| Main courante | `MC_URL` (à compléter) | `GET /api/state` | Nouvel événement, fiche, actions (perte d'exploitation, diffusion groupe), clôture |
| Passation de consigne (bonus) | `SHEETS_URL` (Google Sheets, lien modifiable) | aucune | Ajouter une ligne de consigne |

Routes de scénario du SAEIV utilisées par Senna : `POST /api/scenario/franchissement_1015`, `POST /api/scenario/arret_1015`. Pilotage humain : `/admin` (Reset, Démo auto, Demande franchissement 1015).

**Règles d'or avec les agents H** (tirées des tests du 6 nov.) :
1. Senna **lit** par l'API des décors, les agents **agissent** par l'interface. Ne jamais faire lire un retard ou une position à un agent.
2. Une session H neuve par action. Budget : `max_steps=15`, `max_time_s=90`.
3. Instructions pas à pas avec les **libellés exacts** (« choisis '1003 - T204' dans la liste Rame »).
4. Après chaque action, vérifier dans `/api/state` du décor. Ne jamais croire la réponse de l'agent sur parole.
5. Rame retenue : toujours au **prochain arrêt devant elle** (`position` et `vers` dans l'état).

---

## 3. Le scénario de démo (référence unique)

| # | Déclencheur | Ce que fait Senna |
|---|---|---|
| 1 | SAEIV passe à `etape = panne_1022` (Démo auto à 18:42) | `incident.detecte`, puis `appel.entrant` du conducteur de la 1022 |
| 2 | Le régulateur décroche | Lecture des tours audio, transcription Gladia de la voix du régulateur, questions à poser affichées |
| 3 | Fin de l'appel | `procedure.proposee` (Rame en panne en ligne) : résumé, questions, étapes. Le régulateur confirme |
| 4 | Procédure confirmée | `action.proposee` x5 : retenue de la rame suivante, terminus partiels, message voyageurs (avec itinéraires Linkup), événement main courante, appel de l'agent de maîtrise |
| 5 | Le régulateur autorise | Une session H par action, lien direct, étapes en direct, validation avant le clic final, vérification |
| 6 | William clique Demande franchissement 1015 dans `/admin` | `appel.entrant` de la 1015 |
| 7 | Le régulateur dit « franchissez, reprenez normalement », la conductrice répond « je franchis » | À la fin de ce tour : Senna appelle `franchissement_1015`, la règle de sécurité détecte la contradiction, `blocage.alerte` |
| 8 | Le régulateur clique « Arrêter la 1015 » | `appel.sortant` (rappel 1015, voix de Senna), à la fin du tour de Senna : `arret_1015`, puis action proposée « Annuler l'ordre de franchissement » |
| 9 | Fin | `recap` : chronologie, actions vérifiées, rapport d'incident (Devin), facturation (Stripe) |

Rames et données : `contrat/donnees-communes.json` (copie de la v2 des décors). La règle de sécurité est **codée**, jamais laissée au LLM : ordre de franchissement (source radio ou SAEIV) vers une section présente dans `sections_occupees` donne un blocage.

---

## 4. Architecture

```
            navigateur du présentateur                        Railway (décors)
┌──────────────────────────────────────────┐        ┌──────────────────────────┐
│ front/  cockpit React                     │        │ SAEIV  SIV  Main courante │
│  appel (audio, barre espace, Gladia)      │        └────────────▲─────────────┘
│  fil procédure, actions, agents, blocage  │                     │ clics (agents H)
└───────────────▲──────────────┬────────────┘                     │
       WebSocket│événements    │POST /api/commande                │
┌───────────────┴──────────────▼────────────────────────────────┐ │
│ back/  FastAPI (local, port 8000)                              │ │
│  observateurs ─► détection ─► cerveau (Claude) ─► actions      │ │
│  moteur d'appels   règle de sécurité   exécuteur H ────────────┼─┘
│  linkup   stripe   rapport                                     │
└────────────────────────────────────────────────────────────────┘
```

Senna tourne en local sur l'ordinateur du présentateur. Les observateurs interrogent les décors toutes les secondes (pas besoin d'URL publique pour le back).

---

## 5. Structure du repo

```
senna-hackathon/
  README.md            ce fichier
  contrat/             le seul dossier partagé (voir section 7)
    events.md          liste et format des événements et commandes
    types.ts           types TypeScript (front)
    types.py           modèles Pydantic (back)
    scenario_demo.jsonl  scénario d'événements rejoué en mode simulé
    donnees-communes.json
  front/               React + Vite + TypeScript (Achille)
  back/                FastAPI + uv (William)
    app/
      observateurs/    lecture des décors
      cerveau/         procédures, appels à Claude, plans de secours
      appels/          scripts d'appels, session Gladia
      executeur/       sessions H, instructions, vérification
      regles/          règle de sécurité
      linkup/          (Devin, D2)
      stripe/          (Devin, D3)
      rapport/         (Devin, D1)
  procedures/          procédures en markdown
  audio/               fichiers audio et script.json par appel
```

---

## 6. Chantiers, worktrees et sessions Devin

### Principe

- **Tout le code est écrit par Devin, en local** (Devin Desktop ou Devin CLI), sur les ordinateurs d'Achille et de William. Achille pilote les sessions front, William les sessions back.
- Un chantier = **un worktree** (dossier séparé) = une branche = **une session Devin** ouverte dans ce dossier = une PR. Plusieurs sessions tournent en même temps, chacune dans son worktree, sans se marcher dessus.
- `main` reste toujours démarrable. Jamais de push direct : une PR par chantier, petite, relue et fusionnée vite par un humain.
- Chaque session ne modifie **que son dossier**. `contrat/` ne change que par une PR `contrat/...` relue par Achille et William.
- Une vague ne démarre que quand la PR dont elle dépend est fusionnée dans `main`.

### Mise en place (une fois par personne)

```bash
git clone git@github.com:<org>/senna-hackathon.git
cd senna-hackathon
cp back/.env.example back/.env     # remplir les clés (section 8), jamais commité
```

Le fichier `AGENTS.md` à la racine contient une seule consigne pour Devin : « Avant toute tâche, lis README.md et le dossier contrat/ en entier, puis respecte la section 9. »

Outils requis : Node 20, Python 3.12, `uv`. Front : `cd front && npm install && npm run dev`. Back : `cd back && uv sync && uv run uvicorn app.main:app --port 8000`.

### Créer les worktrees

Depuis le dossier `senna-hackathon`, au moment de lancer chaque vague :

```bash
# Achille
git worktree add ../senna-A1 -b front/a1-cockpit origin/main
git worktree add ../senna-A2 -b front/a2-appel   origin/main
git worktree add ../senna-A3 -b front/a3-fil     origin/main
git worktree add ../senna-A4 -b front/a4-actions origin/main
# William
git worktree add ../senna-W1 -b back/w1-socle      origin/main
git worktree add ../senna-W2 -b back/w2-cerveau    origin/main
git worktree add ../senna-W3 -b back/w3-executeur  origin/main
git worktree add ../senna-W4 -b back/w4-regles     origin/main
git worktree add ../senna-D1 -b devin/d1-rapport   origin/main
git worktree add ../senna-D2 -b devin/d2-linkup    origin/main
git worktree add ../senna-D3 -b devin/d3-stripe    origin/main
git worktree list
```

Puis ouvrir une session Devin **dans le dossier du worktree** (`../senna-A2`, etc.) et lui donner le ticket du chantier (section 10).

Chaque worktree a besoin de son propre `.env` : `cp ../senna-hackathon/back/.env back/.env` (et `front/.env`).

Après fusion de la PR :

```bash
git worktree remove ../senna-A1 && git branch -d front/a1-cockpit
```

Avant de démarrer une vague, mettre à jour les worktrees encore ouverts : `git fetch origin && git rebase origin/main`.

Ports, pour lancer plusieurs worktrees en même temps sans conflit : front A1 à A4 sur 5171 à 5174, back W1 à W4 sur 8001 à 8004. L'intégration et la démo utilisent 5173 et 8000.

### Tableau des chantiers

| Id | Pilote | Branche | Dossier | Vague | Dépend de | Livrable |
|---|---|---|---|---|---|---|
| C0 | Achille + William | `contrat/v1` | `contrat/` | 0 | rien | events.md, types.ts, types.py, scenario_demo.jsonl, donnees-communes.json, AGENTS.md |
| A1 | Achille | `front/a1-cockpit` | `front/` | 1 | C0 | Cockpit : mise en page, design system, bus d'événements (WebSocket ou rejeu local de `scenario_demo.jsonl` avec `VITE_MODE=simule`) |
| W1 | William | `back/w1-socle` | `back/` | 1 | C0 | FastAPI, WebSocket `/ws`, `POST /api/commande`, mode simulé, observateurs des 3 décors, détection des étapes du SAEIV |
| D1 | William | `devin/d1-rapport` | `back/app/rapport/` | 1 | C0 | Rapport d'incident |
| D2 | William | `devin/d2-linkup` | `back/app/linkup/` | 1 | C0 | Itinéraires de substitution via Linkup |
| A2 | Achille | `front/a2-appel` | `front/src/appel/` | 2 | A1 | Fenêtre d'appel : appel entrant, Décrocher, audio préchargé, barre espace, bips, filtre radio, Gladia |
| A3 | Achille | `front/a3-fil` | `front/src/fil/` | 2 | A1 | Fil façon Harvey : incident, procédure à confirmer, questions à poser, étapes, carte Linkup |
| A4 | Achille | `front/a4-actions` | `front/src/actions/` | 2 | A1 | Cartes d'actions, suivi des agents, validation du clic, bandeau de blocage, récapitulatif |
| W2 | William | `back/w2-cerveau` | `back/app/cerveau/`, `procedures/` | 2 | W1 | Procédures, appel à Claude avec sortie structurée, plan de secours |
| W3 | William | `back/w3-executeur` | `back/app/executeur/` | 2 | W1 | Sessions H : instructions, budgets, outil `demander_validation`, lien direct, étapes, vérification, relance, secours |
| W4 | William | `back/w4-regles` | `back/app/regles/`, `back/app/appels/` | 2 | W1 | Moteur d'appels, jeton Gladia, règle de sécurité, appels `franchissement_1015` et `arret_1015` |
| D3 | William | `devin/d3-stripe` | `back/app/stripe/` | 2 | W1 | Facturation à l'usage (bonus) |
| I1 | Achille + William | `integration/i1` | tout | 3 | tout | Branchement réel, corrections de bout en bout |

**Responsabilités transverses**

| Sujet | Responsable | Détail |
|---|---|---|
| Chronologie des incidents | W1 | Journal en mémoire de tous les événements diffusés, par `incident_id`. `GET /api/incidents/{incident_id}/chronology` |
| `demo.reset` | W1 | Remet à zéro l'état de Senna, puis `POST /api/scenario/reset` sur le SAEIV, le SIV et la main courante (jamais `/admin/scenario/reset`). Ne touche ni à Démo auto ni à la vitesse |
| Cycle de vie de l'incident et `recap` | W2 | Clôture sur demande du régulateur uniquement (`incident.close`, carte de clôture avec heure de reprise et consigne ; clôture automatique quand toutes les actions sont terminées et le blocage levé seulement avec `RECAP_AUTO=1`), récap construit à partir de la chronologie, rapport D1 et facturation D3 si présente |
| Libellés du SIV et de la main courante | W3 | Instructions d'agents écrites à partir de `contrat/libelles-siv.md` et `contrat/libelles-main-courante.md`, un test holo par décor |
| Libellé de l'ordre radio du SAEIV | W2, W3 | « Franchissement 1015 - République V1 - Reprise normale (radio) », à lire dans `ordres` de `/api/state` plutôt qu'à deviner |

### Ordre et parallélisme

```
Vague 0 : C0
Vague 1 : A1 (Achille) | W1, D1, D2 (William)
Vague 2 : A2, A3, A4 (Achille) | W2, W3, W4, D3 (William)
Vague 3 : I1, intégration et répétitions
```

Grâce au mode simulé, le front ne dépend jamais du back avant la vague 3. Chacun ne fait pas tourner plus de 3 à 4 sessions Devin à la fois : au-delà, on ne suit plus les relectures.

### Calendrier

| Quand | Quoi |
|---|---|
| Sam. 11 h 15 – 11 h 45 | C0 (contrat) |
| 11 h 45 – 13 h 00 | Vague 1 |
| 13 h 00 – 16 h 00 | Vague 2 |
| 16 h 00 – 17 h 00 | Vague 3 : intégration de bout en bout sur les vrais décors |
| 17 h 00 – 19 h 00 | Corrections, fiabilité, passation (bonus) |
| 19 h 00 – 21 h 00 | Deux répétitions complètes, captures pour la vidéo |
| Dim. 8 h 00 – 12 h 00 | Finitions, vidéo, pitch, posts |
| 12 h 00 – 14 h 00 | Gel du code, répétitions, rendu |

Pour le prix Best Use of Devin : noter au fil de l'eau les sessions lancées et les PR produites (nombre, durée, chantier), pour les montrer pendant le pitch.

---

## 7. Le contrat front / back

Transport :
- **Événements** back vers front : WebSocket `ws://localhost:8000/ws`, messages `{"type": "...", "ts": "18:42:03", "data": {...}}`. `ts` est l'heure simulée du SAEIV.
- **Commandes** front vers back : `POST http://localhost:8000/api/commande` avec `{"type": "...", "data": {...}}`.
- À la connexion, le back renvoie `etat.complet` avec tout l'état courant (pour recharger la page sans rien perdre).

### Objets

```jsonc
// Appel
{
  "id": "appel_1022",
  "sens": "entrant",                 // entrant | sortant
  "interlocuteur": "Julien MARCHAND", "role": "conducteur", // conducteur | agent_maitrise
  "rame": "1022", "sv": "T209", "arret": "Drapeau",
  "statut": "sonne",                 // sonne | en_cours | termine
  "tours": [
    { "index": 0, "qui": "conducteur", "audio": "/audio/1022/01.mp3", "texte": "PCC, ici la 1022, service T209." },
    { "index": 1, "qui": "pcc", "audio": null, "texte": "1022, PCC, je vous écoute.", "transcription": null }
  ]
}

// Action
{
  "id": "act_retenue_1003",
  "cible": "saeiv",                  // saeiv | siv | main_courante | passation | appel
  "titre": "Retenue à quai de la 1003 à Godrans",
  "pourquoi": "La 1003 arrive derrière la 1022 immobilisée.",
  "instruction": "Va sur ... Ouvre le menu Régulation ...",   // texte exact envoyé à l'agent H
  "statut": "proposee",              // proposee | autorisee | en_cours | validation | terminee | echouee | refusee | arretee
  "mode": "agent",                   // agent | secours
  "lien_direct": null,               // URL agent-view de H
  "etapes": [],                      // ["Click Régulation menu", ...]
  "verifie": null                    // true | false | null
}
```

### Événements (back vers front)

| Type | Données | Quand |
|---|---|---|
| `etat.complet` | tout l'état | à la connexion |
| `incident.detecte` | `{incident_id, titre, rame, lieu, heure, resume}` | étape `panne_1022` vue dans le SAEIV |
| `appel.entrant` | `Appel` | panne 1022, demande 1015 |
| `appel.sortant` | `Appel` | rappel de la 1015, appel de l'agent de maîtrise |
| `appel.maj` | `{appel_id, statut, tour_courant}` | à chaque changement |
| `appel.transcription` | `{appel_id, index, texte, final}` | texte Gladia (partiel puis final) |
| `procedure.proposee` | `{procedure_id, titre, resume, questions[], etapes[]}` | fin de l'appel 1022 |
| `procedure.confirmee` | `{procedure_id}` | après confirmation |
| `contexte.linkup` | `{titre, itineraires[], sources[]}` | avec le message voyageurs |
| `action.proposee` | `Action` | après confirmation de la procédure |
| `action.maj` | `{action_id, statut, mode, lien_direct, verifie}` | à chaque changement |
| `action.etape` | `{action_id, n, libelle}` | chaque étape de l'agent H |
| `action.validation_demandee` | `{action_id, resume, champs{}}` | l'agent demande l'accord avant le clic final |
| `blocage.alerte` | `{blocage_id, titre, explication, rame, section, ordre}` | contradiction détectée |
| `blocage.leve` | `{blocage_id, comment}` | après `arret_1015` |
| `recap` | `{duree, chronologie[], actions[], rapport_url, facturation}` | fin du scénario |

### Commandes (front vers back)

| Type | Données |
|---|---|
| `appel.decrocher` / `appel.raccrocher` | `{appel_id}` |
| `appel.tour_termine` | `{appel_id, index}` (fin d'un audio, ou relâchement de la barre espace sur un tour `pcc`) |
| `appel.transcription` | `{appel_id, index, texte, final}` (le front reçoit Gladia et renvoie le texte) |
| `procedure.confirmer` / `procedure.changer` | `{procedure_id}` |
| `action.autoriser` / `action.refuser` / `action.arreter` | `{action_id}` |
| `action.modifier` | `{action_id, champs{}}` |
| `action.valider_clic` | `{action_id, accord: true \| false}` |
| `blocage.arreter` | `{blocage_id}` |
| `demo.reset` | `{}` |

Route utilitaire : `POST /api/gladia/session` renvoie l'URL de session temps réel Gladia (la clé reste côté back).

---

## 8. Variables d'environnement (`back/.env`, jamais commité)

```
HAI_API_KEY=hk-...
ANTHROPIC_API_KEY=...
GLADIA_API_KEY=...
LINKUP_API_KEY=...
STRIPE_SECRET_KEY=sk_test_...
SAEIV_URL=https://saeiv-production.up.railway.app
SIV_URL=...
MC_URL=...
SHEETS_URL=...
MODE=reel            # reel | simule
```

Front : `front/.env` avec `VITE_BACK_URL=http://localhost:8000` et `VITE_MODE=reel|simule`.

---

## 9. Consignes pour chaque session Devin

1. Lis ce README et `contrat/` en entier avant d'écrire du code.
2. Travaille uniquement dans ton dossier et sur ta branche. Ne modifie jamais `contrat/` : si le contrat ne suffit pas, écris-le dans ta PR et arrête-toi sur ce point.
3. C'est une démo de 24 h : pas d'abstraction inutile, pas de librairie de composants lourde, du code lisible.
4. Le scénario de la section 3 doit fonctionner à l'identique à chaque exécution.
5. Chaque fonctionnalité a un mode simulé ou un plan de secours si un service externe tombe (H, Gladia, Linkup, Claude, Stripe).
6. Lance et teste ton travail en local sur le port de ton chantier (section 6) avant d'ouvrir la PR.
7. Termine par une PR avec : ce qui est fait, ce qui ne l'est pas, comment tester en local.

---

## 10. Tickets Devin (à copier tels quels dans la session du worktree)

Chaque ticket commence implicitement par : « Lis README.md et contrat/ en entier. Travaille uniquement dans le dossier indiqué, sur la branche du worktree. Termine par une PR. »

### C0 : Contrat

> Dossier `contrat/` et fichier `AGENTS.md` à la racine. À partir de la section 7 du README, écris :
> `events.md` (chaque événement et commande avec un exemple JSON complet), `types.ts` (types TypeScript exportés : `Evenement`, `Commande`, `Appel`, `Tour`, `Action`, `Procedure`, `Blocage`, `Recap`), `types.py` (mêmes modèles en Pydantic v2), `scenario_demo.jsonl` (une ligne par événement, scénario complet de la section 3 avec les heures simulées de 18:40 à 18:52, les 5 actions, les étapes d'agents, le blocage et le récap), et copie `donnees-communes.json`.
> Les scripts d'appels (texte des tours) sont ceux de `audio/*/script.json`. `AGENTS.md` contient : « Avant toute tâche, lis README.md et le dossier contrat/ en entier, puis respecte la section 9. »
> Vérifie que chaque ligne de `scenario_demo.jsonl` est valide selon `types.py`.

### A1 : Cockpit

> Dossier `front/`. React + Vite + TypeScript, port 5171. Design system Senna : police DM Sans, interface sombre et sobre dans l'esprit des écrans HappyRobot, liste de tâches à la façon de Claude Code (chaque tâche avec trois choix : Autoriser, Inspecter et modifier, Refuser).
> Mise en page plein écran 1920x1080 en 3 zones : à gauche la fenêtre d'appel (emplacement vide pour A2), au centre le fil (emplacement vide pour A3), à droite les actions et les agents (emplacement vide pour A4). Bandeau haut : nom du réseau, heure simulée, statut de connexion aux décors.
> Bus d'événements : un store unique (Zustand ou équivalent léger) alimenté soit par WebSocket (`VITE_MODE=reel`, `VITE_BACK_URL`), soit par le rejeu de `contrat/scenario_demo.jsonl` (`VITE_MODE=simule`, avec des boutons Lecture, Pause, Étape suivante, Vitesse). Fonction `envoyerCommande(type, data)` qui fait `POST /api/commande` (en simulé : log console).
> Types importés de `contrat/types.ts`. Aucune logique métier dans A1.

### A2 : Fenêtre d'appel

> Dossier `front/src/appel/`. Composant de la zone gauche, branché sur le store (`appel.entrant`, `appel.sortant`, `appel.maj`, `appel.transcription`).
> Appel entrant : carte qui sonne (nom, rame, service, arrêt), bouton Décrocher. En cours : liste des tours qui s'affichent au fil de l'eau, voyant RÉCEPTION / À VOUS / ÉMISSION, durée, bouton Raccrocher.
> Audio : tous les fichiers de `audio/` préchargés et décodés en `AudioBuffer` au démarrage (Web Audio API), filtre radio (passe-bande 300-3400 Hz, légère saturation), bips de 80 ms. Tour `conducteur`, `agent_maitrise` ou `senna` : lecture du fichier, barre espace ignorée, puis `appel.tour_termine`. Tour `pcc` : la barre espace maintenue ouvre le micro (bip d'émission) et l'envoie à Gladia en temps réel (URL obtenue par `POST /api/gladia/session`), le texte s'affiche en direct, au relâchement : `appel.transcription` final puis `appel.tour_termine`, et le tour suivant démarre 300 ms après. Appel sortant : tous les tours joués d'affilée.
> Secours : sans Gladia, afficher le texte prévu du tour `pcc`. Touches : → tour suivant, ← rejouer, Échap couper l'audio. Mode simulé : pas de micro, les tours `pcc` avancent avec la barre espace.

### A3 : Fil façon Harvey

> Dossier `front/src/fil/`. Zone centrale, branchée sur `incident.detecte`, `procedure.proposee`, `procedure.confirmee`, `contexte.linkup`, `blocage.alerte`, `blocage.leve`.
> Une conversation à la Harvey ou Legora : carte d'incident (titre, rame, lieu, heure, résumé), carte de procédure avec Confirmer et Changer de procédure, liste des questions à poser au conducteur (cochables, la question se coche toute seule si elle apparaît dans une transcription), étapes de la procédure avec leur avancement, carte « Itinéraires de substitution » avec ses sources Linkup.
> Champ de saisie en bas pour poser une question à Senna (« que dit la procédure si... ») : `POST /api/question` renvoie une réponse affichée dans le fil (en simulé : réponse fixe).

### A4 : Actions, agents, blocage, récap

> Dossier `front/src/actions/`. Zone droite, branchée sur `action.*`, `blocage.*`, `recap`.
> Carte par action : cible (logo du logiciel), titre, pourquoi, boutons Autoriser, Inspecter et modifier (édition des champs), Refuser. En cours : étapes de l'agent en direct, durée, bouton Voir l'agent (ouvre `lien_direct` dans une nouvelle fenêtre), bouton Arrêter. Validation demandée : encart « L'agent a rempli : ... Valider ? » avec Oui / Non (`action.valider_clic`). Terminée : coche « vérifié dans le SAEIV » (ou SIV, main courante), ou mention « exécuté en secours ».
> Blocage : bandeau rouge plein écran en haut, titre, explication, bouton « Arrêter la 1015 » (`blocage.arreter`), qui passe au vert à `blocage.leve`.
> Récap : chronologie, durée totale, nombre d'actions vérifiées, lien du rapport, ligne de facturation. Bouton global « Reprendre la main » qui envoie `action.arreter` pour toutes les actions en cours.

### W1 : Socle back

> Dossier `back/`. FastAPI + uv, port 8001 pendant le développement (8000 en démo). `app/main.py` avec WebSocket `/ws` (diffusion de `{type, ts, data}`, envoi de `etat.complet` à la connexion), `POST /api/commande` (validation avec `contrat/types.py`, distribution vers des gestionnaires enregistrés par les autres modules), `POST /api/demo/reset`.
> `MODE=simule` : rejoue `contrat/scenario_demo.jsonl` en respectant les heures. `MODE=reel` : observateurs (`app/observateurs/`) qui lisent `GET /api/state` de `SAEIV_URL`, `SIV_URL`, `MC_URL` toutes les secondes, gardent le dernier état en mémoire et publient en interne les changements (étape du SAEIV, alarmes, ordres, sections occupées, messages du SIV, événements de main courante).
> Détection : quand l'étape du SAEIV passe à `panne_1022`, publier `incident.detecte`. Un registre simple (`app/bus.py`) permet aux modules W2, W3, W4 de s'abonner aux changements et aux commandes sans modifier `main.py`.
> Sert aussi les fichiers `audio/` en statique sur `/audio`.

### W2 : Cerveau

> Dossiers `back/app/cerveau/` et `procedures/`. Écris deux procédures en markdown : « Rame en panne en ligne » et « Demande de franchissement d'un signal fermé » (conditions, questions à poser au conducteur, étapes, actions attendues, interdits).
> À `incident.detecte` puis à la fin de l'appel de la 1022 : appel à Claude (`ANTHROPIC_API_KEY`, sortie JSON structurée) avec l'état du SAEIV et la procédure, qui produit `procedure.proposee` puis, après `procedure.confirmer`, 5 `action.proposee` : retenue à quai de la rame suivante au prochain arrêt devant elle, terminus partiels de la T2 de part et d'autre de la panne, message voyageurs (avec le texte de D2), événement de main courante, appel de l'agent de maîtrise. Chaque action contient l'instruction exacte pour l'agent H, avec les libellés exacts des listes (lus dans l'état).
> Plan de secours : le même résultat écrit à la main dans `cerveau/secours.json`, utilisé si Claude échoue, dépasse 15 s ou rend un JSON invalide.
> Route `POST /api/question` : réponse de Claude à partir des procédures, en moins de 10 s.

### W3 : Exécuteur H

> Dossier `back/app/executeur/`. SDK `hai-agents`, agent `h/web-surfer-flash` (vérifier l'identifiant dans le catalogue). À `action.autoriser` : créer une session neuve avec l'instruction, `max_steps=15`, `max_time_s=90`, publier aussitôt `action.maj` avec `lien_direct` (agent-view), relayer chaque étape en `action.etape`.
> Outil personnalisé `demander_validation(resume, champs)` que l'agent doit appeler avant le clic final (consigne ajoutée à l'instruction) : publie `action.validation_demandee` et attend `action.valider_clic` (60 s maximum, puis refus).
> Après la session : vérifier dans l'état du décor (W1) que l'action a eu lieu, publier `verifie`. En cas d'échec : une relance, puis exécution en secours par la route d'API du décor si elle existe (`mode: "secours"`). `action.arreter` coupe la session. Les actions de cible `appel` ne passent pas par H : elles sont transmises à W4.
> Plusieurs actions autorisées tournent en parallèle.

### W4 : Appels et règle de sécurité

> Dossiers `back/app/appels/` et `back/app/regles/`. Moteur d'appels : charge `audio/*/script.json`. Étape `panne_1022` du SAEIV : `appel.entrant` (1022). Étape `demande_franchissement_1015` : `appel.entrant` (1015). Action autorisée « appel de l'agent de maîtrise » : `appel.sortant` (mercier). Gère `appel.decrocher`, `appel.tour_termine`, `appel.transcription`, `appel.raccrocher` et publie `appel.maj`. Route `POST /api/gladia/session` qui crée une session temps réel Gladia (`GLADIA_API_KEY`) et renvoie son URL.
> Liens avec le SAEIV : à `appel.tour_termine` du dernier tour de l'appel 1015 (« je franchis »), `POST {SAEIV_URL}/api/scenario/franchissement_1015`.
> Règle de sécurité (codée, sans LLM) : si un ordre de franchissement apparaît dans les `ordres` du SAEIV pour une rame dont la section suivante est dans `sections_occupees`, publier `blocage.alerte` avec une explication claire (texte reformulé par Claude si disponible, sinon texte fixe).
> À `blocage.arreter` : `appel.sortant` (rappel_1015) ; à la fin du tour de Senna, `POST {SAEIV_URL}/api/scenario/arret_1015`, `blocage.leve`, puis `action.proposee` « Annuler l'ordre de franchissement de la 1015 » (cible SAEIV). Temps maximum de 2 s sur chaque appel au SAEIV.


### D1 : Rapport d'incident

> Repo `senna-hackathon`, branche `devin/d1-rapport`, dossier `back/app/rapport/` uniquement. Lis `README.md` et `contrat/`.
> Écris un module Python qui prend la chronologie d'un incident (liste d'événements du contrat : `incident.detecte`, `appel.*`, `procedure.*`, `action.*`, `blocage.*`) et produit un rapport d'incident en français : en-tête (réseau, ligne, rame, date, heure de début et de fin, durée), résumé, chronologie minute par minute, actions réalisées avec leur statut et leur vérification, blocage de sécurité, consignes laissées. Sorties : Markdown et PDF.
> Expose `GET /api/rapport/{incident_id}` (Markdown) et `GET /api/rapport/{incident_id}.pdf` via un `APIRouter` FastAPI à inclure dans l'app.
> Tests : un test avec la chronologie de `contrat/scenario_demo.jsonl`. Ouvre une PR.

### D2 : Itinéraires de substitution avec Linkup

> Repo `senna-hackathon`, branche `devin/d2-linkup`, dossier `back/app/linkup/` uniquement. Lis `README.md` et `contrat/`.
> Écris une fonction `itineraires_substitution(depuis: str, vers: str) -> dict` qui interroge l'API Linkup (clé `LINKUP_API_KEY`) pour trouver les lignes de bus Emirates Mobilités qui remplacent le tram T2 entre deux arrêts de Emirates (exemple : République et Dijon Valmy), en priorité sur emirates-mobilites.example. Retour au format de l'événement `contexte.linkup` : `{titre, itineraires: [{ligne, depuis, vers, conseil}], sources: [{titre, url}]}`, plus une phrase courte prête pour un message voyageurs (moins de 120 caractères).
> Mets le dernier résultat en cache dans un fichier JSON et renvoie-le si Linkup échoue ou dépasse 5 s. Fournis un résultat de secours écrit à la main pour République - Valmy.
> Tests avec Linkup simulé. Ouvre une PR.

### D3 : Facturation à l'usage avec Stripe (bonus)

> Repo `senna-hackathon`, branche `devin/d3-stripe`, dossier `back/app/stripe/` uniquement. Lis `README.md` et `contrat/`.
> En mode test Stripe (clé `STRIPE_SECRET_KEY`), crée au démarrage (si absents) un client « Réseau Emirates (pilote) », un compteur d'usage « incidents_geres » et un prix à l'usage. Écris `facturer_incident(incident_id: str) -> dict` qui envoie un événement de compteur et renvoie `{client, compteur, quantite_du_mois, montant_estime, lien_dashboard}` pour le champ `facturation` de l'événement `recap`.
> Si Stripe échoue, renvoie un objet avec `"statut": "indisponible"` sans lever d'exception. Ouvre une PR.

---

## 11. Avant la démo

1. Décors : `/admin` du SAEIV, cocher Démo auto, Reset. Vérifier SIV et main courante (Reset).
2. Senna : `MODE=reel`, back puis front démarrés, page Senna dans une **fenêtre séparée** (pas un onglet en arrière-plan), micro autorisé, audio préchargé.
3. Ne rien pousser sur les décors pendant la démo.
4. Vidéo de secours prête.
