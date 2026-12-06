"""ADR-078 (1.2): cada gate devolve as pendências da regra atual (lista vazia = liberado)."""

from __future__ import annotations

from cadastro.models import Equipamento, ItemKit, Kit, TipoEquipamento
from django.utils import timezone

from chamados.models import Chamado, EvidenciaChamado, StatusConfiguracao
from chamados.tests._base import anexar_evidencia
from chamados.services import gates
from chamados.tests._base import ChamadoBaseTestCase


def _codigos(pendencias) -> set[str]:
    return {p.code for p in pendencias}


class GatesBase(ChamadoBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        tipo = TipoEquipamento.objects.create(categoria=self.categoria, nome="Balcão")
        self.micro = Equipamento.objects.create(
            codigo="MICRO", nome="Micro", categoria=self.categoria, tem_ativo=True
        )
        self.mouse = Equipamento.objects.create(
            codigo="MOUSE", nome="Mouse", categoria=self.categoria, tem_ativo=False
        )
        self.kit = Kit.objects.create(nome="Kit gates")
        ItemKit.objects.create(kit=self.kit, tipo=tipo, equipamento=self.micro, quantidade=1)
        ItemKit.objects.create(kit=self.kit, tipo=tipo, equipamento=self.mouse, quantidade=2)
        self.chamado = Chamado.objects.create(
            loja=self.loja,
            projeto=self.projeto,
            subprojeto=self.sub,
            kit=self.kit,
            status=Chamado.Status.EM_EXECUCAO,
            ticket_externo_sistema="GLPI",
            ticket_externo_id="T-1",
        )
        self.chamado.gerar_itens_de_instalacao()

    def _itens_ok(self) -> None:
        for item in self.chamado.itens.all():
            if item.tem_ativo:
                item.ativo, item.numero_serie = "ATV1", "SN1"
            else:
                item.confirmado = True
            item.save()


class TestGateAbertura(GatesBase):
    def test_sem_itens_configuraveis_libera(self) -> None:
        self.assertEqual(gates.gate_abertura(self.chamado), [])


class TestGate1(GatesBase):
    def test_com_itens_libera(self) -> None:
        self.assertEqual(gates.gate_1(self.chamado), [])

    def test_sem_itens_bloqueia(self) -> None:
        # Fase 2.1 (§5.2): o Chamado precisa de ao menos 1 item para entrar em execução
        self.chamado.kit = None
        self.chamado.itens.all().delete()
        self.assertEqual(_codigos(gates.gate_1(self.chamado)), {"CHAMADO_SEM_ITENS"})


class TestGate2(GatesBase):
    def test_itens_pendentes_e_sem_contabil(self) -> None:
        self.assertEqual(
            _codigos(gates.gate_2(self.chamado)),
            {"ITENS_PENDENTES", "FISCAL_FALTA_CONTABIL"},
        )

    def test_itens_ok_sem_contabil(self) -> None:
        self._itens_ok()
        self.assertEqual(_codigos(gates.gate_2(self.chamado)), {"FISCAL_FALTA_CONTABIL"})

    def test_itens_ok_com_contabil_libera(self) -> None:
        self._itens_ok()
        self.chamado.contabilidade_numero = "CTB"
        self.assertEqual(gates.gate_2(self.chamado), [])

    def test_item_que_exige_configuracao_e_nao_esta_configurado_bloqueia(self) -> None:
        # Fase 2.2 (§6.1)
        self._itens_ok()
        self.chamado.contabilidade_numero = "CTB"
        item = self.chamado.itens.filter(tem_ativo=True).get()
        item.deve_configurar = True
        item.equipamento_configuravel = True
        item.save()
        pend = gates.gate_2(self.chamado)
        self.assertEqual(_codigos(pend), {"ITEM_NAO_CONFIGURADO"})
        self.assertEqual(pend[0].item_id, item.id)

        item.status_configuracao = StatusConfiguracao.CONFIGURADO
        item.save()
        self.assertEqual(gates.gate_2(self.chamado), [])

    def test_item_marcado_mas_equipamento_nao_configuravel_nao_bloqueia(self) -> None:
        self._itens_ok()
        self.chamado.contabilidade_numero = "CTB"
        self.chamado.itens.filter(tem_ativo=True).update(deve_configurar=True, equipamento_configuravel=False)
        self.assertEqual(gates.gate_2(self.chamado), [])

    def test_sem_ticket_externo_bloqueia(self) -> None:
        # Fase 2.2: C.EQUIPAMENTO (ticket externo) preenchido
        self._itens_ok()
        self.chamado.contabilidade_numero = "CTB"
        self.chamado.ticket_externo_id = " "
        self.assertEqual(_codigos(gates.gate_2(self.chamado)), {"TICKET_EXTERNO_AUSENTE"})

    def test_mac_vazio_nao_bloqueia(self) -> None:
        self._itens_ok()
        self.chamado.contabilidade_numero = "CTB"
        self.chamado.itens.filter(tem_ativo=True).update(mac="")
        self.assertEqual(gates.gate_2(self.chamado), [])

    def test_retorno_nao_passa(self) -> None:
        self.chamado.tipo = Chamado.Tipo.RETORNO
        self.assertEqual(_codigos(gates.gate_2(self.chamado)), {"TIPO_NAO_ENVIO"})


class TestGate3(GatesBase):
    """Fase 2.3 (§8.1, D2/D3): Chamado NF (contábil) + evidência; Nº NF só quando a evidência é NF."""

    def _anexar(self, tipo: str) -> None:
        anexar_evidencia(self.chamado, tipo)

    def test_sem_contabil_sem_nf_sem_evidencia(self) -> None:
        self.assertEqual(
            _codigos(gates.gate_3(self.chamado)),
            {"FISCAL_FALTA_CONTABIL", "EVIDENCIA_OBRIGATORIA"},
        )

    def test_nf_informada_sem_pdf_bloqueia(self) -> None:
        self.chamado.contabilidade_numero = "CTB"
        self.chamado.nf_saida_numero = "123"
        self.assertEqual(_codigos(gates.gate_3(self.chamado)), {"EVIDENCIA_NF_OBRIGATORIA"})

    def test_nf_informada_com_pdf_libera(self) -> None:
        self.chamado.contabilidade_numero = "CTB"
        self.chamado.nf_saida_numero = "123"
        self._anexar(EvidenciaChamado.Tipo.NF_SAIDA)
        self.assertEqual(gates.gate_3(self.chamado), [])

    def test_pdf_da_nf_sem_numero_bloqueia(self) -> None:
        self.chamado.contabilidade_numero = "CTB"
        self._anexar(EvidenciaChamado.Tipo.NF_SAIDA)
        self.assertEqual(_codigos(gates.gate_3(self.chamado)), {"FISCAL_FALTA_NF_SAIDA"})

    def test_dec_sem_numero_de_nf_libera(self) -> None:
        # D2: com DEC (sem NF), o Nº da NF não é exigido
        self.chamado.contabilidade_numero = "CTB"
        self._anexar(EvidenciaChamado.Tipo.CARTA_CONTEUDO)
        self.assertEqual(gates.gate_3(self.chamado), [])

    def test_outro_tipo_de_evidencia_nao_conta(self) -> None:
        self.chamado.contabilidade_numero = "CTB"
        self._anexar(EvidenciaChamado.Tipo.OUTRO)
        self.assertEqual(_codigos(gates.gate_3(self.chamado)), {"EVIDENCIA_OBRIGATORIA"})


class TestGateFinalizacao(GatesBase):
    def _pronto(self) -> None:
        self._itens_ok()
        self.chamado.contabilidade_numero = "CTB"
        self.chamado.nf_saida_numero = "123"
        self.chamado.coleta_confirmada_em = timezone.now()

    def test_com_dec_e_sem_numero_de_nf_libera(self) -> None:
        # D2: a finalização acompanha o Gate 3
        self._pronto()
        self.chamado.nf_saida_numero = None
        anexar_evidencia(self.chamado, EvidenciaChamado.Tipo.CARTA_CONTEUDO)
        self.assertEqual(gates.gate_finalizacao(self.chamado), [])

    def test_pronto_libera(self) -> None:
        self._pronto()
        self.assertEqual(gates.gate_finalizacao(self.chamado), [])
        self.assertIs(gates.gate_4, gates.gate_finalizacao)

    def test_sem_coleta(self) -> None:
        self._pronto()
        self.chamado.coleta_confirmada_em = None
        self.assertEqual(_codigos(gates.gate_finalizacao(self.chamado)), {"COLETA_NAO_CONFIRMADA"})

    def test_sem_itens(self) -> None:
        self._pronto()
        self.chamado.kit = None  # sem kit, nada é regenerado
        self.chamado.itens.all().delete()
        self.assertIn("CHAMADO_SEM_ITENS", _codigos(gates.gate_finalizacao(self.chamado)))

    def test_item_configuravel_exige_status_e_ip(self) -> None:
        self._pronto()
        item = self.chamado.itens.filter(tem_ativo=True).get()
        item.deve_configurar = True
        item.equipamento_configuravel = True
        item.save()
        self.assertEqual(
            _codigos(gates.gate_finalizacao(self.chamado)),
            {"ITEM_NAO_CONFIGURADO", "ITEM_SEM_IP"},
        )

        item.status_configuracao = StatusConfiguracao.CONFIGURADO
        item.ip = "10.0.0.10"
        item.save()
        self.assertEqual(gates.gate_finalizacao(self.chamado), [])

    def test_pendencia_de_item_usa_nome_do_snapshot(self) -> None:
        # ADR-064
        self._pronto()
        self.micro.nome = "MicroComputador"
        self.micro.save()
        item = self.chamado.itens.filter(tem_ativo=True).get()
        item.ativo = ""
        item.save()
        pend = [p for p in gates.gate_finalizacao(self.chamado) if p.code == "ITEM_FALTA_ATIVO"]
        self.assertEqual(pend[0].equipamento, "Micro")


class TestGateCancelamento(GatesBase):
    def test_exige_motivo(self) -> None:
        self.assertEqual(
            _codigos(gates.gate_cancelamento(self.chamado, "  ")), {"CANCELAMENTO_SEM_MOTIVO"}
        )
        self.assertEqual(gates.gate_cancelamento(self.chamado, "loja fechou"), [])
