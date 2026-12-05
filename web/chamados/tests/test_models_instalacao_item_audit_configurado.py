from __future__ import annotations

from cadastro.models import Equipamento, ItemKit, TipoEquipamento
from django.contrib.auth import get_user_model
from execucao.models import Chamado
from execucao.tests._base import ChamadoBaseTestCase

from chamados.models import StatusConfiguracao
from chamados.services.configuracao_item import marcar_configurado


class TestInstalacaoItemAuditConfigurado(ChamadoBaseTestCase):
    def test_quando_configura_item_entao_persiste_configurado_em_e_configurado_por_e_flag_configurado(
        self,
    ) -> None:
        User = get_user_model()
        tec = User.objects.create_user(username="tec", password="x")

        # mínimo para gerar itens do chamado via kit.itens
        tipo = TipoEquipamento.objects.create(categoria=self.categoria, nome="Micro")
        eq = Equipamento.objects.create(
            categoria=self.categoria,
            codigo="MICRO",
            nome="Micro",
        )

        ItemKit.objects.create(
            kit=self.kit,
            equipamento=eq,
            tipo=tipo,
            quantidade=1,
            requer_configuracao=False,
        )

        chamado = Chamado.objects.create(
            loja=self.loja,
            projeto=self.projeto,
            subprojeto=self.sub,
            kit=self.kit,
            status=Chamado.Status.ABERTO,
        )

        chamado.gerar_itens_de_instalacao()
        item = chamado.itens.get()

        # ADR-077: marcar passa pelo serviço (status CONFIGURADO + autoria juntos)
        marcar_configurado(item, tec)

        item.refresh_from_db()
        self.assertIsNotNone(item.configurado_em)
        self.assertEqual(item.configurado_por_id, tec.id)
        self.assertEqual(item.status_configuracao, StatusConfiguracao.CONFIGURADO)
        self.assertTrue(item.configurado)
