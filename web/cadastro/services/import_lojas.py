# web/cadastro/services/import_lojas.py
"""
Importação de lojas a partir da planilha corporativa de filiais (layout "Banco 12").

Layout aceito (colunas a mais são ignoradas):
  Filial · Hist. · Nome Filial · Endereço · Bairro · Cidade · UF · Logomarca · Telefone · IP Banco 12
(também aceita o layout interno: codigo, nome, hist, ...)

Regras:
- Idempotente por código (Java): cria, atualiza só o que mudou, nunca duplica.
- A segmentação da loja (ADR-074) não vem da planilha e é preservada.
- Dados inválidos não derrubam a importação: o campo fica vazio e um aviso é gerado
  (ex.: IP Banco 12 "0.0.0.0", telefone "00000000").
- Conferência com as regras de rede (ADR-067/068): a rede da loja é calculada pela
  bandeira (Logomarca) e pelo Cód. Histórico (Hist.); o IP Banco 12 deve ser o .12
  dessa rede. Divergências viram avisos — o cadastro não é bloqueado por elas.
"""

from __future__ import annotations

import ipaddress
import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from cadastro.models import Loja

CAMPOS_LOJA = (
    "nome",
    "hist",
    "endereco",
    "bairro",
    "cidade",
    "uf",
    "logomarca",
    "telefone",
    "ip_banco_12",
)

# colunas que o cadastro usa; as demais (CNPJ, Região, Dt. Inauguração...) são ignoradas
COLUNAS_RECONHECIDAS = {
    "codigo", "java", "filial",
    "nome", "nome loja", "nome filial",
    "hist", "hist.",
    "endereco", "endereço",
    "bairro", "cidade", "uf", "logomarca", "telefone",
    "ip_banco_12", "ip banco 12", "ip banco12",
}  # fmt: skip

FINAL_IP_BANCO = 12


@dataclass(frozen=True)
class Aviso:
    codigo: str
    tipo: str
    mensagem: str


# =========================
# normalização
# =========================
def _chave(texto: Any) -> str:
    return str(texto).replace("﻿", "").strip().lower()


def _get(row: dict[str, Any], *keys: str) -> str:
    """Primeiro valor existente dentre as chaves (tolerante a BOM, caixa e espaços)."""
    if not row:
        return ""
    normalizado = {_chave(k): v for k, v in row.items()}
    for k in keys:
        valor = normalizado.get(_chave(k))
        if valor is not None:
            return _texto(valor)
    return ""


def _texto(valor: Any) -> str:
    """Texto limpo; número inteiro vindo do Excel como 6.0 vira "6"."""
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    return " ".join(str(valor).split())


def normalizar_telefone(valor: str) -> str:
    """Espaços colapsados; marcador sem número real ("00000000", "(11) ") vira vazio."""
    texto = " ".join((valor or "").split())
    digitos = re.sub(r"\D", "", texto)
    numero = digitos[-8:]
    if len(digitos) < 8 or len(set(numero)) == 1:
        return ""
    return texto


def normalizar_ip_banco(valor: str) -> tuple[str | None, str]:
    """(ip, problema). IP inválido ou não preenchido de verdade (0.0.0.0) → None."""
    texto = (valor or "").strip()
    if not texto:
        return None, ""
    try:
        ip = ipaddress.ip_address(texto)
    except ValueError:
        return None, f"IP Banco 12 inválido ({texto}) — campo deixado vazio"
    if ip.is_unspecified:
        return None, f"IP Banco 12 não informado ({texto}) — campo deixado vazio"
    return str(ip), ""


def normalizar_loja_row(row: dict[str, Any]) -> dict[str, Any]:
    """Converte uma linha da planilha (externo ou interno) para os campos do model Loja."""
    ip, _ = normalizar_ip_banco(_get(row, "ip_banco_12", "IP Banco 12", "IP Banco12"))
    return {
        "codigo": _get(row, "codigo", "Java", "Filial"),
        "nome": _get(row, "nome", "Nome loja", "Nome Filial"),
        "hist": _get(row, "hist", "Hist.", "Hist"),
        "endereco": _get(row, "endereco", "Endereço", "Endereco"),
        "bairro": _get(row, "bairro", "Bairro"),
        "cidade": _get(row, "cidade", "Cidade"),
        "uf": _get(row, "uf", "UF").upper(),
        "logomarca": _get(row, "logomarca", "Logomarca").upper(),
        "telefone": normalizar_telefone(_get(row, "telefone", "Telefone")),
        "ip_banco_12": ip,
    }


def colunas_ignoradas(cabecalho: list[str]) -> list[str]:
    return [c for c in cabecalho if c and _chave(c) not in COLUNAS_RECONHECIDAS]


# =========================
# importação
# =========================
def importar_lojas(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Import idempotente por código.
    Retorna: created, updated, unchanged, skipped e avisos (list[Aviso]).
    """
    contagem = {"created": 0, "updated": 0, "unchanged": 0, "skipped": 0}
    avisos: list[Aviso] = []
    vistas: dict[str, int] = {}

    for numero_linha, raw in enumerate(rows, start=2):  # linha 1 = cabeçalho
        dados = normalizar_loja_row(raw)
        codigo = dados.pop("codigo")
        if not codigo:
            contagem["skipped"] += 1
            avisos.append(
                Aviso("", "SEM_CODIGO", f"Linha {numero_linha} sem Filial — ignorada")
            )
            continue
        if codigo in vistas:
            avisos.append(
                Aviso(
                    codigo,
                    "FILIAL_REPETIDA",
                    f"Filial repetida (linhas {vistas[codigo]} e {numero_linha}) — vale a última",
                )
            )
        vistas[codigo] = numero_linha

        _, problema_ip = normalizar_ip_banco(
            _get(raw, "ip_banco_12", "IP Banco 12", "IP Banco12")
        )
        if problema_ip:
            avisos.append(Aviso(codigo, "IP_BANCO_INVALIDO", problema_ip))

        loja, criada = Loja.objects.get_or_create(codigo=codigo, defaults=dados)
        if criada:
            contagem["created"] += 1
            continue
        if any(getattr(loja, campo) != dados[campo] for campo in CAMPOS_LOJA):
            for campo in CAMPOS_LOJA:
                setattr(loja, campo, dados[campo])
            loja.save()  # segmentação não é tocada
            contagem["updated"] += 1
        else:
            contagem["unchanged"] += 1

    return {**contagem, "avisos": avisos}


# =========================
# conferência com as regras de rede
# =========================
def verificar_rede_lojas(rows: list[dict[str, Any]], regras) -> list[Aviso]:
    """
    Confere cada loja da planilha contra as regras de rede (redes/), sem gravar nada:
    - rede da loja calculável (bandeira com regra + Cód. Histórico válido e no limite)
    - duas lojas da mesma bandeira com o mesmo Cód. Histórico (mesma rede)
    - IP Banco 12 dentro da rede da loja e com final .12
    """
    avisos: list[Aviso] = []
    por_rede: dict[tuple[str, str], list[str]] = defaultdict(list)

    for raw in rows:
        dados = normalizar_loja_row(raw)
        codigo, bandeira, hist = dados["codigo"], dados["logomarca"], dados["hist"]
        if not codigo:
            continue
        if hist:
            por_rede[(bandeira, hist)].append(codigo)

        codigo_hist = int(hist) if hist.isdigit() and int(hist) >= 1 else None
        rede = regras.rede_base(bandeira, codigo_hist) if codigo_hist else None
        if rede is None:
            motivo = (
                "Cód. Histórico ausente ou não numérico"
                if codigo_hist is None
                else f"bandeira '{bandeira or '—'}' sem regra ou Cód. Histórico {hist} fora do limite"
            )
            avisos.append(
                Aviso(
                    codigo,
                    "REDE_BASE_NAO_DEFINIDA",
                    f"Rede da loja não calculável: {motivo}",
                )
            )
            continue

        ip = dados["ip_banco_12"]
        if not ip:
            continue
        rede_loja = ipaddress.ip_network(f"{rede}/24")
        esperado = str(rede_loja.network_address + FINAL_IP_BANCO)
        if ipaddress.ip_address(ip) not in rede_loja or ip != esperado:
            avisos.append(
                Aviso(
                    codigo,
                    "IP_BANCO_FORA_DA_REDE",
                    f"IP Banco 12 {ip} não confere com a rede da loja {rede}/24 (esperado {esperado})",
                )
            )

    for (bandeira, hist), codigos in por_rede.items():
        if len(codigos) > 1:
            for codigo in codigos:
                avisos.append(
                    Aviso(
                        codigo,
                        "REDE_COMPARTILHADA",
                        f"{bandeira} Hist {hist} também usado pelas filiais "
                        + ", ".join(c for c in codigos if c != codigo),
                    )
                )
    return avisos
