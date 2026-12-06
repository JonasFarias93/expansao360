# web/historico/services/eventos.py
"""
Contrato do evento histórico (docs/historico/CONTRATO_DADOS_HISTORICO.md §2).

Formato comum a todas as páginas da Central de Histórico.
Só representa fatos com data registrada nos módulos de origem — nunca inventa datas.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class TipoEvento(str, Enum):
    CHAMADO_ABERTO = "CHAMADO_ABERTO"
    STATUS_ALTERADO = "STATUS_ALTERADO"
    EXECUCAO_INICIADA = "EXECUCAO_INICIADA"
    EXECUCAO_ENCERRADA = "EXECUCAO_ENCERRADA"
    SESSAO_TRANSFERIDA = "SESSAO_TRANSFERIDA"
    EVIDENCIA_ANEXADA = "EVIDENCIA_ANEXADA"
    COLETA_CONFIRMADA = "COLETA_CONFIRMADA"
    CHAMADO_FINALIZADO = "CHAMADO_FINALIZADO"
    RETORNO_FINALIZADO = "RETORNO_FINALIZADO"
    CHAMADO_CANCELADO = "CHAMADO_CANCELADO"


@dataclass(frozen=True)
class EventoHistorico:
    id: str
    tipo: TipoEvento
    ocorrido_em: datetime
    titulo: str
    descricao: str = ""
    chamado_id: int | None = None
    protocolo: str = ""
    loja_codigo: str = ""
    ativo: str = ""
    usuario: str = ""

    @property
    def tipo_codigo(self) -> str:
        return self.tipo.value

    @property
    def rotulo(self) -> str:
        return ROTULOS_EVENTO[self.tipo]


def ordenar_eventos(eventos: list[EventoHistorico]) -> list[EventoHistorico]:
    """Mais recente primeiro; empate resolvido pelo id (ordem estável)."""
    return sorted(eventos, key=lambda e: (e.ocorrido_em, e.id), reverse=True)


def nome_usuario(user) -> str:
    if user is None:
        return ""
    return user.get_full_name() or user.get_username()


ROTULOS_EVENTO: dict[TipoEvento, str] = {
    TipoEvento.CHAMADO_ABERTO: "Abertura de chamado",
    TipoEvento.STATUS_ALTERADO: "Mudança de status",
    TipoEvento.EXECUCAO_INICIADA: "Início de execução",
    TipoEvento.EXECUCAO_ENCERRADA: "Fim de sessão",
    TipoEvento.SESSAO_TRANSFERIDA: "Sessão transferida",
    TipoEvento.EVIDENCIA_ANEXADA: "Evidência anexada",
    TipoEvento.COLETA_CONFIRMADA: "Coleta",
    TipoEvento.CHAMADO_FINALIZADO: "Finalização",
    TipoEvento.RETORNO_FINALIZADO: "Retorno de equipamentos",
    TipoEvento.CHAMADO_CANCELADO: "Cancelamento",
}
