"""
URL configuration for core project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from controller import views
from core import views as core_views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('app-launcher/', core_views.app_launcher, name='app_launcher'),
    path('quiz/', include('live_quiz.urls')),
    path('', views.land, name='landpage'),
    path('login/', views.login, name="login"),
    path('live/',views.website, name='webpage'),
    path('logout/', views.logout, name="logout"),
    path('edit_password', views.edit_password, name='edit_password'),
    path('settings/admin/', views.settings_admin, name='settings_admin'),
    path('settings/master/', views.settings_master, name='settings_master'),
    path('settings/auction/', views.settings_auction, name='settings_auction'),
    path('settings/registration/', views.settings_registration, name='settings_registration'),
    path('settings/rules/', views.settings_rules, name='settings_rules'),
    path('settings/content/', views.content_settings_view, name='content_settings'),
    path('content-registration/', views.content_registration_portal, name='content_registration_portal'),
    path('student/login/', views.student_portal_login, name='student_portal_login'),
    path('student/logout/', views.student_portal_logout, name='student_portal_logout'),
    path('student/dashboard/', views.student_portal_dashboard, name='student_portal_dashboard'),
    path('student/results/', views.student_portal_results, name='student_portal_results'),
    path('api/registration/<int:registration_id>/submit-content/', views.api_submit_program_content, name='api_submit_program_content'),
    path('student/submit-content/<int:registration_id>/', views.student_content_submission_view, name='student_content_submission'),
    path('fest-settings/', views.fest_settings_redirect, name='fest_settings'),
    path('switch-fest/', views.switch_fest, name='switch_fest'),
    path('dashboard/',views.dashboard,name='dashboard'),
    path('program/',views.program,name='program'),
    path('timetable/',views.timetable,name='timetable'),
    path('users/', views.users , name="users"),
    path('auction/', views.auction, name="auction"),
    path('participants/', views.participants, name="participants"),
    path("assign-student/", views.assign_student, name="assign_student"),
    path("skip-turn/", views.skip_turn, name="skip_turn"),
    path('ajax/unassigned-students/', views.get_unassigned_students, name='unassigned_students_partial'),
    path('clear-house-assignments/', views.clear_house_assignments, name='clear_house_assignments'),
    path("grouped-students-partial/", views.grouped_students_partial, name="grouped_students_partial"),

    #User management
    path('createuser/', views.create_user, name='create_user'),
    path('import-users/', views.import_users, name='import_users'),
    path('export-user-template/', views.dummy_export_excel, name='dummy_export_excel'),
    path('delete-user/<int:user_id>/', views.delete_user, name='delete_user'),
    path('edit-user/<int:user_id>/', views.edit_user, name='edit_user'),
    path('delete-participant/<int:user_id>/', views.delete_participant, name='delete_participant'),
    path('student/delete-multiple/', views.delete_multiple_participants, name='delete_multiple_participants'),
    path('export/students/excel/', views.export_students_excel, name='export_students_excel'),

    # Universal Import Wizard Endpoints
    path('api/import/preview/', views.api_import_preview, name='api_import_preview'),
    path('api/import/execute/', views.api_import_execute, name='api_import_execute'),
    path('api/import/sample/<str:import_type>/', views.api_download_sample, name='api_download_sample'),

    # Student management
    path('student/add/', views.add_student, name='add_student'),
    path('student/edit/<int:student_id>/', views.edit_student, name='edit_student'),
    path('student/import/', views.import_students, name='import_students'),
    path('student/export-template/', views.export_students_template, name='export_students_template'),

    # Admin settings management
    path('admin-settings/add/', views.add_setting, name='add_setting'),
    path('admin-settings/edit/<int:setting_id>/', views.edit_setting, name='edit_setting'),
    path('admin-settings/delete/<int:setting_id>/', views.delete_setting, name='delete_setting'),
    path('rule/add/', views.add_rule, name='add_rule'),
    path('rule/save-ajax/', views.save_participation_rule, name='save_participation_rule'),
    path('rule/edit/<int:rule_id>/', views.edit_rule, name='edit_rule'),
    path('rule/delete/<int:rule_id>/', views.delete_rule, name='delete_rule'),
    path('category/edit/<int:category_id>/', views.edit_category, name='edit_category'),
    path('category/delete/<int:category_id>/', views.delete_category, name='delete_category'),
    path('timeline/add/', views.add_timeline, name='add_timeline'),
    path('timeline/delete/<int:timeline_id>/', views.delete_timeline, name='delete_timeline'),
    path('break/add/', views.add_break, name='add_break'),
    path('break/delete/<int:break_id>/', views.delete_break, name='delete_break'),

    # Score rules management
    path('score-rules/', views.score_rules, name='score_rules'),
    path('score-rules/grade/add/', views.add_grade_rule, name='add_grade_rule'),
    path('score-rules/grade/edit/<int:rule_id>/', views.edit_grade_rule, name='edit_grade_rule'),
    path('score-rules/grade/delete/<int:rule_id>/', views.delete_grade_rule, name='delete_grade_rule'),
    path('score-rules/point/add/', views.add_point_schema, name='add_point_schema'),
    path('score-rules/point/edit/<int:schema_id>/', views.edit_point_schema, name='edit_point_schema'),
    path('score-rules/point/delete/<int:schema_id>/', views.delete_point_schema, name='delete_point_schema'),

    # Program management
    path('program/add/', views.add_program, name='add_program'),
    path('program/edit/<int:program_id>/', views.edit_program, name='edit_program'),
    path('program/delete/<int:program_id>/', views.delete_program, name='delete_program'),
    path('program/delete-multiple/', views.delete_multiple_programs, name='delete_multiple_programs'),
    path('program/import/', views.import_programs, name='import_programs'),
    path('program/export-template/', views.export_programs_template, name='export_programs_template'),
    path('program/export-csv/', views.export_programs_csv, name='export_programs_csv'),
    path('program/import-csv/', views.import_programs_csv, name='import_programs_csv'),
    path('api/programs/', views.api_get_programs, name='api_get_programs'),

    #grouping setup
    path('session/', views.session, name='session'),
    path("assign-students/", views.assign_students, name="assign_students"),
    path("ajax/assign-student-program/", views.assign_student_program_ajax, name="assign_student_program_ajax"),
    path('student/register/<int:student_id>/<int:program_id>/', views.assign_student_program_ajax, name='register_student_for_program'),
    path('utilities/', views.utilities, name='utilities'),
    path('api/utilities/', views.api_get_utilities_data, name='api_get_utilities_data'),
    path('api/participants/', views.api_get_participants, name='api_get_participants'),

    # Schedule setup
    path('schedule/', views.schedule_programs, name='schedule_programs'),
    path('schedule/print/', views.schedule_print_view, name='schedule_print'),
    path('schedule/agenda/', views.public_agenda_view, name='public_agenda'),
    path('agenda/', views.public_agenda_view, name='public_agenda_short'),
    path('schedule/api/', views.update_schedule_api, name='update_schedule_api'),
    path('schedule/api/grid/', views.api_get_schedule_grid, name='api_get_schedule_grid'),
    path('schedule/api/auto-schedule/', views.api_auto_schedule, name='api_auto_schedule'),
    path('schedule/api/bulk/', views.bulk_update_schedule_api, name='bulk_update_schedule_api'),
    path('schedule/hide/', views.hide_schedule_api, name='hide_schedule_api'),
    path('schedule/reset/', views.reset_schedule_api, name='reset_schedule_api'),

    # Judging setup
    path('judging/', views.judging, name='judging'),
    path('judging/portal/', views.judge_programs_view, name='judge_programs_view'),
    path('judge/programs/', views.judge_programs_view, name='judge_programs'),
    path('judging/save-score/', views.save_judge_score, name='save_judge_score'),
    path('api/judging/save-score/', views.save_judge_score, name='api_save_judge_score'),
    path('judging/assign/<int:program_id>/', views.assign_judges, name='assign_judges'),
    path('judging/program/<int:program_id>/', views.judge_program, name='judge_program'),
    path('judging/submit-marks/<int:program_id>/', views.submit_marks, name='submit_marks'),
    path('judging/get-available-judges/<int:program_id>/', views.get_available_judges, name='get_available_judges'),
    path('get_available_judges/<int:program_id>/', views.get_available_judges),
    path('judging/toggle-judge/<int:program_id>/<int:teacher_id>/<str:action>/', views.toggle_judge_assignment, name='toggle_judge_assignment'),
    path('toggle_judge_assignment/<int:program_id>/<int:teacher_id>/<str:action>/', views.toggle_judge_assignment),
    path('judging/auto-assign/', views.auto_assign_judges_view, name='auto_assign_judges_view'),
    path('api/judge-directory/matrix/', views.api_get_judges_matrix, name='api_get_judges_matrix'),
    path('judge-directory/', views.judge_directory, name='judge_directory'),
    path('judge-directory/update-max/', views.update_judge_max_programs, name='update_judge_max_programs'),
    path('judge-directory/update-priority/', views.update_judge_priority, name='update_judge_priority'),
    path('judge-directory/priority-option/add/', views.add_priority_option, name='add_priority_option'),
    path('judge-directory/priority-option/delete/<int:option_id>/', views.delete_priority_option, name='delete_priority_option'),
    path('judge-directory/export-csv/', views.export_judge_matrix_csv, name='export_judge_matrix_csv'),
    path('judge-directory/import-csv/', views.import_judge_matrix_csv, name='import_judge_matrix_csv'),
    path('judging/print-sheets/', views.print_judging_sheets_view, name='print_all_sheets'),
    path('judging/print-sheets/<int:program_id>/', views.print_judging_sheets_view, name='print_sheets'),
    path('print-sheets/', views.print_judging_sheets_view, name='print_sheets_short'),
    path('print-sheets/<int:program_id>/', views.print_judging_sheets_view, name='print_sheets_single'),

    # Results Hub & Point Engine
    path('results/', views.results_dashboard_view, name='results_dashboard'),
    path('results/dashboard/', views.results_dashboard_view, name='results_dashboard_alt'),
    path('results/public/', views.public_results_view, name='public_results'),
    path('results/program/<int:program_id>/', views.program_result_editor_view, name='program_result_editor'),
    path('results/manage/<int:program_id>/', views.program_result_editor_view, name='manage_results_view'),
    path('api/results/global-auto/', views.api_global_auto_result, name='api_global_auto_result'),
    path('api/bulk-publish/', views.api_bulk_publish, name='api_bulk_publish'),
    path('api/results/bulk-publish/', views.api_bulk_publish_results, name='api_bulk_publish_results'),
    path('api/results/program/<int:program_id>/save/', views.api_save_program_result, name='api_save_program_result'),
    path('api/results/publish/<int:program_id>/', views.api_save_program_result, name='api_publish_results'),
]

# Serve media files during development
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
