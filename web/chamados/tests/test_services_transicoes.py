"""ADR-078 (1.3): transicionar valida origem e gate, grava status e evento."""

from __future__ import annotations

from cadastro.models import Equipamento, ItemKit, Kit, TipoEquipamento
from django.contrib.auth import get_user_model
from django.utils import timezone

from chamados.models import Chamado, ChamadoEventoStatus
from chamados.services.transicoes import (
    ChamadoEncerrado,
    TransicaoBloqueada,
    TransicaoInvalida,
    garantir_editavel,
    pendencias_da_transicao,
    transicionar,
)
from chamados.tests._base import ChamadoBaseTestCase

S = Chamado.Status


class TestTransicionar(ChamadoBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.user = get_user_model().objects.create_user(username="op", password="x")
        tipo = TipoEquipamento.objects.create(categoria=self.categoria, nome="Balcão")
        mouse = Equipamento.objects.create(
            codigo="MOUSE", nome="Mouse", categoria=self.categoria, tem_ativo=False
        )
        self.kit = Kit.objects.create(nome="Kit transições")
        ItemKit.objects.create(kit=self.kit, tipo=tipo, equipamento=mouse, quantidade=1)

    def _chamado(self, status: str, **extra) -> Chamado:
        c = Chamado.objects.create(
            loja=self.loja, projeto=self.projeto, subprojeto=self.sub, kit=self.kit,
            status=status, ticket_externo_sistema="GLPI", ticket_externo_id=f"T-{status}", **extra,
        )
        c.gerar_itens_de_instalacao()
        return c

    def test_transicao_liberada_grava_status_e_evento(self) -> None:
        c = self._chamado(S.ABERTO)

        ev = transicionar(c, S.EM_EXECUCAO, self.user)

        c.refresh_from_db()
        self.assertEqual(c.status, S.EM_EXECUCAO)
        self.assertEqual((ev.de_status, ev.para_status, ev.usuario), (S.ABERTO, S.EM_EXECUCAO, self.user))

    def test_gate_bloqueado_levanta_com_pendencias_e_nao_muda_nada(self) -> None:
        c = self._chamado(S.EM_EXECUCAO)

        with self.assertRaises(TransicaoBloqueada) as ctx:
            transicionar(c, S.AGUARDANDO_NF, self.user)

        codes = {p.code for p in ctx.exception.pendencias}
        self.assertEqual(codes, {"ITENS_PENDENTES", "FISCAL_FALTA_CONTABIL"})
        c.refresh_from_db()
        self.assertEqual(c.status, S.EM_EXECUCAO)
        self.assertFalse(ChamadoEventoStatus.objects.exists())

    def test_pular_etapa_e_transicao_invalida(self) -> None:
        c = self._chamado(S.EM_EXECUCAO, contabilidade_numero="C", nf_saida_numero="1")
        with self.assertRaises(TransicaoInvalida):
            transicionar(c, S.AGUARDANDO_COLETA, self.user)

    def test_origem_vem_do_banco_e_nao_da_memoria(self) -> None:
        c = self._chamado(S.ABERTO)
        c.status = S.AGUARDANDO_NF  # memória adulterada
        with self.assertRaises(TransicaoInvalida):
            transicionar(c, S.AGUARDANDO_COLETA, self.user)

    def test_dados_em_memoria_contam_no_gate_e_sao_gravados(self) -> None:
        c = self._chamado(S.EM_EXECUCAO)
        c.itens.update(confirmado=True)
        c.contabilidade_numero = "CTB-9"  # ainda não salvo

        transicionar(c, S.AGUARDANDO_NF, self.user, campos=["contabilidade_numero"])

        c.refresh_from_db()
        self.assertEqual((c.status, c.contabilidade_numero), (S.AGUARDANDO_NF, "CTB-9"))

    def test_finalizar_grava_data(self) -> None:
        c = self._chamado(
            S.AGUARDANDO_COLETA, contabilidade_numero="C", nf_saida_numero="1",
            coleta_confirmada_em=timezone.now(),
        )
        c.itens.update(confirmado=True)

        transicionar(c, S.FINALIZADO, self.user)

        c.refresh_from_db()
        self.assertEqual(c.status, S.FINALIZADO)
        self.assertIsNotNone(c.finalizado_em)

    def test_envio_nao_finaliza_direto_da_execucao(self) -> None:
        c = self._chamado(S.EM_EXECUCAO)
        with self.assertRaises(TransicaoBloqueada) as ctx:
            transicionar(c, S.FINALIZADO, self.user)
        self.assertEqual([p.code for p in ctx.exception.pendencias], ["FLUXO_ENVIO_EXIGE_COLETA"])

    def test_cancelar_exige_motivo_e_grava_autoria(self) -> None:
        c = self._chamado(S.AGUARDANDO_NF)
        with self.assertRaises(TransicaoBloqueada):
            transicionar(c, S.CANCELADO, self.user, observacao=" ")

        ev = transicionar(c, S.CANCELADO, self.user, observacao="loja fechou")

        c.refresh_from_db()
        self.assertEqual((c.status, c.cancelado_por, c.motivo_cancelamento), (S.CANCELADO, self.user, "loja fechou"))
        self.assertEqual(ev.observacao, "loja fechou")

    def test_encerrado_nao_transiciona(self) -> None:
        for status in (S.FINALIZADO, S.CANCELADO):
            c = self._chamado(status)
            with self.assertRaises(ChamadoEncerrado):
                transicionar(c, S.CANCELADO, self.user, observacao="x")
            with self.assertRaises(ChamadoEncerrado):
                garantir_editavel(c)

    def test_garantir_editavel_aceita_chamado_em_andamento(self) -> None:
        garantir_editavel(self._chamado(S.AGUARDANDO_COLETA))

    def test_pendencias_da_transicao_nao_muda_estado(self) -> None:
        c = self._chamado(S.EM_EXECUCAO)
        pend = pendencias_da_transicao(c, S.AGUARDANDO_NF)
        self.assertTrue(pend)
        c.refresh_from_db()
        self.assertEqual(c.status, S.EM_EXECUCAO)
