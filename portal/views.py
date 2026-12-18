import ipaddress
import os
from decimal import Decimal, InvalidOperation
from urllib.parse import urlparse

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Count, Q
from django.db.models.deletion import ProtectedError
from pathlib import Path
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_time
from django.views.decorators.http import require_POST
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from .forms import (
    AssignmentForm,
    ClassGroupForm,
    HomeworkForm,
    HomeworkSubmissionForm,
    LectureForm,
    LectureTimeForm,
    PostponeForm,
    StudentAttendanceForm,
    SubjectForm,
    TeacherCreateForm,
)
from .models import (
    Attendance,
    ClassGroup,
    Homework,
    HomeworkSubmission,
    Lecture,
    Subject,
    Teacher,
    TeachingAssignment,
    format_minutes,
)


# ------------------------------------------------------------ helpers

def public_base_url():
    """Public address used to build student links.
    Uses PUBLIC_BASE_URL if set; otherwise reads the newest trycloudflare address
    from tunnel.log (written by run.bat or by `... | Tee-Object tunnel.log`)."""
    base = getattr(settings, "PUBLIC_BASE_URL", "").strip().rstrip("/")
    if base:
        return base
    import re
    try:
        raw = (Path(settings.BASE_DIR) / "tunnel.log").read_bytes()
        text = raw.decode("utf-16", "ignore") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8", "ignore")
        found = re.findall(r"https://[a-z0-9-]+\.trycloudflare\.com", text)
        return found[-1] if found else ""
    except OSError:
        return ""

def is_admin(user):
    return user.is_staff or user.is_superuser


def get_teacher(user):
    try:
        return user.teacher
    except Teacher.DoesNotExist:
        return None


def portal_user_required(view):
    """Any logged-in admin or teacher. Sets request.teacher (may be None for admins)."""

    @login_required
    def wrapper(request, *args, **kwargs):
        request.teacher = get_teacher(request.user)
        if request.teacher is None and not is_admin(request.user):
            messages.error(
                request, "Your account has no Teacher profile. Ask the admin."
            )
            logout(request)
            return redirect("teacher_login")
        return view(request, *args, **kwargs)

    wrapper.__name__ = view.__name__
    return wrapper


def teacher_required(view):
    """Needs a Teacher profile (admins can have one too)."""

    @portal_user_required
    def wrapper(request, *args, **kwargs):
        if request.teacher is None:
            messages.error(
                request,
                "You need a Teacher profile to use this page. "
                "Click 'Create my teacher profile' below.",
            )
            return redirect("admin_home")
        return view(request, *args, **kwargs)

    wrapper.__name__ = view.__name__
    return wrapper


def staff_required(view):
    @login_required
    def wrapper(request, *args, **kwargs):
        if not is_admin(request.user):
            messages.error(request, "Admin access only.")
            return redirect("dashboard")
        request.teacher = get_teacher(request.user)
        return view(request, *args, **kwargs)

    wrapper.__name__ = view.__name__
    return wrapper


def get_lecture(request, pk):
    qs = Lecture.objects.select_related("subject", "class_group", "teacher")
    if is_admin(request.user):
        return get_object_or_404(qs, pk=pk)
    return get_object_or_404(qs, pk=pk, teacher=request.teacher)


def time_totals(lectures):
    """(total_minutes, lectures_with_time, lectures_without_time) for an iterable of lectures.
    'Without time' = finished lectures whose end time was never recorded."""
    total = counted = unknown = 0
    for lec in lectures:
        mins = lec.conducted_minutes
        if mins is not None:
            total += mins
            counted += 1
        elif lec.status == "closed" and not lec.is_cancelled:
            unknown += 1
    return total, counted, unknown


# ------------------------------------------------------------ students
def home(request):
    """Students never browse lectures here. They only use the link their teacher shares."""
    if request.user.is_authenticated:
        return redirect("dashboard")
    login_error = None
    username = ""
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        user = authenticate(
            request,
            username=username,
            password=request.POST.get("password", ""),
        )
        if user is not None:
            login(request, user)
            return redirect("dashboard")
        # Shown as a popup on this same Sign In page (no separate login page)
        login_error = "Invalid username or password (or account disabled)."
    return render(
        request,
        "portal/home.html",
        {"login_error": login_error, "username": username},
    )


def student_attendance(request, code):
    lecture = get_object_or_404(
        Lecture.objects.select_related("subject", "teacher"), attendance_code=code
    )
    if not lecture.accepts_attendance:
        return render(
            request,
            "portal/closed.html",
            {"lecture": lecture},
        )

    if request.method == "POST":
        form = StudentAttendanceForm(request.POST)
        if form.is_valid():
            record, created = Attendance.objects.get_or_create(
                lecture=lecture,
                personal_no=form.cleaned_data["personal_no"],
                defaults={"student_name": form.cleaned_data["student_name"]},
            )
            return render(
                request,
                "portal/submitted.html",
                {
                    "lecture": lecture,
                    "record": record,
                    "already": not created,
                    "meet_url": lecture.meet_url,
                },
            )
    else:
        form = StudentAttendanceForm()
    return render(request, "portal/student_form.html", {"lecture": lecture, "form": form})


# ------------------------------------------------------------ login (one portal)
def teacher_login(request):
    """There is no separate login page: the Sign In page is the home page."""
    if request.method == "POST":
        return home(request)
    return redirect("home")


def teacher_logout(request):
    logout(request)
    return redirect("home")


@login_required
def dashboard(request):
    """Single landing page after login: admins -> admin home, teachers -> their lectures."""
    if is_admin(request.user):
        return redirect("admin_home")
    return redirect("my_lectures")


# ------------------------------------------------------------ admin pages
@staff_required
def admin_home(request):
    today = timezone.localdate()
    recent = (
        Lecture.objects.select_related("subject", "teacher", "class_group")
        .annotate(total=Count("records"))
        .order_by("-lecture_date", "-start_time")[:10]
    )
    context = {
        "teacher_count": Teacher.objects.count(),
        "subject_count": Subject.objects.count(),
        "lectures_today": Lecture.objects.filter(lecture_date=today).count(),
        "attendance_total": Attendance.objects.count(),
        "recent": recent,
        "has_profile": request.teacher is not None,
    }
    return render(request, "portal/admin_home.html", context)


@staff_required
def manage_teachers(request):
    if request.method == "POST":
        form = TeacherCreateForm(request.POST)
        if form.is_valid():
            user = User.objects.create_user(
                username=form.cleaned_data["username"],
                password=form.cleaned_data["password"],
            )
            Teacher.objects.create(
                user=user, display_name=form.cleaned_data["display_name"]
            )
            messages.success(request, "Teacher account created.")
            return redirect("manage_teachers")
    else:
        form = TeacherCreateForm()
    teachers = (
        Teacher.objects.select_related("user")
        .annotate(
            lecture_count=Count("lectures", distinct=True),
            record_count=Count("lectures__records", distinct=True),
        )
        .order_by("display_name")
    )
    return render(
        request, "portal/manage_teachers.html", {"form": form, "teachers": teachers}
    )


@staff_required
@require_POST
def teacher_action(request, pk):
    teacher = get_object_or_404(Teacher.objects.select_related("user"), pk=pk)
    action = request.POST.get("action")
    if action == "toggle":
        if teacher.user_id == request.user.id:
            messages.error(request, "You cannot disable your own account.")
        else:
            teacher.user.is_active = not teacher.user.is_active
            teacher.user.save(update_fields=["is_active"])
            messages.success(
                request,
                "Account enabled." if teacher.user.is_active else "Account disabled.",
            )
    elif action == "password":
        new_password = request.POST.get("new_password", "")
        if len(new_password) < 4:
            messages.error(request, "Password must be at least 4 characters.")
        else:
            teacher.user.set_password(new_password)
            teacher.user.save()
            messages.success(request, f"Password changed for {teacher.display_name}.")
    elif action == "delete":
        if teacher.user_id == request.user.id:
            messages.error(request, "You cannot delete your own account.")
        else:
            name = teacher.display_name
            lectures = teacher.lectures.count()
            with transaction.atomic():
                if teacher.user.is_staff or teacher.user.is_superuser:
                    # An admin who also teaches: remove only the teacher profile
                    # (their lectures and records go with it); keep the admin login.
                    teacher.delete()
                else:
                    # Deletes the login, the teacher profile, their subjects,
                    # lectures and all attendance records of those lectures.
                    teacher.user.delete()
            messages.success(
                request, f"Teacher '{name}' deleted along with {lectures} lecture(s) and their records."
            )
    return redirect("manage_teachers")


@staff_required
def manage_data(request):
    subject_form = SubjectForm()
    class_form = ClassGroupForm()
    if request.method == "POST":
        kind = request.POST.get("kind")
        if kind == "subject":
            subject_form = SubjectForm(request.POST)
            if subject_form.is_valid():
                subject_form.save()
                messages.success(request, "Subject added.")
                return redirect("manage_data")
        elif kind == "class":
            class_form = ClassGroupForm(request.POST)
            if class_form.is_valid():
                class_form.save()
                messages.success(request, "Class added.")
                return redirect("manage_data")
    return render(
        request,
        "portal/manage_data.html",
        {
            "subject_form": subject_form,
            "class_form": class_form,
            "subjects": Subject.objects.annotate(
                lecture_count=Count("lecture", distinct=True),
                record_count=Count("lecture__records", distinct=True),
            ),
            "classes": ClassGroup.objects.all(),
        },
    )


@staff_required
@require_POST
def delete_subject(request, pk):
    subject = get_object_or_404(Subject, pk=pk)
    if request.POST.get("force") == "1":
        # Deliberate "delete everything": the subject, its lectures and their records.
        lectures = subject.lecture_set.count()
        with transaction.atomic():
            subject.lecture_set.all().delete()
            subject.delete()
        messages.success(
            request, f"Subject deleted together with {lectures} lecture(s) and their records."
        )
        return redirect("manage_data")
    try:
        subject.delete()
        messages.success(request, "Subject deleted.")
    except ProtectedError:
        messages.error(
            request, "This subject already has lectures, so it cannot be deleted."
        )
    return redirect("manage_data")


@staff_required
@require_POST
def delete_class(request, pk):
    get_object_or_404(ClassGroup, pk=pk).delete()
    messages.success(request, "Class deleted.")
    return redirect("manage_data")


@staff_required
def all_lectures(request):
    lectures = (
        Lecture.objects.select_related("subject", "teacher", "class_group")
        .annotate(total=Count("records"))
        .order_by("-lecture_date", "-start_time")
    )
    teacher_id = request.GET.get("teacher", "")
    subject_id = request.GET.get("subject", "")
    if teacher_id.isdigit():
        lectures = lectures.filter(teacher_id=int(teacher_id))
    if subject_id.isdigit():
        lectures = lectures.filter(subject_id=int(subject_id))
    return render(
        request,
        "portal/all_lectures.html",
        {
            "lectures": lectures[:300],
            "teachers": Teacher.objects.order_by("display_name"),
            "subjects": Subject.objects.all(),
            "sel_teacher": teacher_id,
            "sel_subject": subject_id,
        },
    )


def _admin_report_data(request):
    """Filters + grouped data for the admin Teacher Reports page / Excel.
    Returns (ctx, lectures_held, error_list)."""
    g = request.GET
    errors = []
    lectures = Lecture.objects.select_related("teacher", "subject", "class_group")
    sel = {k: g.get(k, "").strip() for k in ("teacher", "subject", "batch", "date_from", "date_to")}
    if sel["teacher"]:
        if sel["teacher"].isdigit():
            lectures = lectures.filter(teacher_id=int(sel["teacher"]))
        else:
            errors.append("Invalid teacher.")
    if sel["subject"]:
        if sel["subject"].isdigit():
            lectures = lectures.filter(subject_id=int(sel["subject"]))
        else:
            errors.append("Invalid subject.")
    if sel["batch"]:
        if sel["batch"].isdigit():
            lectures = lectures.filter(class_group_id=int(sel["batch"]))
        else:
            errors.append("Invalid batch.")
    d_from = d_to = None
    for key, label in (("date_from", "From date"), ("date_to", "To date")):
        if sel[key]:
            value = parse_date(sel[key])
            if value is None:
                errors.append(f"{label} is not a valid date.")
            elif key == "date_from":
                d_from = value
                lectures = lectures.filter(lecture_date__gte=value)
            else:
                d_to = value
                lectures = lectures.filter(lecture_date__lte=value)
    if d_from and d_to and d_from > d_to:
        errors.append("'From date' is after 'To date'.")

    lectures = list(lectures.order_by("teacher__display_name", "subject__name", "lecture_date", "start_time"))
    held = [l for l in lectures if l.status in ("open", "closed")]
    counts = dict(
        Attendance.objects.filter(lecture__in=held)
        .values_list("lecture_id").annotate(n=Count("id"))
    )
    groups = {}
    for l in held:
        gk = (l.teacher_id, l.subject_id)
        grp = groups.setdefault(
            gk, {"teacher": l.teacher, "subject": l.subject, "lectures": [], "present": 0}
        )
        grp["lectures"].append(l)
        grp["present"] += counts.get(l.pk, 0)
    rows = []
    for grp in groups.values():
        total_min, timed, untimed = time_totals(grp["lectures"])
        n = len(grp["lectures"])
        rows.append(
            {
                "teacher": grp["teacher"],
                "subject": grp["subject"],
                "lectures": n,
                "present": grp["present"],
                "avg": round(grp["present"] / n, 1) if n else 0,
                "minutes": total_min,
                "time": format_minutes(total_min) if timed else "-",
                "untimed": untimed,
                "group": grp,
            }
        )
    rows.sort(key=lambda r: (r["teacher"].display_name.lower(), r["subject"].name.lower()))
    all_min, _t, all_untimed = time_totals(held)
    ctx = {
        "rows": rows,
        "sel": sel,
        "teachers": Teacher.objects.order_by("display_name"),
        "subjects": Subject.objects.all(),
        "batches": ClassGroup.objects.all(),
        "grand_lectures": len(held),
        "grand_present": sum(r["present"] for r in rows),
        "grand_time": format_minutes(all_min),
        "grand_untimed": all_untimed,
    }
    return ctx, held, counts, errors


@staff_required
def admin_reports(request):
    """Admin only: every teacher's and every subject's report, on screen + Excel."""
    ctx, held, counts, errors = _admin_report_data(request)
    for e in errors:
        messages.error(request, e)
    if errors:
        ctx["rows"] = []
        return render(request, "portal/admin_reports.html", ctx)
    if request.GET.get("download"):
        if not ctx["rows"]:
            messages.error(request, "No lectures match these filters. Nothing to download.")
        else:
            return _admin_reports_excel(ctx, held, counts)
    return render(request, "portal/admin_reports.html", ctx)


def _admin_reports_excel(ctx, held, counts):
    bold = Font(bold=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Teacher-Subject Summary"
    ws.append(["Lectures conducted", ctx["grand_lectures"]])
    ws.append(["Total attendance marked", ctx["grand_present"]])
    ws.append(["Total time conducted", ctx["grand_time"]])
    if ctx["grand_untimed"]:
        ws.append(["Note", f"{ctx['grand_untimed']} finished lecture(s) have no recorded duration and are not counted in the time."])
    ws.append([])
    hr = ws.max_row + 1
    ws.append(["Sr.", "Teacher", "Subject", "Lectures", "Total Present", "Avg Present / Lecture", "Time Conducted", "Minutes"])
    for c in ws[hr]:
        c.font = bold
    for i, r in enumerate(ctx["rows"], start=1):
        ws.append([i, r["teacher"].display_name, r["subject"].name, r["lectures"],
                   r["present"], r["avg"], r["time"], r["minutes"]])
    for col, w in zip("ABCDEFGH", (6, 26, 26, 10, 14, 20, 16, 10)):
        ws.column_dimensions[col].width = w

    wl = wb.create_sheet("Lectures")
    wl.append(["Sr.", "Teacher", "Subject", "Batch", "Date", "Start Time", "End Time", "Present", "Time Conducted", "Minutes"])
    for c in wl[1]:
        c.font = bold
    for i, l in enumerate(sorted(held, key=lambda x: (x.teacher.display_name.lower(), x.subject.name.lower(), x.lecture_date, x.start_time)), start=1):
        mins = l.conducted_minutes
        wl.append([
            i, l.teacher.display_name, l.subject.name,
            l.class_group.name if l.class_group else "",
            l.lecture_date.strftime("%d-%m-%Y"), l.start_time.strftime("%H:%M"),
            timezone.localtime(l.ended_at).strftime("%H:%M") if l.ended_at and mins is not None else "",
            counts.get(l.pk, 0),
            format_minutes(mins) if mins is not None else "",
            mins if mins is not None else "",
        ])
    for col, w in zip("ABCDEFGHIJ", (6, 26, 26, 14, 12, 11, 10, 9, 16, 9)):
        wl.column_dimensions[col].width = w

    wsd = wb.create_sheet("Student Attendance")
    wsd.append(["Teacher", "Subject", "Ticket No.", "Student Name", "Attended", "Total Lectures", "%"])
    for c in wsd[1]:
        c.font = bold
    for r in ctx["rows"]:
        lec_ids = [l.pk for l in r["group"]["lectures"]]
        per = {}
        names = {}
        for a in Attendance.objects.filter(lecture_id__in=lec_ids).order_by("submitted_at"):
            per[a.personal_no] = per.get(a.personal_no, 0) + 1
            names[a.personal_no] = a.student_name
        for pno in sorted(per):
            wsd.append([r["teacher"].display_name, r["subject"].name, pno, names[pno],
                        per[pno], r["lectures"], round(100 * per[pno] / r["lectures"])])
    for col, w in zip("ABCDEFG", (26, 26, 16, 30, 10, 14, 7)):
        wsd.column_dimensions[col].width = w

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = f'attachment; filename="teacher_subject_report_{timezone.localdate()}.xlsx"'
    wb.save(response)
    return response


@staff_required
@require_POST
def make_me_teacher(request):
    name = request.user.get_full_name() or request.user.username
    Teacher.objects.get_or_create(user=request.user, defaults={"display_name": name})
    messages.success(request, "Teacher profile created. You can now also teach.")
    return redirect("admin_home")


@staff_required
@require_POST
def bulk_delete_lectures(request):
    ids = [int(i) for i in request.POST.getlist("ids") if i.isdigit()]
    if not ids:
        messages.error(request, "Tick at least one lecture first.")
    else:
        count = Lecture.objects.filter(pk__in=ids).count()
        Lecture.objects.filter(pk__in=ids).delete()
        messages.success(request, f"{count} lecture(s) and their attendance records deleted.")
    return redirect("all_lectures")


@portal_user_required
@require_POST
def delete_lecture(request, pk):
    """Teachers can delete their own lectures; admins can delete any."""
    lecture = get_lecture(request, pk)
    lecture.delete()
    messages.success(request, "Lecture and its attendance records deleted.")
    return redirect("dashboard")


@portal_user_required
@require_POST
def clear_records(request, pk):
    lecture = get_lecture(request, pk)
    count = lecture.records.count()
    lecture.records.all().delete()
    messages.success(request, f"{count} attendance record(s) deleted.")
    return redirect("attendance_list", pk=lecture.pk)


@portal_user_required
@require_POST
def delete_record(request, pk):
    record = get_object_or_404(Attendance, pk=pk)
    lecture = get_lecture(request, record.lecture_id)  # 404 if it isn't your lecture
    record.delete()
    messages.success(request, "Attendance record deleted.")
    return redirect("attendance_list", pk=lecture.pk)


# ------------------------------------------------------------ teacher pages
@teacher_required
def my_lectures(request):
    lectures = (
        Lecture.objects.filter(teacher=request.teacher)
        .select_related("subject", "class_group")
        .annotate(total=Count("records"))
    )
    total_min, timed, untimed = time_totals(
        Lecture.objects.filter(teacher=request.teacher)
    )
    return render(
        request,
        "portal/dashboard.html",
        {
            "teacher": request.teacher,
            "lectures": lectures[:100],
            "total_time": format_minutes(total_min),
            "timed_count": timed,
            "untimed_count": untimed,
        },
    )


@teacher_required
def my_subjects(request):
    if request.method == "POST":
        form = AssignmentForm(request.POST)
        if form.is_valid():
            TeachingAssignment.objects.update_or_create(
                teacher=request.teacher,
                subject=form.cleaned_data["subject"],
                defaults={"meet_link": form.cleaned_data["meet_link"]},
            )
            messages.success(request, "Subject and Meet link saved.")
            return redirect("my_subjects")
    else:
        form = AssignmentForm()
    assignments = TeachingAssignment.objects.filter(
        teacher=request.teacher
    ).select_related("subject")
    return render(
        request, "portal/my_subjects.html", {"form": form, "assignments": assignments}
    )


@teacher_required
@require_POST
def delete_assignment(request, pk):
    get_object_or_404(TeachingAssignment, pk=pk, teacher=request.teacher).delete()
    messages.success(request, "Subject removed.")
    return redirect("my_subjects")


@portal_user_required
def create_lecture(request):
    """Admins choose the teacher; teachers create for themselves."""
    admin = is_admin(request.user)
    if request.method == "POST":
        form = LectureForm(request.POST, show_teacher=admin)
        if form.is_valid():
            teacher = form.cleaned_data["teacher"] if admin else request.teacher
            subject = form.cleaned_data["subject"]
            link = form.cleaned_data["meet_link"]
            if link:
                TeachingAssignment.objects.update_or_create(
                    teacher=teacher, subject=subject, defaults={"meet_link": link}
                )
            else:
                saved = TeachingAssignment.objects.filter(
                    teacher=teacher, subject=subject
                ).first()
                if saved:
                    link = saved.meet_link
                else:
                    form.add_error(
                        "meet_link",
                        "No saved link for this teacher and subject. Paste the Google Meet link.",
                    )
            if link:
                lecture = Lecture.objects.create(
                    teacher=teacher,
                    subject=subject,
                    class_group=form.cleaned_data["class_group"],
                    lecture_date=form.cleaned_data["lecture_date"],
                    start_time=form.cleaned_data["start_time"],
                    meet_url=link,
                )
                messages.success(
                    request, "Lecture created. Copy the student link below and share it."
                )
                return redirect("attendance_list", pk=lecture.pk)
    else:
        initial = {"teacher": request.teacher} if admin and request.teacher else {}
        form = LectureForm(show_teacher=admin, initial=initial)
    return render(request, "portal/lecture_form.html", {"form": form})


@portal_user_required
@require_POST
def end_lecture(request, pk):
    """Teacher stops attendance. One-way: a stopped lecture cannot be re-opened."""
    lecture = get_lecture(request, pk)
    if lecture.is_open:
        lecture.is_open = False
        lecture.ended_at = timezone.now()
        lecture.save(update_fields=["is_open", "ended_at"])
        messages.success(request, "Attendance stopped. Students can no longer mark attendance.")
    return redirect("attendance_list", pk=lecture.pk)


@portal_user_required
@require_POST
def join_lecture(request, pk):
    """Called when the teacher clicks Join Meet: remembers the moment they joined (first click only).
    The lecture duration is measured from here until attendance is stopped."""
    lecture = get_lecture(request, pk)
    if lecture.status in ("upcoming", "postponed", "open") and lecture.joined_at is None:
        lecture.joined_at = timezone.now()
        lecture.save(update_fields=["joined_at"])
    return HttpResponse(status=204)


@portal_user_required
@require_POST
def start_lecture_now(request, pk):
    """Take the lecture right now: set date + start time to the current moment."""
    lecture = get_lecture(request, pk)
    if lecture.status in ("upcoming", "postponed"):
        now = timezone.localtime()
        lecture.lecture_date = now.date()
        lecture.start_time = now.time().replace(second=0, microsecond=0)
        lecture.is_postponed = False
        lecture.save(update_fields=["lecture_date", "start_time", "is_postponed"])
        messages.success(request, "Lecture started now. Attendance is OPEN.")
    elif lecture.status == "open":
        messages.success(request, "Attendance is already open.")
    else:
        messages.error(request, "This lecture is closed or cancelled.")
    return redirect("attendance_list", pk=lecture.pk)


@portal_user_required
@require_POST
def cancel_lecture(request, pk):
    """Cancel a lecture that has not started. One-way."""
    lecture = get_lecture(request, pk)
    if lecture.status in ("upcoming", "postponed"):
        lecture.is_cancelled = True
        lecture.is_open = False
        lecture.save(update_fields=["is_cancelled", "is_open"])
        messages.success(request, "Lecture cancelled.")
    else:
        messages.error(request, "Only a lecture that has not started can be cancelled.")
    return redirect("dashboard")


@portal_user_required
def edit_lecture(request, pk):
    """One page for everything: change time, postpone, cancel, start now, stop attendance."""
    lecture = get_lecture(request, pk)
    if lecture.status in ("closed", "cancelled"):
        messages.error(request, "A closed or cancelled lecture cannot be edited.")
        return redirect("attendance_list", pk=lecture.pk)
    initial = {
        "lecture_date": lecture.lecture_date,
        "start_time": lecture.start_time.strftime("%H:%M"),
    }
    change_form = LectureTimeForm(initial=initial, prefix="chg")
    postpone_form = PostponeForm(initial=initial, prefix="pp")
    can_reschedule = lecture.status in ("upcoming", "postponed")
    if request.method == "POST" and can_reschedule:
        action = request.POST.get("action")
        if action == "change":
            change_form = LectureTimeForm(request.POST, prefix="chg")
            if change_form.is_valid():
                lecture.lecture_date = change_form.cleaned_data["lecture_date"]
                lecture.start_time = change_form.cleaned_data["start_time"]
                lecture.is_postponed = False
                lecture.joined_at = None
                lecture.save(update_fields=["lecture_date", "start_time", "is_postponed", "joined_at"])
                messages.success(request, "Lecture date and time updated.")
                return redirect("attendance_list", pk=lecture.pk)
        elif action == "postpone":
            postpone_form = PostponeForm(request.POST, prefix="pp")
            if postpone_form.is_valid():
                lecture.lecture_date = postpone_form.cleaned_data["lecture_date"]
                lecture.start_time = postpone_form.cleaned_data["start_time"]
                lecture.is_postponed = True
                lecture.joined_at = None
                lecture.save(update_fields=["lecture_date", "start_time", "is_postponed", "joined_at"])
                messages.success(request, "Lecture postponed.")
                return redirect("attendance_list", pk=lecture.pk)
    return render(
        request,
        "portal/lecture_edit.html",
        {
            "lecture": lecture,
            "change_form": change_form,
            "postpone_form": postpone_form,
            "can_reschedule": can_reschedule,
        },
    )


def is_local_address(url):
    """True if the link only works on this computer / private network."""
    host = urlparse(url).hostname or ""
    if host == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback
    except ValueError:
        return False


@portal_user_required
def attendance_list(request, pk):
    lecture = get_lecture(request, pk)
    records = lecture.records.all()
    path = f"/a/{lecture.attendance_code}/"
    base = public_base_url()
    student_url = base + path if base else request.build_absolute_uri(path)
    share_text = (
    f"LECTURE DETAILS\n\n"
    f"Subject: {lecture.subject.name}\n"
    f"Date: {lecture.lecture_date.strftime('%d-%m-%Y')}\n\n"
    f"GOOGLE MEET JOINING LINK:\n"
    f"{lecture.meet_url}\n\n"
    f"ATTENDANCE LINK:\n"
    f"{student_url}"
    )
    return render(
        request,
        "portal/attendance_list.html",
        {
            "lecture": lecture,
            "records": records,
            "student_url": student_url,
            "share_text": share_text,
            "local_link": is_local_address(student_url),
        },
    )


@portal_user_required
def export_excel(request, pk):
    lecture = get_lecture(request, pk)
    wb = Workbook()
    ws = wb.active
    ws.title = "Attendance"
    ws.append(["Teacher", lecture.teacher.display_name])
    ws.append(["Subject", lecture.subject.name])
    ws.append(["Class", lecture.class_group.name if lecture.class_group else ""])
    ws.append(["Date", lecture.lecture_date.strftime("%d-%m-%Y")])
    ws.append(["Time", lecture.start_time.strftime("%H:%M")])
    ws.append(["Time conducted", lecture.conducted_display if lecture.conducted_minutes is not None else "Not recorded"])
    ws.append([])
    header_row = ws.max_row + 1
    ws.append(["Sr.", "Student Name", "Ticket No.", "Time Submitted"])
    for cell in ws[header_row]:
        cell.font = Font(bold=True)
    for i, r in enumerate(lecture.records.all(), start=1):
        ws.append(
            [
                i,
                r.student_name,
                r.personal_no,
                timezone.localtime(r.submitted_at).strftime("%d-%m-%Y %H:%M"),
            ]
        )
    for col, width in zip("ABCD", (8, 32, 18, 20)):
        ws.column_dimensions[col].width = width

    # One file per lecture: date + start time (+ class) keep every lecture's file separate.
    parts = [
        "attendance",
        lecture.subject.name,
        lecture.class_group.name if lecture.class_group else "",
        lecture.lecture_date.strftime("%Y-%m-%d"),
        lecture.start_time.strftime("%H%M"),
    ]
    filename = "_".join(p for p in parts if p).replace(" ", "_") + ".xlsx"
    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    wb.save(response)
    return response


@teacher_required
def subject_report(request):
    """Report page: only filters + a download button (no data is shown on screen)."""
    return render(
        request,
        "portal/report.html",
        {
            "assignments": TeachingAssignment.objects.filter(
                teacher=request.teacher
            ).select_related("subject"),
            "class_groups": ClassGroup.objects.all(),
        },
    )


@teacher_required
def download_report(request):
    """Download an Excel report for this teacher's lectures, filtered by
    subject, batch (class), date range and start-time range."""
    g = request.GET
    errors = []

    def clean_date(key, label):
        raw = g.get(key, "").strip()
        if not raw:
            return None
        value = parse_date(raw)
        if value is None:
            errors.append(f"{label} is not a valid date.")
        return value

    def clean_time(key, label):
        raw = g.get(key, "").strip()
        if not raw:
            return None
        try:
            value = parse_time(raw)
        except ValueError:
            value = None
        if value is None:
            errors.append(f"{label} is not a valid time.")
        return value

    lecture_date = clean_date("lecture_date", "Date")
    lecture_time = clean_time("lecture_time", "Time")

    lectures = Lecture.objects.filter(teacher=request.teacher).select_related(
        "subject", "class_group"
    )

    subject_label, batch_label = "All subjects", "All batches"
    subject_id = g.get("subject", "").strip()
    if subject_id:
        if subject_id.isdigit() and TeachingAssignment.objects.filter(
            teacher=request.teacher, subject_id=int(subject_id)
        ).exists():
            lectures = lectures.filter(subject_id=int(subject_id))
            subject_label = Subject.objects.get(pk=int(subject_id)).name
        else:
            errors.append("Invalid subject selected.")

    batch_id = g.get("batch", "").strip()
    if batch_id:
        if batch_id.isdigit() and ClassGroup.objects.filter(pk=int(batch_id)).exists():
            lectures = lectures.filter(class_group_id=int(batch_id))
            batch_label = ClassGroup.objects.get(pk=int(batch_id)).name
        else:
            errors.append("Invalid batch selected.")

    if errors:
        for e in errors:
            messages.error(request, e)
        return redirect("subject_report")

    if lecture_date:
        lectures = lectures.filter(lecture_date=lecture_date)
    if lecture_time:
        lectures = lectures.filter(
            start_time__hour=lecture_time.hour, start_time__minute=lecture_time.minute
        )

    lectures = list(lectures.order_by("lecture_date", "start_time"))
    if not lectures:
        messages.error(request, "No lectures match these filters. Nothing to download.")
        return redirect("subject_report")

    total_lectures = len(lectures)
    records = Attendance.objects.filter(lecture__in=lectures).select_related(
        "lecture", "lecture__subject", "lecture__class_group"
    ).order_by("lecture__lecture_date", "lecture__start_time", "personal_no")

    # ---- build the per-student summary
    stats = {}
    for r in records:
        e = stats.setdefault(
            r.personal_no, {"name": r.student_name, "count": 0}
        )
        e["name"] = r.student_name
        e["count"] += 1

    wb = Workbook()
    bold = Font(bold=True)

    # Sheet 1: Summary
    ws = wb.active
    ws.title = "Summary"
    ws.append(["Teacher", request.teacher.display_name])
    ws.append(["Subject", subject_label])
    ws.append(["Batch", batch_label])
    ws.append(["Date", lecture_date.strftime("%d-%m-%Y") if lecture_date else "Any"])
    ws.append(["Lecture time", lecture_time.strftime("%H:%M") if lecture_time else "Any"])
    ws.append(["Lectures held", total_lectures])
    total_min, timed, untimed = time_totals(lectures)
    ws.append(["Total time conducted", format_minutes(total_min)])
    if untimed:
        ws.append(["Note", f"{untimed} finished lecture(s) have no recorded duration and are not counted in the total time."])
    ws.append([])
    header_row = ws.max_row + 1
    ws.append(["Sr.", "Ticket No.", "Student Name", "Attended", "Total Lectures", "%"])
    for cell in ws[header_row]:
        cell.font = bold
    for i, (pno, e) in enumerate(sorted(stats.items()), start=1):
        ws.append(
            [
                i,
                pno,
                e["name"],
                e["count"],
                total_lectures,
                round(100 * e["count"] / total_lectures),
            ]
        )
    for col, width in zip("ABCDEF", (8, 18, 32, 12, 16, 8)):
        ws.column_dimensions[col].width = width

    # Sheet 2: Details (one row per attendance record)
    wd = wb.create_sheet("Details")
    wd.append(
        ["Date", "Start Time", "Subject", "Batch", "Ticket No.", "Student Name", "Time Submitted"]
    )
    for cell in wd[1]:
        cell.font = bold
    for r in records:
        lec = r.lecture
        wd.append(
            [
                lec.lecture_date.strftime("%d-%m-%Y"),
                lec.start_time.strftime("%H:%M"),
                lec.subject.name,
                lec.class_group.name if lec.class_group else "",
                r.personal_no,
                r.student_name,
                timezone.localtime(r.submitted_at).strftime("%d-%m-%Y %H:%M"),
            ]
        )
    for col, width in zip("ABCDEFG", (14, 12, 24, 18, 16, 30, 20)):
        wd.column_dimensions[col].width = width

    filename = f"attendance_report_{subject_label}_{timezone.localdate()}.xlsx".replace(
        " ", "_"
    )
    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    wb.save(response)
    return response


@teacher_required
def download_all_lectures(request):
    """ONE Excel file covering every lecture of this teacher (optionally narrowed by subject,
    batch and a date range): lecture list with time conducted, student summary and a
    present/absent matrix. The per-lecture Excel and the filtered report stay as they were."""
    g = request.GET
    errors = []
    lectures = Lecture.objects.filter(teacher=request.teacher).select_related(
        "subject", "class_group"
    )
    subject_label, batch_label = "All subjects", "All batches"

    subject_id = g.get("subject", "").strip()
    if subject_id:
        if subject_id.isdigit() and TeachingAssignment.objects.filter(
            teacher=request.teacher, subject_id=int(subject_id)
        ).exists():
            lectures = lectures.filter(subject_id=int(subject_id))
            subject_label = Subject.objects.get(pk=int(subject_id)).name
        else:
            errors.append("Invalid subject selected.")

    batch_id = g.get("batch", "").strip()
    if batch_id:
        if batch_id.isdigit() and ClassGroup.objects.filter(pk=int(batch_id)).exists():
            lectures = lectures.filter(class_group_id=int(batch_id))
            batch_label = ClassGroup.objects.get(pk=int(batch_id)).name
        else:
            errors.append("Invalid batch selected.")

    date_from = date_to = None
    for key, label in (("date_from", "From date"), ("date_to", "To date")):
        raw = g.get(key, "").strip()
        if raw:
            value = parse_date(raw)
            if value is None:
                errors.append(f"{label} is not a valid date.")
            elif key == "date_from":
                date_from = value
            else:
                date_to = value
    if date_from and date_to and date_from > date_to:
        errors.append("'From date' is after 'To date'.")

    if errors:
        for e in errors:
            messages.error(request, e)
        return redirect("subject_report")
    if date_from:
        lectures = lectures.filter(lecture_date__gte=date_from)
    if date_to:
        lectures = lectures.filter(lecture_date__lte=date_to)

    lectures = list(lectures.order_by("lecture_date", "start_time"))
    if not lectures:
        messages.error(request, "You have no lectures for these filters. Nothing to download.")
        return redirect("subject_report")

    # Only lectures that really took place count towards attendance %.
    held = [l for l in lectures if l.status in ("open", "closed")]
    held_ids = [l.pk for l in held]
    counts = dict(
        Attendance.objects.filter(lecture_id__in=held_ids)
        .values_list("lecture_id").annotate(n=Count("id"))
    )
    records = list(
        Attendance.objects.filter(lecture_id__in=held_ids).order_by("submitted_at")
    )
    present = {}   # ticket -> set(lecture ids)
    names = {}     # ticket -> latest name
    for r in records:
        present.setdefault(r.personal_no, set()).add(r.lecture_id)
        names[r.personal_no] = r.student_name
    minutes_of = {l.pk: (l.conducted_minutes or 0) for l in held}
    total_min, timed, untimed = time_totals(held)
    bold = Font(bold=True)
    period = (
        f"{date_from.strftime('%d-%m-%Y') if date_from else 'Start'} to "
        f"{date_to.strftime('%d-%m-%Y') if date_to else 'Today'}"
    )

    wb = Workbook()
    # ---- Sheet 1: every lecture
    ws = wb.active
    ws.title = "Lectures"
    ws.append(["Teacher", request.teacher.display_name])
    ws.append(["Subject", subject_label])
    ws.append(["Batch", batch_label])
    ws.append(["Period", period])
    ws.append(["Lectures conducted", len(held)])
    ws.append(["Total time conducted", format_minutes(total_min)])
    if untimed:
        ws.append(["Note", f"{untimed} finished lecture(s) have no recorded duration and are not counted in the total time."])
    ws.append([])
    header_row = ws.max_row + 1
    ws.append(["Sr.", "Date", "Start Time", "End Time", "Subject", "Batch", "Status",
               "Present", "Time Conducted", "Minutes"])
    for cell in ws[header_row]:
        cell.font = bold
    for i, l in enumerate(lectures, start=1):
        mins = l.conducted_minutes
        ws.append([
            i,
            l.lecture_date.strftime("%d-%m-%Y"),
            l.start_time.strftime("%H:%M"),
            timezone.localtime(l.ended_at).strftime("%H:%M") if l.ended_at and mins is not None else "",
            l.subject.name,
            l.class_group.name if l.class_group else "",
            l.status_label,
            counts.get(l.pk, 0) if l in held else "",
            format_minutes(mins) if mins is not None else "",
            mins if mins is not None else "",
        ])
    ws.append([])
    ws.append(["", "", "", "", "", "TOTAL", "", sum(counts.values()), format_minutes(total_min), total_min])
    for cell in ws[ws.max_row]:
        cell.font = bold
    for col, width in zip("ABCDEFGHIJ", (6, 14, 12, 10, 26, 16, 12, 10, 16, 10)):
        ws.column_dimensions[col].width = width

    # ---- Sheet 2: per-student summary
    wsum = wb.create_sheet("Student Summary")
    wsum.append(["Sr.", "Ticket No.", "Student Name", "Attended", "Total Lectures", "%", "Time Attended"])
    for cell in wsum[1]:
        cell.font = bold
    for i, pno in enumerate(sorted(present), start=1):
        got = present[pno]
        wsum.append([
            i, pno, names[pno], len(got), len(held),
            round(100 * len(got) / len(held)) if held else 0,
            format_minutes(sum(minutes_of.get(x, 0) for x in got)),
        ])
    for col, width in zip("ABCDEFG", (6, 16, 30, 10, 14, 7, 14)):
        wsum.column_dimensions[col].width = width

    # ---- Sheet 3: present / absent matrix
    wm = wb.create_sheet("Attendance Matrix")
    head = ["Ticket No.", "Student Name"] + [
        f"{l.lecture_date.strftime('%d-%m')} {l.start_time.strftime('%H:%M')}" for l in held
    ] + ["Total", "%"]
    wm.append(head)
    for cell in wm[1]:
        cell.font = bold
    for pno in sorted(present):
        got = present[pno]
        wm.append(
            [pno, names[pno]]
            + ["P" if l.pk in got else "A" for l in held]
            + [len(got), round(100 * len(got) / len(held)) if held else 0]
        )
    wm.column_dimensions["A"].width = 14
    wm.column_dimensions["B"].width = 28
    for idx in range(3, len(head) + 1):
        wm.column_dimensions[get_column_letter(idx)].width = 11
    wm.freeze_panes = "C2"

    filename = f"all_lectures_report_{subject_label}_{timezone.localdate()}.xlsx".replace(" ", "_")
    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    wb.save(response)
    return response


# =====================================================================
# Student report (attendance % for one subject) + Homework
# =====================================================================
LOW_ATTENDANCE = 75  # percent; below this the report shows a warning


def scoped_lectures(request):
    """Teachers see their own lectures; admins see everything."""
    qs = Lecture.objects.all()
    if not is_admin(request.user):
        qs = qs.filter(teacher=request.teacher)
    return qs


def scoped_homework(request):
    qs = Homework.objects.select_related("subject", "teacher", "class_group")
    if not is_admin(request.user):
        qs = qs.filter(teacher=request.teacher)
    return qs


def my_subject_queryset(request):
    """Subjects this user may work with (admin: all)."""
    if is_admin(request.user):
        return Subject.objects.all()
    return Subject.objects.filter(
        Q(teachingassignment__teacher=request.teacher) | Q(lecture__teacher=request.teacher)
    ).distinct()


def public_url(request, path):
    base = public_base_url()
    return base + path if base else request.build_absolute_uri(path)


def file_response(field_file):
    if not field_file:
        raise Http404("No file.")
    try:
        handle = field_file.open("rb")
    except (FileNotFoundError, ValueError):
        raise Http404("File is missing on the server.")
    return FileResponse(
        handle, as_attachment=True, filename=os.path.basename(field_file.name)
    )


@portal_user_required
def student_report(request):
    """One student + one subject: attendance average and homework status."""
    subjects = my_subject_queryset(request)
    ctx = {
        "subjects": subjects,
        "batches": ClassGroup.objects.all(),
        "sel_subject": request.GET.get("subject", "").strip(),
        "sel_ticket": request.GET.get("ticket", "").strip(),
        "sel_batch": request.GET.get("batch", "").strip(),
        "low_limit": LOW_ATTENDANCE,
    }
    if not (ctx["sel_subject"] or ctx["sel_ticket"]):
        return render(request, "portal/student_report.html", ctx)

    subject = None
    if ctx["sel_subject"].isdigit():
        subject = subjects.filter(pk=int(ctx["sel_subject"])).first()
    if subject is None or not ctx["sel_ticket"].isdigit():
        messages.error(request, "Choose a subject and enter the Ticket No. (digits only).")
        return render(request, "portal/student_report.html", ctx)
    ticket = ctx["sel_ticket"]

    batch = None
    if ctx["sel_batch"].isdigit():
        batch = ClassGroup.objects.filter(pk=int(ctx["sel_batch"])).first()

    # ---- attendance
    lectures = scoped_lectures(request).filter(subject=subject)
    if batch:
        lectures = lectures.filter(class_group=batch)
    lectures = list(lectures.select_related("teacher", "class_group").order_by("lecture_date", "start_time"))
    lecture_ids = [l.pk for l in lectures]
    present_ids = set(
        Attendance.objects.filter(lecture_id__in=lecture_ids, personal_no=ticket)
        .values_list("lecture_id", flat=True)
    )
    rows = [{"lecture": l, "present": l.pk in present_ids} for l in lectures]
    total_min, _timed, untimed = time_totals(lectures)
    attended_min = sum((l.conducted_minutes or 0) for l in lectures if l.pk in present_ids)
    total = len(lectures)
    attended = len(present_ids)
    percent = round(100 * attended / total, 1) if total else None

    student_name = (
        Attendance.objects.filter(lecture_id__in=lecture_ids, personal_no=ticket)
        .order_by("-submitted_at").values_list("student_name", flat=True).first()
    )

    # ---- homework for this subject
    homeworks = scoped_homework(request).filter(subject=subject)
    if batch:
        homeworks = homeworks.filter(Q(class_group=batch) | Q(class_group__isnull=True))
    homeworks = list(homeworks.order_by("due_date", "created_at"))
    subs = {
        s.homework_id: s
        for s in HomeworkSubmission.objects.filter(
            homework__in=homeworks, personal_no=ticket
        )
    }
    if not student_name and subs:
        student_name = next(iter(subs.values())).student_name

    hw_rows = []
    got = out_of = Decimal("0")
    for hw in homeworks:
        sub = subs.get(hw.pk)
        status = "Not completed"
        if sub:
            late = hw.due_date and timezone.localtime(sub.submitted_at).date() > hw.due_date
            status = "Completed late" if late else "Completed"
            if sub.marks is not None:
                got += sub.marks
                out_of += hw.max_marks
        hw_rows.append({"hw": hw, "sub": sub, "status": status})
    hw_total = len(homeworks)
    hw_done = len(subs)
    marks_percent = round(100 * got / out_of, 1) if out_of else None

    ctx.update(
        {
            "searched": True,
            "subject": subject,
            "ticket": ticket,
            "batch": batch,
            "student_name": student_name or "",
            "rows": rows,
            "total": total,
            "attended": attended,
            "absent": total - attended,
            "percent": percent,
            "total_time": format_minutes(total_min),
            "attended_time": format_minutes(attended_min),
            "untimed_count": untimed,
            "is_low": percent is not None and percent < LOW_ATTENDANCE,
            "hw_rows": hw_rows,
            "hw_total": hw_total,
            "hw_done": hw_done,
            "marks_got": got,
            "marks_out_of": out_of,
            "marks_percent": marks_percent,
        }
    )
    if request.GET.get("download"):
        return student_report_excel(ctx)
    return render(request, "portal/student_report.html", ctx)


def student_report_excel(ctx):
    """Excel version of the Student Report page (attendance + homework for one student)."""
    bold = Font(bold=True)
    wb = Workbook()
    ws = wb.active
    ws.title = "Attendance"
    ws.append(["Student", ctx["student_name"] or "-"])
    ws.append(["Ticket No.", ctx["ticket"]])
    ws.append(["Subject", ctx["subject"].name])
    ws.append(["Batch", ctx["batch"].name if ctx["batch"] else "All batches"])
    ws.append(["Total lectures", ctx["total"]])
    ws.append(["Lectures attended", ctx["attended"]])
    ws.append(["Lectures missed", ctx["absent"]])
    ws.append(["Attendance %", ctx["percent"] if ctx["percent"] is not None else ""])
    ws.append(["Total lecture time", ctx["total_time"]])
    ws.append(["Time attended", ctx["attended_time"]])
    if ctx["untimed_count"]:
        ws.append(["Note", f"{ctx['untimed_count']} finished lecture(s) have no recorded duration and are not counted in the times."])
    ws.append([])
    header_row = ws.max_row + 1
    ws.append(["Sr.", "Date", "Start Time", "Teacher", "Batch", "Time Conducted", "Status"])
    for cell in ws[header_row]:
        cell.font = bold
    for i, r in enumerate(ctx["rows"], start=1):
        l = r["lecture"]
        ws.append([
            i,
            l.lecture_date.strftime("%d-%m-%Y"),
            l.start_time.strftime("%H:%M"),
            l.teacher.display_name,
            l.class_group.name if l.class_group else "",
            l.conducted_display if l.conducted_minutes is not None else "",
            "Present" if r["present"] else "Absent",
        ])
    for col, width in zip("ABCDEFG", (22, 14, 12, 24, 16, 16, 10)):
        ws.column_dimensions[col].width = width

    wh = wb.create_sheet("Homework")
    wh.append(["Homework", "Due Date", "Status", "Marks", "Out of", "Remarks", "Completed On"])
    for cell in wh[1]:
        cell.font = bold
    for r in ctx["hw_rows"]:
        hw, sub = r["hw"], r["sub"]
        wh.append([
            hw.title,
            hw.due_date.strftime("%d-%m-%Y") if hw.due_date else "",
            r["status"],
            float(sub.marks) if sub and sub.marks is not None else "",
            hw.max_marks,
            sub.remarks if sub else "",
            timezone.localtime(sub.submitted_at).strftime("%d-%m-%Y %H:%M") if sub else "",
        ])
    for col, width in zip("ABCDEFG", (34, 12, 16, 8, 8, 28, 18)):
        wh.column_dimensions[col].width = width

    filename = f"student_report_{ctx['ticket']}_{ctx['subject'].name}_{timezone.localdate()}.xlsx".replace(" ", "_")
    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    wb.save(response)
    return response


# ------------------------------------------------------------ homework (teacher side)
@portal_user_required
def homework_list(request):
    form = None
    if request.teacher is not None:
        if request.method == "POST":
            form = HomeworkForm(
                request.POST, request.FILES, subjects=my_subject_queryset(request)
            )
            if form.is_valid():
                hw = form.save(commit=False)
                hw.teacher = request.teacher
                hw.save()
                messages.success(request, "Homework created. Share the student link below so students can confirm completion.")
                return redirect("homework_detail", pk=hw.pk)
        else:
            form = HomeworkForm(subjects=my_subject_queryset(request))
    homeworks = (
        scoped_homework(request)
        .annotate(sub_count=Count("submissions"))
        .order_by("-created_at")[:200]
    )
    return render(
        request, "portal/homework_list.html", {"form": form, "homeworks": homeworks}
    )


@portal_user_required
def homework_detail(request, pk):
    hw = get_object_or_404(scoped_homework(request), pk=pk)
    if request.method == "POST":
        sid = request.POST.get("submission", "")
        if not sid.isdigit():
            raise Http404
        sub = get_object_or_404(HomeworkSubmission, pk=int(sid), homework=hw)
        raw = request.POST.get("marks", "").strip()
        marks = None
        ok = True
        if raw:
            try:
                marks = Decimal(raw).quantize(Decimal("0.1"))
                if not marks.is_finite() or marks < 0 or marks > hw.max_marks:
                    ok = False
            except InvalidOperation:
                ok = False
        if ok:
            sub.marks = marks
            sub.remarks = request.POST.get("remarks", "").strip()[:200]
            sub.save(update_fields=["marks", "remarks", "updated_at"])
            messages.success(request, f"Marks saved for {sub.student_name}.")
        else:
            messages.error(
                request, f"Marks must be a number between 0 and {hw.max_marks}."
            )
        return redirect("homework_detail", pk=hw.pk)

    student_url = public_url(request, f"/h/{hw.submit_code}/")
    return render(
        request,
        "portal/homework_detail.html",
        {
            "hw": hw,
            "submissions": hw.submissions.all(),
            "student_url": student_url,
            "local_link": is_local_address(student_url),
        },
    )


@portal_user_required
@require_POST
def homework_toggle(request, pk):
    hw = get_object_or_404(scoped_homework(request), pk=pk)
    hw.is_open = not hw.is_open
    hw.save(update_fields=["is_open"])
    messages.success(
        request, "Completion link opened." if hw.is_open else "Completion link closed."
    )
    return redirect("homework_detail", pk=hw.pk)


@portal_user_required
@require_POST
def homework_delete(request, pk):
    hw = get_object_or_404(scoped_homework(request), pk=pk)
    hw.delete()
    messages.success(request, "Homework and its completion records deleted.")
    return redirect("homework_list")


@portal_user_required
def submission_file(request, pk):
    sub = get_object_or_404(HomeworkSubmission, pk=pk)
    get_object_or_404(scoped_homework(request), pk=sub.homework_id)  # 404 if not yours
    return file_response(sub.file)


@portal_user_required
@require_POST
def submission_delete(request, pk):
    sub = get_object_or_404(HomeworkSubmission, pk=pk)
    hw = get_object_or_404(scoped_homework(request), pk=sub.homework_id)
    sub.delete()
    messages.success(request, "Record removed.")
    return redirect("homework_detail", pk=hw.pk)


# ------------------------------------------------------------ homework (student side, by link)
def student_homework(request, code):
    hw = get_object_or_404(
        Homework.objects.select_related("subject", "teacher"), submit_code=code
    )
    if not hw.is_open:
        return render(request, "portal/homework_closed.html", {"hw": hw})
    if request.method == "POST":
        form = HomeworkSubmissionForm(request.POST)
        if form.is_valid():
            cd = form.cleaned_data
            # One record per student per homework = "this student has completed it".
            sub, created = HomeworkSubmission.objects.get_or_create(
                homework=hw,
                personal_no=cd["personal_no"],
                defaults={"student_name": cd["student_name"]},
            )
            if not created:
                sub.student_name = cd["student_name"]
                sub.save(update_fields=["student_name", "updated_at"])
            return render(
                request,
                "portal/homework_done.html",
                {"hw": hw, "sub": sub, "created": created},
            )
    else:
        form = HomeworkSubmissionForm()
    return render(request, "portal/homework_submit.html", {"hw": hw, "form": form})


def homework_attachment(request, code):
    hw = get_object_or_404(Homework, submit_code=code)
    return file_response(hw.attachment)
