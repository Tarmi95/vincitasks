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

> **Contexte** : le RSSI a publié la PSSI applicable aux développements et soupçonne que le code contient des secrets et des vulnérabilités. Objectif de la partie A : **trouver les secrets, les retirer, empêcher qu'ils reviennent**, et durcir le pipeline.

### La PSSI VinciTasks (annexe A)

| Réf. | Règle (résumé) |
|---|---|
| **R1** | Aucun secret dans le code source ni dans l'historique Git ; tout secret exposé est révoqué sous 24 h |
| **R2** | Toute modification destinée à la production est revue par une personne distincte de l'auteur, avec une approbation tracée avant déploiement |
| **R3** | Aucune vulnérabilité haute ou critique disposant d'un correctif dans un composant livré en production |
| **R4** | Analyse de sécurité automatisée du code à chaque modification ; anomalies de sévérité moyenne ou plus **bloquantes** |
| **R5** | Images de conteneurs : base minimale maintenue, exécution sans root, analyse avant publication |
| **R6** | Inventaire des composants (SBOM) produit et conservé pour chaque version livrée |
| **R7** | Moindre privilège pour les comptes techniques et les pipelines ; secrets dans un coffre ou un gestionnaire dédié |
| **R8** | Toute dérogation est justifiée, validée par le RSSI et limitée à 30 jours |
| **R9** | Tests de sécurité dynamiques de l'application en recette avant toute mise en production |
| **R10** | Journaux des pipelines et preuves de contrôle conservés au moins 90 jours |

### Matrice de conformité (état à la fin de la partie A)

| Réf. | Statut | Ce qui est en place | Preuve (fichier ou réglage) | Reste à faire |
|---|---|---|---|---|
| **R1** | ✅ Conforme, avec dérogation | Secrets retirés du code ; gitleaks en CI (historique complet), en pre-commit et *Push protection* GitHub ; procédure de révocation rédigée | `app/config.py`, `security.yml`, `.pre-commit-config.yaml`, Settings › Advanced Security | Les secrets révoqués restent dans l'historique : dérogation R8 |
| **R2** | ✅ Conforme | Ruleset : PR obligatoire, 1 approbation, revue des CODEOWNERS ; environnement `production` avec *Required reviewers* et *Prevent self-review* | Ruleset de `main`, `CODEOWNERS`, `cd.yml`, `rollback.yml` | — |
| **R3** | 🟡 Partiel | Dependabot surveille chaque semaine pip, les actions et l'image Docker | `.github/dependabot.yml`, PR Dependabot | Analyse des vulnérabilités connues (pip-audit, scan d'image) et traitement des PR : **partie B** |
| **R4** | 🟡 Partiel | Analyse de secrets automatisée à chaque PR et chaque push, **bloquante** : `Secrets (gitleaks)` fait partie des checks obligatoires du ruleset | `security.yml`, ruleset de `main` (capture ci-dessous) | Analyse du **code** (bandit, SAST) bloquante dès la sévérité moyenne : B104, B608 et B506 sont encore présents → **partie B** |
| **R5** | 🟡 Partiel | Image `python:3.12-slim`, multi-stage, utilisateur non root (UID 10001) | `Dockerfile` | Analyse de l'image **avant publication** (scan de vulnérabilités) → **partie B** |
| **R6** | ⏳ À venir | — | — | Générer et conserver un SBOM par version → **partie B ou C** |
| **R7** | ✅ Conforme | `permissions: {}` partout et droits job par job ; actions épinglées par SHA ; `persist-credentials: false` ; `SECRET_KEY` dans les secrets de l'environnement `production` ; jeton release-please limité au dépôt et à durée courte | Les 5 workflows, Settings › Environments › production | — |
| **R8** | ✅ Conforme (validation RSSI à obtenir) | Chaque secret révoqué ignoré est listé, justifié et daté | `.gitleaksignore` | Faire valider la dérogation par le RSSI, avec une échéance de 30 jours maximum |
| **R9** | ⏳ À venir | La recette est déployée automatiquement avant la production (Jour 2) | `cd.yml` (`deploy-recette`) | Tests dynamiques (DAST) sur la recette → **Jour 4** |
| **R10** | ✅ Conforme | Journaux des exécutions et artefacts conservés par GitHub Actions (90 jours par défaut) ; résumés de déploiement ; historique des environnements | Onglet Actions, Settings › Actions › General (*Artifact and log retention*) | — |

**Analyse de secrets rendue bloquante (R4)** : le check `Secrets (gitleaks)` a été ajouté aux checks obligatoires du ruleset de `main`, à côté du lint et des tests. Une PR qui introduirait un secret ne peut plus être fusionnée, même approuvée :

![Secrets (gitleaks) parmi les checks obligatoires](captures/j3-ruleset-gitleaks-obligatoire.png)

**Traçabilité dans le code** : chaque fichier de configuration indique en commentaire les règles PSSI qu'il applique. Un auditeur peut ainsi partir d'une règle et retrouver le fichier qui la met en œuvre, ou l'inverse.

| Fichier | Règles référencées en commentaire |
|---|---|
| `.github/workflows/ci.yml` | R2, R4, R7 |
| `.github/workflows/cd.yml` | R1, R2, R5, R7, R10 |
| `.github/workflows/rollback.yml` | R1, R2, R7, R10 |
| `.github/workflows/security.yml` | R1, R3, R4, R5, R6, R7, R8, R10 |
| `.github/workflows/release-please.yml` | R2, R7 |
| `.github/dependabot.yml` | R2, R3, R7 |
| `.github/CODEOWNERS` | R2 |
| `.pre-commit-config.yaml` | R1 |
| `.gitleaksignore` | R1, R8 |
| `Dockerfile` | R3, R5, R7 |
| `scripts/deploy.sh` | R7 |
| `app/config.py` | R1, R7 |
| `.trivyignore` | R3, R8 |
| `app/routes.py`, `wsgi.py` | R4 |
| `tests/test_security.py` | R4 |

En plus des références PSSI, chaque fichier de configuration est **commenté bloc par bloc** (rôle du fichier, déclencheurs, rôle de chaque job et de chaque option importante) : un nouvel arrivant dans l'équipe, ou un auditeur, comprend ce que fait le pipeline sans connaître GitHub Actions. Ces commentaires ne changent rien au fonctionnement : le contenu interprété des fichiers a été comparé avant et après, il est identique.

---

### Étape 1 · Inventaire des secrets

**gitleaks** analyse tout l'historique Git (`gitleaks git -v`) : 30 commits analysés, **1 fuite trouvée**.

![Résultat gitleaks](captures/j3-etape1-gitleaks.png)

| Fichier et ligne | Règle gitleaks | Vrai secret ou faux positif ? | Justification |
|---|---|---|---|
| `app/config.py:10` (`STORAGE_SECRET_ACCESS_KEY`), commit `3882f8d` | `generic-api-key` (entropie 5,13) | **Vrai secret** | Clé d'accès au stockage de 40 caractères aléatoires, associée à un identifiant de clé : elle donnerait accès aux fichiers de l'entreprise. Elle est dans le **premier commit** du dépôt, donc dans l'historique public. |

**Secrets présents mais non détectés par gitleaks** (vérification manuelle du fichier) :

| Ligne | Valeur | Vrai secret ? | Pourquoi gitleaks ne le voit pas |
|---|---|---|---|
| `app/config.py:8` · `SECRET_KEY` | `vinci-super-secret-key-2026` | **Vrai secret** : il signe les cookies de session Flask ; avec lui, on peut fabriquer une session valide | Valeur composée de mots lisibles : **entropie trop faible** pour la règle générique, qui ne retient que les chaînes d'apparence aléatoire |
| `app/config.py:9` · `STORAGE_ACCESS_KEY_ID` | `AKIAZ7VINCITASKS0001` | **Vrai secret** (identifiant de clé, à traiter avec la clé secrète) | Préfixe `AKIA` d'une clé AWS, mais dans gitleaks **8.30.1** la règle `aws-access-token` n'accepte que les lettres et les chiffres **2 à 7** après ce préfixe ; celle-ci contient `0` et `1`. **Une autre version de gitleaks l'a pourtant détectée en CI** (voir étape 4) |

**bandit** analyse le code Python actuel (`bandit -r app wsgi.py`) :

![Résultat bandit](captures/j3-etape1-bandit.png)

| Alerte | Emplacement | Sévérité | Concerne un secret ? |
|---|---|---|---|
| **B105** hardcoded_password_string | `app/config.py:8` (`SECRET_KEY`) | Faible | ✅ Oui |
| **B105** hardcoded_password_string | `app/config.py:10` (`STORAGE_SECRET_ACCESS_KEY`) | Faible | ✅ Oui |
| B104 hardcoded_bind_all_interfaces | `wsgi.py:6` (`host="0.0.0.0"`, `debug=True`) | Moyenne | Non (à traiter en partie B) |
| B608 hardcoded_sql_expressions | `app/routes.py:71` (requête SQL construite par concaténation) | Moyenne | Non : **injection SQL**, à traiter en partie B |
| B506 yaml_load | `app/routes.py:79` (`yaml.load` avec `yaml.Loader`) | Moyenne | Non : **exécution de code** possible, à traiter en partie B |

**Les deux outils trouvent-ils les mêmes choses ? Non.**

| | gitleaks | bandit (B105) |
|---|---|---|
| Ce qu'il analyse | **Tout l'historique Git**, tous types de fichiers | Le **code Python actuel** uniquement |
| Comment il détecte | Expressions régulières (formats connus : AWS, GitHub…) + **entropie** (chaîne d'apparence aléatoire) | Analyse de la structure du code : une **chaîne littérale** affectée à une variable dont le **nom** évoque un secret (`password`, `secret`, `token`…) |
| `SECRET_KEY` (ligne 8) | ❌ entropie trop faible | ✅ le nom contient `SECRET` |
| `STORAGE_ACCESS_KEY_ID` (ligne 9) | ❌ format AWS non respecté | ❌ le nom ne contient aucun mot-clé surveillé |
| `STORAGE_SECRET_ACCESS_KEY` (ligne 10) | ✅ valeur aléatoire | ✅ le nom contient `SECRET` |
| Après correction du code | ✅ trouve **encore** le secret dans l'ancien commit | ❌ ne voit plus rien (il ne lit pas l'historique) |

Les deux approches sont **complémentaires** : gitleaks regarde la **valeur** (et l'historique), bandit regarde le **nom** de la variable dans le code. Et aucun des deux n'a trouvé `STORAGE_ACCESS_KEY_ID` : un outil ne remplace pas la relecture humaine (règle R2).

---

### Étape 2 · Procédure de remédiation (si ces secrets étaient réels)

Le dépôt est **public** : il faut considérer les secrets comme **déjà compromis**. La priorité n'est pas de les cacher, mais de les rendre **inutilisables**.

| Ordre | Action | Pourquoi dans cet ordre |
|---|---|---|
| **1. Révoquer** (dans l'heure, au plus tard 24 h selon R1) | Désactiver la clé de stockage chez le fournisseur ; changer la `SECRET_KEY` (toutes les sessions signées avec l'ancienne deviennent invalides) | Tant que le secret est valide, n'importe qui peut s'en servir. Tout le reste peut attendre, pas ça |
| **2. Remplacer** | Générer de nouveaux secrets, les stocker **uniquement** dans le gestionnaire de secrets (secrets d'environnement GitHub), redéployer | Rétablir le service avec des secrets propres |
| **3. Prévenir** | Le **RSSI** (obligatoire, R1 et R8) ; le responsable technique et l'équipe ; le **fournisseur** du stockage si besoin ; le **DPO** si des données personnelles ont pu être lues | Traçabilité, décision sur la suite, obligations légales éventuelles |
| **4. Enquêter** | Lire les **journaux d'accès** du stockage depuis le 30/11 (date du commit) : adresses IP inconnues, volumes inhabituels, fichiers lus ou modifiés ; regarder la facturation ; chercher des sessions anormales dans les journaux de l'application | Savoir si le secret a été **utilisé**, et pas seulement exposé |
| **5. Corriger** | Retirer les secrets du code (étape 3) | Supprimer la cause |
| **6. Empêcher que ça recommence** | gitleaks en CI et en pre-commit, *push protection* GitHub (étape 4) | Bloquer la prochaine fuite **avant** qu'elle n'arrive sur GitHub |

**Faut-il réécrire l'historique Git ?**

| | |
|---|---|
| **Avantages** | Le secret disparaît du dépôt ; la règle R1 (« ni dans l'historique ») est respectée sans exception ; gitleaks redevient propre sans fichier d'exclusion |
| **Risques** | Il faut un **push forcé sur `main`**, interdit par notre ruleset (il faudrait le désactiver temporairement) ; **tous les identifiants de commits changent** après le commit réécrit : les tags `v1.0.0` à `v1.2.0`, les releases, les tags d'image `sha-…` et les liens des PR ne correspondent plus ; tous les membres de l'équipe doivent recloner |
| **Ce que ça ne résout pas** | Le secret a **déjà été publié** : il peut être dans des clones, des forks, des caches, des archives ; GitHub garde les anciens commits accessibles par leur identifiant tant qu'on ne demande pas une purge au support. **Réécrire l'historique ne remplace jamais la révocation** |

**Décision** : on **ne réécrit pas** l'historique. Le secret est révoqué, il n'a donc plus de valeur, alors que la réécriture casserait les versions, les images et la traçabilité. L'exception est **documentée** dans `.gitleaksignore` (empreinte et date de révocation) et devrait être validée par le RSSI comme **dérogation** (R8, 30 jours maximum). Si le RSSI l'exigeait malgré tout, on utiliserait `git filter-repo` de façon coordonnée avec l'équipe, puis on demanderait la purge des caches au support GitHub.

---

### Étape 3 · Externaliser les secrets

| Fichier | Avant | Après |
|---|---|---|
| `app/config.py` | Valeurs écrites en dur | `os.environ.get("SECRET_KEY", "")`, `os.environ.get("STORAGE_ACCESS_KEY_ID", "")`, `os.environ.get("STORAGE_SECRET_ACCESS_KEY", "")` |
| `scripts/deploy.sh` | `docker run ... "${IMAGE}"` | `docker run ... -e SECRET_KEY ...` : transmet la variable du job au conteneur **sans écrire sa valeur** dans la commande |
| `cd.yml` et `rollback.yml` (étape de déploiement en production) | — | `env: SECRET_KEY: ${{ secrets.SECRET_KEY }}` |
| GitHub | — | Secret **`SECRET_KEY`** ajouté dans *Settings › Environments › production* |

Le secret est rangé dans l'environnement **`production`** : seul un job qui déclare `environment: production`, donc **après approbation**, peut le lire. GitHub le masque automatiquement (`***`) dans les journaux. Les tests passent toujours (**9 passed**).

Lors du premier déploiement après la fusion, la variable apparaît bien dans le job, mais **sa valeur est masquée** (`SECRET_KEY: ***`) :

![SECRET_KEY masqué dans les journaux](captures/j3-etape3-secret-masque.png)

**Vérification** : bandit ne signale plus aucun **B105** (`Low: 0`). Restent les 3 alertes de sévérité moyenne (B104, B608, B506), qui ne concernent pas les secrets et seront traitées en partie B.

![bandit après correction](captures/j3-etape3-bandit-apres.png)

---

### Étape 4 · gitleaks en CI et en pre-commit

**Le workflow `security.yml`** lance gitleaks sur chaque PR, sur chaque push sur `main` et à la demande (`workflow_dispatch`). `fetch-depth: 0` récupère tout l'historique, et pas seulement le dernier commit.

**Le job échoue-t-il alors que les secrets ont été retirés ? Oui, sur un scan complet.** Retirer le secret du code ajoute un **nouveau** commit, mais **l'ancien commit `3882f8d` existe toujours** dans l'historique, avec la valeur en clair. gitleaks lit l'historique : il trouve donc toujours la fuite. C'est exactement la situation d'un vrai incident : corriger le code ne fait pas disparaître le secret.

Comme le secret est **révoqué**, on documente l'exception dans **`.gitleaksignore`**, avec son empreinte (champ *Fingerprint*) et la date de révocation :

```
# STORAGE_SECRET_ACCESS_KEY (app/config.py, import initial du 30/11/2026)
# Révoquée le 02/12/2026, valeur retirée du code et remplacée par une variable d'environnement
3882f8d5e6a1e33785a11cb367f520ede142c27e:app/config.py:generic-api-key:10
```

L'empreinte désigne **ce secret précis, dans ce commit précis** : un nouveau secret ajouté ailleurs serait toujours détecté.

**Vérification** : avec le `.gitleaksignore`, gitleaks analyse toujours les **30 commits**, mais ne signale plus le secret révoqué (`no leaks found`) :

![gitleaks après correction](captures/j3-etape4-gitleaks-apres.png)

**Le scan complet en CI a trouvé un 2e secret.** Sur les PR et les push, gitleaks-action n'analyse que les **nouveaux commits** : le job était vert. Lancé à la main (`workflow_dispatch`), il analyse **tout l'historique**… et a **échoué** :

![Scan complet en CI : secret AWS détecté](captures/j3-etape4-gitleaks-ci-echec.png)

| | gitleaks en local | gitleaks-action en CI |
|---|---|---|
| Version | 8.30.1 (installée avec winget) | Version téléchargée **par défaut** par l'action, différente |
| `AKIAZ7VINCITASKS0001` (ligne 9) | Non détecté | **Détecté** (`aws-access-token`) |
| Résultat | `no leaks found` | **Échec** : empreinte absente de `.gitleaksignore` |

Deux enseignements :
1. **Deux versions d'un même outil n'appliquent pas les mêmes règles.** Il faut figer la version utilisée par la CI (`GITLEAKS_VERSION: 8.30.1` dans `security.yml`), comme on fige les actions par SHA : le résultat devient **reproductible**, identique en local et en CI.
2. Le **scan complet de l'historique** a joué son rôle : il a trouvé un secret que l'analyse locale avait raté. Cet identifiant de clé avait été classé « vrai secret » dès l'étape 1, et révoqué avec la clé secrète : son empreinte (`3882f8d…:app/config.py:aws-access-token:9`) est ajoutée à `.gitleaksignore`, avec le même commentaire de révocation.

**Les deux corrections appliquées :**

**1. Figer la version de gitleaks dans la CI** (`security.yml`) :

![Version de gitleaks figée dans security.yml](captures/j3-etape4-security-yml-version.png)

| Sans `GITLEAKS_VERSION` | Avec `GITLEAKS_VERSION: 8.30.1` |
|---|---|
| L'action télécharge **sa** version par défaut, qui peut changer d'une version de l'action à l'autre | La CI utilise **exactement** la même version que le poste du développeur |
| Le même code peut être vert en local et rouge en CI (ou l'inverse) : on ne sait plus quel résultat croire | **Même code = même résultat**, partout : un développeur peut reproduire en local ce que la CI a trouvé |
| Une mise à jour silencieuse des règles peut faire échouer le pipeline du jour au lendemain, sans modification du code | Le changement de version devient **volontaire et tracé** : Dependabot proposera la mise à jour dans une PR, qu'on relira et testera |

C'est le même principe que l'épinglage des actions par SHA (étape 5) et que le déploiement par digest (Jour 2) : **un contrôle de sécurité doit être reproductible**, sinon on ne peut pas s'appuyer sur lui pour prouver la conformité lors d'un audit.

> Figer la version a aussi un coût : on ne profite pas automatiquement des **nouvelles règles** de détection. C'est un choix assumé : les mises à jour de l'outil passent par une PR, ce qui permet de voir **ce qu'elles changent** (nouveaux secrets trouvés ou fausses alertes) avant de les adopter.

**2. Documenter le 2e secret révoqué** dans `.gitleaksignore` :

![Les deux secrets révoqués dans .gitleaksignore](captures/j3-etape4-gitleaksignore.png)

Chaque ligne d'empreinte est précédée d'un **commentaire** : quel secret, d'où il vient, **quand il a été révoqué** et pourquoi il est ignoré. Ce fichier sert de **registre des dérogations** (règle R8) : un auditeur peut vérifier que chaque secret ignoré a bien été traité, et qu'aucun secret n'est ignoré « pour faire passer la CI ».

L'empreinte reste volontairement **précise** (commit, fichier, règle, ligne) : la même clé copiée dans un autre fichier ou un nouveau commit serait **toujours détectée**. Ignorer toute la règle `aws-access-token` ou tout le fichier `app/config.py` aurait été plus simple, mais aurait aveuglé l'outil pour l'avenir.

**Vérification en CI** : le scan complet de l'historique a été relancé à la main sur la branche de correction. L'exécution **#17** (`fix/gitleaks-ci`, avec la version figée et le `.gitleaksignore` complété) est **verte**, alors que le même scan lancé sur `main` avant la correction (**#15**) était rouge :

![Scan complet : rouge avant la correction (#15), vert après (#17)](captures/j3-etape4-gitleaks-ci-ok.png)

| Exécution | Branche | Déclencheur | Résultat |
|---|---|---|---|
| #15 | `main` (avant correction) | Manuel, historique complet | ❌ clé AWS détectée |
| #16 | `fix/gitleaks-ci` | PR #30, nouveaux commits seulement | ✅ |
| #17 | `fix/gitleaks-ci` (après correction) | Manuel, historique complet | ✅ les 2 secrets révoqués sont ignorés, rien d'autre n'est trouvé |

**Hook pre-commit** : `.pre-commit-config.yaml` déclare le hook `gitleaks-system` (il utilise le gitleaks installé sur le poste). Après `pre-commit install`, gitleaks analyse **les fichiers préparés pour le commit (`git add`) avant qu'il soit créé**. Test : un faux jeton GitHub (`ghp_` suivi de 36 caractères) → **commit refusé**, la valeur est masquée dans la sortie (`--redact`) :

![Commit refusé par le hook gitleaks](captures/j3-etape4-precommit-refus.png)

**Ce que le test a révélé** : il a fallu trois essais pour obtenir ce refus, et chaque échec apprend quelque chose.

| Essai | Résultat | Cause | Leçon |
|---|---|---|---|
| 1. Jeton `ghp_aBcDeFgHiJkLmNoPqRsTuVwXyZ0123456789` | Commit **accepté** | Valeur trop régulière (alphabet puis chiffres), écartée par gitleaks pour limiter les fausses alertes | Comme pour `SECRET_KEY`, un outil de détection a des **angles morts** |
| 2. Jeton d'apparence aléatoire | Commit **accepté**, alors que `gitleaks dir test-secret.txt` le détectait | La définition officielle du hook `gitleaks-system` n'a pas `pass_filenames: false` : pre-commit ajoutait le nom du fichier à la commande, et gitleaks le prenait pour **le chemin du dépôt à analyser**. Il n'analysait donc rien et affichait *Passed* | **Un contrôle mal configuré donne une fausse impression de sécurité** |
| 3. Avec `pass_filenames: false` | Commit **refusé** ✅ | Le hook analyse enfin les fichiers préparés | Il faut toujours **vérifier qu'un contrôle bloque vraiment**, comme le ruleset au Jour 1 |

La correction est documentée dans `.pre-commit-config.yaml`, avec un commentaire qui explique pourquoi l'option est indispensable.

| Contrôle | Quand | Peut être contourné ? | Rôle |
|---|---|---|---|
| Hook pre-commit | Sur le poste, **avant** le commit | Oui (`--no-verify`, hook non installé) | Retour immédiat, le secret ne quitte jamais le poste |
| Job `Secrets (gitleaks)` | Sur GitHub, à chaque PR | Non, s'il devient un check obligatoire | Filet de sécurité commun à toute l'équipe |
| *Push protection* GitHub | Au moment du `git push` | Seulement avec une justification tracée | Bloque les formats de secrets connus des fournisseurs |

**Secret Protection et Push protection** activés sur le dépôt (*Settings › Advanced Security*) : GitHub surveille en continu le dépôt et **bloque tout push** contenant un secret d'un format connu. Pour un dépôt public, GitHub prévient aussi automatiquement le fournisseur du secret (par exemple GitHub lui-même pour un jeton `ghp_`), qui peut le révoquer.

![Secret Protection et Push protection activés](captures/j3-etape4-secret-protection.png)

L'option **Push protection for yourself** est aussi activée au niveau du compte : elle protège tous mes dépôts publics, y compris ceux où l'option du dépôt n'est pas activée.

---

### Étape 5 · Durcir les workflows

| Mesure | Appliquée à | Pourquoi |
|---|---|---|
| `permissions: {}` au niveau du workflow, droits ajoutés job par job | `ci.yml`, `cd.yml`, `rollback.yml`, `release-please.yml`, `security.yml` | Un job qui n'a pas besoin d'un droit ne l'a pas (R7) : `ci.yml` donnait auparavant `contents: read` à tous ses jobs par défaut |
| `persist-credentials: false` sur `actions/checkout` | Tous les jobs (aucun ne pousse de code) | Sinon le jeton reste écrit dans `.git/config` pendant tout le job, à la portée de n'importe quelle étape ou dépendance |
| Actions **épinglées par SHA** de commit complet, version en commentaire | **Toutes** les actions (pas seulement checkout et setup-python) | Un tag comme `v4` peut être **déplacé** vers un code malveillant si le dépôt de l'action est compromis ; un SHA est immuable, comme un digest d'image |
| Aucune expression `${{ ... }}` directement dans un `run:` | Tous les workflows | Les valeurs passent par des variables d'environnement (`env:`) : une valeur contrôlée par un attaquant (titre de PR, nom de branche…) ne peut pas être interprétée comme une commande shell (**injection de script**) |

**Actions épinglées** :

| Action | SHA | Version |
|---|---|---|
| `actions/checkout` | `11d5960a326750d5838078e36cf38b85af677262` | v4.4.0 |
| `actions/setup-python` | `a26af69be951a213d495a4c3e4e4022e16d87065` | v5.6.0 |
| `actions/upload-artifact` | `ea165f8d65b6e75b540449e92b4886f43607fa02` | v4.6.2 |
| `docker/setup-buildx-action` | `8d2750c68a42422c14e847fe6c8ac0403b4cbd6f` | v3.12.0 |
| `docker/login-action` | `c94ce9fb468520275223c153574b00df6fe4bcc9` | v3.7.0 |
| `docker/metadata-action` | `c299e40c65443455700f0fdfc63efafe5b349051` | v5.10.0 |
| `docker/build-push-action` | `10e90e3645eae34f1e60eeb005ba3a3d33f178e8` | v6.19.2 |
| `gitleaks/gitleaks-action` | `ff98106e4c7b2bc287b24eaf42907196329070c7` | v2.3.9 |
| `googleapis/release-please-action` | `5c625bfb5d1ff62eadeeb3772007f7f66fdcf071` | v4.4.1 |

**Expressions retirées des `run:`** : dans `cd.yml`, la référence de l'image (`steps.build.outputs.digest`) et les sorties `needs.image.outputs.*` passaient directement dans les commandes ; elles passent maintenant par `env:`. Les seules données venant de l'événement (`github.event.head_commit.author.name`, l'entrée `version` du rollback) étaient déjà dans `env:`.

Les épinglages par SHA seraient pénibles à mettre à jour à la main : c'est **Dependabot** qui proposera les nouvelles versions (étape 6), en mettant à jour le SHA et le commentaire.

---

### Étape 6 · Dependabot

`.github/dependabot.yml` surveille **chaque semaine** trois écosystèmes :

| Écosystème | Fichier surveillé | Préfixe des commits |
|---|---|---|
| `pip` | `requirements.txt`, `requirements-dev.txt` | `chore(deps)` |
| `github-actions` | Les workflows (actions épinglées par SHA) | `ci(deps)` |
| `docker` | L'image de base du `Dockerfile` (`python:3.12-slim`) | `chore(deps)` |

Les préfixes sont **conventionnels** : release-please ne créera pas de nouvelle version pour une simple mise à jour de dépendance. Chaque PR de Dependabot passe par la même chaîne que les autres (CI, gitleaks, revue) : elle n'est **pas fusionnée automatiquement**.

![PR ouvertes par Dependabot](captures/j3-etape6-dependabot.png)

**Ce qu'a proposé Dependabot** (11 PR, aucune fusionnée) :

| Type | Mises à jour proposées | Remarque |
|---|---|---|
| `pip` | flask 3.0.3 → 3.1.3, gunicorn 22.0.0 → 27.0.1, requests 2.31.0 → 2.34.2, pytest 8.3.3 → 9.2.0, ruff 0.7.4 → 0.17.6 | La PR **flask échoue en CI** (2/3) : une mise à jour peut casser l'application, d'où l'intérêt de la CI avant toute fusion |
| `github-actions` | checkout 4 → 7, setup-python 5 → 7, build-push-action 6 → 7, login-action 3 → 4, gitleaks-action 2 → 3 | Dependabot met à jour **le SHA et le commentaire de version** : l'épinglage par SHA reste maintenable |
| `docker` | `python:3.12-slim` → `3.15-slim` | Changement de version de Python : à tester avec la matrice de la CI |

La plupart sont des **changements de version majeure**, qui peuvent introduire des incompatibilités : chacune doit être relue et testée avant fusion. Les titres utilisent bien les préfixes configurés (`chore(deps)`, `ci(deps)`) : release-please ne crée pas de version pour elles.

**Les alertes ⚠️ dans l'onglet Dependabot** (*Insights › Dependency graph › Dependabot*) : deux écosystèmes affichent un triangle rouge.

![Alertes Dependabot sur requirements-dev.txt et cd.yml](captures/j3-etape6-dependabot-alertes.png)

Le détail des tâches (*Recent update jobs*) donne la cause : **« Dependabot cannot open any more pull requests »**.

![Dependabot a atteint la limite de PR ouvertes](captures/j3-etape6-dependabot-limite.png)

| Écosystème | PR ouvertes | Alerte | Explication |
|---|---|---|---|
| `pip` (`requirements-dev.txt`) | 5 (flask, gunicorn, requests, pytest, ruff) | ⚠️ | Limite atteinte : d'autres mises à jour attendent |
| `github-actions` (`cd.yml`) | 5 (checkout, setup-python, build-push-action, login-action, gitleaks-action) | ⚠️ | Limite atteinte : metadata-action, setup-buildx-action, upload-artifact, release-please-action… attendent |
| `docker` (`Dockerfile`) | 1 (`python:3.15-slim`) | ✅ | Sous la limite |

Ce n'est **pas une erreur de configuration** : par défaut, Dependabot n'ouvre pas plus de **5 PR à la fois par écosystème** (`open-pull-requests-limit`), pour ne pas submerger l'équipe de revues. Dès qu'une PR est fusionnée ou fermée, il ouvre la suivante.

**Choix** : on garde la limite par défaut. Monter à 10 ou 20 PR ouvertes ferait plus de mises à jour **visibles**, mais pas plus de mises à jour **traitées** : chacune doit être relue et testée (R2). La vraie solution est de **traiter le stock** de PR existantes (partie B), en commençant par celles qui corrigent des vulnérabilités (R3).

### Étape 7 · Pipeline de sécurité complet (`security.yml`)

`security.yml` contient maintenant **5 jobs indépendants qui tournent en parallèle** : un échec dans l'un n'empêche pas les autres de s'exécuter. On obtient donc la liste complète des problèmes en un seul passage.

**Déclencheurs**

| Déclencheur | Quand | Pourquoi |
|---|---|---|
| `push` sur `main` | Après chaque fusion | Vérifier l'état réel de la branche livrée |
| `pull_request` vers `main` | À chaque PR | Bloquer un problème **avant** qu'il n'arrive sur `main` (R4) |
| `schedule` `0 6 * * 1` | Chaque lundi à 6 h UTC | Une CVE peut être publiée sur une dépendance **sans que personne ne touche au code** : l'analyse hebdomadaire la détecte (R3) |
| `workflow_dispatch` | À la demande | Relancer une analyse à la main (étape 8, audit…) |

**Les 5 jobs**

| Job (nom du check) | Outil (version épinglée) | Ce qu'il analyse | Seuil | Bloquant | Règle PSSI |
|---|---|---|---|---|---|
| `Secrets (gitleaks)` | gitleaks 8.30.1 | Secrets dans le code **et tout l'historique** | Tout secret non justifié | ✅ | R1, R4, R8 |
| `SAST (Semgrep)` | Semgrep 1.187.0 (conteneur) | Code source : règles `p/python` et `p/owasp-top-ten` | — | ❌ rapport SARIF envoyé dans *Security › Code scanning* | R4 |
| `Bandit` | bandit 1.9.4 | Code Python (`app/`, `wsgi.py`) | Sévérité **moyenne** ou plus | ✅ | R4 |
| `SCA (pip-audit + Trivy)` | pip-audit 2.10.1 + Trivy 0.69.3 (`fs`) | Dépendances déclarées (`requirements.txt`) et fichiers du dépôt | `HIGH`, `CRITICAL`, avec correctif disponible | ✅ | R3 |
| `Image (Trivy + SBOM)` | Trivy 0.69.3 (`image`) | Image Docker construite (paquets Debian + paquets Python) ; **SBOM CycloneDX** conservé 90 jours | `HIGH`, `CRITICAL`, avec correctif disponible | ✅ | R5, R6, R10 |

**Choix de conception**

- **Semgrep non bloquant** : c'est demandé par le TP. Semgrep produit davantage de faux positifs ; ses alertes sont triées dans l'onglet *Code scanning* (on peut les marquer « faux positif » ou « utilisé dans les tests »), alors que bandit, plus ciblé, sert de **barrière**.
- **`ignore-unfixed: true`** : une CVE sans correctif publié ne bloque pas le pipeline, puisque l'équipe ne peut rien y faire (pas de version corrigée à installer). Elle reste visible, mais on évite un pipeline rouge en permanence.
- **`if: success() || failure()`** sur l'envoi SARIF et sur l'étape Trivy du job SCA : même si l'étape précédente échoue (Semgrep trouve quelque chose, pip-audit trouve une CVE), l'étape suivante s'exécute quand même. On obtient **les deux rapports** au lieu de s'arrêter au premier.
- **Moindre privilège (R7)** : chaque job n'a que les droits nécessaires. Seul `SAST` reçoit `security-events: write`, pour publier le SARIF ; tous les autres sont en lecture seule.
- **SBOM** (*Software Bill of Materials*) : la liste exhaustive de tout ce que contient l'image (paquets Debian, bibliothèques Python, versions). Si une faille est publiée dans 6 mois, on saura **immédiatement** si une version livrée est concernée, sans reconstruire l'image (R6).

**Pourquoi Trivy est épinglé sur `v0.35.0` (action) et `v0.69.3` (binaire)**

En **mars 2026**, l'action `aquasecurity/trivy-action` a été victime d'une **attaque de la chaîne d'approvisionnement** : des étiquettes de version existantes ont été déplacées vers du code malveillant. Un workflow qui utilisait `@v0.x` ou `@master` exécutait donc, sans le savoir, un code différent de celui qui avait été relu. C'est exactement le risque que couvre **R7** :

- l'action est épinglée **par SHA** (`57a97c7…`, correspondant à `v0.35.0`, version publiée après l'incident) : un SHA désigne un contenu précis et **ne peut pas être déplacé** ;
- la version du **binaire** Trivy est fixée explicitement (`version: v0.69.3`), au lieu de laisser l'action télécharger « la dernière ». Le journal le confirme : `found version: 0.69.3`.

Trivy signale dans le journal qu'une version plus récente existe (0.77.0) : on ne la prend **pas automatiquement**. Une montée de version passera par une PR Dependabot relue (R2, R3).

### Étape 8 · Exécution sur le code actuel : le pipeline échoue (attendu)

Résultat sur la PR #33 : **3 checks en échec** (Bandit, SCA, Image), comme le demande le TP. Les checks existants (lint, tests, gitleaks) restent verts.

![Checks de la PR #33 : Bandit, Image et SCA en échec](captures/j3-etape7-checks-pr.png)

#### Bandit : 3 failles dans le code

![Sortie du job Bandit](captures/j3-etape7-bandit.png)

#### pip-audit : dépendances vulnérables

pip-audit annonce 25 lignes, mais chaque identifiant apparaît en double (une fois par source d'avis de sécurité). Après dédoublonnage : **14 vulnérabilités distinctes dans 4 paquets**.

![Sortie de pip-audit](captures/j3-etape7-pip-audit.png)

#### Trivy (image) : une CVE dans un paquet Debian

![Sortie de Trivy sur l'image](captures/j3-etape7-trivy-image.png)

#### Trivy (fs) : aucune vulnérabilité HIGH ou CRITICAL dans le dépôt

![Sortie de Trivy sur les fichiers du dépôt](captures/j3-etape7-trivy-fs.png)

L'étape est **verte** alors que pip-audit, sur le même `requirements.txt`, est rouge. Ce n'est pas une contradiction : Trivy ne retient que les failles `HIGH` et `CRITICAL` avec correctif, et aucune des 14 failles des dépendances n'atteint ce niveau. Le job SCA échoue quand même, à cause de pip-audit : les deux contrôles se complètent (pip-audit = exhaustif, Trivy = filtre par gravité).

#### Semgrep : rapport dans *Security › Code scanning*

Le job `SAST (Semgrep)` est **vert** : c'est normal, il n'est pas bloquant. Ses résultats sont envoyés au format SARIF dans l'onglet *Security › Code scanning*.

Piège rencontré : avec le filtre par défaut `is:open branch:main`, l'onglet affiche *« This branch hasn't been scanned yet »*, car l'analyse a tourné sur la branche de la PR (`refs/pull/33/merge`) et pas encore sur `main`. Avec le filtre **`is:open pr:33`**, les alertes apparaissent :

![Alertes Semgrep dans Security › Code scanning (filtre pr:33)](captures/j3-etape7-semgrep-code-scanning.png)

**6 alertes** : Semgrep retrouve **les 3 failles déjà détectées par bandit** (deux outils indépendants qui convergent, c'est un signal fort), et ajoute **3 avertissements sur `dependabot.yml`** que bandit ne pouvait pas voir, puisqu'il n'analyse que le Python.

L'avertissement `dependabot-missing-cooldown` concerne la **chaîne d'approvisionnement** (R3, R7) : sans option `cooldown`, Dependabot propose une nouvelle version **le jour même de sa publication**. Or une version compromise (comme l'incident trivy-action de mars 2026) est en général détectée et retirée dans les jours qui suivent. Un délai de quelques jours avant de proposer une mise à jour réduit ce risque.

#### Tableau des problèmes détectés

| # | Outil | Règle / CVE | Fichier : ligne | Sévérité | Description | Correction prévue (partie C) |
|---|---|---|---|---|---|---|
| 1 | Bandit | **B104** (CWE-605) | `wsgi.py:6` | Moyenne | L'application écoute sur **toutes les interfaces** (`0.0.0.0`), avec en plus `debug=True` (le débogueur Werkzeug permet d'exécuter du code à distance) | Lire l'hôte depuis une variable d'environnement, retirer `debug=True` |
| 2 | Bandit | **B608** (CWE-89) | `app/routes.py:71` | Moyenne | **Injection SQL** : la saisie `q` est concaténée dans la requête `LIKE` | Requête **paramétrée** (`?`) |
| 3 | Bandit | **B506** (CWE-20) | `app/routes.py:79` | Moyenne | `yaml.load` avec `yaml.Loader` peut **instancier des objets Python arbitraires** depuis le YAML envoyé (exécution de code) | `yaml.safe_load` |
| 4 | pip-audit | PYSEC-2026-2151 | `requirements.txt` (flask 3.0.3) | — ¹ | 1 vulnérabilité | flask ≥ **3.1.3** |
| 5 | pip-audit | PYSEC-2026-1860, -2044, -2045, -2046, -2320, -3417, -4312 | `requirements.txt` (werkzeug 3.0.3) | — ¹ | 7 vulnérabilités | werkzeug ≥ **3.1.9** |
| 6 | pip-audit | PYSEC-2026-1471, -1472, -1475 | `requirements.txt` (jinja2 3.1.4) | — ¹ | 3 vulnérabilités | jinja2 ≥ **3.1.6** |
| 7 | pip-audit | PYSEC-2026-1872, -1873, -2275 | `requirements.txt` (requests 2.31.0) | — ¹ | 3 vulnérabilités | requests ≥ **2.33.0** |
| — | Trivy (fs) | — | `requirements.txt` | — | Aucune faille `HIGH`/`CRITICAL` avec correctif : étape verte | — |
| 8 | Trivy (image) | **CVE-2026-124851** | Image, paquet Debian `libzstd1` 1.5.7+dfsg-1 | **HIGH** | Fuite d'informations par un tampon non initialisé dans zstd | Mettre à jour les paquets de l'image (`1.5.7+dfsg-1+deb13u1`) ou une image de base plus récente |
| 9 | Semgrep | `python.lang.security.deserialization.avoid-pyyaml-load` | `app/routes.py:79` | Error | Même faille que B506 (bandit) | `yaml.safe_load` |
| 10 | Semgrep | `python.flask.security.injection.tainted-sql-string` | `app/routes.py:71` | Error | Même faille que B608 : Semgrep suit la donnée de la requête HTTP jusqu'au SQL | Requête paramétrée |
| 11 | Semgrep | `python.flask.security.audit.app-run-param-config.avoid_app_run_with_bad_host` | `wsgi.py:6` | Warning | Même faille que B104 | Hôte configurable, sans `debug=True` |
| 12 | Semgrep | `package_managers.dependabot.dependabot-missing-cooldown` (×3) | `.github/dependabot.yml:14, 22, 30` | Warning | Pas de délai avant de proposer une version toute neuve (une par écosystème : pip, github-actions, docker) | Ajouter `cooldown` (ex. `default-days: 7`) |

¹ *pip-audit n'affiche pas de sévérité : il remonte **toutes** les vulnérabilités connues et échoue dès qu'il en trouve une. Trivy, lui, filtre sur `HIGH`/`CRITICAL`. C'est pourquoi les mêmes versions de flask, werkzeug, jinja2 et requests apparaissent en « 0 » dans le scan de l'image : leurs failles sont de sévérité inférieure à `HIGH`. Les deux outils sont complémentaires.*

**Bilan** : 3 failles dans le code (confirmées par bandit **et** Semgrep), 14 vulnérabilités dans 4 dépendances, 1 CVE dans l'image et 3 avertissements de configuration Dependabot. Ces problèmes ne venaient pas d'être introduits : ils étaient déjà là, **le pipeline ne les voyait simplement pas**. C'est précisément le rôle de cette partie.

**Lien avec les PR Dependabot** : la PR Dependabot flask 3.0.3 → 3.1.3 (étape 6) corrige le point 4. Mais Dependabot ne propose pas werkzeug ni jinja2, qui sont des dépendances **indirectes** épinglées à la main dans `requirements.txt` : seul pip-audit les signale. Les traiter fait partie de la partie C.

#### Rendre les nouveaux checks obligatoires

Après la fusion de la PR #33, `Bandit`, `SCA (pip-audit + Trivy)` et `Image (Trivy + SBOM)` ont été ajoutés aux checks obligatoires du ruleset de `main`. Le ruleset exige maintenant **7 checks** :

| Check obligatoire | Workflow | Depuis | Règle PSSI |
|---|---|---|---|
| `Lint (ruff)` | `ci.yml` | Jour 1 | R2 |
| `Tests (Python 3.11)` | `ci.yml` | Jour 1 | R2 |
| `Tests (Python 3.12)` | `ci.yml` | Jour 1 | R2 |
| `Secrets (gitleaks)` | `security.yml` | Jour 3, partie A | R1, R4 |
| `Bandit` | `security.yml` | **Jour 3, partie B** | R4 |
| `SCA (pip-audit + Trivy)` | `security.yml` | **Jour 3, partie B** | R3 |
| `Image (Trivy + SBOM)` | `security.yml` | **Jour 3, partie B** | R5 |

`SAST (Semgrep)` n'est volontairement **pas** obligatoire : le TP le demande non bloquant, ses alertes se trient dans *Code scanning*. Les trois failles qu'il signale sont de toute façon bloquées par `Bandit`.

![Les 7 checks obligatoires du ruleset de main](captures/j3-etape8-checks-obligatoires.png)

#### Exécution manuelle sur `main` : le pipeline échoue (résultat attendu)

Lancement à la main (*Actions › Sécurité › Run workflow*, déclencheur `workflow_dispatch`) sur `main`, au commit `a1c7708` (fusion de la PR #33). Run **#39** : statut **Failure** en 46 s.

![Run #39 sur main : Bandit, SCA et Image en échec](captures/j3-etape8-run-main-echec.png)

| Job | Résultat | Pourquoi | Bloque une PR ? |
|---|---|---|---|
| `Secrets (gitleaks)` | ✅ Succès | Aucun secret actif : les secrets d'origine ont été retirés (partie A), les anciens sont justifiés dans `.gitleaksignore` | Oui, s'il échouait |
| `SAST (Semgrep)` | ✅ Succès | Semgrep **trouve** 6 alertes, mais le job ne fait que les envoyer dans *Code scanning* : il n'est jamais rouge | Non (rapport) |
| `Bandit` | ❌ Échec | 3 failles de sévérité moyenne : B104, B608, B506 | **Oui** |
| `SCA (pip-audit + Trivy)` | ❌ Échec | pip-audit : 14 vulnérabilités dans flask, werkzeug, jinja2, requests | **Oui** |
| `Image (Trivy + SBOM)` | ❌ Échec | CVE-2026-124851 (`HIGH`) dans `libzstd1` | **Oui** |

**Artefacts : 2.** Le SBOM (`sbom-cyclonedx`) est bien produit, **même si le scan de l'image échoue** : l'inventaire de ce qui a été construit existe pour chaque exécution (R6).

**Pourquoi c'est le bon résultat** : le TP demande que le workflow échoue sur le code actuel. Un pipeline de sécurité qui serait vert sur un code contenant une injection SQL ne servirait à rien. Ici, il fait exactement son travail : il **refuse** ce qui ne respecte pas la PSSI.

**Conséquence** : `main` est maintenant **protégée par 7 barrières**. Tant que les 3 jobs sont rouges, **aucune PR ne peut être fusionnée**, même approuvée, même si elle ne touche que la documentation. C'est voulu : la prochaine PR fusionnée sera obligatoirement celle qui corrige les failles (partie C).

**Preuve** : la PR `docs/rapport-etape8`, qui ne modifie **que le rapport**, est approuvée mais **ne peut pas être fusionnée** : les 3 checks rouges portent désormais le badge *Required*, le bouton *Merge pull request* est grisé et GitHub affiche *« Merging is blocked due to failing merge requirements »*.

![PR de documentation bloquée par les checks de sécurité obligatoires](captures/j3-etape8-pr-rapport-bloquee.png)

| | PR #33 (avant de rendre les checks obligatoires) | PR `docs/rapport-etape8` (après) |
|---|---|---|
| Bandit, SCA, Image | ❌ rouges | ❌ rouges |
| Badge *Required* sur ces checks | Non | **Oui** |
| Approbation | ✅ | ✅ |
| Bouton *Merge pull request* | Cliquable | **Grisé** |
| Fusion possible | Oui | **Non** |

Mêmes checks rouges, même approbation : la seule différence est le ruleset. C'est lui qui transforme un rapport d'analyse en **barrière**.

| Avant la partie B | Après la partie B |
|---|---|
| Une injection SQL pouvait être fusionnée si le lint et les tests passaient | Bloquée par `Bandit` |
| Une dépendance vulnérable passait inaperçue | Bloquée par `SCA` |
| Une image avec une CVE `HIGH` pouvait être livrée | Bloquée par `Image` |
| Aucun inventaire de l'image | SBOM conservé 90 jours à chaque exécution |
| Une CVE publiée un week-end n'était vue qu'au prochain commit | Analyse automatique **chaque lundi** |

#### Difficulté rencontrée : l'ordre « fusionner, puis rendre obligatoire »

Les 3 nouveaux checks ont d'abord été rendus obligatoires **avant** la fusion de la PR #33. Résultat : la PR qui **ajoutait** le pipeline était bloquée par ce même pipeline (ses 3 jobs étaient rouges, comme prévu).

| # | Action | Effet |
|---|---|---|
| 1 | Ajout de `Bandit`, `SCA`, `Image` aux checks obligatoires | La PR #33 devient **non fusionnable** |
| 2 | *Run workflow* sur `main` (run #37) | Un seul job (`Secrets`) : `main` contenait encore **l'ancien** `security.yml`, la PR n'étant pas fusionnée |
| 3 | Retrait temporaire des 3 checks du ruleset | La PR #33 redevient fusionnable (les checks rouges sont seulement informatifs) |
| 4 | Fusion de la PR #33 | `main` contient le nouveau `security.yml` |
| 5 | Remise des 3 checks obligatoires | Barrière active |
| 6 | *Run workflow* sur `main` (run #39) | 5 jobs, 3 en échec : résultat attendu ✅ |

![PR #33 fusionnable une fois les 3 checks retirés](captures/j3-etape8-pr33-fusionnable.png)

**Ce que j'en retiens** :

- **Un check obligatoire ne s'active que quand il peut passer.** On introduit d'abord le contrôle (en simple information), on vérifie ce qu'il remonte, puis on le rend bloquant. Sinon on bloque toute l'équipe d'un coup.
- **`workflow_dispatch` exécute le workflow tel qu'il est sur la branche choisie.** Lancer le workflow sur `main` avant la fusion fait tourner l'ancienne version : il faut vérifier le commit affiché dans le résumé (`367c1da` au lieu de `a1c7708`).
- **Le retrait temporaire était le bon choix**, plutôt que d'ajouter un contournement (*bypass*) pour l'administrateur : le ruleset n'a pas de bypass (R2), et en créer un pour aller plus vite aurait affaibli la protection pour tout le monde.

### Matrice de conformité (état à la fin de la partie B)

| Réf. | Partie A | Partie B | Ce qui a changé |
|---|---|---|---|
| **R1** | ✅ | ✅ | — |
| **R2** | ✅ | ✅ | — |
| **R3** | 🟡 | 🟡 **Détecté, pas encore corrigé** | pip-audit et Trivy détectent les vulnérabilités connues à chaque PR **et chaque lundi**, de manière bloquante. Il reste 14 vulnérabilités à corriger → partie C |
| **R4** | 🟡 | 🟡 **Détecté, pas encore corrigé** | Bandit bloque dès la sévérité moyenne ; Semgrep alimente *Code scanning*. B104, B608 et B506 restent à corriger → partie C |
| **R5** | 🟡 | 🟡 | L'image est analysée à chaque PR. Reste : 1 CVE `HIGH` à corriger, et faire de cette analyse une condition **dans `cd.yml`**, avant la publication sur GHCR (aujourd'hui, elle tourne dans un workflow séparé) |
| **R6** | ⏳ | ✅ **Conforme** | SBOM CycloneDX généré à chaque exécution et conservé **90 jours** (artefact `sbom-cyclonedx`) |
| **R7** | ✅ | ✅ | Trivy épinglé par SHA et version du binaire fixée (incident de mars 2026) |
| **R8** | ✅ | ✅ | — |
| **R9** | ⏳ | ⏳ | Jour 4 |
| **R10** | ✅ | ✅ | Rapports SARIF dans *Code scanning*, SBOM conservé en artefact |

---

## TP 3C · Remédiation, non-régression et conformité

### Étape 9 · Corriger le code (tests d'abord)

**Méthode suivie** (*test-driven*) : sur la branche `fix/securite`, chaque faille est d'abord **reproduite par un test**. On constate que le test échoue sur l'ancien code, puis on corrige, et on constate qu'il passe. L'historique Git le prouve : les tests ont été commités **seuls**, avant la correction (`238c63c test: tests de non-regression securite (echouent avant correction)`).

Pourquoi cet ordre ? Un test écrit après la correction peut passer « par accident » sans jamais avoir vérifié la faille. Un test qu'on a vu **échouer** prouve qu'il détecte réellement le problème. Ensuite, si quelqu'un réintroduit la faille, le test redevient rouge et la CI bloque la PR (`Tests` est un check obligatoire) : c'est la **non-régression**.

**Les tests ajoutés** (`tests/test_security.py`)

| Faille (partie B) | Test | Vérification | Avant correction |
|---|---|---|---|
| Injection SQL<br>B608 · `routes.py:71` | `test_recherche_injection_sql_ne_renvoie_rien` | `?q=' OR '1'='1` ne renvoie **aucune** tâche | ❌ renvoie **toutes** les tâches |
| | `test_recherche_avec_apostrophe_fonctionne` | Chercher `l'API` fonctionne | ❌ erreur SQL (`near "API": syntax error`) → 500 |
| YAML dangereux<br>B506 · `routes.py:79` | `test_import_yaml_refuse_objet_python` | `!!python/object/apply:os.system` → **400** | ❌ 201, et **la commande est exécutée** |
| | `test_import_yaml_refuse_document_qui_n_est_pas_une_liste` | Un document qui n'est pas une liste → 400 | ❌ 201 |
| | `test_import_yaml_valide_fonctionne_toujours` | Un import normal fonctionne toujours | ✅ (garde-fou : la correction ne doit rien casser) |
| Serveur de dev exposé<br>B104 · `wsgi.py:6` | `test_serveur_dev_sans_debug` | Pas de `debug=True` dans `app.run` | ❌ |
| | `test_serveur_dev_pas_sur_toutes_les_interfaces` | Pas d'écoute sur `0.0.0.0` | ❌ |

Les deux tests sur `wsgi.py` **analysent le code sans le lancer** (module `ast` de Python) : démarrer un serveur dans un test serait lent et fragile.

#### Résultat avant correction : 6 échecs, 1 succès

![pytest avant correction : 6 FAILED, 1 PASSED](captures/j3-etape9-tests-rouge.png)

**Observation importante** : dans la section *Captured stdout* du test YAML apparaît le texte `vincitasks-test-securite`. Il a été affiché par la commande `echo` contenue dans le document YAML : **le serveur a réellement exécuté une commande système envoyée par le client**. La charge utile du test est volontairement inoffensive, mais un attaquant aurait pu envoyer n'importe quelle commande (lire `SECRET_KEY`, installer une porte dérobée…). La faille B506 n'était pas théorique.

#### Les corrections

| Faille | Avant | Après | Pourquoi c'est sûr |
|---|---|---|---|
| **Injection SQL** (B608) | `"... LIKE '%" + q + "%'"` : la saisie est **collée** dans le SQL | `execute("... LIKE ?", (f"%{q}%",))` : **requête paramétrée** | SQLite reçoit la saisie comme une **valeur**, jamais comme du code SQL. `' OR '1'='1` est cherché comme du texte : aucun titre ne le contient |
| **YAML dangereux** (B506) | `yaml.load(..., Loader=yaml.Loader)` | `yaml.safe_load(...)` + refus (400) si erreur ou si ce n'est pas une liste | `safe_load` ne crée que des types simples (texte, nombres, listes). Une balise `!!python/...` lève une erreur au lieu d'exécuter du code. Le contrôle du type rejette aussi les documents inattendus |
| **Serveur exposé** (B104) | `app.run(host="0.0.0.0", port=8000, debug=True)` | `app.run(host=os.environ.get("VINCITASKS_HOST", "127.0.0.1"), port=8000)` | Par défaut, écoute **seulement en local**. Plus de mode debug, dont la console web permet d'exécuter du code Python à distance |

**Remarque sur `0.0.0.0`** : le `Dockerfile` lance toujours `gunicorn -b 0.0.0.0:8000`, et c'est normal. Dans un conteneur, écouter sur toutes les interfaces est **nécessaire** pour que le port publié (`-p 8000:8000`) fonctionne, et l'isolation est assurée par Docker. La faille concernait le **serveur de développement** Flask, lancé directement sur le poste du développeur, et en mode debug.

#### Résultat après correction

![pytest après correction : 16 PASSED, ruff OK](captures/j3-etape9-tests-vert.png)

| | Avant correction | Après correction |
|---|---|---|
| Tests de sécurité (`test_security.py`) | 1 / 7 ✅ | **7 / 7** ✅ |
| Tests fonctionnels (`test_tasks.py`) | 9 / 9 ✅ | **9 / 9** ✅ (aucune régression) |
| `ruff check` | ✅ | ✅ |
| Bandit (sévérité moyenne et plus) | ❌ 3 failles | ✅ attendu en CI : 0 faille |

Les 9 anciens tests passent toujours : la correction a supprimé les failles **sans changer le comportement normal** de l'application (la recherche `?q=CI` renvoie toujours la bonne tâche).

### Étape 10 · Mettre à jour les dépendances

**Versions retenues** : pour chaque paquet, la version de correctif indiquée par pip-audit en partie B (ou celle proposée par Dependabot quand elle est plus récente).

| Paquet | Avant | Après | Vulnérabilités corrigées | Source de la version |
|---|---|---|---|---|
| Flask | 3.0.3 | **3.1.3** | PYSEC-2026-2151 | pip-audit et PR Dependabot |
| Werkzeug | 3.0.3 | **3.1.9** | 7 (PYSEC-2026-1860, -2044, -2045, -2046, -2320, -3417, -4312) | pip-audit (la plus haute version de correctif) |
| Jinja2 | 3.1.4 | **3.1.6** | 3 (PYSEC-2026-1471, -1472, -1475) | pip-audit |
| requests | 2.31.0 | **2.34.2** | 3 (PYSEC-2026-1872, -1873, -2275) | PR Dependabot (≥ 2.33.0 demandé par pip-audit) |
| gunicorn | 22.0.0 | 22.0.0 | — | Inchangé : aucune vulnérabilité signalée, on ne change pas ce qui n'a pas besoin de l'être |
| PyYAML | 6.0.2 | 6.0.2 | — | Inchangé |

**Pourquoi la PR Dependabot flask 3.1.3 échouait (étape 6)** : elle ne modifiait **que** Flask. Or Flask 3.1 exige Werkzeug 3.1 ou plus, et `requirements.txt` épinglait Werkzeug en 3.0.3 : l'installation était impossible. Dependabot met à jour un paquet à la fois ; ici, il fallait mettre à jour **ensemble** Flask et ses dépendances épinglées (Werkzeug, Jinja2). C'est pour ça qu'un humain doit relire ces PR et que pip-audit est utile : il voit aussi les dépendances **indirectes** que Dependabot ne propose pas.

**Vérifications**

| Vérification | Où | Résultat |
|---|---|---|
| Installation des nouvelles versions | Poste local (`pip install -r requirements-dev.txt`) | ✅ sans conflit |
| Tests (16) | Poste local, puis CI Python 3.11 et 3.12 | ✅ 16 passed |
| pip-audit | CI, job `SCA (pip-audit + Trivy)` | ✅ aucune vulnérabilité connue |
| Trivy (fichiers du dépôt) | CI, job `SCA` | ✅ |

![pytest après mise à jour des dépendances : 16 passed](captures/j3-etape10-pytest-deps.png)

**Les deux autres corrections de la partie B**

| Problème (partie B) | Correction | Fichier |
|---|---|---|
| CVE-2026-124851 (`HIGH`) dans `libzstd1` de l'image | `apt-get update && apt-get upgrade -y` dans l'image finale, puis suppression du cache apt : on applique les correctifs Debian publiés **après** la construction de l'image de base `python:3.12-slim` | `Dockerfile` |
| 3 alertes Semgrep `dependabot-missing-cooldown` | `cooldown: default-days: 7` sur pip, github-actions et docker : Dependabot attend 7 jours avant de proposer une version toute neuve. Une version piégée (comme lors de l'incident trivy-action de mars 2026) est en général repérée et retirée dans ce délai | `.github/dependabot.yml` |

**Résultat sur la PR `fix/securite` (#35)** : **les 9 checks sont verts**, dont les **7 obligatoires**. Le bouton *Merge pull request* redevient vert. Semgrep indique *« No new alerts in code changed by this pull request »*.

![PR fix/securite : tous les checks passent](captures/j3-etape10-pr-checks-verts.png)

| Check | Partie B (PR #33) | Partie C (PR #35) |
|---|---|---|
| `Bandit` | ❌ 3 failles | ✅ |
| `SCA (pip-audit + Trivy)` | ❌ 14 vulnérabilités | ✅ |
| `Image (Trivy + SBOM)` | ❌ 1 CVE `HIGH` | ✅ |
| `SAST (Semgrep)` | 6 alertes | ✅ aucune nouvelle alerte |
| Lint, Tests ×2, Secrets | ✅ | ✅ |
| **Fusion possible** | Non (une fois les checks obligatoires) | **Oui** |

### Étape 11 · Documenter une exception (`.trivyignore`)

Après l'étape 10, **aucune vulnérabilité réelle ne reste sans correctif** : il n'y a rien à ignorer. Comme le demande le TP, `.trivyignore` contient donc une exception **fictive**, commentée, pour démontrer le format :

```text
# Identifiant   : CVE-0000-00001 (fictif)
# Composant     : libexemple1 1.2.3 (paquet Debian de l'image de base)
# Justification : faille dans une fonction d'export que VinciTasks n'appelle
#                 jamais ; le correctif Debian n'est pas encore publié.
# Mesure        : surveillance hebdomadaire (scan du lundi) ; mise à jour de
#                 l'image dès la publication du correctif.
# Validé par    : RSSI VinciTasks (validation fictive, exercice pédagogique)
# Créée le      : 2026-12-02
# Expire le     : 2027-01-01 (30 jours, règle R8)
CVE-0000-00001 exp:2027-01-01
```

| Élément exigé (R8) | Où dans le fichier |
|---|---|
| Identifiant | `CVE-0000-00001`, volontairement inexistant : l'exception n'ignore **rien de réel** |
| Justification | Pourquoi on ne peut pas corriger, et pourquoi le risque est acceptable |
| Mesure compensatoire | Ce qui réduit le risque en attendant (ce n'est pas exigé, mais une dérogation sans mesure n'est qu'un oubli daté) |
| Validé par | Le RSSI : c'est lui qui accepte le risque, pas le développeur |
| Date d'expiration ≤ 30 jours | `exp:2027-01-01` : **Trivy réactive l'alerte tout seul** à cette date. La règle des 30 jours est appliquée par l'outil, pas par la mémoire de l'équipe |

Trivy lit `.trivyignore` automatiquement : le fichier s'applique aux deux scans (`fs` dans le job SCA, `image` dans le job Image).

**Comparaison avec `.gitleaksignore` (partie A)** : les deux fichiers documentent une dérogation (R8), mais seul `.trivyignore` a une **expiration automatique**. Pour `.gitleaksignore`, l'échéance est seulement écrite en commentaire et doit être vérifiée à la main : c'est une limite relevée dans la matrice ci-dessous.

### Étape 12 · Matrice de conformité PSSI (état final du Jour 3)

| Règle | Contrôle automatisé | Où dans le pipeline | Preuve produite | Limite ou risque résiduel |
|---|---|---|---|---|
| **R1** · Aucun secret dans le code ni l'historique ; révocation sous 24 h | gitleaks sur **tout l'historique** (`fetch-depth: 0`) ; hook pre-commit gitleaks ; *Secret Protection* et *Push protection* GitHub | `security.yml` › `Secrets (gitleaks)` (PR, push, chaque lundi), **check obligatoire** ; poste du développeur (pre-commit) ; GitHub (au moment du push) | Journal du job ; check vert sur chaque PR ; `.gitleaksignore` justifié ; push refusé (capture partie A) | La **révocation sous 24 h** n'est pas automatisée : elle dépend de la procédure (étape 2). Le hook pre-commit se contourne (`--no-verify`) : la CI rattrape. Les secrets révoqués restent dans l'historique (dérogation R8) |
| **R2** · Revue par une autre personne, approbation tracée avant déploiement | Ruleset : PR obligatoire, 1 approbation, revue des CODEOWNERS, checks à jour ; environnement `production` avec *Required reviewers* et *Prevent self-review*, sans contournement admin | Ruleset de `main` ; `cd.yml` et `rollback.yml` (environnement `production`) | Historique des PR et des approbations ; journal des déploiements (qui a approuvé, quand) | L'outil prouve **qu'une** approbation a eu lieu, pas que la revue a été sérieuse. À deux dans l'équipe, le binôme approuve toujours le même collègue |
| **R3** · Pas de vulnérabilité haute ou critique corrigeable en production | pip-audit (toutes les vulnérabilités connues) ; Trivy `fs` et `image` (`HIGH`, `CRITICAL`, avec correctif) ; Dependabot (cooldown 7 jours) ; analyse **chaque lundi** | `security.yml` › `SCA` et `Image`, **checks obligatoires** ; `dependabot.yml` | Journaux pip-audit et Trivy ; PR Dependabot ; `.trivyignore` | Entre deux analyses, une CVE peut exister jusqu'à 7 jours sans être vue. L'**image déjà en production** n'est pas re-scannée (le scan du lundi porte sur `main`). `requirements-dev.txt` (pytest, ruff) n'est pas audité : ces outils ne sont pas livrés, mais tournent dans la CI |
| **R4** · Analyse du code à chaque modification, bloquante dès la sévérité moyenne | Bandit (`--severity-level medium`) **bloquant** ; Semgrep (`p/python`, `p/owasp-top-ten`) ; tests de non-régression de sécurité | `security.yml` › `Bandit` (**obligatoire**) et `SAST` ; `ci.yml` › `Tests` (**obligatoire**) | Journal Bandit ; alertes dans *Security › Code scanning* (SARIF) ; `tests/test_security.py` | Semgrep n'est **pas bloquant** (choix du TP) : ses alertes doivent être triées à la main. Bandit n'analyse que `app/` et `wsgi.py`. Un `# nosec` peut masquer une alerte : à surveiller en revue (R2) |
| **R5** · Image minimale, sans root, analysée avant publication | Image `python:3.12-slim`, multi-stage, `USER 10001`, correctifs Debian appliqués ; scan Trivy de l'image | `Dockerfile` ; `security.yml` › `Image` (**obligatoire**) | Journal Trivy ; `Dockerfile` | 🟡 **Partiellement couverte.** Le scan a lieu sur la PR, mais `cd.yml` **reconstruit** l'image après la fusion et la publie sur GHCR **sans la scanner**. Entre les deux builds, l'image peut changer (nouveaux paquets Debian). **Proposition** : dans `cd.yml`, construire l'image, la scanner avec Trivy, et ne la pousser vers GHCR que si le scan passe |
| **R6** · SBOM produit et conservé pour chaque version livrée | SBOM CycloneDX généré par Trivy à chaque exécution | `security.yml` › `Image` (artefact `sbom-cyclonedx`) | Artefact téléchargeable depuis le run (2ᵉ artefact du run #39) | 🟡 **Partiellement couverte.** Le SBOM décrit l'image construite **dans le job de scan**, pas l'image **publiée** par `cd.yml`, et il expire après **90 jours**, alors que la règle demande de le conserver pour chaque version livrée. **Proposition** : générer le SBOM dans `cd.yml` et le joindre à la *Release* GitHub (conservée sans limite) ou l'attacher à l'image dans GHCR (`actions/attest-sbom`) |
| **R7** · Moindre privilège ; secrets dans un gestionnaire dédié | `permissions: {}` par défaut et droits job par job ; actions épinglées par SHA ; `persist-credentials: false` ; Trivy épinglé (action et binaire) | Tous les workflows ; secrets GitHub (`production`) ; jeton release-please limité à un dépôt | Fichiers de workflow (revus en PR) ; Settings › Secrets | Le jeton release-please est un PAT **lié à un compte personnel** : sa rotation est manuelle. GitHub Secrets convient pour ce projet, mais ce n'est pas un coffre centralisé (type Vault) avec journal d'accès |
| **R8** · Dérogation justifiée, validée par le RSSI, 30 jours maximum | `.trivyignore` : expiration **automatique** (`exp:`) ; `.gitleaksignore` : empreintes justifiées et datées | Lus automatiquement par Trivy et gitleaks dans `security.yml` | Les deux fichiers, versionnés et relus en PR | La **validation du RSSI est déclarative** (un nom en commentaire) : rien n'empêche techniquement de l'écrire sans son accord. `.gitleaksignore` n'expire pas tout seul. **Proposition** : ajouter le RSSI comme CODEOWNER de ces deux fichiers, pour que son approbation soit **obligatoire** sur toute PR qui les modifie |
| **R9** · Tests de sécurité dynamiques en recette avant la production | — | — | — | ❌ **Non couverte.** Les analyses actuelles sont **statiques** (code, dépendances, image) : aucune n'attaque l'application en fonctionnement. **Proposition** (Jour 4) : dans `cd.yml`, entre `deploy-recette` et `deploy-production`, un job DAST (par exemple OWASP ZAP *baseline*) qui teste l'application déployée en recette, et dont dépend (`needs`) le déploiement en production |
| **R10** · Journaux et preuves conservés au moins 90 jours | Conservation des journaux et artefacts GitHub Actions ; alertes *Code scanning* ; historique des déploiements | GitHub (Settings › Actions › *Artifact and log retention*) ; `upload-artifact` avec `retention-days: 90` | Onglet Actions ; *Code scanning* ; Environments | 90 jours est **exactement le minimum** : si quelqu'un réduit la durée dans les réglages, la règle n'est plus respectée, et aucun contrôle ne le détecte. Les preuves ne sont stockées que chez GitHub. **Proposition** : exporter les preuves de chaque version (SBOM, rapports) dans la *Release*, conservée sans limite |

**Synthèse**

| | Règles | Nombre |
|---|---|---|
| ✅ Couvertes par un contrôle automatisé bloquant ou par la configuration | R1, R2, R3, R4, R7, R8, R10 | 7 |
| 🟡 Partiellement couvertes | R5 (scan avant publication), R6 (SBOM par version livrée) | 2 |
| ❌ Non couverte | R9 (DAST) → Jour 4 | 1 |

**Évolution sur le Jour 3**

| Règle | Début du Jour 3 | Fin de la partie A | Fin de la partie B | **Fin de la partie C** |
|---|---|---|---|---|
| R1 | ❌ secrets dans le code | ✅ | ✅ | ✅ |
| R2 | ✅ | ✅ | ✅ | ✅ |
| R3 | ❌ | 🟡 Dependabot | 🟡 détecté | ✅ **corrigé et bloquant** |
| R4 | ❌ | 🟡 secrets seulement | 🟡 détecté | ✅ **corrigé, bloquant, tests** |
| R5 | 🟡 | 🟡 | 🟡 | 🟡 scan hors `cd.yml` |
| R6 | ❌ | ❌ | ✅ SBOM | 🟡 limite « par version livrée » identifiée |
| R7 | 🟡 | ✅ | ✅ | ✅ |
| R8 | ❌ | ✅ | ✅ | ✅ |
| R9 | ❌ | ❌ | ❌ | ❌ Jour 4 |
| R10 | 🟡 | ✅ | ✅ | ✅ |

R6 passe de ✅ à 🟡 entre les parties B et C : ce n'est pas une régression du pipeline, mais une **analyse plus précise** de la règle. Un SBOM existe bien, mais la règle exige qu'il soit conservé **pour chaque version livrée**, ce que 90 jours d'artefact ne garantissent pas.

**Mise à jour de la traçabilité** : `security.yml` référence R1, R3, R4, R5, R6, R7, R8, R10 ; `.trivyignore` référence R3 et R8 ; `dependabot.yml` référence R2, R3 et R7 ; `tests/test_security.py` et `app/routes.py` appliquent R4.

## Jour 4 – DAST, non-régression, performance du pipeline

### Étape 1 · DAST avec OWASP ZAP

**Ce qui a été mis en place** (`.github/workflows/dast.yml`)

| Élément | Choix | Pourquoi |
|---|---|---|
| Déclencheur | `workflow_run` sur le workflow **CD** (`types: [completed]`) et `workflow_dispatch` | Le scan a lieu **après** le déploiement en recette, et peut être relancé à la main |
| Condition | Seulement si le CD a **réussi** et a été lancé par un **push** (`main` ou tag) | On ne scanne pas une version qui n'a pas été déployée ; jamais déclenché par une PR |
| Cible | Application construite et lancée sur le runner (recette simulée, comme au Jour 2), avec une tâche créée pour que `/tasks` renvoie des données | ZAP doit explorer une application **qui fonctionne** |
| Scan | `zap-baseline.py` : scan **passif**, non destructif | Adapté à une recette partagée : on observe, on n'attaque pas |
| Règles | `-c zap-rules.tsv` (FAIL bloque, WARN informe, IGNORE justifié) et `-I` (les WARN ne cassent pas le job) | Le seuil de blocage est **notre** décision, alignée sur la PSSI |
| Preuve | Rapports `zap-rapport.html` et `zap-rapport.json` archivés en artefact, `if: always()`, 90 jours | On garde le rapport **surtout** quand le scan échoue (R10) |
| Durcissement | `permissions: {}` puis `contents: read` ; checkout épinglé par SHA ; **image ZAP épinglée par digest** (`stable@sha256:d0fa70b1…`) | R7 : le tag `stable` est déplaçable, comme un tag d'action |

**Une alerte de sécurité sur le workflow lui-même (PR #38).** À l'ouverture de la PR, *Code scanning* (Semgrep, Jour 3) a commenté `dast.yml` : la première version récupérait le code désigné par le run déclencheur (`ref: github.event.workflow_run.head_sha`). Or un `workflow_run` s'exécute **avec les droits du dépôt** : si le run déclencheur venait d'une PR malveillante, on exécuterait son code avec ces droits (schéma d'attaque connu sous le nom de *pwn request*). Correction : pas de `ref` (on scanne `main`, déjà relu), et condition `workflow_run.event == 'push'`. La fusion était bloquée tant que la conversation n'était pas résolue (règle *Require conversation resolution* du Jour 1). **Le pipeline de sécurité du Jour 3 a trouvé une faille dans le nouveau workflow du Jour 4, avant sa fusion.**

**Premier scan (DAST #2) : échec attendu**

![Run DAST #2 en échec](captures/j4-etape1-dast-echec.png)

![Journal ZAP : 1 FAIL, 3 WARN, 1 IGNORE, 63 PASS](captures/j4-etape1-zap-echec-journal.png)

![Rapport ZAP archivé en artefact](captures/j4-etape1-dast-artefact.png)

**Décision pour chaque alerte** (fichier `zap-rules.tsv`, relu en PR)

| Règle ZAP | Alerte | Gravité ZAP | URL concernées | Décision | Justification (lien PSSI) |
|---|---|---|---|---|---|
| **10021** | X-Content-Type-Options manquant | Low | `/tasks` (200) | **FAIL** | Sans `nosniff`, un navigateur peut interpréter une réponse comme un autre type de contenu (script, HTML). Correctif trivial et global : bloquant (R9) |
| **10038** | Content-Security-Policy absente | **Medium** | `/`, `/sitemap.xml` (404) | WARN → **FAIL** | L'API ne renvoie que du JSON : `default-src 'none'` ne casse rien. Passée en FAIL **une fois corrigée**, pour empêcher la régression |
| **10063** | Permissions-Policy absente | Low | Pages 404 | **WARN** | Cet en-tête limite caméra, micro, géolocalisation **d'une page web**. L'API n'en sert aucune : risque faible, laissé visible |
| **90004** | Cross-Origin-Resource-Policy absent | Low | `/tasks` | **WARN** | La bonne valeur dépend de qui consommera l'API (un futur front sur un autre domaine ?) : décision d'architecture, à prendre avec l'équipe |
| **10049** | Contenu stockable en cache | Informational | Toutes | **IGNORE** | Alerte informative. Le risque réel (des tâches lues depuis un cache partagé) est traité par `Cache-Control: no-store`, **testé** |

**Le seuil de blocage n'est pas la gravité affichée par l'outil.** 10021 est classée *Low* par ZAP, mais on la bloque : le correctif est trivial et s'applique partout. 90004, également *Low*, reste en WARN, car la corriger demande une décision d'architecture. Une porte qui bloquerait tout serait contournée ; une porte qui ne bloque rien serait décorative.

**Remarque sur l'avertissement « spider error … / status code 404 »** : l'API n'a pas de page d'accueil (`/` répond 404). Ce n'est pas un défaut : ZAP part de `/tasks`, l'URL ciblée.

### Étape 2 · Corriger et protéger

**Correction** (`app/__init__.py`) : une fonction `@app.after_request` ajoute les en-têtes à **toutes** les réponses, y compris les erreurs 400 et 404 (ZAP les avait relevés sur les pages 404).

| En-tête | Valeur | Rôle |
|---|---|---|
| `X-Content-Type-Options` | `nosniff` | Le navigateur respecte le type déclaré (JSON), sans le « deviner » |
| `Content-Security-Policy` | `default-src 'none'; frame-ancestors 'none'` | Aucune ressource ne peut être chargée, et l'API ne peut pas être affichée dans un cadre (*clickjacking*) |
| `Cache-Control` | `no-store` | Les tâches ne sont jamais conservées dans un cache (navigateur, proxy d'entreprise) |

**Test de non-régression** (`tests/test_en_tetes.py`) : il vérifie les trois en-têtes sur **9 routes**, dont les codes 200, 201, 400 et 404, et les URL vues par ZAP (`/`, `/robots.txt`). Sur l'ancien code : 9 échecs. Après correction : les 28 tests passent.

**Pourquoi un test en plus du DAST** : le DAST ne tourne qu'**après le déploiement**. Le test, lui, tourne dans la CI, **à chaque PR**, en quelques secondes : si quelqu'un retire un en-tête, la PR est bloquée avant même d'être fusionnée (*shift left*). Le DAST reste le contrôle de bout en bout, le test est le contrôle rapide.

**Nouveau scan : il passe (DAST #5).** Après la fusion de la PR #39, le CD a déployé la version corrigée ; dès sa fin, le DAST s'est lancé **tout seul** (*Triggered via workflow run*, `on: workflow_run`) : la chaîne « déploiement en recette, puis test dynamique » fonctionne sans intervention.

![DAST #5 vert, déclenché automatiquement après le CD](captures/j4-etape2-dast-vert-workflow-run.png)

| | DAST #2 (avant) | DAST #5 (après) |
|---|---|---|
| Déclenchement | Manuel (`workflow_dispatch`) | **Automatique après le CD** (`workflow_run`) |
| FAIL | **1** (10021) | **0** |
| PASS | 63 | **64** (10038, CSP, désormais conforme) |
| Résultat du job | ❌ | ✅ |

### Étape 3 · IAST pédagogique

**Comment `tests/test_iast.py` détecte une injection** (5 lignes) :
1. **Puits instrumenté** : pendant les tests, `get_db()` est remplacé par une sonde qui enveloppe la connexion SQLite et intercepte chaque appel à `execute()`.
2. **Marqueur** : les requêtes de test envoient une valeur reconnaissable, `ZZTAINTZZ`, dans le titre, la recherche et l'import.
3. **Flux** : si le marqueur apparaît **dans le texte SQL** lui-même, la donnée utilisateur a atteint la requête sans paramétrage : injection possible.
4. S'il n'apparaît que dans les **paramètres liés** (`?`), il est traité comme une valeur : pas d'alerte.
5. C'est le principe de l'IAST : observer **de l'intérieur**, pendant l'exécution, le chemin entre l'entrée et le point sensible.

**Preuve : échec sur le code de départ** (commit `3882f8d`, copie temporaire créée avec `git worktree`) :

![test_iast.py sur le code de départ : 1 failed, 2 passed](captures/j4-etape3-iast-echec-code-depart.png)

La sonde a capturé la requête `SELECT * FROM tasks WHERE title LIKE '%ZZTAINTZZ%'` : le marqueur est **dans** le SQL. C'est exactement la faille B608 corrigée au Jour 3.

**Preuve : succès sur le code corrigé du Jour 3** :

![test_iast.py sur le code corrigé : 3 passed](captures/j4-etape3-iast-succes-code-corrige.png)

| Route testée | Code de départ | Code corrigé (Jour 3) |
|---|---|---|
| `POST /tasks` | ✅ (requête déjà paramétrée) | ✅ |
| `GET /tasks/search?q=…` | ❌ **marqueur dans le SQL** | ✅ requête paramétrée |
| `POST /tasks/import` | ✅ | ✅ |

**Ce que ce test ne peut pas détecter, et pourquoi**

| Faille ou risque | Pourquoi l'IAST est aveugle |
|---|---|
| **Désérialisation YAML** (`yaml.load`, B506) | Le seul puits instrumenté est `execute()`. Sur le code de départ, l'import passe le test alors que `yaml.load` exécutait du code : la faille est **avant** la base de données |
| `debug=True` et écoute sur `0.0.0.0` (B104) | C'est de la **configuration** de démarrage, pas un flux de données : rien ne passe par `execute()` |
| En-têtes de sécurité manquants | Ils concernent la réponse HTTP : c'est le domaine du DAST (étape 1) |
| Dépendances vulnérables, secrets, CVE de l'image | Ce n'est pas du flux applicatif : domaine du SCA, de gitleaks, de Trivy (Jour 3) |
| Routes **non exercées** par les tests | L'IAST ne voit que le code exécuté : sa couverture est celle des tests. Une nouvelle route sans test n'est pas observée |
| Marqueur **transformé** (mis en minuscules, encodé, tronqué) | La sonde cherche le texte exact `ZZTAINTZZ` : une donnée modifiée en chemin passe inaperçue, alors qu'elle peut rester dangereuse |
| Injection **de second ordre** | Une valeur stockée proprement, puis relue et concaténée plus tard dans une autre requête, n'est pas couverte par ces 3 scénarios |
| **Absence de contrôle d'accès** | Tout le monde peut lire et modifier toutes les tâches : c'est un défaut de conception, pas un flux vers un puits |

**Bilan** : l'IAST est précis (peu de faux positifs, il montre la requête fautive), mais il ne voit **qu'un type de faille, sur le code exécuté par les tests**. Il complète le SAST (qui lit tout le code) et le DAST (qui voit l'application de l'extérieur), il ne les remplace pas.

