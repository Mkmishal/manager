from django.db import models
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError

class OnlineProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="online_profile")
    last_seen = models.DateTimeField(auto_now=True)  # Renamed to avoid confusion
    is_online = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.user.username} - {'Online' if self.is_online else 'Offline'}"

class Fest(models.Model):
    name = models.CharField(max_length=255)
    is_active_fest = models.BooleanField(default=False)
    managers = models.ManyToManyField(User, related_name='managed_fests', blank=True)

    bidding_mode = models.BooleanField(default=False)
    auction_active = models.BooleanField(default=False)
    min_bid_amount = models.IntegerField(default=1000)
    bid_confirmation_duration = models.IntegerField(default=10)
    avg_biddable_count = models.IntegerField(default=3)
    selection_round_active = models.BooleanField(default=False)
    current_round = models.IntegerField(default=1)
    current_turn_step = models.IntegerField(default=0)
    leader_order = models.CharField(max_length=500, null=True, blank=True)
    candidate_registration_active = models.BooleanField(default=False)
    selected_grade = models.CharField(max_length=100, null=True, blank=True)
    judging_conditions = models.TextField(null=True, blank=True)

    class Meta:
        verbose_name = "Fest"
        verbose_name_plural = "Fests"



    def __str__(self):
        return f"{self.name} (Active: {self.is_active_fest})"

class Category(models.Model):
    name = models.CharField(max_length=255)
    color = models.CharField(max_length=7, default='#4f46e5')
    fest = models.ForeignKey(Fest, on_delete=models.CASCADE, related_name='categories')

    class Meta:
        verbose_name_plural = "Categories"

    def __str__(self):
        return f"{self.name} ({self.fest.name})"

class Venue(models.Model):
    name = models.CharField(max_length=255)
    fest = models.ForeignKey(Fest, on_delete=models.CASCADE, related_name='venues')

    def __str__(self):
        return self.name

class FestTimeline(models.Model):
    fest = models.ForeignKey(Fest, on_delete=models.CASCADE, related_name='timelines')
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    
    class Meta:
        ordering = ['date']
        unique_together = ('fest', 'date')

    def __str__(self):
        return f"{self.fest.name} - {self.date}"

class FestBreak(models.Model):
    timeline = models.ForeignKey(FestTimeline, on_delete=models.CASCADE, related_name='breaks')
    name = models.CharField(max_length=100)
    start_time = models.TimeField()
    end_time = models.TimeField()

    class Meta:
        ordering = ['start_time']

    def __str__(self):
        return f"{self.name} ({self.start_time} - {self.end_time}) on {self.timeline.date}"


class SystemSetting(models.Model):
    SETTING_TYPES = [
        ('SKILL', 'Skill'),
        ('TYPE', 'Program Type'),
        ('MODE', 'Program Mode'),
        ('HOUSE', 'House'),
        ('OTHER', 'Other')
    ]
    setting_type = models.CharField(max_length=50, choices=SETTING_TYPES)
    key = models.CharField(max_length=50)
    value = models.CharField(max_length=100)
    fest = models.ForeignKey(Fest, on_delete=models.CASCADE, related_name='settings', null=True, blank=True)

    def __str__(self):
        return f"[{self.setting_type}] {self.key} = {self.value}"

class GradeRule(models.Model):
    fest = models.ForeignKey(Fest, on_delete=models.CASCADE, related_name='grade_rules')
    grade_name = models.CharField(max_length=10)
    min_percentage = models.DecimalField(max_digits=5, decimal_places=2)

    def __str__(self):
        return f"{self.fest.name} - {self.grade_name} (>= {self.min_percentage}%)"

class PointSchema(models.Model):
    fest = models.ForeignKey(Fest, on_delete=models.CASCADE, related_name='point_schemas')
    program_type = models.CharField(max_length=50) # e.g., 'Individual', 'Group', 'House'
    is_starred_level = models.BooleanField(default=False)
    participant_count_threshold = models.IntegerField(default=1, help_text="Minimum participant count (e.g. > 2 for large groups)")
    first_place_points = models.IntegerField(default=0)
    second_place_points = models.IntegerField(default=0)
    third_place_points = models.IntegerField(default=0)

    def __str__(self):
        return f"{self.fest.name} - {self.program_type} (Starred: {self.is_starred_level})"

class Program(models.Model):
    code = models.CharField(max_length=10, null=True, blank=True)
    name = models.CharField(max_length=100, null=True, blank=True)
    mode = models.CharField(max_length=10, null=True, blank=True)
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, blank=True, related_name='programs')
    section = models.CharField(max_length=10, null=True, blank=True)
    type = models.CharField(max_length=10, null=True, blank=True)
    skill = models.CharField(max_length=100, null=True, blank=True)
    program_duration = models.CharField(max_length=2, null=True, blank=True)
    event_duration = models.CharField(max_length=3, null=True, blank=True)
    count = models.CharField(max_length=3, null=True, blank=True)
    group_count = models.IntegerField(null=True, blank=True)
    is_quiz = models.BooleanField(null=True, blank=True)
    date = models.DateField(null=True, blank=True)
    genre = models.CharField(max_length=20, null=True, blank=True)
    language = models.CharField(max_length=50, null=True, blank=True)
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    min_participants = models.IntegerField(default=1, null=True, blank=True)
    max_participants = models.IntegerField(default=1, null=True, blank=True)
    max_entries_per_house = models.IntegerField(null=True, blank=True, help_text="Max participants/teams a single house can send to this program")
    fest = models.ForeignKey(Fest, on_delete=models.CASCADE, related_name='programs', null=True, blank=True)
    is_starred = models.BooleanField(default=False)
    total_rounds = models.IntegerField(default=1, null=True, blank=True)
    concept_note = models.TextField(null=True, blank=True, help_text="Detailed description, theme, or rules for this program.")
    max_marks = models.IntegerField(default=100, help_text="Maximum possible score for this event.")
    requires_content_registration = models.BooleanField(
        default=False,
        help_text="Enable if this program requires lyrics, speeches, or topic scripts to be submitted."
    )
    point_strategy = models.CharField(
        max_length=20,
        choices=[
            ('NORMAL', 'Normal (Student & House)'),
            ('HOUSE_ONLY', 'House Only'),
            ('SPLIT', 'Split Among Group'),
        ],
        default='NORMAL'
    )

    def __str__(self):
        return self.name or f"Program {self.id}"

class ProgramSchedule(models.Model):
    program = models.ForeignKey(Program, on_delete=models.CASCADE, related_name='schedules')
    venue = models.ForeignKey(Venue, on_delete=models.SET_NULL, null=True, blank=True, related_name='schedules')
    round = models.IntegerField(default=1)
    date = models.DateField(null=True, blank=True)
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    is_hidden = models.BooleanField(default=False)

    class Meta:
        unique_together = ('program', 'round')
        ordering = ['date', 'start_time']

    def __str__(self):
        return f"{self.program.name} - Round {self.round} at {self.venue.name if self.venue else 'TBD'}"
    

class ParticipationRule(models.Model):
    SCOPE_CHOICES = [
        ('Student', 'Student'),
        ('House', 'House'),
    ]

    name = models.CharField(max_length=100)
    fest = models.ForeignKey(Fest, on_delete=models.CASCADE, related_name='participation_rules')
    scope = models.CharField(max_length=20, choices=SCOPE_CHOICES, default='Student')
    min_allowed = models.IntegerField(default=0)
    max_allowed = models.IntegerField(default=1)
    programs = models.ManyToManyField('Program', related_name='applied_rules', blank=True)

    def __str__(self):
        fest_name = self.fest.name if self.fest else "Any Fest"
        return f"{fest_name} | {self.scope}: '{self.name}' (Max: {self.max_allowed})"
    

class ProgramSectionCount(models.Model):
    program = models.ForeignKey(Program, on_delete=models.CASCADE, related_name='section_counts')
    section = models.CharField(max_length=50)
    count = models.IntegerField(default=0)

    class Meta:
        unique_together = ('program', 'section')

    def __str__(self):
        return f"{self.program.name} - {self.section}: {self.count}"

class LeaderProfile(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="leader_profiles")
    fest = models.ForeignKey(Fest, on_delete=models.CASCADE, related_name="leader_profiles", null=True, blank=True)
    house = models.CharField(max_length=255, null=True, blank=True)
    section = models.CharField(max_length=255, null=True, blank=True)
    amount = models.IntegerField(null=True, blank=True)

    class Meta:
        unique_together = ('user', 'fest')

    def __str__(self):
        return f"{self.user.username} - {self.fest.name if self.fest else 'No Fest'} ({self.house})"


class ControllerProfile(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="controller_profiles")
    fest = models.ForeignKey(Fest, on_delete=models.CASCADE, related_name="controller_profiles")
    section = models.CharField(max_length=255, null=True, blank=True)
    house = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        unique_together = ('user', 'fest')

    def __str__(self):
        section_display = self.section if self.section else 'All Sections'
        return f"{self.user.username} - {self.fest.name} ({section_display})"


class Student(models.Model):
    adno = models.CharField(max_length=5, null=True, blank=True)
    name = models.CharField(max_length=50, null=True, blank=True)
    father = models.CharField(max_length=50, null=True, blank=True)
    section = models.CharField(max_length=10, null=True, blank=True)
    locality = models.CharField(max_length=50, null=True, blank=True)
    state = models.CharField(max_length=50, null=True, blank=True)
    village = models.CharField(max_length=50, null=True, blank=True)
    grade = models.CharField(max_length=3, null=True, blank=True)
    chest_number = models.CharField(max_length=20, null=True, blank=True, help_text="Unique or fest-assigned chest number")
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, blank=True, related_name='students')
    house = models.CharField(max_length=50, null=True, blank=True)
    point = models.IntegerField(null=True, blank=True)
    amount = models.IntegerField(null=True, blank=True)
    profile_image_url = models.URLField(max_length=500, null=True, blank=True, help_text="External image URL for live result dashboards (e.g. Cloudinary, Imgur, Google Drive).")
    assigned_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_students")
    assigned_at = models.DateTimeField(null=True, blank=True)
    enrolled_programs = models.ManyToManyField(Program, related_name='enrolled_students', blank=True)
    fest = models.ForeignKey(Fest, on_delete=models.CASCADE, related_name='students', null=True, blank=True)

    @property
    def display_house_name(self):
        if self.house:
            from controller.models import LeaderProfile
            qs = LeaderProfile.objects.filter(user__username=self.house)
            if self.fest:
                qs = qs.filter(fest=self.fest)
            profile = qs.first()
            if profile and profile.house:
                return profile.house
            return self.house

        if self.assigned_by:
            from controller.models import LeaderProfile
            qs = LeaderProfile.objects.filter(user=self.assigned_by)
            if self.fest:
                qs = qs.filter(fest=self.fest)
            profile = qs.first()
            if profile and profile.house:
                return profile.house

        return ""

    def __str__(self):
        chest_tag = f" [#{self.chest_number}]" if self.chest_number else ""
        return f"{self.name} ({self.adno}){chest_tag}" if self.name else f"Student {self.id}"


class LiveAuctionState(models.Model):
    student = models.OneToOneField(Student, on_delete=models.CASCADE, related_name='auction_state')
    current_highest_amount = models.IntegerField(default=0)
    current_highest_bidder = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    expires_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=False)

    def __str__(self):
        return f"Auction for {self.student.name}: {self.current_highest_amount} by {self.current_highest_bidder.username if self.current_highest_bidder else 'None'}"


class BidLog(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='bids')
    leader = models.ForeignKey(User, on_delete=models.CASCADE)
    amount = models.IntegerField()
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Bid of {self.amount} for {self.student.name} by {self.leader.username} at {self.timestamp}"




class ProgramParticipant(models.Model):
    program = models.ForeignKey(Program, on_delete=models.CASCADE, related_name="program_participants", null=True)
    participant = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="student_programs", null=True)
    role = models.CharField(max_length=20, default='Participant')
    group_index = models.IntegerField(default=0, null=True, blank=True)
    chest_number = models.CharField(max_length=20, null=True, blank=True, help_text="Stage/lot chest number for this program")
    
    # Scoring Fields
    obtained_marks = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    max_marks = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    percentage = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    grade = models.CharField(max_length=5, null=True, blank=True)
    position = models.IntegerField(null=True, blank=True)
    points_awarded = models.IntegerField(default=0)

    # Content Registration Fields
    topic_title = models.CharField(max_length=255, null=True, blank=True, help_text="The title of the song, speech, or topic.")
    topic_description = models.TextField(null=True, blank=True, help_text="The lyrics, abstract, or full description of the content.")
    content_submitted_at = models.DateTimeField(null=True, blank=True, help_text="Timestamp of when the leader submitted this content.")
    content_title = models.CharField(max_length=255, null=True, blank=True)
    content_text = models.TextField(null=True, blank=True, help_text="Lyrics, speech, or content body.")

    def save(self, *args, **kwargs):
        # Keep topic_* and content_* synchronized
        if self.topic_title and not self.content_title:
            self.content_title = self.topic_title
        elif self.content_title and not self.topic_title:
            self.topic_title = self.content_title

        if self.topic_description and not self.content_text:
            self.content_text = self.topic_description
        elif self.content_text and not self.topic_description:
            self.topic_description = self.content_text

        super().save(*args, **kwargs)

    class Meta:
        unique_together = ('program', 'participant')

    @property
    def display_chest_number(self):
        if self.chest_number:
            return self.chest_number
        if self.participant and self.participant.chest_number:
            return self.participant.chest_number
        return ""

    def clean(self):
        super().clean()
        if not self.participant or not self.program:
            return

        from controller.utils import check_registration_limits
        check_registration_limits(self.participant, self.program)

        # Note: House quota and schedule clash validations are handled in the frontend UI
        # (assign_students.html) as non-blocking violations so leaders can fix them later.

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.participant} in {self.program}"

class JudgeProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="judge_profile")
    max_programs = models.IntegerField(default=5, help_text="Maximum programs this judge can handle")

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} (Max: {self.max_programs})"


class PriorityOption(models.Model):
    OPTION_TYPES = [
        ('Language', 'Language'),
        ('Genre', 'Genre'),
        ('General', 'General'),
    ]
    name = models.CharField(max_length=100)
    option_type = models.CharField(max_length=50, choices=OPTION_TYPES, default='Language')
    fest = models.ForeignKey(Fest, on_delete=models.CASCADE, related_name="priority_options", null=True, blank=True)

    class Meta:
        unique_together = ('fest', 'name', 'option_type')
        ordering = ['option_type', 'name']

    def __str__(self):
        return f"{self.name} ({self.option_type})"


class JudgePriority(models.Model):
    judge = models.ForeignKey(User, on_delete=models.CASCADE, related_name="priorities")
    option = models.ForeignKey(PriorityOption, on_delete=models.CASCADE, related_name="judge_priorities")
    priority = models.IntegerField(default=0, help_text="Priority score (e.g. 1-10 or 0)")

    class Meta:
        unique_together = ('judge', 'option')

    def __str__(self):
        return f"{self.judge.username} - {self.option.name}: {self.priority}"


class ProgramJudge(models.Model):
    program = models.ForeignKey(Program, on_delete=models.CASCADE, related_name="program_judges", null=True, blank=True)
    judge = models.ForeignKey(User, on_delete=models.CASCADE, related_name="judged_programs")
    fest = models.ForeignKey(Fest, on_delete=models.CASCADE, related_name="program_judges", null=True, blank=True)

    class Meta:
        unique_together = ('program', 'judge')

    def __str__(self):
        if self.program:
            return f"{self.judge.username} for {self.program}"
        return f"{self.judge.username} (Judge)"

Registration = ProgramParticipant

class Score(models.Model):
    registration = models.ForeignKey(ProgramParticipant, on_delete=models.CASCADE, related_name='scores')
    judge = models.ForeignKey(User, on_delete=models.CASCADE, related_name='given_scores')
    fest = models.ForeignKey(Fest, on_delete=models.CASCADE, related_name='scores', null=True, blank=True)
    marks = models.DecimalField(max_digits=5, decimal_places=2)
    remarks = models.TextField(blank=True, null=True)

    class Meta:
        unique_together = ('registration', 'judge')

    def __str__(self):
        return f"{self.registration} - {self.judge.username}: {self.marks}"

Marks = Score

class Result(models.Model):
    program = models.ForeignKey(Program, on_delete=models.CASCADE, related_name='results')
    registration = models.OneToOneField(ProgramParticipant, on_delete=models.CASCADE, related_name='result')
    position = models.IntegerField(null=True, blank=True, help_text="1 for 1st, 2 for 2nd, etc.")
    grade = models.CharField(max_length=2, null=True, blank=True, help_text="A, B, C, etc.")
    house_points = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    student_points = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    is_published = models.BooleanField(default=False)

    class Meta:
        ordering = ['position', '-house_points']

    def __str__(self):
        return f"{self.program.name} - {self.registration}: Pos {self.position}, Gr {self.grade}"


class ContentRegistrationSetting(models.Model):
    is_registration_open = models.BooleanField(default=False)
    registration_deadline = models.DateTimeField(null=True, blank=True)
    similarity_threshold = models.IntegerField(default=75, help_text="Percentage 1-100")
    similarity_scope = models.CharField(
        max_length=20,
        choices=[
            ('PROGRAM', 'Same Program'),
            ('CATEGORY', 'Same Category'),
            ('SECTION', 'Same Section')
        ],
        default='PROGRAM'
    )
    min_words = models.IntegerField(default=0)
    max_words = models.IntegerField(default=5000)

    def save(self, *args, **kwargs):
        self.pk = 1  # Ensure Singleton pattern
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Content Registration Settings (Open: {self.is_registration_open}, Scope: {self.similarity_scope}, Threshold: {self.similarity_threshold}%)"

