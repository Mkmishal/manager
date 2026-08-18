from django import forms
from .models import Quiz, Round, Question, Option, QuizSession

class QuizForm(forms.ModelForm):
    class Meta:
        model = Quiz
        fields = ['title', 'description']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter Quiz Title'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Optional: describe what this quiz covers…'}),
        }

class QuizSessionForm(forms.ModelForm):
    class Meta:
        model = QuizSession
        fields = ['pacing_mode', 'show_answers', 'show_score', 'anti_cheating', 'shuffle_questions', 'shuffle_options', 'max_participants']
        widgets = {
            'pacing_mode': forms.Select(attrs={'class': 'form-select'}),
            'show_answers': forms.Select(attrs={'class': 'form-select'}),
            'show_score': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'anti_cheating': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'shuffle_questions': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'shuffle_options': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'max_participants': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Leave empty for unlimited'})
        }

class RoundForm(forms.ModelForm):
    """Used by the Round-Based builder wizard to create a new Round."""
    class Meta:
        model = Round
        fields = ['name', 'question_type', 'default_time_limit', 'default_points']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': "e.g. 'Geography Round'",
                'id': 'id_round_name',
            }),
            # question_type is a hidden input — selection is done via card UI + JS
            'question_type': forms.HiddenInput(attrs={'id': 'id_question_type', 'value': 'MCQ'}),
            'default_time_limit': forms.NumberInput(attrs={
                'class': 'form-control', 'min': 5, 'max': 600, 'id': 'id_default_time_limit',
            }),
            'default_points': forms.NumberInput(attrs={
                'class': 'form-control', 'min': 0, 'id': 'id_default_points',
            }),
        }

class QuestionForm(forms.ModelForm):
    time_limit_seconds = forms.IntegerField(required=False, initial=30, widget=forms.NumberInput(attrs={'class': 'form-control'}))
    points = forms.IntegerField(required=False, initial=1000, widget=forms.NumberInput(attrs={'class': 'form-control'}))
    negative_points = forms.IntegerField(required=False, initial=0, widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Deduction for wrong answer'}))
    round_number = forms.IntegerField(required=False, initial=1, widget=forms.NumberInput(attrs={'class': 'form-control', 'min': 1}))
    round_name = forms.CharField(required=False, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Geography'}))

    class Meta:
        model = Question
        fields = ['text', 'question_type', 'media_file', 'media_type', 'time_limit_seconds', 'points', 'negative_points', 'is_targeted_individual', 'hints', 'round_number', 'round_name']
        widgets = {
            'text': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Enter Question'}),
            'question_type': forms.Select(attrs={'class': 'form-select'}),
            'media_file': forms.FileInput(attrs={'class': 'form-control'}),
            'media_type': forms.Select(attrs={'class': 'form-select'}),
            'is_targeted_individual': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'hints': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Comma-separated hints (e.g. It is blue, Has 4 legs)'})
        }
        
    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('time_limit_seconds') is None:
            cleaned_data['time_limit_seconds'] = 30
        if cleaned_data.get('points') is None:
            cleaned_data['points'] = 1000
        if cleaned_data.get('negative_points') is None:
            cleaned_data['negative_points'] = 0
        return cleaned_data

class OptionForm(forms.ModelForm):
    class Meta:
        model = Option
        fields = ['text', 'is_correct']
        widgets = {
            'text': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Option text'}),
            'is_correct': forms.CheckboxInput(attrs={'class': 'form-check-input'})
        }

OptionFormSet = forms.inlineformset_factory(
    Question, 
    Option, 
    form=OptionForm,
    extra=4,
    min_num=0,
    max_num=10,
    validate_min=False,
    can_delete=True
)

class JoinQuizForm(forms.Form):
    pin = forms.CharField(max_length=6, widget=forms.TextInput(attrs={'class': 'form-control form-control-lg text-center', 'placeholder': 'Game PIN'}))
    display_name = forms.CharField(max_length=100, required=False, widget=forms.TextInput(attrs={'class': 'form-control form-control-lg text-center', 'placeholder': 'Your Name'}))
