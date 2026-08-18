import django.db.models.deletion
from django.db import migrations, models

class Migration(migrations.Migration):

    dependencies = [
        ('controller', '0056_controllerprofile_house_alter_leaderprofile_house_and_more'),
    ]

    operations = [
        migrations.AlterUniqueTogether(
            name='programlimit',
            unique_together=set(),
        ),
        migrations.RemoveField(
            model_name='controllerprofile',
            name='category',
        ),
        migrations.RemoveField(
            model_name='leaderprofile',
            name='category',
        ),
        migrations.RemoveField(
            model_name='program',
            name='category',
        ),
        migrations.RemoveField(
            model_name='programlimit',
            name='category',
        ),
        migrations.RemoveField(
            model_name='student',
            name='category',
        ),
        migrations.RenameField(
            model_name='controllerprofile',
            old_name='category_fk',
            new_name='category',
        ),
        migrations.RenameField(
            model_name='leaderprofile',
            old_name='category_fk',
            new_name='category',
        ),
        migrations.RenameField(
            model_name='program',
            old_name='category_fk',
            new_name='category',
        ),
        migrations.RenameField(
            model_name='programlimit',
            old_name='category_fk',
            new_name='category',
        ),
        migrations.RenameField(
            model_name='student',
            old_name='category_fk',
            new_name='category',
        ),
        migrations.AlterUniqueTogether(
            name='programlimit',
            unique_together={('section', 'category', 'target_field', 'target_value')},
        ),
    ]
