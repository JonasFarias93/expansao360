# Create your models here.
from __future__ import annotations
from django.conf import settings
from django.db import models
from django.contrib.auth.models import Group


class Capability(models.Model):
    """
    Capability representa uma permissão atômica (string) para uma ação.
    Ex.: "execucao.chamado.finalizar"
    """

    code = models.CharField(max_length=120, unique=True)
    description = models.CharField(max_length=255, blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["code"]
        verbose_name = "Capability"
        verbose_name_plural = "Capabilities"

    def __str__(self) -> str:  # pragma: no cover
        return self.code


class UserCapability(models.Model):
    """
    Associação explícita entre usuário e capability.
    Mantém rastreabilidade (quem tem o quê) e permite evoluir para grupos/escopos depois.
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    capability = models.ForeignKey(Capability, on_delete=models.CASCADE)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("user", "capability")]
        indexes = [
            models.Index(fields=["user", "capability"]),
            models.Index(fields=["capability"]),
        ]
        verbose_name = "User Capability"
        verbose_name_plural = "User Capabilities"

    def __str__(self) -> str:  # pragma: no cover
        return f"{self.user} -> {self.capability.code}"


class GroupCapability(models.Model):
    """
    Capabilities associadas a um Group Django.
    Ao adicionar usuário ao grupo, suas capabilities são concedidas automaticamente.
    """
    group = models.ForeignKey(
        Group,
        on_delete=models.CASCADE,
        related_name="capabilities",
    )
    capability = models.ForeignKey(
        Capability,
        on_delete=models.CASCADE,
        related_name="grupos",
    )

    class Meta:
        unique_together = [("group", "capability")]
        verbose_name = "Capability do Grupo"
        verbose_name_plural = "Capabilities dos Grupos"

    def __str__(self) -> str:
        return f"{self.group.name} → {self.capability.code}"

class AuditoriaAcao(models.Model):
    """
    ADR-079 — trilha de auditoria de ações. Somente inserção.

    Uma linha por ação de escrita (POST/PUT/PATCH/DELETE) de usuário autenticado
    e por acesso negado (HTTP 403), em qualquer método.
    Gravada pelo AuditoriaMiddleware, no ponto em que o IAM decide.
    """

    class Resultado(models.TextChoices):
        PERMITIDO = "PERMITIDO", "Permitido"
        NEGADO = "NEGADO", "Negado"
        ERRO = "ERRO", "Erro"

    ocorrido_em = models.DateTimeField(auto_now_add=True, db_index=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="auditoria_acoes",
    )
    usuario_nome = models.CharField(max_length=150, blank=True, default="")
    capability = models.CharField(max_length=120, blank=True, default="")
    acao = models.CharField(max_length=150, db_index=True)
    metodo = models.CharField(max_length=10)
    caminho = models.CharField(max_length=255)
    entidade = models.CharField(max_length=80, blank=True, default="")
    registro_id = models.CharField(max_length=64, blank=True, default="")
    resultado = models.CharField(max_length=10, choices=Resultado.choices, db_index=True)
    status_http = models.PositiveSmallIntegerField(null=True, blank=True)
    detalhe = models.JSONField(default=dict, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-ocorrido_em", "-id"]
        indexes = [
            models.Index(fields=["usuario", "ocorrido_em"]),
            models.Index(fields=["entidade", "registro_id"]),
        ]
        verbose_name = "Auditoria de ação"
        verbose_name_plural = "Auditoria de ações"

    def __str__(self) -> str:  # pragma: no cover
        return f"{self.ocorrido_em:%Y-%m-%d %H:%M} {self.usuario_nome} {self.acao} {self.resultado}"

    def save(self, *args, **kwargs):  # type: ignore[override]
        from django.core.exceptions import ValidationError

        if self.pk is not None:
            raise ValidationError("Registro de auditoria é imutável.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):  # type: ignore[override]
        from django.core.exceptions import ValidationError

        raise ValidationError("Registro de auditoria não pode ser removido.")
