from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("portal", "0005_lecture_ended_at"),
    ]

    operations = [
        migrations.AddField(
            model_name="lecture",
            name="joined_at",
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
    ]
