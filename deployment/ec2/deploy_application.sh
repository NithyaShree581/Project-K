#!/usr/bin/env bash
set -euo pipefail
REPO=/opt/project-k-repo
install -d -o projectk -g projectk /opt/project-k/backend /var/www/project-k
install -d -o projectk -g projectk /opt/project-k/backend/uploads
cp -a "$REPO/backend/app" "$REPO/backend/requirements.txt" /opt/project-k/backend/
python3 -m venv /opt/project-k/venv
/opt/project-k/venv/bin/pip install --upgrade pip
/opt/project-k/venv/bin/pip install -r /opt/project-k/backend/requirements.txt
cd "$REPO/frontend"
npm ci
npm run build
cp -a dist/. /var/www/project-k/
chown -R projectk:projectk /opt/project-k/backend /opt/project-k/venv /var/www/project-k
systemctl daemon-reload
systemctl enable --now project-k
systemctl restart project-k
systemctl restart nginx
