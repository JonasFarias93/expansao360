"""
ADR-077: alinha o status com a autoria já gravada.

Até aqui o botão "Marcar configurado" gravava só configurado_em/por, deixando o status em
AGUARDANDO (por isso o progresso e a fila não contavam o item). Item com autoria passa a
CONFIGURADO. Item CONFIGURADO sem autoria fica como está (não há data para inventar).
"""

from django.db import migrations


def sincronizar_status(apps, schema_editor):
    InstalacaoItem = apps.get_model("chamados", "InstalacaoItem")
    (
        InstalacaoItem.objects.filter(configurado_em__isnull=False)
        .exclude(status_configuracao="CONFIGURADO")
        .update(status_configuracao="CONFIGURADO")
    )


class Migration(migrations.Migration):
    dependencies = [
        ("chamados", "0007_mac_ativo"),
    ]

    operations = [
        migrations.RunPython(sincronizar_status, migrations.RunPython.noop),
    ]
