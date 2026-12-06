"""
B4/B5: toda capability exigida por uma view existe no `setup_capabilities`,
e o grupo `tecnico` recebe as do fluxo operacional do Chamado.
"""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase
from django.urls import URLPattern, URLResolver, get_resolver

from iam.decorators import user_has_capability
from iam.execucao_capabilities import (
    CAP_EXECUCAO_CHAMADO_CANCELAR,
    CAP_EXECUCAO_CHAMADO_EDITAR,
    CAP_EXECUCAO_CHAMADO_FINALIZAR,
    CAP_EXECUCAO_SESSAO_TOMAR,
)
from iam.management.commands.setup_capabilities import CAPABILITIES, GRUPOS
from iam.models import Capability, GroupCapability, UserCapability

# Capabilities checadas fora do `required_capability` (user_has_capability direto)
CAPS_USADAS_FORA_DE_VIEW = {
    CAP_EXECUCAO_CHAMADO_EDITAR,
    CAP_EXECUCAO_CHAMADO_FINALIZAR,
    CAP_EXECUCAO_SESSAO_TOMAR,
    CAP_EXECUCAO_CHAMADO_CANCELAR,
    "cadastro.editar",
}

# Ações do fluxo ENVIO que o técnico executa (contexto_base: técnico abre e executa)
CAPS_FLUXO_TECNICO = {
    "execucao.chamado.visualizar",
    "execucao.chamado.criar",
    "execucao.chamado.editar_itens",
    "execucao.chamado_editar",
    "execucao.chamado.editar_referencias",
    "execucao.chamado.confirmar_coleta",
    "execucao.item_configuracao.alterar_status",
    "execucao.evidencia.upload",
    "execucao.evidencia.remover",
    CAP_EXECUCAO_CHAMADO_FINALIZAR,
}


def _caps_das_views(patterns=None) -> dict[str, str]:
    """{capability: nome da view} para toda view roteada com required_capability."""
    if patterns is None:
        patterns = get_resolver().url_patterns
    caps: dict[str, str] = {}
    for p in patterns:
        if isinstance(p, URLResolver):
            caps.update(_caps_das_views(p.url_patterns))
        elif isinstance(p, URLPattern):
            view_class = getattr(p.callback, "view_class", None)
            cap = getattr(view_class, "required_capability", None)
            if cap:
                caps[cap] = view_class.__name__
    return caps


class TestCatalogoDoSetupCobreAsViews(TestCase):
    def test_toda_capability_exigida_por_view_e_criada_no_setup(self) -> None:
        criadas = {code for code, _ in CAPABILITIES}
        exigidas = _caps_das_views()
        self.assertTrue(exigidas, "nenhuma view com required_capability encontrada")

        faltando = {cap: view for cap, view in exigidas.items() if cap not in criadas}
        self.assertEqual(faltando, {})

    def test_capability_checada_direto_no_codigo_e_criada_no_setup(self) -> None:
        criadas = {code for code, _ in CAPABILITIES}
        self.assertEqual(CAPS_USADAS_FORA_DE_VIEW - criadas, set())

    def test_grupos_so_referenciam_capabilities_do_catalogo(self) -> None:
        criadas = {code for code, _ in CAPABILITIES}
        for grupo, caps in GRUPOS.items():
            self.assertEqual(set(caps) - criadas, set(), grupo)

    def test_tecnico_tem_as_capabilities_do_fluxo_operacional(self) -> None:
        self.assertEqual(CAPS_FLUXO_TECNICO - set(GRUPOS["tecnico"]), set())

    def test_administrador_tem_tudo_que_o_tecnico_tem(self) -> None:
        self.assertEqual(set(GRUPOS["tecnico"]) - set(GRUPOS["administrador"]), set())


class TestComandoSetupCapabilities(TestCase):
    def _rodar(self) -> None:
        call_command("setup_capabilities", stdout=open("/dev/null", "w"))

    def test_usuario_do_grupo_tecnico_pode_finalizar_sem_ser_superuser(self) -> None:
        self._rodar()
        user = get_user_model().objects.create_user(username="t1", password="x")
        user.groups.add(Group.objects.get(name="tecnico"))

        self.assertTrue(user_has_capability(user, CAP_EXECUCAO_CHAMADO_FINALIZAR))

    def test_membro_existente_recebe_capability_nova_ao_rodar_de_novo(self) -> None:
        # usuário entrou no grupo antes de a capability existir no grupo
        self._rodar()
        grupo = Group.objects.get(name="tecnico")
        user = get_user_model().objects.create_user(username="t2", password="x")
        user.groups.add(grupo)
        GroupCapability.objects.filter(
            group=grupo, capability__code="execucao.chamado.confirmar_coleta"
        ).delete()
        UserCapability.objects.filter(
            user=user, capability__code="execucao.chamado.confirmar_coleta"
        ).delete()

        self._rodar()

        self.assertTrue(user_has_capability(user, "execucao.chamado.confirmar_coleta"))

    def test_e_idempotente(self) -> None:
        self._rodar()
        n_caps = Capability.objects.count()
        n_gc = GroupCapability.objects.count()
        self._rodar()
        self.assertEqual(Capability.objects.count(), n_caps)
        self.assertEqual(GroupCapability.objects.count(), n_gc)


class TestMigracaoCapabilityFinalizar(TestCase):
    def test_quem_tinha_o_codigo_antigo_recebe_o_novo(self) -> None:
        import importlib

        from django.apps import apps

        mig = importlib.import_module("iam.migrations.0003_unifica_capability_finalizar")
        user = get_user_model().objects.create_user(username="legado", password="x")
        antigo = Capability.objects.create(code="execucao.chamado_finalizar")
        UserCapability.objects.create(user=user, capability=antigo)

        mig.copiar_concessoes(apps, None)

        self.assertTrue(user_has_capability(user, CAP_EXECUCAO_CHAMADO_FINALIZAR))
