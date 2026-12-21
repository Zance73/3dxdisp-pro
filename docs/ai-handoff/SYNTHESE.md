# Synthèse de reprise — fork 3dxdisp-pro (SpacePilot Pro LCD sous Linux)

Document destiné à une IA (ou un humain) qui reprend le projet. Il résume
le contexte, l'état du code, les conventions et ce qui reste à faire.
Il ne dépend d'aucun assistant en particulier : le travail a été fait avec
Claude et doit pouvoir être poursuivi avec un autre (par exemple Mistral
Le Chat / Vibe) à partir de ce seul fichier et du dépôt.
Dernière mise à jour : 21 décembre 2026.

**Pour reprendre** : lire ce fichier en entier, puis partir de `main`
(section 3), respecter les règles de la section 2, tester comme en
section 6. Les points ouverts sont en section 8.

---

## 1. Contexte et objectif

- **Matériel** : 3Dconnexion **SpacePilot Pro** (USB `046d:c629`), avec écran
  LCD couleur 320×240 et touches autour de l'écran (bezel).
- **Poste principal Linux** : **CachyOS**, **KDE Plasma 6 sous Wayland**.
  Shell de l'utilisateur : **fish** (donner des commandes compatibles fish :
  `; and` au lieu de `&&`, pas de `$(...)` bash, ou dire de lancer `bash`
  d'abord ; fish signale aussi une erreur sur un glob sans correspondance).
- **Dépôt** : fork <https://github.com/Zance73/3dxdisp-pro> du projet amont
  `MiguelDLM/3dxdisp-pro`. **Ne jamais pousser vers l'amont.**
- **But** : retrouver sous Linux le confort de 3DxWare sous Windows :
  profil de touches qui change selon l'application au premier plan,
  affichage des profils « façon Windows », réactivité des touches.

### Phase Windows (antérieure, hors de ce dépôt)

Sous Windows 11, le pilote LCD Logitech de 2009 (`lgpbtdd.sys`) est bloqué
par l'intégrité de la mémoire (HVCI, section INIT inscriptible et
exécutable → code 39). Solution retenue : remplacer le pilote de
l'interface `MI_00` par **WinUSB** et piloter l'écran avec un petit
programme C# maison (**SppLcd**, v0.1 conservée car la v0.2 multithread
était signalée par Sophos comme « Generic ML PUA » ; consigne : ne pas
modifier du code dans le seul but d'échapper à un antivirus). Le correctif
de `LcdLabelHelper` (v1.1, repli sur les traductions en-US) a réparé les
libellés vides des touches 2, 7, 8, 9. Ces fichiers ne sont pas dans ce
dépôt.

---

## 2. Préférences et règles de l'utilisateur (à respecter)

1. **Répondre en français.**
2. **Demander confirmation pour toute action sensible** (consigne explicite).
3. **Montrer des captures/maquettes avant de modifier l'affichage**, pour
   valider qu'on parle de la même chose ; proposer un **plan d'attaque**
   avant une nouvelle fonctionnalité et poser les questions utiles.
4. **Une branche par chantier** (`claude/...`, `mistral/...`…), pour garder une trace ;
   **merge global vers `main` plus tard**, uniquement quand l'utilisateur
   confirme que les tests sont concluants (lui redemander avant).
5. Commandes à donner : compatibles **fish**.
6. Ne pas inclure de données personnelles (e-mail, nom) dans le dépôt ou
   des requêtes externes.

---

## 3. Branches et historique

Les trois branches de travail sont parties de `main` du fork, empilées :

| Branche | Contenu | Statut |
|---|---|---|
| `claude/auto-profile-test` | Profil auto par application + optimisation réactivité (c3dfdb0, 954b280, 40b0a05) | Validé sur matériel, mergé |
| `claude/windows-profile-view` | + vue « façon 3DxWare », icône d'app, en-tête unifié, surbrillance du banc actif, suppression du bandeau OSD au changement de banc (c1d711d → ede76de) | Validé sur matériel, mergé |
| `claude/profile-import-export` | + import/export des profils en JSON (aaf58e8) + cette synthèse (cd45a89) | Import et export validés sur matériel, mergé |

**Merge global fait** le 21 décembre 2026 via la pull request
[#1](https://github.com/Zance73/3dxdisp-pro/pull/1) (merge commit
`56ef569`, historique conservé). Les branches `claude/*` sont gardées
pour la trace.

**`main` est désormais la base** de tout nouveau chantier : créer une
branche dédiée à partir de `main`, et ne la merger (pull request sur le
fork, jamais vers l'amont) qu'après validation par l'utilisateur. Le
préfixe `claude/` est historique ; un autre préfixe (par exemple
`mistral/...`) convient, l'important est une branche par chantier.

Commits : l'auteur utilisé dans le dépôt est
`3dxdisp-pro user <user@localhost>` (pas de nom ni d'e-mail réels,
cf. règle 6), par exemple
`git -c user.name="3dxdisp-pro user" -c user.email=user@localhost commit ...`.

Installation chez l'utilisateur : mode **source** (`install.sh`), le
service systemd utilisateur `spacepilot-lcd` exécute directement
`~/3dxdisp-pro/venv/bin/python ~/3dxdisp-pro/spnav_lcd_daemon.py`. Le code
actif est donc celui de la branche extraite dans `~/3dxdisp-pro`
(changer de branche = changer le code au prochain redémarrage du service).

Commandes utiles côté utilisateur (fish) :

```fish
cd ~/3dxdisp-pro; and git fetch origin; and git checkout main; and git pull
systemctl --user restart spacepilot-lcd
journalctl --user -u spacepilot-lcd -b
```

---

## 4. Protocole matériel (rappel)

- Interface USB 0 (`MI_00`).
- **Image** : bulk OUT `0x02`, en-tête de 512 octets + 320×240 pixels
  **RGB565 little-endian**, écrits **colonne par colonne**
  (index = x·240 + y).
- **Luminosité** : requête vendor `0x41` / `0x0A`, 9 octets de données.
- **Touches du bezel** : interrupt IN `0x81`, masque sur 2 octets :
  Settings `0x1`, Back `0x2`, Menu `0x4`, OK `0x8`, Right `0x10`,
  Left `0x20`, Down `0x40`, Up `0x80`, Light `0x200`.
- **Boutons SpaceMouse** (via spacenavd) : touches de fonction physiques
  1–5 = boutons 12–16 ; leur seconde fonction « 6–10 » = boutons 17–21,
  atteinte en basculant le banc avec **Menu** (bouton 0, réservé quand un
  profil est actif).

---

## 5. Architecture (fichiers modifiés ou ajoutés par ce fork)

### Profil automatique par application (KDE Plasma Wayland)

- `kwin/spacepilot-lcd-focus/` (`metadata.json`, `contents/code/main.js`) :
  script KWin qui, sur `workspace.windowActivated`, appelle en D-Bus
  `org.spacepilotlcd.Focus /Focus WindowActivated(s resourceClass,
  s desktopFileName, s resourceName)` (ignore bureau, docks, fenêtres
  spéciales).
- `focuswatch.py` : `FocusWatcher` sert ce nom D-Bus avec **jeepney**
  (session bus, flag 4 = ne pas remplacer, `poll()` non bloquant,
  `stop()`, gère Ping et répond UnknownMethod). Pas de resynchronisation
  KWin (elle déchargeait le script : bug corrigé).
- `install-autoprofile.sh` : installe jeepney dans le venv, installe/met à
  jour le script KWin (`kpackagetool6`), l'active (`kwriteconfig6`),
  `qdbus6 org.kde.KWin /KWin reconfigure`, redémarre le service ;
  `--uninstall` disponible.
- `lcdconfig.py` : clé `auto_profile = {"enabled": True, "fallback":
  "default"}` ; chaque profil peut avoir `"apps": [...]` (classes de
  fenêtre, minuscules) ; `auto_profile_active(cfg)`,
  `profile_for_app(cfg, ids)` ; `save_state` fusionne dans `state.json`
  (contient `recent_apps`).

### Réactivité

- `spnav_lcd_daemon.py` : classe `BezelReader` (thread dédié de lecture
  interrupt, timeout 500 ms, file `queue`, `None` poussé sur USBError) ;
  la boucle principale attend sur la file au lieu de lectures bloquantes.
- `sysstats.py` : `nvidia-smi` interrogé dans un thread, résultat en cache
  (rafraîchi après 1,5 s).
- `spplcd.py` : conversion RGB565 par tables (LUT Pillow +
  `ImageChops.add` + `Image.merge("LA")`) : ~12 ms → ~0,5 ms par image.

### Affichage

- `applets.py` :
  - Couleurs communes `_W_BG`, `_W_BAR`, `_W_LINE`, `_W_TEXT`, `_W_DIM`,
    `_W_ACCENT` (jaune/orangé de l'heure), `_W_HILITE` (bandeau du banc
    actif).
  - `draw_header(img, d, title, icon=None)` : en-tête **unique** de toutes
    les pages (hauteur `HEADER_H = 32`, titre police 18, heure en
    `_W_ACCENT`, icône 24 px). `page_base()` l'utilise. La page Horloge
    n'a volontairement pas d'en-tête.
  - `render_active_profile_windows` : vue « 3DxWare » (touches 1–4 aux
    coins, 5 dans un cadre central, seconde fonction en dessous). Le banc
    actif est en grande police blanche sur bandeau `_W_HILITE` avec
    chiffre jaune, l'autre en petit gris (« variante C » choisie par
    l'utilisateur). Option de page `layout` : `"windows"` (défaut) ou
    `"pad"` (ancienne vue).
  - `_app_title(ui)` : nom du profil, sinon classe d'application
    embellie.
- `appicons.py` : `AppIcons(size=24)` trouve l'icône de l'application
  (index des `.desktop` + `StartupWMClass`, flatpak inclus ; thème
  d'icônes KDE + héritage + hicolor ; PNG ≤ 128 px ou SVG rendu par
  `rsvg-convert`), chargement en arrière-plan, cache disque
  `~/.cache/spacepilot-lcd/icons`.
- Daemon : plus de bandeau OSD quand Menu bascule le banc (la page
  l'affiche déjà) ; les autres OSD (profil, luminosité, page) restent.

### Paramètres (`lcd_settings.py`, PySide6)

- Onglet **Profils** : champ « Applications » par profil, liste des
  fenêtres récemment actives (bouton Refresh), combo « Other windows »
  (profil de repli).
- **Import… / Export…** (branche `claude/profile-import-export`) :
  - Export : liste à cocher (tout coché par défaut) → fichier JSON.
  - Import : accepte un export, tout fichier avec une liste `profiles`
    (`config.json`, `examples/profiles.json`), une liste de profils ou un
    profil seul. Validation complète avant toute modification
    (`lcdconfig.read_profiles`, `ProfileFileError`). Conflit de nom :
    Remplacer / Garder les deux (« Nom (2) ») / Ignorer, case « même
    choix pour les autres ». Enregistrement seulement via **Apply**.
  - Format :
    ```json
    {"format": "spacepilot-lcd-profiles", "version": 1,
     "profiles": [{"name": "FreeCAD", "apps": ["org.freecad.freecad"],
                   "bindings": {"12": {"label": "Vue isométrique", "keys": "0"}}}]}
    ```
    Limites : boutons 1–30, nom ≤ 64 caractères, pas de caractères de
    contrôle, ≤ 200 profils, fichier ≤ 1 Mio. Le réglage de repli n'est
    pas exporté (choix de l'utilisateur).

Configuration : `~/.config/spacepilot-lcd/config.json` (rechargée à chaud
par le daemon), état : `~/.config/spacepilot-lcd/state.json`.

---

## 6. Méthode de test utilisée (sans le matériel)

- Rendu des pages avec Pillow (`applets.RENDERERS[...]`), vérification
  320×240, planche de captures envoyée à l'utilisateur.
- Interface Qt en `QT_QPA_PLATFORM=offscreen` avec un
  `XDG_CONFIG_HOME` temporaire, dialogues simulés (monkeypatch de
  `QFileDialog`, `QDialog.exec`), captures via `grab()`.
- D-Bus : `dbus-run-session` + `dbus-send` pour simuler le script KWin.
- `BezelReader` avec un faux périphérique USB.
- Dépendances de test : `pyusb`, `pillow`, `jeepney`, `PySide6`
  (`requirements.txt`).

---

## 7. Pièges rencontrés

- Profils sans `apps` : le suivi des fenêtres doit tourner dès que la
  fonction est activée, sinon `recent_apps` reste vide (cercle vicieux).
- Ne pas faire `unloadScript` + `start` côté KWin : cela décharge le
  script ; `qdbus6 org.kde.KWin /KWin reconfigure` suffit.
- Le clavier virtuel (`keyinjector.py`) **appuie puis relâche** aussitôt :
  un raccourci « maintenir ctrl » ne fonctionne pas.
- Les icônes en cache gardent leur ancienne taille : vider
  `~/.cache/spacepilot-lcd/icons` après un changement de taille.
- Pillow n'a pas de packer « BGR;16 » : d'où la conversion par LUT.

---

## 8. Reste à faire / idées

1. ~~Tests utilisateur de l'import/export~~ : faits, concluants.
2. ~~Merge global vers `main`~~ : fait (PR #1).
3. Utilisation au quotidien sur `main` ; corriger au fil de l'eau sur
   des branches dédiées.
4. Abandonné : choix des couleurs des textes dans les paramètres
   (l'utilisateur estime que c'est déjà couvert).
5. Idées non demandées : vérifier les classes de fenêtre réelles
   (`blender`, `libreoffice-calc`) dans « Recently focused » ;
   éventuellement un import des profils 3DxWare (format différent,
   chantier à part, refusé pour l'instant).

Des profils d'exemple au format d'export (Blender Edit, Blender Sculpt,
LibreOffice Calc) ont été fournis à l'utilisateur et sont rangés dans
[`profils/`](profils/) (avec `apps` renseignées et les touches `ctrl`/`shift`
seules de Sculpt remplacées) ; `examples/profiles.json` reste importable tel
quel.
