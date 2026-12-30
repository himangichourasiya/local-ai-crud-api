#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CURRENT_USER="$(id -un)"
SERVICE_NAME="ai-crud-api.service"
TARGET_PATH="/etc/systemd/system/${SERVICE_NAME}"

if [[ ! -x "${PROJECT_DIR}/.venv/bin/uvicorn" ]]; then
  echo "Error: ${PROJECT_DIR}/.venv/bin/uvicorn not found."
  echo "Create the virtual environment and install dependencies first:"
  echo "  python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt"
  exit 1
fi

echo "Installing ${SERVICE_NAME} for user '${CURRENT_USER}' at '${PROJECT_DIR}'..."
sed   -e "s|<YOUR_USER>|${CURRENT_USER}|g"   -e "s|<PROJECT_PATH>|${PROJECT_DIR}|g"   "${PROJECT_DIR}/deploy/${SERVICE_NAME}" | sudo tee "${TARGET_PATH}" > /dev/null

sudo systemctl daemon-reload
sudo systemctl enable "${SERVICE_NAME}"
sudo systemctl restart "${SERVICE_NAME}"
sudo systemctl status "${SERVICE_NAME}" --no-pager
