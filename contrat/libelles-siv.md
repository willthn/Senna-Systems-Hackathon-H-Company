# LIBELLES : libellés et chemins de clics du SIV (brique 03)

Référence pour l'agent computer use (Senna). Tout ce qui suit est extrait du code (`frontend/src/**`, `server/state.py`) **et relevé sur l'application qui tourne** (Chrome, viewport 1920 x 1080, serveur local, état après `POST /api/scenario/reset`, le 7 novembre 2026). Périmètre : tout le SIV (fenêtre « Messagerie voyageurs », bibliothèque, sélecteur de bornes, vues `/borne/:code`, `/bornes`, `/info-trafic`). La partie « événement de panne / diffusion groupe / reprise / clôture » est côté main courante et n'est pas traitée ici.

## 0. À lire d'abord

**Texte visible vs `aria-label`.** Chaque contrôle a un texte visible et un `aria-label`. Ils sont identiques sauf cas listés ci-dessous. Quand une colonne « visible » est vide, le contrôle n'a pas de texte (icône, case à cocher dont le texte est dans l'étiquette voisine). Les accents sont ceux de l'écran ; les noms de **bornes** sont sans accent (« Borne Republique V1 »), comme sur la photo du vrai SIV, alors que les noms de **stations** ont leurs accents (« République »).

**Libellés visibles en double (pièges).** Un même texte visible existe à plusieurs endroits. L'`aria-label` les distingue, et à l'écran il faut se fier à la zone :

| Texte visible | Où | aria-label |
|---|---|---|
| Nouveau | fenêtre principale, colonne de droite (1706, 463) | `Nouveau` |
| Nouveau | bibliothèque, à droite du nom du modèle (1144, 181) | `Nouveau (bibliothèque)` |
| Supprimer | fenêtre principale, colonne de droite (1706, 571) | `Supprimer` |
| Supprimer | bibliothèque (1144, 226), toujours grisé | `Supprimer (bibliothèque)` |
| Valider | bibliothèque, en bas (972, 707) | `Valider` |
| Valider | sélecteur de bornes, en bas (1065, 874) | `Valider (sélection des bornes)` |
| Ligne | bouton radio « Ligne » du bloc Messagerie (27, 543) | `Ligne` |
| Ligne | liste déroulante à droite de l'étiquette « Ligne » (225, 539) | `Ligne (champ)` |
| Externes | case de la rangée « Supports : » (1373, 793) | `Support Externes` |
| Externes | case de la rangée destinataires, plus bas (693, 867) | `Externes` |
| Externes 5/50 | onglet de la bibliothèque | `Onglet Externes 5/50` |
| Fermer | bouton du bas à droite de la fenêtre principale (1706, 921) | `Fermer` |
| ✕ | croix des deux fenêtres modales | `Fermer la bibliothèque` / `Fermer la sélection des bornes` |

Les menus « Messagerie » existent deux fois aussi : le menu de la barre du haut (aria `Messagerie`) et le titre du bloc de gauche (`<legend>` « Messagerie », pas un contrôle). Seul le menu est cliquable.

**Coordonnées.** Les `(x, y)` indiqués sont ceux du coin haut-gauche à 1920 x 1080 plein écran navigateur. L'écran est une scène fixe 1920 x 1080 mise à l'échelle `min(largeur/1920, hauteur/1080)` et centrée ; en 1280 x 800 tout est donc proportionnellement plus petit (échelle 0,667). Les fenêtres s'ouvrent toujours au même endroit, sans animation ni pop-up.

**Comportements utiles.**
- Un clic simple suffit partout (pas de double clic, pas de survol).
- Tant que la bibliothèque ou le sélecteur de bornes est ouvert, le reste de la fenêtre principale est bloqué (voile transparent) ; `Échap` ferme la fenêtre ouverte (comme Annuler / la croix).
- Les boutons grisés ont `aria-disabled="true"` et un texte barré ; la **ligne d'état** (§2.7) dit toujours pourquoi un bouton est grisé.
- Les fonctions non reproduites (menus du haut, icônes, Calendrier, Fermer, Propager, Nouveau dossier, Corbeille, croix rouge) ne font **rien** sinon afficher dans la ligne d'état : `Fonction non disponible dans ce poste : <nom>.` Aucune fenêtre ne s'ouvre.

## 1. URLs

| URL | Contenu |
|---|---|
| `/` | Application SIV (fenêtre « Messagerie voyageurs ») |
| `/?biblio=1` | Idem avec la bibliothèque déjà ouverte |
| `/borne/<CODE>` | Borne en station, ex. `/borne/DRA-V1` (code en majuscules, `<TRIGRAMME>-V1` ou `-V2`) |
| `/bornes` | Mosaïque de 6 bornes : REP-V1, REP-V2, DRA-V1, DRA-V2, JUN-V1, NAT-V1 |
| `/info-trafic` | Page web publique d'info trafic (support BIV WEB) |
| `/admin` | Page cachée (Reset, Retour normal) |
| `/api/state`, `/api/borne/<CODE>` | État JSON (vérification, voir §7) |

## 2. Fenêtre principale « Messagerie voyageurs » (`/`)

### 2.1 Barre de titre (tout en haut)

Texte visible, de gauche à droite : `Version : 1.13`, logo **ELARA SIV**, date (`Samedi 7 Novembre 2026`, jour de la semaine et mois avec majuscule), **heure hh:mm:ss qui avance chaque seconde** (aria `Heure`), un petit compteur de fenêtres « 1 ». Ce n'est pas cliquable (heure = heure réelle de Paris).

### 2.2 Barre de menu (y 42)

| Texte visible | aria-label | Effet |
|---|---|---|
| Ressources | `Ressources` | aucun (message d'état) |
| Infos voyageurs | `Infos voyageurs` | aucun |
| Régulation | `Régulation` | aucun |
| Messagerie | `Messagerie` | aucun |
| Phonie | `Phonie` | aucun |
| Configuration | `Configuration` | aucun |
| Journaux | `Journaux` | aucun |
| Déconnexion | `Déconnexion` | aucun |
| Aide | `Aide` | aucun |
| *(icône)* | `Icône Presse-papiers`, `Icône Disquette`, `Icône Fenêtres`, `Icône Document`, `Icône Horloge` | aucun |
| *(croix rouge, en haut à droite)* | `Fermer le SIV` | aucun |

### 2.3 Titre de la fenêtre

`Messagerie voyageurs` (barre de titre bleu pâle avec icône de tram, sous la barre de menu). C'est aussi l'`aria-label` de la zone principale (`role="main"`).

### 2.4 Tableau des messages (haut, pleine largeur, y 101 à 431, aria `Tableau des messages`)

Colonnes, dans l'ordre : `Actif`, `Type`, `Priorité`, `Media`, `Message`, `Jours`, `Type Jours`, `Heure`, `Destinataire`, `Ligne Véh`.

- Un **clic sur n'importe quelle cellule d'une ligne la sélectionne** (fond bleu roi, texte blanc). Pas de case à cocher. Cliquer une autre ligne déplace la sélection. aria-label d'une ligne : `Message <id> : <destinataire> : <texte>` (l'id d'un message envoyé ressemble à `msg-1794050688-1`).
- **État initial** (13 lignes de fond, toutes `Non | Commerciale | (priorité vide) | Visu bornes | … | 22/10 - 22/10 | Lu - Di | (05:02 - 05:45)`) :

| Message | Destinataire |
|---|---|
| d1095717703472128143-1-F03D87 En | Ligne T1 |
| d1177... | Borne Gare Corres V2 |
| d1177... | Borne Poincare V2 |
| d1177... | Borne Grand Marche V1 |
| d1177... | Borne Poincare V1 |
| d1177... | Borne Auditorium V1 |
| d1177... | Borne Auditorium V2 |
| d1177... | Borne Erasme V1 |
| d1177... | Borne Parcdessports V1 |
| d1177... | Borne Gresilles V2 |
| d1177... | Borne Cap Vert V2 |
| d1177... | Borne Grand Marche V2 |
| d1177... | Borne Universite V2 |

- **Un message envoyé apparaît en première ligne** du tableau (au-dessus des 13 de fond) avec : Actif `Oui`, Type `Ligne` (ou `Commerciale`), Priorité `Haute` (si Type Ligne), Media = supports cochés séparés par des virgules (ex. `BIV TRAM, BIV WEB, VEH TTS`), Message = texte, Jours `07/11 - 07/11` (jj/mm), Type Jours `Lu - Di`, Heure `(hh:mm - 23:59)` (de « Entre » à 23:59), Destinataire = bornes choisies sous la forme `Borne Republique V1, Borne Republique V2, Borne Drapeau V1, Borne Drapeau V2`, Ligne Véh = `T2`.
- Après **Supprimer**, la ligne passe à Actif `Non` pendant 3 secondes puis disparaît du tableau.

### 2.5 Bloc « Messagerie » (gauche, y 463 à 593)

| Visible | aria-label | Type | État initial | Remarque |
|---|---|---|---|---|
| Commerciale | `Commerciale` | bouton radio (27, 501) | coché | |
| Ligne | `Ligne` | bouton radio (27, 543) | non coché | |
| Nom | `Nom` | champ texte (225, 496) | grisé, valeur `Sans Titre` | prend le nom du modèle après Valider |
| Ligne | `Ligne (champ)` | liste déroulante (225, 539) | grisée, vide | actif seulement si le radio `Ligne` est coché ; valeurs : *(vide)*, `T1`, `T2` |

Un modèle de dossier d'incident (« T2 INCIDENT REP-DRA », etc.) coche automatiquement `Ligne` et sélectionne `T2` dans `Ligne (champ)` au moment du **Valider** de la bibliothèque, quelle que soit la porte d'entrée (Messages commerciaux ou Messages Ligne).

### 2.6 Bloc « Paramètres de la diffusion » (gauche, y 608 à 853)

Valeurs initiales = date et heure réelles de Paris au chargement. Tous les champs sont des `<input type="text">` natifs, modifiables au clavier.

| Étiquette visible | aria-label | Valeur initiale | Format accepté |
|---|---|---|---|
| Du | `Du` | date du jour `jj/mm/aaaa` (ex. `07/11/2026`) | `jj/mm/aaaa` |
| ▲ / ▼ à droite de Du | `Du : augmenter` / `Du : diminuer` | | ±1 jour |
| Entre | `Entre` | heure courante `hh:mm` (ex. `12:24`) | `hh:mm` |
| ▲ / ▼ | `Entre : augmenter` / `Entre : diminuer` | | ±1 minute |
| Toutes les | `Toutes les (minutes)` | `60` | entier ≥ 1 |
| ▲ / ▼ | `Toutes les : augmenter` / `Toutes les : diminuer` | | ±1 |
| Jingle | `Jingle` | décoché | case |
| Continuité sur la plage | `Continuité sur la plage` | décoché | case |

Le message est actif (`Oui`) de « Entre » à 23:59:59 du jour « Du » ; il n'est donc pas nécessaire de toucher à ces champs pour le scénario (laisser les valeurs par défaut : le message est immédiatement actif). Une date, une heure ou une fréquence invalide est refusée à l'envoi avec : `Date invalide : format attendu jj/mm/aaaa.` / `Heure invalide : format attendu hh:mm.` / `Fréquence invalide : entier supérieur à 0 attendu.`

### 2.7 Zone de rédaction, supports, destinataires (centre)

| Visible | aria-label | Type et position | État initial |
|---|---|---|---|
| *(zone blanche)* | `Texte du message` | `<textarea>` (410, 463), 1244 x 300 | vide |
| Supports : | *(étiquette)* | rangée y 793 | |
| BIV TFT | `Support BIV TFT` | case (531, 793) | décochée |
| BIV LCD | `Support BIV LCD` | case (643, 793) | décochée |
| BIV TRAM | `Support BIV TRAM` | case (755, 793) | décochée |
| BIV WEB | `Support BIV WEB` | case (873, 793) | décochée |
| VEH TFT | `Support VEH TFT` | case (991, 793) | décochée |
| VEH TTS | `Support VEH TTS` | case (1105, 793) | décochée |
| Sono. Station | `Support Sono. Station` | case (1219, 793) | décochée |
| Externes | `Support Externes` | case (1373, 793) | décochée |
| Bornes | `Bornes` | case destinataire (423, 867) | décochée |
| Stations | `Stations` | case destinataire (553, 867) | décochée |
| Externes | `Externes` | case destinataire (693, 867) | décochée |
| Choisir les bornes | `Choisir les bornes` | bouton (861, 862) | grisé tant que `Bornes` n'est pas cochée |
| `Aucune borne` / `1 borne` / `N bornes` | `Bornes choisies` | compteur (1111, 867) | `Aucune borne` |

Les supports acceptés (valeurs exactes, dans cet ordre) : `BIV TFT`, `BIV LCD`, `BIV TRAM`, `BIV WEB`, `VEH TFT`, `VEH TTS`, `Sono. Station`, `Externes`. Si le texte dépasse le plus petit format des supports cochés (lignes x caractères), l'envoi est refusé : `Texte trop long : <n> caractères, maximum <m> pour <support>.`

Pour qu'un message s'affiche sur une **borne** : cocher au moins un support BIV (`BIV TFT`, `BIV LCD` ou `BIV TRAM`) **et** choisir la borne. `VEH TTS`, `BIV WEB`, `Sono. Station` ou `Externes` seuls n'apparaissent pas sur une borne (BIV WEB apparaît sur `/info-trafic`).

### 2.8 Boutons de droite (x 1706, largeur 176)

| Visible | aria-label | Position | État initial | Effet |
|---|---|---|---|---|
| Nouveau | `Nouveau` | (1706, 463) | actif | vide la rédaction (texte, supports, destinataires, Ligne, paramètres remis aux valeurs par défaut) |
| Envoyer | `Envoyer` | (1706, 517) | **grisé** | actif si : texte non vide, ≥ 1 support, ≥ 1 destinataire (borne choisie, ou Stations, ou Externes) |
| Supprimer | `Supprimer` | (1706, 571) | **grisé** | actif si une ligne du tableau est sélectionnée |

### 2.9 Boutons du bas (y 921)

| Visible | aria-label | Position | Effet |
|---|---|---|---|
| Messages commerciaux | `Messages commerciaux` | (16, 921) | ouvre la bibliothèque, radio `Commerciale` |
| Messages Ligne | `Messages Ligne` | (286, 921) | ouvre la bibliothèque, radio `Ligne` |
| Calendrier | `Calendrier` | (709, 921) | aucun (message d'état) |
| Fermer | `Fermer` | (1706, 921) | aucun (message d'état) |

### 2.10 Ligne d'état (tout en bas, y 977, aria `Ligne d'état`, `role="status"`)

Texte de retour du poste. Valeurs exactes :
- `Prêt.` (rien à signaler)
- `Envoyer grisé : saisir un texte, cocher au moins un support, choisir un destinataire (Bornes, Stations ou Externes). Supprimer grisé : sélectionner un message dans le tableau. Choisir les bornes grisé : cocher Bornes.` (état initial ; les raisons disparaissent au fur et à mesure)
- `Message envoyé (msg-<epoch>-<n>).` après Envoyer (l'identifiant est celui du message)
- `Message identique déjà envoyé : doublon ignoré.` (même texte, mêmes supports et mêmes bornes en moins de 2 s)
- `Message supprimé.` après Supprimer
- `Modèle « <nom> » sauvegardé dans <dossier>.` après Sauvegarder (bibliothèque)
- `Fonction non disponible dans ce poste : <nom>.`
- messages d'erreur de validation (§2.6, §2.7), affichés en rouge.

### 2.11 Barre d'état (bas de l'écran)

`Poste n°43 (Tetra)` à gauche, `regul43` (identifiant de l'opérateur) à droite.

## 3. Bibliothèque « Bibliothèque messagerie commerciale »

Ouverture : bouton `Messages commerciaux` ou `Messages Ligne`. Fenêtre modale au même endroit (440, 152, 846 x 609). Titre `Bibliothèque messagerie commerciale`, croix `✕` (aria `Fermer la bibliothèque`).

### 3.1 Contrôles

| Visible | aria-label | Position | Remarque |
|---|---|---|---|
| Dossiers : | *(étiquette)* | | |
| *(icône)* | `Nouveau dossier` | (710, 187) | sans effet (message d'état) |
| *(icône)* | `Corbeille` | (739, 187) | sans effet |
| *(champ, vaut `1MANIF B12` à l'ouverture)* | `Nom du modèle` | (768, 183), 352 x 28 | nom du modèle sélectionné ; vide après clic sur un dossier ou `Nouveau` |
| arborescence | `Dossiers` (`listbox`) | (466, 226), 284 x 202 | **défilée tout en bas à l'ouverture** : seuls les dossiers à partir d'environ `08_Bus Reprise` sont visibles ; pour atteindre `01_Retards` à `07_Voirie`, faire défiler vers le haut dans la liste |
| liste de modèles | `Modèles` (`listbox`) | (768, 226), 352 x 202 | modèles du dossier sélectionné |
| Nouveau | `Nouveau (bibliothèque)` | (1144, 181) | vide nom et textes |
| Supprimer | `Supprimer (bibliothèque)` | (1144, 226) | **toujours grisé** (suppression de modèle non disponible) |
| Sauvegarder | `Sauvegarder` | (1144, 269) | actif si un nom et un texte sont saisis ; enregistre dans le dossier courant |
| Propager | `Propager` | (1144, 406) | sans effet (message d'état) |
| Valider | `Valider` | (972, 707) | **grisé tant qu'aucun onglet n'a de texte** ; recopie le texte dans la zone de rédaction et ferme la fenêtre |
| Annuler | `Annuler` | (1132, 707) | ferme sans rien changer (= `Échap`) |

**État à l'ouverture** : dossier `13_Manif Sociale` sélectionné, modèle `1MANIF B12` sélectionné, mais ses textes sont **vides** (comme sur la photo) : `Valider` est grisé. Un clic sur un autre dossier vide le nom et les textes.

### 3.2 Onglets par support (y 438, rôle `tab`) et zone de texte

Texte visible = `<support> <lignes>/<caractères>`, aria-label = `Onglet ` + ce texte :

| Onglet visible | aria-label | Zone de texte (aria-label) |
|---|---|---|
| BIV TFT 6/34 | `Onglet BIV TFT 6/34` | `Texte BIV TFT (6 lignes, 34 caractères)` |
| BIV LCD 4/24 | `Onglet BIV LCD 4/24` | `Texte BIV LCD (4 lignes, 24 caractères)` |
| BIV TRAM 6/34 | `Onglet BIV TRAM 6/34` | `Texte BIV TRAM (6 lignes, 34 caractères)` |
| BIV WEB 6/32 | `Onglet BIV WEB 6/32` | `Texte BIV WEB (6 lignes, 32 caractères)` |
| VEH TFT 4/38 | `Onglet VEH TFT 4/38` | `Texte VEH TFT (4 lignes, 38 caractères)` |
| VEH TTS 1/300 | `Onglet VEH TTS 1/300` | `Texte VEH TTS (1 lignes, 300 caractères)` |
| Sono. Station 1/150 | `Onglet Sono. Station 1/150` | `Texte Sono. Station (1 lignes, 150 caractères)` |
| Externes 5/50 | `Onglet Externes 5/50` | `Texte Externes (5 lignes, 50 caractères)` |

Un seul onglet est affiché à la fois (`BIV TFT 6/34` à l'ouverture) ; chaque zone de texte est limitée à lignes x caractères. Quand un modèle est choisi, **les 8 onglets** reçoivent son texte. Valider recopie dans la zone de rédaction le texte du premier onglet non vide (dans l'ordre ci-dessus).

### 3.3 Dossiers (liste exacte, ordre d'affichage)

`01_Retards`, `02_Accidents`, `03_Pannes`, `04_Securite`, `05_Evenements`, `06_Tram Reprise`, `07_Voirie`, `08_Bus Reprise`, `09_Travaux`, `10_Intemperies`, `11_Intemperie sono`, `12_Manif Culturel`, `13_Manif Sociale`, `14_Infos Commerciales`, `15_Incidents Tram`, `Annonces sonores`, `Messagerie Externe`.

aria-label d'un dossier : `Dossier <nom>` (ex. `Dossier 15_Incidents Tram`). Les dossiers 01 à 07 sont des noms de fantaisie (non visibles sur la photo originale, qui coupe l'arborescence à 08) ; `02`, `04`, `05`, `07`, `08`, `11`, `12` sont vides.

### 3.4 Modèles par dossier

aria-label d'un modèle : `Modèle <nom>`. Clic simple sur le modèle = sélection (le nom s'affiche dans `Nom du modèle`, le texte dans les onglets).

| Dossier (visible = aria sans « Dossier ») | Modèle (visible) | aria-label | Texte (identique sur les 8 onglets sauf mention) |
|---|---|---|---|
| 01_Retards | T1 RETARDS | `Modèle T1 RETARDS` | « Retards sur la ligne T1. Merci de votre compréhension. » |
| 01_Retards | T2 RETARDS | `Modèle T2 RETARDS` | « Retards sur la ligne T2. Merci de votre compréhension. » |
| 02_Accidents | *(dossier vide)* | | |
| 03_Pannes | T1 PANNE RAME | `Modèle T1 PANNE RAME` | « Panne d'un tram sur T1. Trafic perturbé. » |
| 03_Pannes | T2 PANNE RAME | `Modèle T2 PANNE RAME` | « Panne d'un tram sur T2. Trafic perturbé. » |
| 04_Securite | *(dossier vide)* | | |
| 05_Evenements | *(dossier vide)* | | |
| 06_Tram Reprise | T1 REPRISE TRAFIC | `Modèle T1 REPRISE TRAFIC` | « Reprise progressive du trafic sur la ligne T1. » |
| 06_Tram Reprise | T2 REPRISE TRAFIC | `Modèle T2 REPRISE TRAFIC` | « Reprise progressive du trafic sur la ligne T2. » |
| 07_Voirie | *(dossier vide)* | | |
| 08_Bus Reprise | *(dossier vide)* | | |
| 09_Travaux | TRAVAUX NUIT T1 | `Modèle TRAVAUX NUIT T1` | « Travaux de nuit sur T1 : dernier départ avancé à 22h30. » |
| 10_Intemperies | NEIGE VERGLAS | `Modèle NEIGE VERGLAS` | « Intempéries : trams ralentis, prudence aux abords des voies. » |
| 11_Intemperie sono | *(dossier vide)* | | |
| 12_Manif Culturel | *(dossier vide)* | | |
| 13_Manif Sociale | 1304 MANIF L6 CHANCENOTTE | `Modèle 1304 MANIF L6 CHANCENOTTE` | « Manifestation à Chancenotte : la ligne L6 est déviée. » |
| 13_Manif Sociale | 1304 MANIF L6 WILSON | `Modèle 1304 MANIF L6 WILSON` | « Manifestation place Wilson : la ligne L6 est déviée. » |
| 13_Manif Sociale | 1305 THEATRE MANIF L6 | `Modèle 1305 THEATRE MANIF L6` | « Manifestation près du Théâtre : la ligne L6 est déviée. » |
| 13_Manif Sociale | 1404 MANIF CITY | `Modèle 1404 MANIF CITY` | « Manifestation en centre-ville : circulation perturbée. » |
| 13_Manif Sociale | 1404 MANIF F40 | `Modèle 1404 MANIF F40` | « Manifestation : la ligne F40 est déviée. » |
| 13_Manif Sociale | 1404 MANIF L3 | `Modèle 1404 MANIF L3` | « Manifestation : la ligne L3 est déviée. » |
| 13_Manif Sociale | 1404 MANIF L6 | `Modèle 1404 MANIF L6` | « Manifestation : la ligne L6 est déviée. » |
| 13_Manif Sociale | 1MANIF B12 | `Modèle 1MANIF B12` | *(vide : tous les onglets vides, Valider reste grisé)* |
| 13_Manif Sociale | 1MANIF B12 SUQUET | `Modèle 1MANIF B12 SUQUET` | « Manifestation rue Suquet : la ligne B12 est déviée. » |
| 13_Manif Sociale | 1MANIF L3 DEVIATION | `Modèle 1MANIF L3 DEVIATION` | « Manifestation : la ligne L3 est déviée, arrêts non desservis. » |
| 13_Manif Sociale | 1MANIF L3 L6 DEVIEE PLACE DARCY | `Modèle 1MANIF L3 L6 DEVIEE PLACE DARCY` | « Manifestation : les lignes L3 et L6 sont déviées place Darcy. » |
| 13_Manif Sociale | 1MANIF L5 | `Modèle 1MANIF L5` | « Manifestation : la ligne L5 est déviée. » |
| 13_Manif Sociale | 1MANIF L5 B12 SUQUET DIR TAL | `Modèle 1MANIF L5 B12 SUQUET DIR TAL` | « Manifestation : L5 et B12 déviées rue Suquet, direction Talant. » |
| 13_Manif Sociale | 1MANIF L5 B12 SUQUET DIR VAL | `Modèle 1MANIF L5 B12 SUQUET DIR VAL` | « Manifestation : L5 et B12 déviées rue Suquet, direction Valmy. » |
| 13_Manif Sociale | 1MANIF L6 | `Modèle 1MANIF L6` | « Manifestation : la ligne L6 est déviée. » |
| 13_Manif Sociale | 1MANIF L6 B12 | `Modèle 1MANIF L6 B12` | « Manifestation : les lignes L6 et B12 sont déviées. » |
| 13_Manif Sociale | 1MANIF L6 B12 SUQUET DIR TAL | `Modèle 1MANIF L6 B12 SUQUET DIR TAL` | « Manifestation : L6 et B12 déviées rue Suquet, direction Talant. » |
| 13_Manif Sociale | 1MANIF L6 B12 SUQUET DIR VAL | `Modèle 1MANIF L6 B12 SUQUET DIR VAL` | « Manifestation : L6 et B12 déviées rue Suquet, direction Valmy. » |
| 13_Manif Sociale | 1MANIF L6 DEVIATION | `Modèle 1MANIF L6 DEVIATION` | « Manifestation : la ligne L6 est déviée, arrêts non desservis. » |
| 13_Manif Sociale | 1MANIF L6 DEVIEE PLACE DARCY | `Modèle 1MANIF L6 DEVIEE PLACE DARCY` | « Manifestation : la ligne L6 est déviée place Darcy. » |
| 13_Manif Sociale | 2MANIF B12 | `Modèle 2MANIF B12` | « Manifestation en cours : la ligne B12 est perturbée. » |
| 13_Manif Sociale | 2MANIF B12 SUQUET | `Modèle 2MANIF B12 SUQUET` | « Manifestation en cours rue Suquet : la ligne B12 est perturbée. » |
| 13_Manif Sociale | 2MANIF L3 | `Modèle 2MANIF L3` | « Manifestation en cours : la ligne L3 est perturbée. » |
| 13_Manif Sociale | 2MANIF L5 | `Modèle 2MANIF L5` | « Manifestation en cours : la ligne L5 est perturbée. » |
| 13_Manif Sociale | 2MANIF L6 | `Modèle 2MANIF L6` | « Manifestation en cours : la ligne L6 est perturbée. » |
| 14_Infos Commerciales | INFO TITRE TRANSPORT | `Modèle INFO TITRE TRANSPORT` | « Pensez à valider votre titre de transport à chaque montée. » |
| 14_Infos Commerciales | INFO VELOS | `Modèle INFO VELOS` | « Vélos acceptés à bord hors heures de pointe. » |
| 15_Incidents Tram | T2 INCIDENT REP-DRA | `Modèle T2 INCIDENT REP-DRA` | « Trafic perturbé sur T2 entre République et Drapeau. Reprise estimée 19h15. » |
| 15_Incidents Tram | T2 TP REPUBLIQUE | `Modèle T2 TP REPUBLIQUE` | « T2 : terminus partiel à République. Pas de tram entre République et Dijon Valmy. » |
| 15_Incidents Tram | T2 REPRISE | `Modèle T2 REPRISE` | « Trafic rétabli sur la ligne T2. » |
| Annonces sonores | ANNONCE PERTURBATION | `Modèle ANNONCE PERTURBATION` | « Attention, trafic perturbé sur la ligne. Merci de votre patience. » |
| Annonces sonores | ANNONCE REPRISE | `Modèle ANNONCE REPRISE` | « Le trafic reprend normalement sur la ligne. » |
| Messagerie Externe | EXTERNE PERTURBATION T2 | `Modèle EXTERNE PERTURBATION T2` | « Trafic perturbé sur T2. Informations sur le site et l'application. » |
| Messagerie Externe | EXTERNE REPRISE T2 | `Modèle EXTERNE REPRISE T2` | « Trafic rétabli sur la ligne T2. » |


**Dossier à utiliser pour le scénario : `15_Incidents Tram`**, modèle **`T2 INCIDENT REP-DRA`** (envoi) puis **`T2 REPRISE`** (message de fin d'incident, voir §6).

## 4. Fenêtre « Sélection des bornes »

Ouverture : cocher `Bornes` puis cliquer `Choisir les bornes`. Fenêtre modale au même endroit (700, 233, 528 x 700), titre `Sélection des bornes`, croix `✕` (aria `Fermer la sélection des bornes`, = `Échap`, ferme sans valider).

| Visible | aria-label | Position |
|---|---|---|
| Tout | `Tout` | (725, 874) : coche les 68 bornes |
| Aucun | `Aucun` | (885, 874) : décoche tout |
| Valider | `Valider (sélection des bornes)` | (1065, 874) : ferme et met à jour le compteur `N bornes` |

**Structure de la liste** (zone défilante, 480 x 570, à partir de (725, 282), contenu plus haut que la zone : **faire défiler pour atteindre le bas de T2**). Deux sections : `Toute la ligne T1` (17 stations) puis `Toute la ligne T2` (21 stations). Chaque station est une ligne : case station (texte = nom de la station avec accents), puis deux cases `V1` et `V2`. Cocher la case station coche V1 et V2 ; cocher « Toute la ligne Tx » coche toutes les bornes de la ligne (case en état intermédiaire si la sélection est partielle).

Textes visibles : le nom de la station (ex. `République`), `V1`, `V2`. Les **libellés complets** (`Borne Republique V1 (REP-V1)`) sont dans les `aria-label` des cases V1 / V2 ; l'identifiant entre parenthèses est le code de la borne (`REP-V1`), utilisable dans l'URL `/borne/REP-V1`. Les 4 stations communes aux deux lignes (Foch Gare, Darcy, Godrans, République) figurent sous T1 **et** sous T2 avec les mêmes bornes : cocher l'une coche l'autre ; leurs `aria-label` dans la section T2 se terminent par ` ligne T2` pour rester uniques. Aria des en-têtes de section : `Toute la ligne T1`, `Toute la ligne T2` (en gras).

Au chargement de la fenêtre, la liste est en haut (T1 visible). Sans défilement, on voit T1 de Dijon Gare à Quetigny Centre en partie (République T1 est visible vers y 436) ; **Drapeau (T2) n'est visible qu'après défilement vers le bas** (il est à y 1122 avant défilement, hors zone). Pour REP, cocher les cases de la section T1 (visibles sans défilement) ou de T2.

Liste complète (38 lignes : 17 + 21 ; 68 bornes distinctes ; T1 = 34 bornes, T2 = 42 bornes) :

| Section | Station (texte visible) | aria-label case station | Borne V1 : aria-label | Borne V2 : aria-label |
|---|---|---|---|---|
| Toute la ligne T1 | Dijon Gare | `Station Dijon Gare (GAR)` | `Borne Dijon Gare V1 (GAR-V1)` | `Borne Dijon Gare V2 (GAR-V2)` |
| Toute la ligne T1 | Foch Gare | `Station Foch Gare (FOC)` | `Borne Foch Gare V1 (FOC-V1)` | `Borne Foch Gare V2 (FOC-V2)` |
| Toute la ligne T1 | Darcy | `Station Darcy (DAR)` | `Borne Darcy V1 (DAR-V1)` | `Borne Darcy V2 (DAR-V2)` |
| Toute la ligne T1 | Godrans | `Station Godrans (GOD)` | `Borne Godrans V1 (GOD-V1)` | `Borne Godrans V2 (GOD-V2)` |
| Toute la ligne T1 | République | `Station République (REP)` | `Borne Republique V1 (REP-V1)` | `Borne Republique V2 (REP-V2)` |
| Toute la ligne T1 | Auditorium | `Station Auditorium (AUD)` | `Borne Auditorium V1 (AUD-V1)` | `Borne Auditorium V2 (AUD-V2)` |
| Toute la ligne T1 | Poincaré | `Station Poincaré (POI)` | `Borne Poincare V1 (POI-V1)` | `Borne Poincare V2 (POI-V2)` |
| Toute la ligne T1 | Grésilles | `Station Grésilles (GRE)` | `Borne Gresilles V1 (GRE-V1)` | `Borne Gresilles V2 (GRE-V2)` |
| Toute la ligne T1 | Parc des Sports | `Station Parc des Sports (PDS)` | `Borne Parc des Sports V1 (PDS-V1)` | `Borne Parc des Sports V2 (PDS-V2)` |
| Toute la ligne T1 | CHU Hôpitaux | `Station CHU Hôpitaux (CHU)` | `Borne CHU Hopitaux V1 (CHU-V1)` | `Borne CHU Hopitaux V2 (CHU-V2)` |
| Toute la ligne T1 | Erasme | `Station Erasme (ERA)` | `Borne Erasme V1 (ERA-V1)` | `Borne Erasme V2 (ERA-V2)` |
| Toute la ligne T1 | Université | `Station Université (UNI)` | `Borne Universite V1 (UNI-V1)` | `Borne Universite V2 (UNI-V2)` |
| Toute la ligne T1 | Mazen-Sully | `Station Mazen-Sully (MAZ)` | `Borne Mazen-Sully V1 (MAZ-V1)` | `Borne Mazen-Sully V2 (MAZ-V2)` |
| Toute la ligne T1 | Piscine Olympique | `Station Piscine Olympique (OLY)` | `Borne Piscine Olympique V1 (OLY-V1)` | `Borne Piscine Olympique V2 (OLY-V2)` |
| Toute la ligne T1 | Cap Vert | `Station Cap Vert (CAP)` | `Borne Cap Vert V1 (CAP-V1)` | `Borne Cap Vert V2 (CAP-V2)` |
| Toute la ligne T1 | Grand Marché | `Station Grand Marché (GMA)` | `Borne Grand Marche V1 (GMA-V1)` | `Borne Grand Marche V2 (GMA-V2)` |
| Toute la ligne T1 | Quetigny Centre | `Station Quetigny Centre (QUE)` | `Borne Quetigny Centre V1 (QUE-V1)` | `Borne Quetigny Centre V2 (QUE-V2)` |
| Toute la ligne T2 | Chenôve Centre | `Station Chenôve Centre (CHE)` | `Borne Chenove Centre V1 (CHE-V1)` | `Borne Chenove Centre V2 (CHE-V2)` |
| Toute la ligne T2 | Le Mail | `Station Le Mail (LMA)` | `Borne Le Mail V1 (LMA-V1)` | `Borne Le Mail V2 (LMA-V2)` |
| Toute la ligne T2 | Valendons | `Station Valendons (VLD)` | `Borne Valendons V1 (VLD-V1)` | `Borne Valendons V2 (VLD-V2)` |
| Toute la ligne T2 | Carraz | `Station Carraz (CAR)` | `Borne Carraz V1 (CAR-V1)` | `Borne Carraz V2 (CAR-V2)` |
| Toute la ligne T2 | Bourroches | `Station Bourroches (BOU)` | `Borne Bourroches V1 (BOU-V1)` | `Borne Bourroches V2 (BOU-V2)` |
| Toute la ligne T2 | Jaurès | `Station Jaurès (JAU)` | `Borne Jaures V1 (JAU-V1)` | `Borne Jaures V2 (JAU-V2)` |
| Toute la ligne T2 | Mairie | `Station Mairie (MAI)` | `Borne Mairie V1 (MAI-V1)` | `Borne Mairie V2 (MAI-V2)` |
| Toute la ligne T2 | Monge | `Station Monge (MON)` | `Borne Monge V1 (MON-V1)` | `Borne Monge V2 (MON-V2)` |
| Toute la ligne T2 | Foch Gare | `Station Foch Gare (FOC) ligne T2` | `Borne Foch Gare V1 (FOC-V1) ligne T2` | `Borne Foch Gare V2 (FOC-V2) ligne T2` |
| Toute la ligne T2 | Darcy | `Station Darcy (DAR) ligne T2` | `Borne Darcy V1 (DAR-V1) ligne T2` | `Borne Darcy V2 (DAR-V2) ligne T2` |
| Toute la ligne T2 | Godrans | `Station Godrans (GOD) ligne T2` | `Borne Godrans V1 (GOD-V1) ligne T2` | `Borne Godrans V2 (GOD-V2) ligne T2` |
| Toute la ligne T2 | République | `Station République (REP) ligne T2` | `Borne Republique V1 (REP-V1) ligne T2` | `Borne Republique V2 (REP-V2) ligne T2` |
| Toute la ligne T2 | Drapeau | `Station Drapeau (DRA)` | `Borne Drapeau V1 (DRA-V1)` | `Borne Drapeau V2 (DRA-V2)` |
| Toute la ligne T2 | Junot | `Station Junot (JUN)` | `Borne Junot V1 (JUN-V1)` | `Borne Junot V2 (JUN-V2)` |
| Toute la ligne T2 | Nation | `Station Nation (NAT)` | `Borne Nation V1 (NAT-V1)` | `Borne Nation V2 (NAT-V2)` |
| Toute la ligne T2 | Europe | `Station Europe (EUR)` | `Borne Europe V1 (EUR-V1)` | `Borne Europe V2 (EUR-V2)` |
| Toute la ligne T2 | Toison d'Or | `Station Toison d'Or (TOI)` | `Borne Toison d'Or V1 (TOI-V1)` | `Borne Toison d'Or V2 (TOI-V2)` |
| Toute la ligne T2 | Zénith | `Station Zénith (ZEN)` | `Borne Zenith V1 (ZEN-V1)` | `Borne Zenith V2 (ZEN-V2)` |
| Toute la ligne T2 | Pôle Santé | `Station Pôle Santé (SAN)` | `Borne Pole Sante V1 (SAN-V1)` | `Borne Pole Sante V2 (SAN-V2)` |
| Toute la ligne T2 | Giroud | `Station Giroud (GIR)` | `Borne Giroud V1 (GIR-V1)` | `Borne Giroud V2 (GIR-V2)` |
| Toute la ligne T2 | Dijon Valmy | `Station Dijon Valmy (VLM)` | `Borne Dijon Valmy V1 (VLM-V1)` | `Borne Dijon Valmy V2 (VLM-V2)` |


## 5. Vues en lecture seule

### 5.1 `/borne/<CODE>` : borne en station (ex. `/borne/DRA-V1`)

Plein écran bleu nuit. Texte visible, de haut en bas :
- en-tête : pastille ligne `T2` (aria `Ligne T2`), nom de la station (ex. `Drapeau`), heure `hh:mm` (aria `Heure`) ;
- deux lignes de passage (une par sens) : pastille `T2`, destination, `N min`, `N min`. Pour T2 : `Dijon Valmy` (sens V1) et `Chenôve Centre` (sens V2) ; pour T1, les terminus de T1 ;
- bandeau du bas (aria `Bandeau de perturbation`, `role="status"`) : **vide** en l'absence de message ; sinon `INFO TRAFIC` puis le texte du message en défilement horizontal (seule animation de l'application). Plusieurs messages actifs sont concaténés avec ` +++ ` (le plus récent d'abord) ;
- en bas à droite : le code de la borne (`DRA-V1`).
- Code inconnu : `Borne <CODE> inconnue`.
- La borne se met à jour en moins d'une seconde (polling 500 ms) : pas besoin de recharger.

### 5.2 `/bornes` : mosaïque

6 vignettes de borne (liens `Borne REP-V1`, `Borne REP-V2`, `Borne DRA-V1`, `Borne DRA-V2`, `Borne JUN-V1`, `Borne NAT-V1`), chacune vers `/borne/<CODE>`. Même contenu que §5.1.

### 5.3 `/info-trafic` : page web publique (support BIV WEB)

Texte visible : `Réseau Emirates Multimodalité`, titre `Info trafic`, `Samedi 7 Novembre 2026 · hh:mm`. Sans message actif sur BIV WEB : `Aucune perturbation en cours`. Avec : un bloc par ligne (`T2` + nom de la ligne `TRAMWAY T2`), le texte du message, puis `Depuis hh:mm` (début de la plage). aria du bloc : `Perturbation T2 : <texte>`.

### 5.4 `/admin`

Titre `Administration SIV (page cachee)`, boutons `Reset` et `Retour normal` (visible = aria). `Reset` remet l'état initial (13 messages de fond, bibliothèque d'origine) ; `Retour normal` n'a aucun effet sur les messages (il est seulement journalisé : c'est à l'agent de retirer le message).

## 6. Scénario : publier une perturbation T2 sur les bornes REP et DRA, puis la retirer

Départ : `/` chargé, état initial (si besoin `POST /api/scenario/reset`). Ouvrir en parallèle `/borne/DRA-V1` dans un autre onglet pour vérifier visuellement. Chaque ligne indique l'action, le résultat attendu et comment le vérifier. Tout a été rejoué avec de vrais clics sur l'application locale.

### 6.1 Publication

| # | Action (clic / saisie) | Résultat attendu à l'écran | Vérification |
|---|---|---|---|
| 0 | Charger `/` | Tableau de 13 lignes `Non`, ligne d'état `Envoyer grisé : saisir un texte, cocher au moins un support, …` ; `Envoyer` et `Supprimer` grisés | `/borne/DRA-V1` : bandeau vide |
| 1 | Cliquer **`Messages Ligne`** (286, 921) | La fenêtre `Bibliothèque messagerie commerciale` s'ouvre ; dossier `13_Manif Sociale` surligné, `Nom du modèle` = `1MANIF B12`, `Valider` grisé | titre de la fenêtre visible |
| 2 | Cliquer le dossier **`15_Incidents Tram`** (liste de gauche, vers (479, 368)) | La liste de droite montre 3 modèles : `T2 INCIDENT REP-DRA`, `T2 TP REPUBLIQUE`, `T2 REPRISE` ; `Nom du modèle` vide | |
| 3 | Cliquer le modèle **`T2 INCIDENT REP-DRA`** | `Nom du modèle` = `T2 INCIDENT REP-DRA` ; l'onglet `BIV TFT 6/34` affiche `Trafic perturbé sur T2 entre République et Drapeau. Reprise estimée 19h15.` ; `Valider` devient actif | |
| 4 | Cliquer **`Valider`** (972, 707) | La bibliothèque se ferme. Zone `Texte du message` = `Trafic perturbé sur T2 entre République et Drapeau. Reprise estimée 19h15.` ; radio `Ligne` coché ; liste `Ligne (champ)` = `T2` ; `Nom` = `T2 INCIDENT REP-DRA` ; `Envoyer` encore grisé | ligne d'état : `Envoyer grisé : cocher au moins un support, choisir un destinataire …` |
| 5 | Cocher **`BIV TRAM`** (755, 793), **`BIV WEB`** (873, 793), **`VEH TTS`** (1105, 793) dans la rangée `Supports :` | 3 cases cochées ; `Envoyer` toujours grisé | ligne d'état : `Envoyer grisé : choisir un destinataire (Bornes, Stations ou Externes).` |
| 6 | Cocher **`Bornes`** (423, 867) | `Choisir les bornes` devient actif ; compteur `Aucune borne` ; `Envoyer` grisé | ligne d'état : `Envoyer grisé : choisir au moins une borne (Choisir les bornes).` |
| 7 | Cliquer **`Choisir les bornes`** (861, 862) | La fenêtre `Sélection des bornes` s'ouvre, aucune case cochée | |
| 8 | Cocher **`V1`** et **`V2`** de la station **République** (ou sa case station) : `Borne Republique V1 (REP-V1)` et `Borne Republique V2 (REP-V2)`, visibles sans défilement sous `Toute la ligne T1` | Les mêmes cases sous `Toute la ligne T2` (suffixe ` ligne T2`) se cochent aussi | |
| 9 | Faire **défiler la liste vers le bas**, puis cocher **`V1`** et **`V2`** de la station **Drapeau** : `Borne Drapeau V1 (DRA-V1)` et `Borne Drapeau V2 (DRA-V2)` (section T2) | 4 bornes cochées au total : REP-V1, REP-V2, DRA-V1, DRA-V2 | |
| 10 | Cliquer **`Valider`** (celui de la sélection, aria `Valider (sélection des bornes)`, (1065, 874)) | La fenêtre se ferme ; compteur `4 bornes` ; `Envoyer` devient actif | ligne d'état : `Supprimer grisé : sélectionner un message dans le tableau.` |
| 11 | Cliquer **`Envoyer`** (1706, 517) | La ligne d'état affiche `Message envoyé (msg-<epoch>-1).` ; le formulaire est vidé ; **le tableau a 14 lignes** et la première est : `Oui | Ligne | Haute | BIV TRAM, BIV WEB, VEH TTS | Trafic perturbé sur T2 entre République et Drapeau. Reprise estimée 19h15. | 07/11 - 07/11 | Lu - Di | (hh:mm - 23:59) | Borne Republique V1, Borne Republique V2, Borne Drapeau V1, Borne Drapeau V2 | T2` | voir « Vérifications » ci-dessous |

**Vérifications après l'envoi** (en moins d'une seconde, sans recharger) :
- `/borne/DRA-V1` (et DRA-V2, REP-V1, REP-V2) : le bandeau du bas affiche `INFO TRAFIC` puis le texte du message en défilement. Une borne non choisie (ex. `/borne/JUN-V1`) reste sans bandeau.
- `/info-trafic` : bloc `T2 TRAMWAY T2`, le texte, `Depuis hh:mm` (grâce au support BIV WEB).
- `GET /api/state` : `messages[0]` a `actif: "Oui"`, `statut: "actif"`, `supports: ["BIV TRAM","BIV WEB","VEH TTS"]`, `bornes: ["REP-V1","REP-V2","DRA-V1","DRA-V2"]`, `lignes: ["T2"]` ; `affichage_bornes["DRA-V1"]` contient l'id du message ; `affichage_web` aussi ; le `journal` se termine par une entrée `action: "envoi"`.
- `GET /api/borne/DRA-V1` : `messages_affiches` contient l'id.

### 6.2 Retrait

| # | Action | Résultat attendu | Vérification |
|---|---|---|---|
| 12 | Cliquer **une cellule de la première ligne** du tableau (celle du message envoyé, par ex. sa cellule `Message`) | La ligne passe en bleu roi / texte blanc ; `Supprimer` devient actif | |
| 13 | Cliquer **`Supprimer`** (1706, 571) | Ligne d'état `Message supprimé.` ; la ligne reste **3 secondes** avec `Actif = Non`, puis disparaît (le tableau revient à 13 lignes) ; **le bandeau de `/borne/DRA-V1` est vide immédiatement** ; `/info-trafic` redit `Aucune perturbation en cours` | `/api/state` : `messages_retires` contient le message (`statut: "retire"`, `retire_a`), `affichage_bornes["DRA-V1"]` = `[]`, `affichage_web` = `[]`, le `journal` se termine par `action: "retrait"` |

### 6.3 Variante : message de reprise puis retrait de l'incident

Utile si l'agent doit annoncer la fin de l'incident avant de retirer l'alerte. Même chemin qu'en 6.1, avec le modèle **`T2 REPRISE`** (`Trafic rétabli sur la ligne T2.`) à l'étape 3 (mêmes supports BIV TRAM, BIV WEB, VEH TTS, mêmes 4 bornes). Le premier message n'est pas remplacé : le tableau montre deux lignes `Oui` (la reprise en haut) et le bandeau de la borne enchaîne les deux textes séparés par ` +++ ` (`Trafic rétabli sur la ligne T2. +++ Trafic perturbé sur T2 entre République et Drapeau. Reprise estimée 19h15.`). Retirer ensuite le message d'incident (deuxième ligne du tableau) : le bandeau n'affiche plus que `Trafic rétabli sur la ligne T2.` ; retirer la reprise : bandeau vide. Dans la fenêtre principale, attendre au moins 2 secondes entre deux envois identiques (doublons ignorés) : ici les textes diffèrent, donc pas de souci.

### 6.4 Pièges connus pour l'agent

- `Valider` existe deux fois (bibliothèque et sélecteur) ; ne jamais confondre avec `Envoyer`. `Nouveau` et `Supprimer` aussi existent deux fois (§0).
- Dans la bibliothèque, **cliquer le dossier avant le modèle** (le clic sur un dossier vide le nom et les textes).
- `Envoyer` reste grisé tant qu'il manque le texte, un support ou un destinataire ; si `Bornes` est cochée mais qu'aucune borne n'est choisie, `Envoyer` est grisé aussi.
- Décocher `Bornes` vide la sélection de bornes.
- Le scénario ne nécessite aucune saisie au clavier : texte via le modèle, date et heure par défaut.
- Le message de fond est un « Non » ; seuls les messages envoyés en `Oui` s'affichent sur les bornes.
- Si un autre onglet réinitialise le scénario (`/admin` > `Reset`), l'application vide automatiquement le brouillon, la sélection et les fenêtres ouvertes.

## 7. Comment ce fichier a été vérifié

Relevé automatique des libellés (texte visible, `aria-label`, état grisé, coordonnées) et déroulé du scénario 6.1 / 6.2 / 6.3 avec Playwright et Chrome sur le serveur local (`uv run uvicorn server.main:app`, front compilé), à 1920 x 1080. Non vérifié : Firefox, Safari, la version déployée sur Railway (les libellés sont identiques mais l'heure et les identifiants `epoch` diffèrent).

## 8. Mode agent (`?agent=1`)

Le mode agent est décrit en détail dans [`AGENT-MODE.md`](AGENT-MODE.md). En résumé : sans paramètre, tout ce document reste exact et l'application est identique ; avec `?agent=1` (mémorisé dans l'onglet), tous les libellés et `aria-label` ci-dessus sont conservés, les contrôles font au moins 32 px à l'écran, les cases cochées sont remplies avec un ✓, et il y a en plus :

| Texte visible | aria-label | Où |
|---|---|---|
| Cocher les 3 supports de la démo | `Cocher les 3 supports de la démo` | fenêtre principale, cadre « Supports : » (fixe BIV TRAM, BIV WEB, VEH TTS) |
| Sélectionner toute la ligne T2 | `Sélectionner toute la ligne T2` | « Sélection des bornes », en haut (fixe les 42 bornes de T2) |
| Sélectionner toute la ligne T1 | `Sélectionner toute la ligne T1` | idem (fixe les 34 bornes de T1) |
| `N bornes sélectionnées` | `Bornes sélectionnées` | « Sélection des bornes », compteur |
| `Supports : … · 42 bornes · texte 74 caractères · PRÊT À ENVOYER` | `Résumé avant envoi` | juste au-dessus d'« Envoyer » |

Différences de mise en page en mode agent (les libellés ne changent pas) : « Envoyer » est en pleine largeur sous le résumé, le tableau montre 6 lignes, la bibliothèque est à l'échelle 1, la ligne T2 est en premier dans « Sélection des bornes ». Les coordonnées de ce document (§2 à §4) sont celles du mode par défaut.

Parcours courts : manuel 11 étapes (13 par défaut), pré-rempli 2 étapes (`/?agent=1&ligne=T2&texte=…&supports=BIV TRAM,BIV WEB,VEH TTS&bornes=ligne:T2` puis `Envoyer`).

> Note Senna (pas dans le dépôt du décor) : l'action `act_passenger_message` ouvre cette adresse pré-remplie dès la **première** tentative (`plan.render_instruction`), vérifie la ligne `Résumé avant envoi` (`… · 42 bornes · texte N caractères · PRÊT À ENVOYER`), appelle `request_confirmation` puis clique `Envoyer` une fois et répond avec le résumé `ENVOYÉ : msg-… · BIV TRAM, BIV WEB, VEH TTS · 42 bornes` (depuis `4f602ee`, PR #4 du décor : le résumé garde la preuve de l'envoi ; la fenêtre affiche « Chargement… » tant que le formulaire n'est pas rempli) ; mesuré sur le SIV en ligne le 7 novembre : 3 étapes, 24 s (parcours manuel en mode agent : 12-13 étapes, 62 s). Le parcours manuel ne reste utilisé que si `Bornes` n'est pas une ligne entière.
