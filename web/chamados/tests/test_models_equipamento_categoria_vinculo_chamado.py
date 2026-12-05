# web/chamados/tests/test_models_equipamento_categoria_vinculo_chamado.py
"""
ADR-065 — Categoria do Equipamento protegida quando há vínculo com Chamado.

Bloco B: T-B3 (vínculo com InstalacaoItem).
Fica em `chamados/tests/` porque o cenário depende de `chamados/` — `cadastro/`
não conhece `chamados/`, nem nos testes.
"""
from __future__ import annotations

import pytest
from cadastro.models import Categoria, Equipamento
from chamados.models import Chamado, InstalacaoItem
from chamados.tests._base import ChamadoBaseTestCase
from django.core.exceptions import ValidationError

PENDENTE = pytest.mark.xfail(
    strict=True,
    reason="ADR-065 pendente — Etapa 04 (A-C1) da edição de Equipamentos",
)


class TestCategoriaComInstalacaoItem(ChamadoBaseTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.outra_categoria = Categoria.objects.create(nome="Monitores")
        self.equipamento = Equipamento.objects.create(
            nome="Micro", categoria=self.categoria, tem_ativo=True
        )
        chamado = Chamado.objects.create(loja=self.loja, is_avulso=True)
        InstalacaoItem.objects.create(
            chamado=chamado,
            equipamento=self.equipamento,
            tipo="PDV",
            quantidade=1,
            tem_ativo=True,
        )

    @PENDENTE
    def test_quando_vinculado_a_chamado_entao_clean_bloqueia_troca_de_categoria(
        self,
    ) -> None:
        self.equipamento.categoria = self.outra_categoria

        with self.assertRaises(ValidationError) as ctx:
            self.equipamento.full_clean()

        self.assertIn("categoria", ctx.exception.message_dict)

    @PENDENTE
    def test_quando_vinculado_a_chamado_entao_save_direto_bloqueia_troca_de_categoria(
        self,
    ) -> None:
        self.equipamento.categoria = self.outra_categoria

        with self.assertRaises(ValidationError):
            self.equipamento.save()

        self.equipamento.refresh_from_db()
        self.assertEqual(self.equipamento.categoria, self.categoria)

    def test_quando_vinculado_a_chamado_entao_permite_editar_nome(self) -> None:
        self.equipamento.nome = "MicroComputador"
        self.equipamento.full_clean()
        self.equipamento.save()

        self.equipamento.refresh_from_db()
        self.assertEqual(self.equipamento.nome, "MicroComputador")
