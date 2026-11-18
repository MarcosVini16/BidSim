#!/usr/bin/env bash
# Gera o ZIP de entrega sem ambiente virtual, caches, logs nem arquivos do sistema.
set -euo pipefail
cd "$(dirname "$0")/.."
out="${1:-BidSim_DSM3.zip}"
rm -f "$out"
git ls-files -z | xargs -0 zip -q "$out"
echo "Gerado $out com $(unzip -l "$out" | tail -1 | awk '{print $2}') arquivos (somente arquivos versionados)."
