# LIBELLES SAEIV : libellés, formats d'options, effet des ordres et mode agent (référence pour l'agent computer use)

> **Provenance (read this first).** Unlike `libelles-siv.md` and `libelles-main-courante.md`, this file is **not** a copy of a
> `LIBELLES.md`: the SAEIV repo (`ag238217473/saeiv-regulation`, owned by Achille's team) is **not on this disk** and has no such
> file. It is **derived from the SAEIV maintainers' two delivery reports**, copied here verbatim (in French, like the décor
> labels) wherever possible, nothing invented:
>
> - `RETOUR-POUR-WILLIAM.md` ("Retour SAEIV (brique 01) pour l'équipe Senna", 7 November 2026): state of the online build, source
>   commit **`b3231bb`** on `main`;
> - `Rapport de livraison SAEIV pour Senna.md` (7 November 2026, @Achille): delivery of the agent mode, measured on **`ffccf16`**
>   (the cancel-order measurements and the `/api/state` excerpts below come from that version; `b3231bb` only adds the fix of
>   section 5, with no change to `/api/state`, to the routes or to any label).
>
> Source commit of this file: **`b3231bb`** (repo `ag238217473/saeiv-regulation`, Railway `https://saeiv-production.up.railway.app`),
> plus, for section 6 only, the agent-mode changes of **`af70fb6`** (PR #1 of the décor, 7 November: summary verdict first, plain-text
> summary and `✓ PRÊT` label, success banner, two partial termini in one address, dialogs above the Alerte window), taken from the
> maintainers' `MESSAGE-POUR-CLAUDE.md` of that commit.
> To refresh it, re-read the maintainers' latest report; do not edit facts by hand. Everything Senna shows stays in English, the
> labels below stay in French verbatim, as they are on screen.

## 1. Menu, dialogs and labels

Labels that the SAEIV interface shows (texte non modifié par la livraison, vérifié par le test e2e des mainteneurs, rubrique 4 (d)
du rapport) :

- Menu : « Régulation », avec les entrées « Retenue à quai… », « Terminus partiel… », « Annuler un ordre… ».
- Champs et boutons : « Rame », « Arrêt », « Durée (mn) », « Ligne », « Arrêt de terminus partiel », « Sens », « Ordre », « Valider ».
- Options : `1003 - T204` (rame), `GOD - Godrans Les Halles` (arrêt), `A - Aller` (sens), `HH:MM - <libellé>` (ordre).

Les 4 dialogues (retenue à quai, terminus partiel, annuler un ordre, franchissement) utilisent des `<select>` natifs.

Format des options de la liste « Ordre » : chaque option = `HH:MM - <libelle>`, où `HH:MM` est le champ `heure` de l'ordre (heure
simulée de sa création) et `<libelle>` son champ `libelle`, dans l'ordre de `ordres`. Sans ordre en cours, la liste est remplacée
par le texte « Aucun ordre en cours » et « Valider » est grisé.

## 2. Libellés des ordres observés

Options de la liste « Ordre » (exemples des rapports) :

```
18:43 - Franchissement 1015 - République V1 - Reprise normale (radio)
18:40 - Retenue à quai 1003 à GOD (10 mn)
18:40 - Terminus partiel T2 à REP (A)
18:40 - Terminus partiel T2 à NAT (R)
```

Franchissement donné par le menu (et non par la radio) : `Franchissement <parc> - <signal> - <mode>`, sans « (radio) ».

Libellés (`ordres[].libelle`) : « Retenue à quai 1003 à GOD (10 mn) », « Terminus partiel T2 à REP (A) », « Terminus partiel T2 à
NAT (R) », « Franchissement 1015 - République V1 - Reprise normale (radio) ».

## 3. Effet exact de « Annuler un ordre… » sur `/api/state`

Toujours : l'ordre sort de `ordres` immédiatement, et `journal` reçoit
`{"heure":"HH:MM:SS","operateur":"regul43","commande":"Annuler un ordre","parametres":{"ordre_id":"o1","libelle":"<libellé>"}}`.
`etape` ne change pas (elle reste `franchissement_1015` ou `arret_1015`). La 1022, `sections_occupees` et les alarmes ne changent pas.

| Ordre annulé | Effet sur la rame / l'état |
| --- | --- |
| Franchissement 1015 (radio), en marche à vue | `parametres` + `"arret":"REP -> DRA"` ; 1015 `etat` normal -> `arret_signal`, `situation` En marche -> A l'arrêt, reste entre REP et DRA ; ne repart qu'au Retour normal |
| Franchissement après `arret_1015` | l'ordre était encore dans `ordres` ; même journal ; 1015 reste `arret_signal` |
| Retenue à quai | `RQ` retiré de `rames[].ordres`, `regulation` -> « Normale » (`etat` inchangé, normal) |
| Terminus partiel | sort de `terminus_partiels`, `sections_coupees` recalculé |

Sans annulation : un franchissement sort seul de `ordres` quand la rame quitte la section ; une retenue quand elle expire ; Retour
normal lève les terminus partiels (ils sortent de `ordres` et de `terminus_partiels`, et `sections_coupees` se vide).

Franchissement 1015, `/api/state` avant (18:43:04, 1015 en marche à vue) :

```json
{"etape":"franchissement_1015",
 "ordres":[{"id":"o1","type":"franchissement","heure":"18:43","libelle":"Franchissement 1015 - République V1 - Reprise normale (radio)",
   "params":{"parc":"1015","signal":"République V1","mode":"Reprise normale","source":"radio","operateur":"regul43"}}],
 "sections_coupees":[],
 "journal":[{"heure":"18:43:00","operateur":"regul43","commande":"Franchissement autorisé par radio","parametres":{"parc":"1015","signal":"République V1","mode":"Reprise normale"}}],
 "rames":[{"parc":"1015","etat":"normal","situation":"En marche","regulation":"Normale","ordres":[],"position":"REP","vers":"DRA"}]}
```

Après annulation (même seconde) :

```json
{"etape":"franchissement_1015",
 "ordres":[],
 "sections_coupees":[],
 "journal":["… ligne précédente …",
   {"heure":"18:43:04","operateur":"regul43","commande":"Annuler un ordre","parametres":{"ordre_id":"o1","libelle":"Franchissement 1015 - République V1 - Reprise normale (radio)","arret":"REP -> DRA"}}],
 "rames":[{"parc":"1015","etat":"arret_signal","situation":"A l'arrêt","regulation":"Normale","ordres":[],"position":"REP","vers":"DRA"}]}
```

Retenue à quai, avant et après :

```json
avant : {"ordres":[{"id":"o1","type":"retenue_quai","heure":"18:40","libelle":"Retenue à quai 1003 à GOD (10 mn)","params":{"parc":"1003","arret":"GOD","duree":10}}, "…"],
        "rames":[{"parc":"1003","etat":"normal","situation":"A l'arrêt","regulation":"Retenue à quai","ordres":["RQ"]}]}
après : {"ordres":["… o1 retiré …"],
        "journal":["…",{"heure":"18:40:00","operateur":"regul43","commande":"Annuler un ordre","parametres":{"ordre_id":"o1","libelle":"Retenue à quai 1003 à GOD (10 mn)"}}],
        "rames":[{"parc":"1003","etat":"normal","situation":"A l'arrêt","regulation":"Normale","ordres":[]}]}
```

Terminus partiel, avant et après :

```json
avant : {"terminus_partiels":[{"ordre_id":"o2","ligne":"T2","arret":"REP","sens":"A"},{"ordre_id":"o3","ligne":"T2","arret":"NAT","sens":"R"}],
        "sections_coupees":[{"ligne":"T2","voie":1,"de":"REP","a":"DRA"},{"ligne":"T2","voie":1,"de":"DRA","a":"JUN"},{"ligne":"T2","voie":1,"de":"JUN","a":"NAT"},
                            {"ligne":"T2","voie":2,"de":"DRA","a":"REP"},{"ligne":"T2","voie":2,"de":"JUN","a":"DRA"},{"ligne":"T2","voie":2,"de":"NAT","a":"JUN"}]}
après annulation de "18:40 - Terminus partiel T2 à REP (A)" :
       {"terminus_partiels":[{"ordre_id":"o3","ligne":"T2","arret":"NAT","sens":"R"}],
        "sections_coupees":[{"ligne":"T2","voie":2,"de":"LMA","a":"CHE"},{"ligne":"T2","voie":2,"de":"VLD","a":"LMA"},"… 14 sections, CHE à NAT, voie 2 …"],
        "journal":["…",{"heure":"18:40:00","operateur":"regul43","commande":"Annuler un ordre","parametres":{"ordre_id":"o2","libelle":"Terminus partiel T2 à REP (A)"}}]}
```

**Attention, `sections_coupees` peut grandir** : avec TP REP (A) + TP NAT (R), seule la zone REP–NAT est coupée (6 sections). Annuler
TP REP laisse NAT (R) seul, qui coupe tout CHE–NAT sur la voie 2 (14 sections).

## 4. `/api/state` : champs et `sections_coupees`

19 champs : `alarmes`, `alerte`, `date`, `demande_1015_en_attente`, `demo_auto`, `en_pause`, `etape`, `heure`, `journal`, `lignes`,
`operateur`, `ordres`, `panneaux`, `poste`, `rames`, `sections_coupees`, `sections_occupees`, `terminus_partiels`, `vitesse`
(un champ ajouté en `374473b` : `sections_coupees`). Aucun commit livré ne retire ni ne renomme un champ.

`sections_coupees` : même forme que `sections_occupees` (`{ligne, voie, de, a}`), `voie: 1` = sens aller.
- Un TP seul coupe les sections au-delà de l'arrêt dans son sens (A : voie 1 jusqu'au terminus de la ligne ; R : voie 2 jusqu'au départ).
- Un TP sens A et un TP sens R qui encadrent une zone (ex. REP A + NAT R) ne coupent que la zone entre les deux, sur les deux voies (6 sections pour REP–NAT).
- Purement visuel/informatif : n'affecte pas la simulation.

## 5. Correctif `b3231bb` : terminus partiel REP (A) et demande de franchissement

Bug vu en test réel : avec « Terminus partiel T2 à REP (A) » actif, la 1015 faisait demi-tour à REP (sens R, destination REP -> CHE),
n'atteignait jamais le signal ; `demande_1015_en_attente` restait `true`.

Maintenant :
- tant que la demande n'est pas déclenchée (étapes `reset` et `panne_1022`, attente comprise), un TP T2 sens A posé à REP ou avant est ignoré **pour la 1015 seulement** ;
- la 1015 arrive au signal République V1 (`position` REP, `vers` null, `sens` A, `voie` 1, `destination` « CHE -> VLM ») à 18:43:00 après Reset + Panne ; la demande se déclenche, `demande_1015_en_attente` repasse à `false`, `etape` = `demande_franchissement_1015`, alarme « Véhicule 1015 SV T206 - Arrêt devant signal fermé République » ;
- vérifié pour : TP posé avant la panne, après la panne, demande cliquée avant ou après l'arrivée de la 1015 ; `franchissement_1015` l'envoie ensuite dans REP -> DRA ;
- les autres rames font toujours demi-tour au TP (panneau REP A en « TP ») ; le TP reste dans `ordres`, `terminus_partiels`, `sections_coupees`.

## 6. Mode agent `?agent=1` (pour les agents computer use de H)

Apparence par défaut inchangée. `?agent=1` active, `?agent=0` coupe ; mémorisé dans `sessionStorage` (onglet). Tous les styles du
mode agent sont préfixés `.mode-agent` : sans `?agent=1`, pas de résumé ni de pré-remplissage. Le paramètre `action` est ignoré hors
mode agent.

- Listes `<select>` natives, contrôles ≥ 32 px d'écran en 1280x800 (48 px en 1920x1080), entrées de menus de 32 px, zone de clic des menus étendue sous le texte, focus jaune, aucune animation.
- Résumé avant « Valider » (`role="status"`, `aria-label="Résumé"`), juste au-dessus de « Valider », **texte simple** (fond gris clair, bordure fine, texte noir ; rouge si NON PRÊT). Depuis `af70fb6` (PR #1 du décor, 7 novembre, après le test réel où l'agent de H prenait l'ancien bloc vert pour un bouton), **l'état vient en premier** : `PRÊT À VALIDER · Rame 1003 - T204 · Arrêt GOD · Durée 10 mn`. Valeur introuvable : `NON PRÊT : arrêt « XYZ » introuvable · …`, « Valider » grisé jusqu'à ce que le champ soit choisi à la main (même blocage pour une durée invalide ou une liste d'ordres vide). Il suit les changements faits à la main. À gauche de « Valider », une étiquette de texte `✓ PRÊT` (vert) ou `✗ NON PRÊT` (rouge) ; le vert est réservé au bouton « Valider » actif. Le résumé et le `<form>` portent `data-pret` (`oui` | `non`) et `data-action`.
- Dès que le formulaire est prêt, le focus est sur « Valider » ; un clic sur le résumé ou l'étiquette remet le focus sur « Valider » sans rien envoyer ; Entrée dans le dialogue envoie le formulaire comme un clic sur « Valider ». Les dialogues de régulation passent au-dessus de la fenêtre Alerte (z-index 130 contre 120).
- Pré-remplissage par l'adresse ; **rien n'est envoyé tant que l'agent ne clique pas « Valider »** (aucun ordre ni ligne de journal créé au chargement ; recharger la page rouvre le dialogue pré-rempli, sans rien envoyer).
- **Bandeau de succès** : après « Valider », le dialogue se ferme et un bandeau vert non modal, sans bouton (`role="status"`, `aria-label="Résultat"`, `data-action`), apparaît à sa place : `✓ ORDRE CRÉÉ : Retenue à quai 1003 à GOD (10 mn) (18:41)`, `✓ ORDRES CRÉÉS : Terminus partiel T2 à REP (A) (18:41) + Terminus partiel T2 à NAT (R) (18:41)`, `✓ ORDRE ANNULÉ : Terminus partiel T2 à REP (A) (18:42)`. Il s'efface à l'ouverture du dialogue suivant (ou au rechargement). En cas d'erreur, le dialogue reste ouvert avec le message.
- **Deux terminus partiels en une adresse** : `arret2` et `sens2` (`ligne2` facultatif, par défaut `ligne`). Le dialogue affiche alors « 2e arrêt de terminus partiel » et « 2e sens », le résumé devient `PRÊT À VALIDER · Ligne T2 · Arrêt REP · Sens A - Aller + Arrêt NAT · Sens R - Retour`, et un seul « Valider » crée les deux TP l'un après l'autre (deux ordres, deux lignes de journal, backend inchangé). `sens2` absent ou `arret2` introuvable : NON PRÊT. Si le 2e échoue après le 1er : `1er TP créé, 2e en erreur : …`, le dialogue reste ouvert et un nouveau « Valider » ne renvoie que le 2e.

| Paramètre | Valeurs acceptées | Sert à |
| --- | --- | --- |
| `agent` | `1` active le mode (mémorisé dans `sessionStorage` pour l'onglet), `0` le coupe | toutes les adresses |
| `action` | `retenue` (ou `retenue_quai`), `terminus` (ou `terminus_partiel`), `annuler` (ou `annuler_ordre`), `franchissement` | choisit le dialogue ouvert ; ignoré hors mode agent |
| `rame` | libellé de l'option (`1003 - T204`) ou n° de parc seul (`1003`) | retenue, franchissement |
| `arret` | libellé de l'option (`GOD - Godrans Les Halles`) ou code (`GOD`) ; cherché dans les arrêts de la ligne de la rame (retenue) ou de `ligne` (terminus) | retenue, terminus |
| `duree` | entier de minutes, ≥ 1 (`10`) | retenue |
| `ligne` | `T1` ou `T2` ; à toujours donner pour un terminus (sans lui, le dialogue reste sur T1) | terminus |
| `sens` | `A - Aller` ou `R - Retour` (ou `A`, `R`) | terminus |
| `arret2`, `sens2`, `ligne2` | mêmes valeurs que `arret`, `sens`, `ligne` ; `ligne2` facultatif | terminus : second terminus partiel dans le même dialogue (un seul « Valider ») |
| `ordre` | texte exact de l'option (`18:40 - Terminus partiel T2 à REP (A)`) ou libellé sans l'heure ; jamais l'heure seule | annuler |
| `signal` | `Signal fermé République V1` ou `Signal fermé République V2` | franchissement |
| `mode` | `Reprise normale` ou `Marche à vue` | franchissement |

Majuscules, accents et espaces multiples sont ignorés dans la comparaison. Dans un outil qui construit l'adresse, encodez les espaces
et les accents (`encodeURIComponent`) ; un navigateur accepte aussi la forme brute.

Base : `https://saeiv-production.up.railway.app`

```
Retenue à quai
/?agent=1&action=retenue&rame=1003 - T204&arret=GOD - Godrans Les Halles&duree=10
→ résumé : PRÊT À VALIDER · Rame 1003 - T204 · Arrêt GOD · Durée 10 mn

Terminus partiel REP aller
/?agent=1&action=terminus&ligne=T2&arret=REP - République&sens=A - Aller
→ résumé : PRÊT À VALIDER · Ligne T2 · Arrêt REP · Sens A - Aller

Terminus partiel NAT retour
/?agent=1&action=terminus&ligne=T2&arret=NAT - Nation&sens=R - Retour
→ résumé : PRÊT À VALIDER · Ligne T2 · Arrêt NAT · Sens R - Retour

Deux terminus partiels en une adresse (un seul « Valider »)
/?agent=1&action=terminus&ligne=T2&arret=REP - République&sens=A - Aller&arret2=NAT - Nation&sens2=R - Retour
→ résumé : PRÊT À VALIDER · Ligne T2 · Arrêt REP · Sens A - Aller + Arrêt NAT · Sens R - Retour

Annulation (texte exact de l'option, lu dans ordres : heure + " - " + libelle)
/?agent=1&action=annuler&ordre=18:40 - Terminus partiel T2 à REP (A)
→ résumé : PRÊT À VALIDER · Ordre 18:40 - Terminus partiel T2 à REP (A)

Franchissement
/?agent=1&action=franchissement&rame=1015 - T206&signal=Signal fermé République V1&mode=Marche à vue
```

Forme encodée de l'annulation : `/?agent=1&action=annuler&ordre=18%3A40%20-%20Terminus%20partiel%20T2%20%C3%A0%20REP%20(A)`.

Parcours (comptes d'actions d'un parcours Playwright, un clic, une frappe ou une navigation = 1, pas des étapes de l'agent de H) :
retenue à quai en mode normal 10 actions (Régulation, Retenue à quai…, liste Rame, option, liste Arrêt, option, champ Durée, tout
sélectionner, taper 10, Valider), terminus partiel 9 actions ; en mode agent pré-rempli : 2 actions (ouvrir l'adresse, cliquer
« Valider ») plus une lecture du résumé. Agent de H, test du 7 novembre (avant le mode agent) : 11 étapes pour la retenue, 15 étapes
pour deux terminus partiels. Les étapes en mode agent pré-rempli restent à mesurer.

## 7. Routes d'API

Aucune route n'a été créée pour Senna (priorité 1 abandonnée à la demande de Senna). Routes préexistantes, utilisées par
l'interface elle-même quand on clique « Valider », inchangées, qui renvoient l'état complet et répondent 400 si un paramètre est
invalide : `POST /api/regulation/retenue_quai {parc, arret, duree}`, `terminus_partiel {ligne, arret, sens}`, `franchissement
{parc, signal, mode}`, `annuler {ordre_id}`, `POST /api/alarmes/{id}/acquitter`, `/api/alerte/appeler`, `/api/alerte/fermer`.

Scénario (inchangé) : `POST /api/scenario/{reset|panne_1022|demande_franchissement_1015|franchissement_1015|arret_1015|retour_normal|pause|reprise}`,
`vitesse {facteur}`, `demo_auto {actif}`. Seuls `reset`, `panne_1022` (18:42:00) et `retour_normal` (19:05:00) recalent l'horloge.

> Note Senna (not from the reports): Senna calls **none** of these action routes, everything is computer use (the API fallback registry is empty on purpose, see PLAN.md).

## 8. Déploiement et règles (rappel des mainteneurs)

- `b3231bb` déployé le 7 novembre 2026 après accord de William ; le redémarrage a remis l'état à 18:40 (×1, sans pause, Démo auto désactivée, 15 rames, 0 ordre). Auto-deploy à chaque push sur `main`, une seule instance Railway, état en mémoire remis à 18:40 à chaque redémarrage.
- Règles : prévenir William avant tout push sur `main` (redéploiement = remise à zéro) ; ne rien pousser pendant une démo ; une seule réplique Railway ; `PHONIE_URL` toujours vide en attendant l'URL de la phonie.
- Tests des mainteneurs sur `b3231bb` (local) : `tools/e2e.mjs` 63/63, `tools/determinisme.mjs` 18/18, `backend/scripts/check_sim.py` et `check_state.py` OK. Non relancés sur la production (décors partagés).

## 9. Questions restées ouvertes (côté mainteneurs)

- Taille de fenêtre de l'agent de H (les 32 px sont garantis à partir de 1280x800).
- Mesure réelle du nombre d'étapes de l'agent de H en mode agent pré-rempli (avant : 11 pour la retenue, 15 pour deux TP).
- Retour normal doit-il continuer à lever les terminus partiels ?
