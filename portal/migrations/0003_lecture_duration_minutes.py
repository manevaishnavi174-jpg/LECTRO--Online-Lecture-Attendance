from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("portal", "0002_homework"),
    ]

    operations = [
        migrations.AddField(
            model_name="lecture",
            name="duration_minutes",
            field=models.PositiveIntegerField(
                default=60,
                help_text="How long the lecture runs. Attendance closes automatically after this.",
            ),
        ),
    ]
