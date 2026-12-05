import pytest
from django.urls import reverse

from cadastro.models import Categoria, Equipamento, TipoEquipamento


@pytest.mark.django_db
def test_quando_equipamento_valido_entao_ajax_retorna_tipos_da_categoria(
    client, django_user_model
):
    # login obrigatório; nenhuma capability de cadastro (o técnico do chamado avulso usa)
    client.force_login(
        django_user_model.objects.create_user(username="tecnico", password="x")
    )
    cat = Categoria.objects.create(nome="Monitores")

    eq = Equipamento.objects.create(
        nome="micro",
        codigo="11740-000",
        categoria=cat,
    )

    t1 = TipoEquipamento.objects.create(
        categoria=cat,
        nome="LCD",
        codigo="LCD",
        disponivel=True,
    )
    t2 = TipoEquipamento.objects.create(
        categoria=cat,
        nome="Touch",
        codigo="TOUCH",
        disponivel=True,
    )

    url = reverse("registry:ajax_tipos_por_equipamento")

    resp = client.get(
        url,
        {"equipamento_id": eq.id},
        HTTP_X_REQUESTED_WITH="XMLHttpRequest",
    )

    assert resp.status_code == 200
    data = resp.json()

    assert {d["id"] for d in data} == {t1.id, t2.id}
    assert {d["nome"] for d in data} == {"LCD", "Touch"}


@pytest.mark.django_db
def test_quando_tipo_indisponivel_entao_ajax_nao_lista(client, django_user_model):
    client.force_login(
        django_user_model.objects.create_user(username="tecnico", password="x")
    )
    cat = Categoria.objects.create(nome="Micros")
    eq = Equipamento.objects.create(nome="Micro", categoria=cat)
    TipoEquipamento.objects.create(categoria=cat, nome="PDV", disponivel=True)
    TipoEquipamento.objects.create(categoria=cat, nome="Antigo", disponivel=False)

    resp = client.get(
        reverse("registry:ajax_tipos_por_equipamento"), {"equipamento_id": eq.id}
    )

    assert [d["nome"] for d in resp.json()] == ["PDV"]


@pytest.mark.django_db
def test_quando_anonimo_entao_redireciona_para_login(client):
    cat = Categoria.objects.create(nome="Micros")
    eq = Equipamento.objects.create(nome="Micro", categoria=cat)

    resp = client.get(
        reverse("registry:ajax_tipos_por_equipamento"), {"equipamento_id": eq.id}
    )

    assert resp.status_code == 302
    assert "/login/" in resp["Location"]
