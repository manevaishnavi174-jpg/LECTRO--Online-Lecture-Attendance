from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("a/<uuid:code>/", views.student_attendance, name="student_attendance"),
    path("h/<uuid:code>/", views.student_homework, name="student_homework"),
    path("h/<uuid:code>/file/", views.homework_attachment, name="homework_attachment"),

    # One login for admins and teachers
    path("login/", views.teacher_login, name="teacher_login"),
    path("teacher/login/", views.teacher_login),  # old address still works
    path("logout/", views.teacher_logout, name="teacher_logout"),
    path("dashboard/", views.dashboard, name="dashboard"),

    # Admin pages (staff / superuser only)
    path("manage/", views.admin_home, name="admin_home"),
    path("manage/teachers/", views.manage_teachers, name="manage_teachers"),
    path("manage/teachers/<int:pk>/action/", views.teacher_action, name="teacher_action"),
    path("manage/data/", views.manage_data, name="manage_data"),
    path("manage/subjects/<int:pk>/delete/", views.delete_subject, name="delete_subject"),
    path("manage/classes/<int:pk>/delete/", views.delete_class, name="delete_class"),
    path("manage/lectures/", views.all_lectures, name="all_lectures"),
    path("manage/lectures/bulk-delete/", views.bulk_delete_lectures, name="bulk_delete_lectures"),
    path("manage/reports/", views.admin_reports, name="admin_reports"),
    path("manage/make-me-teacher/", views.make_me_teacher, name="make_me_teacher"),

    # Teacher pages (also usable by an admin who has a teacher profile)
    path("teacher/lectures/", views.my_lectures, name="my_lectures"),
    path("teacher/subjects/", views.my_subjects, name="my_subjects"),
    path("teacher/subjects/<int:pk>/delete/", views.delete_assignment, name="delete_assignment"),
    path("teacher/lecture/new/", views.create_lecture, name="create_lecture"),
    path("teacher/lecture/<int:pk>/end/", views.end_lecture, name="end_lecture"),
    path("teacher/lecture/<int:pk>/joined/", views.join_lecture, name="join_lecture"),
    path("teacher/lecture/<int:pk>/start-now/", views.start_lecture_now, name="start_lecture_now"),
    path("teacher/lecture/<int:pk>/edit/", views.edit_lecture, name="edit_lecture"),
    path("teacher/lecture/<int:pk>/cancel/", views.cancel_lecture, name="cancel_lecture"),
    path("teacher/lecture/<int:pk>/delete/", views.delete_lecture, name="delete_lecture"),
    path("teacher/lecture/<int:pk>/clear/", views.clear_records, name="clear_records"),
    path("teacher/record/<int:pk>/delete/", views.delete_record, name="delete_record"),
    path("teacher/lecture/<int:pk>/attendance/", views.attendance_list, name="attendance_list"),
    path("teacher/lecture/<int:pk>/export/", views.export_excel, name="export_excel"),
    path("teacher/student/", views.student_report, name="student_report"),
    path("teacher/homework/", views.homework_list, name="homework_list"),
    path("teacher/homework/<int:pk>/", views.homework_detail, name="homework_detail"),
    path("teacher/homework/<int:pk>/toggle/", views.homework_toggle, name="homework_toggle"),
    path("teacher/homework/<int:pk>/delete/", views.homework_delete, name="homework_delete"),
    path("teacher/submission/<int:pk>/file/", views.submission_file, name="submission_file"),
    path("teacher/submission/<int:pk>/delete/", views.submission_delete, name="submission_delete"),
    path("teacher/report/", views.subject_report, name="subject_report"),
    path("teacher/report/download/", views.download_report, name="download_report"),
    path("teacher/report/all-lectures/", views.download_all_lectures, name="download_all_lectures"),
]