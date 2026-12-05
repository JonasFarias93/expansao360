"""
ADR-071 — Bloco B: gate de rede na abertura do Chamado (service de domínio em `chamados`).

Critério: só VALIDO libera. Exceção: REGRA_INEXISTENTE com motivo
SEM_REGRA_PARA_CAMPO (a regra deixa o campo vazio de propósito).
Escopo: itens com configuração marcada (deve_configurar) de equipamento configurável.
"""

from __future__ import annotations

import pytest
from django.test import override_settings

from cadastro.models import Equipamento, Loja
from chamados.models import Chamado, InstalacaoItem
from chamados.tests._base import ChamadoBaseTestCase
from chamados.tests._rede import (
    REDE_EST3_OK,
    REDE_PERIF_OK,
    REDE_SRV_OK,
    REGRAS_EXEMPLO,
    criar_loja_segmentada,
)


def _gate(chamado):
    from chamados.services.validacao_rede_abertura import validar_rede_abertura

    return validar_rede_abertura(chamado)


@override_settings(REDES_REGRAS_ARQUIVO=REGRAS_EXEMPLO)
class GateRedeBase(ChamadoBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.loja_rede = criar_loja_segmentada()
        self.eq = Equipamento.objects.create(
            nome="Micro", categoria=self.categoria, tem_ativo=True, configuravel=True
        )
        self.chamado = Chamado.objects.create(
            loja=self.loja_rede,
            projeto=self.projeto,
            subprojeto=self.sub,
            status=Chamado.Status.EM_ABERTURA,
        )

    def _item(
        self, chave: str = "SRV", *, deve_configurar: bool = True, **rede
    ) -> InstalacaoItem:
        rede = dict(rede)
        ip = rede.pop("ip", "") or None
        return InstalacaoItem.objects.create(
            chamado=self.chamado,
            equipamento=self.eq,
            tipo="Tipo Exemplo",
            quantidade=1,
            tem_ativo=True,
            deve_configurar=deve_configurar,
            chave_item_rede=chave,
            ip=ip,
            numero_logico=rede.get("numero_logico"),
            mascara=rede.get("mascara", ""),
            gateway=rede.get("gateway", ""),
            hostname=rede.get("hostname", ""),
        )


class TestEscopo(GateRedeBase):
    def test_quando_item_sem_configuracao_marcada_entao_nao_e_validado(self) -> None:
        self._item("SRV", deve_configurar=False)

        resultado = _gate(self.chamado)

        self.assertTrue(resultado.liberado)
        self.assertEqual(resultado.bloqueios, ())

    def test_quando_equipamento_nao_configuravel_entao_item_nao_e_validado(
        self,
    ) -> None:
        item = self._item("SRV")
        item.equipamento_configuravel = False
        item.save(update_fields=["equipamento_configuravel"])

        resultado = _gate(self.chamado)

        self.assertTrue(resultado.liberado)

    @override_settings(REDES_REGRAS_ARQUIVO="")
    def test_quando_nenhum_item_configuravel_entao_libera_mesmo_sem_arquivo_de_regras(
        self,
    ) -> None:
        self._item("SRV", deve_configurar=False)

        self.assertTrue(_gate(self.chamado).liberado)


class TestLibera(GateRedeBase):
    def test_quando_todos_os_campos_validos_entao_libera(self) -> None:
        self._item("SRV", **REDE_SRV_OK)
        self._item("EST", **REDE_EST3_OK)

        resultado = _gate(self.chamado)

        self.assertTrue(resultado.liberado)
        self.assertEqual(resultado.bloqueios, ())

    def test_quando_regra_deixa_campo_vazio_de_proposito_entao_libera(self) -> None:
        # PERIF não tem hostname na regra → HOSTNAME: REGRA_INEXISTENTE / SEM_REGRA_PARA_CAMPO
        self._item("PERIF", **REDE_PERIF_OK)

        self.assertTrue(_gate(self.chamado).liberado)

    def test_quando_item_fixo_na_segunda_instancia_entao_valida_pela_linha_da_instancia(
        self,
    ) -> None:
        self._item(
            "SRV",
            numero_logico=2,
            ip="10.100.1.6",
            mascara=REDE_SRV_OK["mascara"],
            gateway=REDE_SRV_OK["gateway"],
            hostname="SRV02",
        )

        self.assertTrue(_gate(self.chamado).liberado)


class TestBloqueiaPorCampo(GateRedeBase):
    def test_quando_ip_divergente_entao_bloqueia_com_detalhe_do_campo(self) -> None:
        item = self._item("SRV", **{**REDE_SRV_OK, "ip": "10.100.1.7"})

        resultado = _gate(self.chamado)

        self.assertFalse(resultado.liberado)
        self.assertEqual(len(resultado.bloqueios), 1)
        bloqueio = resultado.bloqueios[0]
        self.assertEqual(bloqueio.item_id, item.id)
        self.assertEqual(bloqueio.campo, "IP")
        self.assertEqual(bloqueio.informado, "10.100.1.7")
        self.assertEqual(bloqueio.esperado, "10.100.1.5")
        self.assertEqual(bloqueio.motivo, "IP_DIVERGENTE")
        self.assertIn("END-001", bloqueio.regra)

    def test_quando_aviso_de_digitacao_entao_bloqueia(self) -> None:
        self._item("SRV", **{**REDE_SRV_OK, "ip": "10.100.1.55"})

        resultado = _gate(self.chamado)

        self.assertFalse(resultado.liberado)
        self.assertEqual([b.motivo for b in resultado.bloqueios], ["TYPO_WARNING"])

    def test_quando_varios_campos_errados_entao_lista_um_bloqueio_por_campo(
        self,
    ) -> None:
        self._item(
            "SRV",
            ip="10.100.1.5",
            mascara="255.255.255.0",
            gateway="10.100.1.1",
            hostname="X",
        )

        campos = [b.campo for b in _gate(self.chamado).bloqueios]

        self.assertEqual(campos, ["MASCARA", "GATEWAY", "HOSTNAME"])

    def test_quando_campo_nao_informado_entao_bloqueia(self) -> None:
        self._item("SRV", **{**REDE_SRV_OK, "gateway": ""})

        bloqueios = _gate(self.chamado).bloqueios

        self.assertEqual(
            [(b.campo, b.motivo) for b in bloqueios],
            [("GATEWAY", "CAMPO_NAO_INFORMADO")],
        )

    def test_quando_item_numerado_sem_numero_entao_bloqueia(self) -> None:
        dados = {**REDE_EST3_OK, "numero_logico": None}
        self._item("EST", **dados)

        motivos = {b.motivo for b in _gate(self.chamado).bloqueios}

        self.assertEqual(motivos, {"NUMERO_LOGICO_AUSENTE"})


class TestBloqueiaPorItem(GateRedeBase):
    """Motivos que valem para o item inteiro geram um único bloqueio (campo vazio)."""

    def test_quando_tipo_sem_chave_entao_bloqueia(self) -> None:
        self._item("", **REDE_SRV_OK)

        bloqueios = _gate(self.chamado).bloqueios

        self.assertEqual(
            [(b.campo, b.motivo) for b in bloqueios], [("", "TIPO_SEM_CHAVE_REDE")]
        )

    @pytest.mark.xfail(strict=True, reason="ADR-075 bloco 3 ainda não aplicado")
    def test_quando_loja_padrao_entao_bloqueia(self) -> None:
        self.loja_rede.segmentacao = Loja.Segmentacao.PADRAO
        self.loja_rede.save()
        self._item("SRV", **REDE_SRV_OK)

        bloqueios = _gate(self.chamado).bloqueios

        self.assertEqual(
            [(b.campo, b.motivo) for b in bloqueios],
            [("", "SEGMENTACAO_NAO_ESCOLHIDA")],
        )

    def test_quando_chave_sem_regra_no_perfil_entao_bloqueia(self) -> None:
        self._item("INEXISTENTE", **REDE_SRV_OK)

        bloqueios = _gate(self.chamado).bloqueios

        self.assertEqual([(b.campo, b.motivo) for b in bloqueios], [("", "SEM_REGRA")])

    def test_quando_regra_pendente_entao_bloqueia_citando_a_pendencia(self) -> None:
        self._item(
            "PEND",
            ip="10.100.1.90",
            mascara="255.255.255.224",
            gateway="10.100.1.94",
            hostname="PEND01",
            numero_logico=1,
        )

        bloqueios = _gate(self.chamado).bloqueios

        self.assertEqual(
            [(b.campo, b.motivo) for b in bloqueios], [("", "REGRA_PENDENTE")]
        )
        self.assertIn("PEN-001", bloqueios[0].mensagem)

    def test_quando_loja_sem_rede_base_entao_bloqueia(self) -> None:
        self.loja_rede.hist = ""
        self.loja_rede.save()
        self._item("SRV", **REDE_SRV_OK)

        motivos = {b.motivo for b in _gate(self.chamado).bloqueios}

        self.assertIn("REDE_BASE_NAO_DEFINIDA", motivos)


class TestArquivoDeRegras(GateRedeBase):
    @override_settings(REDES_REGRAS_ARQUIVO="")
    def test_quando_arquivo_nao_configurado_entao_bloqueia_item_configuravel(
        self,
    ) -> None:
        self._item("SRV", **REDE_SRV_OK)

        bloqueios = _gate(self.chamado).bloqueios

        self.assertEqual(
            [(b.campo, b.motivo) for b in bloqueios],
            [("", "REGRAS_REDE_INDISPONIVEIS")],
        )

    @override_settings(REDES_REGRAS_ARQUIVO="/caminho/que/nao/existe.json")
    def test_quando_arquivo_nao_encontrado_entao_bloqueia_sem_erro(self) -> None:
        self._item("SRV", **REDE_SRV_OK)

        resultado = _gate(self.chamado)

        self.assertFalse(resultado.liberado)
        self.assertEqual(
            {b.motivo for b in resultado.bloqueios}, {"REGRAS_REDE_INDISPONIVEIS"}
        )


class TestMensagens(GateRedeBase):
    def test_quando_bloqueia_entao_mensagem_usa_nome_do_snapshot_e_tipo(self) -> None:
        self._item("SRV", **{**REDE_SRV_OK, "ip": "10.100.1.7"})

        mensagens = _gate(self.chamado).mensagens()

        self.assertEqual(len(mensagens), 1)
        self.assertIn("Micro — Tipo Exemplo", mensagens[0])
        self.assertIn("10.100.1.7", mensagens[0])
        self.assertIn("10.100.1.5", mensagens[0])


class TestDuplicidadeNoChamado(GateRedeBase):
    """Dois itens do mesmo Chamado não podem usar o mesmo IP nem o mesmo hostname."""

    def test_quando_dois_itens_com_mesmo_ip_entao_bloqueia_os_dois(self) -> None:
        a = self._item("SRV", **REDE_SRV_OK)
        b = self._item("SRV", **REDE_SRV_OK)

        bloqueios = [
            x for x in _gate(self.chamado).bloqueios if x.motivo == "IP_DUPLICADO"
        ]

        self.assertEqual(sorted(x.item_id for x in bloqueios), sorted([a.id, b.id]))
        self.assertTrue(all(x.campo == "IP" for x in bloqueios))

    def test_quando_dois_itens_com_mesmo_hostname_entao_bloqueia(self) -> None:
        self._item("EST", **REDE_EST3_OK)
        self._item("EST", **{**REDE_EST3_OK, "ip": "10.100.1.13"})

        motivos = {b.motivo for b in _gate(self.chamado).bloqueios}

        self.assertIn("HOSTNAME_DUPLICADO", motivos)

    def test_quando_itens_com_numeros_diferentes_entao_nao_acusa_duplicidade(
        self,
    ) -> None:
        self._item("EST", **REDE_EST3_OK)
        self._item(
            "EST",
            numero_logico=4,
            ip="10.100.1.13",
            mascara=REDE_EST3_OK["mascara"],
            gateway=REDE_EST3_OK["gateway"],
            hostname="EST04",
        )

        self.assertTrue(_gate(self.chamado).liberado)

    def test_quando_item_fora_do_escopo_repete_ip_entao_nao_acusa_duplicidade(
        self,
    ) -> None:
        self._item("SRV", **REDE_SRV_OK)
        self._item("SRV", deve_configurar=False, **REDE_SRV_OK)

        self.assertTrue(_gate(self.chamado).liberado)


class TestRotuloDoItem(GateRedeBase):
    def test_quando_item_tem_numero_entao_mensagem_identifica_o_numero(self) -> None:
        self._item("EST", **{**REDE_EST3_OK, "hostname": "EST09"})

        mensagens = _gate(self.chamado).mensagens()

        self.assertIn("Micro — Tipo Exemplo nº 3", mensagens[0])
