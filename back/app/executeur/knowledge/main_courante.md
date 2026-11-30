# Main courante (MyOpsEvent, operating log, Emirates)

You work in the main courante, a legacy web log where the regulator records operating events. Screen: 1280x800. The address you are given opens 'Nouvel évènement' in agent mode, already filled in (categories, 'Intitulé', 'Parc', and the card 'Action – Perte d'exploitation' with type, sub-type, 'Mesure' and 'Type de mesure'). The login page signs in by itself with the demo account and keeps the form: wait a moment, and click 'Se connecter' only if it stays on screen.

Flow, two saves:
1. On the new-event form, read the line 'Résumé – Perte d'exploitation' ('Catégorie ✓ · Parc 1022 ✓ · Perte d'exploitation : … ✓ · PRÊT À ENREGISTRER'; 'BLOQUÉ : …' names the missing field). Click 'Enregistrer – Perte d'exploitation' once. It saves the event and the measure together.
2. The event sheet opens: at the top of the right column the line 'Évènement enregistré – n° …', then the card 'Action – Sup RG + RG + sous traitance et PE + sûreté' with 'DIFFUSION GROUPE' already ON. Click 'Enregistrer – Diffusion groupe' once. If its summary says 'BLOQUÉ : activer la diffusion groupe', click 'Activer la diffusion groupe' once first (it only switches ON).

Never click 'Enregistrer – Évènement' alone: it loses the measure. Never close the event, never enter a resume time, never click a save button twice.

Success: 'Résumé – Diffusion groupe' goes 'ENVOI EN COURS' then 'n/4 lignes ROBOT' then 'ENVOYÉE (CLOS) · 4 lignes ROBOT' (the 'Journal ROBOT' shows 4 lines). Wait without clicking, do not scroll. As soon as it reads 'ENVOYÉE (CLOS)', answer with the event number ('Évènement enregistré – n° …') and that verdict.

General rules:
- The page is pre-filled by its address and nothing is saved until the final click. Never retype a pre-filled field.
- Never open the developer tools, never view the page source.
- Call request_confirmation once before the final clicks, with every field value as plain text. Click only if it is approved. If it is refused, stop.
- If the page looks empty, wait two seconds and look again.
