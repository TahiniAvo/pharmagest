                                                

import django.core.validators
from decimal import Decimal
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
    ]

    operations = [
        migrations.CreateModel(
            name='CommandeAchat',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('numero', models.CharField(blank=True, editable=False, max_length=30, null=True, unique=True, verbose_name='numéro')),
                ('statut', models.CharField(choices=[('brouillon', 'Brouillon'), ('commandee', 'Commandée'), ('partielle', 'Partiellement réceptionnée'), ('recue', 'Entièrement réceptionnée'), ('annulee', 'Annulée')], default='brouillon', max_length=20, verbose_name='statut')),
                ('date_creation', models.DateTimeField(auto_now_add=True, verbose_name='date de création')),
                ('date_commande', models.DateTimeField(blank=True, null=True, verbose_name='date de validation de la commande')),
                ('note', models.TextField(blank=True, verbose_name='note')),
            ],
            options={
                'verbose_name': "commande d'achat",
                'verbose_name_plural': "commandes d'achat",
                'ordering': ['-date_creation'],
                'permissions': [('valider_commande', "Peut valider une commande d'achat"), ('annuler_commande', "Peut annuler une commande d'achat")],
            },
        ),
        migrations.CreateModel(
            name='LigneAchat',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('quantite_commandee', models.PositiveIntegerField(validators=[django.core.validators.MinValueValidator(1)], verbose_name='quantité commandée')),
                ('quantite_recue', models.PositiveIntegerField(default=0, verbose_name='quantité déjà reçue')),
                ('prix_achat_unitaire', models.DecimalField(decimal_places=2, max_digits=12, validators=[django.core.validators.MinValueValidator(Decimal('0'))], verbose_name="prix d'achat unitaire")),
            ],
            options={
                'verbose_name': "ligne d'achat",
                'verbose_name_plural': "lignes d'achat",
            },
        ),
        migrations.CreateModel(
            name='LigneReception',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('quantite_recue', models.PositiveIntegerField(validators=[django.core.validators.MinValueValidator(1)], verbose_name='quantité reçue')),
            ],
            options={
                'verbose_name': 'ligne de réception',
                'verbose_name_plural': 'lignes de réception',
            },
        ),
        migrations.CreateModel(
            name='ReceptionAchat',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('numero', models.CharField(blank=True, editable=False, max_length=30, null=True, unique=True, verbose_name='numéro')),
                ('date_reception', models.DateTimeField(auto_now_add=True, verbose_name='date de réception')),
                ('note', models.TextField(blank=True, verbose_name='note')),
            ],
            options={
                'verbose_name': "réception d'achat",
                'verbose_name_plural': "réceptions d'achat",
                'ordering': ['-date_reception'],
            },
        ),
    ]
