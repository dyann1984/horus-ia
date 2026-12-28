#!/usr/bin/env bash
# Builds the evaluation bench in a new Codespace (or any Linux with Docker): official kit, uv, Harbor, scripts. No inference.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd); T=/workspaces/sphinx-tools
export PATH=$HOME/.local/bin:$PATH
command -v uv > /dev/null || python3 -m pip install -q --user uv
mkdir -p $T; cp "$HERE"/*.sh "$HERE"/litellm_groq.yaml $T/
cp "$HERE/horus_campaign_lock.sh" /workspaces/; chmod +x /workspaces/horus_campaign_lock.sh $T/*.sh
[ -d /workspaces/ple/.git ] || git clone -q https://github.com/google-research/ple /workspaces/ple
uv tool install -q harbor==0.20.0 --with websockets
(cd /workspaces/ple && uv sync -q)
uvx --from 'litellm[proxy]' litellm --version
echo "kit $(git -C /workspaces/ple log --oneline -1)"; docker version -f 'docker {{.Server.Version}}'; nproc; free -g | sed -n 2p; df -h /workspaces | tail -1
echo SETUP_OK