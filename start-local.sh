#!/bin/sh
# Streamlit reads .streamlit/config.toml from the working directory.
set -eu
cd "$(dirname "$0")"
exec .venv/bin/python -m streamlit run app.py --server.headless true --server.port 8517
