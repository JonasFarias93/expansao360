"""
ADR-071 — Bloco C: as duas aberturas (setup com kit e setup avulso) só levam o
Chamado para a fila (ABERTO) quando o gate de rede libera.

Os dados informados são salvos no item mesmo quando o gate bloqueia: o técnico
não perde o que digitou e a tela de setup mostra o que corrigir.
"""

from __future__ import annotations

import pytest
from django.test import override_settings
from django.urls import reverse

from cadastro.models import Equipamento, ItemKit, TipoEquipamento
from chamados.models import Chamado, InstalacaoItem
from chamados.tests._base import WebAuthBaseTestCase, grant_cap
from chamados.tests._rede import (
    REDE_EST3_OK,
    REDE_SRV_OK,
    REGRAS_EXEMPLO,
    criar_loja_segmentada,
    post_rede,
)

PENDENTE_ADR_071 = pytest.mark.xfail(
    strict=True, reason="ADR-071: gate de rede ainda não aplicado nas views"
)


@override_settings(REDES_REGRAS_ARQUIVO=REGRAS_EXEMPLO)
class SetupKitBase(WebAuthBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        grant_cap(self.user, "execucao.chamado.criar")
        grant_cap(self.user, "execucao.chamado.visualizar")
        self.loja_rede = criar_loja_segmentada()
        self.tipo_srv = TipoEquipamento.objects.create(
            categoria=self.categoria, nome="Servidor", chave_item_rede="SRV"
        )
        self.tipo_est = TipoEquipamento.objects.create(
            categoria=self.categoria, nome="Estação", chave_item_rede="EST"
        )
        self.micro = Equipamento.objects.create(
            nome="Micro", categoria=self.categoria, tem_ativo=True, configuravel=True
        )
        ItemKit.objects.create(
            kit=self.kit,
            equipamento=self.micro,
            tipo=self.tipo_srv,
            quantidade=1,
            requer_configuracao=True,
        )
        ItemKit.objects.create(
            kit=self.kit,
            equipamento=self.micro,
            tipo=self.tipo_est,
            quantidade=1,
            requer_configuracao=True,
        )
        self.chamado = Chamado.objects.create(
            loja=self.loja_rede,
            projeto=self.projeto,
            subprojeto=self.sub,
            kit=self.kit,
            status=Chamado.Status.EM_ABERTURA,
        )
        self.chamado.gerar_itens_de_instalacao()
        self.item_srv = self.chamado.itens.get(tipo=str(self.tipo_srv))
        self.item_est = self.chamado.itens.get(tipo=str(self.tipo_est))

    def _salvar(self, dados_srv: dict, dados_est: dict, **kwargs):
        post = {
            **post_rede(self.item_srv.id, dados_srv),
            **post_rede(self.item_est.id, dados_est),
        }
        return self.client.post(
            reverse("execucao:chamado_atualizar_itens", args=[self.chamado.id]),
            post,
            **kwargs,
        )


class TestSetupKitGate(SetupKitBase):
    def test_quando_rede_valida_entao_promove_para_aberto(self) -> None:
        resp = self._salvar(REDE_SRV_OK, REDE_EST3_OK)

        self.chamado.refresh_from_db()
        self.assertEqual(self.chamado.status, Chamado.Status.ABERTO)
        self.assertRedirects(
            resp, reverse("execucao:fila"), fetch_redirect_response=False
        )

    @PENDENTE_ADR_071
    def test_quando_rede_valida_entao_salva_campos_novos_no_item(self) -> None:
        self._salvar(REDE_SRV_OK, REDE_EST3_OK)

        self.item_est.refresh_from_db()
        self.assertEqual(self.item_est.ip, "10.100.1.12")
        self.assertEqual(self.item_est.numero_logico, 3)
        self.assertEqual(self.item_est.mascara, "255.255.255.192")
        self.assertEqual(self.item_est.gateway, "10.100.1.62")
        self.assertEqual(self.item_est.hostname, "EST03")

    @PENDENTE_ADR_071
    def test_quando_rede_divergente_entao_mantem_em_abertura_e_volta_ao_setup(
        self,
    ) -> None:
        resp = self._salvar({**REDE_SRV_OK, "ip": "10.100.1.7"}, REDE_EST3_OK)

        self.chamado.refresh_from_db()
        self.assertEqual(self.chamado.status, Chamado.Status.EM_ABERTURA)
        self.assertRedirects(
            resp,
            reverse("execucao:chamado_setup", args=[self.chamado.id]),
            fetch_redirect_response=False,
        )

    @PENDENTE_ADR_071
    def test_quando_rede_divergente_entao_salva_o_informado_e_mostra_o_motivo(
        self,
    ) -> None:
        resp = self._salvar(
            {**REDE_SRV_OK, "ip": "10.100.1.7"}, REDE_EST3_OK, follow=True
        )

        self.item_srv.refresh_from_db()
        self.assertEqual(self.item_srv.ip, "10.100.1.7")
        mensagens = " | ".join(str(m) for m in resp.context["messages"])
        self.assertIn("10.100.1.7", mensagens)
        self.assertIn("10.100.1.5", mensagens)

    @PENDENTE_ADR_071
    def test_quando_ip_em_formato_invalido_entao_nao_quebra_e_mantem_em_abertura(
        self,
    ) -> None:
        resp = self._salvar({**REDE_SRV_OK, "ip": "10.100.1.999"}, REDE_EST3_OK)

        self.assertEqual(resp.status_code, 302)
        self.chamado.refresh_from_db()
        self.assertEqual(self.chamado.status, Chamado.Status.EM_ABERTURA)

    def test_quando_configuracao_desmarcada_entao_abre_sem_validar_rede(self) -> None:
        post = {
            **post_rede(self.item_srv.id, {}, marcar=False),
            **post_rede(self.item_est.id, {}, marcar=False),
        }
        self.client.post(
            reverse("execucao:chamado_atualizar_itens", args=[self.chamado.id]), post
        )

        self.chamado.refresh_from_db()
        self.assertEqual(self.chamado.status, Chamado.Status.ABERTO)

    @PENDENTE_ADR_071
    @override_settings(REDES_REGRAS_ARQUIVO="")
    def test_quando_sem_arquivo_de_regras_entao_nao_abre_com_item_configuravel(
        self,
    ) -> None:
        self._salvar(REDE_SRV_OK, REDE_EST3_OK)

        self.chamado.refresh_from_db()
        self.assertEqual(self.chamado.status, Chamado.Status.EM_ABERTURA)


class TestSetupKitTela(SetupKitBase):
    @PENDENTE_ADR_071
    def test_quando_abrir_setup_entao_lista_bloqueios_por_item_e_campo(self) -> None:
        self._salvar({**REDE_SRV_OK, "ip": "10.100.1.7"}, REDE_EST3_OK)

        resp = self.client.get(
            reverse("execucao:chamado_setup", args=[self.chamado.id])
        )

        self.assertEqual(resp.status_code, 200)
        bloqueios = resp.context["bloqueios_rede"]
        self.assertEqual(
            [(b.item_id, b.campo, b.motivo) for b in bloqueios],
            [(self.item_srv.id, "IP", "IP_DIVERGENTE")],
        )
        self.assertEqual(len(resp.context["motivos_bloqueio"]), 1)

    @PENDENTE_ADR_071
    def test_quando_abrir_setup_entao_exibe_campos_de_rede_do_item(self) -> None:
        resp = self.client.get(
            reverse("execucao:chamado_setup", args=[self.chamado.id])
        )

        for campo in ("ip", "numero_logico", "mascara", "gateway", "hostname"):
            self.assertContains(resp, f'name="{campo}_{self.item_est.id}"')


@override_settings(REDES_REGRAS_ARQUIVO=REGRAS_EXEMPLO)
class TestSetupAvulsoGate(WebAuthBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        grant_cap(self.user, "execucao.chamado.criar")
        grant_cap(self.user, "execucao.chamado.visualizar")
        self.tipo_srv = TipoEquipamento.objects.create(
            categoria=self.categoria, nome="Servidor", chave_item_rede="SRV"
        )
        self.micro = Equipamento.objects.create(
            nome="Micro", categoria=self.categoria, tem_ativo=True, configuravel=True
        )
        self.chamado = Chamado.objects.create(
            loja=criar_loja_segmentada(),
            is_avulso=True,
            status=Chamado.Status.EM_ABERTURA,
        )
        self.url = reverse("execucao:chamado_setup_avulso", args=[self.chamado.id])
        self.client.post(
            self.url,
            {"equipamento": self.micro.pk, "tipo": self.tipo_srv.pk, "quantidade": 1},
        )
        self.item = InstalacaoItem.objects.get(chamado=self.chamado)

    @PENDENTE_ADR_071
    def test_quando_adicionar_item_entao_copia_chave_do_tipo_escolhido(self) -> None:
        self.assertEqual(self.item.chave_item_rede, "SRV")

    @PENDENTE_ADR_071
    def test_quando_enviar_sem_rede_entao_mantem_em_abertura(self) -> None:
        self.client.post(self.url, {"acao": "salvar"})

        self.chamado.refresh_from_db()
        self.assertEqual(self.chamado.status, Chamado.Status.EM_ABERTURA)

    @PENDENTE_ADR_071
    def test_quando_enviar_com_rede_divergente_entao_mantem_em_abertura(self) -> None:
        post = {
            "acao": "salvar",
            **post_rede(
                self.item.id, {**REDE_SRV_OK, "ip": "10.100.1.7"}, marcar=False
            ),
        }
        self.client.post(self.url, post)

        self.chamado.refresh_from_db()
        self.item.refresh_from_db()
        self.assertEqual(self.chamado.status, Chamado.Status.EM_ABERTURA)
        self.assertEqual(self.item.ip, "10.100.1.7")

    def test_quando_enviar_com_rede_valida_entao_promove_para_aberto(self) -> None:
        post = {"acao": "salvar", **post_rede(self.item.id, REDE_SRV_OK, marcar=False)}
        resp = self.client.post(self.url, post)

        self.chamado.refresh_from_db()
        self.assertEqual(self.chamado.status, Chamado.Status.ABERTO)
        self.assertRedirects(
            resp, reverse("execucao:fila"), fetch_redirect_response=False
        )

    @PENDENTE_ADR_071
    def test_quando_abrir_setup_avulso_entao_exibe_campos_de_rede_e_bloqueios(
        self,
    ) -> None:
        resp = self.client.get(self.url)

        self.assertContains(resp, f'name="ip_{self.item.id}"')
        self.assertContains(resp, f'name="hostname_{self.item.id}"')
        self.assertTrue(resp.context["bloqueios_rede"])
