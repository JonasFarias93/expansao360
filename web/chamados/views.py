# web/chamados/views.py

# ================
# sessao:imports_python
# ================
from __future__ import annotations

import json

# ================
# sessao:imports_apps_locais
# ================
from cadastro.models import Projeto, Subprojeto

# ================
# sessao:imports_django_core
# ================
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import (
    HttpRequest,
    HttpResponse,
    HttpResponseForbidden,
    JsonResponse,
)
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.html import escape
from django.views import View
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.generic import TemplateView
from execucao.services.execution_session import (
    end_session_save,
    get_active_session,
    usuario_tem_sessao_ativa_no_chamado,
)
from iam.decorators import user_has_capability
from iam.execucao_capabilities import (
    CAP_EXECUCAO_CHAMADO_EDITAR,
    CAP_EXECUCAO_CHAMADO_FINALIZAR,
)
from iam.mixins import CapabilityRequiredMixin

from chamados.services.cancelamento import cancelar_chamado
from chamados.services.transicoes import (
    ChamadoEncerrado,
    TransicaoBloqueada,
    TransicaoInvalida,
    finalizar_chamado,
    garantir_editavel,
    transicionar,
)
from chamados.services.configuracao_rede_setup import (
    CAMPOS_REDE_ITEM,
    aplicar_rede_no_item,
    aplicar_segmentacao,
    carregar_regras_ou_vazio,
    contexto_rede,
    dados_rede_para_tela,
    item_no_escopo,
    limpar_rede_calculada,
    segmentacao_efetiva,
    segmentacao_escolhivel,
)
from chamados.services.configuracao_item import (
    definir_status,
    desfazer_configuracao,
    marcar_configurado,
)
from chamados.services.mac_ativo import item_coleta_mac, preparar_dados_ativo
from chamados.services.validacao_rede_abertura import (
    ResultadoGateRede,
    validar_rede_abertura,
)

from .forms import ChamadoCreateForm, ChamadoDadosFiscaisForm
from .models import (
    Chamado,
    EvidenciaChamado,
    InstalacaoItem,
    StatusConfiguracao,
)



class ChamadoCreateAvulsoView(CapabilityRequiredMixin, View):
    required_capability = "execucao.chamado.criar"
    template_name = "execucao/chamado_abertura_avulso.html"

    def get(self, request: HttpRequest) -> HttpResponse:
        from chamados.forms import ChamadoAvulsoCreateForm
        return render(request, self.template_name, {"form": ChamadoAvulsoCreateForm()})

    @transaction.atomic
    def post(self, request: HttpRequest) -> HttpResponse:
        from chamados.forms import ChamadoAvulsoCreateForm
        form = ChamadoAvulsoCreateForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, {"form": form})

        prioridade = form.cleaned_data.get("prioridade") or Chamado.Prioridade.PADRAO
        chamado = Chamado(
            loja=form.cleaned_data["loja"],
            projeto=None,
            subprojeto=None,
            kit=None,
            is_avulso=True,
            status=Chamado.Status.EM_ABERTURA,
            tipo=Chamado.Tipo.ENVIO,
            prioridade=prioridade,
            ticket_externo_sistema=form.cleaned_data["ticket_externo_sistema"].strip(),
            ticket_externo_id=form.cleaned_data["ticket_externo_id"].strip(),
        )
        try:
            chamado.full_clean()  # ticket externo único por sistema
        except ValidationError as exc:
            _push_validation_error_messages(request, exc)
            return render(request, self.template_name, {"form": form})
        chamado.save()
        messages.success(request, f"Chamado avulso {chamado.protocolo} criado.")
        return redirect("execucao:chamado_setup_avulso", chamado_id=chamado.id)

    
# ================
# sessao:chamado_selecao
# ================
class ChamadoSelecaoView(CapabilityRequiredMixin, TemplateView):
    required_capability = "execucao.chamado.criar"
    template_name = "execucao/chamado_selecao.html"


# ================
# sessao:utilitarios_internos
# ================
def _push_validation_error_messages(request: HttpRequest, exc: ValidationError) -> None:
    if hasattr(exc, "message_dict") and getattr(exc, "message_dict", None):
        for _field, msgs in exc.message_dict.items():  # type: ignore[attr-defined]
            for msg in msgs:
                messages.error(request, msg)
        return
    for msg in getattr(exc, "messages", [str(exc)]):
        messages.error(request, msg)


def _is_ajax(request: HttpRequest) -> bool:
    return request.headers.get("X-Requested-With") == "XMLHttpRequest"


def _bloqueio_se_encerrado(request: HttpRequest, chamado: Chamado, *, json: bool = False):
    """
    Guard único das views de escrita (ADR-078, 1.7): delega a `garantir_editavel`.
    Devolve a resposta de bloqueio, ou None quando o Chamado aceita alteração.
    """
    try:
        garantir_editavel(chamado)
    except ChamadoEncerrado as exc:
        msg = " ".join(exc.messages)
        if json or _is_ajax(request):
            return JsonResponse({"ok": False, "erro": msg, "erros": [msg]}, status=400)
        messages.error(request, msg)
        return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)
    return None


def _registrar_log_finalizacao(*, chamado: Chamado, user) -> None:
    fn = getattr(chamado, "registrar_log", None)
    if callable(fn):
        fn(f"Finalizado por {user}.")


# ================
# sessao:ajax_subprojetos
# ================
@login_required
def subprojetos_por_projeto(request: HttpRequest) -> HttpResponse:
    projeto_id = (request.GET.get("projeto") or "").strip()
    options = ['<option value="">---------</option>']
    if not projeto_id.isdigit():
        return HttpResponse("".join(options))
    qs = Subprojeto.objects.filter(projeto_id=projeto_id).order_by("codigo")
    for sp in qs:
        options.append(f'<option value="{sp.pk}">{escape(str(sp))}</option>')
    return HttpResponse("".join(options))


# ================
# sessao:chamado_abertura
# ================
class ChamadoCreateView(CapabilityRequiredMixin, View):
    required_capability = "execucao.chamado.criar"
    template_name = "execucao/chamado_abertura.html"

    def get(self, request: HttpRequest) -> HttpResponse:
        return render(request, self.template_name, {"form": ChamadoCreateForm()})

    @transaction.atomic
    def post(self, request: HttpRequest) -> HttpResponse:
        form = ChamadoCreateForm(request.POST)
        if not form.is_valid():
            return render(request, self.template_name, {"form": form})

        prioridade = form.cleaned_data.get("prioridade") or Chamado.Prioridade.PADRAO
        chamado = Chamado(
            loja=form.cleaned_data["loja"],
            projeto=form.cleaned_data["projeto"],
            subprojeto=form.cleaned_data["subprojeto"],
            kit=form.cleaned_data["kit"],
            status=Chamado.Status.EM_ABERTURA,
            tipo=Chamado.Tipo.ENVIO,
            ticket_externo_sistema=(form.cleaned_data.get("ticket_externo_sistema") or "").strip(),
            ticket_externo_id=(form.cleaned_data.get("ticket_externo_id") or "").strip(),
            prioridade=prioridade,
        )
        try:
            chamado.full_clean()
        except ValidationError as exc:
            _push_validation_error_messages(request, exc)
            return render(request, self.template_name, {"form": form})

        chamado.save()
        chamado.gerar_itens_de_instalacao()
        messages.success(request, f"Chamado {chamado.protocolo} criado. Complete o setup para entrar na fila.")
        return redirect("execucao:chamado_setup", chamado_id=chamado.id)


# ================
# sessao:gate_rede_abertura (ADR-071)
# ================
def _aplicar_rede_do_setup(request: HttpRequest, chamado: Chamado, itens) -> list[str]:
    """
    ADR-075: grava a segmentação do Chamado e recalcula no servidor os dados de rede de cada
    item a partir do Nº. IP/máscara/gateway/hostname enviados pelo navegador são ignorados.
    Trocar a segmentação recalcula todos os itens.
    """
    erros = aplicar_segmentacao(chamado, request.POST.get("segmentacao_rede"))
    regras = carregar_regras_ou_vazio()
    contexto = contexto_rede(chamado, regras)
    for item in itens:
        if item_no_escopo(item):
            erros += aplicar_rede_no_item(
                item, request.POST.get(f"numero_logico_{item.id}"), regras, contexto
            )
        else:
            item.numero_logico = None
            limpar_rede_calculada(item)
        item.save(update_fields=["deve_configurar", *CAMPOS_REDE_ITEM])
    return erros


def _contexto_setup_rede(chamado: Chamado, itens) -> dict:
    """Segmentação e dados de rede por item para a tela (o JS antecipa; o servidor decide)."""
    dados = dados_rede_para_tela(chamado, itens, carregar_regras_ou_vazio())
    efetiva = segmentacao_efetiva(chamado)
    for item in itens:
        # opções do Nº na segmentação atual (o JS troca ao mudar a segmentação)
        item.numeros_rede = dados.get(item.id, {}).get("numeros", {}).get(efetiva, [])
    return {
        "segmentacao_escolhivel": segmentacao_escolhivel(chamado),
        "segmentacao_efetiva": segmentacao_efetiva(chamado),
        "segmentacao_opcoes": Chamado.SegmentacaoRede.choices,
        "rede_itens": dados,
        "rede_itens_json": json.dumps({str(k): v for k, v in dados.items()}),
        "rede_itens_dados": {str(k): v for k, v in dados.items()},
    }


def _contexto_gate(gate: ResultadoGateRede) -> dict:
    return {"bloqueios_rede": list(gate.bloqueios), "motivos_bloqueio": gate.mensagens()}


def _promover_ou_bloquear(request: HttpRequest, chamado: Chamado, erros: list[str], rota_setup: str):
    """Leva o Chamado para a fila só se não houver erro de formato e o gate liberar (ADR-078)."""
    pendencias: list[str] = list(erros)
    if not erros:
        try:
            transicionar(chamado, Chamado.Status.ABERTO, request.user)
        except TransicaoBloqueada as exc:
            pendencias = [p.message for p in exc.pendencias]

    if pendencias:
        for msg in pendencias:
            messages.error(request, msg)
        messages.warning(request, "Dados salvos. O Chamado continua em abertura até a rede estar correta.")
        return redirect(rota_setup, chamado_id=chamado.id)

    messages.success(request, f"Chamado {chamado.protocolo} validado e enviado para a fila.")
    return redirect("execucao:fila")


# ================
# sessao:chamado_setup
# ================
@method_decorator(ensure_csrf_cookie, name="dispatch")
class ChamadoSetupView(CapabilityRequiredMixin, View):
    required_capability = "execucao.chamado.criar"
    template_name = "execucao/chamado_setup.html"

    def get(self, request: HttpRequest, chamado_id: int) -> HttpResponse:
        chamado = get_object_or_404(
            Chamado.objects.select_related("loja", "projeto", "subprojeto", "kit"),
            pk=chamado_id,
        )
                
        if chamado.status != Chamado.Status.EM_ABERTURA:
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        chamado.gerar_itens_de_instalacao()
        itens_qs = chamado.itens.select_related("equipamento").all().order_by("id")

        gate = validar_rede_abertura(chamado)

        config_total = itens_qs.filter(deve_configurar=True).count()
        config_done = (
            itens_qs.filter(deve_configurar=True, status_configuracao=StatusConfiguracao.CONFIGURADO)
            .exclude(ip__isnull=True).count()  # ip vazio é gravado como NULL; exclude(ip="") virava "ip = NULL" e zerava a conta
        )
        config_pct = int((config_done * 100) / config_total) if config_total else 0

        itens = list(itens_qs)
        return render(request, self.template_name, {
            "chamado": chamado,
            "itens": itens,
            "config_total": config_total,
            "config_done": config_done,
            "config_pct": config_pct,
            **_contexto_gate(gate),
            **_contexto_setup_rede(chamado, itens),
            "is_setup": True,
        })


# ================
# sessao:historico
# ================
class HistoricoView(CapabilityRequiredMixin, TemplateView):
    template_name = "execucao/historico_chamados.html"
    required_capability = "execucao.chamado.visualizar"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        q = (self.request.GET.get("q") or "").strip()
        java = (self.request.GET.get("java") or "").strip()

        chamados = Chamado.objects.all().select_related("loja", "projeto").order_by("-criado_em")
        if java:
            chamados = chamados.filter(loja__codigo__startswith=java)
        if q:
            chamados = chamados.filter(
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
            ).distinct()

        ctx["q"] = q
        ctx["java"] = java
        ctx["chamados"] = chamados[:200]
        return ctx



# ================
# sessao:chamado_workflow_acoes
# ================
class ChamadoInformarContabilView(CapabilityRequiredMixin, View):
    """Gate 2 (EM_EXECUCAO → AGUARDANDO_NF): grava o contábil junto com a transição (ADR-078)."""

    required_capability = "execucao.chamado.editar_referencias"

    @transaction.atomic
    def post(self, request: HttpRequest, chamado_id: int, *args, **kwargs) -> HttpResponse:
        chamado = get_object_or_404(Chamado, pk=chamado_id)
        chamado.gerar_itens_de_instalacao()

        if (bloqueio := _bloqueio_se_encerrado(request, chamado)) is not None:
            return bloqueio

        numero = (request.POST.get("contabilidade_numero") or "").strip()
        if not numero:
            messages.error(request, "Informe o número do chamado contábil.")
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        chamado.contabilidade_numero = numero
        try:
            chamado.full_clean()
            transicionar(
                chamado,
                Chamado.Status.AGUARDANDO_NF,
                request.user,
                campos=["contabilidade_numero"],
            )
        except ValidationError as exc:
            _push_validation_error_messages(request, exc)
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        messages.success(request, "Chamado contábil informado.")
        return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)


class ChamadoInformarNFSaidaView(CapabilityRequiredMixin, View):
    """Gate 3 (AGUARDANDO_NF → AGUARDANDO_COLETA): grava a NF junto com a transição (ADR-078)."""

    required_capability = "execucao.chamado.editar_referencias"

    @transaction.atomic
    def post(self, request: HttpRequest, chamado_id: int, *args, **kwargs) -> HttpResponse:
        chamado = get_object_or_404(Chamado, pk=chamado_id)

        if (bloqueio := _bloqueio_se_encerrado(request, chamado)) is not None:
            return bloqueio

        numero = (request.POST.get("nf_saida_numero") or "").strip()
        if not numero:
            messages.error(request, "Informe o número da NF de saída.")
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        chamado.nf_saida_numero = numero
        try:
            chamado.full_clean()
            transicionar(
                chamado,
                Chamado.Status.AGUARDANDO_COLETA,
                request.user,
                campos=["nf_saida_numero"],
            )
        except ValidationError as exc:
            _push_validation_error_messages(request, exc)
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        messages.success(request, "NF de saída informada.")
        return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)


class ChamadoConfirmarColetaView(CapabilityRequiredMixin, View):
    required_capability = "execucao.chamado.confirmar_coleta"

    @transaction.atomic
    def post(self, request: HttpRequest, chamado_id: int, *args, **kwargs) -> HttpResponse:
        chamado = get_object_or_404(
            Chamado.objects.select_for_update(of=("self",)),
            pk=chamado_id,
        )

        if (bloqueio := _bloqueio_se_encerrado(request, chamado)) is not None:
            return bloqueio

        if chamado.tipo != Chamado.Tipo.ENVIO:
            messages.error(request, "Ação disponível apenas para chamados do tipo ENVIO.")
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        if not (chamado.nf_saida_numero or "").strip():
            messages.error(request, "Informe a NF de saída antes de confirmar a coleta.")
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        if chamado.coleta_confirmada_em is not None:
            messages.info(request, "Coleta já confirmada.")
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        chamado.coleta_confirmada = True
        chamado.coleta_confirmada_em = timezone.now()
        chamado.coleta_confirmada_por = request.user if request.user.is_authenticated else None

        try:
            chamado.full_clean()
        except ValidationError as exc:
            _push_validation_error_messages(request, exc)
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        chamado.save(update_fields=["coleta_confirmada", "coleta_confirmada_em", "coleta_confirmada_por"])
        messages.success(request, "Coleta confirmada.")
        return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)


# ================
# sessao:chamado_itens_update
# ================
class ChamadoAtualizarItensView(CapabilityRequiredMixin, View):
    required_capability = "execucao.chamado.editar_itens"

    @transaction.atomic
    def post(self, request: HttpRequest, chamado_id: int, *args, **kwargs) -> HttpResponse:
        chamado = get_object_or_404(Chamado, pk=chamado_id)

        if (bloqueio := _bloqueio_se_encerrado(request, chamado)) is not None:
            return bloqueio

        chamado.gerar_itens_de_instalacao()
        itens = list(chamado.itens.select_related("equipamento").all())
        if not itens:
            messages.warning(request, "Este chamado não possui itens para atualizar.")
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        # MODO SETUP (EM_ABERTURA)
        # ADR-071: salva o que foi informado e só promove se o gate de rede liberar.
        if chamado.status == Chamado.Status.EM_ABERTURA:
            for item in itens:
                item.deve_configurar = (
                    item.equipamento_configuravel
                    and request.POST.get(f"deve_configurar_{item.id}") == "on"
                )
            erros = _aplicar_rede_do_setup(request, chamado, itens)
            return _promover_ou_bloquear(request, chamado, erros, "execucao:chamado_setup")

        # MODO OPERACIONAL (ABERTO+)
        # Fase 2.1: editar itens na execução exige sessão ativa do usuário no Chamado
        if not usuario_tem_sessao_ativa_no_chamado(user=request.user, chamado=chamado):
            messages.error(request, "Sessão ativa é obrigatória para editar os itens deste chamado.")
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        # ADR-076: Ativo/Série/MAC pelo serviço único; com erro, nada é gravado.
        erros_ativo: list[str] = []
        alteracoes: list[tuple] = []
        for item in itens:
            update_fields: list[str] = []
            deve_configurar = request.POST.get(f"deve_configurar_{item.id}") == "on"
            ip_raw = (request.POST.get(f"ip_{item.id}") or "").strip()

            if not item.equipamento_configuravel:
                deve_configurar = False
                ip_raw = ""

            item.deve_configurar = deve_configurar
            item.ip = ip_raw or None
            update_fields += ["deve_configurar", "ip"]

            if item.tem_ativo:
                chave_mac = f"mac_{item.id}"
                mac_enviado = request.POST.get(chave_mac) if chave_mac in request.POST else None
                erros_ativo += preparar_dados_ativo(
                    item,
                    ativo=request.POST.get(f"ativo_{item.id}") or "",
                    serie=request.POST.get(f"serie_{item.id}") or "",
                    mac=mac_enviado,
                )
                update_fields += ["ativo", "numero_serie"]
                if mac_enviado is not None and item_coleta_mac(item):
                    update_fields.append("mac")
            else:
                item.confirmado = request.POST.get(f"confirmado_{item.id}") == "on"
                update_fields += ["confirmado"]

            alteracoes.append((item, update_fields))

        if erros_ativo:
            for msg in erros_ativo:
                messages.error(request, msg)
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        for item, update_fields in alteracoes:
            item.save(update_fields=update_fields)

        if chamado.status == Chamado.Status.ABERTO:
            transicionar(chamado, Chamado.Status.EM_EXECUCAO, request.user)  # itens existem (checado acima)

        messages.success(request, "Itens atualizados com sucesso.")
        return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)


# ================
# sessao:chamado_salvar_execucao
# ================
class ChamadoSalvarDadosFiscaisView(View):
    required_capability = "execucao.chamado_editar"

    @transaction.atomic
    def post(self, request: HttpRequest, chamado_id: int, *args, **kwargs) -> HttpResponse:
        chamado = get_object_or_404(Chamado, pk=chamado_id)

        if not user_has_capability(request.user, CAP_EXECUCAO_CHAMADO_EDITAR):
            return HttpResponseForbidden("Permissão insuficiente.")

        if not usuario_tem_sessao_ativa_no_chamado(user=request.user, chamado=chamado):
            return HttpResponseForbidden("Sessão ativa é obrigatória para editar este chamado.")

        if (bloqueio := _bloqueio_se_encerrado(request, chamado)) is not None:
            return bloqueio

        form = ChamadoDadosFiscaisForm(request.POST, instance=chamado)
        if not form.is_valid():
            for errs in form.errors.values():
                for e in errs:
                    messages.error(request, e)
            return redirect("execucao:chamado_setup", chamado_id=chamado.id)

        obj = form.save(commit=False)
        obj.save(update_fields=["contabilidade_numero", "nf_saida_numero"])
        messages.success(request, "Dados salvos com sucesso.")
        return redirect("execucao:chamado_setup", chamado_id=chamado.id)


# ================
# sessao:item_configuracao
# ================
class ItemSetStatusConfiguracaoView(CapabilityRequiredMixin, View):
    required_capability = "execucao.item_configuracao.alterar_status"

    @transaction.atomic
    def post(self, request: HttpRequest, chamado_id: int, item_id: int, *args, **kwargs) -> HttpResponse:
        chamado = get_object_or_404(Chamado, pk=chamado_id)

        if (bloqueio := _bloqueio_se_encerrado(request, chamado)) is not None:
            return bloqueio

        item = get_object_or_404(InstalacaoItem, pk=item_id, chamado=chamado)
        status = (request.POST.get("status") or "").strip()
        motivo = (request.POST.get("motivo") or "").strip()

        validos = {c[0] for c in StatusConfiguracao.choices}
        if status not in validos:
            messages.error(request, "Status inválido.")
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        if status == item.status_configuracao:
            messages.info(request, "Este item já está nesse status.")
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        # ADR-077: status e autoria mudam juntos, pelo serviço de chamados/
        try:
            definir_status(item, request.user, status, motivo)
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        messages.success(request, "Status de configuração atualizado.")
        return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)


class ItemMarcarConfiguradoView(CapabilityRequiredMixin, View):
    required_capability = "execucao.chamado_editar"

    @transaction.atomic
    def post(self, request: HttpRequest, item_id: int, *args, **kwargs) -> HttpResponse:
        item = get_object_or_404(
            InstalacaoItem.objects.select_related("chamado", "configurado_por"),
            pk=item_id,
        )
        chamado = item.chamado

        if not usuario_tem_sessao_ativa_no_chamado(user=request.user, chamado=chamado):
            return JsonResponse({"ok": False, "error": "SESSAO_INATIVA"}, status=403)

        if (bloqueio := _bloqueio_se_encerrado(request, chamado, json=True)) is not None:
            return bloqueio

        if item.configurado:
            return JsonResponse({
                "ok": True,
                "already_configured": True,
                "item_id": item.id,
                "configurado_em": item.configurado_em.isoformat() if item.configurado_em else None,
                "configurado_por": getattr(item.configurado_por, "username", None),
            }, status=200)

        # ADR-077: status CONFIGURADO + autoria + log (progresso e fila passam a contar)
        marcar_configurado(item, request.user)

        return JsonResponse({
            "ok": True,
            "already_configured": False,
            "item_id": item.id,
            "configurado_em": item.configurado_em.isoformat(),
            "configurado_por": getattr(item.configurado_por, "username", None),
        }, status=200)


class ItemDesfazerConfiguracaoView(CapabilityRequiredMixin, View):
    """ADR-077: volta o item para pendente (AGUARDANDO) com motivo; mesma permissão de marcar."""

    required_capability = "execucao.chamado_editar"

    @transaction.atomic
    def post(self, request: HttpRequest, item_id: int, *args, **kwargs) -> HttpResponse:
        item = get_object_or_404(
            InstalacaoItem.objects.select_related("chamado"), pk=item_id
        )
        chamado = item.chamado

        if not usuario_tem_sessao_ativa_no_chamado(user=request.user, chamado=chamado):
            return JsonResponse({"ok": False, "error": "SESSAO_INATIVA"}, status=403)
        if (bloqueio := _bloqueio_se_encerrado(request, chamado, json=True)) is not None:
            return bloqueio

        try:
            desfazer_configuracao(item, request.user, request.POST.get("motivo") or "")
        except ValidationError as exc:
            return JsonResponse({"ok": False, "erro": " ".join(exc.messages)}, status=400)

        return JsonResponse(
            {"ok": True, "item_id": item.id, "status": item.status_configuracao}, status=200
        )


# ================
# sessao:chamado_finalizacao
# ================
class ChamadoFinalizarView(CapabilityRequiredMixin, View):
    required_capability = CAP_EXECUCAO_CHAMADO_FINALIZAR

    @transaction.atomic
    def post(self, request: HttpRequest, chamado_id: int, *args, **kwargs) -> HttpResponse:
        chamado = get_object_or_404(
            Chamado.objects.select_for_update(of=("self",)),
            pk=chamado_id,
        )

        if chamado.status == Chamado.Status.FINALIZADO:
            messages.info(request, "Chamado já está finalizado.")
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        if (bloqueio := _bloqueio_se_encerrado(request, chamado)) is not None:
            return bloqueio

        sessao = get_active_session(chamado=chamado)
        if sessao is None:
            if _is_ajax(request):
                return JsonResponse({"ok": False, "error": "SEM_SESSAO"}, status=403)
            return HttpResponseForbidden("Sem sessão ativa no chamado.")

        try:
            result = finalizar_chamado(chamado, request.user)
        except TransicaoInvalida as exc:
            msg = " ".join(exc.messages)
            if _is_ajax(request):
                return JsonResponse({
                    "ok": False,
                    "pendencias": {
                        "gerais": [{"code": "TRANSICAO_INVALIDA", "message": msg, "field": None}],
                        "fiscais": [], "coleta": [], "itens": [],
                    },
                }, status=400)
            messages.error(request, msg)
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        if not result.ok:
            if _is_ajax(request):
                return JsonResponse({
                    "ok": False,
                    "pendencias": {
                        "gerais": [p.__dict__ for p in result.gerais],
                        "fiscais": [p.__dict__ for p in result.fiscais],
                        "coleta": [p.__dict__ for p in result.coleta],
                        "itens": [p.__dict__ for p in result.itens],
                    },
                }, status=400)

            messages.error(request, "Não é possível finalizar. Existem pendências:")
            for p in result.gerais:
                messages.error(request, p.message)
            for p in result.fiscais:
                messages.error(request, f"Fiscal: {p.message}")
            for p in result.coleta:
                messages.error(request, f"Coleta: {p.message}")
            for it in result.itens[:20]:
                messages.error(request, f"Item {it.item_id} ({it.equipamento}): {it.message}")
            if len(result.itens) > 20:
                messages.error(request, f"... e mais {len(result.itens) - 20} pendência(s) de itens.")
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        sessao.ended_at = timezone.now()
        sessao.ended_reason = sessao.EndReason.FINALIZADO
        sessao.save(update_fields=["ended_at", "ended_reason"])
        _registrar_log_finalizacao(chamado=chamado, user=request.user)

        hhmm = timezone.localtime().strftime("%H:%M")
        messages.success(request, f"Finalizado por {request.user} às {hhmm}.")

        if _is_ajax(request):
            return JsonResponse({"ok": True, "status": chamado.status}, status=200)

        return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)


# ================
# sessao:chamado_cancelamento
# ================
class ChamadoCancelarView(CapabilityRequiredMixin, View):
    required_capability = "execucao.chamado.cancelar"

    @transaction.atomic
    def post(self, request: HttpRequest, chamado_id: int, *args, **kwargs) -> HttpResponse:
        chamado = get_object_or_404(Chamado.objects.select_for_update(of=("self",)), pk=chamado_id)
        motivo = (request.POST.get("motivo") or "").strip()

        try:
            cancelar_chamado(chamado, request.user, motivo)
        except ValidationError as exc:
            _push_validation_error_messages(request, exc)
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        messages.success(request, f"Chamado {chamado.protocolo} cancelado.")
        return redirect("execucao:historico")


# ================
# sessao:evidencias
# ================
class ChamadoAdicionarEvidenciaView(CapabilityRequiredMixin, View):
    required_capability = "execucao.evidencia.upload"

    def post(self, request: HttpRequest, chamado_id: int, *args, **kwargs) -> HttpResponse:
        chamado = get_object_or_404(Chamado, pk=chamado_id)
        tipo = (request.POST.get("tipo") or "").strip()
        descricao = (request.POST.get("descricao") or "").strip()
        arquivo = request.FILES.get("arquivo")

        if (bloqueio := _bloqueio_se_encerrado(request, chamado)) is not None:
            return bloqueio

        if not arquivo:
            messages.error(request, "Selecione um arquivo para anexar.")
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        tipos_validos = {t for t, _ in EvidenciaChamado.Tipo.choices}
        if tipo not in tipos_validos:
            messages.error(request, "Tipo de evidência inválido.")
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        EvidenciaChamado.objects.create(chamado=chamado, tipo=tipo, descricao=descricao, arquivo=arquivo)
        messages.success(request, "Evidência anexada com sucesso.")
        return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)


class EvidenciaRemoverView(CapabilityRequiredMixin, View):
    required_capability = "execucao.evidencia.remover"

    def post(self, request: HttpRequest, chamado_id: int, evidencia_id: int, *args, **kwargs) -> HttpResponse:
        chamado = get_object_or_404(Chamado, pk=chamado_id)

        if (bloqueio := _bloqueio_se_encerrado(request, chamado)) is not None:
            return bloqueio

        ev = get_object_or_404(EvidenciaChamado, pk=evidencia_id, chamado_id=chamado.id)
        ev.delete()
        messages.success(request, "Evidência removida.")
        return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)



# ================
# sessao:chamado_setup_avulso
# ================
class ChamadoSetupAvulsoView(CapabilityRequiredMixin, View):
    required_capability = "execucao.chamado.criar"
    template_name = "execucao/chamado_setup_avulso.html"

    def get(self, request: HttpRequest, chamado_id: int) -> HttpResponse:
        from cadastro.models import Equipamento, TipoEquipamento
        chamado = get_object_or_404(Chamado, pk=chamado_id, is_avulso=True)
        if chamado.status != Chamado.Status.EM_ABERTURA:
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)
        itens = list(chamado.itens.select_related("equipamento").all().order_by("id"))
        return render(request, self.template_name, {
            "chamado": chamado,
            "itens": itens,
            "equipamentos": Equipamento.objects.order_by("nome"),
            **_contexto_gate(validar_rede_abertura(chamado)),
            **_contexto_setup_rede(chamado, itens),
        })

    @transaction.atomic
    def post(self, request: HttpRequest, chamado_id: int) -> HttpResponse:
        from cadastro.models import Equipamento, TipoEquipamento
        chamado = get_object_or_404(Chamado, pk=chamado_id, is_avulso=True)

        if chamado.status != Chamado.Status.EM_ABERTURA:
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        # salvar → grava a rede dos itens configuráveis e promove só se o gate liberar (ADR-071)
        if request.POST.get("acao") == "salvar":
            itens = list(chamado.itens.all().order_by("id"))
            erros = _aplicar_rede_do_setup(request, chamado, itens)
            return _promover_ou_bloquear(request, chamado, erros, "execucao:chamado_setup_avulso")

        # adicionar item
        eq_id = request.POST.get("equipamento")
        tipo_id = request.POST.get("tipo")
        quantidade = request.POST.get("quantidade", 1)

        try:
            equipamento = Equipamento.objects.get(pk=eq_id)
            tipo = TipoEquipamento.objects.get(pk=tipo_id)
            quantidade = int(quantidade)
            if quantidade < 1:
                raise ValueError
        except (Equipamento.DoesNotExist, TipoEquipamento.DoesNotExist, ValueError, TypeError):
            messages.error(request, "Equipamento, tipo ou quantidade inválidos.")
            return redirect("execucao:chamado_setup_avulso", chamado_id=chamado.id)

        # O tipo precisa ser da categoria do equipamento e estar disponível
        # (mesma regra do endpoint de tipos por equipamento usado pela tela).
        if tipo.categoria_id != equipamento.categoria_id or not tipo.disponivel:
            messages.error(
                request,
                f"O tipo '{tipo.nome}' não pertence ao equipamento '{equipamento.nome}'. Escolha um tipo da lista.",
            )
            return redirect("execucao:chamado_setup_avulso", chamado_id=chamado.id)

        if equipamento.tem_ativo:
            for _ in range(quantidade):
                InstalacaoItem.objects.create(
                    chamado=chamado,
                    equipamento=equipamento,
                    tipo=str(tipo),
                    chave_item_rede=tipo.chave_item_rede,
                    quantidade=1,
                    tem_ativo=True,
                    deve_configurar=equipamento.configuravel,
                    requer_configuracao=equipamento.configuravel,
                )
        else:
            InstalacaoItem.objects.create(
                chamado=chamado,
                equipamento=equipamento,
                tipo=str(tipo),
                chave_item_rede=tipo.chave_item_rede,
                quantidade=quantidade,
                tem_ativo=False,
            )

        messages.success(request, f"Item '{equipamento.nome}' adicionado.")
        return redirect("execucao:chamado_setup_avulso", chamado_id=chamado.id)