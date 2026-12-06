# web/iam/tests/test_auditoria_adr079.py
"""ADR-079 — trilha de auditoria de ações (AuditoriaMiddleware)."""

from __future__ import annotations

from unittest import mock

from chamados.models import Chamado, EvidenciaChamado
from chamados.tests._base import WebAuthBaseTestCase, grant_cap
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse
from execucao.services.execution_session import create_active_session

from iam.models import AuditoriaAcao, UserCapability

R = AuditoriaAcao.Resultado


class AuditoriaBase(WebAuthBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.chamado = Chamado.objects.create(
            loja=self.loja,
            projeto=self.projeto,
            subprojeto=self.sub,
            kit=self.kit,
            status=Chamado.Status.EM_EXECUCAO,
        )
        AuditoriaAcao.objects.all()._raw_delete(AuditoriaAcao.objects.db)

    def ultima(self) -> AuditoriaAcao:
        return AuditoriaAcao.objects.order_by("-id").first()


class TestNegados(AuditoriaBase):
    def setUp(self) -> None:
        super().setUp()
        UserCapability.objects.filter(
            user=self.user, capability__code="execucao.chamado_editar"
        ).delete()

    def test_get_sem_capability_registra_negado_com_capability(self) -> None:
        resp = self.client.get(reverse("historico:loja", args=["L1"]))

        self.assertEqual(resp.status_code, 403)
        a = self.ultima()
        self.assertEqual(a.resultado, R.NEGADO)
        self.assertEqual(a.capability, "historico.visualizar")
        self.assertEqual(a.detalhe["motivo"], "capability")
        self.assertEqual((a.entidade, a.registro_id), ("cadastro.Loja", "L1"))
        self.assertEqual((a.usuario, a.metodo, a.status_http), (self.user, "GET", 403))
        self.assertEqual(a.acao, "historico:loja")

    def test_view_de_funcao_registra_capability(self) -> None:
        resp = self.client.post(
            reverse("execucao:chamado_abrir", args=[self.chamado.pk])
        )

        self.assertEqual(resp.status_code, 403)
        a = self.ultima()
        self.assertEqual(
            (a.capability, a.detalhe["motivo"]),
            ("execucao.chamado_editar", "capability"),
        )

    def test_view_que_responde_403_sem_excecao_registra_capability(self) -> None:
        resp = self.client.post(
            reverse("execucao:chamado_salvar_dados_fiscais", args=[self.chamado.pk])
        )

        self.assertEqual(resp.status_code, 403)
        a = self.ultima()
        self.assertEqual(
            (a.resultado, a.capability), (R.NEGADO, "execucao.chamado_editar")
        )
        self.assertEqual(a.detalhe["motivo"], "capability")

    def test_negacao_no_servico_registra_capability(self) -> None:
        outro = self.user.__class__.objects.create_user(username="outro", password="x")
        create_active_session(chamado=self.chamado, user=outro)

        resp = self.client.post(
            reverse("execucao:chamado_take_session", args=[self.chamado.pk])
        )

        self.assertEqual(resp.status_code, 403)
        self.assertEqual(self.ultima().capability, "execucao.sessao_tomar")

    def test_negacao_por_regra_de_negocio(self) -> None:
        grant_cap(self.user, "execucao.chamado_editar")
        item = self.chamado.itens.create(
            equipamento=self._equipamento(), tipo="PDV", quantidade=1, tem_ativo=True
        )

        resp = self.client.post(
            reverse("execucao:item_desfazer_configuracao", args=[item.pk])
        )

        self.assertEqual(resp.status_code, 403)  # sem sessão ativa
        a = self.ultima()
        self.assertEqual(a.detalhe["motivo"], "regra")
        self.assertEqual(
            (a.entidade, a.registro_id), ("chamados.InstalacaoItem", str(item.pk))
        )

    def _equipamento(self):
        from cadastro.models import Equipamento

        return Equipamento.objects.create(
            nome="Micro", categoria=self.categoria, tem_ativo=True
        )


class TestPermitidos(AuditoriaBase):
    def test_escrita_permitida_registra_entidade(self) -> None:
        resp = self.client.post(
            reverse("execucao:chamado_adicionar_evidencia", args=[self.chamado.pk]),
            {
                "tipo": EvidenciaChamado.Tipo.NF_SAIDA,
                "arquivo": SimpleUploadedFile("nf.pdf", b"%PDF-1.4"),
            },
        )

        self.assertEqual(resp.status_code, 302)
        a = self.ultima()
        self.assertEqual(a.resultado, R.PERMITIDO)
        self.assertEqual(a.capability, "execucao.evidencia.upload")
        self.assertEqual(
            (a.entidade, a.registro_id), ("chamados.Chamado", str(self.chamado.pk))
        )
        self.assertEqual(a.acao, "execucao:chamado_adicionar_evidencia")
        self.assertEqual(a.ip, "127.0.0.1")

    def test_leitura_permitida_nao_registra(self) -> None:
        grant_cap(self.user, "historico.visualizar")

        self.client.get(reverse("historico:loja", args=["L1"]))

        self.assertEqual(AuditoriaAcao.objects.count(), 0)

    def test_anonimo_redirecionado_ao_login_nao_registra(self) -> None:
        Client().post(reverse("execucao:chamado_cancelar", args=[self.chamado.pk]))

        self.assertEqual(AuditoriaAcao.objects.count(), 0)

    def test_metodo_nao_permitido_nao_e_acao(self) -> None:
        grant_cap(self.user, "historico.visualizar")

        resp = self.client.post(reverse("historico:loja", args=["L1"]))

        self.assertEqual(resp.status_code, 405)
        self.assertEqual(AuditoriaAcao.objects.count(), 0)

    def test_login_nao_e_auditado(self) -> None:
        Client().post(reverse("login"), {"username": "u1", "password": "x"})

        self.assertEqual(AuditoriaAcao.objects.count(), 0)

    def test_excecao_registra_erro(self) -> None:
        grant_cap(self.user, "execucao.chamado.cancelar")
        client = Client(raise_request_exception=False)
        client.force_login(self.user)

        with mock.patch(
            "chamados.views.cancelar_chamado", side_effect=RuntimeError("falhou")
        ):
            resp = client.post(
                reverse("execucao:chamado_cancelar", args=[self.chamado.pk]),
                {"motivo": "x"},
            )

        self.assertEqual(resp.status_code, 500)
        a = self.ultima()
        self.assertEqual(
            (a.resultado, a.detalhe.get("excecao")), (R.ERRO, "RuntimeError")
        )


class TestProtecao(AuditoriaBase):
    def test_registro_e_imutavel(self) -> None:
        self.client.get(reverse("historico:loja", args=["L1"]))
        a = self.ultima()

        a.acao = "alterado"
        with self.assertRaises(ValidationError):
            a.save()
        with self.assertRaises(ValidationError):
            a.delete()

    def test_falha_ao_gravar_nao_derruba_a_requisicao(self) -> None:
        with mock.patch.object(
            AuditoriaAcao.objects, "create", side_effect=RuntimeError
        ):
            resp = self.client.get(reverse("historico:loja", args=["L1"]))

        self.assertEqual(resp.status_code, 403)
