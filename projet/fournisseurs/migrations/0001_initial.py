                                                

from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
    ]

    operations = [
        migrations.CreateModel(
            name='Fournisseur',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('nom', models.CharField(max_length=150, unique=True, verbose_name='nom ou raison sociale')),
                ('adresse', models.CharField(blank=True, max_length=255, verbose_name='adresse')),
                ('telephone', models.CharField(blank=True, max_length=30, verbose_name='téléphone')),
                ('email', models.EmailField(blank=True, max_length=254, verbose_name='adresse e-mail')),
                ('numero_fiscal', models.CharField(blank=True, max_length=50, verbose_name='numéro fiscal (NIF/STAT)')),
                ('contact_principal', models.CharField(blank=True, max_length=100, verbose_name='contact principal')),
                ('actif', models.BooleanField(default=True, verbose_name='actif')),
                ('date_creation', models.DateTimeField(auto_now_add=True, verbose_name='date de création')),
            ],
            options={
                'verbose_name': 'fournisseur',
                'verbose_name_plural': 'fournisseurs',
                'ordering': ['nom'],
            },
        ),
    ]
