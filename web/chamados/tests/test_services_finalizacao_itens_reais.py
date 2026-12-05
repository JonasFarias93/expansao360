"""
Finalização com um chamado realista (kit com item configurável, item rastreável não configurável
e item contável). Cada tipo de item tem a sua exigência:

- rastreável (tem_ativo): Ativo preenchido
- contável (sem ativo): instalação confirmada — nunca "Ativo"
- configurável marcado no setup: configurado (ADR-077)
- não configurável: nunca exige configuração
"""

from __future__ import annotations

from cadastro.models import Equipamento
from django.utils import timezone

from chamados.models import Chamado, InstalacaoItem
from chamados.services.configuracao_item import marcar_configurado
from chamados.services.finalizacao import validar_finalizacao
from chamados.tests._base import WebAuthBaseTestCase


class FinalizacaoItensBase(WebAuthBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.chamado = Chamado.objects.create(
            loja=self.loja,
            projeto=self.projeto,
            subprojeto=self.sub,
            kit=self.kit,
            status=Chamado.Status.AGUARDANDO_COLETA,
            contabilidade_numero="123",
            nf_saida_numero="999",
            coleta_confirmada_em=timezone.now(),
        )
        micro = Equipamento.objects.create(
            nome="Micro", categoria=self.categoria, tem_ativo=True, configuravel=True
        )
        monitor = Equipamento.objects.create(
            nome="Monitor", categoria=self.categoria, tem_ativo=True, configuravel=False
        )
        cabo = Equipamento.objects.create(
            nome="Cabo", categoria=self.categoria, tem_ativo=False, configuravel=False
        )
        self.micro = InstalacaoItem.objects.create(
            chamado=self.chamado,
            equipamento=micro,
            tipo="PDV",
            quantidade=1,
            tem_ativo=True,
            deve_configurar=True,
            ip="10.0.0.10",
            ativo="ATV-1",
            numero_serie="SN-1",
        )
        self.monitor = InstalacaoItem.objects.create(
            chamado=self.chamado,
            equipamento=monitor,
            tipo="LCD",
            quantidade=1,
            tem_ativo=True,
            deve_configurar=True,  # kit marcou, mas o equipamento não é configurável
            ativo="ATV-2",
            numero_serie="SN-2",
        )
        self.cabo = InstalacaoItem.objects.create(
            chamado=self.chamado,
            equipamento=cabo,
            tipo="USB",
            quantidade=3,
            tem_ativo=False,
            deve_configurar=False,
            confirmado=True,
        )
        marcar_configurado(self.micro, self.user)

    def _codigos(self) -> list[tuple[int, str]]:
        return [(p.item_id, p.code) for p in validar_finalizacao(self.chamado).itens]


class TestFinalizacaoItensReais(FinalizacaoItensBase):
    def test_quando_tudo_preenchido_entao_finaliza(self) -> None:
        self.assertEqual(self._codigos(), [])
        self.assertTrue(validar_finalizacao(self.chamado).ok)

    def test_quando_item_contavel_entao_nao_exige_ativo(self) -> None:
        self.assertNotIn((self.cabo.id, "ITEM_FALTA_ATIVO"), self._codigos())

    def test_quando_equipamento_nao_configuravel_entao_nao_exige_configuracao(
        self,
    ) -> None:
        self.assertNotIn((self.monitor.id, "ITEM_NAO_CONFIGURADO"), self._codigos())

    def test_quando_item_contavel_nao_confirmado_entao_pendencia_de_confirmacao(
        self,
    ) -> None:
        InstalacaoItem.objects.filter(pk=self.cabo.pk).update(confirmado=False)

        self.assertIn((self.cabo.id, "ITEM_NAO_CONFIRMADO"), self._codigos())

    def test_quando_rastreavel_sem_ativo_entao_pendencia(self) -> None:
        InstalacaoItem.objects.filter(pk=self.micro.pk).update(ativo="")

        self.assertIn((self.micro.id, "ITEM_FALTA_ATIVO"), self._codigos())

    def test_quando_configuravel_marcado_e_nao_configurado_entao_pendencia(
        self,
    ) -> None:
        InstalacaoItem.objects.filter(pk=self.micro.pk).update(
            configurado_em=None, status_configuracao="AGUARDANDO"
        )

        self.assertIn((self.micro.id, "ITEM_NAO_CONFIGURADO"), self._codigos())


class TestFinalizacaoRetorno(FinalizacaoItensBase):
    def setUp(self) -> None:
        super().setUp()
        Chamado.objects.filter(pk=self.chamado.pk).update(tipo=Chamado.Tipo.RETORNO)
        self.chamado.refresh_from_db()
        InstalacaoItem.objects.filter(chamado=self.chamado).update(
            deve_configurar=False,
            status_retorno=InstalacaoItem.StatusRetorno.RETORNADO,
        )

    def test_quando_item_sem_desfecho_entao_pendencia(self) -> None:
        InstalacaoItem.objects.filter(pk=self.monitor.pk).update(status_retorno="")

        self.assertIn((self.monitor.id, "ITEM_SEM_DESFECHO_RETORNO"), self._codigos())

    def test_quando_nao_retornado_com_motivo_entao_nao_exige_ativo(self) -> None:
        InstalacaoItem.objects.filter(pk=self.monitor.pk).update(
            status_retorno=InstalacaoItem.StatusRetorno.NAO_RETORNADO,
            motivo_nao_retorno="Equipamento furtado",
            ativo="",
            numero_serie="",
        )

        self.assertEqual(self._codigos(), [])

    def test_quando_nao_retornado_sem_motivo_entao_pendencia(self) -> None:
        InstalacaoItem.objects.filter(pk=self.monitor.pk).update(
            status_retorno=InstalacaoItem.StatusRetorno.NAO_RETORNADO,
            motivo_nao_retorno="",
        )

        self.assertIn((self.monitor.id, "ITEM_RETORNO_SEM_MOTIVO"), self._codigos())
