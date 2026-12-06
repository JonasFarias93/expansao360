# web/cadastro/tests/test_import_lojas_planilha_real.py
"""
Import de lojas a partir da planilha corporativa de filiais (layout real, dados fictícios).

- lê .xls, ignora colunas que o cadastro não usa (CNPJ, Região...)
- limpa marcadores (IP 0.0.0.0, telefone 00000000) sem derrubar o import
- confere a rede da loja contra as regras de rede (bandeira + Cód. Histórico → rede; IP Banco 12 = .12)
- --dry-run não grava; --relatorio gera CSV de avisos
"""

from __future__ import annotations

import csv
import tempfile
from io import StringIO
from pathlib import Path

from django.conf import settings
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from redes.services.regras_rede import carregar_regras

from cadastro.models import Loja
from cadastro.services.import_lojas import (
    importar_lojas,
    normalizar_ip_banco,
    normalizar_loja_row,
    normalizar_telefone,
    verificar_rede_lojas,
)

FIXTURE = Path(__file__).parent / "fixtures" / "filiais_ficticias.xls"
EXEMPLO = str(Path(settings.BASE_DIR) / "redes" / "regras" / "regras-rede.example.json")


def linha(**campos) -> dict:
    base = {
        "Filial": "1",
        "Hist.": "6",
        "Nome Filial": "LOJA",
        "UF": "SP",
        "Logomarca": "BANDEIRA_A",
        "Telefone": "",
        "IP Banco 12": "",
    }
    base.update(campos)
    return base


class TestNormalizacao(TestCase):
    def test_telefone_marcador_vira_vazio_e_espacos_sao_colapsados(self) -> None:
        self.assertEqual(normalizar_telefone(" 00000000          "), "")
        self.assertEqual(normalizar_telefone(" 11111111 "), "")
        self.assertEqual(normalizar_telefone("(11) "), "")
        self.assertEqual(normalizar_telefone(" "), "")
        self.assertEqual(
            normalizar_telefone("(11) 31710248          "), "(11) 31710248"
        )

    def test_ip_banco(self) -> None:
        self.assertEqual(normalizar_ip_banco("10.140.6.12"), ("10.140.6.12", ""))
        ip, problema = normalizar_ip_banco("0.0.0.0")
        self.assertIsNone(ip)
        self.assertIn("não informado", problema)
        ip, problema = normalizar_ip_banco("10.1.999.12")
        self.assertIsNone(ip)
        self.assertIn("inválido", problema)

    def test_codigo_numerico_do_excel_sem_ponto_zero(self) -> None:
        out = normalizar_loja_row(linha(**{"Filial": 6.0, "Hist.": 6.0}))
        self.assertEqual((out["codigo"], out["hist"]), ("6", "6"))


class TestImportarComDadosSujos(TestCase):
    def test_ip_invalido_nao_derruba_import_e_gera_aviso(self) -> None:
        resultado = importar_lojas([linha(**{"IP Banco 12": "0.0.0.0"})])

        self.assertEqual(resultado["created"], 1)
        self.assertIsNone(Loja.objects.get(codigo="1").ip_banco_12)
        self.assertEqual([a.tipo for a in resultado["avisos"]], ["IP_BANCO_INVALIDO"])

    def test_filial_repetida_avisa_e_vale_a_ultima(self) -> None:
        resultado = importar_lojas(
            [linha(**{"Nome Filial": "A"}), linha(**{"Nome Filial": "B"})]
        )

        self.assertEqual(Loja.objects.get(codigo="1").nome, "B")
        self.assertIn("FILIAL_REPETIDA", [a.tipo for a in resultado["avisos"]])

    def test_linha_sem_filial_e_ignorada_com_aviso(self) -> None:
        resultado = importar_lojas([linha(Filial="")])

        self.assertEqual(resultado["skipped"], 1)
        self.assertEqual(resultado["avisos"][0].tipo, "SEM_CODIGO")


class TestConferenciaDeRede(TestCase):
    """Regras de exemplo: BANDEIRA_A → 10.(100 + (hist-1)//200).(hist % 200).0"""

    def setUp(self) -> None:
        self.regras = carregar_regras(EXEMPLO)

    def tipos(self, rows) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for a in verificar_rede_lojas(rows, self.regras):
            out.setdefault(a.codigo, []).append(a.tipo)
        return out

    def test_ip_banco_no_final_12_da_rede_da_loja_confere(self) -> None:
        self.assertEqual(self.tipos([linha(**{"IP Banco 12": "10.100.6.12"})]), {})

    def test_ip_banco_em_outra_rede_ou_outro_final(self) -> None:
        for ip in ("10.100.9.12", "10.100.6.13"):
            with self.subTest(ip=ip):
                self.assertEqual(
                    self.tipos([linha(**{"IP Banco 12": ip})]),
                    {"1": ["IP_BANCO_FORA_DA_REDE"]},
                )

    def test_rede_nao_calculavel(self) -> None:
        casos = {
            "bandeira sem regra": linha(Logomarca="OUTRA"),
            "hist não numérico": linha(**{"Hist.": "H1"}),
            "hist fora do limite": linha(Logomarca="BANDEIRA_B", **{"Hist.": "9999"}),
        }
        for nome, row in casos.items():
            with self.subTest(nome):
                self.assertEqual(self.tipos([row]), {"1": ["REDE_BASE_NAO_DEFINIDA"]})

    def test_mesma_bandeira_e_hist_em_duas_filiais(self) -> None:
        tipos = self.tipos([linha(Filial="1"), linha(Filial="2")])
        self.assertEqual(
            tipos, {"1": ["REDE_COMPARTILHADA"], "2": ["REDE_COMPARTILHADA"]}
        )


class TestCommandPlanilhaXls(TestCase):
    def rodar(self, *args) -> str:
        out = StringIO()
        call_command("import_lojas", str(FIXTURE), *args, stdout=out)
        return out.getvalue()

    @override_settings(REDES_REGRAS_ARQUIVO=EXEMPLO)
    def test_importa_xls_real_com_avisos_de_rede(self) -> None:
        saida = self.rodar()

        self.assertEqual(Loja.objects.count(), 5)
        loja = Loja.objects.get(codigo="101")  # Filial numérica no Excel
        self.assertEqual(
            (loja.hist, loja.logomarca, loja.uf), ("6", "BANDEIRA_A", "SP")
        )
        self.assertEqual(loja.telefone, "(11) 30000001")
        self.assertEqual(Loja.objects.get(codigo="102").telefone, "")
        self.assertIsNone(Loja.objects.get(codigo="103").ip_banco_12)
        self.assertIn("Colunas ignoradas", saida)
        self.assertIn("CNPJ", saida)
        for tipo in (
            "IP_BANCO_FORA_DA_REDE: 1",
            "IP_BANCO_INVALIDO: 1",
            "REDE_COMPARTILHADA: 2",
            "REDE_BASE_NAO_DEFINIDA: 1",
        ):
            self.assertIn(tipo, saida)

    @override_settings(REDES_REGRAS_ARQUIVO=EXEMPLO)
    def test_dry_run_nao_grava_e_relatorio_lista_avisos(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            relatorio = Path(tmp) / "avisos.csv"
            saida = self.rodar("--dry-run", "--relatorio", str(relatorio))

            self.assertIn("Simulação (nada foi gravado)", saida)
            self.assertIn("Novas lojas: 5", saida)
            self.assertEqual(Loja.objects.count(), 0)
            with relatorio.open(encoding="utf-8-sig") as f:
                linhas = list(csv.reader(f, delimiter=";"))
        self.assertEqual(linhas[0], ["Filial", "Tipo", "Mensagem"])
        self.assertIn(["102", "IP_BANCO_FORA_DA_REDE"], [r[:2] for r in linhas[1:]])

    @override_settings(REDES_REGRAS_ARQUIVO="")
    def test_sem_regras_de_rede_a_conferencia_e_pulada_e_avisada(self) -> None:
        saida = self.rodar()

        self.assertIn("conferência de rede pulada", saida)
        self.assertEqual(Loja.objects.count(), 5)

    def test_reimportar_preserva_segmentacao(self) -> None:
        self.rodar()
        Loja.objects.filter(codigo="101").update(
            segmentacao="SEGMENTADO", nome="ALTERADO"
        )

        self.rodar()

        loja = Loja.objects.get(codigo="101")
        self.assertEqual(
            (loja.nome, loja.segmentacao), ("LOJA FICTICIA UM", "SEGMENTADO")
        )

    def test_sem_colunas_obrigatorias_falha_com_mensagem(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            arquivo = Path(tmp) / "ruim.csv"
            arquivo.write_text("Codigo Errado;Outra\n1;2\n", encoding="utf-8")
            with self.assertRaisesMessage(
                CommandError, "Colunas obrigatórias ausentes"
            ):
                call_command("import_lojas", str(arquivo), stdout=StringIO())
