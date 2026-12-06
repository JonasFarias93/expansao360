# web/historico/services/lista_chamados.py
"""
Lista de Chamados da Central de Histórico — somente leitura.

Substitui a antiga página "Histórico de Chamados" (execucao:historico), que ficava fora
da Central. Mesma busca por texto e filtro por loja, mais status, tipo e período.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time

from chamados.models import Chamado
from django.db.models import Q, QuerySet
from django.utils import timezone


@dataclass(frozen=True)
class FiltrosChamados:
    q: str = ""
    loja: str = ""  # código da loja (começa com) — o antigo filtro "Java"
    status: str = ""
    tipo: str = ""
    de: date | None = None
    ate: date | None = None

    @property
    def ativos(self) -> bool:
        return any((self.q, self.loja, self.status, self.tipo, self.de, self.ate))

    @classmethod
    def da_query(cls, params) -> FiltrosChamados:
        def texto(nome: str) -> str:
            return (params.get(nome) or "").strip()

        def data(nome: str) -> date | None:
            try:
                return date.fromisoformat(texto(nome)) if texto(nome) else None
            except ValueError:
                return None

        status = texto("status").upper()
        tipo = texto("tipo").upper()
        return cls(
            q=texto("q"),
            loja=texto("loja") or texto("java"),  # "java": parâmetro da página antiga
            status=status if status in Chamado.Status.values else "",
            tipo=tipo if tipo in Chamado.Tipo.values else "",
            de=data("de"),
            ate=data("ate"),
        )


def listar_chamados(filtros: FiltrosChamados) -> QuerySet[Chamado]:
    qs = Chamado.objects.select_related("loja", "projeto").order_by("-criado_em", "-pk")
    if filtros.loja:
        qs = qs.filter(loja__codigo__startswith=filtros.loja)
    if filtros.status:
        qs = qs.filter(status=filtros.status)
    if filtros.tipo:
        qs = qs.filter(tipo=filtros.tipo)
    tz = timezone.get_current_timezone()
    if filtros.de:
        qs = qs.filter(criado_em__gte=datetime.combine(filtros.de, time.min, tzinfo=tz))
    if filtros.ate:
        qs = qs.filter(
            criado_em__lte=datetime.combine(filtros.ate, time.max, tzinfo=tz)
        )
    if filtros.q:
        q = filtros.q
        ids = (
            Chamado.objects.filter(
                Q(protocolo__icontains=q)
                | Q(ticket_externo_id__icontains=q)
                | Q(ticket_externo_sistema__icontains=q)
                | Q(contabilidade_numero__icontains=q)
                | Q(nf_saida_numero__icontains=q)
                | Q(loja__codigo__icontains=q)
                | Q(loja__nome__icontains=q)
                | Q(projeto__codigo__icontains=q)
                | Q(projeto__nome__icontains=q)
                | Q(itens__ativo__icontains=q)
                | Q(itens__numero_serie__icontains=q)
            )
            .values("pk")
            .distinct()
        )
        qs = qs.filter(pk__in=ids)
    return qs
