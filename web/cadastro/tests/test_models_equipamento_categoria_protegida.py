# web/cadastro/tests/test_models_equipamento_categoria_protegida.py
"""
ADR-065 — Categoria do Equipamento protegida quando há vínculos.

Bloco B: T-B1, T-B2, T-B4, T-B5 (vínculo com ItemKit).
O vínculo com InstalacaoItem (T-B3) fica em `chamados/tests/` para que testes de
`cadastro/` não dependam de `chamados/` (Registry não conhece Operation).
"""
from __future__ import annotations

import pytest
from cadastro.models import Categoria, Equipamento, ItemKit, Kit, TipoEquipamento
from django.core.exceptions import ValidationError
from django.test import TestCase

PENDENTE = pytest.mark.xfail(
    strict=True,
    reason="ADR-065 pendente — Etapa 04 (A-C1) da edição de Equipamentos",
)


class EquipamentoCategoriaBase(TestCase):
    def setUp(self) -> None:
        self.categoria = Categoria.objects.create(nome="Impressoras")
        self.outra_categoria = Categoria.objects.create(nome="Monitores")
        self.equipamento = Equipamento.objects.create(
            nome="Impressora", categoria=self.categoria, tem_ativo=True
        )

    def _vincular_ao_kit(self) -> None:
        tipo = TipoEquipamento.objects.create(categoria=self.categoria, nome="Cupom")
        kit = Kit.objects.create(nome="Kit Abertura")
        ItemKit.objects.create(
            kit=kit, equipamento=self.equipamento, tipo=tipo, quantidade=1
        )


class TestCategoriaSemVinculos(EquipamentoCategoriaBase):
    """T-B1 — sem vínculos a troca de categoria é permitida (guarda de regressão)."""

    def test_quando_sem_vinculos_entao_permite_trocar_categoria(self) -> None:
        self.equipamento.categoria = self.outra_categoria
        self.equipamento.full_clean()
        self.equipamento.save()

        self.equipamento.refresh_from_db()
        self.assertEqual(self.equipamento.categoria, self.outra_categoria)


class TestCategoriaComItemKit(EquipamentoCategoriaBase):
    """T-B2 / T-B4 / T-B5 — vínculo com ItemKit."""

    def setUp(self) -> None:
        super().setUp()
        self._vincular_ao_kit()

    @PENDENTE
    def test_quando_vinculado_a_kit_entao_clean_bloqueia_troca_de_categoria(
        self,
    ) -> None:
        self.equipamento.categoria = self.outra_categoria

        with self.assertRaises(ValidationError) as ctx:
            self.equipamento.full_clean()

        self.assertIn("categoria", ctx.exception.message_dict)

    @PENDENTE
    def test_quando_vinculado_a_kit_entao_save_direto_bloqueia_troca_de_categoria(
        self,
    ) -> None:
        self.equipamento.categoria = self.outra_categoria

        with self.assertRaises(ValidationError):
            self.equipamento.save()

        self.equipamento.refresh_from_db()
        self.assertEqual(self.equipamento.categoria, self.categoria)

    def test_quando_vinculado_a_kit_entao_permite_editar_demais_campos(self) -> None:
        self.equipamento.nome = "Impressora Térmica"
        self.equipamento.tem_ativo = False
        self.equipamento.configuravel = True
        self.equipamento.full_clean()
        self.equipamento.save()

        self.equipamento.refresh_from_db()
        self.assertEqual(self.equipamento.nome, "Impressora Térmica")
        self.assertFalse(self.equipamento.tem_ativo)
        self.assertTrue(self.equipamento.configuravel)

    def test_quando_vinculado_a_kit_e_categoria_inalterada_entao_save_permitido(
        self,
    ) -> None:
        self.equipamento.categoria = Categoria.objects.get(pk=self.categoria.pk)
        self.equipamento.full_clean()
        self.equipamento.save()
