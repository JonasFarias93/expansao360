"""
ADR-076 — Coleta de MAC de ativos com IP manual (NAC): regras de domínio em `chamados/`.
"""

from __future__ import annotations

import pytest

from cadastro.models import Equipamento
from chamados.models import Chamado, InstalacaoItem
from chamados.tests._base import ChamadoBaseTestCase

PENDENTE = pytest.mark.xfail(
    strict=True, reason="ADR-076: serviço de MAC ainda não existe"
)


def _svc():
    from chamados.services import mac_ativo

    return mac_ativo


class MacBase(ChamadoBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.micro = Equipamento.objects.create(
            nome="Micro", categoria=self.categoria, tem_ativo=True, configuravel=True
        )

    def _chamado(self) -> Chamado:
        return Chamado.objects.create(
            loja=self.loja,
            projeto=self.projeto,
            subprojeto=self.sub,
            status=Chamado.Status.EM_EXECUCAO,
        )

    def _item(
        self,
        chamado=None,
        *,
        chave="PDV",
        deve_configurar=True,
        tem_ativo=True,
        ativo="",
        **extra,
    ) -> InstalacaoItem:
        return InstalacaoItem.objects.create(
            chamado=chamado or self._chamado(),
            equipamento=self.micro,
            tipo="PDV",
            quantidade=1,
            tem_ativo=tem_ativo,
            deve_configurar=deve_configurar,
            chave_item_rede=chave,
            ativo=ativo,
            **extra,
        )


class TestNormalizarMac(MacBase):
    @PENDENTE
    def test_quando_formatos_validos_entao_normaliza_para_dois_pontos_maiusculo(
        self,
    ) -> None:
        for entrada in (
            "aa:bb:cc:dd:ee:ff",
            "AA-BB-CC-DD-EE-FF",
            "aabb.ccdd.eeff",
            "AABBCCDDEEFF",
            " aa:bb:cc:dd:ee:ff ",
        ):
            self.assertEqual(
                _svc().normalizar_mac(entrada), "AA:BB:CC:DD:EE:FF", entrada
            )

    @PENDENTE
    def test_quando_vazio_entao_vazio(self) -> None:
        self.assertEqual(_svc().normalizar_mac(""), "")
        self.assertEqual(_svc().normalizar_mac(None), "")

    @PENDENTE
    def test_quando_invalido_entao_erro(self) -> None:
        for entrada in (
            "AA:BB:CC:DD:EE",
            "GG:BB:CC:DD:EE:FF",
            "AABBCCDDEEFF00",
            "nao-e-mac",
        ):
            with self.assertRaises(_svc().MacInvalido, msg=entrada):
                _svc().normalizar_mac(entrada)


class TestQuandoColetaMac(MacBase):
    @PENDENTE
    def test_quando_rastreavel_configurado_com_regra_de_rede_entao_coleta(self) -> None:
        self.assertTrue(_svc().item_coleta_mac(self._item()))

    @PENDENTE
    def test_quando_sem_regra_de_rede_ou_sem_configuracao_ou_contavel_entao_nao_coleta(
        self,
    ) -> None:
        svc = _svc()
        self.assertFalse(svc.item_coleta_mac(self._item(chave="")))
        self.assertFalse(svc.item_coleta_mac(self._item(deve_configurar=False)))
        self.assertFalse(svc.item_coleta_mac(self._item(tem_ativo=False)))
        item = self._item()
        item.equipamento_configuravel = False
        self.assertFalse(svc.item_coleta_mac(item))


class TestMacRegistrado(MacBase):
    @PENDENTE
    def test_quando_mesmo_ativo_em_outro_chamado_entao_retorna_o_mais_recente(
        self,
    ) -> None:
        self._item(ativo="ATV-1", mac="AA:AA:AA:AA:AA:01")
        recente = self._item(ativo="atv-1 ", mac="AA:AA:AA:AA:AA:02")
        atual = self._item(ativo="ATV-1")

        anterior = _svc().mac_registrado(atual)

        self.assertEqual(anterior.pk, recente.pk)
        self.assertEqual(anterior.mac, "AA:AA:AA:AA:AA:02")

    @PENDENTE
    def test_quando_ativo_sem_mac_anterior_entao_none(self) -> None:
        self._item(ativo="ATV-1")
        self.assertIsNone(_svc().mac_registrado(self._item(ativo="ATV-1")))
        self.assertIsNone(_svc().mac_registrado(self._item(ativo="")))


class TestPrepararDadosAtivo(MacBase):
    @PENDENTE
    def test_quando_informa_mac_valido_entao_grava_normalizado(self) -> None:
        item = self._item()

        erros = _svc().preparar_dados_ativo(
            item, ativo="ATV-1", serie="SN-1", mac="aa-bb-cc-dd-ee-ff"
        )

        self.assertEqual(erros, [])
        self.assertEqual(
            (item.ativo, item.numero_serie, item.mac),
            ("ATV-1", "SN-1", "AA:BB:CC:DD:EE:FF"),
        )

    @PENDENTE
    def test_quando_mac_em_branco_entao_aceita(self) -> None:
        item = self._item(ativo="ATV-1")

        self.assertEqual(_svc().preparar_dados_ativo(item, mac=""), [])
        self.assertEqual(item.mac, "")

    @PENDENTE
    def test_quando_mac_invalido_entao_erro(self) -> None:
        erros = _svc().preparar_dados_ativo(self._item(ativo="ATV-1"), mac="xyz")

        self.assertEqual(len(erros), 1)
        self.assertIn("MAC", erros[0])

    @PENDENTE
    def test_quando_mac_sem_ativo_entao_erro(self) -> None:
        erros = _svc().preparar_dados_ativo(
            self._item(), ativo="", mac="AA:BB:CC:DD:EE:FF"
        )

        self.assertTrue(erros)
        self.assertIn("Ativo", erros[0])

    @PENDENTE
    def test_quando_mac_ja_e_de_outro_ativo_entao_recusa_citando_ativo_e_chamado(
        self,
    ) -> None:
        outro = self._item(ativo="ATV-OUTRO", mac="AA:BB:CC:DD:EE:FF")
        item = self._item()

        erros = _svc().preparar_dados_ativo(item, ativo="ATV-1", mac="aabbccddeeff")

        self.assertEqual(len(erros), 1)
        self.assertIn("ATV-OUTRO", erros[0])
        self.assertIn(outro.chamado.protocolo, erros[0])

    @PENDENTE
    def test_quando_mesmo_ativo_com_mac_diferente_do_anterior_entao_aceita(
        self,
    ) -> None:
        self._item(ativo="ATV-1", mac="AA:AA:AA:AA:AA:01")
        item = self._item()

        erros = _svc().preparar_dados_ativo(
            item, ativo="ATV-1", mac="AA:AA:AA:AA:AA:02"
        )

        self.assertEqual(erros, [])
        self.assertEqual(item.mac, "AA:AA:AA:AA:AA:02")

    @PENDENTE
    def test_quando_mesmo_mac_do_mesmo_ativo_em_outro_chamado_entao_aceita(
        self,
    ) -> None:
        self._item(ativo="ATV-1", mac="AA:BB:CC:DD:EE:FF")

        self.assertEqual(
            _svc().preparar_dados_ativo(
                self._item(), ativo="atv-1", mac="AA:BB:CC:DD:EE:FF"
            ),
            [],
        )

    @PENDENTE
    def test_quando_item_nao_coleta_mac_entao_ignora_o_mac(self) -> None:
        item = self._item(chave="")

        erros = _svc().preparar_dados_ativo(item, ativo="ATV-1", mac="xyz")

        self.assertEqual(erros, [])
        self.assertEqual(item.mac, "")

    @PENDENTE
    def test_quando_nao_envia_mac_entao_mantem_o_atual(self) -> None:
        item = self._item(ativo="ATV-1", mac="AA:BB:CC:DD:EE:FF")

        _svc().preparar_dados_ativo(item, serie="SN-2")

        self.assertEqual(item.mac, "AA:BB:CC:DD:EE:FF")


class TestMacNaoBloqueiaGate2(MacBase):
    def test_quando_item_coleta_mac_sem_mac_entao_pode_liberar_nf(self) -> None:
        chamado = self._chamado()
        self._item(chamado, ativo="ATV-1", numero_serie="SN-1", deve_configurar=False)

        self.assertTrue(chamado.pode_liberar_nf())
