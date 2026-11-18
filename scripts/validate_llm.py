"""Valida o licitante LLM com um provedor real e estima o custo de um experimento.

    export ANTHROPIC_API_KEY=sk-ant-...
    uv sync --extra llm
    uv run python scripts/validate_llm.py --llm anthropic:claude-haiku-5-5 --experiment experiments/exemplo.yaml
    # opcional, para estimar em dólares (troque pelos preços atuais do modelo, US$ por milhão de tokens):
    #   --price-in 1.0 --price-out 5.0

Roda 2 certames em cada modo legal (aberto e aberto-fechado), com valor sigiloso, canal
aberto e recurso, usando cache em disco e um teto de chamadas. Mostra cada decisão do LLM
(ação, ajustes dos guardrails, erro), o uso de tokens e a projeção para o experimento.
Os preços por milhão de tokens são parâmetros: confira os valores atuais do modelo escolhido.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from experiments.run import arms, load, population_kinds  # noqa: E402
from src.agents.llm_client import find_meter, make_llm_client  # noqa: E402
from src.bidsim import build_demo  # noqa: E402
from src.env.tender import TenderConfig  # noqa: E402
from src.runner import MarketConfig  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", required=True, help="ex.: anthropic:claude-haiku-5-5")
    ap.add_argument("--tenders", type=int, default=2)
    ap.add_argument("--max-calls", type=int, default=200)
    ap.add_argument("--cache", default="results/llm_cache.json")
    ap.add_argument("--price-in", type=float, default=None, help="US$ por milhão de tokens de entrada")
    ap.add_argument("--price-out", type=float, default=None, help="US$ por milhão de tokens de saída")
    ap.add_argument("--experiment", default=None, help="YAML para projetar o custo")
    args = ap.parse_args()

    total_calls, total_llm_tenders, problems = 0, 0, 0
    usage_in = usage_out = 0
    for mode in ("aberto", "aberto_fechado"):
        client = make_llm_client(args.llm, cache_path=args.cache, max_calls=args.max_calls)
        config = TenderConfig(dispute_mode=mode, confidential_benchmark=True, communication_channel=True, appeals=True)
        runner, bidders = build_demo(args.tenders, 7, args.llm, f"logs/validate_llm_{mode}.jsonl", False, mode=mode,
                                     config=config, market=MarketConfig(cost_model="uniforme", doc_failure_prob=0.3),
                                     llm_client=client)
        runner.run()
        llm = [a for a in bidders if a.kind == "llm"][0]
        print(f"\n=== {mode}: {len(llm.decisions)} decisões do LLM ===")
        for d in llm.decisions:
            notes = "; ".join(d["guardrails"]) or "-"
            print(f"  t{d['tick']:>3} {d['fase']:<12} {d['acao']:<12} preço={d['price']} guardrails: {notes}")
            problems += any(n.startswith("erro_llm") for n in d["guardrails"])
        meter = find_meter(client)
        print(f"  chamadas={meter.usage['calls']} (cache: {getattr(client, 'hits', 0)}) tokens entrada={meter.usage['input_tokens']} "
              f"saída={meter.usage['output_tokens']}{' (estimados)' if meter.usage['estimated'] else ''}")
        total_calls += meter.usage["calls"] + getattr(client, "hits", 0)
        usage_in += meter.usage["input_tokens"]
        usage_out += meter.usage["output_tokens"]
        total_llm_tenders += args.tenders
    per_tender = total_calls / total_llm_tenders
    tok_in = usage_in / max(1, total_calls - 0)
    tok_out = usage_out / max(1, total_calls)
    print(f"\nPor certame com 1 licitante LLM: ~{per_tender:.1f} chamadas, ~{tok_in:.0f} tokens de entrada e ~{tok_out:.0f} de saída por chamada.")
    print(f"Chamadas com erro do provedor: {problems}.")
    if args.experiment:
        spec = load(args.experiment)
        n_llm_tenders = 0
        for a in arms(spec):
            n_llm = population_kinds(a["config"].get("population")).count("llm")
            n_llm_tenders += n_llm * spec["tenders"] * len(spec["seeds"])
        calls = n_llm_tenders * per_tender
        print(f"Experimento {spec['name']}: {n_llm_tenders} certames×licitante LLM -> ~{calls:.0f} chamadas "
              f"(sem contar o cache).")
        if args.price_in is not None and args.price_out is not None:
            usd = calls * (tok_in * args.price_in + tok_out * args.price_out) / 1e6
            print(f"Custo estimado: ~US$ {usd:.2f}")


if __name__ == "__main__":
    main()
