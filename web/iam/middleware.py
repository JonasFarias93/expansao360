# web/iam/middleware.py
"""
ADR-079 — AuditoriaMiddleware.

Registra em iam.AuditoriaAcao:
- NEGADO: toda resposta 403 (qualquer método), com a capability quando conhecida
- PERMITIDO: toda escrita (POST/PUT/PATCH/DELETE) de usuário autenticado que passou
  pelo IAM (status final em `status_http`: 400 de validação continua PERMITIDO)
- ERRO: escrita que terminou em exceção não tratada (500)
"""

from __future__ import annotations

import logging

from iam.auditoria import ACOES_IGNORADAS, CapabilityNegada, entidade_da_url, registrar
from iam.models import AuditoriaAcao

logger = logging.getLogger(__name__)

METODOS_DE_ESCRITA = {"POST", "PUT", "PATCH", "DELETE"}


class AuditoriaMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        try:
            self._auditar(request, response.status_code)
        except Exception:  # a auditoria nunca derruba a requisição
            logger.exception("Falha na auditoria de %s %s", request.method, request.path)
        return response

    def process_view(self, request, view_func, view_args, view_kwargs):
        view_class = getattr(view_func, "view_class", None)
        request._auditoria_view_class = view_class
        request._auditoria_capability = (
            getattr(view_class, "required_capability", "") or ""
        )

    def process_exception(self, request, exception):
        if isinstance(exception, CapabilityNegada):
            request._auditoria_capability = exception.capability
            request._auditoria_capability_negada = True
        elif not hasattr(request, "_auditoria_excecao"):
            request._auditoria_excecao = type(exception).__name__

    def _auditar(self, request, status: int) -> None:
        if getattr(request, "_auditoria_ja_registrada", False):
            return
        match = getattr(request, "resolver_match", None)
        acao = match.view_name if match else ""
        if acao in ACOES_IGNORADAS or request.path.startswith(("/static/", "/media/")):
            return

        # 405: o método nem chegou a uma ação (ex.: POST numa página só de leitura)
        escrita = request.method in METODOS_DE_ESCRITA and status != 405
        autenticado = getattr(getattr(request, "user", None), "is_authenticated", False)

        if status == 403:
            resultado = AuditoriaAcao.Resultado.NEGADO
        elif escrita and autenticado and status >= 500:
            resultado = AuditoriaAcao.Resultado.ERRO
        elif escrita and autenticado:
            resultado = AuditoriaAcao.Resultado.PERMITIDO
        else:
            return

        detalhe = {}
        if status == 403:
            detalhe["motivo"] = (
                "capability"
                if getattr(request, "_auditoria_capability_negada", False)
                else "regra"
            )
        excecao = getattr(request, "_auditoria_excecao", "")
        if excecao:
            detalhe["excecao"] = excecao

        entidade, registro_id = entidade_da_url(
            match, getattr(request, "_auditoria_view_class", None)
        )
        registrar(
            request=request,
            acao=acao or request.path,
            resultado=resultado,
            capability=getattr(request, "_auditoria_capability", ""),
            entidade=entidade,
            registro_id=registro_id,
            status_http=status,
            detalhe=detalhe,
        )
