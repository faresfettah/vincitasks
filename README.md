[![CI](https://github.com/faresfettah/vincitasks/actions/workflows/ci.yml/badge.svg)](https://github.com/faresfettah/vincitasks/actions/workflows/ci.yml)
[![Sécurité](https://github.com/faresfettah/vincitasks/actions/workflows/security.yml/badge.svg)](https://github.com/faresfettah/vincitasks/actions/workflows/security.yml)
[![CD](https://github.com/faresfettah/vincitasks/actions/workflows/cd.yml/badge.svg)](https://github.com/faresfettah/vincitasks/actions/workflows/cd.yml)
[![DAST](https://github.com/faresfettah/vincitasks/actions/workflows/dast.yml/badge.svg)](https://github.com/faresfettah/vincitasks/actions/workflows/dast.yml)

# VinciTasks

API de gestion de tâches utilisée comme fil rouge du module **CI/CD – M1** (Mastère DevOps, Sup de Vinci 2026-2027).

## Lancer en local

```bash
python -m venv .venv
source .venv/bin/activate        # Windows : .venv\Scripts\activate
pip install -r requirements-dev.txt
pytest                           # tests
ruff check .                     # analyse de style
python wsgi.py                   # API sur http://localhost:8000
```

## Points d'entrée

| Méthode | Route | Rôle |
|---|---|---|
| GET | /health | État et version de l'application |
| GET | /tasks | Liste des tâches |
| POST | /tasks | Crée une tâche `{"title": "..."}` |
| GET | /tasks/<id> | Détail d'une tâche |
| POST | /tasks/<id>/done | Marque une tâche comme terminée |
| GET | /tasks/search?q= | Recherche par titre |
| POST | /tasks/import | Import YAML d'une liste de titres |

## Pipeline CI/CD

| Workflow | Déclencheur | Rôle |
|---|---|---|
| [CI](.github/workflows/ci.yml) | PR, push sur `main` | Lint (ruff) et tests (Python 3.11 et 3.12) |
| [Sécurité](.github/workflows/security.yml) | PR, push sur `main`, chaque lundi | gitleaks, Bandit, Semgrep, CodeQL, pip-audit, Trivy (code et image), SBOM CycloneDX |
| [CD](.github/workflows/cd.yml) | push sur `main`, tags `v*.*.*` | Image sur GHCR, recette, scan Trivy de l'image publiée, production (avec approbation), release |
| [DAST](.github/workflows/dast.yml) | après le CD, ou à la main | Scan OWASP ZAP *baseline* de l'application démarrée ; décisions dans `zap-rules.tsv` |
| [Rollback](.github/workflows/rollback.yml) | à la main | Redéploie une version précédente en production |
| [Indicateurs DORA](.github/workflows/dora.yml) | à la main, chaque lundi | `scripts/dora.py` : indicateurs DORA et SLO de la CI |

Une fusion qui ne modifie que de la documentation (`*.md`, `docs/`) ne relance ni la CI, ni Sécurité, ni le CD.
