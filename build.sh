#!/usr/bin/env bash
# Render build command:  bash build.sh
<<<<<<< HEAD
# - collectstatic must run at build time so WhiteNoise has the hashed manifest to serve.
# - migrate creates/updates every table (auth_user, workspaces, documents...) in the PostgreSQL database named by DATABASE_URL.
#   Forgetting this step is what causes "OperationalError: no such table: auth_user".
=======
# collectstatic must run at build time so WhiteNoise has the hashed manifest to serve.
>>>>>>> 088de0a1705a7c4b935c3d8f353d025ca675ef6a
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
<<<<<<< HEAD
python manage.py migrate --no-input
=======
>>>>>>> 088de0a1705a7c4b935c3d8f353d025ca675ef6a
