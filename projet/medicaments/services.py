

def medicament_utilise(medicament):
    for relation in medicament._meta.related_objects:
        if relation.related_model.objects.filter(**{relation.field.name: medicament}).exists():
            return True
    return False


def supprimer_ou_archiver(medicament):
    if medicament_utilise(medicament):
        medicament.actif = False
        medicament.save(update_fields=["actif"])
        return "archive"
    medicament.delete()
    return "supprime"