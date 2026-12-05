# web/chamados/tests/test_views_chamado_snapshot_equipamento.py
"""
ADR-064 — Snapshot completo do Equipamento no InstalacaoItem.

Bloco A (views/templates): T-A2, T-A5, T-A6 (views), T-A8.
"""

from __future__ import annotations

import pytest
from django.urls import reverse

from cadastro.models import Equipamento, ItemKit, TipoEquipamento
from chamados.models import Chamado, InstalacaoItem
from chamados.tests._base import WebAuthBaseTestCase, grant_cap


class TestSetupAvulsoGravaSnapshot(WebAuthBaseTestCase):
    """T-A2 — item adicionado no setup avulso grava o snapshot."""

    def setUp(self) -> None:
        super().setUp()
        grant_cap(self.user, "execucao.chamado.criar")
        self.tipo = TipoEquipamento.objects.create(
            categoria=self.categoria, nome="Padrão"
        )
        self.equipamento = Equipamento.objects.create(
            nome="Monitor", categoria=self.categoria, tem_ativo=True, configuravel=True
        )
        self.chamado = Chamado.objects.create(
            loja=self.loja, is_avulso=True, status=Chamado.Status.EM_ABERTURA
        )

    def test_quando_adicionar_item_avulso_entao_grava_snapshot(self) -> None:
        self.client.post(
            reverse("execucao:chamado_setup_avulso", args=[self.chamado.id]),
            {"equipamento": self.equipamento.pk, "tipo": self.tipo.pk, "quantidade": 1},
        )

        item = InstalacaoItem.objects.get(chamado=self.chamado)
        self.assertEqual(item.equipamento_nome, "Monitor")
        self.assertTrue(item.equipamento_configuravel)
        self.assertFalse(item.snapshot_aproximado)


class SnapshotViewsBase(WebAuthBaseTestCase):
    """Chamado criado com Equipamento configurável; depois o cadastro muda."""

    def setUp(self) -> None:
        super().setUp()
        grant_cap(self.user, "execucao.chamado.criar")
        grant_cap(self.user, "execucao.chamado.visualizar")
        self.tipo = TipoEquipamento.objects.create(categoria=self.categoria, nome="PDV")
        self.eq = Equipamento.objects.create(
            nome="Micro", categoria=self.categoria, tem_ativo=True, configuravel=True
        )
        ItemKit.objects.create(
            kit=self.kit,
            equipamento=self.eq,
            tipo=self.tipo,
            quantidade=1,
            requer_configuracao=True,
        )
        self.chamado = Chamado.objects.create(
            loja=self.loja,
            projeto=self.projeto,
            subprojeto=self.sub,
            kit=self.kit,
            status=Chamado.Status.EM_ABERTURA,
        )
        self.chamado.gerar_itens_de_instalacao()
        self.item = self.chamado.itens.get()

        # Edição posterior no cadastro (não deve afetar o Chamado)
        self.eq.nome = "MicroComputador"
        self.eq.configuravel = False
        self.eq.save()


class TestSetupUsaSnapshot(SnapshotViewsBase):
    """T-A5 / T-A6 — bloqueios do setup usam configuração e nome do snapshot."""

    @pytest.mark.xfail(
        strict=True, reason="ADR-071: mensagens passam a vir do gate de rede"
    )
    def test_quando_item_configuravel_sem_ip_entao_setup_lista_bloqueio(self) -> None:
        resp = self.client.get(
            reverse("execucao:chamado_setup", args=[self.chamado.id])
        )

        self.assertEqual(resp.status_code, 200)
        motivos = resp.context["motivos_bloqueio"]
        self.assertTrue(motivos)
        # ADR-071: mensagens do gate de rede identificam o item pelo snapshot (nome — tipo)
        self.assertTrue(all(f"Micro — {self.item.tipo}" in m for m in motivos))
        self.assertFalse(any("MicroComputador" in m for m in motivos))

    def test_quando_salvar_setup_entao_mantem_configuracao_do_snapshot(self) -> None:
        self.client.post(
            reverse("execucao:chamado_atualizar_itens", args=[self.chamado.id]),
            {
                f"deve_configurar_{self.item.id}": "on",
                f"ip_{self.item.id}": "10.0.0.10",
            },
        )

        self.item.refresh_from_db()
        self.assertTrue(self.item.deve_configurar)
        self.assertEqual(self.item.ip, "10.0.0.10")

    @pytest.mark.xfail(
        strict=True, reason="ADR-071: mensagens passam a vir do gate de rede"
    )
    def test_quando_salvar_setup_sem_ip_entao_mensagem_usa_nome_original(self) -> None:
        resp = self.client.post(
            reverse("execucao:chamado_atualizar_itens", args=[self.chamado.id]),
            {f"deve_configurar_{self.item.id}": "on", f"ip_{self.item.id}": ""},
            follow=True,
        )

        mensagens = [str(m) for m in resp.context["messages"]]
        self.assertTrue(any(f"Micro — {self.item.tipo}" in m for m in mensagens))
        self.assertFalse(any("MicroComputador" in m for m in mensagens))


class TestTemplatesUsamSnapshot(SnapshotViewsBase):
    """T-A8 — telas de setup e execução exibem o nome do snapshot."""

    def test_quando_abrir_setup_entao_exibe_nome_original(self) -> None:
        resp = self.client.get(
            reverse("execucao:chamado_setup", args=[self.chamado.id])
        )

        self.assertContains(resp, "Micro — PDV")
        self.assertNotContains(resp, "MicroComputador")

    def test_quando_abrir_execucao_entao_exibe_nome_original(self) -> None:
        self.chamado.status = Chamado.Status.ABERTO
        self.chamado.save(update_fields=["status"])

        resp = self.client.get(
            reverse("execucao:chamado_detalhe", args=[self.chamado.id])
        )

        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Micro")
        self.assertNotContains(resp, "MicroComputador")
