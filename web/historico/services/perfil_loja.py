# web/historico/services/perfil_loja.py
"""
Perfil histórico da Loja (RF-09) — serviço de leitura.

Consolida, sem escrever nada:
- identificação da loja (cadastro/)
- Chamados da loja, inclusive em andamento (chamados/, ao vivo)
- contexto de projeto preservado do encerramento (historico.HistoricoExecucao)
- sessões de execução (execucao/)
- ativos enviados, retornados, na loja e em trânsito

Regras: docs/historico/CONTRATO_DADOS_HISTORICO.md
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from cadastro.models import Loja
from chamados.models import Chamado, InstalacaoItem
from django.utils import timezone

from historico.models import HistoricoExecucao
from historico.services.ativos import chave_ativo, localizacoes_atuais
from historico.services.eventos import (
    EventoHistorico,
    ordenar_eventos,
)
from historico.services.linha_do_tempo import (
    chamados_para_historico,
    eventos_de_chamados,
)

PROJETO_AVULSO = "Avulso"
ULTIMAS_MOVIMENTACOES = 10

_STATUS_ENCERRADOS = (Chamado.Status.FINALIZADO, Chamado.Status.CANCELADO)


# =========================
# estruturas de leitura
# =========================
@dataclass(frozen=True)
class ChamadoResumo:
    id: int
    protocolo: str
    tipo: str
    tipo_label: str
    status: str
    status_label: str
    criado_em: datetime
    finalizado_em: datetime | None
    cancelado_em: datetime | None
    projeto_codigo: str
    projeto_nome: str
    subprojeto_nome: str
    nf_saida_numero: str
    origem_id: int | None
    origem_protocolo: str
    contexto_do_encerramento: bool  # projeto veio do snapshot do encerramento

    @property
    def finalizado(self) -> bool:
        return self.status == Chamado.Status.FINALIZADO

    @property
    def em_andamento(self) -> bool:
        return self.status not in _STATUS_ENCERRADOS


@dataclass(frozen=True)
class MovimentoAtivo:
    ativo: str
    numero_serie: str
    equipamento: str
    tipo_equipamento: str
    direcao: str  # ENVIO | RETORNO
    chamado_id: int
    protocolo: str
    data: datetime | None
    status_chamado_label: str = ""


@dataclass
class ProjetoAtendimento:
    codigo: str
    nome: str
    chamados: list[ChamadoResumo] = field(default_factory=list)

    @property
    def total_chamados(self) -> int:
        return len(self.chamados)

    @property
    def _datas_atendimento(self) -> list[datetime]:
        return [
            c.finalizado_em for c in self.chamados if c.finalizado and c.finalizado_em
        ]

    @property
    def primeiro_atendimento(self) -> datetime | None:
        datas = self._datas_atendimento
        return min(datas) if datas else None

    @property
    def ultimo_atendimento(self) -> datetime | None:
        datas = self._datas_atendimento
        return max(datas) if datas else None


@dataclass(frozen=True)
class IndicadoresLoja:
    total_chamados: int
    finalizados: int
    em_andamento: int
    cancelados: int
    total_projetos: int
    primeiro_atendimento: datetime | None
    ultimo_atendimento: datetime | None
    dias_desde_ultimo: int | None


@dataclass(frozen=True)
class EquipamentosLoja:
    enviados: list[MovimentoAtivo]
    retornados: list[MovimentoAtivo]
    na_loja: list[MovimentoAtivo]  # última movimentação efetiva = ENVIO para esta loja
    em_transito: list[MovimentoAtivo]
    ultimas_movimentacoes: list[MovimentoAtivo]


@dataclass(frozen=True)
class PerfilLoja:
    loja: Loja
    indicadores: IndicadoresLoja
    chamados: list[ChamadoResumo]
    projetos: list[ProjetoAtendimento]
    equipamentos: EquipamentosLoja
    eventos: list[EventoHistorico]


# =========================
# API
# =========================
def montar_perfil_loja(loja: Loja, *, agora: datetime | None = None) -> PerfilLoja:
    """Monta o perfil histórico da loja. Somente leitura."""
    agora = agora or timezone.now()

    chamados = _carregar_chamados(loja)
    snapshots = {
        h.chamado_id: h
        for h in HistoricoExecucao.objects.filter(
            chamado_id__in=[c.pk for c in chamados]
        )
    }

    resumos = [_resumir(c, snapshots.get(c.pk)) for c in chamados]
    projetos = _agrupar_projetos(resumos)

    return PerfilLoja(
        loja=loja,
        indicadores=_indicadores(resumos, projetos, agora),
        chamados=resumos,
        projetos=projetos,
        equipamentos=_equipamentos(loja, chamados),
        eventos=ordenar_eventos(eventos_de_chamados(chamados)),
    )


# =========================
# carga
# =========================
def _carregar_chamados(loja: Loja) -> list[Chamado]:
    return list(chamados_para_historico(Chamado.objects.filter(loja=loja)))


def _resumir(chamado: Chamado, snapshot: HistoricoExecucao | None) -> ChamadoResumo:
    if snapshot is not None:
        projeto_codigo = snapshot.projeto_codigo
        projeto_nome = snapshot.projeto_nome
        subprojeto_nome = snapshot.subprojeto_nome
    else:
        projeto_codigo = chamado.projeto.codigo if chamado.projeto else ""
        projeto_nome = chamado.projeto.nome if chamado.projeto else ""
        subprojeto_nome = chamado.subprojeto.nome if chamado.subprojeto else ""

    origem = chamado.chamado_origem
    return ChamadoResumo(
        id=chamado.pk,
        protocolo=chamado.protocolo,
        tipo=chamado.tipo,
        tipo_label=chamado.get_tipo_display(),
        status=chamado.status,
        status_label=chamado.get_status_display(),
        criado_em=chamado.criado_em,
        finalizado_em=chamado.finalizado_em,
        cancelado_em=chamado.cancelado_em,
        projeto_codigo=projeto_codigo,
        projeto_nome=projeto_nome or PROJETO_AVULSO,
        subprojeto_nome=subprojeto_nome,
        nf_saida_numero=chamado.nf_saida_numero or "",
        origem_id=origem.pk if origem else None,
        origem_protocolo=origem.protocolo if origem else "",
        contexto_do_encerramento=snapshot is not None,
    )


# =========================
# projetos e indicadores
# =========================
def _agrupar_projetos(resumos: list[ChamadoResumo]) -> list[ProjetoAtendimento]:
    grupos: dict[str, ProjetoAtendimento] = {}
    # resumos vêm do mais recente para o mais antigo: o primeiro nome visto é o mais recente
    for r in resumos:
        chave = r.projeto_codigo or PROJETO_AVULSO
        if chave not in grupos:
            grupos[chave] = ProjetoAtendimento(
                codigo=r.projeto_codigo, nome=r.projeto_nome
            )
        grupos[chave].chamados.append(r)

    def ordem(p: ProjetoAtendimento):
        ultimo = p.ultimo_atendimento or max(c.criado_em for c in p.chamados)
        return ultimo

    return sorted(grupos.values(), key=ordem, reverse=True)


def _indicadores(
    resumos: list[ChamadoResumo], projetos: list[ProjetoAtendimento], agora: datetime
) -> IndicadoresLoja:
    finalizados = [r for r in resumos if r.finalizado and r.finalizado_em]
    datas = [r.finalizado_em for r in finalizados]
    ultimo = max(datas) if datas else None
    return IndicadoresLoja(
        total_chamados=len(resumos),
        finalizados=len(finalizados),
        em_andamento=sum(1 for r in resumos if r.em_andamento),
        cancelados=sum(1 for r in resumos if r.status == Chamado.Status.CANCELADO),
        total_projetos=sum(1 for p in projetos if p.codigo),
        primeiro_atendimento=min(datas) if datas else None,
        ultimo_atendimento=ultimo,
        dias_desde_ultimo=(agora - ultimo).days if ultimo else None,
    )


# =========================
# equipamentos
# =========================
def _movimento(item: InstalacaoItem, chamado: Chamado) -> MovimentoAtivo:
    return MovimentoAtivo(
        ativo=item.ativo.strip(),
        numero_serie=item.numero_serie or "",
        equipamento=item.equipamento_nome,
        tipo_equipamento=item.tipo,
        direcao=chamado.tipo,
        chamado_id=chamado.pk,
        protocolo=chamado.protocolo,
        data=chamado.finalizado_em,
        status_chamado_label=chamado.get_status_display(),
    )


def _equipamentos(loja: Loja, chamados: list[Chamado]) -> EquipamentosLoja:
    enviados: list[MovimentoAtivo] = []
    retornados: list[MovimentoAtivo] = []
    em_transito: list[MovimentoAtivo] = []

    for chamado in chamados:
        for item in chamado.itens.all():
            if not (item.tem_ativo and (item.ativo or "").strip()):
                continue
            mov = _movimento(item, chamado)
            if chamado.status == Chamado.Status.FINALIZADO:
                if chamado.tipo == Chamado.Tipo.ENVIO:
                    enviados.append(mov)
                elif item.status_retorno == InstalacaoItem.StatusRetorno.RETORNADO:
                    retornados.append(mov)
            elif chamado.status != Chamado.Status.CANCELADO:
                em_transito.append(mov)

    na_loja = _ativos_na_loja(loja, enviados)

    def por_data(m: MovimentoAtivo):
        return (m.data or timezone.now(), m.chamado_id)

    return EquipamentosLoja(
        enviados=enviados,
        retornados=retornados,
        na_loja=na_loja,
        em_transito=em_transito,
        ultimas_movimentacoes=sorted(enviados + retornados, key=por_data, reverse=True)[
            :ULTIMAS_MOVIMENTACOES
        ],
    )


def _ativos_na_loja(loja: Loja, enviados: list[MovimentoAtivo]) -> list[MovimentoAtivo]:
    """Ativos cuja última movimentação efetiva, em qualquer loja, é o ENVIO para esta loja."""
    atuais = localizacoes_atuais(m.ativo for m in enviados)

    resultado = []
    vistos: set[str] = set()
    for mov in sorted(enviados, key=lambda m: (m.data, m.chamado_id), reverse=True):
        chave = chave_ativo(mov.ativo)
        if chave in vistos:
            continue
        loc = atuais.get(chave)
        if loc and loc.destino == loja.codigo and loc.chamado_id == mov.chamado_id:
            resultado.append(mov)
            vistos.add(chave)
    return resultado
