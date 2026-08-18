from django.contrib import admin
from import_export.admin import ImportExportActionModelAdmin
from .models import *
from import_export.admin import ImportExportModelAdmin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User
from .resources import UserResource  # if you put it in resources.py


# Register your models here.

from django import forms
from .models import Program, Student, ParticipationRule, Fest, LiveAuctionState, BidLog, SystemSetting, GradeRule, PointSchema, Category

class FestTenantAdmin(admin.ModelAdmin):
    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser or request.user.groups.filter(name='Admin').exists():
            return qs
        if request.user.groups.filter(name='Manager').exists():
            return qs.filter(fest__managers=request.user)
        return qs.none()

    def save_model(self, request, obj, form, change):
        if not (request.user.is_superuser or request.user.groups.filter(name='Admin').exists()):
            if request.user.groups.filter(name='Manager').exists():
                if not getattr(obj, 'fest', None):
                    active_fest = request.user.managed_fests.filter(is_active_fest=True).first() or request.user.managed_fests.first()
                    if active_fest:
                        obj.fest = active_fest
        super().save_model(request, obj, form, change)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if not (request.user.is_superuser or request.user.groups.filter(name='Admin').exists()):
            if request.user.groups.filter(name='Manager').exists():
                related_model = db_field.remote_field.model
                
                has_fest = False
                for field in related_model._meta.get_fields():
                    if field.name == 'fest' and (field.is_relation and field.many_to_one):
                        has_fest = True
                        break
                
                if has_fest:
                    kwargs["queryset"] = related_model.objects.filter(fest__managers=request.user)
                elif related_model.__name__ == 'Fest':
                    kwargs["queryset"] = related_model.objects.filter(managers=request.user)
            else:
                kwargs["queryset"] = db_field.remote_field.model.objects.none()
                
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class FestChildTenantAdmin(admin.ModelAdmin):
    fest_parent_field = None

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser or request.user.groups.filter(name='Admin').exists():
            return qs
        if request.user.groups.filter(name='Manager').exists() and self.fest_parent_field:
            filter_kwargs = {f"{self.fest_parent_field}__fest__managers": request.user}
            return qs.filter(**filter_kwargs)
        return qs.none()

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if not (request.user.is_superuser or request.user.groups.filter(name='Admin').exists()):
            if request.user.groups.filter(name='Manager').exists():
                related_model = db_field.remote_field.model
                
                has_fest = False
                for field in related_model._meta.get_fields():
                    if field.name == 'fest' and (field.is_relation and field.many_to_one):
                        has_fest = True
                        break
                
                if has_fest:
                    kwargs["queryset"] = related_model.objects.filter(fest__managers=request.user)
                elif related_model.__name__ == 'Fest':
                    kwargs["queryset"] = related_model.objects.filter(managers=request.user)
                else:
                    for f in related_model._meta.get_fields():
                        if f.is_relation and f.many_to_one:
                            target_model = f.remote_field.model
                            target_has_fest = any(tf.name == 'fest' and tf.is_relation and tf.many_to_one for tf in target_model._meta.get_fields())
                            if target_has_fest:
                                filter_kwargs = {f"{f.name}__fest__managers": request.user}
                                kwargs["queryset"] = related_model.objects.filter(**filter_kwargs).distinct()
                                break
            else:
                kwargs["queryset"] = db_field.remote_field.model.objects.none()

        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class ProgramAdminForm(forms.ModelForm):
    class Meta:
        model = Program
        fields = '__all__'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        sections = SystemSetting.objects.filter(setting_type='OTHER', key='section').values_list('value', flat=True).distinct()
        types = SystemSetting.objects.filter(setting_type='TYPE').values_list('value', flat=True).distinct()
        skills = SystemSetting.objects.filter(setting_type='SKILL').values_list('value', flat=True).distinct()
        modes = SystemSetting.objects.filter(setting_type='MODE').values_list('value', flat=True).distinct()

        self.fields['section'] = forms.ChoiceField(choices=[('', '---------')] + [(s, s) for s in sorted(sections)], required=False)
        self.fields['type'] = forms.ChoiceField(choices=[('', '---------')] + [(t, t) for t in sorted(types)], required=False)
        self.fields['skill'] = forms.ChoiceField(choices=[('', '---------')] + [(sk, sk) for sk in sorted(skills)], required=False)
        self.fields['mode'] = forms.ChoiceField(choices=[('', '---------')] + [(m, m) for m in sorted(modes)], required=False)


class StudentAdminForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = '__all__'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        sections = SystemSetting.objects.filter(setting_type='OTHER', key='section').values_list('value', flat=True).distinct()
        self.fields['section'] = forms.ChoiceField(choices=[('', '---------')] + [(s, s) for s in sorted(sections)], required=False)


@admin.register(Program)
class studentdata(FestTenantAdmin, ImportExportActionModelAdmin):
    form = ProgramAdminForm
    list_display = ('code', 'name', 'category', 'mode', 'type', 'skill', 'requires_content_registration', 'is_quiz')
    list_filter = ('category', 'mode', 'type', 'skill', 'requires_content_registration')
    list_editable = ('requires_content_registration',)

@admin.register(Student)
class students(FestTenantAdmin, ImportExportActionModelAdmin):
    form = StudentAdminForm
    list_display = ('adno', 'chest_number', 'name', 'father', 'category', 'grade', 'house', 'point')
    search_fields = ('adno', 'chest_number', 'name', 'house')
    actions = ['audit_program_limits']

    @admin.action(description="Audit participation rules")
    def audit_program_limits(self, request, queryset):
        from .models import ParticipationRule
        from django.contrib import messages

        exceeded_details = []
        met_count = 0

        for student in queryset:
            student_rules = ParticipationRule.objects.filter(scope='Student')
            student_exceeded = []
            
            for rule in student_rules:
                bucket_program_ids = rule.programs.values_list('id', flat=True)
                current_count = student.enrolled_programs.filter(id__in=bucket_program_ids).count()
                if current_count > rule.max_allowed:
                    student_exceeded.append(f"Rule '{rule.name}' (has {current_count}, limit is {rule.max_allowed})")

            if student_exceeded:
                exceeded_details.append(f"{student.name} ({student.adno}): " + ", ".join(student_exceeded))
            else:
                met_count += 1

        if exceeded_details:
            msg = f"Audit complete. {met_count} students met all rules. The following students exceeded their limits:\n" + "\n".join(exceeded_details)
            self.message_user(request, msg, messages.WARNING)
        else:
            self.message_user(request, "Audit complete. All selected students met their rules.", messages.SUCCESS)

@admin.register(ParticipationRule)
class ParticipationRuleAdmin(FestTenantAdmin):
    list_display = ('name', 'fest', 'scope', 'min_allowed', 'max_allowed')
    list_filter = ('fest', 'scope')
    search_fields = ('name',)
    filter_horizontal = ('programs',)

@admin.register(OnlineProfile)
class OnlineProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'last_seen', 'is_online')

@admin.register(Fest)
class FestAdmin(admin.ModelAdmin):
    list_display = ('name', 'is_active_fest')
    filter_horizontal = ('managers',)

    def has_module_permission(self, request):
        return request.user.is_superuser or request.user.groups.filter(name='Admin').exists()

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser or request.user.groups.filter(name='Admin').exists()

    def has_add_permission(self, request):
        return request.user.is_superuser or request.user.groups.filter(name='Admin').exists()

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser or request.user.groups.filter(name='Admin').exists()

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser or request.user.groups.filter(name='Admin').exists()

@admin.register(LiveAuctionState)
class LiveAuctionStateAdmin(FestChildTenantAdmin):
    list_display = ('student', 'current_highest_amount', 'current_highest_bidder', 'expires_at', 'is_active')
    fest_parent_field = 'student'

@admin.register(BidLog)
class BidLogAdmin(FestChildTenantAdmin):
    list_display = ('student', 'leader', 'amount', 'timestamp')
    fest_parent_field = 'student'

@admin.register(SystemSetting)
class SystemSettingAdmin(FestTenantAdmin):
    list_display = ('setting_type', 'key', 'value')

@admin.register(GradeRule)
class GradeRuleAdmin(FestTenantAdmin):
    list_display = ('fest', 'grade_name', 'min_percentage')

@admin.register(PointSchema)
class PointSchemaAdmin(FestTenantAdmin):
    list_display = ('fest', 'program_type', 'is_starred_level', 'participant_count_threshold', 'first_place_points', 'second_place_points', 'third_place_points')

@admin.register(ProgramParticipant)
class ProgramParticipantAdmin(FestChildTenantAdmin):
    list_display = ('program', 'participant', 'chest_number', 'role', 'topic_title', 'content_submitted_at')
    search_fields = ('program__name', 'participant__name', 'chest_number', 'topic_title', 'topic_description', 'content_title', 'content_text')
    fest_parent_field = 'program'

@admin.register(ProgramJudge)
class ProgramJudgeAdmin(FestChildTenantAdmin):
    list_display = ('program', 'judge')
    fest_parent_field = 'program'

@admin.register(Score)
class ScoreAdmin(FestChildTenantAdmin):
    list_display = ('registration', 'judge', 'fest', 'marks', 'remarks')
    fest_parent_field = 'registration__program'

@admin.register(Result)
class ResultAdmin(FestChildTenantAdmin):
    list_display = ('program', 'registration', 'position', 'grade', 'house_points', 'student_points', 'is_published')
    fest_parent_field = 'program'

from django.db import models as db_models

@admin.register(LeaderProfile)
class LeaderProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'fest', 'house', 'amount')

class FestUserAdmin(ImportExportModelAdmin, UserAdmin):
    resource_class = UserResource

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        if request.user.is_superuser or request.user.groups.filter(name='Admin').exists():
            return qs
        if request.user.groups.filter(name='Manager').exists():
            managed_fest_ids = request.user.managed_fests.values_list('id', flat=True)
            return qs.filter(
                db_models.Q(id=request.user.id) |
                db_models.Q(managed_fests__id__in=managed_fest_ids) |
                db_models.Q(leader_profiles__fest__id__in=managed_fest_ids)
            ).distinct()
        return qs.none()

# Unregister the default User admin and re-register
from django.contrib import admin
admin.site.unregister(User)
admin.site.register(User, FestUserAdmin)
admin.site.register(ProgramSectionCount)

@admin.register(ProgramSchedule)
class ProgramScheduleAdmin(FestChildTenantAdmin):
    list_display = ('program', 'round', 'venue', 'date', 'start_time', 'end_time', 'is_hidden')
    fest_parent_field = 'program'
    search_fields = ('program__name', 'venue__name')
    list_filter = ('date', 'venue', 'is_hidden')

@admin.register(FestTimeline)
class FestTimelineAdmin(FestTenantAdmin):
    list_display = ('fest', 'date', 'start_time', 'end_time')
    list_filter = ('fest', 'date')

@admin.register(FestBreak)
class FestBreakAdmin(FestChildTenantAdmin):
    list_display = ('timeline', 'name', 'start_time', 'end_time')
    fest_parent_field = 'timeline'
    
