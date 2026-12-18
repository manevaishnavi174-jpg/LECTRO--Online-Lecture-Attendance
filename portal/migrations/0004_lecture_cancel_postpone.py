from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("portal", "0003_lecture_duration_minutes"),
    ]

    operations = [
        migrations.AddField(
            model_name="lecture",
            name="is_cancelled",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="lecture",
            name="is_postponed",
            field=models.BooleanField(default=False),
        ),
    ]
