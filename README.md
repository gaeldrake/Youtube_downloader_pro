# YouTube Downloader Pro

**YouTube Downloader Pro** est une application de bureau moderne pour télécharger des vidéos et de l’audio YouTube, Facebook et Instagram, ainsi que des pins, images et vidéos Pinterest, avec **PySide6**, **yt-dlp** et une interface graphique soignée.

Le projet combine une fenêtre principale complète, une file de téléchargements persistante, un historique, des réglages avancés et une **fenêtre flottante de téléchargement rapide** inspirée d’une version de référence.

> L’application est modulaire : l’interface Qt est organisée dans `src/`, tandis que `main.py` assure l’initialisation et le lancement. Le Tkinter de la version de référence n’est pas utilisé par l’application PySide6.

---

## Sommaire

1. [Présentation](#présentation)
2. [Fonctionnalités](#fonctionnalités)
3. [Prérequis](#prérequis)
4. [Installation](#installation)
5. [Lancement](#lancement)
6. [Premier téléchargement](#premier-téléchargement)
7. [Fenêtre flottante](#fenêtre-flottante)
8. [Pages de l’application](#pages-de-lapplication)
9. [Réglages et configuration](#réglages-et-configuration)
10. [Raccourcis clavier](#raccourcis-clavier)
11. [Contrôle de santé](#contrôle-de-santé)
12. [Données et persistance](#données-et-persistance)
13. [Dépannage](#dépannage)
14. [Architecture du projet](#architecture-du-projet)
15. [Développement et contribution](#développement-et-contribution)
16. [FAQ](#faq)
17. [Sécurité, confidentialité et licence](#sécurité-confidentialité-et-licence)

---

## Présentation

YouTube Downloader Pro est conçu pour ceux qui veulent :

- télécharger une vidéo YouTube/Facebook/Instagram, une image Pinterest, une miniature Instagram ou uniquement une piste audio ;
- choisir la qualité et le format ;
- traiter une playlist YouTube ou un board Pinterest sans télécharger nécessairement tous ses éléments ;
- gérer plusieurs téléchargements en parallèle ;
- suivre la progression, la vitesse et le temps restant ;
- reprendre ou annuler des téléchargements ;
- activer **Auto-download** dans la fenêtre flottante pour télécharger automatiquement une URL de média unique copiée dans le presse-papiers ;
- accéder rapidement à une URL depuis une petite fenêtre toujours au premier plan ;
- conserver une file de travail entre deux lancements de l’application.

L’interface est entièrement construite avec **PySide6**. YouTube, Facebook et Instagram utilisent **yt-dlp** ; Pinterest utilise un moteur HTTP dédié dans `src/pinterest.py`, sans dépendance supplémentaire. Les téléchargements optionnels d’un profil Instagram public utilisent `instaloader`.

---

## Fonctionnalités

### Téléchargements

- Vidéos et pistes audio.
- Choix de la qualité vidéo et de la qualité audio.
- Formats vidéo : `MP4`, `MKV`, `WEBM`, `AVI`, `MOV`.
- Formats audio : `MP3`, `M4A`, `FLAC`, `WAV`, `AAC`, `OPUS`.
- Vidéos simples, Shorts, lives et URLs `/embed/`.
- Vidéos, Reels et liens courts Facebook (`facebook.com`, `fb.watch`, `fb.com`).
- Publications, Reels, TV, Stories et liens courts Instagram, avec audio, lots et miniature seule.
- Téléchargement optionnel des vidéos publiques d’un profil Instagram avec `instaloader`.
- Pins Pinterest, images, vidéos et extraction audio avec FFmpeg.
- Boards Pinterest avec sélection des pins à télécharger.
- Playlists avec sélection des éléments à télécharger.
- Import de plusieurs URLs, une par ligne ou depuis un fichier `.txt`.
- Export de l’historique au format CSV.
- Mode CLI pour les infos, téléchargements, l’historique et le CSV.
- Glisser-déposer d’URLs sur les fenêtres principales et flottantes.
- Détection automatique des URLs copiées dans le presse-papiers.

### File de téléchargement

- Plusieurs téléchargements simultanés, avec nombre de workers configurable.
- Progression, vitesse, ETA et informations d’erreur.
- Pause, reprise et annulation.
- Nouvelles tentatives automatiques pour certaines erreurs transitoires, avec des délais de 5, 15 puis 45 secondes.
- Réessai manuel des téléchargements en échec.
- Sauvegarde de la file en cours pour éviter de la perdre à la fermeture.
- Nettoyage des fichiers partiels après une annulation.
- Historique des téléchargements terminés ou en échec.

### Fenêtre flottante

- Fenêtre sans bordure système, toujours au premier plan.
- Déplacement par la barre de titre.
- Vue minimale avec champ d’URL et compteurs.
- Listes **Available**, **Pending** et **Failed**.
- Actions **Select**, **Retry** et suppression.
- Options rapides vidéo/audio et options personnalisées.
- Sélection des vidéos d’une playlist ou des pins d’un board Pinterest.
- Options Pinterest pour les images, les vidéos, l’audio et les formats.
- Options Instagram vidéo/audio et action **Thumbnail only** pour une publication.
- Application des mêmes réglages à plusieurs médias compatibles disponibles.
- Panneau des téléchargements actifs.
- Notifications visuelles temporaires après l’ajout à la file.

### Options avancées

- SponsorBlock et catégories de segments à supprimer.
- Téléchargement des sous-titres et choix des langues.
- Conversion des sous-titres en SRT et intégration souple.
- Intégration ou écriture séparée de la miniature.
- Chapitres et métadonnées.
- Coupe FFmpeg, compression, filigrane texte et conversion de conteneur.
- Description texte associée à la vidéo.
- Archive des vidéos déjà téléchargées.
- Dossier de playlist optionnel.
- Modèle de nom de fichier personnalisé.
- Cookies depuis un navigateur ou depuis un fichier Netscape.
- Langue audio préférée et priorité des pistes.
- Limitation de débit et proxy.
- Départ planifié à une heure `HH:MM`.
- Ouverture du dossier et notification après téléchargement.

### Interface

- Cinq thèmes : **Midnight**, **Obsidian**, **Ocean**, **Dracula** et **Ash (Light)**.
- Barre latérale de navigation et statut global des liens/téléchargements.
- Raccourcis clavier et overlay d’aide.
- Icône système et menu contextuel lorsque l’environnement de bureau le permet.
- Contrôle de santé des dépendances et du dossier de téléchargement.

---

## Prérequis

### Logiciels

- **Python** : Python **3.11** est recommandé.
- **pip** pour installer les dépendances Python.
- **FFmpeg et ffprobe** dans le `PATH` pour le fusionnement des flux, la conversion audio et certaines métadonnées/miniatures.
- **Deno** est recommandé pour améliorer la compatibilité avec certains téléchargements YouTube ; l’application affiche un avertissement si son absence peut faire échouer certains téléchargements.
- Une connexion Internet pour récupérer les informations et les fichiers YouTube.
- Un environnement de bureau compatible Qt. L’icône système est facultative.

### Dépendances Python

Les dépendances sont déclarées dans [`requirements.txt`](requirements.txt) :

- `PySide6`
- `yt_dlp`
- `instaloader` — uniquement utilisé pour le bouton **Instagram profile…** ou l’option CLI `--instagram-profile`

`instaloader` figure dans la liste complète de `requirements.txt`, mais la fonctionnalité de profil reste optionnelle et la bibliothèque n’est chargée qu’au moment de son utilisation. FFmpeg, ffprobe et Deno sont des outils système distincts : ils ne sont pas installés par `requirements.txt`.

---

## Installation

### 1. Récupérer le projet

```bash
git clone https://github.com/gaeldrake/Youtube_downloader_pro.git
cd Youtube_downloader_pro
```

### 2. Créer un environnement virtuel

**Windows — PowerShell**

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
```

**Windows — Invite de commandes**

```bat
py -m venv .venv
.venv\Scripts\activate.bat
```

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Installer les dépendances Python

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Si `python` ne pointe pas vers l’environnement virtuel, utilisez l’exécutable Python de celui-ci, par exemple `.venv/bin/python` sur macOS/Linux ou `.venv\Scripts\python.exe` sous Windows.

### 4. Installer FFmpeg et ffprobe

FFmpeg doit être accessible depuis le terminal avec :

```bash
ffmpeg -version
ffprobe -version
```

Exemples d’installation :

**Windows avec winget**

```powershell
winget install --id Gyan.FFmpeg --silent --accept-source-agreements --accept-package-agreements
```

**macOS avec Homebrew**

```bash
brew install ffmpeg
```

**Debian / Ubuntu**

```bash
sudo apt update
sudo apt install ffmpeg
```

Après une installation, fermez puis rouvrez le terminal ou redémarrez l’application pour que le nouveau `PATH` soit pris en compte.

### 5. Installer Deno, recommandé

Deno peut être installé depuis [deno.land](https://deno.land/). La commande affichée dans les réglages de l’application dépend de votre système :

```bash
# macOS avec Homebrew
brew install deno

# Linux — utiliser de préférence le script officiel après lecture
curl -fsSL https://deno.land/install.sh | sh
```

Sous Windows, l’application propose la commande `winget install DenoLand.Deno`.

### 6. Vérifier l’installation

```bash
python --version
python -c "import PySide6, yt_dlp; print('Dépendances Python OK')"
ffmpeg -version
ffprobe -version
```

---

## Lancement

### Application normale

```bash
python main.py
```

Sous Windows, vous pouvez également utiliser :

```powershell
py main.py
```

ou double-cliquer sur [`yt_downloader_pro.pyw`](yt_downloader_pro.pyw).

Au premier lancement, si la bibliothèque yt-dlp est absente, l’application lance automatiquement son installation via pip avec un dialogue de progression. Pour effectuer cette mise à jour manuellement :

```bash
python -m pip install -U "yt-dlp[default]"
```

### Contrôle de santé autonome

```bash
python main.py --health-check
```

Ce mode ouvre le contrôle de santé avant le lancement normal. Si toutes les vérifications sont validées, le lancement automatique peut continuer ; vous pouvez également choisir manuellement de lancer ou de quitter.

### Mode ligne de commande

Le CLI ne nécessite pas PySide6 et utilise le même historique JSON que l’application :

```bash
# Informations sans téléchargement
python main.py --info "https://www.facebook.com/watch/?v=VIDEO_ID"

# Vidéo, audio ou traitement FFmpeg
python main.py "https://fb.watch/CODE" -o downloads
python main.py "https://fb.watch/CODE" --audio-only -af mp3 -aq 192
python main.py "https://fb.watch/CODE" --trim-start 00:30 --compress --crf 26

# Instagram : publication, audio, miniature seule ou profil public
python main.py "https://www.instagram.com/reel/CODE/" --audio-only -af mp3
python main.py "https://www.instagram.com/p/CODE/" --thumbnail-only
python main.py --instagram-profile @username --instagram-profile-limit 10
python main.py --batch-file instagram_urls.txt

# Historique et export CSV
python main.py --history
python main.py --export-csv download_history.csv
```

Utilisez `python main.py --help` pour la liste complète des options réseau, de sous-titres et de post-traitement. `python main.py --gui` force le lancement graphique.

---

## Premier téléchargement

1. Copiez l’URL d’une vidéo YouTube/Facebook/Instagram, d’un pin Pinterest ou d’un board Pinterest.
2. Ouvrez l’application avec `python main.py`.
3. Ajoutez l’URL avec l’une de ces deux méthodes :
   - dans **Start Download**, collez-la dans le champ prévu, puis appuyez sur **Entrée** ou cliquez sur **Add** ;
   - ouvrez **Open Download Window** et collez-la dans la fenêtre flottante.
4. Ouvrez **Pending Links** si nécessaire : l’application récupère d’abord les informations de la vidéo.
5. Lorsque le lien devient **Available**, cliquez sur **Download** pour utiliser les réglages par défaut, ou sur **Select & Download** pour choisir les éléments d’une playlist.
6. Pour personnaliser le type, la qualité, le format, la langue ou un extrait, ouvrez la fenêtre flottante, sélectionnez **Available → Select**, puis choisissez **VIDEO**, **AUDIO** ou les options personnalisées.
7. Suivez le téléchargement dans **Download Queue**.
8. Les fichiers sont enregistrés dans le dossier défini dans **Settings → Download location**.

### Import groupé

Dans **Start Download → Batch Import**, collez plusieurs URLs, une par ligne, puis cliquez sur **Add All URLs**. Vous pouvez aussi cliquer sur **Import .txt…** pour charger un fichier UTF-8 (les lignes vides et les commentaires commençant par `#` sont ignorés). Les doublons et les URLs invalides ne sont pas ajoutés une seconde fois.

### URLs acceptées

La validation accepte les adresses YouTube, Facebook, Instagram et Pinterest reconnues par l’application :

| Type de contenu | Exemple d’URL acceptée |
|---|---|
| Vidéo | `https://www.youtube.com/watch?v=VIDEO_ID` |
| Vidéo courte | `https://youtu.be/VIDEO_ID` |
| Short | `https://www.youtube.com/shorts/VIDEO_ID` |
| Direct | `https://www.youtube.com/live/VIDEO_ID` |
| Intégration | `https://www.youtube.com/embed/VIDEO_ID` ou `https://www.youtube-nocookie.com/embed/VIDEO_ID` |
| Playlist | `https://www.youtube.com/playlist?list=PLAYLIST_ID` |
| Chaîne | URL `youtube.com/@nom`, `/channel/...`, `/c/...` ou `/user/...` |
| Vidéo Facebook | `https://www.facebook.com/watch/?v=VIDEO_ID` |
| Reel Facebook | `https://www.facebook.com/reel/VIDEO_ID/` |
| Lien court Facebook | `https://fb.watch/CODE` |
| Publication Instagram | `https://www.instagram.com/p/CODE/` |
| Reel / TV Instagram | `https://www.instagram.com/reel/CODE/` ou `/tv/CODE/` |
| Story Instagram | `https://www.instagram.com/stories/USER/ID/` |
| Lien court Instagram | `https://instagr.am/CODE` |
| Pin Pinterest | `https://www.pinterest.com/pin/PIN_ID/` |
| Lien court Pinterest | `https://pin.it/CODE` |
| Board Pinterest | `https://www.pinterest.com/USER/board/BOARD/` |

`VIDEO_ID` correspond à l’identifiant YouTube de 11 caractères ; Facebook utilise son identifiant numérique ou le code du lien court. Instagram utilise le code de publication/Reel/TV, l’ID numérique d’une Story ou le code d’un lien court ; les paramètres de suivi sont retirés avant la mise en file. Le préfixe `https://` et le sous-domaine `www.` sont optionnels selon les motifs acceptés. Une URL de chaîne peut ouvrir une liste de vidéos ; les onglets imbriqués sont aplatis par le gestionnaire de liens. Les liens Facebook sont toujours traités comme des vidéos uniques. **Une URL de profil Instagram n’est jamais ajoutée comme média unique** : utilisez **Instagram profile…** pour lancer séparément le téléchargement optionnel avec `instaloader`. Pour un board Pinterest, choisissez les pins dans le dialogue ; chaque pin est ensuite ajouté séparément à la file.

---

## Fenêtre flottante

La fenêtre flottante est le point d’entrée le plus rapide pour enchaîner les téléchargements.

### Ouvrir ou masquer la fenêtre

Utilisez l’un de ces chemins :

- le bouton **Open Download Window** de la page d’accueil ;
- le bouton **Float Window** de la barre latérale ;
- le menu de l’icône système, si celle-ci est disponible.

Le bouton **✕** des vues de liens masque la fenêtre flottante sans quitter l’application. Le bouton **MAIN** ramène la fenêtre principale au premier plan.

Le bouton **Auto-download** est désactivé par défaut. Quand il est activé, copier une URL de média unique lance automatiquement son téléchargement après récupération des métadonnées, avec les réglages vidéo par défaut. Le bouton fonctionne même si **Auto-detect clipboard URLs** est désactivé. Les doublons de la même URL dans la session sont ignorés, les profils Instagram ne sont jamais lancés et les playlists restent dans la file pour une sélection manuelle.

### Vues disponibles

| Vue | Contenu et actions |
|---|---|
| Mini | Champ d’URL, détection du presse-papiers, bouton **Auto-download ON/OFF**, compteurs Available/Pending/Failed |
| Available | Sélection d’une vidéo prête à être téléchargée |
| Pending | Links en attente ou en cours de récupération d’informations |
| Failed | Erreurs, réessai et suppression |
| Options | Vidéo/audio rapide, qualité, format, langue, début/fin de clip |
| Batch | Choix des autres vidéos qui recevront les mêmes réglages |
| Downloads | Progression et actions des téléchargements actifs |

### Téléchargement groupé

Lorsque plusieurs liens sont disponibles :

1. choisissez une vidéo dans **Available** ;
2. lancez une option vidéo ou audio ;
3. dans **Apply to more videos?**, cochez les autres liens ;
4. cliquez sur **Apply & Download** pour tous les éléments sélectionnés, ou **Only This One** pour ne traiter que la vidéo principale.

Les réglages complets sont figés au moment de l’ajout à la file afin que chaque téléchargement conserve ses options.

---

## Pages de l’application

### Start Download

- Ajout d’une URL unique.
- Import groupé d’URLs depuis le collage ou un fichier `.txt`.
- Ouverture de la fenêtre flottante.
- Statistiques simples de l’historique.
- Glisser-déposer sur la fenêtre principale.

### Pending Links

- Onglets **Available**, **Processing** et **Failed**.
- Téléchargement de tous les liens disponibles.
- Réessai de tous les liens en échec.
- Vidage de l’onglet courant.
- Affichage des erreurs et actions par lien.
- Actualisation manuelle avec le bouton dédié ou `F5`.

### Download Queue

- État des téléchargements actifs, en attente, en pause, terminés et en échec.
- Progression circulaire et barre de progression.
- Vitesse, ETA et informations d’erreur.
- Pause/reprise et annulation selon l’état.
- Retrait des téléchargements terminés de la liste, réessai des échecs et annulation globale avec confirmation.
- Actions de dossier/fichier lorsque le statut le permet.

> **Pause et reprise :** la pause arrête le worker et conserve les fichiers partiels. La reprise replace l’élément dans la file ; yt-dlp peut alors reprendre le téléchargement ou le relancer selon les fichiers disponibles. Pour Pinterest, le moteur reprend les fichiers `.part` avec une requête HTTP `Range` lorsque le serveur le permet.

### History

- Historique des téléchargements terminés ou en échec.
- Informations sur le type, la qualité, le format et la date.
- Nouveau téléchargement depuis l’historique.
- Export CSV avec **Export CSV**.
- Vidage de l’historique après confirmation.

### Settings

La page de réglages est organisée en sections :

- emplacement des downloads ;
- thème ;
- qualité/format vidéo et audio ;
- sous-titres ;
- options avancées, cookies et post-traitement FFmpeg ;
- playlists ;
- options Pinterest (nommage, organisation, métadonnées, miniature, boards et réseau) ;
- mise à jour de yt-dlp et état des dépendances.

---

## Réglages et configuration

### Tableau des réglages principaux

| Réglage | Effet |
|---|---|
| Download location | Dossier de destination des fichiers |
| Video quality / format | Valeurs par défaut pour les nouvelles vidéos |
| Audio quality / format | Valeurs par défaut pour les nouvelles pistes audio |
| Concurrent downloads | Nombre maximal de workers, de 1 à 6 |
| Auto-detect clipboard URLs | Ajoute automatiquement les URLs YouTube, Facebook, Instagram ou Pinterest copiées à la file |
| Auto-download (fenêtre flottante) | Bouton **ON/OFF**, désactivé par défaut ; télécharge automatiquement les médias uniques copiés après extraction des métadonnées. Les playlists restent à sélectionner manuellement |
| Theme | Choix de la palette graphique |
| Download Subtitles | Active la récupération des sous-titres |
| Subtitle languages | Langues à demander à yt-dlp |
| Embed subtitles / Convert to SRT | Intégration souple et conversion des sous-titres |
| SponsorBlock | Active les catégories `sponsor`, `selfpromo` et `interaction` ; le traitement peut ralentir et réencoder la vidéo |
| Embed thumbnail / separate thumbnail | Intègre la miniature ou écrit un fichier image séparé lorsque FFmpeg le permet |
| Trim start / end | Coupe FFmpeg optionnelle au format `HH:MM:SS` |
| Compress / CRF | Compresse la vidéo avec un facteur de qualité de 0 à 51 |
| Watermark / Convert video to | Ajoute un filigrane texte et/ou convertit le conteneur ; l’original est conservé |
| Prefer playlist folder | Crée un sous-dossier pour les playlists |
| Start at index / Max items | Indice de début (`1` par défaut) et nombre maximal d’éléments (`0` = tous) |
| Skip already-downloaded videos (archive) | Utilise une archive yt-dlp pour éviter certains doublons |
| Embed chapters | Intègre les chapitres dans le fichier multimédia |
| Save video description | Écrit la description dans un fichier `.description` |
| Open folder after / notify | Ouvre le dossier et/ou affiche une notification après un téléchargement |
| Preferred audio language priority | Ordre de priorité des langues audio, séparées par des virgules ; `original` correspond à la piste par défaut |
| Use cookies from browser | Utilise le profil d’un navigateur pris en charge : Chrome, Firefox, Edge, Brave, Opera ou Safari |
| Cookie file | Utilise un fichier de cookies Netscape lorsqu’aucun navigateur n’est sélectionné |
| Rate limit | Limite de débit en Ko/s, `0` pour illimité |
| Proxy URL | Proxy transmis à yt-dlp, par exemple `socks5://127.0.0.1:1080` |
| Scheduled start time | Heure `HH:MM` pour différer le départ, vide pour un départ immédiat |
| Custom filename template | Modèle yt-dlp, par exemple `%(uploader)s/%(title)s.%(ext)s` |
| Pinterest naming / template | Nom de fichier par ID, titre, date ou modèle personnalisé (`{id}_{title}`) |
| Pinterest organize by | Sous-dossier par utilisateur, board ou date |
| Pinterest metadata / thumbnail | Écrit les métadonnées JSON et/ou une miniature séparée |
| Pinterest board limit | Nombre maximal de pins extraits d’un board (1 à 500) |
| Pinterest max file size / timeout | Taille maximale en Mo (`0` = illimité) et délai réseau en secondes |
| Instagram profile limit / retries | Nombre maximal de vidéos d’un profil (`0` = toutes) et tentatives réseau |
| Instagram max file size | Taille maximale d’un média Instagram en Mo (`0` = illimité) |
| Instagram metadata / thumbnail | Sauvegarde JSON, métadonnées FFmpeg et/ou miniature séparée pour Instagram |
| Start automatically with Windows | Démarrage automatique sous Windows, minimisé dans la zone de notification |

**Pensez à cliquer sur « Save Settings » pour enregistrer les modifications.** Les valeurs sont ensuite enregistrées dans `settings.json` dans le répertoire de données de l’application. Les téléchargements déjà ajoutés à la file conservent la configuration qui leur a été associée.

Le départ planifié s’applique lorsque l’application est en cours d’exécution : si l’heure prévue est encore à venir, la répartition des téléchargements est différée. Ce réglage ne fait pas démarrer l’application à cette heure.

### Dossier de téléchargement par défaut

Sans modification dans les réglages, l’application choisit :

| Système | Dossier par défaut |
|---|---|
| Windows | `Desktop\YouTube Downloads` si le dossier `Desktop` existe, sinon `YouTube Downloads` dans le profil utilisateur |
| macOS / Linux | `~/Desktop/YouTube Downloads` si `~/Desktop` existe, sinon `~/YouTube Downloads` |

Le dossier est créé automatiquement. Vous pouvez le changer avec **Browse…** dans **Settings → Download location**, puis cliquer sur **Save Settings**.

---

## Raccourcis clavier

Les raccourcis de navigation et d’action ci-dessous s’appliquent à la **fenêtre principale** :

| Raccourci | Action |
|---|---|
| `Ctrl+1` | Start Download |
| `Ctrl+2` | Pending Links |
| `Ctrl+3` | Download Queue |
| `Ctrl+4` | History |
| `Ctrl+5` | Settings |
| `Ctrl+L` | Focus sur le champ d’URL de la page d’accueil |
| `Entrée` | Ajouter l’URL depuis le champ d’URL |
| `F5` | Actualiser **Pending Links**, **Download Queue** ou **History** |
| `Ctrl+D` | Télécharger tous les liens disponibles |
| `Ctrl+R` | Réessayer les liens/téléchargements en échec |
| `Ctrl+Shift+C` | Annuler tous les téléchargements avec confirmation |
| `?` | Afficher l’overlay des raccourcis depuis la fenêtre principale |
| `Échap` | Fermer l’overlay des raccourcis |

Le glisser-déposer d’URLs est également disponible sur les fenêtres principale et flottante.

---

## Contrôle de santé

Le bouton **Health Check** de la barre latérale ouvre un diagnostic Qt.

Le contrôle vérifie :

1. la connexion à YouTube ;
2. la présence de la bibliothèque yt-dlp ;
3. la présence de FFmpeg ;
4. la capacité d’écriture du dossier de téléchargement.

Selon le résultat, le dialogue propose :

- **Retry Checks** pour relancer les vérifications ;
- **Install yt-dlp** pour tenter l’installation via pip ;
- **Install FFmpeg** sous Windows via winget ;
- **Launch Anyway** ou **Ignore & Launch** pour continuer malgré un avertissement ;
- **Exit** pour fermer le diagnostic.

Le mode `python main.py --health-check` peut lancer automatiquement l’application lorsque toutes les vérifications sont validées. Le bouton de la barre latérale, lui, reste manuel.

---

## Données et persistance

L’application utilise le répertoire de données système de Qt (`QStandardPaths.AppDataLocation`). Si ce répertoire ne peut pas être déterminé, elle utilise `~/.yt_pro`.

Les fichiers suivants peuvent s’y trouver :

| Fichier | Contenu |
|---|---|
| `settings.json` | Réglages utilisateur |
| `queue.json` | File de téléchargements à reprendre |
| `history.json` | Historique des téléchargements |
| `app.log` | Journal d’exécution et erreurs |
| `instance.lock` | Verrou anti-instances multiples |

La file persiste les éléments actifs, en attente et en pause. Les éléments annulés manuellement ne sont pas réinjectés au prochain démarrage. L’historique est limité à 1 000 entrées pour éviter une croissance indefinie du fichier.

> Sauvegardez votre dossier de downloads et, si nécessaire, ces fichiers de données avant de nettoyer le profil de l’application.

---

## Dépannage

### `ImportError: libGL.so.1` ou autre bibliothèque Qt manquante

Sous Linux, installez les bibliothèques OpenGL/Qt système du paquet Qt de votre distribution. Sur Debian/Ubuntu, une base courante est :

```bash
sudo apt update
sudo apt install libgl1 libegl1 libxkbcommon0 libdbus-1-3
```

Redémarrez ensuite l’application. Les noms de paquets peuvent varier selon la distribution.

### FFmpeg ou ffprobe introuvable

- Installez FFmpeg avec votre gestionnaire de paquets.
- Vérifiez `ffmpeg -version` et `ffprobe -version` dans un terminal.
- Ajoutez leur dossier au `PATH` si nécessaire.
- Redémarrez l’application.

Sans FFmpeg, le fusionnement, certaines conversions audio et l’intégration de miniatures peuvent échouer.

### yt-dlp absent ou obsolète

Dans **Settings**, utilisez **Update yt-dlp**, ou exécutez :

```bash
python -m pip install -U "yt-dlp[default]"
```

Redémarrez l’application après la mise à jour.

### Deno absent

Installez Deno depuis [deno.land](https://deno.land/) si vous rencontrez des échecs de téléchargement YouTube. L’avertissement de l’application indique la commande adaptée à votre système.

### URL refusée

- Vérifiez qu’il s’agit d’une URL YouTube, Facebook, Instagram ou Pinterest valide.
- Pour un profil Instagram, utilisez **Instagram profile…** plutôt que la file de média.
- Copiez de préférence l’URL canonique de la vidéo, du Reel ou de la playlist.
- Pour une playlist, utilisez une URL contenant son identifiant `list=...`.
- Vérifiez qu’il n’y a pas de texte supplémentaire autour de l’URL.

### Téléchargement impossible pour une vidéo privée, restreinte ou région-bloquée

L’application ne peut pas contourner les restrictions d’accès. Vérifiez que la vidéo est accessible dans votre navigateur. Si vous avez l’autorisation d’utiliser un profil navigateur pour vos propres contenus, vous pouvez configurer les cookies dans **Settings**, en comprenant les implications de confidentialité.

### Espace disque insuffisant

Le gestionnaire vérifie qu’il reste au moins environ **500 Mo** libres. Libérez de l’espace ou choisissez un autre dossier de destination.

### La file semble bloquée

1. Ouvrez **Health Check**.
2. Vérifiez Internet, yt-dlp, FFmpeg et le dossier.
3. Utilisez **Retry** sur les liens en échec.
4. Consultez `app.log` dans le répertoire de données de l’application.

### L’icône système n’apparaît pas

Tous les environnements de bureau ne fournissent pas de zone de notification. L’application reste utilisable sans icône ; le menu contextuel et les notifications système en sont alors limités.

### La fenêtre principale semble avoir disparu

Sa fermeture la masque sans quitter l’application. Cliquez sur **MAIN** dans la fenêtre flottante pour la ramener au premier plan, ou utilisez **Show** dans le menu de l’icône système si celle-ci est disponible. Pour quitter complètement l’application, utilisez **Exit** dans la barre latérale ou dans le menu de l’icône.

---

## Architecture du projet

```text
Youtube_downloader_pro/
├── main.py                     # Routage GUI/CLI, initialisation Qt et verrou d’instance
├── yt_downloader_pro.pyw       # Lanceur Windows sans console
├── requirements.txt            # Dépendances Python
├── src/
│   ├── float_window.py         # Fenêtre principale et fenêtre flottante
│   ├── quick_window_pages.py   # Vues de la fenêtre rapide
│   ├── startup_check.py        # Dialogue de contrôle de santé
│   ├── download_manager.py     # Workers YouTube/Facebook/Instagram/Pinterest, file et persistance
│   ├── instagram.py            # Options Instagram, miniature et profil instaloader optionnel
│   ├── link_queue.py           # Récupération des informations et file des liens
│   ├── media_processing.py     # Coupe, compression, filigrane et conversion FFmpeg
│   ├── cli.py                  # CLI infos, téléchargements, historique et CSV
│   ├── pinterest.py            # Résolution Pinterest, boards et téléchargements directs
│   ├── settings_history.py     # Réglages, configuration et historique
│   ├── themes.py               # Palettes et feuille de style Qt
│   ├── ui_helpers.py           # Widgets et composants partagés
│   ├── utils.py                # URLs, formats, temps et utilitaires
│   ├── app_utils.py            # Chemins, dépendances et journalisation
│   ├── pages/                  # Pages de la fenêtre principale
│   └── dialogs/                # Playlists et overlay des raccourcis
└── License                     # Licence MIT
```

Le gestionnaire de liens et le gestionnaire de téléchargements communiquent avec l’interface via des signaux Qt et des files de résultats. Les workers s’exécutent hors du thread graphique afin de garder l’interface réactive.

---

## Développement et contribution

### Vérifications de base

Après une modification Python :

```bash
python -m compileall -q main.py src
```

Pour vérifier les erreurs d’espaces dans un diff Git :

```bash
git diff --check
```

### Checklist de test manuel

- [ ] Lancer l’application avec un environnement virtuel.
- [ ] Ajouter une URL YouTube simple et une playlist.
- [ ] Ajouter une URL Facebook (`watch`, `reel` ou `fb.watch`) en vidéo et en audio.
- [ ] Ajouter un pin Pinterest, une image et un board Pinterest.
- [ ] Vérifier Available, Processing et Failed.
- [ ] Tester une option vidéo et une option audio.
- [ ] Tester le téléchargement groupé depuis la fenêtre flottante.
- [ ] Tester pause, reprise et annulation.
- [ ] Redémarrer l’application avec une file en cours.
- [ ] Tester les raccourcis et le glisser-déposer.
- [ ] Tester au moins un thème autre que le thème par défaut.
- [ ] Tester un réglage FFmpeg optionnel et l’export CSV de l’historique.
- [ ] Lancer `python main.py --help` et `python main.py --history`.
- [ ] Lancer `python main.py --health-check`.

### Contribution

1. Forkez le dépôt.
2. Créez une branche pour votre changement.
3. Conservez l’architecture modulaire PySide6.
4. Ajoutez ou adaptez les tests lorsque c’est possible.
5. Documentez les changements d’utilisation dans ce README.
6. Ouvrez une pull request avec une description claire des tests effectués.

---

## FAQ

### Où sont enregistrés mes fichiers ?

Dans le dossier choisi dans **Settings → Download location**. Par défaut, l’application propose un dossier de downloads adapté à votre système.

### FFmpeg est-il obligatoire ?

Il est fortement recommandé et nécessaire pour certaines opérations comme le fusionnement, la conversion audio et l’intégration de miniatures. Les vérifications de l’application vous avertissent s’il est absent.

### Deno est-il obligatoire ?

Non pour toutes les opérations, mais il est recommandé pour améliorer la compatibilité avec certains téléchargements YouTube.

### La file survit-elle à un redémarrage ?

Oui, les éléments actifs, en attente et en pause sont persistés dans `queue.json`. Les éléments annulés manuellement sont exclus.

### Puis-je fermer la fenêtre principale sans quitter ?

Oui. Sa fermeture la masque et laisse la fenêtre flottante active. Utilisez **MAIN** dans cette fenêtre pour retrouver la fenêtre principale, puis **Exit** dans la barre latérale ou le menu de l’icône système pour quitter complètement l’application.

### Comment réinitialiser les réglages ?

Fermez l’application puis supprimez ou renommez `settings.json` dans le répertoire de données indiqué plus haut. Cette action réinitialise les préférences, pas les fichiers vidéo déjà téléchargés.

### Puis-je utiliser un proxy ?

Oui. Renseignez l’URL du proxy dans **Settings → Advanced**. Vérifiez que le proxy est compatible avec les protocoles pris en charge par yt-dlp.

---

## Sécurité, confidentialité et licence

- Les cookies navigateur peuvent contenir des informations sensibles. Ne les configurez que si vous en comprenez l’utilisation et si vous y avez autorisé.
- Un proxy peut modifier le routage et la visibilité de votre trafic ; choisissez un service de confiance.
- Utilisez l’application uniquement pour des contenus que vous avez le droit de télécharger ou pour lesquels vous disposez d’une autorisation.
- Les dépendances et services externes ont leurs propres licences et conditions d’utilisation.

Le projet est distribué sous licence **MIT**. Consultez le fichier [`License`](License) pour le texte complet.

### Remerciements

Le projet s’appuie notamment sur :

- [PySide6](https://www.pyside.org/) pour l’interface Qt ;
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) pour l’extraction et le téléchargement ;
- [FFmpeg](https://ffmpeg.org/) pour le traitement multimédia ;
- [Deno](https://deno.land/) pour la compatibilité de certains downloads.

---

Dépôt : [gaeldrake/Youtube_downloader_pro](https://github.com/gaeldrake/Youtube_downloader_pro)
