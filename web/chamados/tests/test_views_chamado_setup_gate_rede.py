"""
ADR-071 + ADR-075 — Setup do Chamado (kit e avulso).

- O técnico escolhe só o Nº; IP, máscara, gateway e hostname são calculados pelo `redes/`
  e recalculados no servidor ao salvar (valores enviados pelo navegador são ignorados).
- Loja Padrão: a segmentação é escolhida no Chamado; trocar a escolha recalcula os itens.
- O Chamado só vai para a fila (ABERTO) quando o gate de rede libera.
"""

from __future__ import annotations

import json

from django.test import TestCase, override_settings
from django.urls import reverse

from cadastro.models import Equipamento, ItemKit, Loja, TipoEquipamento
from chamados.models import Chamado, InstalacaoItem
from chamados.tests._base import WebAuthBaseTestCase, grant_cap
from chamados.tests._rede import REGRAS_EXEMPLO, criar_loja_segmentada, post_rede


@override_settings(REDES_REGRAS_ARQUIVO=REGRAS_EXEMPLO)
class SetupKitBase(WebAuthBaseTestCase):
    segmentacao_loja = "SEGMENTADO"

    def setUp(self) -> None:
        super().setUp()
        grant_cap(self.user, "execucao.chamado.criar")
        grant_cap(self.user, "execucao.chamado.visualizar")
        self.loja_rede = criar_loja_segmentada()
        Loja.objects.filter(pk=self.loja_rede.pk).update(
            segmentacao=self.segmentacao_loja
        )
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
        self.url_salvar = reverse(
            "execucao:chamado_atualizar_itens", args=[self.chamado.id]
        )
        self.url_setup = reverse("execucao:chamado_setup", args=[self.chamado.id])

    def _salvar(self, num_srv, num_est, extra: dict | None = None, **kwargs):
        post = {
            **post_rede(self.item_srv.id, num_srv),
            **post_rede(self.item_est.id, num_est),
        }
        post.update(extra or {})
        return self.client.post(self.url_salvar, post, **kwargs)


class TestSetupKitGate(SetupKitBase):
    def test_quando_rede_valida_entao_promove_para_aberto(self) -> None:
        resp = self._salvar(1, 3)

        self.chamado.refresh_from_db()
        self.assertEqual(self.chamado.status, Chamado.Status.ABERTO)
        self.assertRedirects(
            resp, reverse("execucao:fila"), fetch_redirect_response=False
        )

    def test_quando_escolher_numero_entao_servidor_calcula_rede_e_guarda_a_regra(
        self,
    ) -> None:
        self._salvar(1, 3)

        self.item_est.refresh_from_db()
        self.assertEqual(
            (
                self.item_est.numero_logico,
                self.item_est.ip,
                self.item_est.mascara,
                self.item_est.gateway,
                self.item_est.hostname,
            ),
            (3, "10.100.1.12", "255.255.255.192", "10.100.1.62", "EST03"),
        )
        self.assertEqual(self.item_est.regra_rede, "END-002")
        self.assertEqual(self.item_est.versao_regras_rede, "exemplo")

    def test_quando_navegador_envia_rede_adulterada_entao_servidor_ignora_e_recalcula(
        self,
    ) -> None:
        post = {
            **post_rede(
                self.item_srv.id,
                1,
                ip="10.9.9.9",
                mascara="255.0.0.0",
                gateway="10.9.9.1",
                hostname="X",
            ),
            **post_rede(self.item_est.id, 3),
        }

        self.client.post(self.url_salvar, post)

        self.item_srv.refresh_from_db()
        self.assertEqual(
            (
                self.item_srv.ip,
                self.item_srv.mascara,
                self.item_srv.gateway,
                self.item_srv.hostname,
            ),
            ("10.100.1.5", "255.255.255.192", "10.100.1.62", "SRV01"),
        )

    def test_quando_sem_numero_entao_mantem_em_abertura_e_pede_o_numero(self) -> None:
        resp = self._salvar(None, 3, follow=True)

        self.chamado.refresh_from_db()
        self.assertEqual(self.chamado.status, Chamado.Status.EM_ABERTURA)
        self.assertRedirects(resp, self.url_setup)
        mensagens = " | ".join(str(m) for m in resp.context["messages"])
        self.assertIn("Nº", mensagens)

    def test_quando_numero_fora_da_regra_entao_mantem_em_abertura_com_motivo(
        self,
    ) -> None:
        resp = self._salvar(1, 99, follow=True)

        self.chamado.refresh_from_db()
        self.assertEqual(self.chamado.status, Chamado.Status.EM_ABERTURA)
        mensagens = " | ".join(str(m) for m in resp.context["messages"])
        self.assertIn("99", mensagens)

    def test_quando_mesmo_numero_em_dois_itens_da_mesma_chave_entao_bloqueia(
        self,
    ) -> None:
        outro = InstalacaoItem.objects.create(
            chamado=self.chamado,
            equipamento=self.micro,
            tipo=str(self.tipo_est),
            chave_item_rede="EST",
            quantidade=1,
            tem_ativo=True,
            deve_configurar=True,
        )

        self._salvar(1, 3, extra=post_rede(outro.id, 3))

        self.chamado.refresh_from_db()
        self.assertEqual(self.chamado.status, Chamado.Status.EM_ABERTURA)

    def test_quando_configuracao_desmarcada_entao_abre_sem_validar_rede(self) -> None:
        post = {
            **post_rede(self.item_srv.id, None, marcar=False),
            **post_rede(self.item_est.id, None, marcar=False),
        }
        self.client.post(self.url_salvar, post)

        self.chamado.refresh_from_db()
        self.assertEqual(self.chamado.status, Chamado.Status.ABERTO)

    @override_settings(REDES_REGRAS_ARQUIVO="")
    def test_quando_sem_arquivo_de_regras_entao_nao_abre_com_item_configuravel(
        self,
    ) -> None:
        self._salvar(1, 3)

        self.chamado.refresh_from_db()
        self.assertEqual(self.chamado.status, Chamado.Status.EM_ABERTURA)


class TestSetupKitTela(SetupKitBase):
    def test_quando_abrir_setup_entao_numero_e_dropdown_com_numeros_permitidos(
        self,
    ) -> None:
        resp = self.client.get(self.url_setup)
        html = resp.content.decode()

        self.assertIn(f'<select name="numero_logico_{self.item_srv.id}"', html)
        opcoes_srv = resp.context["rede_itens"][self.item_srv.id]["numeros"][
            "SEGMENTADO"
        ]
        self.assertEqual(opcoes_srv, [1, 2])

    def test_quando_abrir_setup_entao_campos_calculados_sao_so_leitura(self) -> None:
        html = self.client.get(self.url_setup).content.decode()

        for campo in ("ip", "mascara", "gateway", "hostname"):
            self.assertNotIn(f'name="{campo}_{self.item_est.id}"', html)
            self.assertIn(f'data-campo-rede="{campo}"', html)

    def test_quando_abrir_setup_entao_envia_configuracoes_por_numero_para_o_js(
        self,
    ) -> None:
        resp = self.client.get(self.url_setup)

        dados = json.loads(resp.context["rede_itens_json"])
        cfg = dados[str(self.item_est.id)]["configs"]["SEGMENTADO"]["3"]
        self.assertEqual(
            cfg,
            {
                "ip": "10.100.1.12",
                "mascara": "255.255.255.192",
                "gateway": "10.100.1.62",
                "hostname": "EST03",
            },
        )

    def test_quando_salvar_sem_numero_entao_setup_lista_o_bloqueio_do_item(
        self,
    ) -> None:
        self._salvar(None, 3)

        resp = self.client.get(self.url_setup)

        bloqueios = [(b.item_id, b.motivo) for b in resp.context["bloqueios_rede"]]
        self.assertIn((self.item_srv.id, "NUMERO_LOGICO_AUSENTE"), bloqueios)

    def test_quando_loja_segmentada_entao_segmentacao_aparece_travada(self) -> None:
        resp = self.client.get(self.url_setup)

        self.assertFalse(resp.context["segmentacao_escolhivel"])
        self.assertEqual(resp.context["segmentacao_efetiva"], "SEGMENTADO")
        self.assertNotContains(resp, 'name="segmentacao_rede"')


class TestSetupKitLojaPadrao(SetupKitBase):
    segmentacao_loja = "PADRAO"

    def test_quando_loja_padrao_entao_setup_pede_a_segmentacao(self) -> None:
        resp = self.client.get(self.url_setup)

        self.assertTrue(resp.context["segmentacao_escolhivel"])
        self.assertContains(resp, 'name="segmentacao_rede"')

    def test_quando_salvar_sem_escolher_segmentacao_entao_nao_abre(self) -> None:
        resp = self._salvar(1, 3, follow=True)

        self.chamado.refresh_from_db()
        self.assertEqual(self.chamado.status, Chamado.Status.EM_ABERTURA)
        mensagens = " | ".join(str(m) for m in resp.context["messages"])
        self.assertIn("segmentação", mensagens.lower())

    def test_quando_escolher_segmentado_entao_abre_e_loja_continua_padrao(self) -> None:
        self._salvar(1, 3, extra={"segmentacao_rede": "SEGMENTADO"})

        self.chamado.refresh_from_db()
        self.loja_rede.refresh_from_db()
        self.assertEqual(self.chamado.status, Chamado.Status.ABERTO)
        self.assertEqual(self.chamado.segmentacao_rede, "SEGMENTADO")
        self.assertEqual(self.loja_rede.segmentacao, "PADRAO")

    def test_quando_trocar_a_segmentacao_entao_dados_de_rede_sao_recalculados(
        self,
    ) -> None:
        self._salvar(
            1, 3, extra={"segmentacao_rede": "NAO_SEGMENTADO"}
        )  # sem regras → sem rede
        self.item_est.refresh_from_db()
        self.assertEqual((self.item_est.ip, self.item_est.mascara), (None, ""))

        self._salvar(1, 3, extra={"segmentacao_rede": "SEGMENTADO"})

        self.item_est.refresh_from_db()
        self.assertEqual(
            (self.item_est.ip, self.item_est.mascara, self.item_est.gateway),
            ("10.100.1.12", "255.255.255.192", "10.100.1.62"),
        )

    def test_quando_loja_padrao_entao_js_recebe_configuracoes_das_duas_segmentacoes(
        self,
    ) -> None:
        dados = json.loads(self.client.get(self.url_setup).context["rede_itens_json"])

        self.assertEqual(
            set(dados[str(self.item_srv.id)]["numeros"]),
            {"SEGMENTADO", "NAO_SEGMENTADO"},
        )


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
        self.loja_rede = criar_loja_segmentada()
        self.chamado = Chamado.objects.create(
            loja=self.loja_rede,
            is_avulso=True,
            status=Chamado.Status.EM_ABERTURA,
        )
        self.url = reverse("execucao:chamado_setup_avulso", args=[self.chamado.id])
        self.client.post(
            self.url,
            {"equipamento": self.micro.pk, "tipo": self.tipo_srv.pk, "quantidade": 1},
        )
        self.item = InstalacaoItem.objects.get(chamado=self.chamado)

    def test_quando_adicionar_item_entao_copia_chave_do_tipo_escolhido(self) -> None:
        self.assertEqual(self.item.chave_item_rede, "SRV")

    def test_quando_enviar_sem_rede_entao_mantem_em_abertura(self) -> None:
        self.client.post(self.url, {"acao": "salvar"})

        self.chamado.refresh_from_db()
        self.assertEqual(self.chamado.status, Chamado.Status.EM_ABERTURA)

    def test_quando_enviar_com_numero_entao_calcula_rede_e_promove_para_aberto(
        self,
    ) -> None:
        post = {
            "acao": "salvar",
            **post_rede(self.item.id, 2, marcar=False, ip="10.9.9.9"),
        }
        resp = self.client.post(self.url, post)

        self.chamado.refresh_from_db()
        self.item.refresh_from_db()
        self.assertEqual(self.chamado.status, Chamado.Status.ABERTO)
        self.assertRedirects(
            resp, reverse("execucao:fila"), fetch_redirect_response=False
        )
        self.assertEqual((self.item.ip, self.item.hostname), ("10.100.1.6", "SRV02"))

    def test_quando_abrir_setup_avulso_entao_exibe_dropdown_de_numero_e_bloqueios(
        self,
    ) -> None:
        resp = self.client.get(self.url)

        self.assertContains(resp, f'<select name="numero_logico_{self.item.id}"')
        self.assertTrue(resp.context["bloqueios_rede"])

    def test_quando_loja_padrao_entao_avulso_pede_a_segmentacao(self) -> None:
        Loja.objects.filter(pk=self.loja_rede.pk).update(segmentacao="PADRAO")

        resp = self.client.get(self.url)

        self.assertContains(resp, 'name="segmentacao_rede"')


class TestSetupRegistraEventoDeStatus(TestCase):
    """ADR-078: a promoção EM_ABERTURA → ABERTO passa por transicionar e gera evento."""

    def test_quando_setup_libera_entao_grava_evento_com_usuario(self) -> None:
        from cadastro.models import Kit, Loja, Projeto, Subprojeto
        from django.contrib.auth import get_user_model
        from django.urls import reverse

        from chamados.models import Chamado, ChamadoEventoStatus
        from chamados.tests._base import grant_cap

        user = get_user_model().objects.create_user(username="setup", password="x")
        grant_cap(user, "execucao.chamado.editar_itens")
        self.client.force_login(user)
        projeto = Projeto.objects.create(codigo="PX", nome="PX")
        chamado = Chamado.objects.create(
            loja=Loja.objects.create(codigo="9", nome="L9"),
            projeto=projeto,
            subprojeto=Subprojeto.objects.create(projeto=projeto, codigo="SX", nome="SX"),
            kit=Kit.objects.create(nome="kit evento"),
        )
        from cadastro.models import Categoria
        cat = Categoria.objects.create(nome="CatEv")
        ItemKit.objects.create(
            kit=chamado.kit,
            tipo=TipoEquipamento.objects.create(categoria=cat, nome="TEv"),
            equipamento=Equipamento.objects.create(codigo="EV", nome="Cabo", categoria=cat, tem_ativo=False),
            quantidade=1,
        )

        self.client.post(reverse("execucao:chamado_atualizar_itens", args=[chamado.id]), {})

        ev = ChamadoEventoStatus.objects.get(chamado=chamado)
        self.assertEqual((ev.de_status, ev.para_status, ev.usuario), ("EM_ABERTURA", "ABERTO", user))
