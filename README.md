# Mon Assistant — assistant IA local pour Windows

Un assistant qui guide pas à pas les personnes peu à l'aise avec l'ordinateur :
une flèche rouge montre où cliquer, l'assistant parle et écoute.
**Tout fonctionne en local, gratuitement** (IA Ollama + reconnaissance vocale sur le PC, rien n'est envoyé sur Internet).

Langues : français, néerlandais (+ portugais, russe, arabe). Windows 10/11.

## Ce qu'il sait faire
- 🎤 Répondre à « comment je fais pour… ? » et guider étape par étape avec une flèche à l'écran
- 🛡️ « Ce mail est-il fiable ? » : vérifie l'expéditeur réel, la vraie destination des liens et les pièces jointes — dans Outlook, Thunderbird **et les webmails** (Gmail, Outlook.com…)
- ❓ « C'est quoi ce message ? » : repère les arnaques (faux support, faux colis, etc.)
- 📖 Expliquer ce qui est affiché à l'écran, mot par mot si besoin
- 🔎 Chercher sur Internet (navigateur par défaut : Chrome, Edge ou Firefox)
- ✉️ Écrire un e-mail (Outlook, nouvel Outlook ou Thunderbird), envoyer un fichier en pièce jointe
- 📁 Retrouver un fichier sur tous les disques, l'ouvrir, l'imprimer, le renommer, le mettre à la corbeille
- 📞 Appeler le helpdesk : numéro affiché, numéro de client, ouverture guidée de la prise en main à distance

## Tester
1. Téléchargez **MonAssistant-Installation.zip** dans [Releases](https://github.com/kissi1901-byte/Assistant-IA/releases/latest) et décompressez-le.
2. Lancez **Installer Mon Assistant.exe** (pas besoin d'être administrateur).
   Windows peut afficher « Windows a protégé votre ordinateur » (programme non signé) :
   cliquez sur **Informations complémentaires**, puis **Exécuter quand même**.
3. L'installateur choisit le niveau selon la mémoire du PC et télécharge l'IA (Internet nécessaire, 2,5 à 3,5 Go) :

| Mémoire du PC | Niveau | IA |
|---|---|---|
| 14 Go ou plus | Complet | qwen3.5:4b |
| 7 à 14 Go | Léger | qwen3.5:2b |
| moins de 7 Go | Simple | sans IA (fiches guidées uniquement) |

Ensuite, l'assistant **se met à jour tout seul** à chaque nouvelle version publiée ici (quand le PC n'est pas utilisé ; réglages conservés).

Désinstallation : menu Démarrer › **Désinstaller Mon Assistant**, ou Paramètres › Applications.

Un souci ? Ouvrez une *issue* en joignant si possible `%LOCALAPPDATA%\Programs\Mon Assistant\logs\assistant.log`.

## Pour les développeurs
```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\pythonw -m app.main                 # lancer l'assistant
powershell -ExecutionPolicy Bypass -File installateur\construire.ps1   # construire l'installateur
```
Documentation complète : [LISEZMOI.md](LISEZMOI.md). Les procédures guidées sont dans `fiches/` (une fiche Markdown par tâche).
