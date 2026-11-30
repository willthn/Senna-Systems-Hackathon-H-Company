# Tram broken down on the line

`procedure_id: proc_tram_breakdown`

> Written from standard tramway operating practice (no PCC documentation available).
> Legacy PCC software labels (SAEIV, SIV, main courante) are quoted verbatim in French.

## Purpose

Protect the passengers and the immobilised tram, keep every other tram out of the blocked
section, keep the rest of the line running in degraded mode and inform passengers, until the
tram is restarted or towed away and the section is freed.

## Triggers

- SAEIV alarm: traction fault on a tram (tram immobilised between two stops).
- Urgent radio/phone call from the driver reporting a breakdown.
- The section the tram stands on appears in SAEIV `sections_occupees`
  (`{ligne, voie, de, a}`, shown as "REP-DRA V1") and stays occupied.

## Questions to ask the driver

1. Where exactly is the tram?
2. How many passengers are on board?
3. Any injuries?
4. Are the doors closed?
5. Has a reset been attempted?

## Steps

1. **Tell the driver to stay on board, keep the doors closed and make an announcement**
   — passengers are safest inside the tram; closed doors and a clear announcement prevent an uncontrolled evacuation onto the track.
2. **Hold the next tram behind at the next stop ahead of it**
   — a tram held at a platform keeps its passengers able to get off, instead of queuing behind the breakdown between two stops.
3. **Set partial terminus on each side of the blocked section**
   — trams turn back before the blocked section, so both ends of the line keep running.
4. **Inform passengers with the replacement routes**
   — passengers on the whole line need to know where it is cut and where trams turn back, to continue their journey.
5. **Log the event in the main courante**
   — every operating incident is recorded with its time, location and actions taken.
6. **Send the field supervisor on site**
   — someone on site assists the driver and passengers and coordinates with maintenance.
7. **Never authorise a tram into the occupied section**
   — a second tram entering the section would run into the immobilised tram: risk of collision.

## Expected actions in the legacy software

Senna reads positions, sections and lists in each software's `GET /api/state`; H agents only
click. Each action asks for confirmation before its final click.

### 1. Hold the next tram behind — target `saeiv`

- Rule: find the tram running behind the broken-down one in the same direction, read its
  `position` and `vers` in the SAEIV state, and hold it at the **next stop ahead of it**
  (never at a stop it has already passed).
- SAEIV: menu 'Régulation' > 'Retenue à quai…'
  - 'Rame': the tram, format "1003 - T204" (parc - SV)
  - 'Arrêt': the stop, format "GOD - Godrans Les Halles" (code - name)
  - 'Durée (mn)': hold duration in minutes (e.g. 10)
  - 'Valider'

### 2. Partial terminus on each side of the blocked section — target `saeiv`

- One partial terminus per direction, at a stop where trams can turn back before the blocked
  section.
- SAEIV: menu 'Régulation' > 'Terminus partiel…' (once per direction)
  - 'Ligne': e.g. "T2"
  - 'Arrêt de terminus partiel': e.g. "REP - République"
  - 'Sens': "A - Aller" or "R - Retour"
  - 'Valider'

### 3. Passenger message — target `siv`

- The message is a fixed English text (< 120 characters), typed as is (no library
  template) and shown on the whole T2 line. Demo text: "T2 disrupted between République
  and Nation (tram breakdown). Trams turn back at République and Nation."
- Labels and click path from `contrat/libelles-siv.md` (window 'Messagerie voyageurs'):
  - In the 'Messagerie' block, click the radio button 'Ligne', then choose 'T2' in the list
    'Ligne (champ)'.
  - Click in the text area 'Texte du message' and type the message.
  - In the row 'Supports :' tick 'BIV TRAM', 'BIV WEB' and 'VEH TTS'.
  - Tick 'Bornes', then click 'Choisir les bornes'.
  - In the window 'Sélection des bornes', scroll down and tick 'Toute la ligne T2', then
    click the 'Valider' of that window (aria-label 'Valider (sélection des bornes)'), never
    the 'Valider' of the library.
  - Final click: 'Envoyer'.
- Check in SIV `GET /api/state`: `messages[0]` has `actif: "Oui"`,
  `supports: ["BIV TRAM", "BIV WEB", "VEH TTS"]`, `lignes: ["T2"]`.

### 4. Main courante event — target `main_courante`

- Labels and click path from `contrat/libelles-main-courante.md` (MyOpsEvent):
  - Log in on `/login`: 'regul43' in 'Identifiant', 'demo' in 'Mot de passe', then
    'Se connecter'.
  - Click the icon 'Nouvel évènement' at the top.
  - 'Catégorie principale': 'Matériel/Infrastructure', then 'Catégorie détaillée':
    'PANNE TRAM > DÉFAUT TRACTION'.
  - 'Intitulé': a short English description (tram, service, location, passengers,
    injuries, supervisor sent).
  - 'Parc': '1022'. 'Ligne', 'SA', 'SV', 'Direction' and 'Matricule' fill in by themselves:
    never retype the matricule.
  - Card 'Action – Perte d'exploitation': 'Type de non-réalisation' = 'Matériel',
    'Sous-type de non-réalisation' = 'Panne matériel', 'Mesure' = '12', 'Type de mesure'
    stays 'KM PERDU'. Click the button with aria-label 'Enregistrer – Perte d'exploitation'
    (this creates the event).
  - Card 'Action – Sup RG + RG + sous traitance et PE + sûreté': switch on
    'DIFFUSION GROUPE', then click 'Enregistrer – Diffusion groupe'. The 'Journal ROBOT'
    fills in with 4 lines in about 8 seconds.
  - Never click a button by its visible text 'Enregistrer' alone: three of them share that
    text, use the aria-label.
- The main courante event stays open during the incident: do not fill 'Heure de reprise
  d'exploitation' and do not click 'Clore l'évènement'.
- Check in main courante `GET /api/state`: the new event in `evenements` has `statut`
  "Ouvert", its Perte d'exploitation and diffusion actions have `clos: true`
  (`diffusion_groupe: true`) and `journal_robot` has 4 lines.

### 5. Call the field supervisor — target `call`

- David MERCIER, Agent de maîtrise terrain (AVSR), talky 68. Senna places the call itself
  (not an H agent).
- If the tram cannot be restarted, the supervisor brings in on-call tram maintenance
  (Élodie CARON, talky 71).

## Prohibitions

- Never authorise any tram into the occupied section, by radio or in SAEIV, whatever the
  signal state or the driver's request (see `signal_pass_request.md`).
- Never let passengers evacuate onto the track without clearance from the field supervisor
  or maintenance on site.
- Never hold a tram at a stop it has already passed, or between two stops.
- Never tell the driver to leave the cab or attempt a repair outside the tram without
  supervisor/maintenance clearance.
- Never lift the hold or the partial terminus while the section is still occupied.

## Exit criteria

- The section is freed: it no longer appears in SAEIV `sections_occupees`.
- The alarms are acknowledged.
- In the demo this is the SAEIV step `retour_normal` (19:05): "section REP-DRA libérée,
  alarmes acquittées". Then lift the holds and partial terminus, remove the SIV message
  ('Supprimer') and close the main courante event (fill 'Heure de reprise d'exploitation',
  then 'Clore l'évènement').
