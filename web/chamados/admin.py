# Register your models here.
from django.contrib import admin

from .models import Chamado, ChamadoStatusLog, InstalacaoItem


class InstalacaoItemInline(admin.TabularInline):
    model = InstalacaoItem
    extra = 0
    fields = (
        "equipamento",
        "tipo",
        "quantidade",
        "tem_ativo",
        "requer_configuracao",
        "status_configuracao",
        "confirmado",
        "ativo",
        "numero_serie",
    )
    readonly_fields = ("equipamento", "tipo", "quantidade", "tem_ativo")


class ChamadoStatusLogInline(admin.TabularInline):
    """ADR-078: trilha de status somente leitura."""

    model = ChamadoStatusLog
    extra = 0
    can_delete = False
    fields = ("ocorrido_em", "de_status", "para_status", "usuario", "origem")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Chamado)
class ChamadoAdmin(admin.ModelAdmin):
    inlines = [ChamadoStatusLogInline]
    list_display = (
        "id",
        "protocolo",
        "contabilidade_numero",
        "nf_saida_numero",
        "loja",
        "projeto",
        "subprojeto",
        "kit",
        "status",
        "criado_em",
        "finalizado_em",
    )
    list_filter = ("status", "projeto")
    search_fields = (
        "protocolo",
        "contabilidade_numero",
        "nf_saida_numero",
        "loja__codigo",
        "loja__nome",
        "projeto__codigo",
        "projeto__nome",
    )

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        obj.gerar_itens_de_instalacao()


@admin.register(InstalacaoItem)
class InstalacaoItemAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "chamado",
        "equipamento",
        "tipo",
        "quantidade",
        "tem_ativo",
        "requer_configuracao",
        "status_configuracao",
        "confirmado",
    )
    list_filter = (
        "tem_ativo",
        "confirmado",
        "requer_configuracao",
        "status_configuracao",
    )
    search_fields = (
        "ativo",
        "numero_serie",
        "equipamento__codigo",
        "equipamento__nome",
        "tipo",
    )
