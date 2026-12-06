# web/historico/views.py
from __future__ import annotations

from cadastro.models import Loja
from chamados.models import Chamado
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.views.generic import TemplateView
from iam.mixins import CapabilityRequiredMixin
from iam.models import AuditoriaAcao

from historico.services.auditoria import (
    FiltrosAuditoria,
    auditoria_do_registro,
    consultar_auditoria,
    entidades_auditadas,
)
from historico.services.busca_global import TipoBusca, buscar
from historico.services.consulta_chamado import (
    chamado_da_nf,
    montar_consulta_chamado,
)
from historico.services.eventos import ROTULOS_EVENTO, TipoEvento
from historico.services.lista_chamados import FiltrosChamados, listar_chamados
from historico.services.perfil_loja import montar_perfil_loja
from historico.services.rastreio_ativo import montar_rastreio_ativo
from historico.services.visao_geral import (
    encerramentos_recentes,
    indicadores,
    pesquisas_recentes,
    registrar_pesquisa,
)

# RF-10: o Histórico exige capability própria.
HISTORICO_VISUALIZAR = "historico.visualizar"


class HistoricoChamadosView(CapabilityRequiredMixin, TemplateView):
    """Lista de Chamados da Central (substitui execucao:historico). Somente leitura."""

    template_name = "historico/chamados.html"
    required_capability = HISTORICO_VISUALIZAR
    por_pagina = 50

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        filtros = FiltrosChamados.da_query(self.request.GET)
        pagina = Paginator(listar_chamados(filtros), self.por_pagina).get_page(
            self.request.GET.get("pagina")
        )
        params = self.request.GET.copy()
        params.pop("pagina", None)
        ctx.update(
            {
                "filtros": filtros,
                "pagina": pagina,
                "query_sem_pagina": params.urlencode(),
                "status_opcoes": Chamado.Status.choices,
                "tipo_opcoes": Chamado.Tipo.choices,
            }
        )
        return ctx


class HistoricoChamadoView(CapabilityRequiredMixin, TemplateView):
    """Consulta completa do Chamado (Plano Fase 5.2). Somente leitura."""

    template_name = "historico/chamado.html"
    required_capability = HISTORICO_VISUALIZAR

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        consulta = montar_consulta_chamado(kwargs["chamado_id"])
        if consulta is None:
            raise Http404("Chamado não encontrado.")
        ctx["c"] = consulta
        ctx["chamado"] = consulta.chamado
        ctx["auditoria"] = auditoria_do_registro(
            "chamados.Chamado", consulta.chamado.pk
        )
        return ctx


class HistoricoAuditoriaView(CapabilityRequiredMixin, TemplateView):
    """Trilha de auditoria de ações (ADR-079). Mesma capability do Histórico."""

    template_name = "historico/auditoria.html"
    required_capability = HISTORICO_VISUALIZAR
    por_pagina = 50

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        filtros = FiltrosAuditoria.da_query(self.request.GET)
        pagina = Paginator(consultar_auditoria(filtros), self.por_pagina).get_page(
            self.request.GET.get("pagina")
        )
        params = self.request.GET.copy()
        params.pop("pagina", None)
        ctx.update(
            {
                "filtros": filtros,
                "pagina": pagina,
                "query_sem_pagina": params.urlencode(),
                "resultados": AuditoriaAcao.Resultado.choices,
                "entidades": entidades_auditadas(),
            }
        )
        return ctx


class HistoricoNFView(CapabilityRequiredMixin, TemplateView):
    """Consulta por número de NF de saída (Plano Fase 5.1). Somente leitura."""

    template_name = "historico/nf.html"
    required_capability = HISTORICO_VISUALIZAR

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        chamado = chamado_da_nf(kwargs["numero"])
        if chamado is None:
            raise Http404("NF não encontrada.")
        consulta = montar_consulta_chamado(chamado.pk)
        ctx["c"] = consulta
        ctx["chamado"] = consulta.chamado
        return ctx


class HistoricoLojaView(CapabilityRequiredMixin, TemplateView):
    """Perfil histórico consolidado da loja (RF-09). Somente leitura."""

    template_name = "historico/loja.html"
    required_capability = HISTORICO_VISUALIZAR
    eventos_por_pagina = 30

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        loja = get_object_or_404(Loja, codigo=kwargs["loja_codigo"])
        perfil = montar_perfil_loja(loja)

        tipo_evento = (self.request.GET.get("evento") or "").strip()
        eventos = perfil.eventos
        if tipo_evento:
            eventos = [e for e in eventos if e.tipo_codigo == tipo_evento]

        pagina = Paginator(eventos, self.eventos_por_pagina).get_page(
            self.request.GET.get("pagina")
        )

        ctx.update(
            {
                "perfil": perfil,
                "loja": loja,
                "eventos_pagina": pagina,
                "tipo_evento": tipo_evento,
                "tipos_evento": [(t.value, ROTULOS_EVENTO[t]) for t in TipoEvento],
            }
        )
        return ctx


class HistoricoAtivoTimelineView(CapabilityRequiredMixin, TemplateView):
    """Rastreabilidade por ativo (RF-11). Somente leitura."""

    template_name = "historico/ativo_timeline.html"
    required_capability = HISTORICO_VISUALIZAR

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        rastreio = montar_rastreio_ativo(kwargs["ativo"])
        if rastreio is None:
            raise Http404("Ativo não encontrado em nenhum Chamado.")
        ctx["ativo"] = rastreio.codigo
        ctx["rastreio"] = rastreio
        return ctx


class HistoricoBuscaView(CapabilityRequiredMixin, TemplateView):
    """Visão geral da Central + busca global (Plano Fases 6.2 e 7). Somente leitura."""

    template_name = "historico/busca.html"
    required_capability = HISTORICO_VISUALIZAR

    # links antigos (?loja=, ?ativo=, ?nf=) continuam funcionando
    PARAMETROS_LEGADOS = (
        ("loja", TipoBusca.LOJA),
        ("ativo", TipoBusca.TUDO),  # o campo antigo aceitava código ou nº de série
        ("nf", TipoBusca.NF),
    )

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        get = self.request.GET
        termo = (get.get("q") or "").strip()
        tipo = (get.get("tipo") or TipoBusca.TUDO).strip()
        if not termo:
            for parametro, tipo_legado in self.PARAMETROS_LEGADOS:
                if (get.get(parametro) or "").strip():
                    termo, tipo = get[parametro].strip(), tipo_legado
                    break

        busca = buscar(termo, tipo) if termo else None
        if busca is not None:
            registrar_pesquisa(self.request.session, busca.termo, busca.tipo)

        ctx.update(
            {
                "q": termo,
                "tipo": busca.tipo if busca else TipoBusca.TUDO,
                "tipos": TipoBusca.OPCOES,
                "busca": busca,
                "recentes": pesquisas_recentes(self.request.session),
                "indicadores": indicadores() if busca is None else None,
                "encerramentos": encerramentos_recentes() if busca is None else [],
            }
        )
        return ctx
