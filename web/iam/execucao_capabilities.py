from __future__ import annotations

CAP_EXECUCAO_CHAMADO_VER = "execucao.chamado_ver"
CAP_EXECUCAO_CHAMADO_EDITAR = "execucao.chamado_editar"
# B4: mesmo código criado pelo setup_capabilities e dado aos grupos.
# O antigo "execucao.chamado_finalizar" é migrado (iam/migrations/0003).
CAP_EXECUCAO_CHAMADO_FINALIZAR = "execucao.chamado.finalizar"
CAP_EXECUCAO_SESSAO_TOMAR = "execucao.sessao_tomar"
CAP_EXECUCAO_CHAMADO_CANCELAR = "execucao.chamado.cancelar"

EXECUCAO_CAPABILITIES: list[str] = [
    CAP_EXECUCAO_CHAMADO_VER,
    CAP_EXECUCAO_CHAMADO_EDITAR,
    CAP_EXECUCAO_CHAMADO_FINALIZAR,
    CAP_EXECUCAO_SESSAO_TOMAR,
]

# Papéis base (contrato do produto)
ROLE_TECNICO: list[str] = [
    CAP_EXECUCAO_CHAMADO_VER,
    CAP_EXECUCAO_CHAMADO_EDITAR,
]

ROLE_COORDENADOR: list[str] = [
    CAP_EXECUCAO_CHAMADO_VER,
    CAP_EXECUCAO_CHAMADO_EDITAR,
    CAP_EXECUCAO_CHAMADO_FINALIZAR,
]

ROLE_ADMIN_OPERACIONAL: list[str] = [
    CAP_EXECUCAO_CHAMADO_VER,
    CAP_EXECUCAO_CHAMADO_EDITAR,
    CAP_EXECUCAO_CHAMADO_FINALIZAR,
    CAP_EXECUCAO_SESSAO_TOMAR,
]
