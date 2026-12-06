# web/historico/management/commands/corrigir_timeline_ativos.py
"""
Corrige tipo_evento e ocorrido_em da HistoricoAtivoTimeline já gravada (H-08, ADR-078).

Antes da correção, RETORNO cancelado e item "não retornado" geravam RETORNADO.
O tipo é recalculado a partir do Chamado e do item de origem — nada é inventado.
A data passa a ser a finalização real quando preencher_finalizacao_legada já rodou.

Padrão: só mostra o que mudaria. Use --aplicar para gravar.
"""

from __future__ import annotations

from chamados.models import Chamado, InstalacaoItem
from django.core.management.base import BaseCommand
from django.db import transaction

from historico.models import HistoricoAtivoTimeline
from historico.services.projecao import ocorrido_em_do_chamado, tipo_evento_do_item


class Command(BaseCommand):
    help = "Recalcula tipo_evento da timeline de ativos a partir dos Chamados (H-08)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--aplicar", action="store_true", help="Grava as correções."
        )

    def handle(self, *args, aplicar: bool = False, **options):
        eventos = HistoricoAtivoTimeline.objects.all().order_by("pk")
        chamados = Chamado.objects.in_bulk({e.chamado_id for e in eventos})
        itens: dict[tuple[int, str], InstalacaoItem] = {}
        for item in InstalacaoItem.objects.filter(chamado_id__in=chamados.keys()):
            if item.ativo:
                itens[(item.chamado_id, item.ativo)] = item

        correcoes = []
        for evento in eventos:
            chamado = chamados.get(evento.chamado_id)
            item = itens.get((evento.chamado_id, evento.ativo))
            if chamado is None or item is None:
                continue
            correto = {
                "tipo_evento": tipo_evento_do_item(chamado, item),
                "ocorrido_em": ocorrido_em_do_chamado(chamado),
            }
            mudancas = {k: v for k, v in correto.items() if getattr(evento, k) != v}
            if mudancas:
                correcoes.append((evento, mudancas))

        for evento, mudancas in correcoes:
            descricao = ", ".join(
                f"{k}: {getattr(evento, k)} → {v}" for k, v in mudancas.items()
            )
            self.stdout.write(f"{evento.protocolo} {evento.ativo}: {descricao}")

        if not aplicar:
            self.stdout.write(
                f"{len(correcoes)} evento(s) a corrigir. Use --aplicar para gravar."
            )
            return

        with transaction.atomic():
            for evento, mudancas in correcoes:
                HistoricoAtivoTimeline.objects.filter(pk=evento.pk).update(**mudancas)
        self.stdout.write(
            self.style.SUCCESS(f"{len(correcoes)} evento(s) corrigido(s).")
        )
