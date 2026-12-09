# Mon Assistant (prototype)

Assistant local qui guide pas à pas les personnes peu à l'aise avec l'ordinateur.
Tout tourne sur le PC : aucun abonnement, aucune donnée envoyée sur Internet.

## Installateur Windows (clé USB)
Construire le dossier à copier sur la clé :

    powershell -ExecutionPolicy Bypass -File installateur\construire.ps1
    powershell -ExecutionPolicy Bypass -File installateur\construire.ps1 -AvecIA   (installation sans Internet)

Résultat : `build\MonAssistant-Installation\` (environ 0,3 Go ; 3 à 4 Go avec `-AvecIA`, qui
copie l'IA et la reconnaissance vocale de ce PC dans `hors-ligne\`). Copier tout le dossier
sur la clé, puis sur le PC du client double-cliquer sur **Installer Mon Assistant.exe** :

- pas de droits administrateur : installation dans `%LOCALAPPDATA%\Programs\Mon Assistant` ;
- installe si besoin le composant d'affichage WebView2, puis Ollama et l'IA du niveau
  conseillé pour ce PC (téléchargés, ou pris dans `hors-ligne\`) ;
- raccourcis : Bureau, menu Démarrer (Mon Assistant, Configurer, Désinstaller) et
  démarrage automatique avec Windows (cases à décocher si besoin) ;
- ouvre la configuration (numéro de client, niveau, voix), puis lance l'assistant ;
- mise à jour : relancer l'installateur ; la configuration du client est conservée.

Désinstaller : menu Démarrer > Mon Assistant > Désinstaller, ou Paramètres Windows >
Applications. Ollama et l'IA ne sont supprimés que si on le demande.

Windows peut afficher « Windows a protégé votre ordinateur » (programme non signé) :
cliquer sur « Informations complémentaires » puis « Exécuter quand même ».

## Mises à jour automatiques

Les PC installés se mettent à jour tout seuls depuis les *Releases* GitHub
(`kissi1901-byte/Assistant-IA`) :

1. Au démarrage (après 2 minutes) puis une fois par jour, l'assistant regarde s'il existe
   une version plus récente que la sienne.
2. Il la télécharge en arrière-plan (environ 115 Mo) dans `%LOCALAPPDATA%\MonAssistant\maj`.
3. Il l'installe quand personne n'utilise le PC (20 minutes sans souris ni clavier), ou au
   prochain lancement de l'assistant. L'installation dure moins d'une minute : le programme
   est remplacé, les réglages du client sont gardés (numéro, voix, langue, niveau), les
   raccourcis sont rafraîchis et l'assistant redémarre. Ollama et l'IA ne sont pas retouchés.
4. Journal : `%LOCALAPPDATA%\MonAssistant\maj.log`. Si une installation échoue deux fois,
   l'assistant attend la version suivante.

**Publier une nouvelle version**

1. Augmentez le numéro dans `app/version.py` (ex. `VERSION = "0.1.2"`).
2. Lancez `installateur\construire.ps1`. Il produit `build\MonAssistant-Installation.zip`.
3. Sur GitHub : *Releases* › *Draft a new release*, étiquette **v0.1.2** (le même numéro),
   joignez le ZIP, publiez. Les versions « pre-release » comptent aussi ; pour les ignorer,
   mettez `"versions_de_test": false` dans `config.json`.

Désactiver sur un PC : `"mise_a_jour": {"actif": false}` dans `config.json`.
Le numéro de version installé s'affiche en survolant l'état (« Prêt ») en haut de l'assistant.

## Installer chez un client (version de développement)
1. Double-cliquer sur **Configurer.bat**, puis saisir le numéro de client (et, si besoin,
   le nom et la langue). Dans « Voix de l'assistant », choisir la voix française, la voix
   néerlandaise et la vitesse de lecture (lente, normale, rapide). Le bouton « ▶ Écouter »
   fait entendre la voix avant de valider. Ce numéro est ensuite affiché en permanence en bas de l'assistant,
   et en grand à côté du numéro du helpdesk quand la personne clique sur « Appeler mon
   informaticien ». Il est seulement affiché, pas lu à voix haute.
2. Pour déployer sur plusieurs PC sans fenêtre :
   `Configurer.bat --numero 12345 --nom "Dupont SPRL" --langue nl`
   (`--langue` : `auto`, `fr` ou `nl`).
   Voix : `--voix-fr Julie --voix-nl Bart --vitesse lente` (une partie du nom suffit ;
   `Automatique` = première voix installée). `Configurer.bat --lister-voix` affiche les voix
   disponibles sur le PC. Chaque option peut être donnée seule, le reste ne change pas.

Si l'assistant tourne déjà, Configurer.bat le relance pour qu'il prenne le nouveau numéro.

## Lancer
Double-cliquer sur **Lancer Mon Assistant.bat**.

Au tout premier lancement, la reconnaissance vocale se télécharge une seule fois (environ 480 Mo).

## Ce que fait le prototype
- **Guidage pas à pas** : la personne pose sa question (à la voix ou par écrit). L'assistant
  donne une étape à la fois et pointe une flèche rouge sur le bon bouton. Il lit l'écran
  grâce à l'accessibilité de Windows, pas par capture d'écran.
- **« C'est quoi ce message ? »** : explique la fenêtre ou l'e-mail affiché et repère les
  arnaques (faux support, faux virus, carte cadeau, faux organisme...). Des règles fixes
  s'ajoutent à l'IA, et c'est toujours l'avis le plus prudent qui l'emporte.
- **« 🛡️ Ce mail est-il fiable ? »** : la personne ouvre le mail puis clique sur la tuile.
  Marche dans Outlook (Office et nouveau), Thunderbird, Courrier, et dans les webmails
  ouverts dans Chrome, Edge ou Firefox (Gmail, Outlook.com, Outlook sur le web, Yahoo,
  Proximus, Telenet, Roundcube...). L'assistant vérifie :
  - l'**expéditeur réel** : « bpost » envoyé depuis `bpost-colis.xyz` ou une adresse Gmail ;
  - la **vraie destination des liens** (pas le texte affiché), y compris derrière les
    « Safe Links » de Microsoft et les redirections Google ; liens raccourcis (bit.ly),
    adresses IP, sites qui imitent une marque (`micros0ft-login.top`, `paypa1-...`) ;
  - les **pièces jointes dangereuses** (`.exe`, `.html`, `.js`, `facture.pdf.exe`...) ou à
    vérifier (`.zip`, `.iso`, documents à macros) ;
  - puis les règles anti-arnaque et l'IA. Fonctionne aussi sans IA (niveau Simple).
  Les marques connues (banques belges, bpost, itsme, SPF Finances, Proximus, Microsoft...)
  sont dans `BRANDS` de `app/mailcheck.py` : ajoutez-y celles de vos clients.
- **Fiches** (`fiches/fr/*.md`, `fiches/nl/*.md`) : vos procédures, suivies à la lettre.
  Voir `fiches/LISEZMOI.txt`.
- **Appeler mon informaticien** : affiche en grand le numéro du helpdesk, ouvre le site
  help007.be dans la langue de la personne, puis guide avec la flèche : bandeau de cookies
  (s'il apparaît), lien TeamViewer pour Windows, ouverture du fichier téléchargé, puis appel
  au helpdesk avec le numéro « Votre ID ».

- **Expliquer ce que je vois à l'écran** : lit la dernière fenêtre sur laquelle la personne a
  cliqué et l'explique avec des mots simples, avec une liste des mots difficiles. La personne
  peut demander un mot ou une phrase précise (à l'écrit ou à la voix), puis poser d'autres
  questions sur la même fenêtre (« Autre question ») ou faire relire l'écran. L'agent ne
  conseille jamais de supprimer ou modifier quoi que ce soit, prévient si la fenêtre ressemble
  à une arnaque, et dit quand le mot demandé n'est pas à l'écran au lieu d'inventer.
- **Retrouver un fichier** : la personne décrit ce qu'elle cherche (« ma facture EDF de mars »,
  « le tableau Excel du budget », « le dossier impôts »), à l'écrit ou à la voix. L'IA en tire
  des mots-clés, un type et une période, puis l'assistant interroge l'index de recherche de
  Windows, qui lit aussi le contenu des documents (une facture scannée nommée « scan0042.pdf »
  est trouvée). S'il ne trouve rien, il élargit (un seul mot, sans la date...). Pour chaque
  résultat : **Ouvrir**, **Où est-il ?** (ouvre le dossier, fichier sélectionné) et, dans « ⋯ » :
  **Envoyer par e-mail**, **Imprimer**, **Renommer**, **Supprimer**.
  La recherche couvre **tous les disques et clés USB, racines comprises**. Seuls les dossiers des
  autres utilisateurs du PC sont exclus. Deux sources :
  - l'index de Windows pour le dossier personnel (il lit aussi le contenu des documents) ;
  - l'**index des noms de fichiers** de l'assistant (`app/fileindex.py`, principe du logiciel
    « Everything ») : au démarrage, l'assistant liste en arrière-plan tous les fichiers de tous
    les disques, puis recommence toutes les 6 heures et dès qu'une clé USB est branchée. Base
    stockée dans `%LOCALAPPDATA%\MonAssistant\fichiers.db` (sur le PC, jamais envoyée).
    Ordre de grandeur sur un PC avec 3 disques et 2,4 millions de fichiers : 4 à 5 minutes de
    construction, 375 Mo, recherche en moins d'une seconde. Pendant la toute première
    construction, l'assistant fait un parcours rapide et prévient que des fichiers peuvent manquer.
  Les documents et photos passent en premier ; les fichiers de programmes, de jeux et de
  programmation sont montrés après.
  **Envoyer par e-mail** : avec Outlook de la suite Office ou Thunderbird, un nouveau message
  s'ouvre avec le fichier déjà joint ; avec le nouvel Outlook (qui ne le permet pas), le fichier
  est copié et la flèche guide la personne pour le coller dans le message (Ctrl+V). Fichiers de
  plus de 20 Mo refusés (trop lourds pour un e-mail).
  Garde-fous : il n'agit que sur un fichier qu'il vient d'afficher et après un clic de la
  personne ; jamais dans les dossiers des autres utilisateurs ; Windows, les programmes,
  ProgramData, AppData, les racines de disque et les grands dossiers (Documents, Bureau,
  Images...) peuvent être ouverts mais jamais renommés ni supprimés ; « Supprimer » demande toujours confirmation, met à la Corbeille (jamais de
  suppression définitive) et propose « Annuler » qui remet le fichier en place. Sur une clé USB
  (pas de corbeille), l'assistant ne supprime jamais.
- **Chercher sur Internet** : la personne écrit ou dicte sa recherche, qui s'ouvre dans son
  navigateur par défaut (Chrome, Edge ou Firefox), avec un rappel sur les résultats sponsorisés.
  Le moteur de recherche se règle dans `config.json` (`recherche`, Google par défaut).
- **Écrire un e-mail** : ouvre la messagerie par défaut (nouvel Outlook, Outlook de la suite
  Office ou Thunderbird) et guide pas à pas : destinataire, objet, message, envoyer.
  L'assistant lance directement la messagerie au lieu de passer par un lien « mailto: », pour
  éviter la fenêtre « Sélectionner une application » de Windows.
- Les fiches peuvent viser un logiciel précis avec une ligne `logiciel:` (voir
  `fiches/LISEZMOI.txt`). L'IA reçoit aussi le navigateur et la messagerie du client.

L'assistant ne clique jamais à la place de la personne : il montre, elle agit.

## Langues
- Langues disponibles : **français, néerlandais, portugais, russe, arabe** (l'arabe s'affiche
  de droite à gauche).
- Par défaut (`"langue": "auto"`), l'assistant prend **la langue de Windows** du PC. Une langue
  non traduite (anglais, espagnol...) retombe sur le français.
- Le menu de langue en haut de l'assistant permet de changer à tout moment.
- Tout suit la langue : interface, réponses de l'IA, reconnaissance vocale, flèche, e-mail
  guidé, anti-arnaque (règles en 5 langues, dont les arnaques belges : MyMinfin, SPF
  Finances/FOD Financiën, bpost, itsme...).
- **Ajouter une langue** : copier `app/langues/pt.json`, le traduire et le renommer avec le code
  de la langue (`en.json`, `es.json`...). Rien d'autre à modifier.
- **Fiches** : seules le français et le néerlandais en ont (`fiches/fr`, `fiches/nl`). Pour les
  autres langues, l'IA rédige les étapes elle-même ; on peut créer `fiches/pt`, `fiches/ru`...
- **Voix** : Windows installe la voix de sa langue. Pour une autre langue : Paramètres > Heure
  et langue > Voix > Ajouter des voix. Sans voix installée, l'assistant affiche le texte sans
  le lire.
- Le site du helpdesk n'existe qu'en français et en néerlandais : pour les autres langues,
  l'assistant ouvre la page française et guide dans la langue de la personne.

## Réglages (`config.json`)
- `technicien.telephone` : le numéro du helpdesk affiché et dicté.
- `technicien.site` : la page de prise en main à distance, une adresse par langue.
- `technicien.lien_windows` : le texte exact du lien de téléchargement Windows sur cette page
  (la flèche le cherche). À mettre à jour si le site change.
- `technicien.sites_de_confiance` : domaines où « TeamViewer » n'est pas un signe d'arnaque.
- `ia.modele` : le modèle Ollama (par défaut `qwen3.5:4b`, environ 3,3 Go).
- `ia.garder_en_memoire` : durée pendant laquelle le modèle reste chargé après une question
  (`15m` par défaut). Il libère ensuite la mémoire du PC.
- `voix.reconnaissance_modele` : `small` (précis) ou `base` (plus rapide sur un petit PC).

## Puissance du PC : trois niveaux
L'assistant choisit tout seul son niveau selon la mémoire du PC (`"niveau": "auto"`) :

| Mémoire | Niveau | IA | Reconnaissance vocale |
|---|---|---|---|
| 14 Go et plus (ex. Lenovo G8) | Complet | `qwen3.5:4b` (3,1 Go) | `small` |
| 7 à 14 Go | Léger | `qwen3.5:2b` (2,5 Go), environ 2 fois plus rapide | `base` |
| moins de 7 Go | Sans IA (« mode simple ») | aucune | `tiny` |

- **Mode simple** : fiches pas à pas avec la flèche, anti-arnaque par règles, Internet,
  e-mail, helpdesk et recherche de fichiers (par mots-clés) fonctionnent ; « Expliquer
  l'écran » est masqué, et une question sans fiche propose la liste des fiches. Mémoire
  utilisée : environ 600 Mo. Plus vous rédigez de fiches, plus ce mode est utile.
- **IA sur un serveur du bureau** (adresse `ia.url` autre que localhost) : niveau complet sur
  tous les postes, même les vieux PC.
- **Installation** : Configurer.bat affiche la mémoire, le niveau conseillé et si l'IA de ce
  niveau est installée ; sinon le bouton « Télécharger l'IA » lance `ollama pull` dans une
  fenêtre visible. En ligne de commande : `Configurer.bat --niveau leger` et
  `Configurer.bat --diagnostic`.
- **Filet de sécurité** : si l'IA prévue n'est pas installée au démarrage, l'assistant prend
  l'autre modèle s'il est là, sinon passe en mode simple (jamais d'erreur pour la personne).
- Sur un G8, attendez-vous à des réponses de l'IA en 10 à 25 secondes ; la première
  construction de l'index des fichiers est plus longue sur un disque dur mécanique.

## Fichiers
- `app/main.py` : fenêtre et liaison avec l'interface
- `app/guide.py` : guidage pas à pas
- `app/screen.py` : lecture de l'écran (UI Automation)
- `app/overlay.py` : flèche à l'écran
- `app/scam.py` : anti-arnaque
- `app/voice.py` : voix (Windows) et reconnaissance vocale (faster-whisper)
- `app/llm.py` : liaison avec l'IA locale (Ollama)
- `app/files.py` : recherche et actions sur les fichiers
- `logs/assistant.log` : journal, en cas de problème. Il ne contient pas ce que la personne
  lit ou cherche (données personnelles), seulement les étapes techniques et les actions faites
  sur les fichiers (ouvert, renommé, mis à la corbeille), utiles pour le dépannage.
