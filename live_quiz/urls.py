from django.urls import path
from . import views

app_name = 'live_quiz'

urlpatterns = [
    # Creator Flow
    path('', views.dashboard, name='dashboard'),
    path('library/', views.quiz_list, name='quiz_list'),
    path('sessions/', views.session_list, name='session_list'),
    path('create/', views.quiz_create, name='quiz_create'),
    path('<int:quiz_id>/edit/', views.quiz_edit, name='quiz_edit'),
    path('import/', views.import_quiz, name='import_quiz'),
    path('template/download/', views.download_quiz_template, name='download_quiz_template'),
    path('<int:quiz_id>/builder/', views.quiz_builder, name='quiz_builder'),
    path('<int:quiz_id>/question/<int:question_id>/delete/', views.question_delete, name='question_delete'),
    path('<int:quiz_id>/delete/', views.quiz_delete, name='quiz_delete'),
    
    # Session Management
    path('<int:quiz_id>/start-session/', views.start_session, name='start_session'),

    # Quiz Creation Wizard
    path('<int:quiz_id>/wizard/format/', views.quiz_format_select, name='quiz_format_select'),
    path('<int:quiz_id>/build/rounds/', views.build_rounds, name='build_rounds'),
    path('<int:quiz_id>/build/rounds/add/', views.add_round, name='add_round'),
    path('<int:quiz_id>/build/rounds/<int:round_id>/add-question/', views.add_question_to_round, name='add_question_to_round'),
    path('<int:quiz_id>/build/single/', views.build_single, name='build_single'),
    path('<int:quiz_id>/build/single/add/', views.add_question_single, name='add_question_single'),

    # Session Management (Live Play)
    path('session/<int:session_id>/projector/', views.projector_view, name='projector_view'),
    path('session/<int:session_id>/control/', views.quiz_control, name='quiz_control'),
    path('session/<int:session_id>/delete/', views.session_delete, name='session_delete'),
    
    # Reports
    path('session/<int:session_id>/report/', views.session_report, name='session_report'),
    path('session/<int:session_id>/export/', views.export_session_report, name='export_session_report'),
    path('session/<int:session_id>/participant/<int:participant_id>/', views.participant_report, name='participant_report'),
    path('session/<int:session_id>/grade/', views.live_grading_desk, name='live_grading_desk'),

    # Participant Flow
    path('join/', views.join_quiz, name='join_quiz'),
    path('session/<int:session_id>/play/', views.participant_live, name='participant_live'),
]
