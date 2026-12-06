"""
B4: a view de finalizar passou a exigir "execucao.chamado.finalizar" (o código que o
setup_capabilities cria e dá aos grupos). Quem tinha o código antigo
"execucao.chamado_finalizar" recebe o novo, para não perder acesso.
O código antigo não é apagado aqui (a renomeação do catálogo é a Fase 7).
"""

from django.db import migrations

ANTIGO = "execucao.chamado_finalizar"
NOVO = "execucao.chamado.finalizar"


def copiar_concessoes(apps, schema_editor):
    Capability = apps.get_model("iam", "Capability")
    UserCapability = apps.get_model("iam", "UserCapability")
    GroupCapability = apps.get_model("iam", "GroupCapability")

    antigo = Capability.objects.filter(code=ANTIGO).first()
    if antigo is None:
        return
    novo, _ = Capability.objects.get_or_create(
        code=NOVO, defaults={"description": "Finalizar chamado com gates cumpridos"}
    )
    for uc in UserCapability.objects.filter(capability=antigo):
        UserCapability.objects.get_or_create(user_id=uc.user_id, capability=novo)
    for gc in GroupCapability.objects.filter(capability=antigo):
        GroupCapability.objects.get_or_create(group_id=gc.group_id, capability=novo)


class Migration(migrations.Migration):
    dependencies = [("iam", "0002_add_group_capability")]

    operations = [migrations.RunPython(copiar_concessoes, migrations.RunPython.noop)]
