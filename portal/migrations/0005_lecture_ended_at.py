from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("portal", "0004_lecture_cancel_postpone"),
    ]

    operations = [
        migrations.AddField(
            model_name="lecture",
            name="ended_at",
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
    ]
