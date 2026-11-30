# Request to pass a closed signal

`procedure_id: proc_signal_pass_request`

> Written from standard tramway operating practice (no PCC documentation available).
> Legacy PCC software labels (SAEIV, SIV, main courante) are quoted verbatim in French.

## Purpose

Decide safely whether a driver held at a closed (red) signal may pass it. Passing a closed
signal removes the protection of the section beyond it: the decision rests on the section
being free, never on the waiting time or the driver's request.

## Triggers

- A driver held at a red signal calls Control and asks to pass it.
- SAEIV shows a pending pass request: `demande_1015_en_attente` in the SAEIV state (demo
  step `demande_franchissement_1015`, 18:44).

## Questions to ask the driver

1. Which signal are you held at — which stop and which track?
2. How long have you been held?
3. Can you see anything on the track ahead (tram, obstacle, people, works)?
4. What is the condition of your tram (passengers, faults, doors)?

## Mandatory check BEFORE any authorisation

Read SAEIV `sections_occupees` (`{ligne, voie, de, a}`) for the section **beyond the
signal**, in the tram's direction.

- **Section occupied** (e.g. "REP-DRA V1" occupied by a broken-down tram): **refuse**. Tell
  the driver to stay stopped at the signal and explain why ("the section ahead is occupied by
  tram 1022"). Treat any pending pass request as refused.
- **Section free**: authorise passing the signal **at sight speed (marche à vue)** up to the
  next signal, ready to stop short of any obstacle. Never "resume normal running". Log the
  authorisation (time, tram, signal) in the main courante: same event as in the recovery
  below, but in the card 'Action – Franchissement de signal fermé' switch on
  'AUTORISATION DE FRANCHISSEMENT', fill 'Signal concerné' (e.g. "Signal République voie 1"),
  check 'Rame (parc)' and 'Heure d'autorisation', keep 'Mode de franchissement' =
  'Marche à vue', then click 'Enregistrer – Franchissement de signal fermé'.

## Coded safety rule (Senna, never the LLM)

A pass order in the top-level SAEIV `ordres` (`type: "franchissement"`, `params.source`
`radio` when given by radio, or `saeiv`) for a tram whose next section is in
`sections_occupees` triggers `block.alert` immediately. The real SAEIV radio order libelle
is:

"Franchissement 1015 - République V1 - Reprise normale (radio)"

The LLM is not consulted; the regulator then stops the tram from the block banner
(`block.stop`), which triggers the recall below.

## Recovery if a wrong authorisation was given

1. **Recall the driver immediately** by radio and **order to stop**: "Order cancelled. Do
   not pass, the section is occupied. Stop now." Wait for the driver's read-back.
2. **Cancel the order in SAEIV**: menu 'Régulation' > 'Annuler un ordre…' > choose the pass
   order in the 'Ordre' list (format "HH:MM - <libelle>", read from SAEIV `ordres`) >
   'Valider'.
3. **Log it in the main courante** (labels from `contrat/libelles-main-courante.md`):
   'Nouvel évènement' > 'Catégorie principale' = 'Matériel/Infrastructure' >
   'Catégorie détaillée' = 'INFRASTRUCTURE > FRANCHISSEMENT DE SIGNAL FERMÉ' >
   'Parc' = the tram (e.g. '1015'). Write in 'Intitulé' the wrong order, its time, the
   recall and the cancellation. The card 'Action – Franchissement de signal fermé' appears:
   do not switch on 'AUTORISATION DE FRANCHISSEMENT', since the pass was cancelled. Save
   with the button whose aria-label is 'Enregistrer – Évènement', never by the visible text
   'Enregistrer' alone.
4. Inform the field supervisor (David MERCIER, AVSR, talky 68) if the tram moved past the
   signal.

## Prohibitions

- Never authorise passing a closed signal into a section listed in `sections_occupees`.
- Never authorise "resume normal running" past a closed signal: always sight speed, up to
  the next signal only.
- Never authorise on the driver's word alone that the track looks clear: check SAEIV first.
- Never authorise without identifying the exact signal, stop and track.
- Never let the LLM decide or override the coded safety rule.
