                                                

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('ventes', '0001_initial'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='vente',
            options={'ordering': ['-date_vente'], 'permissions': [('annuler_vente', 'Peut annuler une vente')], 'verbose_name': 'vente', 'verbose_name_plural': 'ventes'},
        ),
    ]
