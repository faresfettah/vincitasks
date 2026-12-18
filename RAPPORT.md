# Rapport de TP – CI/CD M1

Nom(s) : Fares Fettah (travail individuel)
Dépôt : https://github.com/faresfettah/vincitasks

## Jour 1 – Contrôle des changements et premier pipeline

### 1. Règles de protection de `main` (ruleset `protection-main`, statut Actif)

| Règle activée | Risque couvert |
|---|---|
| Cible : branche par défaut (`main`) | La règle protège la branche qui part en production, quel que soit son nom futur. |
| Restrict deletions | Empêche de supprimer `main` par erreur (ou par malveillance) et de perdre l'historique de référence. |
| Block force pushes | Empêche de réécrire l'historique publié (`push --force`) et d'effacer des commits déjà relus. |
| Require a pull request before merging (0 approbation) | Plus aucun code n'arrive sur `main` sans PR : chaque changement est tracé, décrit et vérifié. |
| Dismiss stale pull request approvals | Un commit poussé après une approbation annule celle-ci : on ne peut pas glisser du code non relu. |
| Require conversation resolution | Une remarque de revue ouverte bloque la fusion : aucun problème signalé n'est oublié. |
| Require status checks to pass : `Lint (ruff)`, `Tests (Python 3.11)`, `Tests (Python 3.12)` | Une PR dont le lint ou un test échoue ne peut pas être fusionnée (cause des 2 incidents de prod). |
| Require branches to be up to date | La CI doit avoir tourné sur le code tel qu'il sera après fusion, pas sur une base périmée. |
| Liste de contournement vide | Personne, même l'administrateur, ne peut passer outre les règles. |

**Choix « seul sur le dépôt »** : GitHub n'autorise pas l'auteur d'une PR à l'approuver lui-même. J'ai donc mis
**0 approbation obligatoire** et laissé **Require review from Code Owners désactivé** (sinon aucune PR ne pourrait
être fusionnée). La relecture est faite par un voisin, en commentaire sur la PR.

Vérification par l'API (`GET /repos/faresfettah/vincitasks/rules/branches/main`) : `deletion`, `non_fast_forward`,
`pull_request` (0 approbation, `dismiss_stale_reviews_on_push: true`, `required_review_thread_resolution: true`),
`required_status_checks` (les 3 checks, `strict: true`).

### 2. Preuve du refus de push direct (étape 4)

Commit `test: push direct interdit` sur `main` en local, puis `git push` :

```text
remote: error: GH013: Repository rule violations found for refs/heads/main.
remote: Review all repository rules at https://github.com/faresfettah/vincitasks/rules?ref=refs%2Fheads%2Fmain
remote:
remote: - Changes must be made through a pull request.
remote:
To https://github.com/faresfettah/vincitasks.git
 ! [remote rejected] main -> main (push declined due to repository rule violations)
error: failed to push some refs to 'https://github.com/faresfettah/vincitasks.git'
```

Le commit local a ensuite été annulé avec `git reset --hard origin/main`.

### 3. CODEOWNERS, modèle de PR et PR « priorite »

- `.github/CODEOWNERS` et `.github/pull_request_template.md` ajoutés par la PR #1.
- Toutes les PR suivantes (#2 à #5) utilisent le modèle (Pourquoi / Quoi / Comment tester / Impact sécurité).
- PR #2 `feat/priorite-taches` : colonne `priority TEXT NOT NULL DEFAULT 'normale'`, validation
  (`basse`, `normale`, `haute`, sinon **400**), champ ajouté dans `_to_dict`. Commits conventionnels
  `feat: ajout du champ priorite` et `test: ajout des tests du champ priorite`. 3 tests ajoutés : priorité par
  défaut, priorité valide, priorité invalide refusée (400). 9 tests passent.
- *Mise à jour du 16/12* : aucun camarade n'a pu relire la PR #2. Je l'ai fusionnée le 16/12 sans commentaire
  de revue, pour pouvoir livrer la v1.1.0 (Jour 2).

### 4. Premier pipeline (TP 1B, PR #3)

| Mesure (run du workflow de l'étape 7, Python 3.12) | Durée |
|---|---|
| Durée totale du job `test` | **8 s** |
| Étape `pip install -r requirements-dev.txt` | **3 s** |

**Test cassé volontairement (étape 9)** : `test_health` modifié pour attendre `"ko"`.
La ligne des logs qui donne la cause de l'échec :

```text
FAILED tests/test_tasks.py::test_health - AssertionError: assert 'ok' == 'ko'
```

![Logs de l'échec de test_health](docs/captures/jour1-etape9-echec-test-health.jpg)

**Combien de temps entre le push et l'échec ?** Push à 11:32:16 UTC, job en échec à 11:32:37 UTC : **21 secondes**.

**Pourquoi c'est important ?** Plus le retour est rapide, plus le développeur corrige pendant qu'il a encore le
contexte en tête, avant d'avoir changé de tâche ou que d'autres aient construit par-dessus. Un pipeline lent pousse
au contraire à l'ignorer, à fusionner « en attendant », ou à empiler plusieurs changements, ce qui rend la cause
d'un échec plus difficile à isoler. Ici le défaut a été vu en 21 s au lieu d'arriver en production, ce qui est
exactement ce qui a manqué lors des deux incidents du mois dernier. Le retour arrière s'est fait avec
`git revert HEAD` (jamais de réécriture de l'historique), et le pipeline est repassé au vert.

### 5. Pipeline industrialisé (TP 1C, PR #4)

- Job `lint` (**Lint (ruff)**), puis job `test` (`needs: lint`) en **matrice Python 3.11 / 3.12**
  (`fail-fast: false` pour voir les résultats des deux versions).
- `permissions: contents: read` : le jeton du workflow ne peut que lire le dépôt.
- Rapport JUnit archivé avec `actions/upload-artifact@v4`, **même en cas d'échec** (`if: always()`) :
  2 artefacts `rapport-tests-py3.11` et `rapport-tests-py3.12`.
- `concurrency` (`ci-${{ github.ref }}`, `cancel-in-progress: true`) : un nouveau push annule l'exécution devenue
  obsolète sur la même branche, ce qui économise des minutes de runner.
- Badge CI en tête du README, `workflow_dispatch` pour relancer à la main.

![Graphe du pipeline : lint puis matrice de tests](docs/captures/jour1-etape10-pipeline-2-jobs-matrice.jpg)

### 6. Cache pip (étape 11) : mesures et analyse

Durée de l'étape `pip install -r requirements-dev.txt` :

| Job | Sans cache (TP 1B) | Cache, 1er passage (cache vide, sauvegardé) | Cache, 2e passage (cache restauré) |
|---|---|---|---|
| Lint (ruff), Python 3.12 | 3 s | 2 s | 3 s |
| Tests (Python 3.12) | 3 s | 2 s | 2 s |
| Tests (Python 3.11) | – | 4 s | 3 s |

Au 2e passage, les logs de `setup-python` confirment l'utilisation du cache :
`Cache hit for: setup-python-Linux-x64-…-python-3.11.18-pip-…`, `Cache Size: ~15 MB`, `Cache restored successfully`.

![Cache pip restauré au 2e passage](docs/captures/jour1-etape11-cache-pip-restaure.jpg)

**Analyse** : le cache fonctionne mais **le gain n'est pas mesurable ici** (écarts de ±1 s, du même ordre que la
variation d'un run à l'autre). Les dépendances de VinciTasks sont peu nombreuses (8 paquets), elles existent déjà
en *wheels* précompilés, et les runners GitHub téléchargent depuis PyPI très rapidement. Le temps gagné sur le
téléchargement est compensé par la restauration de l'archive de 15 Mo dans l'étape `setup-python`. Le cache devient
rentable dès que les dépendances sont lourdes ou doivent être compilées (numpy, pandas, cryptography…). Il réduit
aussi la dépendance à la disponibilité de PyPI. Comme la clé dépend du hash de `requirements-dev.txt`, le cache est
invalidé automatiquement dès qu'une dépendance change.

### 7. Checks obligatoires et preuve du blocage (étape 12)

Les 3 checks `Lint (ruff)`, `Tests (Python 3.11)`, `Tests (Python 3.12)` sont obligatoires dans le ruleset, avec
« Require branches to be up to date ». Démonstration avec la PR #5 (test cassé volontairement, fermée sans fusion) :
les tests échouent et le bouton de fusion reste bloqué.

![PR en échec : fusion bloquée](docs/captures/jour1-etape12-fusion-bloquee.jpg)

### 8. Difficultés rencontrées

- **Seul sur le dépôt** : l'auteur d'une PR ne peut pas l'approuver, d'où 0 approbation obligatoire et une revue
  par un voisin en commentaire.
- **Un check n'apparaît qu'après une première exécution** : il a fallu faire tourner le pipeline TP 1C une fois
  avant de pouvoir sélectionner `Lint (ruff)` et les deux jobs de test dans le ruleset. Les noms lisibles viennent
  de `name:` dans le workflow.
- **Confirmation d'identité GitHub** (« sudo mode ») demandée à l'enregistrement du ruleset.
- **Traduction automatique de Chrome** : elle traduisait l'interface GitHub de façon trompeuse (« Lint (ruff) »
  affiché « Peluche (ruff) », statut « Actif » affiché « Désactivé »). J'ai vérifié les règles réelles avec l'API.
- **Python local en 3.15** alors que la CI cible 3.11 et 3.12 : les tests passent localement, mais seule la matrice
  CI garantit la compatibilité avec les versions visées.
- **Avertissement « Node.js 20 est obsolète »** sur `actions/checkout@v4` et `actions/setup-python@v5` : à
  surveiller, une montée de version des actions sera nécessaire.
- Le code de départ contient volontairement des faiblesses (clés en dur dans `app/config.py`, requête SQL
  concaténée dans `/tasks/search`, `yaml.load` dans `/tasks/import`) : elles sont laissées en l'état pour le Jour 3
  (sécurité dans le pipeline).

### Usage de l'IA

J'ai réalisé ce TP avec l'assistance de Claude Code (Anthropic) : préparation des commandes git, rédaction du
workflow et des tests, pilotage de l'interface GitHub et mise en forme de ce rapport. Les commits concernés portent
la mention `Co-Authored-By: Claude`. J'ai relu chaque étape et je suis en mesure d'expliquer chaque règle et chaque
ligne du workflow.

## Jour 2 – Build, versionnement et déploiement continu

### 1. Dockerfile et `.dockerignore` (étapes 1 et 2)

L'image est construite en deux étapes à partir de `python:3.12-slim` (PR #7) :

| Choix | Pourquoi |
|---|---|
| Étape `build` : `pip install --prefix=/install -r requirements.txt`, puis `COPY --from=build /install /usr/local` | L'image finale ne contient que les paquets installés : ni cache pip, ni outils de build. |
| `requirements.txt` copié avant le code | Tant que les dépendances ne changent pas, la couche d'installation reste en cache. |
| Utilisateur `vincitasks` (UID/GID 10001), `USER 10001:10001` | Le processus ne tourne pas en root : une faille dans l'application ne donne pas les droits root dans le conteneur. |
| `CMD ["gunicorn", "-b", "0.0.0.0:8000", "wsgi:app"]` | Serveur WSGI de production à la place du serveur de développement de Flask. |
| `ARG APP_VERSION` recopié dans `ENV APP_VERSION`, en fin de fichier | La version est injectée au build et renvoyée par `/health`. Placée à la fin, elle n'invalide pas le cache des couches précédentes à chaque nouvelle version. |
| `VINCITASKS_DB=/tmp/vincitasks.db` | L'utilisateur non root ne peut pas écrire dans `/app`, mais il peut écrire dans `/tmp`. |
| `HEALTHCHECK` sur `/health`, en Python (`urllib`) | `python:3.12-slim` n'a pas `curl`. Docker sait ainsi si l'application répond, pas seulement si le processus existe. |

`.dockerignore` exclut `.git`, `.github`, `.venv`, `tests`, `docs`, les caches, `*.db` et les `.md` : le contexte de
build est plus petit, et ni l'historique git ni une base locale ne peuvent se retrouver dans l'image.

Test local :

```text
$ docker build --build-arg APP_VERSION=0.0.1-local -t vincitasks:local .
$ docker run -d --name vt -p 8000:8000 vincitasks:local
$ curl http://localhost:8000/health
{"status":"ok","version":"0.0.1-local"}
$ docker exec vt id
uid=10001(vincitasks) gid=10001(vincitasks) groups=10001(vincitasks)
$ docker rm -f vt
```

Comparaison des tailles (même Dockerfile, seule l'image de base change) :

| Image | Base | Taille sur disque | Taille compressée (téléchargée) |
|---|---|---|---|
| `vincitasks:local` | `python:3.12-slim`, multi-stage | **196 Mo** | 47,4 Mo |
| `vincitasks:full` | `python:3.12` | **1,64 Go** | 422 Mo |

L'image `slim` est environ **8 fois plus petite**. L'image complète embarque une Debian entière (compilateurs,
en-têtes, outils) dont l'API n'a pas besoin pour tourner : elle est plus longue à télécharger à chaque déploiement,
et chaque paquet en plus est une vulnérabilité potentielle de plus.

### 2. Publication sur GHCR (étapes 3 et 4)

Workflow `.github/workflows/cd.yml`, déclenché par un push sur `main` et par les tags `v*.*.*`. Job `image` :

- `permissions` : `contents: read` et `packages: write` uniquement ;
- `docker/setup-buildx-action@v3`, puis connexion à `ghcr.io` avec `GITHUB_TOKEN` (`docker/login-action@v3`) ;
- `docker/metadata-action@v5` : tags `type=sha` et `type=semver,pattern={{version}}` ;
- `docker/build-push-action@v6` avec `build-args: APP_VERSION=${{ steps.meta.outputs.version }}`,
  `cache-from: type=gha` et `cache-to: type=gha,mode=max` (le résumé Docker du run CD #3 indique 44 % d'étapes
  en cache et un build de 6 s).

Après le tag `v1.0.0` (posé sur `main` le 16/12), le package `ghcr.io/faresfettah/vincitasks` porte les tags `1.0.0`,
`sha-85bfdec` et `latest` (ajouté automatiquement par `metadata-action` pour une version semver). Le package était
déjà public (un `docker pull` sans connexion fonctionne), je n'ai donc pas eu à changer sa visibilité.

![Versions du package sur GHCR](docs/captures/jour2-etape4-package-tags.jpg)

**Digest de l'image 1.0.0** : `sha256:bb2bcc9ff2e918cd8f50512460434d245b9d2e405d9d77eff7a648e8306e09c2`

Vérifié avec `docker pull ghcr.io/faresfettah/vincitasks:1.0.0` puis
`docker inspect --format '{{index .RepoDigests 0}}'`, qui renvoie `ghcr.io/faresfettah/vincitasks@sha256:bb2bcc9f…09c2` ;
l'image contient bien `APP_VERSION=1.0.0`.

**Tag ou digest ?** Un tag est une étiquette mobile : on peut à tout moment le faire pointer vers une autre image
(c'est le principe de `latest`). Le digest est l'empreinte SHA-256 du contenu de l'image : il désigne une seule image
et ne peut pas changer, donc déployer par digest garantit que la production exécute exactement l'image testée en recette.

Je l'ai constaté sur mon dépôt : `sha-85bfdec` désignait d'abord l'image construite par le push sur `main`
(`sha256:d239f958…`, `APP_VERSION=sha-85bfdec`), puis le build du tag `v1.0.0`, sur le même commit, a repoussé ce tag
vers `sha256:bb2bcc9f…` (`APP_VERSION=1.0.0`). De la même façon, `latest` est passé de 1.0.0 à 1.1.0. Les digests,
eux, n'ont pas bougé.

### 3. Environnements (étape 5)

| | `recette` | `production` |
|---|---|---|
| Relecteurs obligatoires | aucun | **faresfettah** |
| Prevent self-review | – | désactivé (je travaille seul, sinon personne ne pourrait approuver) |
| Contournement par les administrateurs | autorisé (valeur par défaut) | **désactivé** : même en tant qu'administrateur, je dois passer par l'approbation |
| Branches et tags autorisés | `main` et tags `v*` | `main` et tags `v*` |

Une branche de fonctionnalité ne peut donc pas déployer, même si quelqu'un modifie le workflow sur sa branche.

![Environnement production](docs/captures/jour2-etape5-environnement-production.jpg)

### 4. Déploiement continu (étapes 6 et 7)

PR #8 :

- `.gitattributes` avec `*.sh text eol=lf`, et les scripts `scripts/deploy.sh` et `scripts/smoke-test.sh` du TP,
  appelés avec `bash scripts/...` ;
- le job `image` expose deux sorties : `version` (`steps.meta.outputs.version`) et `image`, la référence immuable
  `ghcr.io/faresfettah/vincitasks@<digest>` construite à partir de la sortie `digest` de `build-push-action` ;
- `deploy-recette` (`needs: image`, environnement `recette`), puis `deploy-production`
  (`needs: [image, deploy-recette]`, environnement `production`) : connexion à GHCR, `deploy.sh` avec la référence
  par digest, puis `smoke-test.sh` avec la version attendue ;
- `deploy-production` écrit dans `$GITHUB_STEP_SUMMARY` l'image, la version, le commit et l'auteur.

Le test de fumée ne se contente pas d'un code 200 : il vérifie que `/health` renvoie `"version":"<version attendue>"`,
donc que c'est bien la nouvelle image qui répond. Je l'ai testé en local avant la PR : avec `0.0.1-local` il renvoie 0,
avec `9.9.9` il affiche `Version inattendue : {"status":"ok","version":"0.0.1-local"}` et renvoie 1.

**Permissions par job.** Le workflow commence par `permissions: {}` : aucun droit par défaut, chaque job déclare
seulement ce qu'il utilise.

| Job | Permissions | Usage |
|---|---|---|
| `image` | `contents: read`, `packages: write` | lire le code, pousser l'image |
| `deploy-recette`, `deploy-production` | `contents: read`, `packages: read` | récupérer les scripts, tirer l'image |
| `release` | `contents: write` | créer la release |
| `rollback` (rollback.yml) | `contents: read`, `packages: read` | récupérer les scripts, tirer l'image |

Aucun secret n'est écrit dans les fichiers : seul `secrets.GITHUB_TOKEN`, créé par GitHub pour chaque run, est utilisé.
Les valeurs qui viennent de l'extérieur (version, référence d'image, nom de l'auteur du commit, entrée `version` du
rollback) passent par des variables d'environnement et ne sont jamais collées directement dans le script : un nom de
commit piégé ne peut pas injecter de commande.

**Exécution (run CD #3, après la fusion de la PR #8)** : image 23 s, recette 10 s, puis le job de production attend
l'approbation.

![Production en attente d'approbation](docs/captures/jour2-etape7-attente-approbation.jpg)

![Approbation de la mise en production](docs/captures/jour2-etape7-revue-approbation.jpg)

Après approbation : production 16 s. Le job `release` est sauté, car ce n'est pas un tag.

![Pipeline complet](docs/captures/jour2-etape7-pipeline-complet.jpg)

![Résumé du déploiement en production](docs/captures/jour2-etape7-resume-production.jpg)

L'approbation permet aussi de refuser. La fusion de la PR #2 a lancé un run sur `main` (CD #4) pour le commit
`b790e1d`, alors que ce même commit allait partir en production avec le tag `v1.1.0`. J'ai refusé ce déploiement en
production, avec un commentaire, pour ne pas déployer deux fois la même chose.

![Historique des déploiements](docs/captures/jour2-historique-deploiements.jpg)

### 5. Release v1.1.0 (étape 8)

Job `release` : seulement sur un tag (`if: startsWith(github.ref, 'refs/tags/v')`), après `deploy-production`, avec
`permissions: contents: write`. Il lance `gh release create "$GITHUB_REF_NAME" --generate-notes --verify-tag` avec
`GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}`.

La PR #2 (champ priorité) a été fusionnée, puis le tag `v1.1.0` posé sur ce commit. Run CD #5 : image 37 s,
recette 13 s, approbation, production 13 s, release 4 s. La release est créée par `github-actions`, avec des notes
générées à partir des PR #2 et #8.

![Release v1.1.0](docs/captures/jour2-etape8-release-v1.1.0.jpg)

**Pourquoi une version MINOR (1.0.0 → 1.1.0) ?** En versionnement sémantique, on incrémente MAJOR quand l'API change
de façon incompatible, MINOR quand on ajoute une fonctionnalité compatible, et PATCH pour une correction compatible.
Le champ `priority` est une nouvelle fonctionnalité, et il est optionnel (`normale` par défaut) : un client qui ne
l'envoie pas continue de fonctionner, et les réponses ont simplement un champ de plus. Aucune route n'est supprimée ni
modifiée : c'est un ajout compatible, donc MINOR.

### 6. Retour arrière (étapes 9 et 10)

`.github/workflows/rollback.yml`, nommé « Rollback production » :

- déclenché à la main (`workflow_dispatch`) avec une entrée obligatoire `version`, dont le format `X.Y.Z` est vérifié ;
- environnement `production`, donc la même approbation qu'un déploiement normal ;
- `docker pull ghcr.io/faresfettah/vincitasks:<version>`, avec un message d'erreur explicite si l'image n'existe pas ;
- récupération du digest de l'image tirée, déploiement par digest, test de fumée sur la version demandée, puis résumé
  dans le Job Summary.

**L'incident.** Pour l'exercice, la 1.1.0 est déclarée défectueuse. J'ai cherché une vraie raison et je l'ai trouvée
en local (Docker, avec la base SQLite conservée entre deux conteneurs). La 1.0.0 crée la table `tasks` sans colonne
`priority`, et la 1.1.0 utilise `CREATE TABLE IF NOT EXISTS`, qui ne modifie pas une table qui existe déjà. Sur une
base créée en 1.0.0, `GET /tasks` et `POST /tasks` renvoient une erreur 500
(`table tasks has no column named priority`), alors que `/health` répond toujours 200 avec la bonne version : le test
de fumée ne voit rien. Dans le pipeline, la base est dans `/tmp` du conteneur et repart de zéro à chaque déploiement,
c'est pourquoi la CI n'a rien détecté.

**Chronologie (UTC, horodatages GitHub)** :

| Heure | Événement |
|---|---|
| 13:59:02 | Décision de revenir à la 1.0.0 |
| 13:59:28 | Actions › Rollback production › Run workflow avec `1.0.0` |
| 13:59:31 | Déploiement en production en attente d'approbation |
| 14:00:16 | Déploiement approuvé |
| 14:00:19 | Début du job (checkout, connexion, pull, déploiement) |
| 14:00:37 | **Test de fumée réussi sur la version 1.0.0** |

**Temps de restauration mesuré : 1 min 35 s (95 s).** Le digest redéployé est `sha256:bb2bcc9f…09c2`, exactement celui
de la 1.0.0 noté à l'étape 4.

![Rollback vers 1.0.0](docs/captures/jour2-etape10-rollback-1.0.0.jpg)

**Analyse.** Sur ces 95 s, la partie technique ne représente que 24 s (6 s de mise en route côté GitHub, 18 s de job).
Le reste, 71 s soit environ 75 %, est humain : 26 s pour aller lancer le workflow, puis 45 s d'attente de
l'approbation. C'est en plus un cas favorable : l'opérateur était déjà sur la page et le seul relecteur était
disponible tout de suite. Dans une vraie équipe, il faudrait ajouter le temps de détection de l'incident et le temps
de joindre un relecteur.

Deux pistes pour réduire ce temps :

1. **Retour arrière automatique.** Si le test de fumée de production échoue, le pipeline redéploie lui-même le digest
   précédent, déjà validé, sans attendre personne. Pour que ce déclencheur serve, le test de fumée doit aussi tester le
   métier (par exemple un `GET /tasks`) : il aurait détecté ce défaut-là.
2. **Raccourcir le chemin humain.** Plusieurs relecteurs d'astreinte sur l'environnement `production` au lieu d'une
   seule personne, une notification dès qu'une approbation est en attente, et une fiche réflexe avec la commande prête
   (`gh workflow run "Rollback production" -f version=1.0.0`).

La vraie correction sera une 1.1.1 (PATCH) qui ajoute la colonne si elle manque (`ALTER TABLE tasks ADD COLUMN priority ...`).

### 7. Difficultés et remarques

- **Environnements simulés** : chaque job tourne sur un runner neuf. Le conteneur y est démarré puis disparaît à la fin
  du job. Le déploiement et le test de fumée sont réels, mais rien ne reste en service.
- **Tag `sha-…` repoussé par le build du tag** (voir §2). Pour l'éviter, on pourrait n'activer `type=sha` que pour les
  branches.
- **Un même commit peut partir deux fois** (push sur `main`, puis tag) : ici j'ai refusé le premier. Un groupe
  `concurrency` sur la production, ou une production réservée aux tags, éviterait la question.
- **Premier `curl` du test de fumée** : `Connection reset by peer` pendant le démarrage de gunicorn. La boucle de
  20 essais espacés de 2 s absorbe ce délai.
- **Seul sur le dépôt** : je suis l'unique relecteur de `production`, donc « Prevent self-review » reste désactivé.
  Personne n'a commenté la PR #2 : je l'ai fusionnée sans relecture d'un pair pour pouvoir livrer la 1.1.0.

### Usage de l'IA (Jour 2)

Comme au Jour 1, j'ai travaillé avec Claude Code : rédaction du Dockerfile, des workflows et des scripts, tests en
local, pilotage de GitHub (PR, fusions, environnements) et rédaction de ce rapport. Les approbations de production ont
été cliquées depuis mon compte par l'assistant, avec mon accord explicite. Les mesures de temps viennent des
horodatages GitHub (API `deployments` et `jobs`).

## Jour 3 – Sécurité dans le pipeline (secrets, SAST, SCA)

Point de départ : `main` au commit `2ab168a` (fin du Jour 2). Tout le travail est passé par trois PR :

| PR | Contenu | Étapes |
|---|---|---|
| #10 | secrets externalisés, workflows durcis, gitleaks (CI et pre-commit), Dependabot | 3 à 6 |
| #22 | pipeline `security.yml` complet, `.gitleaksignore`, règle Semgrep maison | 4, 7, bonus |
| #23 (`fix/securite`) | tests de sécurité, corrections du code, dépendances, image, `.trivyignore` | 9 à 11 |

Les outils ont d'abord été lancés en local, avec les mêmes versions que dans la CI : gitleaks 8.30.1, bandit 1.9.4,
pip-audit 2.10.1, Trivy 0.76.1 et Semgrep 1.189.0.

### 1. Inventaire des secrets (étape 1)

`gitleaks git -v` sur tout l'historique (15 commits) et `bandit -r app wsgi.py` sur le code. Les trois valeurs
étaient dans `app/config.py`, ajoutées par le commit `4c6e176` du 15/12. Je ne recopie pas les valeurs ici : le dépôt
est public.

| Fichier et ligne | Règle gitleaks | Vrai secret ou faux positif ? | Justification |
|---|---|---|---|
| `app/config.py:8` (`SECRET_KEY`) | aucune (non détecté) | **Vrai secret** | Clé de signature des sessions Flask. Avec elle, on peut fabriquer un cookie de session valide. Bandit la signale (B105). |
| `app/config.py:9` (`STORAGE_ACCESS_KEY_ID`) | aucune (non détecté) | **Vrai secret** (identifiant de clé) | Identifiant de clé d'accès au stockage, au format AWS (`AKIA…`). Seul, il ne suffit pas, mais il donne la moitié de l'accès et désigne le compte visé. Trivy le signale (`aws-access-key-id`, CRITICAL). |
| `app/config.py:10` (`STORAGE_SECRET_ACCESS_KEY`) | `generic-api-key` | **Vrai secret** | Partie secrète de la clé de stockage (40 caractères aléatoires). Avec la ligne 9, elle donne un accès complet au stockage. Bandit la signale aussi (B105). |

Aucun faux positif dans les résultats : les trois alertes sont de vrais secrets. Ce qui pose problème, ce sont plutôt
les **faux négatifs**.

**gitleaks et bandit (B105) ne trouvent pas la même chose :**

| | gitleaks | bandit B105 |
|---|---|---|
| Ce qu'il analyse | tous les fichiers, **dans tout l'historique Git** | le code Python actuel uniquement (arbre syntaxique) |
| Comment il détecte | formats connus (expressions régulières) et entropie : une chaîne qui « a l'air aléatoire » | un texte en dur affecté à une variable dont le nom contient `password`, `secret`, `token`… |
| Ligne 8 | non : la valeur est une phrase lisible, son entropie est trop faible | **oui** : le nom contient `SECRET` |
| Ligne 9 | non : la règle AWS attend `AKIA` puis 16 caractères en base32 (`A-Z` et `2-7`), or la valeur contient `0` et `1` | non : `ACCESS_KEY_ID` ne contient aucun mot-clé |
| Ligne 10 | **oui** (`generic-api-key`) | **oui** |

Les deux outils sont donc complémentaires : gitleaks regarde la valeur, bandit regarde le nom de la variable. La
ligne 9 n'a été trouvée que par Trivy, dont la règle AWS est plus large. Conclusion : un seul outil ne suffit pas, et
la vraie protection reste de ne jamais écrire de secret dans le code.

### 2. Procédure de remédiation (étape 2)

Ce que je ferais si ces secrets étaient réels. Ordre important : **on révoque d'abord, on nettoie ensuite**. Le dépôt
est public, donc des robots ont pu récupérer les valeurs dans les minutes qui ont suivi le push.

1. **Révoquer et remplacer (dans l'heure, au plus tard sous 24 h, règle R1).**
   - Clé de stockage : la désactiver chez le fournisseur, en créer une nouvelle, puis supprimer l'ancienne.
   - `SECRET_KEY` : en générer une nouvelle. Toutes les sessions en cours deviennent invalides : les utilisateurs
     doivent se reconnecter, mais un cookie forgé avec l'ancienne clé ne marche plus.
   - Les nouvelles valeurs vont uniquement dans le coffre (ici le secret d'environnement GitHub `production`),
     jamais dans le code ni dans un message.
2. **Redéployer** avec les nouvelles valeurs, puis vérifier que l'application répond (test de fumée).
3. **Prévenir les bonnes personnes**, en privé et pas dans une issue du dépôt public :
   - le RSSI, responsable de la règle R1 ;
   - le responsable du compte de stockage ;
   - l'équipe, pour que personne ne réutilise les anciennes valeurs ;
   - le DPO si des données personnelles ont pu être lues. Il décide d'une notification à la CNIL, qui doit être faite
     sous 72 h (RGPD, article 33).
4. **Vérifier s'il y a eu une utilisation frauduleuse**, sur la période d'exposition : du push de `4c6e176` (15/12)
   jusqu'à la révocation.
   - Journaux d'accès du stockage (type CloudTrail), filtrés sur l'identifiant de la clé : adresses IP inconnues,
     listes de fichiers, téléchargements, suppressions, nouveaux objets.
   - Facturation : un pic de trafic ou de stockage est un indice.
   - Côté application : sessions ou actions qui ne correspondent à aucune vraie connexion.
   - Côté GitHub : alertes de *secret scanning*, forks et clones récents (Insights › Traffic).
5. **Empêcher que ça recommence** : secrets lus depuis l'environnement (étape 3), gitleaks en pre-commit et en CI,
   *push protection* (étape 4).

**Faut-il réécrire l'historique Git** (`git filter-repo` ou BFG, puis `push --force`) ?

- **Avantages** : la valeur disparaît du dépôt pour les prochains clones. Le scan complet de gitleaks redevient
  vert sans fichier d'exception. Il y a moins de risque qu'on la retrouve par hasard.
- **Risques** :
  - Tous les SHA à partir de `4c6e176` changent. Les clones, les forks et les PR ouvertes sont cassés, et chacun doit
    recloner.
  - Il faut désactiver le ruleset le temps du `push --force`, alors qu'il l'interdit justement.
  - Les tags `v1.0.0` et `v1.1.0`, les images `sha-…` sur GHCR et les SHA cités dans ce rapport ne correspondent
    plus à rien.
- **Ce que ça ne règle pas** : le secret a déjà été publié. Il reste dans les forks, dans les clones existants, dans
  le cache de GitHub (un commit reste consultable par son SHA tant que le support GitHub ne l'a pas purgé), dans les
  archives publiques et chez les robots qui l'ont déjà copié. **Seule la révocation protège vraiment.**

Mon choix : **pas de réécriture**. Les secrets sont considérés comme révoqués, et l'empreinte de celui que gitleaks
détecte est documentée dans `.gitleaksignore`, avec la date de révocation (voir §4).

### 3. Externalisation des secrets (étape 3, PR #10)

- `app/config.py` : les trois valeurs sont lues avec `os.environ.get("SECRET_KEY", "")` (même chose pour les deux
  clés de stockage). Il n'y a plus aucune valeur dans le code.
- Secret d'environnement `SECRET_KEY` créé sur `production`. La valeur, aléatoire et longue de 64 caractères, a été
  copiée dans le presse-papier puis collée directement dans GitHub. Elle n'a jamais été affichée ni commitée.
- `scripts/deploy.sh` : `docker run ... -e SECRET_KEY "${IMAGE}"`. Avec `-e NOM` sans `=valeur`, Docker reprend la
  variable de l'environnement du job, donc la valeur n'apparaît jamais dans la commande ni dans les logs.
- `cd.yml` (job `deploy-production`) et `rollback.yml` passent `SECRET_KEY: ${{ secrets.SECRET_KEY }}` dans le
  bloc `env:` de l'étape de déploiement.
- Tests : `9 passed`. Deux tests vérifient en plus que la configuration ne contient plus de secret en dur et qu'elle
  lit bien l'environnement. Sur l'ancien `config.py`, ces deux tests échouent (voir §9).

### 4. gitleaks en CI et avant chaque commit (étape 4)

**En CI** : job `secrets` dans `security.yml`. Il utilise `gitleaks/gitleaks-action` épinglée par SHA, gitleaks
8.30.1 et `fetch-depth: 0` pour récupérer tout l'historique.

**Pourquoi le job reste rouge alors que les secrets ont été retirés du code ?** Parce qu'ils sont toujours dans
l'historique : le commit `4c6e176` contient encore la valeur, et gitleaks lit tous les commits, pas seulement la
version actuelle. Corriger le code ne corrige pas le passé.

Détail que j'ai découvert en le testant : gitleaks-action ne scanne pas la même chose selon l'événement.

- Sur `push` et `pull_request`, elle ne scanne que les commits nouveaux. La PR #10 et le push sur `main` étaient
  donc verts.
- Sur `workflow_dispatch` et `schedule`, elle scanne tout l'historique. Le run *Sécurité* n° 4, lancé à la main, a
  échoué sur `generic-api-key` dans `4c6e176`.

![gitleaks rouge sur l'historique complet](docs/captures/jour3-etape4-gitleaks-historique-rouge.jpg)

**`.gitleaksignore`** (PR #22) : il contient l'empreinte
`4c6e176e8d7235c912b989f6a38bb5caf3ee6c70:app/config.py:generic-api-key:10`, avec en commentaire le secret concerné,
la date de révocation (17/12/2026) et qui l'a révoqué. Je n'y ai mis que les secrets révoqués : une nouvelle fuite
aurait une autre empreinte et ferait échouer le job. Après cet ajout, `gitleaks git` en local ne trouve plus rien
sur les 19 commits.

**Avant chaque commit** : `.pre-commit-config.yaml` avec le hook `gitleaks`, épinglé sur le commit du tag v8.30.1,
puis `pre-commit install`. J'ai essayé de commiter un faux jeton `ghp_…` : le commit est refusé (règle `github-pat`,
code de sortie 1). Le fichier a ensuite été supprimé et rien n'a été commité.

![pre-commit refuse le commit](docs/captures/jour3-etape4-precommit-refus.jpg)

**Secret scanning et push protection** : activés dans Settings › Advanced Security.

![Secret Protection et Push protection](docs/captures/jour3-etape4-secret-protection.jpg)

### 5. Durcissement des workflows (étape 5, PR #10)

| Mesure | `ci.yml` | `cd.yml` | `rollback.yml` | `security.yml` |
|---|---|---|---|---|
| `permissions: {}` en tête, droits donnés job par job | oui (`contents: read`) | oui (`packages: write` seulement pour `image`, `packages: read` pour les déploiements, `contents: write` seulement pour `release`) | oui | oui (`security-events: write` seulement pour Semgrep et CodeQL) |
| `persist-credentials: false` sur chaque checkout | oui | oui | oui | oui |
| Actions épinglées par SHA complet, version en commentaire | oui | oui | oui | oui (et l'image Semgrep par digest) |
| Aucun `${{ github.event... }}` directement dans un `run:` | oui | oui (l'auteur du commit passe par `env: AUTHOR`) | oui | oui |

Exemple : `actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4.4.0`.

Pourquoi épingler par SHA ? Un tag comme `v4` peut être déplacé vers un autre commit, alors qu'un SHA ne le peut
pas. Ce n'est pas théorique : en mars 2026, des tags de `aquasecurity/trivy-action` ont été réécrits pour pointer
vers du code malveillant. J'ai épinglé la v0.36.0 sur un commit vérifié (`ed142fd…`).

Avant le durcissement, Semgrep remontait 16 alertes `github-actions-mutable-action-tag` (9 dans `cd.yml`, 5 dans
`ci.yml`, 2 dans `rollback.yml`). Après, il n'en remonte plus aucune.

### 6. Dependabot (étape 6)

`.github/dependabot.yml` couvre `pip`, `github-actions` et `docker`, chaque semaine le lundi. Dependabot a ouvert
11 PR (#11 à #21) : Python 3.12 vers 3.15, gunicorn 27, requests, pytest, ruff, werkzeug et plusieurs actions. Je ne
les ai **pas fusionnées**.

![PR ouvertes par Dependabot](docs/captures/jour3-etape6-dependabot-prs.jpg)

Observations :

- Pour les actions, Dependabot met à jour le SHA épinglé **et** le commentaire de version. Exemple, PR #17 :
  `docker/login-action@8aa5831… # v4.8.0`.
- Plusieurs PR sont des montées de version majeure (`gitleaks-action` v3, `upload-artifact` v7, `login-action` v4).
  Il faut lire les notes de version avant de les fusionner.
- #13 (requests) et #16 (werkzeug) recoupent les corrections de l'étape 10.

Semgrep signalait aussi `dependabot-missing-cooldown` (3 alertes). J'ai donc ajouté `cooldown: default-days: 7` :
une nouvelle version doit avoir 7 jours avant que Dependabot la propose. Si elle est piégée, comme les tags de
trivy-action, la communauté a le temps de s'en rendre compte. Les mises à jour de sécurité ne sont pas retardées.
Effet visible juste après : Dependabot a remplacé la PR #11 (Python 3.15) par la #24 (Python 3.13), et la #15
(ruff 0.17.7) par la #25 (ruff 0.17.6).

### 7. Pipeline `security.yml` (étape 7, PR #22)

Déclencheurs : `push` et `pull_request` sur `main`, `schedule` (`"0 6 * * 1"`, le lundi à 6 h UTC) et
`workflow_dispatch`. Les jobs tournent en parallèle :

| Job (nom du check) | Outil | Bloquant | Résultat produit |
|---|---|---|---|
| `secrets` – Secrets (gitleaks) | gitleaks 8.30.1, historique complet | oui | log + `gitleaks-results.sarif` |
| `sast` – SAST (Semgrep) | conteneur Semgrep (digest épinglé), `p/python`, `p/owasp-top-ten` et ma règle `.semgrep/` | non (envoie le SARIF) | onglet Security › Code scanning (`upload-sarif@v3`, `security-events: write`) |
| `bandit` – SAST Python (Bandit) | `bandit -r app wsgi.py --severity-level medium` | oui | log |
| `sca` – SCA (pip-audit et Trivy) | `pip-audit -r requirements.txt`, puis Trivy `fs` (HIGH,CRITICAL, `ignore-unfixed`, `exit-code 1`) | oui | log |
| `image` – Image (Trivy et SBOM) | `docker build --pull`, Trivy `image` (mêmes seuils), SBOM CycloneDX | oui | log + artefact `sbom-cyclonedx` gardé **90 jours** |
| `codeql` – SAST (CodeQL) | CodeQL `security-extended` (bonus) | non | Code scanning |

Le Trivy `fs` et le SBOM ont `if: success() || failure()` : ils tournent même si l'étape d'avant a échoué. Comme ça,
un run rouge donne quand même toute la liste des problèmes.

![SBOM archivé 90 jours](docs/captures/jour3-etape7-sbom-artefact-90j.jpg)

### 8. Checks obligatoires et liste des problèmes (étape 8)

J'ai ajouté `Secrets (gitleaks)`, `SAST Python (Bandit)`, `SCA (pip-audit et Trivy)` et `Image (Trivy et SBOM)`
aux checks obligatoires du ruleset `protection-main`, en plus des 3 checks du Jour 1. GitHub demande une confirmation
par code e-mail pour modifier un ruleset : je l'ai saisi moi-même.

![Les 7 checks obligatoires](docs/captures/jour3-etape8-checks-requis.jpg)

Sur le code de `main` (`1e16a3a`, juste après la PR #22), le run *Sécurité* n° 16 est **rouge** : Bandit, SCA et
Image échouent. gitleaks est vert sur ce push (seulement les nouveaux commits, voir §4), mais rouge sur un scan
complet.

![Sécurité rouge sur main](docs/captures/jour3-etape8-securite-main-rouge.jpg)

Liste des problèmes trouvés :

| Outil | Règle ou CVE | Fichier | Sévérité |
|---|---|---|---|
| gitleaks (historique) | `generic-api-key` | `app/config.py:10` (commit `4c6e176`) | secret |
| Trivy fs (avant PR #10) | `aws-access-key-id` | `app/config.py:9` | CRITICAL |
| bandit | B105 `hardcoded_password_string` (×2, avant PR #10) | `app/config.py:8` et `:10` | Low |
| bandit | B608 injection SQL (requête construite par concaténation) | `app/routes.py:71` | Medium |
| bandit | B506 `yaml.load` non sûr | `app/routes.py:79` | Medium |
| bandit | B104 écoute sur toutes les interfaces (`0.0.0.0`) | `wsgi.py:6` | Medium |
| Semgrep | `tainted-sql-string` | `app/routes.py:71` | Error |
| Semgrep | `avoid-pyyaml-load` | `app/routes.py:79` | Error |
| Semgrep | `avoid_app_run_with_bad_host` | `wsgi.py:6` | Warning |
| Semgrep (ma règle) | `vincitasks-debug-interdit` (`debug=True`) | `wsgi.py:6` | Error |
| Semgrep | `dependabot-missing-cooldown` (×3) | `.github/dependabot.yml:5, 12, 19` | Warning |
| CodeQL | Deserialization of user-controlled data | `app/routes.py:79` | Critical |
| CodeQL | SQL query built from user-controlled sources | `app/routes.py:72` | High |
| CodeQL | Flask app is run in debug mode | `wsgi.py:6` | High |
| pip-audit | Flask 3.0.3 : CVE-2026-27205 | `requirements.txt` | (corrigé en 3.1.3) |
| pip-audit | Werkzeug 3.0.3 : CVE-2024-49766, CVE-2024-49767, CVE-2025-66221, CVE-2026-21860, CVE-2026-27199, CVE-2026-102598 | `requirements.txt` | (corrigé en 3.1.9) |
| pip-audit | Jinja2 3.1.4 : CVE-2024-56326, CVE-2024-56201, CVE-2025-27516 | `requirements.txt` | (corrigé en 3.1.6) |
| pip-audit | requests 2.31.0 : CVE-2024-35195, CVE-2024-47081, CVE-2026-25645 | `requirements.txt` | (corrigé en 2.33.0) |
| Trivy image | libc-bin, libc6 : CVE-2026-136270 | image (Debian 13) | HIGH |
| Trivy image | libssl3t64, openssl, openssl-provider-legacy : CVE-2026-107494, CVE-2026-124709 | image | HIGH |
| Trivy image | libzstd1 : CVE-2026-124851 | image | HIGH |
| Trivy image | login.defs, passwd : CVE-2026-150246 | image | HIGH |

En tout, pip-audit remonte 14 avis (13 CVE) sur 4 paquets, et Trivy image 11 HIGH (`Total: 11 (HIGH: 11, CRITICAL: 0)`),
tous corrigeables. Remarque : avec le seuil HIGH,CRITICAL, Trivy `fs` ne bloque pas sur les dépendances Python, parce
que les 13 CVE qu'il voit sont LOW ou MEDIUM. C'est pip-audit, sans seuil, qui bloque. Les deux outils se complètent.

Dans **Security › Code scanning**, il y a 10 alertes ouvertes sur `main` : 3 de CodeQL et 7 de Semgrep.

![Code scanning : 10 alertes](docs/captures/jour3-etape8-code-scanning-10-alertes.jpg)

### 9. Corrections avec tests de non-régression (étape 9, PR #23)

Sur la branche `fix/securite`, j'ai d'abord commité `tests/test_security.py` seul (commit `179949f`). Il contient
8 tests :

- injection SQL : `q=' OR '1'='1` doit renvoyer `[]`, et un titre avec une apostrophe doit encore marcher ;
- import YAML : un objet Python (`!!python/object/apply:os.system`) doit être refusé (400), un document qui n'est
  pas une liste aussi, et un import normal doit encore marcher ;
- `wsgi.py` lancé directement : pas de `debug`, et pas d'écoute sur `0.0.0.0` ;
- configuration : aucun secret en dur, lecture depuis l'environnement.

Avant correction :

```text
FAILED tests/test_security.py::test_recherche_injection_sql_ne_renvoie_aucune_tache
FAILED tests/test_security.py::test_recherche_injection_sql_ne_casse_pas_la_requete
FAILED tests/test_security.py::test_import_yaml_refuse_un_objet_python - asse...
FAILED tests/test_security.py::test_import_yaml_refuse_un_document_qui_n_est_pas_une_liste
FAILED tests/test_security.py::test_serveur_de_dev_sans_debug_ni_ecoute_sur_toutes_les_interfaces
========================= 5 failed, 3 passed in 0.23s ==========================
```

Les deux tests de configuration passent déjà, car la PR #10 avait corrigé `config.py`. Sur l'ancien `config.py`, ils
échouent bien tous les deux (`2 failed`). Dans GitHub, le premier push de la PR #23 (ce seul commit) donne le run CI
`50065199528` **rouge** (Tests 3.11 et 3.12).

Les corrections (commit `badd09d`) :

- `app/routes.py`, recherche : requête paramétrée `WHERE title LIKE ?` avec `(f"%{q}%",)`. La saisie n'est plus
  jamais interprétée comme du SQL.
- `app/routes.py`, import : `yaml.safe_load` (pas de construction d'objets Python). Un document invalide renvoie 400,
  et un document qui n'est pas une liste aussi.
- `wsgi.py` : `app.run(host="127.0.0.1", port=8000)`, sans `debug=True`. En production, c'est gunicorn qui sert
  l'application, ce bloc ne sert qu'en local.

Après correction : `17 passed` (les 9 tests du Jour 1 et 2, plus les 8 nouveaux). CI et *Sécurité* passent au
**vert** sur la PR, puis sur `main` après la fusion (commit `c58d726`, run *Sécurité* n° 25 : les 6 jobs sont verts,
« Aucune fuite détectée »).

![Sécurité verte sur main](docs/captures/jour3-etape9-securite-main-vert.jpg)

Dans Code scanning, les 10 alertes passent à **« fermé comme résolu »** (0 ouverte). GitHub les ferme tout seul quand
le scan suivant ne les retrouve plus.

![Code scanning : 0 alerte ouverte](docs/captures/jour3-etape9-code-scanning-0-ouverte.jpg)

### 10. Dépendances (étape 10)

| Paquet | Avant | Après | CVE corrigées |
|---|---|---|---|
| Flask | 3.0.3 | 3.1.3 | 1 |
| Werkzeug | 3.0.3 | 3.1.9 | 6 |
| Jinja2 | 3.1.4 | 3.1.6 | 3 |
| requests | 2.31.0 | 2.34.2 | 3 |
| gunicorn | 22.0.0 | 22.0.0 | aucune connue |
| PyYAML | 6.0.2 | 6.0.2 | aucune connue |

J'ai pris la plus petite version qui corrige tout, sans changer de version majeure. Résultat :
`pip-audit -r requirements.txt` affiche `No known vulnerabilities found`, et les 17 tests passent. Je n'ai pas
pris gunicorn 27 (PR Dependabot #12) : il n'y a pas de CVE sur la 22, et c'est une montée majeure à tester à part.

Image : les 11 CVE HIGH viennent des paquets Debian de `python:3.12-slim`, qui ont tous un correctif. J'ai ajouté
dans l'étape finale du Dockerfile `apt-get update && apt-get upgrade -y --no-install-recommends`, puis la
suppression des listes apt. Trivy image passe à **0** HIGH/CRITICAL. Coût : l'image passe de 196 Mo à 237 Mo. Elle
tourne toujours en UID 10001.

### 11. Exception documentée : `.trivyignore` (étape 11)

Il reste dans l'image 4 CVE SQLite (`libsqlite3-0` 3.46.1-7+deb13u2) **sans correctif Debian** à ce jour. Le pipeline
les masque déjà avec `ignore-unfixed`, mais SQLite est la seule bibliothèque système que VinciTasks utilise vraiment.
Je les ai donc documentées dans `.trivyignore` plutôt que de les laisser passer sans rien dire :

| ID | Ce que c'est | Pourquoi c'est acceptable ici |
|---|---|---|
| CVE-2026-119373 | FTS5 : débordement de tas (déni de service) | VinciTasks ne crée aucune table FTS5 |
| CVE-2026-119374 | FTS5 : exécution de code via un index corrompu | idem |
| CVE-2026-119379 | extension `session` : changeset forgé | extension non utilisée |
| CVE-2026-119586 | commande `.recover` de l'outil `sqlite3` | l'outil n'est pas installé dans l'image |

Chaque entrée a `exp:2027-01-16`, soit **30 jours** maximum (règle R8). Le fichier indique la justification et
« Validé par : RSSI VinciTasks (validation fictive pour le TP), le 2026-12-17 ». Après le 16/01, Trivy les signale de
nouveau et le pipeline redevient rouge : l'exception doit être revue, elle ne peut pas être oubliée.

### 12. Matrice PSSI (étape 12)

| Règle | Contrôle automatisé | Où dans le pipeline | Preuve produite | Limite ou risque résiduel |
|---|---|---|---|---|
| **R1** Pas de secret dans le code ni l'historique ; révocation sous 24 h | gitleaks (historique complet), hook pre-commit gitleaks, Secret scanning et Push protection GitHub, Trivy (secrets dans le code et l'image) | poste du développeur (pre-commit) ; push GitHub (push protection) ; job `secrets` (PR, push, lundi 6 h) ; jobs `sca` et `image` | log du job, `gitleaks-results.sarif`, alertes Secret scanning, capture du refus pre-commit | Les détecteurs ratent des secrets : 2 sur 3 ont échappé à gitleaks. Le hook peut être contourné (`--no-verify`) ou pas installé. **La révocation sous 24 h n'est pas automatisée** : c'est une procédure humaine (§2). Les anciennes valeurs restent dans l'historique. |
| **R2** Revue par un autre que l'auteur + approbation tracée | ruleset : PR obligatoire, conversations résolues ; environnement `production` avec relecteur obligatoire | fusion sur `main` ; job `deploy-production` | historique des PR et des déploiements (qui a approuvé, quand) | **Partiellement couverte** : je suis seul, donc 0 approbation obligatoire sur les PR, et je m'approuve moi-même en production. Proposition : en équipe, 1 approbation minimum, CODEOWNERS obligatoires et « Prevent self-review » sur `production`. |
| **R3** Aucune vulnérabilité HIGH/CRITICAL corrigeable | pip-audit (bloquant), Trivy fs et image (HIGH,CRITICAL, `ignore-unfixed`, `exit-code 1`), Dependabot | jobs `sca` et `image`, checks obligatoires ; Dependabot chaque lundi | logs des jobs, PR Dependabot | Une CVE publiée entre deux scans n'est vue qu'au scan suivant (au plus tard le lundi). Les alertes Dependabot sont désactivées sur le dépôt. `ignore-unfixed` laisse passer ce qui n'a pas de correctif (documenté en R8). |
| **R4** Analyse automatique à chaque changement ; MEDIUM et plus bloque | Bandit `--severity-level medium` (bloquant), Semgrep et CodeQL (SARIF) | jobs `bandit`, `sast`, `codeql` sur chaque PR et push | log Bandit, alertes Code scanning | Semgrep et CodeQL ne sont **pas bloquants** (comme demandé dans le TP) : une alerte MEDIUM venant d'eux ne bloque pas la fusion. Proposition : ajouter CodeQL aux checks obligatoires, ou faire échouer Semgrep sur les règles `ERROR`. |
| **R5** Image de base minimale et maintenue, non-root, scannée avant publication | Dockerfile `python:3.12-slim` multi-stage, `USER 10001`, `apt-get upgrade` ; Trivy image | job `image` de `security.yml` | log Trivy image | **L'image publiée sur GHCR par `cd.yml` est reconstruite à part**, elle n'est pas scannée avant le push : le scan porte sur un build jumeau. La base n'est pas épinglée par digest. Proposition : dans `cd.yml`, construire, scanner avec Trivy, puis pousser seulement si c'est vert, et épingler la base par digest. |
| **R6** SBOM produit et conservé pour chaque version livrée | Trivy, format CycloneDX | job `image` de `security.yml` | artefact `sbom-cyclonedx` (90 jours) | Le SBOM est produit à chaque push, mais il n'est pas lié à la version livrée (tag) et il disparaît après 90 jours. Proposition : générer le SBOM dans le job `release` de `cd.yml`, l'attacher à la Release GitHub et le signer (cosign attest). |
| **R7** Moindre privilège ; secrets dans un coffre | `permissions: {}` puis droits par job, `persist-credentials: false`, actions épinglées par SHA ; secret d'environnement `production` | tous les workflows | fichiers YAML relus en PR ; Semgrep (`mutable-action-tag`) | Les secrets GitHub ne sont pas un vrai coffre : pas de rotation automatique, et pas de journal de qui lit le secret. `SECRET_KEY` est visible avec `docker inspect` sur l'hôte. Proposition : un coffre (Vault, Azure Key Vault) avec authentification OIDC et rotation. |
| **R8** Exception justifiée, validée par le RSSI, 30 jours maximum | `.trivyignore` avec `exp:` (Trivy réactive la CVE à expiration) ; `.gitleaksignore` | jobs `sca` et `image` ; job `secrets` | fichiers versionnés, avec justification et date ; historique Git de qui les a modifiés | La validation par le RSSI est **déclarative** (un commentaire, fictif dans le TP). Rien n'empêche un développeur d'ajouter une ligne. `.gitleaksignore` n'a pas d'expiration (normal pour un secret révoqué). Proposition : CODEOWNERS RSSI sur ces deux fichiers, avec revue obligatoire. |
| **R9** DAST sur la recette avant la production | **non couverte** | — | — | Aucun scan dynamique aujourd'hui. Proposition (Jour 4) : un job OWASP ZAP *baseline* contre la recette, entre `deploy-recette` et `deploy-production` dans `cd.yml`, bloquant sur les alertes HIGH. |
| **R10** Journaux et preuves conservés au moins 90 jours | rétention des artefacts (SBOM : `retention-days: 90`) ; logs Actions (90 jours par défaut) ; alertes Code scanning ; historique des déploiements | GitHub | artefacts du run (le SBOM du run n° 16 expire le 17/03/2027) | Tout est chez GitHub, et la durée est pile au minimum. Si le dépôt est supprimé, les preuves disparaissent avec lui. Proposition : exporter logs, SARIF et SBOM vers un stockage d'archive externe (avec verrouillage en écriture). |

### Bonus

**CodeQL `security-extended` comparé à Semgrep.**

- CodeQL a trouvé les 3 vraies failles : désérialisation YAML (Critical), injection SQL (High) et `debug=True`
  (High).
- Semgrep (`p/python` et `p/owasp-top-ten`) a trouvé l'injection SQL, `yaml.load` et l'écoute sur `0.0.0.0`, mais
  **pas** `debug=True`. Bandit non plus (B201), car l'application vient de `create_app()` et pas d'un `Flask()`
  visible.
- CodeQL suit le flux des données (d'où vient la valeur), il est plus précis, mais plus lent (44 s contre 30 s
  sur le run n° 25, et l'écart grandit avec la taille du code). Semgrep cherche des motifs : il est rapide, couvre aussi le YAML des workflows et de
  Dependabot, et on peut écrire ses propres règles facilement.

**Règle Semgrep maison** : `.semgrep/vincitasks.yml`, règle `vincitasks-debug-interdit` (ERROR, CWE-489). Elle
détecte `$APP.run(..., debug=True, ...)`, `$APP.debug = True` et `$APP.config["DEBUG"] = True`. Elle a bien trouvé
`wsgi.py:6` avant la correction, et ne trouve plus rien après.

**cosign** : pas fait par manque de temps. La piste serait `cosign sign` en mode *keyless* (OIDC GitHub) dans
`cd.yml` après le push sur GHCR, avec `id-token: write` sur ce seul job. Il faudrait ensuite vérifier la signature
avant chaque déploiement.

### Difficultés et remarques

- **gitleaks vert puis rouge** : au début je ne comprenais pas pourquoi le job était vert sur la PR et rouge en
  lancement manuel. C'est le comportement de gitleaks-action (§4) : il faut lancer un scan complet pour voir
  l'historique.
- **Faux négatifs** : 2 secrets sur 3 ne sont pas vus par gitleaks. Je ne me fierais pas à un seul outil.
- **Tags de trivy-action compromis** (mars 2026) : il a fallu vérifier dans les notes de version quel commit était
  sain avant de l'épingler.
- **Taille de l'image** : `apt-get upgrade` ajoute 41 Mo. La vraie solution serait une image de base plus récente,
  reconstruite souvent.
- **Modifier les checks obligatoires** demande une confirmation par code e-mail (« sudo mode » de GitHub).
- Les annotations des runs préviennent que Node.js 20 et CodeQL Action v3 seront bientôt dépréciés : c'est à
  prévoir dans les PR Dependabot.

### Usage de l'IA (Jour 3)

J'ai travaillé avec Claude Code, comme aux jours précédents : lancement des scans en local, écriture des workflows,
des tests et des corrections, pilotage de GitHub (PR, fusions, captures) et rédaction de ce rapport. J'ai fait
moi-même les actions sensibles : saisie du code de confirmation GitHub pour le ruleset, collage de `SECRET_KEY` dans
l'environnement `production`, push de la branche `fix/securite`. Aucune valeur de secret n'a été affichée, ni dans la
conversation ni dans le dépôt.

## Jour 4 – DAST, non-régression, performance du pipeline
