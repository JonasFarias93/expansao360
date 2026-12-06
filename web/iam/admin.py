# Register your models here.
from __future__ import annotations

from django.contrib import admin

from .models import AuditoriaAcao, Capability, UserCapability


@admin.register(Capability)
class CapabilityAdmin(admin.ModelAdmin):
    list_display = ("code", "description", "created_at")
    search_fields = ("code", "description")
    ordering = ("code",)


@admin.register(UserCapability)
class UserCapabilityAdmin(admin.ModelAdmin):
    list_display = ("user", "capability", "created_at")
    list_filter = ("capability",)
    search_fields = ("user__username", "user__email", "capability__code")
    autocomplete_fields = ("user", "capability")


@admin.register(AuditoriaAcao)
class AuditoriaAcaoAdmin(admin.ModelAdmin):
    """ADR-079: somente leitura."""

    list_display = (
        "ocorrido_em",
        "usuario_nome",
        "acao",
        "resultado",
        "capability",
        "entidade",
        "registro_id",
        "status_http",
    )
    list_filter = ("resultado", "metodo")
    search_fields = (
        "usuario_nome",
        "acao",
        "capability",
        "entidade",
        "registro_id",
        "caminho",
    )
    readonly_fields = tuple(f.name for f in AuditoriaAcao._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
