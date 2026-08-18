from django.db import migrations

def migrate_student_house_and_assigned_by(apps, schema_editor):
    Student = apps.get_model('controller', 'Student')
    LeaderProfile = apps.get_model('controller', 'LeaderProfile')
    User = apps.get_model('auth', 'User')

    for s in Student.objects.all():
        if not s.house:
            continue
        # Check if s.house matches a User username
        user = User.objects.filter(username__iexact=s.house).first()
        if user:
            s.assigned_by = user
            lp = LeaderProfile.objects.filter(user=user, fest=s.fest).first() or LeaderProfile.objects.filter(user=user).first()
            if lp and lp.house:
                s.house = lp.house
            s.save(update_fields=['assigned_by', 'house'])


def reverse_migration(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('controller', '0075_remove_student_scode'),
    ]

    operations = [
        migrations.RunPython(migrate_student_house_and_assigned_by, reverse_migration),
    ]
