"""
Teste de aceitação do fluxo ENVIO ponta a ponta (Plano de Ação, Fase 0.0).

Percorre o fluxo pelas views, com um usuário comum do grupo `tecnico`
(sem superuser), usando as capabilities criadas pelo `setup_capabilities`:

    EM_ABERTURA → ABERTO → EM_EXECUCAO → AGUARDANDO_NF → AGUARDANDO_COLETA → FINALIZADO

Cada passo tem também a tentativa de pular o gate, que deve ser bloqueada.
Passos ainda não atendidos ficam `xfail(strict=True)` com a fase que os resolve:
quando a correção entra, o teste passa a passar e o `strict` obriga a remover o xfail.
"""

from __future__ import annotations

import pytest
from cadastro.models import Categoria, Equipamento, ItemKit, Kit, Loja, Projeto, Subprojeto, TipoEquipamento
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.messages import get_messages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from chamados.models import Chamado, EvidenciaChamado

PDF_MINIMO = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


class FluxoEnvioBase(TestCase):
    def setUp(self) -> None:
        call_command("setup_capabilities", stdout=open("/dev/null", "w"))

        User = get_user_model()
        self.tecnico = User.objects.create_user(username="tecnico1", password="x")
        self.tecnico.groups.add(Group.objects.get(name="tecnico"))
        self.assertFalse(self.tecnico.is_superuser)
        self.client.force_login(self.tecnico)

        self.loja = Loja.objects.create(codigo="0101", nome="Loja Aceitação")
        self.projeto = Projeto.objects.create(codigo="PA", nome="Projeto Aceitação")
        self.sub = Subprojeto.objects.create(projeto=self.projeto, codigo="SA", nome="Sub Aceitação")

        categoria = Categoria.objects.create(nome="Informática")
        tipo = TipoEquipamento.objects.create(categoria=categoria, nome="Balcão")
        micro = Equipamento.objects.create(
            codigo="MICRO", nome="Micro", categoria=categoria, tem_ativo=True, configuravel=False
        )
        mouse = Equipamento.objects.create(
            codigo="MOUSE", nome="Mouse", categoria=categoria, tem_ativo=False, configuravel=False
        )
        self.kit = Kit.objects.create(nome="Kit Aceitação")
        ItemKit.objects.create(kit=self.kit, tipo=tipo, equipamento=micro, quantidade=1)
        ItemKit.objects.create(kit=self.kit, tipo=tipo, equipamento=mouse, quantidade=2)

    # ---------------------------------------------------------------- utilitários
    def _url(self, nome: str, chamado: Chamado, **kw) -> str:
        return reverse(f"execucao:{nome}", kwargs={"chamado_id": chamado.id, **kw})

    def _status(self, chamado: Chamado) -> str:
        chamado.refresh_from_db()
        return chamado.status

    def _mensagens(self, resp) -> list[str]:
        return [str(m) for m in get_messages(resp.wsgi_request)]

    def _abrir_sessao(self, chamado: Chamado) -> None:
        resp = self.client.post(self._url("chamado_abrir", chamado))
        self.assertEqual(resp.status_code, 302)

    def _salvar_execucao(self, chamado: Chamado, bipar: bool = True, **extra) -> None:
        self._abrir_sessao(chamado)
        dados = {"contabilidade_numero": chamado.contabilidade_numero or "",
                 "nf_saida_numero": chamado.nf_saida_numero or ""}
        for item in chamado.itens.all() if bipar else []:
            if item.tem_ativo:
                dados[f"ativo_{item.id}"] = f"ATV{item.id:05d}"
                dados[f"serie_{item.id}"] = f"SN{item.id:05d}"
            else:
                dados[f"confirmado_{item.id}"] = "on"
        dados.update(extra)
        resp = self.client.post(self._url("chamado_salvar_execucao_ajax", chamado), dados)
        self.assertIn(resp.status_code, (200, 302))

    def _anexar(self, chamado: Chamado, tipo: str = EvidenciaChamado.Tipo.NF_SAIDA):
        arquivo = SimpleUploadedFile("nf.pdf", PDF_MINIMO, content_type="application/pdf")
        return self.client.post(
            self._url("chamado_adicionar_evidencia", chamado), {"tipo": tipo, "arquivo": arquivo}
        )

    # ---------------------------------------------------------------- passos
    def _ate_aberto(self) -> Chamado:
        resp = self.client.post(
            reverse("execucao:chamado_create_projeto"),
            {
                "loja": self.loja.id,
                "projeto": self.projeto.id,
                "subprojeto": self.sub.id,
                "kit": self.kit.id,
                "ticket_externo_sistema": "GLPI",
                "ticket_externo_id": "T-1",
            },
        )
        self.assertEqual(resp.status_code, 302)
        chamado = Chamado.objects.get(ticket_externo_id="T-1")
        self.assertEqual(chamado.status, Chamado.Status.EM_ABERTURA)

        self.client.post(self._url("chamado_atualizar_itens", chamado), {})
        self.assertEqual(self._status(chamado), Chamado.Status.ABERTO)
        return chamado

    def _ate_em_execucao(self) -> Chamado:
        chamado = self._ate_aberto()
        self._salvar_execucao(chamado)
        self.assertEqual(self._status(chamado), Chamado.Status.EM_EXECUCAO)
        return chamado

    def _ate_aguardando_nf(self) -> Chamado:
        chamado = self._ate_em_execucao()
        self.client.post(self._url("chamado_informar_contabil", chamado), {"contabilidade_numero": "CTB-1"})
        self.assertEqual(self._status(chamado), Chamado.Status.AGUARDANDO_NF)
        return chamado

    def _ate_aguardando_coleta(self) -> Chamado:
        chamado = self._ate_aguardando_nf()
        self._anexar(chamado)
        self.client.post(self._url("chamado_informar_nf_saida", chamado), {"nf_saida_numero": "123456"})
        self.assertEqual(self._status(chamado), Chamado.Status.AGUARDANDO_COLETA)
        return chamado


class TestFluxoEnvioPontaAPonta(FluxoEnvioBase):
    # ---- Etapa 01: abertura
    def test_passo1_abertura_vai_para_aberto(self) -> None:
        self._ate_aberto()

    # ---- Gate 1: ABERTO → EM_EXECUCAO
    def test_passo2_aberto_vai_para_em_execucao(self) -> None:
        self._ate_em_execucao()

    def test_passo2_pular_gate1_sem_itens_e_bloqueado(self) -> None:
        chamado = Chamado.objects.create(
            loja=self.loja, is_avulso=True, status=Chamado.Status.ABERTO, tipo=Chamado.Tipo.ENVIO
        )
        self._salvar_execucao(chamado)
        self.assertEqual(self._status(chamado), Chamado.Status.ABERTO)

    # ---- Gate 2: EM_EXECUCAO → AGUARDANDO_NF
    def test_passo3_pular_gates_informando_nf_no_salvar_e_bloqueado(self) -> None:
        chamado = self._ate_em_execucao()
        self._salvar_execucao(chamado, nf_saida_numero="999")
        self.assertEqual(self._status(chamado), Chamado.Status.EM_EXECUCAO)
        self.assertFalse(chamado.nf_saida_numero)

    def test_passo3_pular_gate2_com_item_pendente_e_bloqueado(self) -> None:
        chamado = self._ate_aberto()
        self._salvar_execucao(chamado, bipar=False)
        self.assertEqual(self._status(chamado), Chamado.Status.EM_EXECUCAO)
        resp = self.client.post(
            self._url("chamado_informar_contabil", chamado), {"contabilidade_numero": "CTB-1"}
        )
        self.assertEqual(self._status(chamado), Chamado.Status.EM_EXECUCAO)
        self.assertTrue(any("itens" in m for m in self._mensagens(resp)))

    def test_passo3_em_execucao_vai_para_aguardando_nf(self) -> None:
        self._ate_aguardando_nf()

    # ---- Gate 3: AGUARDANDO_NF → AGUARDANDO_COLETA
    def test_passo4_pular_gate3_sem_evidencia_e_bloqueado(self) -> None:
        chamado = self._ate_aguardando_nf()
        self.client.post(self._url("chamado_informar_nf_saida", chamado), {"nf_saida_numero": "123456"})
        self.assertEqual(self._status(chamado), Chamado.Status.AGUARDANDO_NF)

    def test_passo4_confirmar_coleta_antes_da_nf_e_bloqueado(self) -> None:
        chamado = self._ate_aguardando_nf()
        self.client.post(self._url("chamado_confirmar_coleta", chamado))
        chamado.refresh_from_db()
        self.assertIsNone(chamado.coleta_confirmada_em)

    def test_passo4_aguardando_nf_vai_para_aguardando_coleta(self) -> None:
        self._ate_aguardando_coleta()

    # ---- Gate 4 / finalização
    def test_passo5_finalizar_sem_coleta_e_bloqueado_com_pendencia(self) -> None:
        chamado = self._ate_aguardando_coleta()
        self._abrir_sessao(chamado)
        resp = self.client.post(
            self._url("chamado_finalizar", chamado), HTTP_X_REQUESTED_WITH="XMLHttpRequest"
        )
        self.assertEqual(resp.status_code, 400)
        codigos = [p["code"] for p in resp.json()["pendencias"]["coleta"]]
        self.assertEqual(codigos, ["COLETA_NAO_CONFIRMADA"])
        self.assertEqual(self._status(chamado), Chamado.Status.AGUARDANDO_COLETA)

    def test_passo5_aguardando_coleta_vai_para_finalizado(self) -> None:
        chamado = self._ate_aguardando_coleta()
        self.client.post(self._url("chamado_confirmar_coleta", chamado))
        chamado.refresh_from_db()
        self.assertIsNotNone(chamado.coleta_confirmada_em)

        self._abrir_sessao(chamado)
        resp = self.client.post(
            self._url("chamado_finalizar", chamado), HTTP_X_REQUESTED_WITH="XMLHttpRequest"
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        chamado.refresh_from_db()
        self.assertEqual(chamado.status, Chamado.Status.FINALIZADO)
        self.assertIsNotNone(chamado.finalizado_em)

    # ---- Imutabilidade após finalizar
    def test_passo6_finalizado_nao_aceita_evidencia_nova(self) -> None:
        chamado = self._ate_aguardando_coleta()
        self.client.post(self._url("chamado_confirmar_coleta", chamado))
        self._abrir_sessao(chamado)
        self.client.post(self._url("chamado_finalizar", chamado), HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        antes = chamado.evidencias.count()
        self._anexar(chamado)
        self.assertEqual(chamado.evidencias.count(), antes)

    # ---- Auditoria: toda transição gera evento (ADR-078)
    def test_passo7_cada_transicao_registra_evento_com_o_tecnico(self) -> None:
        chamado = self._ate_aguardando_coleta()
        self.client.post(self._url("chamado_confirmar_coleta", chamado))
        self._abrir_sessao(chamado)
        self.client.post(self._url("chamado_finalizar", chamado), HTTP_X_REQUESTED_WITH="XMLHttpRequest")

        S = Chamado.Status
        eventos = list(chamado.eventos_status.values_list("de_status", "para_status", "usuario"))
        self.assertEqual(
            eventos,
            [
                (S.EM_ABERTURA, S.ABERTO, self.tecnico.id),
                (S.ABERTO, S.EM_EXECUCAO, self.tecnico.id),
                (S.EM_EXECUCAO, S.AGUARDANDO_NF, self.tecnico.id),
                (S.AGUARDANDO_NF, S.AGUARDANDO_COLETA, self.tecnico.id),
                (S.AGUARDANDO_COLETA, S.FINALIZADO, self.tecnico.id),
            ],
        )


    # ---- D2: com DEC (sem NF) o fluxo segue sem Nº de NF
    @pytest.mark.xfail(strict=True, reason="Fase 2.4: confirmar coleta ainda exige Nº de NF")
    def test_fluxo_com_dec_sem_numero_de_nf(self) -> None:
        chamado = self._ate_aguardando_nf()
        self._anexar(chamado, EvidenciaChamado.Tipo.CARTA_CONTEUDO)
        self._salvar_execucao(chamado, contabilidade_numero="CTB-1")
        self.assertEqual(self._status(chamado), Chamado.Status.AGUARDANDO_COLETA)
        self.assertFalse(chamado.nf_saida_numero)

        self.client.post(self._url("chamado_confirmar_coleta", chamado))
        self._abrir_sessao(chamado)
        resp = self.client.post(
            self._url("chamado_finalizar", chamado), HTTP_X_REQUESTED_WITH="XMLHttpRequest"
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(self._status(chamado), Chamado.Status.FINALIZADO)
