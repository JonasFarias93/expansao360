"""
Fase 0.7: Chamado CANCELADO (e FINALIZADO) não aceita edição em nenhuma view de escrita.
"""

from __future__ import annotations

from cadastro.models import Equipamento, TipoEquipamento
from django.urls import reverse
from django.utils import timezone

from chamados.models import Chamado, InstalacaoItem, StatusConfiguracao
from chamados.tests._base import WebAuthBaseTestCase, grant_cap
from execucao.models import ExecutionSession


class _Base(WebAuthBaseTestCase):
    __test__ = False
    status_encerrado = Chamado.Status.CANCELADO

    def setUp(self) -> None:
        super().setUp()
        for cap in (
            "execucao.chamado.editar_referencias",
            "execucao.chamado.confirmar_coleta",
        ):
            grant_cap(self.user, cap)

        tipo = TipoEquipamento.objects.create(categoria=self.categoria, nome="Balcão")
        self.eq = Equipamento.objects.create(
            codigo="MICRO", nome="Micro", categoria=self.categoria, tem_ativo=True, configuravel=True
        )
        self.chamado = Chamado.objects.create(
            loja=self.loja,
            projeto=self.projeto,
            subprojeto=self.sub,
            kit=self.kit,
            status=self.status_encerrado,
            contabilidade_numero="CTB-X",
            nf_saida_numero="111",
        )
        self.item = InstalacaoItem.objects.create(
            chamado=self.chamado,
            equipamento=self.eq,
            tipo=str(tipo),
            quantidade=1,
            tem_ativo=True,
            deve_configurar=True,
            equipamento_configuravel=True,
            ativo="ATV-ORIG",
            numero_serie="SN-ORIG",
        )
        # sessão criada direto (como se tivesse ficado aberta de antes do encerramento)
        ExecutionSession.objects.create(chamado=self.chamado, usuario=self.user)

    def _url(self, nome: str, **kw) -> str:
        return reverse(f"execucao:{nome}", kwargs=kw)

    def _assert_inalterado(self) -> None:
        self.chamado.refresh_from_db()
        self.item.refresh_from_db()
        self.assertEqual(self.chamado.status, self.status_encerrado)
        self.assertEqual(self.chamado.contabilidade_numero, "CTB-X")
        self.assertEqual(self.chamado.nf_saida_numero, "111")
        self.assertIsNone(self.chamado.coleta_confirmada_em)
        self.assertEqual(self.item.ativo, "ATV-ORIG")
        self.assertEqual(self.item.status_configuracao, StatusConfiguracao.AGUARDANDO)

    # ---------------------------------------------------------------- views
    def test_informar_contabil(self) -> None:
        self.client.post(
            self._url("chamado_informar_contabil", chamado_id=self.chamado.id),
            {"contabilidade_numero": "OUTRO"},
        )
        self._assert_inalterado()

    def test_informar_nf_saida(self) -> None:
        self.client.post(
            self._url("chamado_informar_nf_saida", chamado_id=self.chamado.id),
            {"nf_saida_numero": "222"},
        )
        self._assert_inalterado()

    def test_confirmar_coleta(self) -> None:
        self.client.post(self._url("chamado_confirmar_coleta", chamado_id=self.chamado.id))
        self._assert_inalterado()

    def test_atualizar_itens(self) -> None:
        self.client.post(
            self._url("chamado_atualizar_itens", chamado_id=self.chamado.id),
            {f"ativo_{self.item.id}": "ATV-NOVO", f"serie_{self.item.id}": "SN-NOVO"},
        )
        self._assert_inalterado()

    def test_salvar_execucao(self) -> None:
        self.client.post(
            self._url("chamado_salvar_execucao_ajax", chamado_id=self.chamado.id),
            {
                f"ativo_{self.item.id}": "ATV-NOVO",
                "contabilidade_numero": "OUTRO",
                "nf_saida_numero": "222",
            },
        )
        self._assert_inalterado()

    def test_salvar_dados_fiscais(self) -> None:
        self.client.post(
            self._url("chamado_salvar_dados_fiscais", chamado_id=self.chamado.id),
            {"contabilidade_numero": "OUTRO", "nf_saida_numero": "222"},
        )
        self._assert_inalterado()

    def test_alterar_status_configuracao(self) -> None:
        self.client.post(
            self._url(
                "item_set_status_configuracao", chamado_id=self.chamado.id, item_id=self.item.id
            ),
            {"status": StatusConfiguracao.EM_CONFIGURACAO},
        )
        self._assert_inalterado()

    def test_marcar_configurado(self) -> None:
        self.client.post(self._url("item_configurar", item_id=self.item.id))
        self._assert_inalterado()

    def test_desfazer_configuracao(self) -> None:
        self.item.status_configuracao = StatusConfiguracao.CONFIGURADO
        self.item.configurado_em = timezone.now()
        self.item.save(update_fields=["status_configuracao", "configurado_em"])

        self.client.post(
            self._url("item_desfazer_configuracao", item_id=self.item.id), {"motivo": "teste"}
        )

        self.item.refresh_from_db()
        self.assertEqual(self.item.status_configuracao, StatusConfiguracao.CONFIGURADO)

    def test_finalizar(self) -> None:
        # tudo pronto para finalizar: só o encerramento deve impedir
        self.chamado.coleta_confirmada_em = timezone.now()
        self.chamado.save(update_fields=["coleta_confirmada_em"])
        self.item.status_configuracao = StatusConfiguracao.CONFIGURADO
        self.item.save(update_fields=["status_configuracao"])

        self.client.post(
            self._url("chamado_finalizar", chamado_id=self.chamado.id),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

        self.chamado.refresh_from_db()
        self.assertEqual(self.chamado.status, self.status_encerrado)

    def test_abrir_sessao(self) -> None:
        ExecutionSession.objects.filter(chamado=self.chamado).delete()

        self.client.post(self._url("chamado_abrir", chamado_id=self.chamado.id))

        self.assertFalse(ExecutionSession.objects.filter(chamado=self.chamado).exists())


class TestChamadoCanceladoBloqueiaEdicao(_Base):
    __test__ = True
    status_encerrado = Chamado.Status.CANCELADO


class TestChamadoFinalizadoBloqueiaEdicao(_Base):
    __test__ = True
    status_encerrado = Chamado.Status.FINALIZADO
