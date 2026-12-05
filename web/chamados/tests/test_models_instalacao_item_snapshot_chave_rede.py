"""
ADR-071 — Bloco A: o item do Chamado guarda a chave de rede do tipo (snapshot).

`InstalacaoItem.tipo` é texto (sem FK para TipoEquipamento), então a chave
(`TipoEquipamento.chave_item_rede`, ADR-070) é copiada na criação do item.
"""

from __future__ import annotations

import pytest

from cadastro.models import Equipamento, ItemKit, TipoEquipamento
from chamados.models import Chamado
from chamados.tests._base import ChamadoBaseTestCase

pytestmark = pytest.mark.xfail(
    strict=True, reason="ADR-071: InstalacaoItem ainda não tem chave_item_rede"
)


class TestSnapshotChaveRedeItemKit(ChamadoBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.tipo = TipoEquipamento.objects.create(
            categoria=self.categoria, nome="Servidor", chave_item_rede="srv"
        )
        self.eq = Equipamento.objects.create(
            nome="Micro", categoria=self.categoria, tem_ativo=True, configuravel=True
        )
        ItemKit.objects.create(
            kit=self.kit,
            equipamento=self.eq,
            tipo=self.tipo,
            quantidade=2,
            requer_configuracao=True,
        )
        self.chamado = Chamado.objects.create(
            loja=self.loja,
            projeto=self.projeto,
            subprojeto=self.sub,
            kit=self.kit,
            status=Chamado.Status.EM_ABERTURA,
        )

    def test_quando_gerar_itens_do_kit_entao_copia_chave_do_tipo(self) -> None:
        self.chamado.gerar_itens_de_instalacao()

        chaves = list(self.chamado.itens.values_list("chave_item_rede", flat=True))
        self.assertEqual(chaves, ["SRV", "SRV"])

    def test_quando_chave_do_tipo_muda_depois_entao_item_mantem_chave_original(
        self,
    ) -> None:
        self.chamado.gerar_itens_de_instalacao()

        self.tipo.chave_item_rede = "EST"
        self.tipo.save()

        chaves = set(self.chamado.itens.values_list("chave_item_rede", flat=True))
        self.assertEqual(chaves, {"SRV"})

    def test_quando_tipo_sem_chave_entao_item_fica_sem_chave(self) -> None:
        self.tipo.chave_item_rede = ""
        self.tipo.save()

        self.chamado.gerar_itens_de_instalacao()

        chaves = set(self.chamado.itens.values_list("chave_item_rede", flat=True))
        self.assertEqual(chaves, {""})
