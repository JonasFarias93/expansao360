"""D5 (1.5): EM_CONFIGURACAO sai do enum do Chamado e registros antigos vão para EM_EXECUCAO."""

from __future__ import annotations

import importlib

from django.apps import apps

from chamados.models import Chamado, ChamadoEventoStatus
from chamados.tests._base import ChamadoBaseTestCase

mig = importlib.import_module("chamados.migrations.0010_remove_status_em_configuracao")


class TestRemoveEmConfiguracao(ChamadoBaseTestCase):
    def test_enum_nao_tem_mais_em_configuracao(self) -> None:
        self.assertNotIn("EM_CONFIGURACAO", Chamado.Status.values)

    def test_migracao_move_registros_e_registra_evento(self) -> None:
        c = Chamado.objects.create(
            loja=self.loja, projeto=self.projeto, subprojeto=self.sub, kit=self.kit
        )
        Chamado.objects.filter(pk=c.pk).update(status="EM_CONFIGURACAO")

        mig.mover_em_configuracao_para_em_execucao(apps, None)

        c.refresh_from_db()
        self.assertEqual(c.status, Chamado.Status.EM_EXECUCAO)
        ev = ChamadoEventoStatus.objects.get(chamado=c)
        self.assertEqual((ev.de_status, ev.para_status), ("EM_CONFIGURACAO", "EM_EXECUCAO"))
