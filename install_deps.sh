#!/bin/bash
cd /home/fujingnan/projects/webagent-fastapi
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r backend/requirements.txt