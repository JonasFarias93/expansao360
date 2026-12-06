# web/cadastro/management/commands/import_lojas.py
"""
Importa a planilha de filiais (CSV ';', XLSX ou XLS) para o cadastro de lojas.

    python manage.py import_lojas lista_filiais.xls --dry-run --relatorio avisos.csv
    python manage.py import_lojas lista_filiais.xls

- --dry-run: faz tudo e desfaz no fim (nada é gravado) — use primeiro.
- --relatorio: grava os avisos num CSV (Filial;Tipo;Mensagem).
- Confere cada loja com as regras de rede do `REDES_REGRAS_ARQUIVO` (.env); sem o arquivo,
  a conferência de rede é pulada e isso é informado.

A planilha tem dados reais (IPs das lojas): não a coloque no repositório.
"""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from redes.services.regras_rede import RegrasRedeInvalidas, carregar_regras_configuradas

from cadastro.services.import_lojas import (
    colunas_ignoradas,
    importar_lojas,
    verificar_rede_lojas,
)

COLUNAS_OBRIGATORIAS = (
    ("filial", "codigo", "java"),
    ("nome filial", "nome", "nome loja"),
)


class _Simulacao(Exception):
    """Desfaz a transação no --dry-run."""


def _ler_csv(path: Path) -> tuple[list[str], list[dict]]:
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            with path.open("r", encoding=encoding, newline="") as f:
                reader = csv.DictReader(f, delimiter=";")
                return [h.strip() for h in reader.fieldnames or []], [
                    dict(r) for r in reader
                ]
        except UnicodeDecodeError:
            continue
    raise CommandError("Não foi possível ler o CSV (tentado utf-8 e latin-1).")


def _linhas(cabecalho: list[str], valores) -> list[dict]:
    out = []
    for linha in valores:
        if all(v in (None, "") for v in linha):
            continue
        out.append(
            {
                h: ("" if v is None else v)
                for h, v in zip(cabecalho, linha, strict=False)
                if h
            }
        )
    return out


def _ler_xlsx(path: Path, aba: str | None) -> tuple[list[str], list[dict]]:
    try:
        import openpyxl
    except ImportError as exc:  # pragma: no cover
        raise CommandError(
            "openpyxl não está instalado (necessário para .xlsx)."
        ) from exc
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb[aba] if aba else wb.active
    it = ws.iter_rows(values_only=True)
    cabecalho = [str(h or "").strip() for h in next(it, [])]
    return cabecalho, _linhas(cabecalho, it)


def _ler_xls(path: Path, aba: str | None) -> tuple[list[str], list[dict]]:
    try:
        import xlrd
    except ImportError as exc:  # pragma: no cover
        raise CommandError("xlrd não está instalado (necessário para .xls).") from exc
    wb = xlrd.open_workbook(str(path))
    sh = wb.sheet_by_name(aba) if aba else wb.sheet_by_index(0)
    if sh.nrows == 0:
        return [], []
    cabecalho = [str(h or "").strip() for h in sh.row_values(0)]
    return cabecalho, _linhas(cabecalho, (sh.row_values(i) for i in range(1, sh.nrows)))


class Command(BaseCommand):
    help = "Importa lojas (CSV ';', XLSX ou XLS) por código (Java), conferindo as regras de rede."

    def add_arguments(self, parser):
        parser.add_argument("path", type=str, help="Arquivo .csv, .xlsx ou .xls")
        parser.add_argument(
            "--sheet", type=str, default=None, help="Nome da aba (Excel)"
        )
        parser.add_argument(
            "--dry-run", action="store_true", help="Simula: não grava nada"
        )
        parser.add_argument("--relatorio", type=str, default=None, help="CSV de avisos")

    def handle(self, *args, **options):
        path = Path(options["path"])
        if not path.exists():
            raise CommandError(f"Arquivo não encontrado: {path}")

        sufixo = path.suffix.lower()
        if sufixo == ".csv":
            cabecalho, rows = _ler_csv(path)
        elif sufixo in (".xlsx", ".xlsm"):
            cabecalho, rows = _ler_xlsx(path, options["sheet"])
        elif sufixo == ".xls":
            cabecalho, rows = _ler_xls(path, options["sheet"])
        else:
            raise CommandError("Formato não suportado. Use .csv, .xlsx ou .xls.")

        chaves = {h.strip().lower() for h in cabecalho}
        faltando = [op[0] for op in COLUNAS_OBRIGATORIAS if not chaves & set(op)]
        if faltando:
            raise CommandError(
                "Colunas obrigatórias ausentes: "
                + ", ".join(f.title() for f in faltando)
            )

        self.stdout.write(f"Linhas lidas: {len(rows)}")
        ignoradas = colunas_ignoradas(cabecalho)
        if ignoradas:
            self.stdout.write(
                "Colunas ignoradas (não fazem parte do cadastro): "
                + ", ".join(ignoradas)
            )

        try:
            regras = carregar_regras_configuradas()
        except RegrasRedeInvalidas as exc:
            raise CommandError(f"Regras de rede inválidas: {exc}") from exc

        dry_run = options["dry_run"]
        try:
            with transaction.atomic():
                resultado = importar_lojas(rows)
                if dry_run:
                    raise _Simulacao
        except _Simulacao:
            pass

        avisos = list(resultado["avisos"])
        if regras.vazio:
            self.stdout.write(
                self.style.WARNING(
                    "Regras de rede não configuradas (REDES_REGRAS_ARQUIVO): conferência de rede pulada."
                )
            )
        else:
            avisos += verificar_rede_lojas(rows, regras)

        titulo = "Simulação (nada foi gravado):" if dry_run else "Import concluído:"
        self.stdout.write(self.style.SUCCESS(titulo))
        self.stdout.write(f"- Novas lojas: {resultado['created']}")
        self.stdout.write(f"- Lojas atualizadas: {resultado['updated']}")
        self.stdout.write(f"- Lojas sem alteração: {resultado['unchanged']}")
        self.stdout.write(f"- Linhas ignoradas: {resultado['skipped']}")

        if avisos:
            self.stdout.write(self.style.WARNING(f"Avisos: {len(avisos)}"))
            for tipo, total in Counter(a.tipo for a in avisos).most_common():
                self.stdout.write(f"- {tipo}: {total}")
        else:
            self.stdout.write("Avisos: 0")

        if options["relatorio"]:
            destino = Path(options["relatorio"])
            with destino.open("w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["Filial", "Tipo", "Mensagem"])
                for a in avisos:
                    w.writerow([a.codigo, a.tipo, a.mensagem])
            self.stdout.write(f"Relatório de avisos: {destino}")
