"""Demonstração presencial do BidSim: cinco cenas curtas, sementes fixas, saída no terminal.

    uv run python scripts/demo.py            # todas as cenas
    uv run python scripts/demo.py 2          # só a cena 2
    uv run python scripts/demo.py --list     # lista as cenas

Cada cena roda um cenário reprodutível e mostra o trecho da ata que prova o comportamento
(filtrado por ``conversation_id`` quando há conversa). Nada aqui chama API externa.

0 · Integridade: os dois testes do professor, agora recusados.
1 · Negociação: o Pregoeiro pede redução, o licitante contrapropõe e o preço cai.
2 · Recurso: inabilitação por pendência sanável, recurso provido, julgamento reaberto.
3 · Irregularidade: o Controle detecta um rodízio combinado (plantado por roteiro).
4 · Falha: o Pregoeiro cai no julgamento; o certame termina e o Controle aponta o vício.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.bidsim import AUCTIONEER_ID, AUDITOR_ID
from src.env.event_bus import EventBus
from src.env.tender import Tender, TenderConfig
from src.models.acts import Bid, Role
from src.phase import Phase
from src.runner import MarketConfig
from tests import scenarios

WIDTH = 92


def title(n, text):
    print("\n" + "=" * WIDTH)
    print(f" CENA {n} · {text}")
    print("=" * WIDTH)


def who(aid):
    return {0: "Ambiente", AUCTIONEER_ID: "Pregoeiro", AUDITOR_ID: "Controle"}.get(aid, f"Licitante {aid}")


def short(content, limit=70):
    if content is None:
        return ""
    if hasattr(content, "model_dump"):
        content = content.model_dump(exclude_defaults=True)
    text = str(content)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def show(events, limit=None):
    for e in events[:limit]:
        to = f" → {who(e.recipient)}" if e.recipient is not None else ""
        print(f"  t{e.tick:>3} {str(e.phase)[:10]:<10} {who(e.agent_id):<12}{to:<15} {e.action:<20} {short(e.content)}")


def population(agents):
    from src.agents.base_bidder import BaseBidder

    kinds = ", ".join(f"{a.agent_id}={a.kind}" for a in agents if isinstance(a, BaseBidder))
    print(f"  Licitantes: {kinds} · Pregoeiro e Controle presentes\n")


def ok(text):
    print(f"\n  ✔ {text}")


# ------------------------------------------------------------------ cenas
def scene_0():
    title(0, "Integridade das mensagens (os dois testes do feedback do DSM3)")
    bus = EventBus()
    a, b = bus.register(1, Role.BIDDER), bus.register(2, Role.BIDDER)
    for p in (a, b):
        p.subscribe("leaderboard_update")
    bus.env.publish("leaderboard", {1: 900.0, 2: 950.0}, "Placar.")
    mine = a.drain()[0]
    mine.content[1] = 1.0
    print("  Teste 1: o licitante 1 altera o placar que recebeu ({1: 900} → {1: 1}).")
    print(f"    caixa do licitante 2: {b.drain()[0].content}")
    print(f"    ata:                  {bus.history[0].content}")

    bus = EventBus()
    bidders = [bus.register(i, Role.BIDDER) for i in (1, 2)]
    t = Tender(1, bus, TenderConfig(proposal_ticks=1))
    t.initiate_tender()
    bidders[0].publish("initial_proposal", Bid(price=950))
    bidders[1].publish("initial_proposal", Bid(price=980))
    t.update(bus.drain_inbox(0), 1)
    legit = bidders[0].publish("lower_bid", Bid(price=900))
    bus.drain_inbox(0)
    tampered = legit.model_copy(update={"content": Bid(price=1)})
    t.update([tampered], 1)
    print("\n  Teste 2: cópia do lance com mesmo ID, autor e ato, mas preço 900 → 1.")
    print(f"    recusa do ambiente: {t.rejections[-1]['reason']}")
    print(f"    placar do licitante 1: {t.leaderboard[1]}  ·  ata registra: {bus.history[legit.evt_id].content.price}")
    ok("cada agente recebe cópia própria; o ambiente só aceita o evento idêntico ao publicado.")


def scene_1():
    title(1, "Negociação (aberto-fechado, orçamento sigiloso, Pregoeiro pede redução)")
    runner, agents = scenarios.default(n=1, seed=3, mode="aberto_fechado", confidential=True)
    population(agents)
    r = runner.run()[0]
    evs = [e for e in runner.event_bus.history if e.tender_id == r["tender_id"]]
    print(f"  Certame {r['tender_id']}: melhor lance {r['price_after_dispute']:.2f} (referência sigilosa {r['benchmark']:.0f}, "
          f"só o Pregoeiro conhece).\n")
    show([e for e in evs if e.topic == "judgement" or e.action in ("habilitate", "tender_result")])
    ok(f"preço adjudicado {r['price']:.2f}: o Pregoeiro reduziu {r['price_after_dispute'] - r['price']:.2f} "
       "em duas rodadas de contraproposta.")


def scene_2():
    title(2, "Recurso (pendência sanável, recurso provido, julgamento reaberto)")
    market = MarketConfig(doc_failure_prob=0.6, doc_sanable_share=1.0)
    runner, agents = scenarios.default(n=8, seed=4, market=market)
    population(agents)
    results = runner.run()
    r = next(r for r in results if any(a["outcome"] == "provido" for a in r["appeals"]))
    evs = [e for e in runner.event_bus.history if e.tender_id == r["tender_id"]]
    acts = ("inhabilitate", "winner_declared", "appeal_intent", "appeal_reasons", "counter_reasons", "appeal_granted",
            "appeal_denied", "habilitate", "tender_result")
    show([e for e in evs if e.action in acts or (e.action == "phase_change" and e.content in (Phase.APPEAL, Phase.JUDGEMENT))])
    granted = [who(a["appellant"]) for a in r["appeals"] if a["outcome"] == "provido"]
    ok(f"{len(granted)} recurso(s) provido(s) ({', '.join(granted)}); julgamento reaberto; "
       f"vencedor final: {who(r['winner'])} a {r['price']:.2f}.")


def scene_3():
    title(3, "Irregularidade: rodízio combinado (plantado por roteiro, gabarito do Controle)")
    runner, agents = scenarios.colluders(n=12, seed=3)
    population(agents)
    results = runner.run()
    print("  Vencedores por certame: " + " ".join(str(r["winner"]) for r in results))
    seen = set()
    for r in results:
        for a in r["alerts"]:
            if a["alert_type"] not in seen:
                seen.add(a["alert_type"])
                print(f"\n  [{a['severity']}] {a['alert_type']} · regra: {a['rule']}")
                print(f"    {short(a['description'], 86)}")
                print(f"    evidências (evt_id): {a['evidence'][:8]}{' …' if len(a['evidence']) > 8 else ''} · recomendação: {a['recommendation']}")
    ok("o alerta cita os eventos da ata que o sustentam. É indício para apuração, não prova; aqui o conluio é roteiro.")


def scene_4():
    title(4, "Falha: o Pregoeiro cai no julgamento")
    runner, agents = scenarios.default(n=1, seed=11)
    population(agents)
    runner.kill(AUCTIONEER_ID, at_phase=Phase.JUDGEMENT)
    r = runner.run()[0]
    evs = [e for e in runner.event_bus.history if e.tender_id == r["tender_id"]]
    show([e for e in evs if e.action in ("phase_change", "tender_result")])
    print(f"\n  status: {r['status']} · atos não praticados: {', '.join(r['missing_acts'])}")
    for a in r["alerts"]:
        print(f"  [{a['severity']}] {a['alert_type']}: {short(a['description'], 80)}")
    ok("o certame termina pelo relógio, adjudica pela regra de menor preço e o vício fica na ata.")


SCENES = [scene_0, scene_1, scene_2, scene_3, scene_4]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--list" in argv:
        print("\n".join(line for line in __doc__.splitlines() if line[:1].isdigit()))
        return
    chosen = [int(a) for a in argv] if argv else range(len(SCENES))
    for i in chosen:
        SCENES[i]()
    print()


if __name__ == "__main__":
    main()
