"""
Editar categoria — linha de tipo: sem texto técnico sob o select, coluna do item de rede
larga o bastante e campos nivelados (mesma estrutura nas linhas existentes e na linha nova).
"""

from __future__ import annotations

import re
from pathlib import Path

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from cadastro.models import Categoria, TipoEquipamento
from iam.models import Capability, UserCapability

EXEMPLO = str(
    Path(__file__).resolve().parents[2]
    / "redes"
    / "regras"
    / "regras-rede.example.json"
)


@override_settings(REDES_REGRAS_ARQUIVO=EXEMPLO)
class TestLayoutLinhaTipo(TestCase):
    def setUp(self) -> None:
        user = get_user_model().objects.create_user(username="editor", password="x")
        for code in ("cadastro.visualizar", "cadastro.editar"):
            cap, _ = Capability.objects.get_or_create(code=code)
            UserCapability.objects.get_or_create(user=user, capability=cap)
        self.client.force_login(user)
        categoria = Categoria.objects.create(nome="Informática")
        TipoEquipamento.objects.create(categoria=categoria, nome="Padrão")
        TipoEquipamento.objects.create(categoria=categoria, nome="PDV")
        self.resp = self.client.get(
            reverse("registry:categoria_update", args=[categoria.pk])
        )
        self.html = self.resp.content.decode()

    def test_quando_abrir_entao_nao_mostra_texto_tecnico_sob_o_select(self) -> None:
        self.assertNotContains(self.resp, "ADR-072")
        self.assertNotContains(self.resp, "Regra de rede deste tipo")

    def test_quando_abrir_entao_linhas_existentes_e_linha_nova_usam_a_mesma_estrutura(
        self,
    ) -> None:
        # 2 tipos + 1 linha modelo (empty_form) usada pelo "+ Adicionar tipo"
        self.assertEqual(self.html.count('data-tipo-linha="1"'), 3)

    def test_quando_abrir_entao_coluna_do_item_de_rede_nao_e_mais_estreita_que_a_do_nome(
        self,
    ) -> None:
        def span(coluna: str) -> int:
            achado = re.search(
                rf'data-coluna="{coluna}" class="[^"]*md:col-span-(\d+)', self.html
            )
            self.assertIsNotNone(achado, coluna)
            return int(achado.group(1))

        self.assertGreaterEqual(span("chave"), span("nome"))
        self.assertGreaterEqual(span("chave"), 4)

    def test_quando_abrir_entao_checkboxes_ficam_na_altura_dos_campos(self) -> None:
        # checkbox dentro de uma caixa com a mesma altura do input/select, centralizado
        caixas = re.findall(r'data-caixa-controle="1" class="([^"]*)"', self.html)

        self.assertEqual(len(caixas), 6)  # Disponível + Remover em 3 linhas
        for classes in caixas:
            self.assertIn("h-[42px]", classes.split())
            self.assertIn("items-center", classes.split())
