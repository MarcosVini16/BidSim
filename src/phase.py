from enum import StrEnum

from src.protocol import InvalidTransition, protocol


class Phase(StrEnum):
    """Fases do certame (ver protocolo ``certame`` em ``protocols.yaml``)."""

    PUBLICATION = "publication"  # edital publicado
    PROPOSAL = "proposal"  # propostas seladas
    DISPUTE = "dispute"  # lances abertos (modos aberto e aberto-fechado)
    FINAL_ROUND = "final_round"  # aberto-fechado: lance final fechado dos melhores colocados
    JUDGEMENT = "judgement"  # aceitabilidade, negociação, diligência e habilitação (Pregoeiro)
    APPEAL = "appeal"  # recurso contra o resultado declarado
    CONTROL = "control"  # auditoria pelo Controle
    CLOSED = "closed"  # encerrado
    NULL = "null"  # transição inexistente


def get_next_phase(current_phase: Phase, event: str) -> Phase:
    """Próxima fase segundo o protocolo ``certame``; ``Phase.NULL`` se a transição não existe."""
    try:
        return Phase(protocol("certame").next_state(str(current_phase), event))
    except InvalidTransition:
        return Phase.NULL
