"""
Apoio aos testes do gate de rede na abertura (ADR-071).

Usa somente as regras FICTÍCIAS de `redes/regras/regras-rede.example.json`:
- Loja BANDEIRA_A, hist "1", SEGMENTADO → rede base 10.100.1.0
- SRV   (OFFSET_FIXO, final 5, /26, gw .62, hostname SRV01; instância 2 → final 6, SRV02)
- EST   (SEQUENCIAL 10–19, reservado 15, /26, gw .62, hostname EST{nn})
- PERIF (FAIXA 70–80, /27, gw .94, sem hostname na regra)
- PEND  (regra com pendência PEN-001)
"""

from __future__ import annotations

from pathlib import Path

from cadastro.models import Loja

REGRAS_EXEMPLO = str(
    Path(__file__).resolve().parents[2]
    / "redes"
    / "regras"
    / "regras-rede.example.json"
)

MASCARA_26 = "255.255.255.192"
MASCARA_27 = "255.255.255.224"
GATEWAY_GRP1 = "10.100.1.62"
GATEWAY_GRP2 = "10.100.1.94"

# Dados de rede corretos por chave (para a loja de exemplo)
REDE_SRV_OK = {
    "numero_logico": 1,
    "ip": "10.100.1.5",
    "mascara": MASCARA_26,
    "gateway": GATEWAY_GRP1,
    "hostname": "SRV01",
}
REDE_EST3_OK = {
    "numero_logico": 3,
    "ip": "10.100.1.12",
    "mascara": MASCARA_26,
    "gateway": GATEWAY_GRP1,
    "hostname": "EST03",
}
REDE_PERIF_OK = {
    "numero_logico": 1,
    "ip": "10.100.1.72",
    "mascara": MASCARA_27,
    "gateway": GATEWAY_GRP2,
    "hostname": "",
}


def criar_loja_segmentada(codigo: str = "LR1") -> Loja:
    return Loja.objects.create(
        codigo=codigo,
        nome="Loja Rede Exemplo",
        logomarca="BANDEIRA_A",
        hist="1",
        segmentacao=Loja.Segmentacao.SEGMENTADO,
    )


def post_rede(
    item_id: int, numero: int | None, *, marcar: bool = True, **adulterados
) -> dict:
    """
    POST do setup para um item (ADR-075): o técnico envia só o Nº.
    `adulterados` simula um navegador que envia IP/máscara/gateway/hostname (devem ser ignorados).
    """
    post = {}
    if marcar:
        post[f"deve_configurar_{item_id}"] = "on"
    if numero is not None:
        post[f"numero_logico_{item_id}"] = str(numero)
    for campo, valor in adulterados.items():
        post[f"{campo}_{item_id}"] = str(valor)
    return post
