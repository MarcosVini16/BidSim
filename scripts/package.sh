#!/usr/bin/env bash
# Gera o ZIP de entrega só com arquivos versionados no commit atual (HEAD): sem .venv,
# caches, logs/, atas de demonstração nem arquivos locais. Faça commit antes de rodar.
# No Windows (PowerShell), o equivalente é uma linha só:
#   git archive --format=zip --prefix=BidSim/ -o BidSim_DSM4.zip HEAD
set -euo pipefail
cd "$(dirname "$0")/.."
out="${1:-BidSim_DSM4.zip}"
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "Aviso: há alterações sem commit; elas NÃO entram no ZIP." >&2
fi
rm -f "$out"
git archive --format=zip --prefix=BidSim/ -o "$out" HEAD
echo "Gerado $out ($(du -h "$out" | cut -f1)) a partir do commit $(git rev-parse --short HEAD)."
