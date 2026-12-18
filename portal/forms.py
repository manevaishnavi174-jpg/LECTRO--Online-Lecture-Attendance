from django import forms
from django.contrib.auth.models import User
from django.utils import timezone

from .models import (
    Attendance,
    ClassGroup,
    Homework,
    Lecture,
    MEET_PREFIX,
    Subject,
    Teacher,
    TeachingAssignment,
)


def validate_meet(url):
    if not url.startswith(MEET_PREFIX):
        raise forms.ValidationError(
            "Enter a Google Meet link starting with " + MEET_PREFIX
        )
    return url


class StudentAttendanceForm(forms.ModelForm):
    class Meta:
        model = Attendance
        fields = ["student_name", "personal_no"]
        labels = {"student_name": "Full Name", "personal_no": "Ticket No."}
        widgets = {
            "student_name": forms.TextInput(attrs={"placeholder": "Enter full name"}),
            "personal_no": forms.TextInput(
                attrs={
                    "placeholder": "Enter Ticket No.",
                    "inputmode": "numeric",
                    "pattern": "[0-9]+",
                    "title": "Enter digits only",
                }
            ),
        }

    def clean_student_name(self):
        return " ".join(self.cleaned_data["student_name"].split())

    def clean_personal_no(self):
        number = self.cleaned_data["personal_no"].strip()
        if not number.isdigit():
            raise forms.ValidationError("Ticket Number must contain digits only.")
        return number

    # The (lecture, personal_no) uniqueness is handled in the view,
    # because the lecture is not a field on this form.
    def validate_unique(self):
        pass


class AssignmentForm(forms.Form):
    subject = forms.ModelChoiceField(queryset=Subject.objects.all())
    meet_link = forms.URLField(
        label="Reusable Google Meet link",
        widget=forms.URLInput(attrs={"placeholder": "https://meet.google.com/abc-defg-hij"}),
    )

    def clean_meet_link(self):
        return validate_meet(self.cleaned_data["meet_link"].strip())


class LectureForm(forms.Form):
    teacher = forms.ModelChoiceField(queryset=Teacher.objects.all(), label="Teacher")
    subject = forms.ModelChoiceField(queryset=Subject.objects.all())
    class_group = forms.ModelChoiceField(
        queryset=ClassGroup.objects.all(), required=False, label="Class / Group"
    )
    lecture_date = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        initial=timezone.localdate,
    )
    start_time = forms.TimeField(
        widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
        initial=lambda: timezone.localtime().strftime("%H:%M"),
    )
    meet_link = forms.URLField(
        required=False,
        label="Google Meet link",
        help_text="Paste the Meet link once. It is saved for this teacher + subject. "
        "Leave empty to use the already saved link.",
        widget=forms.URLInput(attrs={"placeholder": "https://meet.google.com/abc-defg-hij"}),
    )

    def __init__(self, *args, show_teacher=False, **kwargs):
        super().__init__(*args, **kwargs)
        if not show_teacher:
            del self.fields["teacher"]

    def clean_meet_link(self):
        link = self.cleaned_data.get("meet_link", "").strip()
        return validate_meet(link) if link else ""


class LectureTimeForm(forms.Form):
    """Change the date / start time of a lecture that has not been stopped."""

    lecture_date = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        label="Lecture date",
    )
    start_time = forms.TimeField(
        widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
        label="Start time",
    )

    def clean_lecture_date(self):
        d = self.cleaned_data["lecture_date"]
        if d < timezone.localdate():
            raise forms.ValidationError("The date cannot be in the past.")
        return d


class PostponeForm(LectureTimeForm):
    """Postpone = move the lecture to a new date/time that is still in the future."""

    def clean(self):
        data = super().clean()
        d, t = data.get("lecture_date"), data.get("start_time")
        if d and t:
            from datetime import datetime
            if timezone.make_aware(datetime.combine(d, t)) <= timezone.now():
                raise forms.ValidationError("Choose a date and time in the future to postpone.")
        return data


class TeacherCreateForm(forms.Form):
    display_name = forms.CharField(max_length=120, label="Teacher name")
    username = forms.CharField(max_length=150)
    password = forms.CharField(min_length=4, widget=forms.PasswordInput)

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("This username is already taken.")
        return username


class SubjectForm(forms.ModelForm):
    class Meta:
        model = Subject
        fields = ["name", "code"]


class ClassGroupForm(forms.ModelForm):
    class Meta:
        model = ClassGroup
        fields = ["name"]
        labels = {"name": "Class / Group name"}


MAX_UPLOAD_MB = 5
ALLOWED_UPLOAD_EXT = (".pdf", ".doc", ".docx", ".txt", ".jpg", ".jpeg", ".png", ".zip", ".ppt", ".pptx", ".xls", ".xlsx")


def check_upload(f):
    """Shared size / type check for homework files."""
    if f is None:
        return f
    if f.size > MAX_UPLOAD_MB * 1024 * 1024:
        raise forms.ValidationError(f"File is too big. Maximum is {MAX_UPLOAD_MB} MB.")
    if not f.name.lower().endswith(ALLOWED_UPLOAD_EXT):
        raise forms.ValidationError(
            "Allowed file types: " + ", ".join(e.lstrip(".") for e in ALLOWED_UPLOAD_EXT)
        )
    return f


class HomeworkForm(forms.ModelForm):
    class Meta:
        model = Homework
        fields = ["subject", "class_group", "title", "description", "due_date", "max_marks", "attachment"]
        labels = {"class_group": "Class / Group (optional)", "attachment": "Question file (optional)"}
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "due_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, subjects=None, **kwargs):
        super().__init__(*args, **kwargs)
        if subjects is not None:
            self.fields["subject"].queryset = subjects
        self.fields["max_marks"].widget.attrs["min"] = 1

    def clean_max_marks(self):
        value = self.cleaned_data["max_marks"]
        if value < 1:
            raise forms.ValidationError("Maximum marks must be at least 1.")
        return value

    def clean_attachment(self):
        return check_upload(self.cleaned_data.get("attachment"))


class HomeworkSubmissionForm(forms.Form):
    """Student only confirms that the homework is completed (no upload / no answer)."""

    student_name = forms.CharField(max_length=150, label="Full Name")
    personal_no = forms.CharField(
        max_length=30,
        label="Ticket No.",
        widget=forms.TextInput(attrs={"inputmode": "numeric", "pattern": "[0-9]+", "title": "Enter digits only"}),
    )
    confirm = forms.BooleanField(
        required=True,
        label="I confirm that I have completed this assignment",
        error_messages={"required": "Please tick the box to confirm you have completed the assignment."},
    )

    def clean_student_name(self):
        return " ".join(self.cleaned_data["student_name"].split())

    def clean_personal_no(self):
        number = self.cleaned_data["personal_no"].strip()
        if not number.isdigit():
            raise forms.ValidationError("Ticket Number must contain digits only.")
        return number
