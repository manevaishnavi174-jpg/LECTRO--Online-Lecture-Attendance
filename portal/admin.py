from django.contrib import admin

from .models import (
    Attendance,
    ClassGroup,
    Homework,
    HomeworkSubmission,
    Lecture,
    Subject,
    Teacher,
    TeachingAssignment,
)

admin.site.register(Teacher)
admin.site.register(ClassGroup)


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("name", "code")
    search_fields = ("name", "code")


@admin.register(TeachingAssignment)
class TeachingAssignmentAdmin(admin.ModelAdmin):
    list_display = ("teacher", "subject", "meet_link")
    list_filter = ("teacher", "subject")


@admin.register(Lecture)
class LectureAdmin(admin.ModelAdmin):
    list_display = ("subject", "teacher", "lecture_date", "start_time", "is_open")
    list_filter = ("subject", "teacher", "lecture_date", "is_open")


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ("student_name", "ticket_no", "lecture", "submitted_at")
    list_filter = ("lecture__subject", "lecture__teacher", "lecture__lecture_date")
    search_fields = ("student_name", "personal_no")

    @admin.display(description="Ticket No.", ordering="personal_no")
    def ticket_no(self, obj):
        return obj.personal_no


@admin.register(Homework)
class HomeworkAdmin(admin.ModelAdmin):
    list_display = ("title", "subject", "teacher", "due_date", "is_open")
    list_filter = ("subject", "teacher", "is_open")


@admin.register(HomeworkSubmission)
class HomeworkSubmissionAdmin(admin.ModelAdmin):
    list_display = ("student_name", "personal_no", "homework", "marks", "submitted_at")
    list_filter = ("homework__subject", "homework")
    search_fields = ("student_name", "personal_no")
