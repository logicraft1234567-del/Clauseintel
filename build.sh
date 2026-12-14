#!/usr/bin/env bash
# Render build command:  bash build.sh

# - collectstatic must run at build time so WhiteNoise has the hashed manifest to serve.
# - migrate creates/updates every table (auth_user, workspaces, documents...) in the PostgreSQL database named by DATABASE_URL.
#   Forgetting this step is what causes "OperationalError: no such table: auth_user".

# collectstatic must run at build time so WhiteNoise has the hashed manifest to serve.

set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input

python manage.py migrate --no-input
