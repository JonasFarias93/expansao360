# web/cadastro/tests/test_models_loja_perfil_rede.py
"""ADR-069 — perfil de rede da Loja, preenchido à mão e transitório."""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError
from django.test import TestCase

from cadastro.models import Loja


class TestLojaPerfilRede(TestCase):
    def test_quando_loja_criada_sem_perfil_entao_fica_nao_definido(self) -> None:
        loja = Loja.objects.create(codigo="1", nome="LOJA TESTE")

        self.assertEqual(loja.perfil_rede, "")
        self.assertEqual(loja.get_perfil_rede_display(), "Não definido")

    def test_quando_perfil_valido_entao_aceita(self) -> None:
        for valor in ("LEGACY_FLAT", "SEGMENTADO"):
            loja = Loja(codigo=f"L-{valor}", nome="LOJA TESTE", perfil_rede=valor)
            loja.full_clean()

    def test_quando_perfil_fora_das_opcoes_entao_recusa(self) -> None:
        loja = Loja(codigo="2", nome="LOJA TESTE", perfil_rede="OUTRO")

        with pytest.raises(ValidationError) as erro:
            loja.full_clean()

        self.assertIn("perfil_rede", erro.value.message_dict)

    def test_quando_ler_opcoes_entao_valores_iguais_aos_do_motor_de_rede(self) -> None:
        # cadastro não importa redes: os valores precisam ser os mesmos textos (ADR-069)
        valores = {valor for valor, _ in Loja.PerfilRede.choices}

        self.assertEqual(valores, {"", "LEGACY_FLAT", "SEGMENTADO"})
