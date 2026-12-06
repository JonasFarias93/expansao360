# web/execucao/views.py
from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Case, Count, IntegerField, Q, Value, When
from django.http import HttpResponseBadRequest, QueryDict
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST
from django.views.generic import TemplateView
from django.db import transaction
from django.http import HttpResponseBadRequest, JsonResponse, QueryDict
...
from django.views import View
from django.views.generic import TemplateView

from chamados.services.gates import gate_confirmar_coleta
from chamados.services.transicoes import (
    ChamadoEncerrado,
    aceita_nf_saida,
    avancar_no_salvar,
    garantir_editavel,
    proxima_etapa,
)
from chamados.services.mac_ativo import (
    anotar_coleta_mac,
    item_coleta_mac,
    preparar_dados_ativo,
)

from cadastro.models import Projeto
from chamados.forms import ChamadoDadosFiscaisForm
from iam.decorators import user_has_capability
from iam.execucao_capabilities import (
    CAP_EXECUCAO_CHAMADO_EDITAR,
    CAP_EXECUCAO_CHAMADO_FINALIZAR,
    CAP_EXECUCAO_SESSAO_TOMAR,
)
from iam.mixins import CapabilityRequiredMixin

from execucao.services.execution_session import (
    NoActiveSessionToTakeError,
    end_session_save,
    take_session,
    usuario_tem_sessao_ativa_no_chamado,
)
from execucao.services.open_session import SessionBlockedError, open_session

from .models import (
    Chamado,
    EvidenciaChamado,
    ExecutionSession,
    StatusConfiguracao,
)

@login_required
@require_POST
def chamado_abrir(request, chamado_id: int):
    if not user_has_capability(request.user, CAP_EXECUCAO_CHAMADO_EDITAR):
        raise PermissionDenied

    chamado = get_object_or_404(Chamado, pk=chamado_id)

    try:
        garantir_editavel(chamado)  # ADR-078: guard único
    except ChamadoEncerrado as exc:
        messages.error(request, " ".join(exc.messages))
        return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

    try:
        open_session(chamado=chamado, user=request.user)
    except SessionBlockedError:
        from execucao.services.execution_session import get_active_session

        active = get_active_session(chamado=chamado)
        if active is not None:
            messages.error(
                request,
                (
                    f"Chamado em execução por {active.usuario} "
                    f"desde {active.started_at:%d/%m/%Y %H:%M}."
                ),
            )
        else:
            messages.error(request, "Chamado em execução por outro usuário.")

        return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

    # Direciona para a tela “editável” correta
    if chamado.status == Chamado.Status.ABERTO:
        return redirect("execucao:chamado_setup", chamado_id=chamado.id)

    return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)


@login_required
@require_POST
def chamado_take_session(request, chamado_id: int):
    chamado = get_object_or_404(Chamado, pk=chamado_id)

    # Permissão é enforced no serviço (IAM como autoridade).
    # Se preferir “perm primeiro” como no abrir, dá pra checar aqui também,
    # mas manter no serviço evita duplicação.
    try:
        take_session(chamado=chamado, actor=request.user)
    except NoActiveSessionToTakeError:
        return HttpResponseBadRequest("Não há sessão ativa para tomar.")

    messages.success(
        request,
        "Sessão tomada com sucesso. Você está editando este chamado.",
    )

    # Direciona para a tela “editável” correta (mesmo fluxo do abrir)
    if chamado.status == Chamado.Status.ABERTO:
        return redirect("execucao:chamado_setup", chamado_id=chamado.id)

    return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)


# ================
# sessao:fila_operacional
# ================
class ChamadoFilaView(CapabilityRequiredMixin, TemplateView):
    template_name = "execucao/fila_operacional.html"
    required_capability = "execucao.chamado.visualizar"

    PRIO_MAP = {
        "CRITICO": Chamado.Prioridade.CRITICA,
        "ALTO": Chamado.Prioridade.ALTA,
        "MEDIO": Chamado.Prioridade.MEDIA,
        "BAIXO": Chamado.Prioridade.BAIXA,
    }

    def _url_with_query(self, **params: object) -> str:
        q = QueryDict(mutable=True)
        q.update(self.request.GET)
        for k, v in params.items():
            if v is None:
                q.pop(k, None)
            else:
                q[k] = str(v)
        encoded = q.urlencode()
        return f"{self.request.path}?{encoded}" if encoded else self.request.path

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)

        base_qs = (
            Chamado.objects.filter(status__in=[
                Chamado.Status.ABERTO,
                Chamado.Status.EM_EXECUCAO,
                Chamado.Status.AGUARDANDO_NF,
                Chamado.Status.AGUARDANDO_COLETA,
            ])
            .select_related("loja", "projeto", "subprojeto", "kit")
            .prefetch_related("itens")
        )

        counts = base_qs.aggregate(
            total=Count("id"),
            critico=Count("id", filter=Q(prioridade=Chamado.Prioridade.CRITICA)),
            alto=Count("id", filter=Q(prioridade=Chamado.Prioridade.ALTA)),
            medio=Count("id", filter=Q(prioridade=Chamado.Prioridade.MEDIA)),
            baixo=Count("id", filter=Q(prioridade=Chamado.Prioridade.BAIXA)),
        )

        prio_key = (self.request.GET.get("prio") or "").strip().upper()
        prio_value = self.PRIO_MAP.get(prio_key)

        raw_projeto = (self.request.GET.get("projeto") or "").strip()
        projeto_id: int | None = None
        if raw_projeto:
            try:
                projeto_id = int(raw_projeto)
            except ValueError:
                projeto_id = None

        qs = base_qs
        if prio_value is not None:
            qs = qs.filter(prioridade=prio_value)
        if projeto_id is not None:
            qs = qs.filter(projeto_id=projeto_id)

        ctx["counts"] = counts
        ctx["prio_selected"] = prio_key if prio_value is not None else None
        ctx["projeto_selected"] = projeto_id
        ctx["projeto_selected_label"] = None
        if projeto_id is not None:
            ctx["projeto_selected_label"] = (
                base_qs.filter(projeto_id=projeto_id)
                .values_list("projeto__nome", flat=True).first()
            )

        ctx["url_clear_prio"] = self._url_with_query(prio=None)
        ctx["url_clear_projeto"] = self._url_with_query(projeto=None)
        ctx["projects_reset_url"] = self._url_with_query(projeto=None)

        proj_rows = base_qs.values("projeto_id").annotate(count=Count("id")).order_by("-count")
        proj_ids = [r["projeto_id"] for r in proj_rows if r["projeto_id"] is not None]
        proj_map = Projeto.objects.in_bulk(proj_ids)

        projects: list[dict[str, object]] = []
        for r in proj_rows:
            pid = r["projeto_id"]
            if pid is None:
                continue
            proj = proj_map.get(pid)
            if not proj:
                continue
            projects.append({
                "id": pid,
                "projeto": proj,
                "nome": proj.nome,
                "count": r["count"],
                "url": self._url_with_query(projeto=pid),
                "active": projeto_id == pid,
            })
        ctx["projects"] = projects

        chamados = qs.annotate(
            status_rank=Case(
                When(status=Chamado.Status.EM_EXECUCAO, then=Value(0)),
                When(status=Chamado.Status.ABERTO, then=Value(1)),
                When(status=Chamado.Status.AGUARDANDO_NF, then=Value(2)),
                When(status=Chamado.Status.AGUARDANDO_COLETA, then=Value(3)),
                default=Value(9),
                output_field=IntegerField(),
            ),
            prio_rank=Case(
                When(prioridade=Chamado.Prioridade.CRITICA, then=Value(0)),
                When(prioridade=Chamado.Prioridade.ALTA, then=Value(1)),
                When(prioridade=Chamado.Prioridade.MEDIA, then=Value(2)),
                When(prioridade=Chamado.Prioridade.BAIXA, then=Value(3)),
                When(prioridade=Chamado.Prioridade.PADRAO, then=Value(4)),
                default=Value(4),
                output_field=IntegerField(),
            ),
        ).order_by("status_rank", "prio_rank", "criado_em")

        rows: list[dict[str, object]] = []
        for ch in chamados:
            itens = list(ch.itens.all())
            rastreaveis = [i for i in itens if i.tem_ativo]
            contaveis = [i for i in itens if not i.tem_ativo]
            cfg = [i for i in itens if i.deve_configurar]
            bipados = sum(1 for i in rastreaveis if (i.ativo or "").strip() and (i.numero_serie or "").strip())
            checados = sum(1 for i in contaveis if i.confirmado)
            cfg_done = sum(1 for i in cfg if i.status_configuracao == StatusConfiguracao.CONFIGURADO and i.ip)
            rows.append({
                "chamado": ch,
                "pode_liberar_nf": ch.pode_liberar_nf(),
                "bipados": bipados,
                "bip_total": len(rastreaveis),
                "checados": checados,
                "check_total": len(contaveis),
                "cfg_done": cfg_done,
                "cfg_total": len(cfg),
            })

        ctx["chamados"] = rows
        ctx["rows"] = rows

        chamado_ids = [r["chamado"].id for r in rows]
        active_sessions_by_chamado: dict[int, ExecutionSession] = {}
        if chamado_ids:
            now = timezone.now()
            qs_sessions = (
                ExecutionSession.objects.filter(
                    chamado_id__in=chamado_ids,
                    ended_at__isnull=True,
                    expires_at__gt=now,
                )
                .select_related("usuario")
                .order_by("chamado_id", "-started_at")
            )
            for s in qs_sessions:
                if s.chamado_id not in active_sessions_by_chamado:
                    active_sessions_by_chamado[s.chamado_id] = s

        ctx["execucao_active_sessions_by_chamado"] = active_sessions_by_chamado
        ctx["can_take_session"] = user_has_capability(self.request.user, CAP_EXECUCAO_SESSAO_TOMAR)
        return ctx



        
# ================
# sessao:chamado_execucao (detalhe)
# ================
@method_decorator(ensure_csrf_cookie, name="dispatch")
class ChamadoExecucaoView(CapabilityRequiredMixin, TemplateView):
    template_name = "execucao/chamado_execucao.html"
    required_capability = "execucao.chamado.visualizar"

    def get(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        chamado_id = kwargs["chamado_id"]
        chamado = get_object_or_404(Chamado, pk=chamado_id)
        if chamado.status == Chamado.Status.EM_ABERTURA:
            return redirect("execucao:chamado_setup", chamado_id=chamado.id)
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        chamado_id = kwargs["chamado_id"]
        chamado = get_object_or_404(
            Chamado.objects.select_related("loja", "projeto", "subprojeto", "kit"),
            pk=chamado_id,
        )

        sessao_ativa = usuario_tem_sessao_ativa_no_chamado(user=self.request.user, chamado=chamado)

        can_edit_dados_fiscais = user_has_capability(self.request.user, CAP_EXECUCAO_CHAMADO_EDITAR) and sessao_ativa

        is_envio = chamado.tipo == Chamado.Tipo.ENVIO
        is_retorno = chamado.tipo == Chamado.Tipo.RETORNO
        gate_contabil_ok = bool((chamado.contabilidade_numero or "").strip())
        gate_nf_ok = bool((chamado.nf_saida_numero or "").strip())
        gate_coleta_ok = chamado.coleta_confirmada_em is not None

        can_confirmar_coleta = user_has_capability(self.request.user, CAP_EXECUCAO_CHAMADO_EDITAR) and sessao_ativa
        can_finalizar = user_has_capability(self.request.user, CAP_EXECUCAO_CHAMADO_FINALIZAR) and sessao_ativa
        can_execute_actions = bool(can_confirmar_coleta or can_finalizar)

        # D1/Fase 2.4: a regra vem do domínio (AGUARDANDO_COLETA, ainda não confirmada)
        pode_confirmar_coleta = bool(can_confirmar_coleta and not gate_confirmar_coleta(chamado))
        # Ativo com permissão + sessão + chamado em aberto; pendências são checadas no clique
        # (validar_finalizacao). Antes era sempre False e o JS reabilitava o botão.
        pode_finalizar = bool(
            can_finalizar
            and chamado.status not in {Chamado.Status.FINALIZADO, Chamado.Status.CANCELADO}
        )

        has_session = bool(sessao_ativa)
        can_edit = bool(sessao_ativa and chamado.status != Chamado.Status.FINALIZADO)
        can_finalize = bool(pode_finalizar)

        can_cancelar = (
            user_has_capability(self.request.user, "execucao.chamado.cancelar")
            and chamado.status not in {Chamado.Status.FINALIZADO, Chamado.Status.CANCELADO}
        )

        chamado.gerar_itens_de_instalacao()
        itens_qs = chamado.itens.select_related("equipamento").all().order_by("id")

        config_total = itens_qs.filter(deve_configurar=True).count()
        config_done = (
            itens_qs.filter(deve_configurar=True, status_configuracao=StatusConfiguracao.CONFIGURADO)
            .exclude(ip__isnull=True).count()  # ip vazio é gravado como NULL; exclude(ip="") virava "ip = NULL" e zerava a conta
        )
        config_pct = int((config_done * 100) / config_total) if config_total else 0
        itens = list(itens_qs)
        anotar_coleta_mac(itens)  # ADR-076: campo MAC e MAC já registrado do mesmo Ativo

        # Fase 2.5 (RF-06): o gate da próxima etapa diz o que falta; o template só mostra
        destino, pendencias_proxima = proxima_etapa(chamado)

        evidencias = EvidenciaChamado.objects.filter(chamado=chamado).order_by("-criado_em", "-id")
        evidencia_tipos = list(EvidenciaChamado.Tipo.choices)

        ctx.update({
            "chamado": chamado,
            "itens": itens,
            "evidencias": evidencias,
            "evidencia_tipos": evidencia_tipos,
            "config_total": config_total,
            "config_done": config_done,
            "config_pct": config_pct,
            "pode_liberar_nf": chamado.pode_liberar_nf(),
            "is_envio": is_envio,
            "is_retorno": is_retorno,
            "gate_contabil_ok": gate_contabil_ok,
            "gate_nf_ok": gate_nf_ok,
            "gate_coleta_ok": gate_coleta_ok,
            "is_setup": False,
            "can_edit_dados_fiscais": can_edit_dados_fiscais,
            "dados_fiscais_form": ChamadoDadosFiscaisForm(instance=chamado),
            "can_execute_actions": can_execute_actions,
            "pode_confirmar_coleta": pode_confirmar_coleta,
            "pode_finalizar": pode_finalizar,
            "has_session": has_session,
            "can_edit": can_edit,
            "can_finalize": can_finalize,
            "can_cancelar": can_cancelar,
            "proxima_etapa": destino,
            "proxima_etapa_label": Chamado.Status(destino).label if destino else "",
            "pendencias_proxima_etapa": pendencias_proxima,
        })
        return ctx

        # ================
# sessao:chamado_salvar_execucao
# ================
class ChamadoSalvarExecucaoView(CapabilityRequiredMixin, View):
    required_capability = "execucao.chamado_editar"

    @transaction.atomic
    def post(self, request, chamado_id: int, *args, **kwargs):
        chamado = get_object_or_404(Chamado, pk=chamado_id)

        if not usuario_tem_sessao_ativa_no_chamado(user=request.user, chamado=chamado):
            raise PermissionDenied

        try:
            garantir_editavel(chamado)  # ADR-078: guard único
        except ChamadoEncerrado as exc:
            msg = " ".join(exc.messages)
            if request.headers.get("x-requested-with") == "XMLHttpRequest":
                return JsonResponse({"ok": False, "erros": [msg]}, status=400)
            messages.error(request, msg)
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        # ADR-076: Ativo/Série/MAC passam pelo serviço de chamados; se algum falhar
        # (MAC inválido ou de outro ativo), nada é gravado e a sessão continua.
        itens = list(chamado.itens.all())
        erros: list[str] = []
        alteracoes: list[tuple] = []
        for item in itens:
            changed_fields: list[str] = []
            campos = {
                campo: request.POST.get(f"{campo}_{item.id}")
                for campo in ("ativo", "serie", "mac")
                if f"{campo}_{item.id}" in request.POST
            }
            erros += preparar_dados_ativo(item, **campos)
            if "ativo" in campos:
                changed_fields.append("ativo")
            if "serie" in campos:
                changed_fields.append("numero_serie")
            if "mac" in campos and item_coleta_mac(item):
                changed_fields.append("mac")
            if f"confirmado_{item.id}" in request.POST:
                item.confirmado = True
                changed_fields.append("confirmado")
            alteracoes.append((item, changed_fields))

        if erros:
            if request.headers.get("x-requested-with") == "XMLHttpRequest":
                return JsonResponse({"ok": False, "erros": erros}, status=400)
            for msg in erros:
                messages.error(request, msg)
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        for item, changed_fields in alteracoes:
            if changed_fields:
                item.save(update_fields=changed_fields)

        nf_anterior = chamado.nf_saida_numero
        form = ChamadoDadosFiscaisForm(request.POST, instance=chamado)
        if not form.is_valid():
            messages.error(request, "Dados fiscais inválidos. Verifique os campos.")
            return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)

        chamado = form.save(commit=False)
        # ADR-078: cada avanço passa pelo gate da transição (um por vez, com evento)
        avancar_no_salvar(chamado, request.user)

        # B1: a NF só é gravada depois do Gate 2; antes disso o valor enviado é descartado
        if not aceita_nf_saida(chamado.status) and (chamado.nf_saida_numero or "") != (nf_anterior or ""):
            chamado.nf_saida_numero = nf_anterior
            messages.warning(
                request,
                "NF de saída não registrada: informe o chamado contábil com todos os itens OK primeiro.",
            )

        chamado.save(update_fields=["contabilidade_numero", "nf_saida_numero"])

        end_session_save(chamado=chamado, actor=request.user)

        hora = timezone.localtime().strftime("%H:%M")
        msg = f"Salvo por {request.user} às {hora}"
        messages.success(request, msg)

        if request.headers.get("x-requested-with") == "XMLHttpRequest":
            return JsonResponse({"ok": True, "saved_at": hora, "message": msg})

        return redirect("execucao:chamado_detalhe", chamado_id=chamado.id)