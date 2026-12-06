# web/historico/services/visao_geral.py
"""
Visão geral da Central de Histórico (Plano Fase 6.2) — somente leitura.

- Indicadores da base consultável e da trilha de auditoria.
- Encerramentos recentes.
- Pesquisas recentes: guardadas na sessão do usuário (complementar; sem entidade nova).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from chamados.models import Chamado, InstalacaoItem
from django.db.models import Count, Q
from django.db.models.functions import Coalesce, Trim, Upper
from django.utils import timezone
from iam.models import AuditoriaAcao

from historico.services.busca_global import TipoBusca

CHAVE_SESSAO = "historico_pesquisas_recentes"
MAX_RECENTES = 8
ENCERRAMENTOS_RECENTES = 10
JANELA_AUDITORIA = timedelta(days=7)


@dataclass(frozen=True)
class Indicadores:
    lojas_atendidas: int
    chamados: int
    finalizados: int
    em_andamento: int
    ativos_rastreados: int
    notas_fiscais: int
    acoes_7d: int
    negadas_7d: int


def indicadores() -> Indicadores:
    encerrados = (Chamado.Status.FINALIZADO, Chamado.Status.CANCELADO)
    c = Chamado.objects.aggregate(
        total=Count("pk"),
        finalizados=Count("pk", filter=Q(status=Chamado.Status.FINALIZADO)),
        em_andamento=Count("pk", filter=~Q(status__in=encerrados)),
        lojas=Count("loja", filter=Q(status=Chamado.Status.FINALIZADO), distinct=True),
        nfs=Count(
            "pk", filter=Q(nf_saida_numero__isnull=False) & ~Q(nf_saida_numero="")
        ),
    )
    ativos = (
        InstalacaoItem.objects.filter(tem_ativo=True)
        .exclude(ativo__regex=r"^\s*$")
        .annotate(_chave=Upper(Trim("ativo")))
        .values("_chave")
        .distinct()
        .count()
    )
    desde = timezone.now() - JANELA_AUDITORIA
    a = AuditoriaAcao.objects.filter(ocorrido_em__gte=desde).aggregate(
        total=Count("pk"),
        negadas=Count("pk", filter=Q(resultado=AuditoriaAcao.Resultado.NEGADO)),
    )
    return Indicadores(
        lojas_atendidas=c["lojas"],
        chamados=c["total"],
        finalizados=c["finalizados"],
        em_andamento=c["em_andamento"],
        ativos_rastreados=ativos,
        notas_fiscais=c["nfs"],
        acoes_7d=a["total"],
        negadas_7d=a["negadas"],
    )


def encerramentos_recentes(limite: int = ENCERRAMENTOS_RECENTES) -> list[Chamado]:
    return list(
        Chamado.objects.filter(
            status__in=(Chamado.Status.FINALIZADO, Chamado.Status.CANCELADO)
        )
        .select_related("loja")
        .annotate(encerramento=Coalesce("finalizado_em", "cancelado_em", "criado_em"))
        .order_by("-encerramento", "-pk")[:limite]
    )


# =========================
# pesquisas recentes (sessão)
# =========================
def registrar_pesquisa(session, termo: str, tipo: str) -> None:
    termo = (termo or "").strip()
    if not termo:
        return
    recentes = [
        r
        for r in session.get(CHAVE_SESSAO, [])
        if (r["termo"], r["tipo"]) != (termo, tipo)
    ]
    recentes.insert(0, {"termo": termo[:80], "tipo": tipo})
    session[CHAVE_SESSAO] = recentes[:MAX_RECENTES]


def pesquisas_recentes(session) -> list[dict]:
    rotulos = dict(TipoBusca.OPCOES)
    return [
        {**r, "rotulo": rotulos.get(r["tipo"], "Tudo")}
        for r in session.get(CHAVE_SESSAO, [])
    ]
