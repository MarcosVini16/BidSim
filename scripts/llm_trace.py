"""Mostra as decisões do licitante LLM registradas numa ata JSONL (para a demonstração).

    uv run python scripts/llm_trace.py logs/demo_llm.jsonl

Cada linha: certame, tick, fase, ato publicado, conteúdo e, do ``rationale``, o modelo, a
ação escolhida, a justificativa escrita pelo modelo, a confiança e os guardrails aplicados.
"""

import json
import sys


def main(path: str) -> None:
    with open(path, encoding="utf-8") as fh:
        events = [json.loads(line) for line in fh if line.strip()]
    llm = [e for e in events if isinstance(e.get("rationale"), dict) and e["rationale"].get("arquitetura") == "LLM"]
    if not llm:
        print("Nenhuma decisão de licitante LLM nesta ata.")
        return
    for e in llm:
        r = e["rationale"]
        content = json.dumps(e["content"], ensure_ascii=False) if e.get("content") is not None else ""
        guard = f"  guardrails: {', '.join(r['guardrails'])}" if r.get("guardrails") else ""
        print(f"certame {e['tender_id']} · t{e['tick']:>3} {e['phase']:<10} licitante {e['agent_id']} "
              f"{e['action']:<18} {content[:60]}")
        print(f"    [{r.get('modelo')}] ação={r.get('acao')} confiança={r.get('confianca')}: {r.get('justificativa')}{guard}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "logs/demo_llm.jsonl")
