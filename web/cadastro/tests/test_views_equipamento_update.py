# web/cadastro/tests/test_views_equipamento_update.py
"""
Edição de Equipamento pela interface (RF-01).

Bloco C: T01–T09b.
Cobre o template `equipamentos_form.html` (A01), a regra de categoria protegida
(ADR-065) exposta na tela e as guardas do fluxo de persistência existente.
"""
from __future__ import annotations

from cadastro.models import Categoria, Equipamento, ItemKit, Kit, TipoEquipamento
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from iam.models import Capability, UserCapability

def grant_cap(user, code: str) -> None:
    cap, _ = Capability.objects.get_or_create(code=code)
    UserCapability.objects.get_or_create(user=user, capability=cap)


class EquipamentoUpdateBase(TestCase):
    def setUp(self) -> None:
        self.user = get_user_model().objects.create_user(username="editor", password="x")
        grant_cap(self.user, "cadastro.visualizar")
        grant_cap(self.user, "cadastro.editar")
        self.client.force_login(self.user)

        self.categoria = Categoria.objects.create(nome="Impressoras")
        self.outra_categoria = Categoria.objects.create(nome="Monitores")
        self.equipamento = Equipamento.objects.create(
            nome="Impressora",
            categoria=self.categoria,
            tem_ativo=True,
            configuravel=False,
        )
        self.codigo_original = self.equipamento.codigo
        self.url = reverse("registry:equipamento_update", args=[self.equipamento.pk])

    def _dados(self, **override) -> dict:
        dados = {
            "nome": self.equipamento.nome,
            "categoria": self.equipamento.categoria_id,
        }
        if self.equipamento.tem_ativo:
            dados["tem_ativo"] = "on"
        if self.equipamento.configuravel:
            dados["configuravel"] = "on"
        dados.update(override)
        return {k: v for k, v in dados.items() if v is not None}


class TestEquipamentoUpdateGet(EquipamentoUpdateBase):
    """T01 / T02 — acesso e carregamento dos dados atuais."""

    def test_quando_usuario_com_cadastro_editar_entao_get_retorna_200(self) -> None:
        resp = self.client.get(self.url)

        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, "cadastro/equipamentos_form.html")

    def test_quando_abrir_edicao_entao_formulario_vem_preenchido(self) -> None:
        resp = self.client.get(self.url)

        form = resp.context["form"]
        self.assertEqual(form.initial["nome"], "Impressora")
        self.assertEqual(form.initial["categoria"], self.categoria.pk)
        self.assertTrue(form.initial["tem_ativo"])
        self.assertFalse(form.initial["configuravel"])

    def test_quando_abrir_edicao_entao_codigo_exibido_somente_leitura(self) -> None:
        resp = self.client.get(self.url)

        self.assertContains(resp, self.codigo_original)
        self.assertNotContains(resp, 'name="codigo"')

    def test_quando_equipamento_vinculado_entao_exibe_aviso_de_categoria_bloqueada(
        self,
    ) -> None:
        tipo = TipoEquipamento.objects.create(categoria=self.categoria, nome="Cupom")
        kit = Kit.objects.create(nome="Kit Abertura")
        ItemKit.objects.create(kit=kit, equipamento=self.equipamento, tipo=tipo, quantidade=1)

        resp = self.client.get(self.url)

        self.assertTrue(resp.context["categoria_protegida"])
        self.assertContains(resp, "a categoria não pode ser alterada")

    def test_quando_equipamento_sem_vinculos_entao_nao_exibe_aviso(self) -> None:
        resp = self.client.get(self.url)

        self.assertFalse(resp.context["categoria_protegida"])
        self.assertNotContains(resp, "a categoria não pode ser alterada")


class TestEquipamentoUpdatePost(EquipamentoUpdateBase):
    """T03–T07 — persistência (guardas do fluxo existente)."""

    def test_quando_alterar_nome_entao_persiste_e_redireciona(self) -> None:
        resp = self.client.post(self.url, self._dados(nome="Impressora Térmica"))

        self.assertRedirects(
            resp, reverse("registry:equipamento_list"), fetch_redirect_response=False
        )
        self.equipamento.refresh_from_db()
        self.assertEqual(self.equipamento.nome, "Impressora Térmica")

    def test_quando_sem_vinculos_entao_permite_alterar_categoria(self) -> None:
        self.client.post(self.url, self._dados(categoria=self.outra_categoria.pk))

        self.equipamento.refresh_from_db()
        self.assertEqual(self.equipamento.categoria, self.outra_categoria)

    def test_quando_desmarcar_tem_ativo_entao_persiste(self) -> None:
        self.client.post(self.url, self._dados(tem_ativo=None))

        self.equipamento.refresh_from_db()
        self.assertFalse(self.equipamento.tem_ativo)

    def test_quando_marcar_configuravel_entao_persiste(self) -> None:
        self.client.post(self.url, self._dados(configuravel="on"))

        self.equipamento.refresh_from_db()
        self.assertTrue(self.equipamento.configuravel)

    def test_quando_enviar_codigo_entao_codigo_original_e_preservado(self) -> None:
        self.client.post(self.url, self._dados(codigo="EQP-999999", nome="Outro"))

        self.equipamento.refresh_from_db()
        self.assertEqual(self.equipamento.codigo, self.codigo_original)
        self.assertEqual(self.equipamento.nome, "Outro")

    def test_quando_salvar_entao_exibe_mensagem_de_sucesso(self) -> None:
        resp = self.client.post(self.url, self._dados(nome="Impressora 2"), follow=True)

        mensagens = [str(m) for m in resp.context["messages"]]
        self.assertIn("Equipamento atualizado com sucesso.", mensagens)


class TestEquipamentoUpdatePermissao(EquipamentoUpdateBase):
    """T08 — sem `cadastro.editar` → 403 (guarda)."""

    def setUp(self) -> None:
        super().setUp()
        leitor = get_user_model().objects.create_user(username="leitor", password="x")
        grant_cap(leitor, "cadastro.visualizar")
        self.client.force_login(leitor)

    def test_quando_sem_cadastro_editar_entao_get_retorna_403(self) -> None:
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_quando_sem_cadastro_editar_entao_post_retorna_403_e_nao_persiste(
        self,
    ) -> None:
        resp = self.client.post(self.url, self._dados(nome="Hack"))

        self.assertEqual(resp.status_code, 403)
        self.equipamento.refresh_from_db()
        self.assertEqual(self.equipamento.nome, "Impressora")


class TestEquipamentoUpdateInvalido(EquipamentoUpdateBase):
    """T09 / T09b — dados inválidos e categoria protegida."""

    def test_quando_nome_vazio_entao_reexibe_formulario_com_erro(self) -> None:
        resp = self.client.post(self.url, self._dados(nome=""))

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.context["form"].errors.get("nome"))
        self.equipamento.refresh_from_db()
        self.assertEqual(self.equipamento.nome, "Impressora")

    def test_quando_trocar_categoria_com_vinculos_entao_exibe_erro_e_nao_persiste(
        self,
    ) -> None:
        tipo = TipoEquipamento.objects.create(categoria=self.categoria, nome="Cupom")
        kit = Kit.objects.create(nome="Kit Abertura")
        ItemKit.objects.create(kit=kit, equipamento=self.equipamento, tipo=tipo, quantidade=1)

        resp = self.client.post(self.url, self._dados(categoria=self.outra_categoria.pk))

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.context["form"].errors.get("categoria"))
        self.equipamento.refresh_from_db()
        self.assertEqual(self.equipamento.categoria, self.categoria)
