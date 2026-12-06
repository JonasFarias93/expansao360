# web/iam/auditoria.py
"""
ADR-079 — trilha de auditoria de ações.

- `CapabilityNegada`: PermissionDenied que carrega a capability exigida, para a
  auditoria registrar qual permissão faltou.
- `registrar(...)`: grava uma linha em AuditoriaAcao. Nunca derruba a requisição.

iam/ não importa apps de cima: a entidade é deduzida dos nomes dos parâmetros da URL.
"""

from __future__ import annotations

import logging

from django.conf import settings
from django.core.exceptions import PermissionDenied

logger = logging.getLogger(__name__)

# parâmetro da URL → entidade (rótulo app.Model, sem importar o app)
ENTIDADE_POR_PARAMETRO = {
    "chamado_id": "chamados.Chamado",
    "item_id": "chamados.InstalacaoItem",
    "evidencia_id": "chamados.EvidenciaChamado",
    "user_id": settings.AUTH_USER_MODEL,
    "loja_codigo": "cadastro.Loja",
    "ativo": "ativo",
    "numero": "nf",
}

# não são ações do sistema (autenticação tem trilha própria do Django)
ACOES_IGNORADAS = {"login", "logout", "admin:login", "admin:logout"}


class CapabilityNegada(PermissionDenied):
    def __init__(self, capability: str = ""):
        super().__init__(f"Capability exigida: {capability}" if capability else "")
        self.capability = capability


def exigir_capability(user, code: str) -> None:
    """Levanta CapabilityNegada se o usuário não tem a capability."""
    from iam.decorators import user_has_capability

    if not user_has_capability(user, code):
        raise CapabilityNegada(code)


def marcar_negacao(request, code: str) -> None:
    """Para views que respondem 403 sem levantar exceção: informa a capability que faltou."""
    request._auditoria_capability = code
    request._auditoria_capability_negada = True


def entidade_da_url(resolver_match, view_class=None) -> tuple[str, str]:
    kwargs = getattr(resolver_match, "kwargs", None) or {}
    for parametro, entidade in ENTIDADE_POR_PARAMETRO.items():
        if parametro in kwargs:
            return entidade, str(kwargs[parametro])
    if "pk" in kwargs:
        model = getattr(view_class, "model", None)
        label = model._meta.label if model is not None else ""
        return label, str(kwargs["pk"])
    return "", ""


def ip_da_requisicao(request) -> str | None:
    return request.META.get("REMOTE_ADDR") or None


def registrar(
    *,
    request,
    acao: str,
    resultado: str,
    capability: str = "",
    entidade: str = "",
    registro_id: str = "",
    status_http: int | None = None,
    detalhe: dict | None = None,
) -> None:
    from iam.models import AuditoriaAcao

    user = getattr(request, "user", None)
    autenticado = bool(user and user.is_authenticated)
    try:
        AuditoriaAcao.objects.create(
            usuario=user if autenticado else None,
            usuario_nome=user.get_username() if autenticado else "",
            capability=capability or "",
            acao=acao[:150],
            metodo=request.method[:10],
            caminho=request.path[:255],
            entidade=entidade,
            registro_id=registro_id[:64],
            resultado=resultado,
            status_http=status_http,
            detalhe=detalhe or {},
            ip=ip_da_requisicao(request),
        )
    except Exception:  # a auditoria não pode derrubar a operação
        logger.exception(
            "Falha ao gravar auditoria de %s %s", request.method, request.path
        )
