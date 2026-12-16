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

## Jour 4 – DAST, non-régression, performance du pipeline
