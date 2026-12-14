#!/usr/bin/env bash
# Render build command:  bash build.sh
# collectstatic must run at build time so WhiteNoise has the hashed manifest to serve.
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
