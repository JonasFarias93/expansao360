"""
ADR-077 — Fonte única da configuração do item: status_configuracao manda; configurado_em/por é a
autoria da passagem para CONFIGURADO. Um serviço em chamados/ marca, desfaz e registra log.
"""

from __future__ import annotations

import importlib

import pytest
from cadastro.models import Equipamento
from django.apps import apps as django_apps
from django.core.exceptions import ValidationError
from django.utils import timezone

from chamados.models import (
    Chamado,
    InstalacaoItem,
    ItemConfiguracaoLog,
    StatusConfiguracao,
)
from chamados.tests._base import WebAuthBaseTestCase

PENDENTE = pytest.mark.xfail(
    strict=True, reason="ADR-077: serviço de configuração do item ainda não existe"
)


def _svc():
    return importlib.import_module("chamados.services.configuracao_item")


class ConfiguracaoBase(WebAuthBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.micro = Equipamento.objects.create(
            nome="Micro", categoria=self.categoria, tem_ativo=True, configuravel=True
        )
        self.chamado = Chamado.objects.create(
            loja=self.loja,
            projeto=self.projeto,
            subprojeto=self.sub,
            kit=self.kit,
            status=Chamado.Status.EM_EXECUCAO,
        )
        self.item = InstalacaoItem.objects.create(
            chamado=self.chamado,
            equipamento=self.micro,
            tipo="PDV",
            quantidade=1,
            tem_ativo=True,
            deve_configurar=True,
            ip="10.0.0.10",
        )


class TestMarcarConfigurado(ConfiguracaoBase):
    @PENDENTE
    def test_quando_marca_entao_status_autoria_e_log(self) -> None:
        _svc().marcar_configurado(self.item, self.user)

        self.item.refresh_from_db()
        self.assertEqual(self.item.status_configuracao, StatusConfiguracao.CONFIGURADO)
        self.assertIsNotNone(self.item.configurado_em)
        self.assertEqual(self.item.configurado_por, self.user)
        log = ItemConfiguracaoLog.objects.get(item=self.item)
        self.assertEqual(
            (log.de_status, log.para_status, log.criado_por),
            (StatusConfiguracao.AGUARDANDO, StatusConfiguracao.CONFIGURADO, self.user),
        )

    @PENDENTE
    def test_quando_marca_de_novo_entao_nao_troca_autoria_nem_duplica_log(self) -> None:
        _svc().marcar_configurado(self.item, self.user)
        self.item.refresh_from_db()
        primeiro = self.item.configurado_em

        _svc().marcar_configurado(self.item, self.user)

        self.item.refresh_from_db()
        self.assertEqual(self.item.configurado_em, primeiro)
        self.assertEqual(ItemConfiguracaoLog.objects.filter(item=self.item).count(), 1)

    @PENDENTE
    def test_quando_marca_entao_propriedade_configurado_segue_o_status(self) -> None:
        self.assertFalse(self.item.configurado)
        _svc().marcar_configurado(self.item, self.user)
        self.item.refresh_from_db()
        self.assertTrue(self.item.configurado)


class TestDesfazerConfiguracao(ConfiguracaoBase):
    @PENDENTE
    def test_quando_desfaz_com_motivo_entao_volta_a_aguardando_e_limpa_autoria(
        self,
    ) -> None:
        _svc().marcar_configurado(self.item, self.user)

        _svc().desfazer_configuracao(self.item, self.user, "IP trocado em campo")

        self.item.refresh_from_db()
        self.assertEqual(self.item.status_configuracao, StatusConfiguracao.AGUARDANDO)
        self.assertIsNone(self.item.configurado_em)
        self.assertIsNone(self.item.configurado_por)
        self.assertFalse(self.item.configurado)
        log = ItemConfiguracaoLog.objects.filter(item=self.item).latest("id")
        self.assertEqual(
            (log.de_status, log.para_status, log.motivo),
            (
                StatusConfiguracao.CONFIGURADO,
                StatusConfiguracao.AGUARDANDO,
                "IP trocado em campo",
            ),
        )

    @PENDENTE
    def test_quando_desfaz_sem_motivo_entao_recusa(self) -> None:
        _svc().marcar_configurado(self.item, self.user)

        with self.assertRaises(ValidationError):
            _svc().desfazer_configuracao(self.item, self.user, "   ")

        self.item.refresh_from_db()
        self.assertEqual(self.item.status_configuracao, StatusConfiguracao.CONFIGURADO)

    @PENDENTE
    def test_quando_item_nao_configurado_entao_desfazer_recusa(self) -> None:
        with self.assertRaises(ValidationError):
            _svc().desfazer_configuracao(self.item, self.user, "motivo")


class TestDefinirStatus(ConfiguracaoBase):
    @PENDENTE
    def test_quando_define_configurado_pela_view_de_status_entao_grava_autoria(
        self,
    ) -> None:
        _svc().definir_status(self.item, self.user, StatusConfiguracao.CONFIGURADO, "")

        self.item.refresh_from_db()
        self.assertEqual(self.item.configurado_por, self.user)
        self.assertIsNotNone(self.item.configurado_em)

    @PENDENTE
    def test_quando_sai_de_configurado_entao_limpa_autoria(self) -> None:
        _svc().marcar_configurado(self.item, self.user)

        _svc().definir_status(
            self.item, self.user, StatusConfiguracao.EM_CONFIGURACAO, "refazer"
        )

        self.item.refresh_from_db()
        self.assertIsNone(self.item.configurado_em)


class TestMigracaoSincronizaStatus(ConfiguracaoBase):
    @PENDENTE
    def test_quando_tem_autoria_e_status_antigo_entao_passa_a_configurado(self) -> None:
        InstalacaoItem.objects.filter(pk=self.item.pk).update(
            configurado_em=timezone.now(), configurado_por=self.user
        )
        nao_marcado = InstalacaoItem.objects.create(
            chamado=self.chamado,
            equipamento=self.micro,
            tipo="PDV",
            quantidade=1,
            tem_ativo=True,
            deve_configurar=True,
        )
        migracao = importlib.import_module(
            "chamados.migrations.0008_sincroniza_status_configuracao"
        )

        migracao.sincronizar_status(django_apps, None)

        self.item.refresh_from_db()
        nao_marcado.refresh_from_db()
        self.assertEqual(self.item.status_configuracao, StatusConfiguracao.CONFIGURADO)
        self.assertEqual(nao_marcado.status_configuracao, StatusConfiguracao.AGUARDANDO)
