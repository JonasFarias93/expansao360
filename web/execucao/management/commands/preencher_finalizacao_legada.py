# web/execucao/management/commands/preencher_finalizacao_legada.py
"""
ADR-078 — preenche finalizado_em / finalizado_por de Chamados finalizados pela tela
antes da correção (a view não gravava a data nem o responsável).

Fonte: a sessão de execução encerrada pela finalização (ended_reason FINALIZE).
Chamado sem essa sessão fica como está e é listado — nada é inventado.

Fica em execucao/ porque lê ExecutionSession (execucao consome chamados, não o contrário).
Padrão: só mostra o que mudaria. Use --aplicar para gravar.
"""

from __future__ import annotations

from chamados.models import Chamado
from django.core.management.base import BaseCommand
from django.db import transaction

from execucao.models import ExecutionSession

MOTIVOS_FINALIZACAO = ("FINALIZE", ExecutionSession.EndReason.FINALIZADO)


class Command(BaseCommand):
    help = "Preenche finalizado_em/finalizado_por de Chamados finalizados sem data (ADR-078)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--aplicar", action="store_true", help="Grava as correções."
        )

    def handle(self, *args, aplicar: bool = False, **options):
        pendentes = Chamado.objects.filter(
            status=Chamado.Status.FINALIZADO, finalizado_em__isnull=True
        ).order_by("pk")

        corrigiveis, sem_registro = [], []
        for chamado in pendentes:
            sessao = (
                ExecutionSession.objects.filter(
                    chamado=chamado,
                    ended_reason__in=MOTIVOS_FINALIZACAO,
                    ended_at__isnull=False,
                )
                .select_related("usuario")
                .order_by("-ended_at")
                .first()
            )
            if sessao is None:
                sem_registro.append(chamado)
            else:
                corrigiveis.append((chamado, sessao))

        for chamado, sessao in corrigiveis:
            self.stdout.write(
                f"{chamado.protocolo}: finalizado_em={sessao.ended_at:%Y-%m-%d %H:%M} "
                f"por {sessao.usuario}"
            )
        for chamado in sem_registro:
            self.stdout.write(
                f"{chamado.protocolo}: sem sessão de finalização — mantido"
            )

        if not aplicar:
            self.stdout.write(
                f"{len(corrigiveis)} a preencher, {len(sem_registro)} sem registro. "
                "Use --aplicar para gravar."
            )
            return

        with transaction.atomic():
            for chamado, sessao in corrigiveis:
                chamado.finalizado_em = sessao.ended_at
                chamado.finalizado_por = sessao.usuario
                # save() dispara a projeção do histórico, que passa a ver a data e o responsável
                chamado.save(update_fields=["finalizado_em", "finalizado_por"])
        self.stdout.write(
            self.style.SUCCESS(
                f"{len(corrigiveis)} chamado(s) preenchido(s), {len(sem_registro)} sem registro."
            )
        )
