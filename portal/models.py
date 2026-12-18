import uuid
from datetime import datetime

from django.contrib.auth.models import User
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone

MEET_PREFIX = "https://meet.google.com/"


def format_minutes(minutes):
    """90 -> '1h 30m', 45 -> '45m', 0 -> '0m', None -> '-'."""
    if minutes is None:
        return "-"
    minutes = int(minutes)
    hours, mins = divmod(minutes, 60)
    if hours:
        return f"{hours}h {mins:02d}m"
    return f"{mins}m"


def default_start_time():
    return timezone.localtime().time().replace(second=0, microsecond=0)


class Teacher(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    display_name = models.CharField(max_length=120)

    def __str__(self):
        return self.display_name


class Subject(models.Model):
    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=30, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ClassGroup(models.Model):
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class TeachingAssignment(models.Model):
    """A teacher teaches a subject and has ONE reusable Google Meet link for it."""

    teacher = models.ForeignKey(
        Teacher, on_delete=models.CASCADE, related_name="assignments"
    )
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE)
    meet_link = models.URLField(
        max_length=300,
        help_text="Reusable Google Meet link, e.g. https://meet.google.com/abc-defg-hij",
    )

    class Meta:
        unique_together = ("teacher", "subject")
        ordering = ["subject__name"]

    def __str__(self):
        return f"{self.teacher} - {self.subject}"


class Lecture(models.Model):
    teacher = models.ForeignKey(
        Teacher, on_delete=models.CASCADE, related_name="lectures"
    )
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT)
    class_group = models.ForeignKey(
        ClassGroup, on_delete=models.SET_NULL, null=True, blank=True
    )
    lecture_date = models.DateField(default=timezone.localdate)
    start_time = models.TimeField(default=default_start_time)
    meet_url = models.URLField(max_length=300)
    duration_minutes = models.PositiveIntegerField(
        default=60, help_text="How long the lecture runs. Attendance closes automatically after this."
    )  # no longer used; kept so the existing database column stays valid
    attendance_code = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    is_open = models.BooleanField(default=True)
    is_cancelled = models.BooleanField(default=False)
    is_postponed = models.BooleanField(default=False)
    # Moment the teacher clicked "Join Meet" in the portal, and the moment they stopped
    # attendance. Together they give the time the lecture actually ran.
    joined_at = models.DateTimeField(null=True, blank=True, editable=False)
    ended_at = models.DateTimeField(null=True, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-lecture_date", "-start_time"]

    @property
    def start_datetime(self):
        return timezone.make_aware(datetime.combine(self.lecture_date, self.start_time))

    @property
    def status(self):
        """cancelled / closed / postponed / upcoming / open.
        'open' from the start time until the teacher stops attendance; 'closed' once stopped
        (or automatically when the lecture day is over)."""
        if self.is_cancelled:
            return "cancelled"
        if not self.is_open or timezone.localdate() > self.lecture_date:
            return "closed"
        if timezone.now() < self.start_datetime:
            return "postponed" if self.is_postponed else "upcoming"
        return "open"

    @property
    def conducted_minutes(self):
        """Minutes the lecture actually ran: from the moment the teacher joined the Meet
        (falls back to the scheduled start if they never joined through the portal) until
        they stopped attendance. None while it is still running, if cancelled, or if it
        closed without being stopped."""
        if self.is_cancelled or self.ended_at is None:
            return None
        begin = self.joined_at or self.start_datetime
        seconds = (self.ended_at - begin).total_seconds()
        return max(0, int(round(seconds / 60)))

    @property
    def conducted_display(self):
        return format_minutes(self.conducted_minutes)

    @property
    def status_label(self):
        return self.status.upper()

    @property
    def accepts_attendance(self):
        return self.status == "open"

    def __str__(self):
        return f"{self.subject} - {self.lecture_date}"


class Attendance(models.Model):
    lecture = models.ForeignKey(
        Lecture, on_delete=models.CASCADE, related_name="records"
    )
    student_name = models.CharField(max_length=150)
    # Stored as text so leading zeros (e.g. 00125) are preserved.
    personal_no = models.CharField(
        max_length=30,
        validators=[RegexValidator(r"^[0-9]+$", "Digits only.")],
    )
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("lecture", "personal_no")
        ordering = ["submitted_at"]

    def __str__(self):
        return f"{self.student_name} ({self.personal_no})"



class Homework(models.Model):
    """Homework / assignment given by a teacher for a subject."""

    teacher = models.ForeignKey(
        Teacher, on_delete=models.CASCADE, related_name="homeworks"
    )
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE)
    class_group = models.ForeignKey(
        ClassGroup, on_delete=models.SET_NULL, null=True, blank=True
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    due_date = models.DateField(null=True, blank=True)
    max_marks = models.PositiveIntegerField(default=10)
    attachment = models.FileField(upload_to="homework/attachments/%Y/%m/", blank=True)
    submit_code = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    is_open = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} ({self.subject})"


class HomeworkSubmission(models.Model):
    homework = models.ForeignKey(
        Homework, on_delete=models.CASCADE, related_name="submissions"
    )
    student_name = models.CharField(max_length=150)
    personal_no = models.CharField(
        max_length=30,
        validators=[RegexValidator(r"^[0-9]+$", "Digits only.")],
    )
    answer_text = models.TextField(blank=True)
    file = models.FileField(upload_to="homework/submissions/%Y/%m/", blank=True)
    marks = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)
    remarks = models.CharField(max_length=200, blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("homework", "personal_no")
        ordering = ["personal_no"]

    def __str__(self):
        return f"{self.student_name} ({self.personal_no}) - {self.homework.title}"
