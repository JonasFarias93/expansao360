# web/cadastro/views.py

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import IntegerField, Q
from django.db.models.functions import Cast
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.decorators.http import require_GET
from django.views.generic import CreateView, ListView, TemplateView, UpdateView
from iam.decorators import user_has_capability
from iam.mixins import CapabilityRequiredMixin

from .forms import (
    CategoriaForm,
    EquipamentoForm,
    ItemKitFormSet,
    KitForm,
    LojaForm,
    ProjetoForm,
    SubprojetoFormSet,
    TipoEquipamentoFormSet,
)
from .models import (
    Categoria,
    Equipamento,
    Kit,
    Loja,
    Projeto,
    Subprojeto,
    TipoEquipamento,
)


class CadastroHomeView(TemplateView):
    template_name = "cadastro/home.html"


# ============================
# AJAX: TIPOS POR EQUIPAMENTO
# ============================


@login_required
@require_GET
def tipos_por_equipamento(request):
    # Login obrigatório, sem capability de cadastro: o técnico usa no chamado avulso.
    equipamento_id = (request.GET.get("equipamento_id") or "").strip()

    # compat antigo: ?equipamento=123
    if not equipamento_id:
        equipamento_id = (request.GET.get("equipamento") or "").strip()

    # compat formset: ?itens-0-equipamento=123
    if not equipamento_id:
        for k, v in request.GET.items():
            if k.endswith("-equipamento"):
                equipamento_id = (v or "").strip()
                break

    if not equipamento_id.isdigit():
        return JsonResponse([], safe=False)

    equipamento = get_object_or_404(
        Equipamento.objects.select_related("categoria"),
        pk=int(equipamento_id),
    )

    tipos = (
        TipoEquipamento.objects.filter(categoria=equipamento.categoria, disponivel=True)
        .order_by("nome")
        .values("id", "nome")
    )

    return JsonResponse(list(tipos), safe=False)


# -----------------------
# LOJAS
# -----------------------
class LojaListView(CapabilityRequiredMixin, ListView):
    model = Loja
    template_name = "cadastro/lojas_list.html"
    context_object_name = "lojas"
    required_capability = "cadastro.visualizar"

    def get_paginate_by(self, queryset):
        per_page = self.request.GET.get("per_page", "25")
        if per_page == "all":
            return 5000
        try:
            n = int(per_page)
        except ValueError:
            return 25
        return max(10, min(n, 200))  # mínimo 10, máximo 200

    def get_queryset(self):
        qs = super().get_queryset()

        # mantém seu comportamento atual de ordenação (já existe no seu código)
        qs = qs.annotate(codigo_int=Cast("codigo", IntegerField())).order_by(
            "codigo_int",
            "nome",
        )

        q = (self.request.GET.get("q") or "").strip()
        if not q:
            return qs

        # Regras:
        # - se numérico: tentar bater em Java (codigo) OU histórico (hist)
        # - se texto: procurar por nome (icontains) e opcional cidade/uf
        if q.isdigit():
            return qs.filter(Q(codigo__iexact=q) | Q(hist__iexact=q))

        # texto
        return qs.filter(
            Q(nome__icontains=q) | Q(cidade__icontains=q) | Q(uf__icontains=q)
        )


class LojaCreateView(CapabilityRequiredMixin, CreateView):
    model = Loja
    form_class = LojaForm
    template_name = "cadastro/lojas_form.html"
    success_url = reverse_lazy("registry:loja_list")
    required_capability = "cadastro.editar"

    def form_valid(self, form):
        messages.success(self.request, "Loja cadastrada com sucesso.")
        return super().form_valid(form)


class LojaUpdateView(CapabilityRequiredMixin, UpdateView):
    model = Loja
    form_class = LojaForm
    template_name = "cadastro/lojas_form.html"
    success_url = reverse_lazy("registry:loja_list")
    required_capability = "cadastro.editar"

    def form_valid(self, form):
        messages.success(self.request, "Loja atualizada com sucesso.")
        return super().form_valid(form)


# -----------------------
# PROJETOS
# -----------------------
class ProjetoListView(CapabilityRequiredMixin, ListView):
    model = Projeto
    template_name = "cadastro/projetos_list.html"
    context_object_name = "projetos"
    ordering = ["codigo"]
    required_capability = "cadastro.visualizar"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        # UI apenas oculta a ação; o backend continua exigindo cadastro.editar (403).
        ctx["can_editar_cadastro"] = user_has_capability(self.request.user, "cadastro.editar")
        return ctx


class ProjetoComSubprojetosMixin:
    """
    ADR-073: tela unificada — dados do projeto + subprojetos inline, salvos juntos.
    Usada na criação e na edição.
    """

    model = Projeto
    form_class = ProjetoForm
    template_name = "cadastro/projetos_form.html"
    success_url = reverse_lazy("registry:projeto_list")
    required_capability = "cadastro.editar"
    mensagem_sucesso = ""

    def _render(self, form, formset):
        return render(
            self.request,
            self.template_name,
            {"form": form, "formset": formset, "projeto": self.object},
        )

    def get(self, request, *args, **kwargs):
        self.object = self._objeto()
        form = self.form_class(instance=self.object)
        formset = SubprojetoFormSet(instance=self.object or Projeto())
        return self._render(form, formset)

    def post(self, request, *args, **kwargs):
        self.object = self._objeto()
        form = self.form_class(request.POST, instance=self.object)
        formset = SubprojetoFormSet(request.POST, instance=self.object or Projeto())

        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                projeto = form.save()
                formset.instance = projeto
                formset.save()
            messages.success(request, self.mensagem_sucesso)
            return redirect(self.success_url)

        return self._render(form, formset)


class ProjetoCreateView(CapabilityRequiredMixin, ProjetoComSubprojetosMixin, View):
    mensagem_sucesso = "Projeto cadastrado com sucesso."

    def _objeto(self):
        return None


class ProjetoUpdateView(CapabilityRequiredMixin, ProjetoComSubprojetosMixin, View):
    mensagem_sucesso = "Projeto e subprojetos atualizados com sucesso."

    def _objeto(self):
        return get_object_or_404(Projeto, pk=self.kwargs["pk"])


# -----------------------
# SUBPROJETOS (ADR-073: editados dentro do projeto; rotas antigas redirecionam)
# -----------------------
class SubprojetoListView(CapabilityRequiredMixin, View):
    required_capability = "cadastro.visualizar"

    def get(self, request, *args, **kwargs):
        return redirect("registry:projeto_list")


class SubprojetoCreateView(CapabilityRequiredMixin, View):
    required_capability = "cadastro.editar"

    def get(self, request, *args, **kwargs):
        return redirect("registry:projeto_list")


class SubprojetoUpdateView(CapabilityRequiredMixin, View):
    required_capability = "cadastro.editar"

    def get(self, request, pk, *args, **kwargs):
        sub = get_object_or_404(Subprojeto, pk=pk)
        return redirect("registry:projeto_update", pk=sub.projeto_id)


# -----------------------
# EQUIPAMENTOS
# -----------------------
class EquipamentoListView(CapabilityRequiredMixin, ListView):
    model = Equipamento
    template_name = "cadastro/equipamentos_list.html"
    context_object_name = "equipamentos"
    ordering = ["codigo"]
    required_capability = "cadastro.visualizar"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        # UI apenas oculta a ação; o backend continua exigindo cadastro.editar (403).
        ctx["can_editar_cadastro"] = user_has_capability(self.request.user, "cadastro.editar")
        return ctx


class EquipamentoCreateView(CapabilityRequiredMixin, CreateView):
    model = Equipamento
    form_class = EquipamentoForm
    template_name = "cadastro/equipamentos_create.html"
    success_url = reverse_lazy("registry:equipamento_list")
    required_capability = "cadastro.editar"

    def get_initial(self):
        initial = super().get_initial()
        categoria_id = self.request.GET.get("categoria")
        if categoria_id:
            initial["categoria"] = categoria_id
        return initial

    def form_valid(self, form):
        messages.success(self.request, "Equipamento cadastrado com sucesso.")
        return super().form_valid(form)


class EquipamentoUpdateView(CapabilityRequiredMixin, UpdateView):
    model = Equipamento
    form_class = EquipamentoForm
    template_name = "cadastro/equipamentos_form.html"
    success_url = reverse_lazy("registry:equipamento_list")
    required_capability = "cadastro.editar"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        # Informativo para a UI; a regra é garantida no domínio (ADR-065).
        ctx["categoria_protegida"] = self.object.possui_vinculos()
        return ctx

    def form_valid(self, form):
        messages.success(self.request, "Equipamento atualizado com sucesso.")
        return super().form_valid(form)


# -----------------------
# CATEGORIAS (quick-create no modal)
# -----------------------
class CategoriaCreateQuickView(CapabilityRequiredMixin, View):
    required_capability = "cadastro.editar"

    def post(self, request, *args, **kwargs):
        nome = (request.POST.get("nome") or "").strip()
        next_url = request.POST.get("next") or reverse("registry:equipamento_create")

        if not nome:
            messages.error(request, "Informe o nome da categoria.")
            return redirect(next_url)

        categoria, created = Categoria.objects.get_or_create(nome=nome)

        if created:
            messages.success(request, "Categoria cadastrada com sucesso.")
        else:
            messages.info(request, "Categoria já existia. Selecionamos ela para você.")

        sep = "&" if "?" in next_url else "?"
        return redirect(f"{next_url}{sep}categoria={categoria.id}")


# -----------------------
# CATEGORIAS (CRUD + tipos inline)
# -----------------------
class CategoriaListView(CapabilityRequiredMixin, ListView):
    model = Categoria
    template_name = "cadastro/categorias_list.html"
    context_object_name = "categorias"
    ordering = ["nome"]
    required_capability = "cadastro.visualizar"


class CategoriaCreateView(CapabilityRequiredMixin, CreateView):
    model = Categoria
    form_class = CategoriaForm
    template_name = "cadastro/categorias_form.html"
    required_capability = "cadastro.editar"

    def get_success_url(self):
        return reverse_lazy("registry:categoria_update", kwargs={"pk": self.object.pk})

    def form_valid(self, form):
        messages.success(self.request, "Categoria criada. Agora cadastre os tipos.")
        return super().form_valid(form)


class CategoriaUpdateView(CapabilityRequiredMixin, UpdateView):
    model = Categoria
    form_class = CategoriaForm
    template_name = "cadastro/categorias_update.html"
    success_url = reverse_lazy("registry:categoria_list")
    required_capability = "cadastro.editar"

    def get(self, request, *args, **kwargs):
        self.object = self.get_object()
        form = self.get_form()
        formset = TipoEquipamentoFormSet(instance=self.object)
        return render(
            request,
            self.template_name,
            {"form": form, "formset": formset, "categoria": self.object},
        )

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        form = self.get_form()
        formset = TipoEquipamentoFormSet(request.POST, instance=self.object)

        if form.is_valid() and formset.is_valid():
            form.save()
            formset.save()
            messages.success(request, "Categoria e tipos atualizados com sucesso.")
            return redirect(self.success_url)

        return render(
            request,
            self.template_name,
            {"form": form, "formset": formset, "categoria": self.object},
        )


# -----------------------
# KITS (com itens inline)
# -----------------------


class KitListView(CapabilityRequiredMixin, ListView):
    model = Kit
    template_name = "cadastro/kits_list.html"
    context_object_name = "kits"
    ordering = ["nome"]
    required_capability = "cadastro.visualizar"


class KitCreateView(CapabilityRequiredMixin, CreateView):
    model = Kit
    form_class = KitForm
    template_name = "cadastro/kits_create.html"
    required_capability = "cadastro.editar"

    def get_success_url(self):
        return reverse_lazy("registry:kit_update", kwargs={"pk": self.object.pk})

    def form_valid(self, form):
        messages.success(self.request, "Kit criado. Agora adicione os itens do kit.")
        return super().form_valid(form)


class KitUpdateView(CapabilityRequiredMixin, UpdateView):
    model = Kit
    form_class = KitForm
    template_name = "cadastro/kits_update.html"
    success_url = reverse_lazy("registry:kit_list")
    required_capability = "cadastro.editar"

    def get(self, request, *args, **kwargs):
        self.object = self.get_object()
        form = self.get_form()
        formset = ItemKitFormSet(instance=self.object)
        return render(
            request,
            self.template_name,
            {"form": form, "formset": formset, "kit": self.object},
        )

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        form = self.get_form()
        formset = ItemKitFormSet(request.POST, instance=self.object)

        if form.is_valid() and formset.is_valid():
            form.save()
            formset.save()
            messages.success(request, "Kit e itens atualizados com sucesso.")
            return redirect(self.success_url)

        return render(
            request,
            self.template_name,
            {"form": form, "formset": formset, "kit": self.object},
        )


class KitItensApiView(CapabilityRequiredMixin, View):
    """
    Endpoint read-only para lazy-load dos itens do kit.
    Permissões: mesmas regras da visualização da listagem (KitListView).
    """

    required_capability = "cadastro.visualizar"

    def get(self, request, pk: int, *args, **kwargs):
        kit = get_object_or_404(Kit, pk=pk)

        itens_qs = kit.itens.select_related("equipamento", "tipo").order_by(
            "equipamento__nome",
            "tipo__nome",
        )

        itens = [
            {
                "nome": i.nome_exibicao,  # "Equipamento Tipo"
                "quantidade": i.quantidade,
                "tipo": i.tipo.nome,
                "requer_configuracao": i.requer_configuracao,
            }
            for i in itens_qs
        ]

        payload = {
            "kit": {"id": kit.id, "nome": kit.nome},  # nome opcional (ok manter)
            "itens": itens,
        }
        return JsonResponse(payload)
