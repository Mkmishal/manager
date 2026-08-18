#This is not in use now
from django import forms
from .models import Program, Student, ProgramParticipant, GradeRule, PointSchema

class AssignStudentForm(forms.ModelForm):
    class Meta:
        model = ProgramParticipant
        fields = ['student', 'program']

    student = forms.ModelChoiceField(queryset=Student.objects.all(), label="Select Student")
    program = forms.ModelChoiceField(queryset=Program.objects.all(), label="Select Program")


class ProgramForm(forms.ModelForm):
    class Meta:
        model = Program
        exclude = ['fest']
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        fest = kwargs.pop('fest', None)
        super().__init__(*args, **kwargs)
        from .models import SystemSetting, Category, Fest
        
        if not fest:
            fest = Fest.objects.filter(is_active_fest=True).first()
            
        if fest:
            base_qs = SystemSetting.objects.filter(fest=fest)
            categories = Category.objects.filter(fest=fest)
        else:
            base_qs = SystemSetting.objects.none()
            categories = Category.objects.none()
            
        sections = base_qs.filter(setting_type='OTHER', key='section').values_list('value', flat=True).distinct()
        types = base_qs.filter(setting_type='TYPE').values_list('value', flat=True).distinct()
        skills = base_qs.filter(setting_type='SKILL').values_list('value', flat=True).distinct()
        modes = base_qs.filter(setting_type='MODE').values_list('value', flat=True).distinct()

        self.fields['section'] = forms.ChoiceField(choices=[('', '---------')] + [(s, s) for s in sorted(sections)], required=False)
        self.fields['category'] = forms.ModelChoiceField(queryset=categories, empty_label='---------', required=False)
        self.fields['type'] = forms.ChoiceField(choices=[('', '---------')] + [(t, t) for t in sorted(types)], required=False)
        self.fields['skill'] = forms.ChoiceField(choices=[('', '---------')] + [(sk, sk) for sk in sorted(skills)], required=False)
        self.fields['mode'] = forms.ChoiceField(choices=[('', '---------')] + [(m, m) for m in sorted(modes)], required=False)


class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        exclude = ['user', 'assigned_by', 'assigned_at', 'amount', 'fest']

    def __init__(self, *args, **kwargs):
        fest = kwargs.pop('fest', None)
        super().__init__(*args, **kwargs)
        from .models import SystemSetting, Category, Fest
        
        if not fest:
            fest = Fest.objects.filter(is_active_fest=True).first()
            
        if fest:
            base_qs = SystemSetting.objects.filter(fest=fest)
            categories = Category.objects.filter(fest=fest)
        else:
            base_qs = SystemSetting.objects.none()
            categories = Category.objects.none()
            
        sections = base_qs.filter(setting_type='OTHER', key='section').values_list('value', flat=True).distinct()

        self.fields['section'] = forms.ChoiceField(choices=[('', '---------')] + [(s, s) for s in sorted(sections)], required=False)
        self.fields['category'] = forms.ModelChoiceField(queryset=categories, empty_label='---------', required=False)

class GradeRuleForm(forms.ModelForm):
    class Meta:
        model = GradeRule
        fields = ['grade_name', 'min_percentage']
        
class PointSchemaForm(forms.ModelForm):
    class Meta:
        model = PointSchema
        fields = ['program_type', 'is_starred_level', 'participant_count_threshold', 'first_place_points', 'second_place_points', 'third_place_points']
        
    def __init__(self, *args, **kwargs):
        fest = kwargs.pop('fest', None)
        super().__init__(*args, **kwargs)
        from .models import SystemSetting, Fest
        if not fest:
            fest = Fest.objects.filter(is_active_fest=True).first()
            
        if fest:
            base_qs = SystemSetting.objects.filter(fest=fest)
        else:
            base_qs = SystemSetting.objects.none()
            
        types = base_qs.filter(setting_type='TYPE').values_list('value', flat=True).distinct()
        self.fields['program_type'] = forms.ChoiceField(choices=[('', '---------')] + [(t, t) for t in sorted(types)])

from django.contrib.auth.models import User, Group
from .models import Fest, LeaderProfile, ControllerProfile

class UserBaseForm(forms.ModelForm):
    number = forms.CharField(required=False, label='Mobile')
    group = forms.ChoiceField(choices=[], required=False)
    fest = forms.ChoiceField(choices=[], required=False)
    house = forms.CharField(required=False)
    amount = forms.IntegerField(required=False)
    section = forms.MultipleChoiceField(choices=[], required=False)

    class Meta:
        model = User
        fields = ['username', 'first_name', 'email']

    def __init__(self, *args, **kwargs):
        fest = kwargs.pop('fest', None)
        super().__init__(*args, **kwargs)
        from .models import SystemSetting, Category, Fest
        if not fest:
            fest = Fest.objects.filter(is_active_fest=True).first()
            
        if fest:
            base_qs = SystemSetting.objects.filter(fest=fest)
            categories = Category.objects.filter(fest=fest)
        else:
            base_qs = SystemSetting.objects.none()
            categories = Category.objects.none()
            
        sections = base_qs.filter(setting_type='OTHER', key='section').values_list('value', flat=True).distinct()
        
        self.fields['section'].choices = [(s, s) for s in sorted(sections)]
        
        # Populate group choices
        groups = Group.objects.all().values_list('name', flat=True)
        self.fields['group'].choices = [('', '-- Select Group --')] + [(g, g) for g in groups]
        
        # Populate fest choices
        fests = Fest.objects.all()
        self.fields['fest'].choices = [('', '-- Select Fest --')] + [(str(f.id), f.name) for f in fests]

    def save_profiles(self, user):
        group_name = self.cleaned_data.get('group')
        fest_id = self.cleaned_data.get('fest')
        house_name = self.cleaned_data.get('house')
        amount = self.cleaned_data.get('amount')
        sections = self.cleaned_data.get('section') or []

        if house_name:
            house_name = house_name.strip()
            if house_name.lower() == 'none' or house_name == '':
                house_name = None

        fest = None
        if fest_id:
            try:
                fest = Fest.objects.get(id=fest_id)
            except Fest.DoesNotExist:
                pass
        
        if not fest:
            # Fallback to active fest
            fest = Fest.objects.filter(is_active_fest=True).first()

        if group_name == 'Leader' and fest:
            section_name = ",".join(sections) if sections else None
            profile, _ = LeaderProfile.objects.get_or_create(user=user, fest=fest)
            profile.house = house_name
            profile.amount = amount
            profile.section = section_name
            profile.save()

        elif group_name == 'Manager' and fest:
            fest.managers.add(user)

        elif group_name in ['Controller', 'Teacher'] and fest:
            section_name = ",".join(sections) if sections else None
            ControllerProfile.objects.update_or_create(
                user=user, fest=fest,
                defaults={'section': section_name}
            )


class UserCreationForm(UserBaseForm):
    def clean_username(self):
        username = self.cleaned_data.get('username')
        if User.objects.filter(username=username).exists():
            raise forms.ValidationError('Username already exists')
        return username

    def save(self, commit=True):
        user = super().save(commit=False)
        user.last_name = self.cleaned_data.get('number') or ''
        user.set_password(self.cleaned_data.get('username'))
        if commit:
            user.save()
            group_name = self.cleaned_data.get('group')
            if group_name:
                group, _ = Group.objects.get_or_create(name=group_name)
                user.groups.add(group)
            self.save_profiles(user)
        return user


class UserEditForm(UserBaseForm):
    is_active = forms.BooleanField(required=False)
    is_staff = forms.BooleanField(required=False)

    def save(self, commit=True):
        user = super().save(commit=False)
        user.last_name = self.cleaned_data.get('number') or ''
        user.is_active = self.cleaned_data.get('is_active', True)
        user.is_staff = self.cleaned_data.get('is_staff', False)
        
        if commit:
            user.save()
            
            # Update Group
            group_name = self.cleaned_data.get('group')
            user.groups.clear()
            if group_name:
                group, _ = Group.objects.get_or_create(name=group_name)
                user.groups.add(group)

            # Cleanup old profiles
            if group_name != 'Leader':
                LeaderProfile.objects.filter(user=user).delete()
            if group_name not in ['Controller', 'Teacher']:
                ControllerProfile.objects.filter(user=user).delete()
            if group_name != 'Manager':
                user.managed_fests.clear()
            else:
                user.managed_fests.clear() # clear previous manager assignments before adding new

            self.save_profiles(user)
        return user

