import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase

from cadastro.models import Loja
from cadastro.services.import_lojas import importar_lojas, normalizar_loja_row


class TestNormalizarLojaRow(TestCase):
    def test_quando_row_valida_entao_normaliza_campos_corretamente(self) -> None:
        row = {
            "Filial": " 123 ",
            "Hist.": "H1",
            "Nome Filial": " Loja Centro ",
            "Endereço": "Rua X, 10",
            "Bairro": "Centro",
            "Cidade": "São Paulo",
            "UF": "sp",
            "Logomarca": "raia",
            "Telefone": "11999990000",
            "IP Banco 12": "10.0.0.1",
        }

        out = normalizar_loja_row(row)

        self.assertEqual(out["codigo"], "123")
        self.assertEqual(out["hist"], "H1")
        self.assertEqual(out["nome"], "Loja Centro")
        self.assertEqual(out["endereco"], "Rua X, 10")
        self.assertEqual(out["bairro"], "Centro")
        self.assertEqual(out["cidade"], "São Paulo")
        self.assertEqual(out["uf"], "SP")
        self.assertEqual(out["logomarca"], "RAIA")
        self.assertEqual(out["telefone"], "11999990000")
        self.assertEqual(out["ip_banco_12"], "10.0.0.1")

    def test_quando_ip_vazio_entao_ip_banco_12_vira_none(self) -> None:
        row = {
            "Filial": "123",
            "Hist.": "",
            "Nome Filial": "Loja",
            "Endereço": "",
            "Bairro": "",
            "Cidade": "",
            "UF": "RJ",
            "Logomarca": "",
            "Telefone": "",
            "IP Banco 12": "   ",
        }

        out = normalizar_loja_row(row)
        self.assertIsNone(out["ip_banco_12"])


class TestImportarLojasService(TestCase):
    def test_quando_mesmo_payload_duas_vezes_entao_import_e_idempotente(self) -> None:
        rows = [
            {
                "Filial": "6",
                "Hist.": "6",
                "Nome Filial": "LOJA TESTE",
                "Endereço": "RUA EXEMPLO, 100",
                "Bairro": "CENTRO",
                "Cidade": "SAO PAULO",
                "UF": "sp",
                "Logomarca": "raia",
                "Telefone": "(11) 3171-0248",
                "IP Banco 12": "10.0.6.1",
            }
        ]

        r1 = importar_lojas(rows)
        self.assertEqual(r1["created"], 1)
        self.assertEqual(Loja.objects.count(), 1)

        r2 = importar_lojas(rows)
        self.assertEqual(r2["created"], 0)
        self.assertEqual(r2["updated"], 0)
        self.assertEqual(r2["unchanged"], 1)
        self.assertEqual(Loja.objects.count(), 1)

        rows2 = [dict(rows[0])]
        rows2[0]["Telefone"] = "(11) 31710249"
        r3 = importar_lojas(rows2)
        self.assertEqual(r3["updated"], 1)

        loja = Loja.objects.get(codigo="6")
        self.assertEqual(loja.telefone, "(11) 31710249")


class TestImportLojasCommand(TestCase):
    def test_quando_executa_command_import_lojas_entao_exibe_resumo(self) -> None:
        csv_content = (
            "Filial;Hist.;Nome Filial;Endereço;Bairro;Cidade;UF;Logomarca;Telefone;IP Banco 12\n"
            "6;6;LOJA TESTE;RUA EXEMPLO, 100;CENTRO;SAO PAULO;SP;RAIA;(11) 0000-0000;10.0.6.1\n"
        )

        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "lojas.csv"
            p.write_text(csv_content, encoding="utf-8")

            out = StringIO()
            call_command("import_lojas", str(p), stdout=out)

            s = out.getvalue()
            self.assertIn("Import concluído:", s)
            self.assertIn("Novas lojas: 1", s)


LINHA_LOJA_TESTE = {
    "Filial": "6",
    "Hist.": "6",
    "Nome Filial": "LOJA TESTE",
    "Logomarca": "raia",
    "Telefone": "(11) 3171-0248",
}


class TestImportLojasPreservaSegmentacao(TestCase):
    """ADR-069/074 — reimportar lojas não apaga a segmentação marcada no cadastro."""

    def test_quando_reimportar_loja_alterada_entao_segmentacao_e_preservada(
        self,
    ) -> None:
        importar_lojas([LINHA_LOJA_TESTE])
        Loja.objects.filter(codigo="6").update(segmentacao="SEGMENTADO")

        alterada = dict(LINHA_LOJA_TESTE, Telefone="(11) 3171-0250")
        resultado = importar_lojas([alterada])

        loja = Loja.objects.get(codigo="6")
        self.assertEqual(resultado["updated"], 1)
        self.assertEqual(loja.telefone, "(11) 3171-0250")
        self.assertEqual(loja.segmentacao, "SEGMENTADO")

    def test_quando_importar_loja_nova_entao_segmentacao_padrao(self) -> None:
        importar_lojas([LINHA_LOJA_TESTE])

        self.assertEqual(Loja.objects.get(codigo="6").segmentacao, "PADRAO")
