from django.db import models
from django.conf import settings
import random
import string

def generate_pin():
    return ''.join(random.choices(string.digits, k=6))

class Quiz(models.Model):
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True, help_text="Optional description for the quiz")
    creator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='quizzes')
    created_at = models.DateTimeField(auto_now_add=True)
    has_rounds = models.BooleanField(default=False, help_text="If True, questions are organised into typed rounds")

    def __str__(self):
        return self.title
        
    @property
    def has_manual_grading(self):
        return self.questions.filter(requires_manual_grading=True).exists()


class Round(models.Model):
    """
    A named, typed grouping of questions within a quiz.
    Only used when quiz.has_rounds is True.
    """
    QUESTION_TYPES = [
        ('MCQ', 'Multiple Choice'),
        ('MULTI', 'Multiple Select'),
        ('TF', 'True/False'),
        ('WORD', 'Word Answer'),
        ('TEXT', 'Long Text'),
        ('TABLE', 'Table Data'),
        ('HINT', 'Hinting Question'),
    ]

    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name='rounds')
    name = models.CharField(max_length=100, help_text="e.g. 'Geography Round'")
    index = models.IntegerField(default=0, help_text="Display order within the quiz (0-indexed, auto-set by view)")
    question_type = models.CharField(max_length=10, choices=QUESTION_TYPES, default='MCQ',
                                     help_text="All questions in this round must use this type")
    default_time_limit = models.IntegerField(default=30, help_text="Seconds per question (inherited by questions)")
    default_points = models.IntegerField(default=1000, help_text="Points per question (inherited by questions)")

    class Meta:
        ordering = ['index']

    def __str__(self):
        return f"{self.quiz.title} — Round {self.index + 1}: {self.name} ({self.get_question_type_display()})"


class Question(models.Model):
    QUESTION_TYPES = [
        ('MCQ', 'Multiple Choice'),
        ('MULTI', 'Multiple Select'),
        ('TF', 'True/False'),
        ('WORD', 'Word Answer'),
        ('TEXT', 'Long Text'),
        ('TABLE', 'Table Data'),
        ('HINT', 'Hinting Question')
    ]
    
    MEDIA_TYPES = [
        ('image', 'Image'),
        ('video', 'Video'),
        ('audio', 'Audio'),
        ('none', 'None')
    ]
    
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name='questions')
    # FK to Round — null/blank for single-round quizzes or legacy data
    round = models.ForeignKey(Round, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name='questions', help_text="The round this question belongs to (round-based quizzes only)")
    text = models.TextField()
    question_type = models.CharField(max_length=10, choices=QUESTION_TYPES, default='MCQ')
    media_file = models.FileField(upload_to='question_media/', null=True, blank=True)
    media_type = models.CharField(max_length=10, choices=[('none', 'None'), ('image', 'Image'), ('video', 'Video'), ('audio', 'Audio')], default='none')
    time_limit_seconds = models.IntegerField(default=30)
    points = models.IntegerField(default=1000)
    negative_points = models.IntegerField(default=0)
    is_targeted_individual = models.BooleanField(default=False)
    requires_manual_grading = models.BooleanField(default=False, help_text="If True, this question is not auto-scored and goes to the Grading Desk")
    hints = models.TextField(blank=True, null=True, help_text="Comma or newline separated hints")
    # Legacy grouping fields — kept for backward compatibility with CSV import
    round_number = models.IntegerField(default=1, help_text="Legacy: used to group questions into rounds in CSV imports")
    round_name = models.CharField(max_length=100, blank=True, null=True, help_text="Legacy: optional name for the round in CSV imports")

    def save(self, *args, **kwargs):
        if self.question_type in ['WORD', 'TEXT']:
            self.requires_manual_grading = True
        super().save(*args, **kwargs)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f"{self.get_question_type_display()}: {self.text[:50]}"

class Option(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name='options')
    text = models.CharField(max_length=255)
    is_correct = models.BooleanField(default=False)

    def __str__(self):
        return self.text

class QuizSession(models.Model):
    STATUS_CHOICES = [
        ('waiting', 'Waiting for Players'),
        ('live', 'Live'),
        ('paused', 'Paused'),
        ('finished', 'Finished')
    ]

    quiz = models.ForeignKey(Quiz, on_delete=models.SET_NULL, null=True, blank=True, related_name='sessions')
    quiz_title = models.CharField(max_length=255, blank=True, null=True, help_text="Snapshot of the quiz title in case the quiz is deleted")
    host = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='hosted_sessions')
    join_pin = models.CharField(max_length=6, unique=True, default=generate_pin)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='waiting')
    current_question_index = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    
    # Session Settings
    pacing_mode = models.CharField(max_length=10, choices=[('teacher', 'Teacher-Paced'), ('student', 'Student-Paced')], default='teacher')
    show_answers = models.CharField(max_length=20, choices=[('after_question', 'After Question'), ('after_quiz', 'After Quiz'), ('never', 'Never')], default='after_question')
    show_score = models.BooleanField(default=True)
    anti_cheating = models.BooleanField(default=False)
    shuffle_questions = models.BooleanField(default=False)
    shuffle_options = models.BooleanField(default=False)
    max_participants = models.IntegerField(null=True, blank=True)
    is_locked = models.BooleanField(default=False, help_text="If True, new participants cannot join the session")

    def __str__(self):
        return f"{self.quiz.title if self.quiz else self.quiz_title} - PIN: {self.join_pin} ({self.get_status_display()})"

    def save(self, *args, **kwargs):
        if not self.join_pin:
            self.join_pin = generate_pin()
            while QuizSession.objects.filter(join_pin=self.join_pin).exists():
                self.join_pin = generate_pin()
        super().save(*args, **kwargs)


class Participant(models.Model):
    session = models.ForeignKey(QuizSession, on_delete=models.CASCADE, related_name='participants')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='quiz_participations', null=True, blank=True)
    display_name = models.CharField(max_length=100)
    total_score = models.IntegerField(default=0)
    current_question_index = models.IntegerField(default=0)
    is_removed = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.display_name} - {self.session.quiz_title or (self.session.quiz.title if self.session.quiz else 'Deleted')}"

class ParticipantAnswer(models.Model):
    participant = models.ForeignKey(Participant, on_delete=models.CASCADE, related_name='answers')
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    selected_options = models.ManyToManyField(Option, blank=True)
    text_answer = models.TextField(blank=True, null=True)
    points_awarded = models.IntegerField(null=True, blank=True)
    hints_used = models.IntegerField(default=0)

    class Meta:
        unique_together = ('participant', 'question')

    def __str__(self):
        return f"{self.participant.user.username if self.participant.user else self.participant.display_name} - {self.question.id}"
