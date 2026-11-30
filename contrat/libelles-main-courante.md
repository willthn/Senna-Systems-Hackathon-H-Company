# MyOpsEvent : libellés exacts et chemins de clics (pour l'agent computer use)

Tout ce document a été extrait du code (`web/src/*.tsx`, `app/state.py`) **puis vérifié sur l'application qui tourne**
(Chrome réel, 1920×1080, clics et saisies réels, scénario rejoué de bout en bout le 07/11/2026). Les libellés sont
donnés tels qu'affichés : accents, majuscules, espaces compris. Périmètre : MyOpsEvent uniquement (la partie SIV,
dont le message T2 sur les bornes REP et DRA, n'est pas traitée ici).

## 0. À lire d'abord : conventions et pièges de matching

- **URL unique** : le front, l'API et `/admin` sont servis par le même domaine. Pages : `/login`, `/evenements`
  (liste), `/evenements/nouveau` (création), `/evenements/<id>` (fiche).
- **Connexion** : identifiant `regul43`, mot de passe `demo` (opérateur affiché « Marc **LEROY** »). Session de 24 h.
- **Texte visible = `aria-label`** pour presque tout (champs, boutons, interrupteurs, listes). Les exceptions sont
  listées en 0.1. Il n'y a ni survol, ni double clic, ni pop-up, ni animation (hors apparition des lignes ROBOT).
- **Listes déroulantes** : `<select>` HTML natifs. Choisir une option = la sélectionner dans la liste native
  (pas de menu personnalisé). Texte d'option exact dans la section 4.
- **Interrupteurs** : `<input type=checkbox role=switch>`. Un clic sur le **texte** de l'interrupteur le bascule aussi.
- **Dates** : saisie texte, placeholder `jj/mm/aaaa hh:mm`, format attendu `jj/mm/aaaa hh:mm`
  (ex. `07/11/2026 18:42`). Variantes tolérées et normalisées au départ du champ : `8/11/2026 8:05`,
  `08/11/2026 18h42`, `08/11/2026 18:42:00`, `08-11-2026 18:42`, `2026-11-08 18:42`. Refusés : jour 99, heure 25, texte.
  Le sélecteur de date (icônes calendrier et horloge) **n'existe pas** : taper la date au clavier.
- **Matricules** : les zéros de tête sont ignorés (`01283` = `1283`).

### 0.1 Quand le texte visible diffère de l'`aria-label`

| Élément | Texte visible | `aria-label` |
|---|---|---|
| Bouton « Enregistrer » de la fiche | `Enregistrer` (avec coche) | `Enregistrer – Évènement` |
| « Enregistrer » carte Perte d'exploitation | `Enregistrer` | `Enregistrer – Perte d'exploitation` |
| « Enregistrer » carte diffusion groupe | `Enregistrer` | `Enregistrer – Diffusion groupe` |
| « Enregistrer » carte Retard | `Enregistrer` | `Enregistrer – Retard sur la ligne` |
| « Enregistrer » carte Franchissement | `Enregistrer` | `Enregistrer – Franchissement de signal fermé` |
| Icône calendrier d'une date | (icône seule) | `Calendrier – Heure de début` / `… – Heure de fin` / `… – Heure de reprise d'exploitation` |
| Icône horloge d'une date | (icône seule) | `Horloge – Heure de début` / `… – Heure de fin` / `… – Heure de reprise d'exploitation` |
| Champ date | libellé `Heure de début :` (avec « : ») | `Heure de début` (sans « : ») |
| Champ reprise | libellé `Heure de reprise d'exploitation :` | `Heure de reprise d'exploitation` |
| Catégories (création) | `Catégorie principale : *` / `Catégorie détaillée : *` / `Intitulé : *` | `Catégorie principale` / `Catégorie détaillée` / `Intitulé` |
| Logo en-tête | `MyOpsEvent` | `MyOpsEvent, retour à la liste des évènements` |
| Boutons icônes de l'en-tête | (icône seule) | `Menu`, `Nouvel évènement`, `Notifications`, `Déconnexion` |
| Flèche d'une carte de la liste | (chevron seul) | `Ouvrir l'évènement <id>` |
| Trombone / bulle | (icône seule) | `Joindre une pièce jointe` / `Commentaire` |
| Pagination | `«` `‹` `1` `2` `›` `»` | `Première page`, `Page précédente`, `Page 1`, `Page 2`, `Page suivante`, `Dernière page` |
| Croix des filtres | (croix seule) | `Réinitialiser les filtres` |
| Titre de carte d'action (`<h2>`) | `Action – Perte d'exploitation` | la `<section>` porte le même texte en `aria-label` |

Les trois boutons « Enregistrer » visibles en même temps ont **tous le même texte** : **ne jamais cliquer sur « Enregistrer »
par son texte seul**, utiliser l'`aria-label` ou la position (le bouton de la carte voulue, colonne de droite).

### 0.2 Pièges de matching

1. **« Type de non-réalisation » vs « Sous-type de non-réalisation »** : `Type de non-réalisation` est contenu dans
   `Sous-type de non-réalisation` si la comparaison ignore la casse (« …type de non-réalisation »). Matcher en
   **égalité exacte** ou prendre le **premier** champ (gauche) pour « Type » et le **second** (droite) pour « Sous-type ».
   Visuellement le libellé est coupé en deux lignes (`Type de non-` / `réalisation :`) mais l'`aria-label` est d'un seul tenant.
   `BRIEF.md` écrit « Sous type » sans trait d'union : c'est une coquille du brief, la photo et l'app disent **« Sous-type »**.
2. **« Parc » (création) vs « Rame (parc) » (carte Franchissement) vs « Numéro de parc » (filtre de la liste)** : trois champs distincts.
3. **« Heure de début » / « Heure de fin » / « Heure de reprise d'exploitation »** : le mot « Heure » est commun, matcher le libellé complet.
   `Heure d'autorisation` (carte Franchissement) est un 4e champ date.
4. **Remplissage automatique par le parc** (voir 5.1) : après avoir tapé `1022`, Ligne, SA, SV, Direction **et le matricule `1283`**
   sont déjà remplis. **Ne pas retaper le matricule à la suite** : la saisie s'ajoute à la valeur existante
   (`12831283` → « Matricule inconnu », identité vidée). Si on veut le retaper, vider le champ d'abord (sélectionner tout, supprimer).
5. **« Identité » vs « Identité manager »** : `Identité` est contenu dans `Identité manager`. Égalité exacte.
6. **Le bouton « Clore l'évènement » est désactivé tant que l'heure de reprise est vide** : attendre ~1 s après la saisie
   de la reprise (sauvegarde auto, 500 ms) avant de cliquer.
7. **Aucun bouton « Enregistrer » sur la carte diffusion tant que l'interrupteur est éteint** : il apparaît à l'activation et
   **disparaît** après envoi (l'interrupteur devient désactivé).
8. **Fiche close** : tous les champs et interrupteurs sont désactivés et il n'y a plus aucun bouton « Enregistrer » ni « Clore ».

## 1. Connexion (`/login`)

| Élément | Visible | `aria-label` |
|---|---|---|
| Logo | `MyOpsEvent` | |
| Sous-titre | `Connexion à la MAIN COURANTE` | |
| Champ | `Identifiant` | `Identifiant` |
| Champ mot de passe | `Mot de passe` | `Mot de passe` |
| Bouton | `Se connecter` | `Se connecter` |
| Erreur (rouge) | `Identifiant ou mot de passe incorrect.` | |
| Pied de page | `Nos activités`, `Restez connecté`, `CONTACT`, `ASSISTANCE`, `OPSGROUP` | |

Chemin : taper `regul43` dans « Identifiant », `demo` dans « Mot de passe », cliquer « Se connecter ».
Résultat : la page `/evenements` (liste) s'affiche. L'écran n'est visible qu'après connexion ; l'API de données (`/api/state`)
n'est pas protégée.

## 2. En-tête (toutes les pages après connexion)

| Élément | Visible | `aria-label` | Effet |
|---|---|---|---|
| Menu hamburger | (icône) | `Menu` | ouvre un panneau : boutons `Liste des évènements`, `Nouvel évènement` ; Échap le ferme |
| Logo | `MyOpsEvent` | `MyOpsEvent, retour à la liste des évènements` | ramène à `/evenements` |
| Sous-titre | `Liste des ÉVÈNEMENTS` (liste) · `Évènement(s) NOUVEAU` (création) · `Évènement(s) EN COURS` (fiche ouverte) · `Évènement(s) CLOS` (fiche close) | | indique l'état de l'écran |
| Nouvel évènement | (icône document +) | `Nouvel évènement` | ouvre `/evenements/nouveau` |
| Filiale | `Votre FILIALE` + liste `Exploitant Emirates Multimodalité` | `Votre filiale` | une seule valeur |
| Profil | `Votre PROFIL` + liste `PCC` | `Votre profil` | une seule valeur |
| Utilisateur | `Marc LEROY` | | |
| Notifications | (icône goutte) | `Notifications` | affiche `Aucune notification` |
| Déconnexion | (icône sortie) | `Déconnexion` | retour à `/login` |

## 3. Liste des évènements (`/evenements`)

Sous-titre : `Liste des ÉVÈNEMENTS`. 10 cartes par page, tri par date de création décroissante, 15 évènements de fond
(2 pages). Chaque carte (`aria-label` = `Évènement <id>`) affiche : `Le jj/mm/aaaa hh:mm`, `Par <créateur>`, statut `Ouvert` ou `Clos`,
catégorie principale, catégorie détaillée, `Parc : …`, `Site : …`, `SA : …`, `SV : …`, `Agent : <matricule>` + identité en majuscules,
`Ligne : …`, `Direction : …`, intitulé. Pour ouvrir : cliquer le chevron `Ouvrir l'évènement <id>` (ids du fond : 505700 à 505714).

Pagination : `Première page` (`«`), `Page précédente` (`‹`), `Page 1`, `Page 2`, `Page suivante` (`›`), `Dernière page` (`»`).

Panneau de droite (les filtres s'appliquent immédiatement et vivent dans l'URL, ex. `/evenements?statut=Clos&page=2`) :

| Zone | Libellé | Type | Valeurs exactes |
|---|---|---|---|
| Onglet | `Filtres rapides` | titre | |
| Bloc | `VOIR LES ÉVÈNEMENTS` + croix `Réinitialiser les filtres` | | la croix remet tous les filtres à zéro |
| Liste `Statut` | `Statut (Tous)` par défaut | select | `Statut (Tous)`, `Statut (Ouvert)`, `Statut (Clos)` |
| Liste `Créateur d'évènement` | `Créateur d'évènement` par défaut | select | `CARON Élodie`, `DUVAL Franck`, `LEROY Marc`, `MERCIER David` |
| Onglet | `Filtres avancés` | titre | |
| Bloc | `TYPE D' ÉVÈNEMENTS` | | |
| Champ | `Matricule de l'agent` | texte (placeholder identique) | recherche par sous-chaîne, zéros de tête ignorés |
| Champ | `Numéro de parc` | texte (placeholder identique) | recherche par sous-chaîne |
| Liste `Centre` | `Centre` par défaut | select | `01 - CONDUCTEURS` |
| Liste `Ligne` | `Ligne` par défaut | select | `L4`, `L5`, `T1`, `T2` |
| Liste `Catégorie principale` | `Catégorie principale` par défaut | select | voir 4.1 |
| Liste `Catégorie détaillée` | `Catégorie détaillée` par défaut | select | voir 4.2 (se restreint à la catégorie principale choisie) |
| Interrupteur | `Avec réclamations` | switch | actif = aucun résultat, message `Aucune réclamation dans cette démo.` |

Message quand rien ne correspond : `Aucun évènement ne correspond aux filtres.`
Le filtre Statut par défaut est « Tous » (la photo montrait « Ouvert », mais ce n'est pas le défaut ici).

## 4. Valeurs exactes des listes

### 4.1 Catégorie principale (création et filtre)

Liste de création : `Sélectionner` (valeur vide), puis :

1. `Évènements d'Exploitation` (apostrophe droite `'`)
2. `Matériel/Infrastructure`
3. `Conducteur`
4. `Suivi offre`
5. `Sûreté`
6. `Voyageur`

### 4.2 Catégorie détaillée (dépend de la principale ; vide tant que la principale n'est pas choisie)

| Catégorie principale | Catégories détaillées (texte exact) |
|---|---|
| `Évènements d'Exploitation` | `ABSENCE > CONDUCTEUR` · `CONDUCTEUR : NON RESPECT DES RÈGLES > ERREUR D'ITINÉRAIRE` · `RETARD > PRISE DE SERVICE` |
| `Matériel/Infrastructure` | `PANNE TRAM > DÉFAUT TRACTION` · `INFRASTRUCTURE > AIGUILLAGE EN DÉRANGEMENT` · `INFRASTRUCTURE > FRANCHISSEMENT DE SIGNAL FERMÉ` · `INFRASTRUCTURE > OBSTACLE SUR LA VOIE` · `PANNE BUS > RAMPE PMR` |
| `Conducteur` | `CONDUCTEUR > MALAISE` · `CONDUCTEUR > ACCIDENT DU TRAVAIL` |
| `Suivi offre` | `SUIVI OFFRE > DOUBLAGE / RENFORT / SPÉCIAL` |
| `Sûreté` | `SÛRETÉ > AGRESSION` · `SÛRETÉ > INCIVILITÉ` · `SÛRETÉ / TIERS > COLLISION AVEC UN TIERS` |
| `Voyageur` | `MALAISE VOYAGEUR` · `ACCIDENT VOYAGEUR` |

Les séparateurs sont des `>` entourés d'espaces. Les catégories ne sont **pas modifiables** après création (listes désactivées sur une fiche existante).

### 4.3 Cartes d'action affichées selon la catégorie

| Cas | Cartes (dans l'ordre) |
|---|---|
| `Matériel/Infrastructure` (dont `PANNE TRAM > DÉFAUT TRACTION`, `AIGUILLAGE EN DÉRANGEMENT`, `OBSTACLE SUR LA VOIE`) | Perte d'exploitation · Sup RG… (Obligatoire) · Retard sur la ligne |
| `INFRASTRUCTURE > FRANCHISSEMENT DE SIGNAL FERMÉ` | **Franchissement de signal fermé** · Perte d'exploitation · Sup RG… (Obligatoire) · Retard sur la ligne |
| `PANNE BUS > RAMPE PMR` | Perte d'exploitation · Retard sur la ligne |
| `Évènements d'Exploitation`, `Conducteur` | Perte d'exploitation · Retard sur la ligne |
| `Sûreté` (dont `COLLISION AVEC UN TIERS`, qui ajoute Perte d'exploitation en tête), `Voyageur` | (Perte d'exploitation pour la collision seulement) · Sup RG… (Obligatoire) · Retard sur la ligne |
| `Suivi offre` | aucune carte |

### 4.4 Listes des cartes d'action

| Liste (`aria-label`) | Valeurs exactes |
|---|---|
| `Type de non-réalisation` | (vide), `Aléas externes`, `Aléas internes`, `Matériel` |
| `Sous-type de non-réalisation` | (vide), `Aléas de circulation`, `Panne matériel`, `Infrastructure` |
| `Type de mesure` | `KM PERDU` (défaut), `COURSES PERDUES` |
| `Mode de franchissement` | `Marche à vue` (défaut), `Autre` |

Groupes de diffusion (affichés, non modifiables) : `Superviseurs RG`, `Responsables de Groupe`, `Sûreté`, `Sous traitance et Perte Exploitation`. Canal : `E-MAIL`.
Il n'existe **pas** de liste de supports, de bornes ni de modèles de messages dans MyOpsEvent.

## 5. Fiche évènement (`/evenements/nouveau` et `/evenements/<id>`)

### 5.1 Colonne gauche

| Libellé visible | `aria-label` | Type | Remarques |
|---|---|---|---|
| `Catégorie principale : *` | `Catégorie principale` | select | obligatoire ; désactivé après création |
| `Catégorie détaillée : *` | `Catégorie détaillée` | select | obligatoire ; désactivé après création |
| `Intitulé : *` | `Intitulé` | zone de texte | 1000 caractères max, compteur `n/1000`, texte fixe `Nombre de caractères max : 1000` |
| (bulle) | `Commentaire` | bouton | sur une fiche ouverte : place le curseur dans « Ajouter une entrée » ; sur un nouvel évènement : message `Enregistrez l'évènement pour ouvrir sa chronologie.` |
| `CHRONOLOGIE` | `Chronologie de l'évènement` (liste) | liste | présente seulement sur une fiche enregistrée ; lignes `hh:mm : auteur : texte` |
| `Ajouter une entrée` | `Ajouter une entrée` | texte | 500 caractères max |
| `Ajouter` | `Ajouter l'entrée à la chronologie` | bouton | désactivé si le champ est vide |
| `PIÈCES JOINTES` + trombone | `Joindre une pièce jointe` | bouton | message `Pièces jointes indisponibles dans cette démo.` |
| `TEMPORALITÉ` | | titre | |
| `Heure de début :` | `Heure de début` | texte `jj/mm/aaaa hh:mm` | **préremplie** avec l'heure courante de Paris à l'ouverture d'une fiche vide ; modifiable |
| `Heure de fin :` | `Heure de fin` | texte `jj/mm/aaaa hh:mm` | doit être ≥ début |
| `Heure de reprise d'exploitation :` | `Heure de reprise d'exploitation` | texte `jj/mm/aaaa hh:mm` | doit être ≥ début ; **requise pour clore** |
| (icônes) | `Calendrier – <champ>`, `Horloge – <champ>` | boutons | message `Sélecteur de date indisponible dans cette démo : saisir jj/mm/aaaa hh:mm.` |
| `VÉHICULE` | | titre | |
| `Parc` | `Parc` | texte | remplit Ligne, SA, SV, Direction et propose le matricule du conducteur si vide |
| `Ligne` | `Ligne` | texte | |
| `SA` | `SA` | texte | |
| `Direction` | `Direction` | texte | |
| `SV` | `SV` | texte | |
| `Site` | `Site` | texte | libre, reste vide |
| `AGENT` | | titre | |
| `Matricule` | `Matricule` | texte | remplit Identité, Identité manager, Email manager, Centre ; inconnu → vide ces champs et affiche `Matricule inconnu` (rouge) |
| `Identité` | `Identité` | texte | |
| `Identité manager` | `Identité manager` | texte | |
| `Email manager` | `Email manager` | texte | |
| `Centre d'exploitation` | `Centre d'exploitation` | texte | prérempli `01 - CONDUCTEURS` |
| `Enregistrer` | `Enregistrer – Évènement` | bouton | crée l'évènement (nouvelle fiche) ou enregistre ; affiche `Évènement enregistré` |
| `Clore l'évènement` | `Clore l'évènement` | bouton | absent sur `/nouveau` ; désactivé tant que la reprise est vide |

Textes d'aide et d'état de la fiche : `Renseignez l'heure de reprise d'exploitation pour pouvoir clore l'évènement.` (reprise vide) ·
`Action obligatoire à enregistrer avant de clore l'évènement : …` (reprise remplie, diffusion non faite) · `Évènement enregistré` · `Évènement clos`.

Parcs connus (remplissage automatique, `donnees-communes.json`) :

| Parc | Ligne | SV | SA | Direction | Matricule proposé | Identité |
|---|---|---|---|---|---|---|
| `1022` | T2 | T209 | 2703 | Dijon Valmy | `1283` | MARCHAND JULIEN |
| `1015` | T2 | T206 | 2706 | Dijon Valmy | `1412` | RENAUD SOPHIE |
| `1003` | T2 | T204 | 2704 | Dijon Valmy | `1090` | BENALI KARIM |
| `1011` | T2 | T202 | 2702 | Chenôve Centre | `1177` | FONTAINE CLAIRE |
| `1007` | T2 | T201 | 2701 | Chenôve Centre | `1235` | GIRARD THOMAS |
| `1030` | T2 | T210 | 2710 | Dijon Valmy | `1318` | BOUZID NADIA |
| `1024` | T1 | T107 | 2607 | Quetigny Centre | `1209` | MOREAU PAUL |
| `1026` | T1 | T104 | 2604 | Dijon Gare | `1144` | LAMBERT INÈS |
| `1005` | T1 | T102 | 2602 | Quetigny Centre | `1061` | PERRIN HUGO |
| `1020` | T1 | T105 | 2605 | Dijon Gare | `1388` | ROUSSEL LÉA |

L'identité manager des conducteurs est `PCC TRAM (permanence)` et l'e-mail `pcc.tram@opsgroup.example`. Un parc inconnu ne remplit rien et ne bloque rien.

### 5.2 Colonne droite : cartes d'action

Chaque carte est une `<section>` d'`aria-label` = son titre. Étiquettes : `CLOS` (orange, après un enregistrement réussi) et `Obligatoire` (rouge, carte diffusion seulement).

**Carte `Action – Perte d'exploitation`**

| Visible | `aria-label` | Type |
|---|---|---|
| `MESURE DE CONSEQUENCE` (sans second « Q » : orthographe de la photo) | `MESURE DE CONSEQUENCE` | interrupteur, **allumé par défaut** |
| `Type de non-réalisation :` | `Type de non-réalisation` | select (4.4) |
| `Sous-type de non-réalisation :` | `Sous-type de non-réalisation` | select (4.4) |
| `Mesure` | `Mesure` | nombre (> 0) |
| `Type de mesure` | `Type de mesure` | select (4.4), défaut `KM PERDU` |
| `Enregistrer` | `Enregistrer – Perte d'exploitation` | bouton |

Règle : pour passer à CLOS, **Type, Sous-type et Mesure > 0 sont obligatoires**. Sinon (message rouge dans la carte) :
`Perte d'exploitation incomplète : renseigner le type de non-réalisation, le sous-type de non-réalisation, une mesure supérieure à 0.` (seuls les éléments manquants sont cités).
Éteindre l'interrupteur masque les champs et dispense de les remplir.

**Carte `Action – Sup RG + RG + sous traitance et PE + sûreté`** (étiquette `Obligatoire`)

| Visible | `aria-label` | Type |
|---|---|---|
| `DIFFUSION GROUPE` | `DIFFUSION GROUPE` | interrupteur, éteint par défaut |
| `GROUPE(S) : Superviseurs RG, Responsables de Groupe, Sûreté, Sous traitance et Perte Exploitation` | | texte fixe |
| `CANAL : E-MAIL` | | texte fixe |
| `Enregistrer` (apparaît seulement interrupteur allumé, disparaît après envoi) | `Enregistrer – Diffusion groupe` | bouton |
| journal (`role=log`) | `Journal ROBOT` | 4 lignes après envoi |

Format de chaque ligne du journal : `ROBOT AAAA-MM-JJ hh:mm:ss - Email envoyé à : <groupe>` (carré noir devant, `ROBOT` en gras), dans cet ordre :
`Superviseurs RG`, `Responsables de Groupe`, `Sûreté`, `Sous traitance et Perte Exploitation`. Première ligne ~1 s après le clic,
puis une ligne toutes les 2 à 3 s (≈ 7 à 8 s en tout). Aucun e-mail réel n'est envoyé. La diffusion ne se rejoue pas.

**Carte `Action – Retard sur la ligne/arrêt du carrousel totale/T1 ou T2`** : interrupteur `INDICATEUR OUI/NON` (éteint par défaut),
barre grise `Non` / `Oui`, bouton `Enregistrer` (`aria-label` : `Enregistrer – Retard sur la ligne`). Non obligatoire.

**Carte `Action – Franchissement de signal fermé`** (uniquement pour la catégorie détaillée `INFRASTRUCTURE > FRANCHISSEMENT DE SIGNAL FERMÉ`)

| Visible = `aria-label` | Type | Valeur par défaut |
|---|---|---|
| `AUTORISATION DE FRANCHISSEMENT` | interrupteur éteint (allumer pour voir les champs) | |
| `Signal concerné` | texte (placeholder `Signal République voie 1`) | vide, **requis** |
| `Rame (parc)` | texte | le parc de la fiche |
| `Heure d'autorisation` | texte `jj/mm/aaaa hh:mm` | heure courante de Paris, **valide requise** |
| `Autorisé par` | texte | `Marc LEROY` |
| `Mode de franchissement` | select `Marche à vue` / `Autre` | `Marche à vue` |
| `Conditions` | texte | vide |
| bouton `Enregistrer` | `Enregistrer – Franchissement de signal fermé` | |

Messages d'erreur : `Franchissement de signal fermé incomplet : renseigner le signal concerné.` · `Heure d'autorisation invalide : saisir jj/mm/aaaa hh:mm.`
Ces champs sont déduits de principes ferroviaires généraux, **pas d'une procédure française sourcée** : ne pas les présenter comme réglementaires.
Entrée automatique dans la chronologie : `Franchissement de signal fermé autorisé : <signal>, rame <parc>`.

## 6. Chemins de clics du scénario (vérifiés pas à pas sur l'app)

Prérequis : `POST /api/scenario/reset` (ou bouton de `/admin`) pour repartir des 15 évènements de fond.

### Étape 0 : se connecter
1. Aller sur `/` : la page de connexion s'affiche (titre `Connexion à la MAIN COURANTE`).
2. Clic dans `Identifiant`, taper `regul43`. Clic dans `Mot de passe`, taper `demo`. Clic sur `Se connecter`.
3. Attendu : liste `Liste des ÉVÈNEMENTS`, 10 cartes, nom `Marc LEROY` en haut à droite.

### Étape 1 : créer l'évènement de panne de la 1022
1. Clic sur `Nouvel évènement` (icône en haut, `aria-label` « Nouvel évènement »).
   Attendu : sous-titre `Évènement(s) NOUVEAU`, `Heure de début` déjà remplie à l'heure courante, `Centre d'exploitation` = `01 - CONDUCTEURS`,
   colonne de droite vide tant qu'aucune catégorie détaillée n'est choisie.
2. Liste `Catégorie principale` : choisir `Matériel/Infrastructure`.
3. Liste `Catégorie détaillée` : choisir `PANNE TRAM > DÉFAUT TRACTION`.
   Attendu : 3 cartes à droite (`Action – Perte d'exploitation`, `Action – Sup RG + RG + sous traitance et PE + sûreté` avec `Obligatoire`,
   `Action – Retard sur la ligne/arrêt du carrousel totale/T1 ou T2`).
4. Clic dans `Intitulé`, taper un texte (ex. `Panne de traction rame 1022`). Le compteur passe à `27/1000`.
5. Clic dans `Parc`, taper `1022`.
   Attendu **sans rien d'autre à saisir** : `Ligne` = `T2`, `SA` = `2703`, `Direction` = `Dijon Valmy`, `SV` = `T209`,
   `Matricule` = `1283`, `Identité` = `MARCHAND JULIEN`, `Identité manager` = `PCC TRAM (permanence)`,
   `Email manager` = `pcc.tram@opsgroup.example`. (Ne pas retaper le matricule, voir 0.2.)
   Variante : saisir d'abord `Matricule` = `1283`, puis `Parc` = `1022` (le matricule déjà présent est conservé).
6. Facultatif : ajuster `Heure de début` (format `jj/mm/aaaa hh:mm`, ex. `08/11/2026 18:42`), renseigner `Heure de fin`.
7. Vérification possible avant de continuer : aucune erreur rouge ; aucun évènement n'est encore créé (l'URL est toujours `/evenements/nouveau`).

### Étape 2 : enregistrer la perte d'exploitation (crée l'évènement)
1. Carte `Action – Perte d'exploitation` : liste `Type de non-réalisation` = `Matériel` ; liste `Sous-type de non-réalisation` = `Panne matériel` ;
   champ `Mesure` = `12` ; `Type de mesure` reste `KM PERDU`.
2. Clic sur le bouton de cette carte, `aria-label` `Enregistrer – Perte d'exploitation`.
3. Attendu (≈ 1 s) : l'URL devient `/evenements/<id>` (ids ≥ 505800 pour les évènements créés), sous-titre `Évènement(s) EN COURS`,
   message `Évènement enregistré` à côté des boutons, étiquette orange `CLOS` sur la carte Perte, section `CHRONOLOGIE` avec
   `hh:mm : Système : Évènement créé` puis `hh:mm : Système : Perte d'exploitation enregistrée`, texte d'aide
   `Renseignez l'heure de reprise d'exploitation pour pouvoir clore l'évènement.`, bouton `Clore l'évènement` grisé.
   Alternative : le bouton `Enregistrer – Évènement` (colonne gauche) crée l'évènement sans enregistrer d'action.
   Si un des trois champs de la perte manque : le message rouge de la carte (section 5.2) s'affiche et **rien n'est créé**.

### Étape 3 : lancer la diffusion groupe
1. Carte `Action – Sup RG + RG + sous traitance et PE + sûreté` : clic sur l'interrupteur `DIFFUSION GROUPE` (ou sur son texte).
   Attendu : le bouton `Enregistrer – Diffusion groupe` apparaît sous la carte.
2. Clic sur `Enregistrer – Diffusion groupe`.
3. Attendu : l'interrupteur devient désactivé, le bouton disparaît, l'étiquette `CLOS` s'ajoute (à côté de `Obligatoire`) et le journal `Journal ROBOT`
   se remplit **une ligne à la fois** : ~1 s, puis +2 à 3 s, +2 à 3 s, +2 à 3 s. Exemple réel (07/11/2026) :
   `ROBOT 2026-11-07 12:24:54 - Email envoyé à : Superviseurs RG`, `… 12:24:57 … Responsables de Groupe`,
   `… 12:25:00 … Sûreté`, `… 12:25:02 … Sous traitance et Perte Exploitation`.
   La chronologie reçoit `Diffusion groupe enregistrée`. **Attendre la 4e ligne (≈ 8 s) avant de passer à la suite.**

### Étape 4 : renseigner la reprise
1. Clic dans `Heure de reprise d'exploitation`, taper une date ≥ début au format `jj/mm/aaaa hh:mm` (ex. `07/11/2026 13:24` si le début est `07/11/2026 12:24`).
2. Clic ailleurs (ou attendre 1 s) : la valeur est sauvegardée et normalisée.
3. Attendu : l'aide `Renseignez l'heure de reprise…` disparaît, `Clore l'évènement` devient actif, la chronologie reçoit
   `Heure de reprise renseignée`. Date invalide ou antérieure au début : message rouge sous le champ (ex. `Date invalide : saisir jj/mm/aaaa hh:mm.`), non enregistrée.

### Étape 5 : clore
1. Clic sur `Clore l'évènement`.
2. Attendu : sous-titre `Évènement(s) CLOS`, message `Évènement clos`, les boutons `Enregistrer – …` et `Clore l'évènement` disparaissent,
   tous les champs et interrupteurs sont désactivés, la chronologie se termine par `Évènement clos`.
3. Clic sur le logo `MyOpsEvent` : la liste montre l'évènement en première carte avec `Clos`.

Refus de clôture (sans effet visible sur un évènement valide) : reprise vide → `L'heure de reprise d'exploitation est obligatoire pour clore l'évènement.` ;
diffusion groupe non faite → `Action obligatoire à enregistrer avant de clore l'évènement : Action – Sup RG + RG + sous traitance et PE + sûreté.`

### Variante : franchissement de signal fermé (rame 1015)
Catégorie principale `Matériel/Infrastructure` → catégorie détaillée `INFRASTRUCTURE > FRANCHISSEMENT DE SIGNAL FERMÉ` → `Parc` = `1015` →
carte `Action – Franchissement de signal fermé` : allumer `AUTORISATION DE FRANCHISSEMENT`, remplir `Signal concerné`, vérifier `Rame (parc)` = `1015`,
`Heure d'autorisation`, `Autorisé par` = `Marc LEROY`, `Mode de franchissement` = `Marche à vue`, clic `Enregistrer – Franchissement de signal fermé`
→ étiquette `CLOS`, évènement créé, entrée de chronologie `Franchissement de signal fermé autorisé : <signal>, rame 1015`.

## 7. Comment vérifier (côté lecture)

| Vérification | Moyen | Résultat attendu |
|---|---|---|
| Journal ROBOT | écran : carte diffusion, `Journal ROBOT` ; API : `GET /api/state` → `evenements[0].journal_robot` | 4 chaînes `ROBOT AAAA-MM-JJ hh:mm:ss - Email envoyé à : …`, 2 à 3 s d'écart |
| Statut Clos | liste (carte `Clos`, filtre `Statut (Clos)`) ; API : `statut` | `"Clos"` ; sous-titre de la fiche `Évènement(s) CLOS` |
| Actions | `GET /api/state` → `evenements[].actions[]` | `clos: true` sur Perte (avec `type_non_realisation`, `sous_type_non_realisation`, `mesure`, `type_mesure`) et diffusion (`diffusion_groupe: true`) |
| Dates | `heure_debut`, `heure_fin`, `heure_reprise`, `created_at`, `clos_at` | format `jj/mm/aaaa hh:mm`, heure de Paris |
| Chronologie | écran : `Chronologie de l'évènement` ; API : `chronologie[]` (`heure`, `auteur`, `texte`, `type`, `horodatage`) | entrées système dans l'ordre des actions |
| **409 sur évènement clos** | `PATCH /api/events/<id>`, `POST /api/events/<id>/close`, `PUT /api/events/<id>/actions/<id_action>`, `POST /api/events/<id>/chronologie` sur un évènement clos | HTTP **409**, corps `{"detail":"Évènement clos : modification impossible.","champs":{}}` (testé sur les 4 routes). Dans l'interface, une fiche close n'offre plus aucune saisie. |
| Autres refus | HTTP 422, `detail` lisible, `champs` = champs en cause | clore sans reprise, date invalide, perte incomplète, diffusion obligatoire manquante |
| Remise à zéro | `POST /api/scenario/reset` ou bouton de `/admin` | 15 évènements de fond, les évènements créés disparaissent |

Évènements de fond (ids 505700 à 505714) : 11 `Ouvert`, 4 `Clos` (505701, 505704, 505705, 505706). Utiles pour tester : `505704` est un franchissement de signal clos (parc 1015),
`505709` un obstacle sur la voie (parc 1011), `505713` un aiguillage en dérangement (parc 1030).

## 8. Ce qui n'existe pas dans MyOpsEvent

Pas de bornes REP/DRA, pas de modèles de messages, pas de supports, pas de sélecteur de date, pas de pop-up, pas de survol, pas de double clic,
pas de pièce jointe réelle (message d'indisponibilité), pas d'e-mail réel (journal ROBOT simulé). Les hauteurs de page dépassent l'écran sur la fiche :
**faire défiler** pour atteindre les cartes basses (Retard) et les boutons `Enregistrer – Évènement` / `Clore l'évènement` (bas de la colonne gauche).

## 9. Mode agent (`?agent=1`)

Mode optionnel pour les agents computer use ; **sans paramètre, tout ce document reste exact à l'identique**. Détail complet, paramètres et tests : [`AGENT-MODE.md`](AGENT-MODE.md).

- **Activer** : `?agent=1` sur n'importe quelle adresse (mémorisé dans l'onglet), `?agent=0` pour couper.
- **Connexion** : `/login?agent=1` : `Identifiant` (`regul43`) et `Mot de passe` (`demo`) pré-remplis, cliquer seulement `Se connecter`. Une adresse de pré-remplissage ouverte avant la connexion est conservée.
- **Pré-remplissage** (rien n'est enregistré) : `/evenements/nouveau?agent=1&categorie=…&detaillee=…&intitule=…&parc=…&matricule=…&debut=…&fin=…&reprise=…&type_nr=…&sous_type=…&mesure=…&type_mesure=…&site=…&ligne=…&sa=…&sv=…&direction=…`.
  Adresse du scénario : `/evenements/nouveau?agent=1&categorie=Matériel/Infrastructure&detaillee=PANNE TRAM > DÉFAUT TRACTION&intitule=Panne de traction rame 1022&parc=1022&type_nr=Matériel&sous_type=Panne matériel&mesure=12`.
- **Libellés ajoutés** :

| Visible | `aria-label` | Remarque |
|---|---|---|
| `Activer la diffusion groupe` (`✓ ` devant une fois actif) | `Activer la diffusion groupe` | en haut de la carte `Action – Sup RG + RG + sous traitance et PE + sûreté`, **fixe l'état ON sans basculer** ; `aria-pressed` |
| `Liste des évènements` / `Nouvel évènement` (menu hamburger) | `Menu – Liste des évènements` / `Menu – Nouvel évènement` | lève le doublon de nom avec l'icône `Nouvel évènement` |
| ligne de résumé, ex. `Catégorie ✓ · Parc 1022 ✓ · Perte d'exploitation : Matériel / Panne matériel / 12 KM PERDU ✓ · PRÊT À ENREGISTRER` | `Résumé – Évènement`, `Résumé – Perte d'exploitation`, `Résumé – Diffusion groupe`, `Résumé – Retard sur la ligne`, `Résumé – Franchissement de signal fermé` | juste au-dessus du bouton final ; verdict `PRÊT À ENREGISTRER`, `PRÊT À ENVOYER`, `PRÊT À CLORE`, `ENVOYÉE (CLOS)` ou `BLOQUÉ : <raison>` |
| `Pré-remplissage ignoré : …` | `Pré-remplissage` | seulement si une valeur d'adresse est inconnue |

- **Changements de comportement** : tous les interrupteurs affichent `ON` / `OFF` et exposent `aria-checked` ; `Enregistrer – Diffusion groupe` est toujours visible (grisé tant que la diffusion est OFF) ; un double clic sur un bouton final n'est pas rejoué ; contrôles ≥ 32 px ; la page défile sous 1280 px de large.
- **Chemin de clics en mode agent (8 étapes au lieu de 17)** : `/login?agent=1` → `Se connecter` → saisir l'adresse de pré-remplissage → `Enregistrer – Perte d'exploitation` → `Activer la diffusion groupe` → `Enregistrer – Diffusion groupe` (attendre les 4 lignes ROBOT) → saisir `Heure de reprise d'exploitation` → `Clore l'évènement`.

> Note Senna (pas dans le dépôt du décor) : l'action `act_main_courante_event` ouvre **directement** l'adresse de pré-remplissage (`/evenements/nouveau?agent=1&categorie=…&detaillee=…&intitule=…&parc=…&type_nr=…&sous_type=…&mesure=…&type_mesure=…&diffusion=1`) dès la première tentative ; depuis `0dbe424` (PR #5 du décor) la connexion est automatique en mode agent et la conserve (repli d'une ligne : si la page de connexion reste affichée, cliquer `Se connecter`). L'agent ne retape rien, vérifie `Résumé – Perte d'exploitation` (`… · PRÊT À ENREGISTRER`), appelle `request_confirmation`, clique une seule fois `Enregistrer – Perte d'exploitation` (évènement et mesure enregistrés ensemble ; jamais `Enregistrer – Évènement`), puis, la carte diffusion étant en tête et déjà `ON` grâce à `diffusion=1`, clique `Enregistrer – Diffusion groupe` une fois et répond dès que `Résumé – Diffusion groupe` lit `ENVOYÉE (CLOS) · 4 lignes ROBOT` (plus d'attente aveugle de 8 s ni de défilement). L'évènement reste ouvert (pas de reprise, pas de clôture).
