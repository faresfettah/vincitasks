# syntax=docker/dockerfile:1

# ---------- Étape 1 : installation des dépendances ----------
FROM python:3.13-slim AS build
WORKDIR /src
# requirements.txt d'abord : tant qu'il ne change pas, cette couche reste en cache.
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ---------- Étape 2 : image finale ----------
FROM python:3.13-slim
# Correctifs de sécurité Debian publiés après la construction de l'image de base
# (Trivy trouvait 11 CVE HIGH corrigées dans libc, openssl, libzstd, passwd : règle R3).
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/*
# Utilisateur sans privilèges (UID/GID 10001).
RUN groupadd --gid 10001 vincitasks \
 && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin vincitasks
# On ne récupère que les paquets installés à l'étape build (pas pip, pas de cache).
COPY --from=build /install /usr/local
WORKDIR /app
COPY app/ ./app/
COPY wsgi.py .

# Version injectée au build. Déclarée à la fin pour ne pas invalider le cache des couches précédentes.
ARG APP_VERSION=dev
ENV APP_VERSION=${APP_VERSION} \
    VINCITASKS_DB=/tmp/vincitasks.db \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

USER 10001:10001
EXPOSE 8000
# python:3.12-slim n'a pas curl : le test de santé passe par Python.
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status == 200 else 1)"]
CMD ["gunicorn", "-b", "0.0.0.0:8000", "wsgi:app"]
