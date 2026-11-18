                                                

from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
    ]

    operations = [
        migrations.CreateModel(
            name='JournalAudit',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('action', models.CharField(choices=[('connexion', 'Connexion'), ('deconnexion', 'Déconnexion'), ('creation', 'Création'), ('modification', 'Modification'), ('archivage', 'Archivage'), ('validation', 'Validation'), ('annulation', 'Annulation'), ('stock', 'Opération de stock'), ('autre', 'Autre')], max_length=20, verbose_name='action')),
                ('modele', models.CharField(blank=True, max_length=100, verbose_name='modèle concerné')),
                ('objet_id', models.CharField(blank=True, max_length=50, verbose_name="identifiant de l'objet")),
                ('description', models.TextField(blank=True, verbose_name='description')),
                ('adresse_ip', models.GenericIPAddressField(blank=True, null=True, verbose_name='adresse IP')),
                ('date_action', models.DateTimeField(auto_now_add=True, verbose_name='date')),
            ],
            options={
                'verbose_name': "entrée du journal d'audit",
                'verbose_name_plural': "journal d'audit",
                'ordering': ['-date_action'],
            },
        ),
    ]
