import django.core.validators
import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("portal", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="Homework",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=200)),
                ("description", models.TextField(blank=True)),
                ("due_date", models.DateField(blank=True, null=True)),
                ("max_marks", models.PositiveIntegerField(default=10)),
                ("attachment", models.FileField(blank=True, upload_to="homework/attachments/%Y/%m/")),
                ("submit_code", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("is_open", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("class_group", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="portal.classgroup")),
                ("subject", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to="portal.subject")),
                ("teacher", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="homeworks", to="portal.teacher")),
            ],
            options={
                "ordering": ["-created_at"],
            },
        ),
        migrations.CreateModel(
            name="HomeworkSubmission",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("student_name", models.CharField(max_length=150)),
                ("personal_no", models.CharField(max_length=30, validators=[django.core.validators.RegexValidator("^[0-9]+$", "Digits only.")])),
                ("answer_text", models.TextField(blank=True)),
                ("file", models.FileField(blank=True, upload_to="homework/submissions/%Y/%m/")),
                ("marks", models.DecimalField(blank=True, decimal_places=1, max_digits=6, null=True)),
                ("remarks", models.CharField(blank=True, max_length=200)),
                ("submitted_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("homework", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="submissions", to="portal.homework")),
            ],
            options={
                "ordering": ["personal_no"],
                "unique_together": {("homework", "personal_no")},
            },
        ),
    ]
