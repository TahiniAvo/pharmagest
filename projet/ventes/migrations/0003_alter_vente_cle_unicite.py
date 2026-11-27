                                                

import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('ventes', '0002_alter_vente_options'),
    ]

    operations = [
        migrations.AlterField(
            model_name='vente',
            name='cle_unicite',
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True, verbose_name='Clé anti-doublon'),
        ),
    ]
