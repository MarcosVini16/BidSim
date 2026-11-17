"""Figuras do DSM3, geradas **só** a partir dos CSVs de ``results/`` (nunca editadas à mão).

    uv run --group analysis python -m experiments.figuras
"""

import csv
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RES = Path(__file__).resolve().parent.parent / "results"
# Paleta categórica validada (ordem fixa): azul, laranja, água. Identidade também por marcador.
KIND_STYLE = {"reativo": ("#2a78d6", "o", "Reativo"), "bdi": ("#eb6834", "s", "BDI"), "llm": ("#1baf7a", "^", "LLM (mock)")}
INK, MUTED, GRID = "#1f1f1e", "#6b6a63", "#e6e5df"
LABELS = {"A_aberto": "A · aberto", "B_aberto_fechado": "B · aberto-\nfechado", "C_fechado_contrafactual": "C · fechado\n(contrafactual)",
          "D_completo": "D · aberto-fechado,\nincerto, sigiloso,\nanônimo, canal",
          "E_capacidade": "E · aberto,\ncapacidade", "F_conluio_plantado": "F · conluio\nplantado"}


def load(name):
    with (RES / name).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def style(ax, title, subtitle=None):
    ax.set_title(title, loc="left", fontsize=12, fontweight="bold", color=INK, pad=22 if subtitle else 8)
    if subtitle:
        ax.text(0, 1.02, subtitle, transform=ax.transAxes, fontsize=9, color=MUTED, va="bottom")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(MUTED)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def fig_efficiency(tenders):
    per = defaultdict(lambda: defaultdict(list))
    for r in tenders:
        if r["efficient"] != "":
            per[r["config"]][r["seed"]].append(int(r["efficient"]))
    configs = list(LABELS)
    means, sds = [], []
    for c in configs:
        effs = [100 * sum(v) / len(v) for v in per[c].values()]
        means.append(statistics.mean(effs))
        sds.append(statistics.pstdev(effs))
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    x = range(len(configs))
    ax.errorbar(x, means, yerr=sds, fmt="o", color="#2a78d6", ecolor="#2a78d6", elinewidth=2, capsize=0, markersize=8)
    for i, m in zip(x, means):
        ax.text(i + 0.12, m, f"{m:.0f}%", va="center", fontsize=9, color=INK)
    ax.set_xticks(list(x), [LABELS[c] for c in configs], fontsize=8.5)
    ax.set_ylim(0, 105)
    ax.set_ylabel("% de certames vencidos pelo\nlicitante de menor custo real", fontsize=9, color=MUTED)
    style(ax, "Com lance fechado, a estratégia decide o vencedor",
          "Eficiência alocativa · ponto = média de 10 sementes (30 certames cada), barra = ±1 desvio-padrão")
    fig.tight_layout()
    fig.savefig(RES / "fig_eficiencia.png", dpi=160)
    plt.close(fig)


def fig_sealed_bids(bids):
    rows = [b for b in bids if b["config"] == "C_fechado_contrafactual"]
    fig, ax = plt.subplots(figsize=(7.5, 4.6))
    for kind, (color, marker, label) in KIND_STYLE.items():
        pts = [(float(b["true_cost"]), float(b["proposal"])) for b in rows if b["kind"] == kind]
        ax.scatter(*zip(*pts), s=14, color=color, marker=marker, alpha=0.55, label=label, edgecolors="none")
    lo, hi, n = 700, 900, 5
    xs = [lo, hi]
    ax.plot(xs, [c + (hi - c) / n for c in xs], color=INK, linestyle="--", linewidth=1.5)
    ax.text(702, 722, "equilíbrio teórico b(c) = c + (900 − c)/5", ha="left", va="top", fontsize=8.5, color=INK)
    ax.plot(xs, xs, color=MUTED, linewidth=1)
    ax.text(805, 786, "lance = custo", ha="left", va="top", fontsize=8.5, color=MUTED)
    ax.set_xlabel("custo real no certame", fontsize=9, color=MUTED)
    ax.set_ylabel("proposta selada", fontsize=9, color=MUTED)
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    style(ax, "No modo fechado, cada tipo embute uma margem diferente",
          "Configuração C (fechado puro, contrafactual) · 10 sementes × 30 certames · teto = referência pública (1000)")
    fig.tight_layout()
    fig.savefig(RES / "fig_fechado_lances.png", dpi=160)
    plt.close(fig)


def fig_markup(bids):
    rows = [b for b in bids if b["config"] == "D_completo"]
    acc = defaultdict(lambda: defaultdict(list))
    for b in rows:
        acc[b["kind"]][int(b["tender"])].append(100 * float(b["markup_on_estimate"]))
    fig, ax = plt.subplots(figsize=(7.5, 4))
    ends = []
    for kind, (color, marker, label) in KIND_STYLE.items():
        ts = sorted(acc[kind])
        ys = [statistics.mean(acc[kind][t]) for t in ts]
        ax.plot(ts, ys, color=color, linewidth=2, marker=marker, markersize=4)
        ends.append([ys[-1], ts[-1], label])
    ends.sort()
    for i in range(1, len(ends)):  # rótulos finais sem sobreposição
        ends[i][0] = max(ends[i][0], ends[i - 1][0] + 0.8)
    for y, t, label in ends:
        ax.text(t + 0.6, y, label, va="center", fontsize=9, color=INK)
    ax.set_xlim(0, max(int(b["tender"]) for b in rows) + 6)
    ax.set_xlabel("certame da temporada", fontsize=9, color=MUTED)
    ax.set_ylabel("margem da proposta sobre\no custo estimado (%)", fontsize=9, color=MUTED)
    style(ax, "O BDI ajusta a margem ao longo da temporada; o reativo não",
          "Configuração D (aberto-fechado, custo incerto, sigiloso, anônimo, canal) · média de 10 sementes")
    fig.tight_layout()
    fig.savefig(RES / "fig_margens.png", dpi=160)
    plt.close(fig)


def fig_rotation(tenders):
    fig, axes = plt.subplots(2, 1, figsize=(7.5, 3.8), sharex=True)
    colors = {"1": "#2a78d6", "2": "#eb6834", "3": "#1baf7a"}
    markers = {"1": "o", "2": "s", "3": "^"}
    for ax, cfg, title in [(axes[0], "E_capacidade", "E · capacidade limitada: alterna, mas todos disputam → sem alerta"),
                           (axes[1], "F_conluio_plantado", "F · conluio plantado: ciclo regular sem disputa → alerta de rodízio")]:
        rows = [r for r in tenders if r["config"] == cfg and r["seed"] == "0"]
        for r in rows:
            w = r["winner"]
            ax.scatter(int(r["tender"]), 0, s=60, color=colors[w], marker=markers[w])
        flagged = [int(r["tender"]) for r in rows if "rodizio_vencedores" in r["alerts"]]
        for t in flagged:
            ax.axvline(t, color=INK, linestyle="--", linewidth=1)
            ax.text(t + 0.3, 0.35, "alerta", fontsize=8, color=INK)
        ax.set_yticks([])
        ax.set_ylim(-0.6, 0.7)
        ax.set_title(title, loc="left", fontsize=9.5, color=INK)
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
        ax.tick_params(colors=MUTED, labelsize=8)
    handles = [plt.Line2D([], [], color=colors[k], marker=markers[k], linestyle="", label=f"licitante {k}") for k in colors]
    fig.legend(handles=handles, frameon=False, fontsize=8, ncol=3, loc="upper left", bbox_to_anchor=(0.01, 0.92))
    axes[1].set_xlabel("certame (semente 0) · cor = vencedor", fontsize=9, color=MUTED)
    fig.suptitle("O Controle separa rodízio combinado de rodízio por capacidade", x=0.02, ha="left", fontsize=12,
                 fontweight="bold", color=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.86))
    fig.savefig(RES / "fig_rodizio.png", dpi=160)
    plt.close(fig)


def main():
    tenders, bids = load("dsm3_certames.csv"), load("dsm3_propostas.csv")
    fig_efficiency(tenders)
    fig_sealed_bids(bids)
    fig_markup(bids)
    fig_rotation(tenders)
    print("figuras em", RES)


if __name__ == "__main__":
    main()
