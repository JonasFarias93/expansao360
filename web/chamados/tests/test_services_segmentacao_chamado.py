"""
ADR-075 — Bloco 3: segmentação de rede no Chamado.

- Loja Segmentada/Não segmentada → vale a da loja (travada no Chamado).
- Loja Padrão → o usuário escolhe; a escolha fica no Chamado e não altera a loja.
- O gate traduz para o perfil do motor de rede (NAO_SEGMENTADO → LEGACY_FLAT).
"""

from __future__ import annotations

import pytest
from django.test import override_settings

from cadastro.models import Equipamento, Loja
from chamados.models import Chamado, InstalacaoItem
from chamados.tests._base import ChamadoBaseTestCase
from chamados.tests._rede import REDE_SRV_OK, REGRAS_EXEMPLO

PENDENTE = pytest.mark.xfail(strict=True, reason="ADR-075 bloco 3 ainda não aplicado")


def _svc():
    from chamados.services import configuracao_rede_setup

    return configuracao_rede_setup


def _gate(chamado):
    from chamados.services.validacao_rede_abertura import validar_rede_abertura

    return validar_rede_abertura(chamado)


@override_settings(REDES_REGRAS_ARQUIVO=REGRAS_EXEMPLO)
class SegmentacaoBase(ChamadoBaseTestCase):
    def _chamado(self, segmentacao_loja: str) -> Chamado:
        loja = Loja.objects.create(
            codigo=f"S-{segmentacao_loja}",
            nome="Loja",
            logomarca="BANDEIRA_A",
            hist="1",
            segmentacao=segmentacao_loja,
        )
        return Chamado.objects.create(
            loja=loja,
            projeto=self.projeto,
            subprojeto=self.sub,
            status=Chamado.Status.EM_ABERTURA,
        )

    def _item_srv(self, chamado: Chamado) -> InstalacaoItem:
        eq = Equipamento.objects.create(
            nome="Micro", categoria=self.categoria, tem_ativo=True, configuravel=True
        )
        dados = dict(REDE_SRV_OK)
        return InstalacaoItem.objects.create(
            chamado=chamado,
            equipamento=eq,
            tipo="Servidor",
            quantidade=1,
            tem_ativo=True,
            deve_configurar=True,
            chave_item_rede="SRV",
            ip=dados.pop("ip"),
            **dados,
        )


class TestSegmentacaoEfetiva(SegmentacaoBase):
    @PENDENTE
    def test_quando_loja_classificada_entao_vale_a_da_loja_e_nao_e_escolhivel(
        self,
    ) -> None:
        chamado = self._chamado("SEGMENTADO")
        chamado.segmentacao_rede = "NAO_SEGMENTADO"  # tentativa de escolher: ignorada

        self.assertEqual(_svc().segmentacao_efetiva(chamado), "SEGMENTADO")
        self.assertFalse(_svc().segmentacao_escolhivel(chamado))

    @PENDENTE
    def test_quando_loja_padrao_entao_vale_a_escolha_do_chamado(self) -> None:
        chamado = self._chamado("PADRAO")

        self.assertEqual(_svc().segmentacao_efetiva(chamado), "")
        self.assertTrue(_svc().segmentacao_escolhivel(chamado))
        chamado.segmentacao_rede = "NAO_SEGMENTADO"
        self.assertEqual(_svc().segmentacao_efetiva(chamado), "NAO_SEGMENTADO")

    @PENDENTE
    def test_quando_escolher_no_chamado_entao_loja_continua_padrao(self) -> None:
        chamado = self._chamado("PADRAO")

        erros = _svc().aplicar_segmentacao(chamado, "SEGMENTADO")

        self.assertEqual(erros, [])
        chamado.refresh_from_db()
        chamado.loja.refresh_from_db()
        self.assertEqual(chamado.segmentacao_rede, "SEGMENTADO")
        self.assertEqual(chamado.loja.segmentacao, "PADRAO")

    @PENDENTE
    def test_quando_escolha_invalida_entao_erro_e_nao_grava(self) -> None:
        chamado = self._chamado("PADRAO")

        erros = _svc().aplicar_segmentacao(chamado, "LEGACY_FLAT")

        self.assertTrue(erros)
        chamado.refresh_from_db()
        self.assertEqual(chamado.segmentacao_rede, "")

    @PENDENTE
    def test_quando_loja_classificada_entao_chamado_grava_a_da_loja(self) -> None:
        chamado = self._chamado("NAO_SEGMENTADO")

        _svc().aplicar_segmentacao(chamado, "SEGMENTADO")

        chamado.refresh_from_db()
        self.assertEqual(chamado.segmentacao_rede, "NAO_SEGMENTADO")

    @PENDENTE
    def test_quando_chamado_ja_aberto_entao_mudar_a_loja_nao_altera(self) -> None:
        chamado = self._chamado("SEGMENTADO")
        _svc().aplicar_segmentacao(chamado, "")
        chamado.status = Chamado.Status.ABERTO
        chamado.save(update_fields=["status"])

        Loja.objects.filter(pk=chamado.loja_id).update(segmentacao="NAO_SEGMENTADO")
        chamado.refresh_from_db()

        self.assertEqual(_svc().segmentacao_efetiva(chamado), "SEGMENTADO")


class TestGateComSegmentacaoDoChamado(SegmentacaoBase):
    @PENDENTE
    def test_quando_loja_padrao_sem_escolha_entao_bloqueia_uma_vez_pelo_chamado(
        self,
    ) -> None:
        chamado = self._chamado("PADRAO")
        self._item_srv(chamado)

        bloqueios = _gate(chamado).bloqueios

        self.assertEqual(
            [(b.item_id, b.motivo) for b in bloqueios],
            [(None, "SEGMENTACAO_NAO_ESCOLHIDA")],
        )
        self.assertIn("segmentação", bloqueios[0].mensagem.lower())

    @PENDENTE
    def test_quando_loja_padrao_com_escolha_segmentado_entao_libera(self) -> None:
        chamado = self._chamado("PADRAO")
        self._item_srv(chamado)
        _svc().aplicar_segmentacao(chamado, "SEGMENTADO")

        self.assertTrue(_gate(chamado).liberado)

    @PENDENTE
    def test_quando_nao_segmentado_entao_usa_perfil_legacy_flat(self) -> None:
        # as regras de exemplo só têm perfil SEGMENTADO → sem regra no perfil LEGACY_FLAT
        chamado = self._chamado("NAO_SEGMENTADO")
        self._item_srv(chamado)

        self.assertEqual(_svc().perfil_rede_do_chamado(chamado), "LEGACY_FLAT")
        self.assertEqual({b.motivo for b in _gate(chamado).bloqueios}, {"SEM_REGRA"})
