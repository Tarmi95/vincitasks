# Rapport de TP – CI/CD M1

Nom(s) : Tarmeekan Thurairajasingam — binôme : Suliman et Ulrich
Dépôt : https://github.com/Tarmi95/vincitasks

## Jour 1 – Contrôle des changements et premier pipeline

### Règles de protection choisies et justification

Ruleset appliqué à la branche par défaut (`main`), statut **Active**.

| Règle | Réglage | Risque couvert |
|---|---|---|
| Restrict deletions | Activé | Empêche la suppression accidentelle ou malveillante de `main`, et donc la perte de tout l'historique de référence. |
| Block force pushes | Activé | Interdit de réécrire l'historique partagé (`git push --force`), ce qui ferait disparaître des commits déjà validés. |
| Require a pull request before merging | 1 approbation | Plus aucun code n'arrive sur `main` sans passer par une PR relue par une deuxième personne : c'est ce qui manquait lors des deux incidents de production. |
| Dismiss stale pull request approvals | Activé | Une approbation ne vaut que pour le code relu : si un commit est poussé après l'approbation, il faut une nouvelle relecture. |
| Require review from Code Owners | Activé | Les fichiers sensibles (dont `.github/workflows/`) doivent être validés par leurs responsables désignés dans `CODEOWNERS`. |
| Require conversation resolution | Activé | Une remarque du relecteur ne peut pas être ignorée : toutes les discussions doivent être résolues avant la fusion. |
| Bypass list | Vide | Personne, même l'administrateur du dépôt, ne peut contourner ces règles. |

**Constat pendant la PR « priorité »** : deux personnes ont approuvé la PR, mais la fusion restait bloquée car elles avaient des droits en lecture seule (*Approved with read-only permissions*). GitHub ne compte que les approbations de personnes ayant l'accès en écriture ; il a fallu ajouter le binôme comme collaborateur. Cela évite qu'un inconnu puisse valider du code sur un dépôt public.

### Preuve du refus de push direct (capture)

Un commit poussé directement sur `main` est refusé par GitHub (`GH013: Repository rule violations`) :

![Refus du push direct sur main](captures/j1-etape4-refus-push-direct-main.png)

### Pull Request « priorité »

Lien de la PR : https://github.com/Tarmi95/vincitasks/pull/2

- Commits : `feat: ajout du champ priorite` et `test: ajout des tests sur la priorite`
- Tests ajoutés : priorité par défaut (`normale`), priorité `haute` acceptée, priorité invalide refusée (400)

### Durée du pipeline avant / après cache

- Durée totale du job (premier pipeline, étape 8) : **7 s**
- Durée de `pip install` sans cache : **2 s**
- Durée de `pip install` avec cache, 1er passage : **3 s** (job `Tests (Python 3.12)` : 10 s)
- Durée de `pip install` avec cache, 2e passage (*Re-run all jobs*) : **3 s** (job : 10 s)

| Exécution | `setup-python` | `pip install` | Job complet |
|---|---|---|---|
| Sans cache (TP 1B) | 0 s | 2 s | 7 s |
| Avec cache, 1er passage | 1 s | 3 s | 10 s |
| Avec cache, 2e passage | 2 s | 3 s | 10 s |

**Analyse** : le cache n'apporte pas de gain mesurable sur ce projet, et c'est explicable.
- **Le 1er passage ne peut pas être plus rapide** : le cache est vide, il est rempli à la fin du job (étape *Post Run actions/setup-python*). Seul le 2e passage peut en profiter.
- **Le cache pip ne garde que les paquets téléchargés** (dossier `~/.cache/pip`), pas les paquets installés. Au 2e passage, pip évite le téléchargement depuis PyPI mais doit toujours installer chaque paquet.
- **Les dépendances sont peu nombreuses et légères** (Flask, PyYAML, pytest, ruff…) et les runners GitHub téléchargent très vite : il n'y a presque rien à gagner. La restauration du cache a même son propre coût (`setup-python` passe de 0-1 s à 2 s).
- Les écarts de 1 s sont dans la marge de variation normale d'un runner partagé : il faudrait plusieurs exécutions pour une mesure fiable.

Le cache devient vraiment utile sur un projet aux dépendances lourdes (par exemple numpy, pandas, torch) où le téléchargement prend des dizaines de secondes ou des minutes, multiplié par chaque job de la matrice et chaque push. Il reste donc une bonne pratique à mettre en place dès le départ, même si le gain est nul ici.

### Analyse de l'échec volontaire (étape 9)

`test_health` a été modifié pour attendre `"status" == "ko"`, puis poussé sur la branche `ci/premier-pipeline`. La PR a affiché une croix rouge et le job `test` a échoué en 8 s.

La ligne des logs qui donne la cause :

```
FAILED tests/test_tasks.py::test_health - AssertionError: assert 'ok' == 'ko'
```

Elle indique le fichier, le test et la cause : l'API renvoie `ok` alors que le test attend `ko`. L'étape se termine par `exit code 1`, ce qui fait échouer le job. La modification a ensuite été annulée avec `git revert HEAD` (nouveau commit d'annulation, sans réécrire l'historique) et le pipeline est repassé au vert.

![Échec du test dans les logs GitHub Actions](captures/j1-etape9-echec-test-health-logs.png)

**Combien de temps entre le push et la détection de l'échec ?** Environ 20 secondes : 8 s d'exécution du job, plus le temps de démarrage du runner.

**Pourquoi cette durée est-elle importante pour l'équipe ?**
- **Plus le retour est rapide, moins l'erreur coûte cher.** Le développeur a encore le contexte en tête et corrige en quelques minutes, au lieu de devoir se replonger dans le code des heures plus tard.
- **L'erreur est arrêtée avant `main` et avant la production.** Les deux incidents du mois dernier venaient justement de code jamais testé.
- **Un pipeline lent est contourné.** S'il durait 30 minutes, les développeurs enchaîneraient sur autre chose, accumuleraient les changements ou chercheraient à passer outre les contrôles. Garder la CI rapide (cache, jobs en parallèle) fait partie de sa fiabilité.

### Pipeline industrialisé (TP 1C)

Le workflow `.github/workflows/ci.yml` contient :
- **un job `Lint (ruff)`** qui vérifie le style du code ;
- **un job `Tests`** qui dépend du lint (`needs: lint`) : inutile de lancer les tests si le code ne respecte déjà pas les règles de base ;
- **une matrice Python 3.11 et 3.12** : les deux versions sont testées en parallèle, pour détecter une incompatibilité avant la mise en production ;
- **l'archivage du rapport JUnit** (`actions/upload-artifact@v4`) avec `if: always()`, pour garder le rapport surtout quand les tests échouent ;
- **des permissions minimales** (`contents: read`) : le pipeline peut lire le code mais pas le modifier, ce qui limite les dégâts en cas de dépendance ou d'action compromise ;
- **le cache pip** (voir les mesures plus haut) ;
- **un bloc `concurrency`** avec `cancel-in-progress: true` : quand un nouveau commit est poussé sur une branche, l'exécution précédente est annulée, ce qui évite de gaspiller des minutes de runner sur du code déjà obsolète ;
- **le badge CI** en haut du README, qui affiche l'état du pipeline sur `main`.

### Checks obligatoires et preuve du blocage (étape 12)

Règles ajoutées au ruleset de `main` :

| Règle | Réglage | Risque couvert |
|---|---|---|
| Require status checks to pass | `Lint (ruff)`, `Tests (Python 3.11)`, `Tests (Python 3.12)` | Impossible de fusionner du code qui ne passe pas le lint ou les tests, même avec une approbation. |
| Require branches to be up to date before merging | Activé | La CI doit avoir tourné sur la branche à jour avec `main` : deux PR vertes séparément ne peuvent pas casser `main` une fois combinées. |

Vérification : sur une PR où `test_health` a été volontairement cassé, la revue a été **approuvée** par un relecteur, mais les deux jobs de test marqués **Required** sont en échec et le bouton **Merge pull request** reste grisé. Le blocage vient donc uniquement du pipeline. La PR a ensuite été fermée sans fusion.

![Fusion bloquée par les checks obligatoires en échec](captures/j1-etape12-merge-bloque-ci-rouge.png)

### Difficultés rencontrées

- **Authentification Git** : `Permission denied (publickey)` au premier push, car aucune clé SSH n'était déclarée sur GitHub. Résolu en générant une clé `ed25519` (`ssh-keygen`) et en ajoutant la clé publique dans GitHub.
- **Python absent sous Windows** : la commande `python` renvoyait vers le Microsoft Store. Résolu en installant Python 3.12 avec `winget`.
- **PowerShell** : `source .venv/bin/activate` et `&&` sont des syntaxes Bash ; sous PowerShell il faut `.venv\Scripts\Activate.ps1` et lancer les commandes une par une. L'exécution des scripts était bloquée : autorisée avec `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.
- **Approbations non prises en compte** : voir le constat ci-dessus (relecteurs sans accès en écriture).
- **Fichiers de règles** : `CODEOWNERS` était absent et le modèle de PR avait perdu ses retours à la ligne ; tous deux ont été corrigés.

## Jour 2 – Build, versionnement et déploiement continu

### Image Docker (étapes 1 et 2)

Le `Dockerfile` respecte les exigences :
- **multi-stage** : l'étape `build` installe les dépendances dans `/install`, l'image finale ne copie que ce dossier (pas d'outils ni de fichiers temporaires d'installation) ;
- image de base **`python:3.12-slim`** ;
- utilisateur **non root** (UID 10001) : si l'application était compromise, l'attaquant n'aurait pas les droits administrateur dans le conteneur ;
- serveur de production **gunicorn** sur le port 8000 ;
- argument de build **`APP_VERSION`** recopié en variable d'environnement, affiché par `/health` ;
- base SQLite dans **`/tmp`** (seul dossier accessible en écriture à l'utilisateur non root) ;
- **`HEALTHCHECK`** sur `/health` (en Python, car l'image slim ne contient pas `curl`).

`requirements.txt` est copié et installé **avant** le code : tant que les dépendances ne changent pas, Docker réutilise la couche `pip install` depuis son cache.

Le `.dockerignore` exclut `.git`, `.github`, `.venv`, `tests`, `*.db`, les caches et la documentation : contexte de build plus léger et aucun fichier inutile ou sensible dans l'image.

Test local : `/health` renvoie `{"status":"ok","version":"0.0.1-local"}` et `docker exec vt id` affiche `uid=10001(vincitasks)`.

**Comparaison des tailles :**

| Image de base | Taille sur disque | Taille compressée (téléchargée) |
|---|---|---|
| `python:3.12-slim` (multi-stage) | **196 Mo** | **47,3 Mo** |
| `python:3.12` (image complète) | 1,62 Go | 416 Mo |

L'image slim est environ **8 fois plus petite** : téléchargement et déploiement plus rapides, et surtout moins de logiciels embarqués, donc une **surface d'attaque réduite** (moins de paquets pouvant contenir des vulnérabilités).

### Publication de l'image et première version (étapes 3 et 4)

Le workflow `.github/workflows/cd.yml` se déclenche sur chaque push dans `main` et sur les tags `v*.*.*`. Le job `image` n'a que les permissions `contents: read` et `packages: write`. Il installe Buildx, se connecte à `ghcr.io` avec le jeton automatique `GITHUB_TOKEN` (aucun secret en clair), calcule les tags avec `docker/metadata-action` (`type=sha` et `type=semver`), puis construit et pousse l'image avec `APP_VERSION` en argument de build. Le cache de build est stocké dans GitHub Actions (`cache-from: type=gha`, `cache-to: type=gha,mode=max`).

Version **v1.0.0** publiée avec `git tag -a v1.0.0` : l'image porte les tags `1.0.0`, `sha-dee0c40` et `latest`.

**Digest de l'image 1.0.0** :

```
sha256:59c4f54c04a0a35c8606389de8be2bfb0975c63ecb60b3098c4af378a2ca189a
```

**Tag ou digest ?** Un tag (`1.0.0`, `latest`, `sha-dee0c40`) est une étiquette lisible qui peut être déplacée vers une autre image, alors qu'un digest est l'empreinte SHA-256 du contenu de l'image : il est immuable et change dès qu'un seul octet change. Déployer par digest garantit donc de déployer exactement l'image qui a été construite et testée.

Exemple observé : le tag `sha-dee0c40` désignait d'abord l'image construite lors de la fusion ; après le tag `v1.0.0` posé sur le même commit, l'image a été reconstruite avec `APP_VERSION=1.0.0` (nouveau digest) et le tag `sha-dee0c40` s'est déplacé vers elle.

Chaque version publiée contient aussi deux éléments sans tag : l'image `linux/amd64` elle-même et une attestation de provenance générée par Buildx (preuve de l'origine de l'image).

### Déploiement continu en recette et en production (étapes 5 à 7)

| Environnement | Règles de protection | Pourquoi |
|---|---|---|
| `recette` | Aucune ; déploiement autorisé depuis `main` et les tags `v*` | La recette doit recevoir chaque version automatiquement pour être testée au plus tôt. |
| `production` | Required reviewers (binôme), Prevent self-review, pas de contournement par les administrateurs ; `main` et tags `v*` uniquement | Une personne autre que l'auteur doit valider la mise en production : c'est de la **livraison continue** (décision humaine), pas du déploiement continu. |

Le job `image` expose deux sorties : la version et la **référence immuable** de l'image (`ghcr.io/tarmi95/vincitasks@sha256:...`). Les jobs `deploy-recette` puis `deploy-production` (permissions `contents: read` et `packages: read` uniquement) se connectent à GHCR, déploient **par digest** avec `scripts/deploy.sh`, puis lancent `scripts/smoke-test.sh`, qui vérifie que `/health` répond avec **la version attendue**. Le fichier `.gitattributes` force les fins de ligne LF des scripts, sinon ils échoueraient sur le runner Linux.

**Constat** : au premier passage, la production s'est déployée sans attendre, car la règle *Required reviewers* n'était pas cochée et les administrateurs pouvaient contourner les règles. Après correction de l'environnement, le pipeline s'arrête bien avant la production :

![Attente d'approbation avant la production](captures/j2-etape7-attente-approbation.png)

Après approbation par le binôme, la production est déployée par digest et le résumé est écrit dans la page de l'exécution :

![Résumé du déploiement en production](captures/j2-etape7-resume-deploiement.png)

### Release versionnée (étape 8)

Le job `release` ne s'exécute que sur les tags (`if: startsWith(github.ref, 'refs/tags/v')`), après la production, avec la seule permission `contents: write`. Il crée la release GitHub avec des notes générées automatiquement à partir des PR fusionnées.

**Pourquoi v1.1.0 est un incrément mineur** : selon le versionnement sémantique `MAJEUR.MINEUR.CORRECTIF`, on augmente le numéro **mineur** quand on ajoute une fonctionnalité **compatible avec l'existant**. Le champ `priority` est une nouveauté optionnelle avec une valeur par défaut (`normale`) : les clients qui ne l'envoient pas continuent de fonctionner, et les routes existantes ne changent pas. Ce n'est donc pas une version **majeure** (aucun changement cassant) ni un **correctif** (ce n'est pas une correction de bug). Remarque : dans notre dépôt, le champ priorité avait déjà été fusionné avant le tag v1.0.0 ; les ajouts depuis 1.0.0 (déploiement continu, release, retour arrière) sont eux aussi des nouveautés compatibles, ce qui justifie également un incrément mineur.

### Retour arrière (étapes 9 et 10)

Le workflow `.github/workflows/rollback.yml` se lance à la main (`workflow_dispatch`) avec une entrée obligatoire `version`. Il s'exécute dans l'environnement `production` (donc **avec approbation**), vérifie le format de la version, tire l'image `ghcr.io/tarmi95/vincitasks:<version>` (échec explicite si elle n'existe pas), la déploie et lance le test de fumée avec cette version.

**Exercice d'incident** : la 1.1.0 est déclarée défectueuse, retour à la 1.0.0.

| Étape | Heure |
|---|---|
| Décision de revenir à la 1.0.0 | **À compléter** |
| Test de fumée réussi | **À compléter** |
| **Temps de restauration (MTTR)** | **À compléter** |

**Deux idées pour réduire ce temps** : **À compléter après l'exercice**

## Jour 3 – Sécurité dans le pipeline (secrets, SAST, SCA)

## Jour 4 – DAST, non-régression, performance du pipeline
