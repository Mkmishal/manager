from django.contrib import admin
from .models import Quiz, Round, Question, Option, QuizSession, Participant, ParticipantAnswer


class OptionInline(admin.TabularInline):
    model = Option
    extra = 1


class RoundInline(admin.TabularInline):
    model = Round
    extra = 0
    fields = ('index', 'name', 'question_type', 'default_time_limit', 'default_points')


@admin.register(Round)
class RoundAdmin(admin.ModelAdmin):
    list_display = ('quiz', 'index', 'name', 'question_type', 'default_time_limit', 'default_points')
    list_filter = ('quiz', 'question_type')


@admin.register(Quiz)
class QuizAdmin(admin.ModelAdmin):
    list_display = ('title', 'creator', 'has_rounds', 'created_at')
    inlines = [RoundInline]


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'quiz', 'round', 'question_type', 'points')
    inlines = [OptionInline]
    list_filter = ('quiz', 'question_type')


@admin.register(QuizSession)
class QuizSessionAdmin(admin.ModelAdmin):
    list_display = ('quiz', 'host', 'join_pin', 'status', 'created_at')
    list_filter = ('status', 'quiz')


@admin.register(Participant)
class ParticipantAdmin(admin.ModelAdmin):
    list_display = ('user', 'session', 'total_score')
    list_filter = ('session',)


@admin.register(ParticipantAnswer)
class ParticipantAnswerAdmin(admin.ModelAdmin):
    list_display = ('participant', 'question', 'points_awarded')
