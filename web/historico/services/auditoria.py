# web/historico/services/auditoria.py
"""
Consulta da trilha de auditoria (ADR-079) — somente leitura.
Auditoria = quem fez o quê no sistema; histórico operacional fica nas outras páginas.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time

from django.db.models import QuerySet
from django.utils import timezone
from iam.models import AuditoriaAcao


@dataclass(frozen=True)
class FiltrosAuditoria:
    usuario: str = ""
    resultado: str = ""
    acao: str = ""
    capability: str = ""
    entidade: str = ""
    registro_id: str = ""
    de: date | None = None
    ate: date | None = None

    @classmethod
    def da_query(cls, params) -> FiltrosAuditoria:
        def texto(nome: str) -> str:
            return (params.get(nome) or "").strip()

        def data(nome: str) -> date | None:
            try:
                return date.fromisoformat(texto(nome)) if texto(nome) else None
            except ValueError:
                return None

        resultado = texto("resultado").upper()
        return cls(
            usuario=texto("usuario"),
            resultado=resultado if resultado in AuditoriaAcao.Resultado.values else "",
            acao=texto("acao"),
            capability=texto("capability"),
            entidade=texto("entidade"),
            registro_id=texto("registro_id"),
            de=data("de"),
            ate=data("ate"),
        )


def consultar_auditoria(filtros: FiltrosAuditoria) -> QuerySet[AuditoriaAcao]:
    qs = AuditoriaAcao.objects.select_related("usuario").order_by("-ocorrido_em", "-id")
    if filtros.usuario:
        qs = qs.filter(usuario_nome__icontains=filtros.usuario)
    if filtros.resultado:
        qs = qs.filter(resultado=filtros.resultado)
    if filtros.acao:
        qs = qs.filter(acao__icontains=filtros.acao)
    if filtros.capability:
        qs = qs.filter(capability__icontains=filtros.capability)
    if filtros.entidade:
        qs = qs.filter(entidade=filtros.entidade)
    if filtros.registro_id:
        qs = qs.filter(registro_id=filtros.registro_id)
    tz = timezone.get_current_timezone()
    if filtros.de:
        qs = qs.filter(
            ocorrido_em__gte=datetime.combine(filtros.de, time.min, tzinfo=tz)
        )
    if filtros.ate:
        qs = qs.filter(
            ocorrido_em__lte=datetime.combine(filtros.ate, time.max, tzinfo=tz)
        )
    return qs


def auditoria_do_registro(
    entidade: str, registro_id, *, limite: int = 50
) -> list[AuditoriaAcao]:
    return list(
        consultar_auditoria(
            FiltrosAuditoria(entidade=entidade, registro_id=str(registro_id))
        )[:limite]
    )


def entidades_auditadas() -> list[str]:
    return list(
        AuditoriaAcao.objects.exclude(entidade="")
        .order_by("entidade")
        .values_list("entidade", flat=True)
        .distinct()
    )
