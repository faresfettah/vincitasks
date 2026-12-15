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

## Jour 3 – Sécurité dans le pipeline (secrets, SAST, SCA)

## Jour 4 – DAST, non-régression, performance du pipeline
