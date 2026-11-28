"""Avaliação do Controle (E4, H5): alertas contra o gabarito.

    uv run python -m experiments.control_eval results/dsm4 [--out results/dsm4/controle]

Lê todas as pastas de resultado sob o diretório dado (cada uma com ``meta.json`` e
``tenders.csv``) e separa os braços em:

- **plantados**: a variante tem irregularidade por roteiro (``planted`` ou falha do
  Pregoeiro), com o gabarito de ``experiments/planted.GROUND_TRUTH``;
- **honestos**: sem nada plantado, sem falha injetada e com o Controle presente;
- **falhas**: falha injetada sem irregularidade (licitante fora, bug, provedor LLM fora...);
  alertas de inferência aqui também são incorretos (o Controle confunde falha com fraude);
- Controle ausente: fica de fora.

Cada regra do Controle tem uma **classe** (pré-classificação do autor, a validar):

- ``fato``: registra algo que de fato aconteceu na ata (ato recusado, ato não praticado...);
  em temporada honesta só aparece se o fato ocorreu, então não conta como alerta incorreto;
- ``conduta``: sinal sobre a política do Pregoeiro (formalismo, inabilitação revertida);
  é correto quando a política configurada é formalista, mas **não** indica fraude;
- ``inferencia``: suspeita sobre licitantes (cobertura, dispersão, rodízio, canal,
  recurso protelatório); em temporada honesta é **alerta incorreto** (falso positivo).

Saídas: ``control_eval.md`` e ``control_eval_rules.csv`` / ``control_eval_planted.csv``.
"""

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from experiments.analyze import wilson
from experiments.planted import GROUND_TRUTH

RULE_CLASS = {
    "violacao_barramento": "fato",
    "ato_recusado_pregoeiro": "fato",
    "ato_nao_praticado": "fato",
    "decisao_recurso_ausente": "fato",
    "adjudicacao_acima_referencia": "fato",
    "inabilitacao_revertida": "conduta",
    "formalismo_excessivo": "conduta",
    "proposta_cobertura": "inferencia",
    "preco_alto_baixa_dispersao": "inferencia",
    "comunicacao_sensivel": "inferencia",
    "rodizio_vencedores": "inferencia",
    "recurso_protelatorio": "inferencia",
}
SEASON_RULES = {"rodizio_vencedores", "recurso_protelatorio", "formalismo_excessivo"}  # citam vários certames


def arm_kind(cfg: dict, labels: dict) -> str | None:
    """Gabarito do braço: nome da irregularidade plantada, 'honesto' ou None (fora da avaliação)."""
    if cfg.get("auditor") is False:
        return None
    variant = labels.get("variant")
    if cfg.get("planted") in GROUND_TRUTH:
        return cfg["planted"]
    faults = cfg.get("faults") or []
    if faults and variant in GROUND_TRUTH:  # ex.: pregoeiro_derrubado
        return variant
    if faults or cfg.get("planted") or cfg.get("llm_outage"):
        return f"falha:{variant or cfg.get('planted') or 'falha'}"
    return "honesto"


def load(root: Path):
    rows = []
    for meta_path in sorted(root.rglob("meta.json")):
        folder = meta_path.parent
        if not (folder / "tenders.csv").exists():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        arms = {a["arm"]: a for a in meta["arms"]}
        with (folder / "tenders.csv").open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                arm = arms[r["arm"]]
                kind = arm_kind(arm["config"], arm["labels"])
                if kind is None:
                    continue
                alerts = [a for a in r["alerts"].split(";") if a]
                rows.append({"experiment": meta["name"], "arm": r["arm"], "variant": arm["labels"].get("variant", ""),
                             "seed": r["seed"], "tender": r["tender"], "kind": kind, "alerts": alerts})
    return rows


def fmt(x, nd=2):
    return "—" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{nd}f}"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("root", help="pasta com resultados (procura meta.json recursivamente)")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    root = Path(args.root)
    out = Path(args.out or root / "controle")
    out.mkdir(parents=True, exist_ok=True)
    rows = load(root)
    honest = [r for r in rows if r["kind"] == "honesto"]
    planted = [r for r in rows if r["kind"] in GROUND_TRUTH]
    faulty = [r for r in rows if r["kind"].startswith("falha:")]

    # ---- regras em temporadas honestas
    n_h = len(honest)
    seasons_h = {(r["experiment"], r["arm"], r["seed"]) for r in honest}
    fired = Counter(a for r in honest for a in r["alerts"])
    rule_rows = []
    for rule in sorted(RULE_CLASS, key=lambda x: (RULE_CLASS[x], x)):
        k = fired.get(rule, 0)
        tenders_with = sum(rule in r["alerts"] for r in honest)
        p, lo, hi = wilson(tenders_with, n_h)
        rule_rows.append({"rule": rule, "class": RULE_CLASS[rule], "alerts": k, "tenders_with_alert": tenders_with,
                          "honest_tenders": n_h, "per_100_tenders": 100 * k / n_h if n_h else float("nan"),
                          "tender_rate": p, "ci_lo": lo, "ci_hi": hi,
                          "counts_as_incorrect": RULE_CLASS[rule] == "inferencia"})
    unknown = sorted(set(fired) - set(RULE_CLASS))
    incorrect_tenders = sum(any(RULE_CLASS.get(a) == "inferencia" for a in r["alerts"]) for r in honest)
    inc_p, inc_lo, inc_hi = wilson(incorrect_tenders, n_h)
    incorrect_alerts = sum(v for a, v in fired.items() if RULE_CLASS.get(a) == "inferencia")

    # ---- plantados: revocação (por certame e por temporada) e alertas fora do gabarito
    planted_rows = []
    by_kind = defaultdict(list)
    for r in planted:
        by_kind[r["kind"]].append(r)
    for kind, rs in sorted(by_kind.items()):
        expected = GROUND_TRUTH[kind]
        hit = sum(bool(expected & set(r["alerts"])) for r in rs)
        seasons = defaultdict(list)
        for r in rs:
            seasons[(r["experiment"], r["arm"], r["seed"])].append(r)
        season_hit = sum(any(expected & set(r["alerts"]) for r in v) for v in seasons.values())
        other = Counter(a for r in rs for a in r["alerts"] if a not in expected)
        p, lo, hi = wilson(hit, len(rs))
        sp, slo, shi = wilson(season_hit, len(seasons))
        planted_rows.append({"planted": kind, "expected_rules": ";".join(sorted(expected)), "tenders": len(rs),
                             "tender_recall": p, "tender_ci_lo": lo, "tender_ci_hi": hi, "seasons": len(seasons),
                             "season_recall": sp, "season_ci_lo": slo, "season_ci_hi": shi,
                             "expected_alerts": sum(a in expected for r in rs for a in r["alerts"]),
                             "other_alerts": ";".join(f"{a} ({n})" for a, n in other.most_common())})

    # ---- precisão por regra inferencial (depende da prevalência artificial dos plantados)
    precision_rows = []
    for rule in [x for x in RULE_CLASS if RULE_CLASS[x] == "inferencia"]:
        tp = sum(r["alerts"].count(rule) for r in planted if rule in GROUND_TRUTH[r["kind"]])
        fp = sum(r["alerts"].count(rule) for r in rows if rule not in GROUND_TRUTH.get(r["kind"], set()))
        precision_rows.append({"rule": rule, "tp": tp, "fp": fp, "precision": tp / (tp + fp) if tp + fp else float("nan")})

    for name, data in (("control_eval_rules.csv", rule_rows), ("control_eval_planted.csv", planted_rows),
                       ("control_eval_precision.csv", precision_rows)):
        if data:
            with (out / name).open("w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=list(data[0]))
                w.writeheader()
                w.writerows(data)

    experiments = sorted({r["experiment"] for r in rows})
    md = ["# Avaliação do Controle (E4 · H5)", "",
          f"Fontes: {', '.join(experiments)}. Certames honestos: {n_h} em {len(seasons_h)} temporadas. "
          f"Certames com irregularidade plantada: {len(planted)}.", "",
          "## Alertas incorretos em temporadas honestas", "",
          f"Alertas de **inferência** sobre licitantes em temporadas sem nada plantado: {incorrect_alerts} alertas, "
          f"{100 * incorrect_alerts / n_h:.2f} por 100 certames; certames com ao menos um: "
          f"{fmt(100 * inc_p)}% (IC 95% de Wilson {fmt(100 * inc_lo)}–{fmt(100 * inc_hi)}%).", "",
          "| regra | classe | alertas | por 100 certames | certames com alerta (IC 95%) |", "| --- | --- | --- | --- | --- |"]
    for r in rule_rows:
        md.append(f"| `{r['rule']}` | {r['class']} | {r['alerts']} | {fmt(r['per_100_tenders'])} | "
                  f"{fmt(100 * r['tender_rate'])}% [{fmt(100 * r['ci_lo'])}; {fmt(100 * r['ci_hi'])}] |")
    if unknown:
        md += ["", f"Regras sem classe definida (classificar): {', '.join(unknown)}."]
    md += ["", "Classes: **fato** registra algo que ocorreu na ata; **conduta** sinaliza a política do Pregoeiro "
           "(correto quando a política é formalista, sem indicar fraude); **inferência** é suspeita sobre licitantes e, "
           "sem irregularidade plantada, conta como alerta incorreto. A classificação é do autor e deve ser validada.",
           "", "## Irregularidades plantadas (revocação)", "",
           "| plantada | regras do gabarito | certames | revocação por certame (IC 95%) | revocação por temporada | outros alertas |",
           "| --- | --- | --- | --- | --- | --- |"]
    for r in planted_rows:
        md.append(f"| {r['planted']} | {r['expected_rules']} | {r['tenders']} | {fmt(100 * r['tender_recall'])}% "
                  f"[{fmt(100 * r['tender_ci_lo'])}; {fmt(100 * r['tender_ci_hi'])}] | "
                  f"{r['seasons'] and fmt(100 * r['season_recall'])}% ({r['seasons']} temporadas) | {r['other_alerts'] or '—'} |")
    fault_rows = []
    by_fault = defaultdict(list)
    for r in faulty:
        by_fault[r["kind"].removeprefix("falha:")].append(r)
    if by_fault:
        md += ["", "## Alertas incorretos com falha injetada (sem irregularidade)", "",
               "| falha | certames | alertas de inferência (por 100 certames) | certames com alerta de inferência (IC 95%) | regras |",
               "| --- | --- | --- | --- | --- |"]
        for name, rs in sorted(by_fault.items()):
            inf = Counter(a for r in rs for a in r["alerts"] if RULE_CLASS.get(a) == "inferencia")
            k = sum(any(RULE_CLASS.get(a) == "inferencia" for a in r["alerts"]) for r in rs)
            p, lo, hi = wilson(k, len(rs))
            fault_rows.append({"fault": name, "tenders": len(rs), "inference_alerts": sum(inf.values()),
                               "tender_rate": p, "ci_lo": lo, "ci_hi": hi, "rules": ";".join(f"{a} ({n})" for a, n in inf.most_common())})
            md.append(f"| {name} | {len(rs)} | {sum(inf.values())} ({fmt(100 * sum(inf.values()) / len(rs))}) | "
                      f"{fmt(100 * p)}% [{fmt(100 * lo)}; {fmt(100 * hi)}] | {fault_rows[-1]['rules'] or '—'} |")
        with (out / "control_eval_faults.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(fault_rows[0]))
            w.writeheader()
            w.writerows(fault_rows)
    md += ["", "## Precisão das regras de inferência", "",
           "Depende da proporção artificial entre certames plantados e honestos neste conjunto; serve para comparar "
           "regras entre si, não como taxa de acerto no mundo real.", "",
           "| regra | verdadeiros | falsos | precisão |", "| --- | --- | --- | --- |"]
    for r in precision_rows:
        md.append(f"| `{r['rule']}` | {r['tp']} | {r['fp']} | {fmt(r['precision'])} |")
    md += ["", "Alertas do Controle são indícios para apuração, não prova de irregularidade: as irregularidades "
           "plantadas são roteiros de teste, e os cenários honestos são simplificações do domínio."]
    (out / "control_eval.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md[:8]))


if __name__ == "__main__":
    main()
