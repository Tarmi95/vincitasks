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

> **Objectif du jour** : chaque fusion dans `main` doit produire une **image Docker versionnée**, déployée **automatiquement en recette**, puis **en production après approbation**, avec une **procédure de retour arrière** testée.
>
> Il n'y a pas de vrai serveur : les déploiements lancent le conteneur sur le runner GitHub puis exécutent un test de fumée. Les mécanismes (environnements, approbation, traçabilité, retour arrière) sont ceux d'un contexte réel ; seule la cible change.

### Vue d'ensemble du pipeline mis en place

```mermaid
flowchart LR
    A["Push sur main<br/>ou tag v*.*.*"] --> B["image<br/>build + push GHCR<br/>tags sha et semver"]
    B --> C["deploy-recette<br/>déploiement par digest<br/>+ test de fumée"]
    C --> D{"Approbation<br/>du binôme"}
    D -->|Approve| E["deploy-production<br/>par digest + test de fumée<br/>+ résumé"]
    E --> F["release<br/>tags v* uniquement"]
    G["Incident en production"] --> H["rollback.yml<br/>lancement manuel"]
    H --> I{"Approbation<br/>du binôme"}
    I -->|Approve| J["Redéploie la version demandée<br/>+ test de fumée"]
```

### Synthèse des livrables

| Critère de la grille | Où le trouver | Statut |
|---|---|---|
| Dockerfile : multi-stage, slim, non root, gunicorn, `APP_VERSION`, healthcheck | `Dockerfile`, `.dockerignore` · partie 2A | ✅ |
| Image publiée sur GHCR avec tags sha et semver, cache de build | `.github/workflows/cd.yml` (job `image`) · étapes 3 et 4 | ✅ |
| Permissions minimales par job, aucun secret en clair | `permissions:` de chaque job · tableau récapitulatif | ✅ |
| Environnements recette et production, approbation obligatoire en production | Settings › Environments · étape 5 | ✅ |
| Déploiement par digest et test de fumée vérifiant la version | `scripts/deploy.sh`, `scripts/smoke-test.sh` · étape 6 | ✅ |
| Release v1.1.0 publiée et justification semver | job `release`, page Releases · étape 8 | ✅ |
| Retour arrière fonctionnel, temps de restauration mesuré et analysé | `.github/workflows/rollback.yml` · étapes 9 et 10 | ✅ |
| Rapport : tailles d'images, tag ou digest, captures | Ce document | ✅ |

---

### TP 2A · Construire et publier l'image

#### Étape 1 · Le Dockerfile

Chaque exigence de l'énoncé et la façon dont elle est réalisée :

| Exigence | Dans le Dockerfile | Pourquoi |
|---|---|---|
| Multi-stage | Étape `build` qui installe les dépendances dans `/install`, puis image finale qui fait `COPY --from=build /install /usr/local` | L'image finale ne contient que le résultat, sans fichiers temporaires d'installation : plus légère et plus sûre |
| Image de base slim | `FROM python:3.12-slim` | Debian allégée : moins de paquets, donc moins de failles possibles |
| Utilisateur non root | `useradd --uid 10001 ...` puis `USER 10001` | Si l'application est compromise, l'attaquant n'a pas les droits administrateur dans le conteneur |
| Serveur gunicorn | `CMD ["gunicorn", "-b", "0.0.0.0:8000", "wsgi:app"]` | Serveur de production (le serveur intégré de Flask est réservé au développement) ; `0.0.0.0` rend l'app joignable depuis l'extérieur du conteneur |
| Version injectée au build | `ARG APP_VERSION` recopié dans `ENV APP_VERSION` | `ARG` n'existe que pendant le build ; `ENV` reste disponible à l'exécution, où l'app lit la version pour `/health` |
| Base SQLite dans `/tmp` | `ENV VINCITASKS_DB=/tmp/vincitasks.db` | `/tmp` est accessible en écriture à l'utilisateur non root |
| Healthcheck | `HEALTHCHECK ... CMD python -c "...urlopen('http://localhost:8000/health')..."` | Docker sait si l'app répond vraiment ; en Python car l'image slim ne contient pas `curl` |

**Optimisation du cache des couches** : `requirements.txt` est copié et installé **avant** le code de l'application. Tant que les dépendances ne changent pas, Docker réutilise la couche `pip install` et seul le code est recopié : les builds suivants sont beaucoup plus rapides.

**Le `.dockerignore`** limite ce qui est envoyé au moteur de build :

| Exclu | Raison |
|---|---|
| `.git`, `.github` | Historique et pipeline : inutiles dans l'image, et l'historique peut contenir des informations sensibles |
| `.venv`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.ruff_cache/` | Environnement Windows et caches locaux, lourds et inutiles (l'image installe ses propres dépendances) |
| `tests`, `rapport-tests.xml` | Les tests s'exécutent dans la CI, pas en production |
| `*.db` | Ne jamais embarquer de données locales dans une image |
| `captures`, `RAPPORT.md` | Documentation sans rapport avec l'exécution |

#### Étape 2 · Test en local

```
docker build --build-arg APP_VERSION=0.0.1-local -t vincitasks:local .
docker run -d --name vt -p 8000:8000 vincitasks:local
curl.exe http://localhost:8000/health   →  {"status":"ok","version":"0.0.1-local"}
docker exec vt id                        →  uid=10001(vincitasks) gid=10001(vincitasks)
```

La version passée au build est bien affichée par l'application, et le processus ne tourne pas en root :

![Test local de l'image](captures/j2-etape2-test-local.png)

**Comparaison des tailles d'image** (même application, seule l'image de base change) :

| Image de base | Taille sur disque | Taille compressée (téléchargée) |
|---|---|---|
| `python:3.12-slim` + multi-stage | **196 Mo** | **47,3 Mo** |
| `python:3.12` (complète) | 1,62 Go | 416 Mo |
| **Gain** | **÷ 8 environ** | **÷ 9 environ** |

![Comparaison des tailles](captures/j2-etape2-tailles-images.png)

L'image complète embarque des compilateurs, des bibliothèques de développement et de nombreux outils dont l'application n'a pas besoin. L'image slim se télécharge et se déploie plus vite, et réduit la **surface d'attaque** : moins de paquets, donc moins de vulnérabilités potentielles (ce que les scanners du Jour 3 vérifieront).

#### Étape 3 · Publier l'image depuis le pipeline

Le workflow `.github/workflows/cd.yml` se déclenche sur chaque push dans `main` et sur les tags `v*.*.*`. Le job `image` enchaîne :

| Étape du job | Action utilisée | Rôle |
|---|---|---|
| Récupérer le code | `actions/checkout@v4` | Disposer du Dockerfile et du code |
| Installer Buildx | `docker/setup-buildx-action@v3` | Moteur de build avancé, nécessaire pour le cache GitHub Actions |
| Se connecter à GHCR | `docker/login-action@v3` | Authentification avec le jeton automatique `GITHUB_TOKEN` : **aucun mot de passe en clair** |
| Calculer les tags | `docker/metadata-action@v5` | `type=sha` → `sha-xxxxxxx` (le commit) ; `type=semver,pattern={{version}}` → `1.0.0` sur un tag de version |
| Construire et pousser | `docker/build-push-action@v6` | Build avec `APP_VERSION` = version calculée, push sur `ghcr.io/tarmi95/vincitasks` |
| Cache de build | `cache-from: type=gha` / `cache-to: type=gha,mode=max` | Les couches inchangées sont réutilisées d'une exécution à l'autre |

Après la première fusion, l'image apparaît dans les packages du compte avec le tag `sha-dee0c40` :

![Versions de l'image sur GHCR](captures/j2-etape3-ghcr-versions.png)

Une version « taguée » est en réalité un **index** qui pointe vers deux éléments sans tag : l'image `linux/amd64` elle-même, et une **attestation de provenance** générée par Buildx, qui décrit comment et à partir de quel commit l'image a été construite (sécurité de la chaîne d'approvisionnement).

#### Étape 4 · Première version v1.0.0

```
git tag -a v1.0.0 -m "Première version livrable"
git push origin v1.0.0
```

Le tag relance le CD : l'image reçoit les tags `1.0.0`, `sha-dee0c40` et `latest`.

**Digest de l'image 1.0.0** :

```
sha256:59c4f54c04a0a35c8606389de8be2bfb0975c63ecb60b3098c4af378a2ca189a
```

![Digest de l'image 1.0.0](captures/j2-etape4-digest-1.0.0.png)

**Tag ou digest ?**

| | Tag (`1.0.0`, `latest`, `sha-dee0c40`) | Digest (`sha256:59c4…`) |
|---|---|---|
| Nature | Étiquette lisible, choisie par l'humain | Empreinte SHA-256 calculée à partir du contenu |
| Peut changer ? | **Oui**, on peut le déplacer vers une autre image | **Non**, immuable : un octet modifié donne un autre digest |
| Usage | Communiquer une version | Déployer exactement l'image testée |

**En deux phrases** : un tag est une étiquette qui peut être déplacée d'une image à une autre, alors qu'un digest est l'empreinte du contenu de l'image et ne peut jamais désigner autre chose. C'est pourquoi on déploie par digest : on a la garantie que l'image en production est exactement celle qui a été construite et testée.

**Exemple observé pendant le TP** : le tag `sha-dee0c40` désignait d'abord l'image construite lors de la fusion. Le tag `v1.0.0` a été posé sur le **même commit**, mais l'image a été reconstruite avec `APP_VERSION=1.0.0`, ce qui donne un **nouveau digest**. Le tag `sha-dee0c40` s'est alors **déplacé** vers cette nouvelle image, alors que l'ancien digest désigne toujours l'ancienne.

---

### TP 2B · Déploiement continu en recette et en production

#### Étape 5 · Les environnements

| Environnement | Règles de protection | Branches et tags autorisés | Pourquoi |
|---|---|---|---|
| `recette` | Aucune | `main`, `v*` | Chaque version doit être déployée et testée au plus tôt, sans intervention |
| `production` | **Required reviewers** (binôme), **Prevent self-review**, pas de contournement par les administrateurs | `main`, `v*` | Une autre personne que l'auteur valide la mise en production |

Avec cette approbation, notre chaîne relève de la **livraison continue** : tout est automatisé jusqu'à la production, mais la mise en production reste une **décision humaine**. Sans approbation, ce serait du **déploiement continu**.

#### Étape 6 · Les jobs de déploiement

| Job | Dépend de | Environnement | Ce qu'il fait |
|---|---|---|---|
| `image` | — | — | Construit et publie l'image ; expose deux **sorties** : `version` et `image` (référence par digest `ghcr.io/tarmi95/vincitasks@sha256:…`) |
| `deploy-recette` | `image` | `recette` | Se connecte à GHCR, lance `scripts/deploy.sh recette <image@digest>`, puis `scripts/smoke-test.sh <version>` |
| `deploy-production` | `image`, `deploy-recette` | `production` | Même chose **après approbation**, puis écrit un résumé (image, version, commit, auteur) dans `$GITHUB_STEP_SUMMARY` |

**Les scripts** :

| Script | Rôle |
|---|---|
| `scripts/deploy.sh` | Supprime l'ancien conteneur de l'environnement et lance la nouvelle image **par digest** |
| `scripts/smoke-test.sh` | **Test de fumée** : interroge `/health` jusqu'à 20 fois (toutes les 2 s) et vérifie que la réponse contient **la version attendue**. Échoue si l'application ne répond pas ou si une autre version répond |
| `.gitattributes` (`*.sh text eol=lf`) | Force les fins de ligne Linux : sans lui, Windows enregistre les scripts en CRLF et ils échouent sur le runner |

Le test de fumée ne se contente pas de vérifier que « ça répond » : il vérifie que **c'est bien la nouvelle version** qui répond. Un déploiement qui aurait laissé tourner l'ancienne image serait donc détecté.

**Amélioration des logs du test de fumée** : le script fourni n'affichait rien en cas de succès. Le seul message visible dans les logs était l'erreur du premier essai (`curl: (56) Recv failure: Connection reset by peer`), qui ne vient pas d'un échec : le conteneur vient d'être lancé et gunicorn démarre encore, alors la boucle attend 2 s et réessaie. Pour rendre les logs compréhensibles, le script affiche maintenant chaque essai et le résultat, sans changer son comportement (mêmes 20 essais, mêmes codes de sortie) :

```
Essai 1/20 : l'application ne répond pas encore, nouvel essai dans 2 s
Test de fumée OK (essai 2) : {"status":"ok","version":"1.2.0"}
```

| Avant | Après |
|---|---|
| Succès silencieux : seule l'erreur `curl` du premier essai apparaissait, ce qui ressemblait à un échec | Chaque essai est annoncé, et le succès affiche la réponse complète de `/health` avec la version vérifiée |
| Erreur `curl` brute à chaque tentative | Message clair (`2>/dev/null` masque l'erreur technique attendue pendant le démarrage) |

**Résultat dans le pipeline** (job *Déploiement production*, commit `df5e3ea`) : au premier essai, le conteneur démarre encore ; au deuxième, `/health` répond avec la version attendue et le test réussit. Les logs montrent maintenant clairement **pourquoi** le test a réussi, et pas seulement qu'il a réussi.

![Logs du test de fumée amélioré](captures/j2-etape6-smoke-test-logs.png)

Le job *Release GitHub* apparaît comme **ignoré** sur cette exécution : c'est normal, il ne s'exécute que sur les tags `v*` (`if: startsWith(github.ref, 'refs/tags/v')`), et cette exécution a été déclenchée par un push sur `main`.


#### Étape 7 · Le processus complet

Après la fusion, l'image est construite, la recette est déployée automatiquement, puis le pipeline **s'arrête** avant la production :

![Attente d'approbation avant la production](captures/j2-etape7-attente-approbation.png)

Seul le binôme peut débloquer le déploiement (*Review needed from sulispurz*) :

![Revue requise par le binôme](captures/j2-etape7-revue-requise.png)

Après approbation, la production est déployée **par digest** et le résumé est publié dans l'exécution :

![Résumé du déploiement en production](captures/j2-etape7-resume-deploiement.png)

> **Constat et correction** : au premier passage, la production s'est déployée sans attendre. La règle *Required reviewers* n'était pas cochée et l'option *Allow administrators to bypass* était active. Après correction de l'environnement et relance, le pipeline s'est bien arrêté avant la production. Cela montre l'intérêt de **tester les règles** et pas seulement de les configurer.

---

### TP 2C · Release versionnée et retour arrière

#### Étape 8 · Release automatique v1.1.0

Le job `release` s'exécute uniquement sur les tags (`if: startsWith(github.ref, 'refs/tags/v')`), **après** la production, avec la seule permission `contents: write`. Il lance `gh release create "$GITHUB_REF_NAME" --generate-notes --verify-tag` : la release est créée avec des notes générées automatiquement à partir des PR fusionnées.

Pipeline complet de la v1.1.0 : image, recette, production (après approbation), puis release :

![Pipeline complet de la v1.1.0](captures/j2-etape8-pipeline-v1.1.0.png)

![Job de release](captures/j2-etape8-release.png)

**Pourquoi v1.1.0 est un incrément mineur** (versionnement sémantique `MAJEUR.MINEUR.CORRECTIF`) :

| Type d'incrément | Quand l'utiliser | Notre cas |
|---|---|---|
| MAJEUR (`2.0.0`) | Changement **incompatible** : un client existant ne fonctionne plus | ❌ Aucune route modifiée ou supprimée |
| **MINEUR (`1.1.0`)** | **Nouvelle fonctionnalité compatible** avec l'existant | ✅ Le champ `priority` est optionnel, avec une valeur par défaut (`normale`) : les anciens clients continuent de fonctionner |
| CORRECTIF (`1.0.1`) | Correction de bug, sans nouveauté | ❌ Ce n'est pas une correction |

> Remarque : dans notre dépôt, le champ priorité avait déjà été fusionné avant le tag v1.0.0. Les ajouts depuis 1.0.0 (déploiement continu, release automatique, retour arrière) sont eux aussi des nouveautés compatibles, ce qui justifie également un incrément mineur.

#### Étape 9 · Le workflow de retour arrière

`.github/workflows/rollback.yml` :

| Élément | Choix | Pourquoi |
|---|---|---|
| Déclenchement | `workflow_dispatch` avec une entrée obligatoire `version` | Lancement manuel, au moment de l'incident |
| Environnement | `production` | Un retour arrière est un déploiement : il passe par la **même approbation** |
| Validation de l'entrée | Format `X.Y.Z` vérifié par une expression régulière ; entrée passée par variable d'environnement | Éviter une version invalide et toute **injection de commande** dans le script |
| Vérification de l'image | `docker pull ghcr.io/tarmi95/vincitasks:<version>`, **échec explicite** si elle n'existe pas | Ne jamais « réussir » un retour arrière vers une version inexistante |
| Déploiement et vérification | `scripts/deploy.sh` puis `scripts/smoke-test.sh <version>` | Mêmes scripts que le déploiement normal : la procédure de retour arrière est **éprouvée** |

#### Étape 10 · Exercice d'incident : retour à la 1.0.0

Scénario : la 1.1.0 est déclarée défectueuse par le support, il faut revenir à la 1.0.0.

| Étape | Heure (Paris) |
|---|---|
| Décision de revenir à la 1.0.0 | 12:11 |
| Lancement du workflow *Rollback production* avec `1.0.0`, puis approbation par le binôme | entre les deux |
| Test de fumée réussi (11:12:04 UTC) | 12:12:04 |
| **Temps de restauration mesuré** | **environ 1 minute** |

![Étapes du retour arrière](captures/j2-etape10-rollback-job.png)

![Résumé du retour arrière](captures/j2-etape10-rollback.png)

**Analyse** : le job lui-même n'a duré que **13 secondes** (tirage de l'image 3 s, déploiement 2 s, test de fumée 2 s). Le reste du temps a servi à **lancer le workflow et à obtenir l'approbation**. Ce temps est court parce que le relecteur était disponible immédiatement ; dans un vrai incident (nuit, week-end), l'attente d'approbation serait l'étape la plus longue. Le temps mesuré ne compte pas non plus la **détection** de l'incident, qui fait partie du MTTR réel (métrique DORA « temps de restauration »).

**Deux idées pour réduire le temps de restauration :**

| Idée | Comment | Gain attendu |
|---|---|---|
| 1. Réduire l'attente d'approbation | Plusieurs relecteurs d'astreinte sur `production`, ou procédure d'urgence pré-approuvée pour revenir à la **dernière version validée** (déjà testée et approuvée) | Supprime l'étape la plus longue en situation réelle |
| 2. Automatiser le retour arrière | Si le test de fumée échoue en production, le pipeline redéploie automatiquement la version précédente ; ou déploiement **blue/green** (l'ancienne version reste démarrée et on bascule le trafic instantanément) ; plus une alerte de supervision sur `/health` | Retour arrière en quelques secondes, sans action humaine, et détection plus rapide |

---

### Permissions par job (moindre privilège)

Le workflow déclare `permissions: {}` au niveau global : **aucun droit par défaut**. Chaque job déclare seulement ce dont il a besoin.

| Workflow / job | `contents` | `packages` | Justification |
|---|---|---|---|
| `cd.yml` › `image` | read | **write** | Lire le code, pousser l'image sur GHCR |
| `cd.yml` › `deploy-recette` | read | read | Lire les scripts, tirer l'image |
| `cd.yml` › `deploy-production` | read | read | Idem |
| `cd.yml` › `release` | **write** | — | Créer la release GitHub |
| `rollback.yml` › `rollback` | read | read | Lire les scripts, tirer l'image |

**Aucun secret en clair** : l'authentification à GHCR et la création de la release utilisent le jeton temporaire `secrets.GITHUB_TOKEN`, généré par GitHub pour chaque exécution et expiré à la fin du job.

### Bonus

#### Bonus 1 · `docker-compose.yml` : lancer VinciTasks en une commande

Toutes les options de `docker build` et `docker run` sont écrites une fois dans un fichier, au lieu d'être retapées à chaque lancement :

| Dans `docker-compose.yml` | Équivalent en ligne de commande |
|---|---|
| `build: context: .` + `args: APP_VERSION: 0.0.0-compose` | `docker build --build-arg APP_VERSION=0.0.0-compose .` |
| `ports: "8000:8000"` | `docker run -p 8000:8000` |
| `container_name: vincitasks` | `docker run --name vincitasks` |
| `restart: unless-stopped` | Redémarrage automatique, sauf arrêt volontaire |

```
docker compose up -d --build     # construit l'image et lance le conteneur
docker compose ps                # état : Up (healthy) grâce au HEALTHCHECK du Dockerfile
curl.exe http://localhost:8000/health   →  {"status":"ok","version":"0.0.0-compose"}
docker compose down              # arrête et supprime le conteneur du projet
```

![VinciTasks lancé avec docker compose](captures/j2-bonus-compose.png)

Intérêt : n'importe quel développeur lance l'application **de la même façon**, avec une seule commande, sans connaître les options. Le statut `healthy` confirme que le `HEALTHCHECK` du Dockerfile fonctionne.

#### Bonus 2 · Kubernetes : Deployment + Service avec RollingUpdate et readinessProbe

Fichiers : `k8s/deployment.yaml` et `k8s/service.yaml`, testés sur le cluster Kubernetes local de Docker Desktop, avec **l'image publiée par notre pipeline** (`ghcr.io/tarmi95/vincitasks:1.1.0`).

| Élément du manifeste | Choix | Pourquoi |
|---|---|---|
| `replicas` | 2 | Deux copies de l'application : si une tombe, l'autre répond |
| `strategy: RollingUpdate` | `maxUnavailable: 0`, `maxSurge: 1` | Pendant une mise à jour, un nouveau pod est créé et doit être **prêt** avant qu'un ancien soit supprimé : il y a toujours 2 pods prêts, donc **aucune coupure** |
| `readinessProbe` | `GET /health` toutes les 5 s | Un pod ne reçoit du trafic **que** quand `/health` répond : c'est notre test de fumée, mais automatique et permanent |
| `livenessProbe` | `GET /health` toutes les 10 s | Si l'application ne répond plus, Kubernetes **redémarre** le conteneur tout seul |
| `securityContext` | `runAsNonRoot`, `runAsUser: 10001`, `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem: true`, `capabilities: drop ALL` | Mêmes principes que le Dockerfile, en plus strict : système de fichiers en lecture seule (sauf `/tmp`, monté en `emptyDir` pour la base SQLite) et aucun privilège |
| `resources` | requests 50m CPU / 64 Mi, limits 250m / 128 Mi | Une application qui déraille ne peut pas monopoliser la machine |
| `Service` (ClusterIP) | port 80 → 8000 | Une adresse stable qui répartit le trafic entre les pods, qui eux changent à chaque mise à jour |

**Déploiement** : au démarrage, les pods passent de `READY 0/1` à `1/1` en quelques secondes. On voit la `readinessProbe` attendre que `/health` réponde avant de déclarer le pod prêt.

```
kubectl apply -f k8s/
kubectl get pods                 # 0/1 puis 1/1 Running
kubectl port-forward service/vincitasks 8080:80
curl.exe http://localhost:8080/health   →  {"status":"ok","version":"1.1.0"}
```

![Pods Kubernetes prêts](captures/j2-bonus-k8s-pods.png)

**Retour arrière sans coupure** : passage de la 1.1.0 à la 1.0.0 avec une seule commande, les pods sont remplacés **un par un** :

```
kubectl set image deployment/vincitasks vincitasks=ghcr.io/tarmi95/vincitasks:1.0.0
kubectl rollout status deployment/vincitasks
kubectl rollout undo deployment/vincitasks     # revenir à la version précédente
```

![Mise à jour progressive des pods](captures/j2-bonus-k8s-rollout.png)

![Version 1.0.0 après la mise à jour](captures/j2-bonus-k8s-rollout-curl.png)

> **Observation** : juste après la mise à jour, deux appels `curl` ont échoué avant de renvoyer `1.0.0`. Ce n'est pas une coupure de l'application : `kubectl port-forward` est relié à **un seul pod précis**, celui que la mise à jour a supprimé. Le Service, lui, a toujours eu au moins un pod prêt (`maxUnavailable: 0`). Avec un vrai accès par le Service (Ingress ou LoadBalancer), le trafic serait passé sans interruption.

**Comparaison avec notre retour arrière GitHub Actions** :

| | `rollback.yml` (TP) | Kubernetes |
|---|---|---|
| Déclenchement | Workflow manuel + approbation | `kubectl rollout undo` (ou automatique) |
| Coupure pendant le changement | Oui : l'ancien conteneur est supprimé avant le lancement du nouveau | **Non** : remplacement progressif, trafic seulement vers les pods prêts |
| Vérification | Test de fumée à la fin | `readinessProbe` en continu sur chaque pod |
| Auto-réparation | Non | Oui (`livenessProbe`, redémarrage automatique) |

> **Limite identifiée** : avec 2 réplicas, chaque pod a **sa propre base SQLite** dans `/tmp`. Une tâche créée via un pod n'est pas visible depuis l'autre, et les données sont perdues au redémarrage. En production, il faudrait une base partagée (PostgreSQL par exemple) : une application à plusieurs réplicas doit être **sans état**.

#### Bonus 3 · release-please : la version calculée à partir des commits

**Ce que fait l'outil** : release-please remplace le `git tag` manuel. À chaque push sur `main`, il lit les **commits conventionnels** depuis la dernière version et calcule la suivante :

| Type de commit | Exemple | Incrément |
|---|---|---|
| `fix:` | `fix: refuse un titre vide` | CORRECTIF (`1.1.0` → `1.1.1`) |
| `feat:` | `feat: bonus docker-compose et manifestes kubernetes` | MINEUR (`1.1.0` → `1.2.0`) |
| `feat!:` ou `BREAKING CHANGE:` | changement incompatible | MAJEUR (`1.1.0` → `2.0.0`) |
| `docs:`, `ci:`, `chore:`, `test:` | | aucun (n'apparaît pas seul dans une version) |

Il ouvre une **PR de release** qui met à jour le `CHANGELOG.md` et le numéro de version. Quand cette PR est fusionnée (après revue et CI, comme toute PR), il crée le tag `vX.Y.Z` et la release GitHub. Le tag déclenche ensuite notre `cd.yml` : image, recette, approbation, production.

```mermaid
flowchart LR
    A["Commits feat: / fix:<br/>fusionnés dans main"] --> B["release-please<br/>calcule la version"]
    B --> C["PR de release<br/>CHANGELOG + version"]
    C --> D{"Revue + CI<br/>obligatoires"}
    D -->|Merge| E["Tag vX.Y.Z<br/>+ release GitHub"]
    E --> F["cd.yml : image,<br/>recette, production"]
```

**Fichiers ajoutés** :

| Fichier | Rôle |
|---|---|
| `.github/workflows/release-please.yml` | Lance release-please à chaque push sur `main` |
| `release-please-config.json` | Type de projet `simple` (version dans `version.txt`, historique dans `CHANGELOG.md`), tags au format `vX.Y.Z` |
| `.release-please-manifest.json` | Point de départ : la dernière version publiée, `1.1.0` |

**La difficulté : le jeton `GITHUB_TOKEN`**. GitHub ne déclenche **aucun autre workflow** pour ce qui est créé avec le jeton automatique, afin d'éviter les boucles infinies. Avec lui :

| Problème | Conséquence |
|---|---|
| La PR de release ne lancerait pas `ci.yml` | Les **checks obligatoires** du ruleset ne passeraient jamais : PR bloquée |
| Le tag `vX.Y.Z` ne lancerait pas `cd.yml` | Pas d'image, pas de déploiement de la nouvelle version |

**Solution retenue** : un **jeton à accès précis** (*fine-grained personal access token*), stocké dans le secret `RELEASE_PLEASE_TOKEN`, avec le minimum de droits :

| Réglage du jeton | Valeur | Pourquoi |
|---|---|---|
| Dépôts accessibles | **Uniquement** `vincitasks` | S'il fuit, il ne donne accès à aucun autre dépôt |
| Permissions | `Contents: Read and write`, `Pull requests: Read and write` | Juste ce qu'il faut pour pousser la branche de release, ouvrir la PR et créer le tag |
| Expiration | Courte (7 jours pour le TP) | Limite la durée d'exposition en cas de fuite |
| Stockage | Secret GitHub Actions, jamais dans le code | Aucun secret en clair |

Le workflow déclare `permissions: {}` : il n'utilise pas du tout `GITHUB_TOKEN`. La PR de release reste soumise aux **mêmes règles** que les autres (revue du binôme, CI verte) : release-please propose, un humain valide.

**Adaptation de `cd.yml`** : release-please crée lui-même la release GitHub. Le job `release` vérifie donc d'abord si elle existe (`gh release view`) et ne la crée que si besoin, ce qui garde aussi compatible un tag posé à la main.

> **Arbitrage** : on gagne une version calculée automatiquement et un changelog toujours à jour, mais on ajoute un secret à gérer (rotation, expiration). En entreprise, on préférerait une **GitHub App** dédiée, dont les jetons sont temporaires, plutôt qu'un jeton personnel lié à un compte.

**Résultat obtenu** :

| Étape | Ce qui s'est passé | Preuve |
|---|---|---|
| 1. Fusion de la PR #12 (`feat: bonus docker-compose et manifestes kubernetes`) | Release Please #1 s'exécute sur `main` | Liste des exécutions |
| 2. Calcul de la version | `feat:` → incrément **mineur** : `1.1.0` → **`1.2.0`** | PR #13 et manifeste |
| 3. PR de release #13 « chore(main): release 1.2.0 » | `CHANGELOG.md` créé, `.release-please-manifest.json` passé à `1.2.0`. **La CI a tourné sur la PR (3/3 checks)** : le jeton dédié fonctionne. La PR a dû être **approuvée par le binôme** (*Review required*) | PR #13 |
| 4. Fusion de la PR #13 | Release Please #2 crée le tag **`v1.2.0`** sur le commit `9928636` et la release GitHub avec le changelog | Logs et page Releases |
| 5. Le tag `v1.2.0` déclenche `cd.yml` (CD #9) | Image `1.2.0` → recette → **approbation** → production → job `release`, qui constate que la release existe déjà et ne fait rien. **Le tag créé par le jeton dédié a bien déclenché le déploiement** | CD #9 |

![Exécutions de Release Please](captures/j2-bonus-release-please-runs.png)

![PR de release ouverte par release-please, CI 3/3](captures/j2-bonus-release-please-pr.png)

![CHANGELOG et manifeste générés](captures/j2-bonus-release-please-changelog.png)

![Logs : création de la release v1.2.0](captures/j2-bonus-release-please-logs.png)

![Release v1.2.0 publiée automatiquement](captures/j2-bonus-release-v1.2.0.png)

![CD déclenché par le tag v1.2.0](captures/j2-bonus-cd-v1.2.0.png)

La durée totale du CD #9 (31 min) correspond surtout à l'**attente de l'approbation** : les jobs eux-mêmes ont pris 30 s (image), 9 s (recette), 13 s (production) et 8 s (release).

Le même commit a aussi lancé un CD sur `main` (déclenché par la fusion de la PR #13). Il déployait le même code sans numéro de version : il a été **annulé**, car il faisait doublon avec le CD du tag et bloquait la file d'attente de `main`.

La version a été **calculée** à partir des commits et non choisie à la main : la justification semver demandée à l'étape 8 devient automatique et vérifiable dans le `CHANGELOG.md`.

### Difficultés rencontrées (Jour 2)

| Problème | Cause | Solution |
|---|---|---|
| `failed to connect to the docker API` | Docker Desktop n'était pas démarré | Lancer Docker Desktop et vérifier avec `docker version` (client et serveur) |
| `port is already allocated` sur le port 8000 | Des conteneurs d'un autre projet utilisaient déjà le port | Les arrêter avec `docker stop` (sans les supprimer) |
| `curl` ne fonctionne pas comme prévu dans PowerShell | `curl` est un alias de `Invoke-WebRequest` | Utiliser `curl.exe` |
| La production s'est déployée sans approbation | *Required reviewers* non coché, contournement admin autorisé | Corriger l'environnement `production`, relancer le pipeline |
| Un CD restait bloqué : *« waiting for CD #4 to complete »* | Le bloc `concurrency` n'autorise qu'un déploiement à la fois par branche ; un ancien CD attendait une approbation jamais donnée | Annuler l'ancienne exécution devenue inutile. Leçon : un déploiement en attente bloque tous les suivants, il faut approuver ou rejeter rapidement |
| Pas de release après la fusion du bonus | release-please ne crée pas la version directement : il ouvre une **PR de release** qu'il faut fusionner | Fusionner la PR #13 « chore(main): release 1.2.0 » après revue |

### Ce que j'ai retenu

- Une image Docker est un **livrable immuable** : on la construit **une seule fois** et on déploie **la même** en recette puis en production (principe du *build unique*).
- Le **digest** garantit que l'image déployée est exactement celle testée ; le **tag** sert à communiquer une version.
- Les **environnements** GitHub apportent le contrôle humain avant la production et la traçabilité (qui a approuvé, quand, quelle image).
- Un retour arrière doit être **préparé et testé à l'avance** : le jour de l'incident, il suffit de lancer une procédure déjà éprouvée.

## Jour 3 – Sécurité dans le pipeline (secrets, SAST, SCA)

## Jour 4 – DAST, non-régression, performance du pipeline
