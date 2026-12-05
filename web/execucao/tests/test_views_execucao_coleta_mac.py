"""
ADR-076 — Coleta de MAC na execução: tela e gravação (os dois caminhos usam o serviço de `chamados/`).
"""

from __future__ import annotations

import pytest
from django.urls import reverse

from cadastro.models import Equipamento
from chamados.models import Chamado, InstalacaoItem
from chamados.tests._base import WebAuthBaseTestCase, grant_cap
from execucao.services.execution_session import (
    create_active_session,
    get_active_session,
)

PENDENTE = pytest.mark.xfail(strict=True, reason="ADR-076 ainda não aplicado")


class ExecucaoMacBase(WebAuthBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        grant_cap(self.user, "execucao.chamado.visualizar")
        self.micro = Equipamento.objects.create(
            nome="Micro", categoria=self.categoria, tem_ativo=True, configuravel=True
        )
        self.monitor = Equipamento.objects.create(
            nome="Monitor", categoria=self.categoria, tem_ativo=True
        )
        self.chamado = self._chamado()
        self.pdv = self._item(self.chamado, self.micro, chave="PDV")
        self.tela = self._item(
            self.chamado, self.monitor, chave="", deve_configurar=False
        )

    def _chamado(self) -> Chamado:
        return Chamado.objects.create(
            loja=self.loja,
            projeto=self.projeto,
            subprojeto=self.sub,
            kit=self.kit,
            status=Chamado.Status.EM_EXECUCAO,
        )

    def _item(
        self, chamado, equipamento, *, chave, deve_configurar=True, **extra
    ) -> InstalacaoItem:
        return InstalacaoItem.objects.create(
            chamado=chamado,
            equipamento=equipamento,
            tipo="Tipo",
            quantidade=1,
            tem_ativo=True,
            deve_configurar=deve_configurar,
            chave_item_rede=chave,
            **extra,
        )

    def _salvar(self, dados: dict):
        create_active_session(chamado=self.chamado, user=self.user)
        post = {"contabilidade_numero": "", "nf_saida_numero": "", **dados}
        return self.client.post(
            reverse(
                "execucao:chamado_salvar_execucao_ajax",
                kwargs={"chamado_id": self.chamado.id},
            ),
            post,
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )


class TestTelaExecucaoMac(ExecucaoMacBase):
    @PENDENTE
    def test_quando_item_tem_ip_manual_entao_mostra_campo_mac(self) -> None:
        resp = self.client.get(
            reverse("execucao:chamado_detalhe", args=[self.chamado.id])
        )

        self.assertContains(resp, f'name="mac_{self.pdv.id}"')
        self.assertNotContains(resp, f'name="mac_{self.tela.id}"')

    @PENDENTE
    def test_quando_ativo_tem_mac_registrado_entao_mostra_o_anterior(self) -> None:
        antigo = self._chamado()
        self._item(
            antigo, self.micro, chave="PDV", ativo="ATV-1", mac="AA:BB:CC:DD:EE:01"
        )
        self.pdv.ativo = "ATV-1"
        self.pdv.save(update_fields=["ativo"])

        resp = self.client.get(
            reverse("execucao:chamado_detalhe", args=[self.chamado.id])
        )

        self.assertContains(resp, "AA:BB:CC:DD:EE:01")
        self.assertContains(resp, antigo.protocolo)


class TestSalvarExecucaoMac(ExecucaoMacBase):
    @PENDENTE
    def test_quando_salva_mac_entao_grava_normalizado_e_encerra_sessao(self) -> None:
        resp = self._salvar(
            {
                f"ativo_{self.pdv.id}": "ATV-1",
                f"serie_{self.pdv.id}": "SN-1",
                f"mac_{self.pdv.id}": "aa-bb-cc-dd-ee-ff",
            }
        )

        self.assertEqual(resp.status_code, 200)
        self.pdv.refresh_from_db()
        self.assertEqual(self.pdv.mac, "AA:BB:CC:DD:EE:FF")
        self.assertIsNone(get_active_session(chamado=self.chamado))

    def test_quando_salva_sem_mac_entao_salva_normalmente(self) -> None:
        resp = self._salvar(
            {f"ativo_{self.pdv.id}": "ATV-1", f"serie_{self.pdv.id}": "SN-1"}
        )

        self.assertEqual(resp.status_code, 200)
        self.pdv.refresh_from_db()
        self.assertEqual(self.pdv.ativo, "ATV-1")

    @PENDENTE
    def test_quando_mac_de_outro_ativo_entao_recusa_tudo_e_mantem_sessao(self) -> None:
        outro = self._chamado()
        self._item(
            outro, self.micro, chave="PDV", ativo="ATV-OUTRO", mac="AA:BB:CC:DD:EE:FF"
        )

        resp = self._salvar(
            {
                f"ativo_{self.pdv.id}": "ATV-1",
                f"serie_{self.pdv.id}": "SN-1",
                f"mac_{self.pdv.id}": "AA:BB:CC:DD:EE:FF",
            }
        )

        self.assertEqual(resp.status_code, 400)
        dados = resp.json()
        self.assertFalse(dados["ok"])
        self.assertIn("ATV-OUTRO", " ".join(dados["erros"]))
        self.pdv.refresh_from_db()
        self.assertEqual((self.pdv.ativo, self.pdv.mac), ("", ""))  # nada gravado
        self.assertIsNotNone(get_active_session(chamado=self.chamado))

    @PENDENTE
    def test_quando_mac_invalido_entao_recusa(self) -> None:
        resp = self._salvar(
            {f"ativo_{self.pdv.id}": "ATV-1", f"mac_{self.pdv.id}": "xyz"}
        )

        self.assertEqual(resp.status_code, 400)
        self.assertIn("MAC", " ".join(resp.json()["erros"]))

    def test_quando_item_sem_ip_manual_recebe_mac_entao_ignora(self) -> None:
        resp = self._salvar(
            {
                f"ativo_{self.tela.id}": "MON-1",
                f"mac_{self.tela.id}": "AA:BB:CC:DD:EE:FF",
            }
        )

        self.assertEqual(resp.status_code, 200)
        self.tela.refresh_from_db()
        self.assertEqual(getattr(self.tela, "mac", ""), "")


class TestAtualizarItensOperacionalMac(ExecucaoMacBase):
    """O outro caminho de gravação (modo operacional de chamados) usa a mesma regra."""

    def setUp(self) -> None:
        super().setUp()
        self.url = reverse("execucao:chamado_atualizar_itens", args=[self.chamado.id])

    @PENDENTE
    def test_quando_salva_mac_entao_grava(self) -> None:
        self.client.post(
            self.url,
            {
                f"ativo_{self.pdv.id}": "ATV-1",
                f"serie_{self.pdv.id}": "SN-1",
                f"mac_{self.pdv.id}": "aabbccddeeff",
                f"deve_configurar_{self.pdv.id}": "on",
            },
        )

        self.pdv.refresh_from_db()
        self.assertEqual(self.pdv.mac, "AA:BB:CC:DD:EE:FF")

    @PENDENTE
    def test_quando_mac_de_outro_ativo_entao_nao_grava_e_avisa(self) -> None:
        outro = self._chamado()
        self._item(
            outro, self.micro, chave="PDV", ativo="ATV-OUTRO", mac="AA:BB:CC:DD:EE:FF"
        )

        resp = self.client.post(
            self.url,
            {
                f"ativo_{self.pdv.id}": "ATV-1",
                f"mac_{self.pdv.id}": "AA:BB:CC:DD:EE:FF",
                f"deve_configurar_{self.pdv.id}": "on",
            },
            follow=True,
        )

        self.pdv.refresh_from_db()
        self.assertEqual((self.pdv.ativo, self.pdv.mac), ("", ""))
        self.assertIn("ATV-OUTRO", " ".join(str(m) for m in resp.context["messages"]))
