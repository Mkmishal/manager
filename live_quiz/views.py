from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponse
from django.urls import reverse
import csv
from .models import Quiz, Round, Question, Option, QuizSession, Participant, ParticipantAnswer
from .forms import QuizForm, QuestionForm, OptionFormSet, JoinQuizForm, QuizSessionForm, RoundForm

# =======================
# Creator Flow
# =======================

@login_required
def dashboard(request):
    total_quizzes = Quiz.objects.filter(creator=request.user).count()
    user_sessions = QuizSession.objects.filter(host=request.user)
    total_sessions = user_sessions.count()
    total_participants = Participant.objects.filter(session__in=user_sessions).count()
    recent_quizzes = Quiz.objects.filter(creator=request.user).order_by('-created_at')[:3]
    return render(request, 'live_quiz/dashboard.html', {
        'total_quizzes': total_quizzes,
        'total_sessions': total_sessions,
        'total_participants': total_participants,
        'recent_quizzes': recent_quizzes
    })

@login_required
def session_list(request):
    sessions = QuizSession.objects.filter(host=request.user).select_related('quiz').order_by('-created_at')
    return render(request, 'live_quiz/session_list.html', {'sessions': sessions})

@login_required
def quiz_list(request):
    quizzes = Quiz.objects.filter(creator=request.user).order_by('-created_at')
    return render(request, 'live_quiz/quiz_list.html', {'quizzes': quizzes})

@login_required
def quiz_create(request):
    if request.method == 'POST':
        form = QuizForm(request.POST)
        if form.is_valid():
            quiz = form.save(commit=False)
            quiz.creator = request.user
            quiz.save()
            messages.success(request, 'Quiz created! Now choose a builder format.')
            return redirect('live_quiz:quiz_format_select', quiz_id=quiz.id)
    else:
        form = QuizForm()
    return render(request, 'live_quiz/quiz_form.html', {'form': form})

@login_required
def quiz_edit(request, quiz_id):
    quiz = get_object_or_404(Quiz, id=quiz_id, creator=request.user)
    if request.method == 'POST':
        form = QuizForm(request.POST, instance=quiz)
        if form.is_valid():
            form.save()
            messages.success(request, 'Quiz details updated!')
            return redirect('live_quiz:quiz_format_select', quiz_id=quiz.id)
    else:
        form = QuizForm(instance=quiz)
    return render(request, 'live_quiz/quiz_form.html', {'form': form, 'quiz': quiz})

@login_required
def quiz_format_select(request, quiz_id):
    """Step 2: Choose Round-Based vs Single-Round format and save has_rounds."""
    quiz = get_object_or_404(Quiz, id=quiz_id, creator=request.user)
    if request.method == 'POST':
        has_rounds = request.POST.get('has_rounds') == 'true'
        quiz.has_rounds = has_rounds
        quiz.save()
        if has_rounds:
            return redirect('live_quiz:build_rounds', quiz_id=quiz.id)
        else:
            return redirect('live_quiz:build_single', quiz_id=quiz.id)
    return render(request, 'live_quiz/quiz_format_select.html', {'quiz': quiz})

# ── Round-Based Builder ──────────────────────────────────────────────

@login_required
def build_rounds(request, quiz_id):
    """Round-based question builder. State driven by ?round=<id> query param."""
    quiz = get_object_or_404(Quiz, id=quiz_id, creator=request.user)
    existing_rounds = list(quiz.rounds.all())

    active_round_id = request.GET.get('round')
    active_round = None
    if active_round_id:
        for r in existing_rounds:
            if str(r.id) == str(active_round_id):
                active_round = r
                break

    active_questions = (
        active_round.questions.prefetch_related('options').order_by('id')
        if active_round else []
    )

    return render(request, 'live_quiz/build_rounds.html', {
        'quiz': quiz,
        'existing_rounds': existing_rounds,
        'active_round': active_round,
        'active_questions': active_questions,
    })

@login_required
def add_round(request, quiz_id):
    """POST-only: create a new Round for the quiz and redirect to its builder."""
    quiz = get_object_or_404(Quiz, id=quiz_id, creator=request.user)
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        question_type = request.POST.get('question_type', 'MCQ')
        try:
            default_time_limit = int(request.POST.get('default_time_limit', 30))
        except (ValueError, TypeError):
            default_time_limit = 30
        try:
            default_points = int(request.POST.get('default_points', 1000))
        except (ValueError, TypeError):
            default_points = 1000

        if name:
            new_index = quiz.rounds.count()  # 0-indexed count before create
            round_obj = Round.objects.create(
                quiz=quiz,
                name=name,
                question_type=question_type,
                default_time_limit=default_time_limit,
                default_points=default_points,
                index=new_index,
            )
            messages.success(request, f'Round "{round_obj.name}" created!')
            return redirect(
                reverse('live_quiz:build_rounds', kwargs={'quiz_id': quiz.id})
                + f'?round={round_obj.id}'
            )
        else:
            messages.error(request, 'Round name is required.')
    return redirect('live_quiz:build_rounds', quiz_id=quiz.id)

@login_required
def add_question_to_round(request, quiz_id, round_id):
    """POST-only: add a question to a specific round, inheriting type/time/points."""
    quiz = get_object_or_404(Quiz, id=quiz_id, creator=request.user)
    round_obj = get_object_or_404(Round, id=round_id, quiz=quiz)

    if request.method == 'POST':
        question_id = request.POST.get('question_id')
        text = request.POST.get('text', '').strip()
        if text:
            hints_raw = request.POST.get('hints', '').strip()
            media_file = request.FILES.get('media_file')
            
            if question_id:
                question = get_object_or_404(Question, id=question_id, quiz=quiz)
                question.text = text
                question.hints = hints_raw or None
                if media_file:
                    question.media_file = media_file
                    question.media_type = 'image'
                question.save()
                question.options.all().delete()
                msg = 'Question updated!'
            else:
                question = Question.objects.create(
                    quiz=quiz,
                    round=round_obj,
                    text=text,
                    question_type=round_obj.question_type,
                    time_limit_seconds=round_obj.default_time_limit,
                    points=round_obj.default_points,
                    hints=hints_raw or None,
                    media_file=media_file if media_file else None,
                    media_type='image' if media_file else 'none',
                    requires_manual_grading=round_obj.question_type in ['WORD', 'TEXT', 'TABLE', 'MEDIA'],
                )
                msg = 'Question added!'
            
            q_type = round_obj.question_type
            if q_type == 'TF':
                correct = request.POST.get('tf_answer', 'true')
                Option.objects.create(question=question, text='True',  is_correct=(correct == 'true'))
                Option.objects.create(question=question, text='False', is_correct=(correct == 'false'))
            elif q_type in ['MCQ', 'MULTI']:
                for idx, opt_text in enumerate(request.POST.getlist('option_text[]')):
                    if opt_text.strip():
                        is_correct = request.POST.get(f'is_correct_{idx}') == 'on'
                        Option.objects.create(question=question, text=opt_text.strip(), is_correct=is_correct)
            elif q_type == 'WORD':
                correct_answer = request.POST.get('correct_answer', '').strip()
                if correct_answer:
                    Option.objects.create(question=question, text=correct_answer, is_correct=True)
            messages.success(request, msg)
        else:
            messages.error(request, 'Question text cannot be empty.')
            question = None # Default so it doesn't break if not assigned

    url = reverse('live_quiz:build_rounds', kwargs={'quiz_id': quiz.id}) + f'?round={round_obj.id}'
    if request.method == 'POST' and text and question:
        url += f'#question-{question.id}'
        
    return redirect(url)

# ── Single-Round Builder ─────────────────────────────────────────────

@login_required
def build_single(request, quiz_id):
    """Single-round question builder — shows all questions and an add form."""
    quiz = get_object_or_404(Quiz, id=quiz_id, creator=request.user)
    questions = quiz.questions.prefetch_related('options').order_by('id')
    return render(request, 'live_quiz/build_single.html', {
        'quiz': quiz,
        'questions': questions,
    })

@login_required
def add_question_single(request, quiz_id):
    """POST-only: add a question (with explicit type/time/points) to a single-round quiz."""
    quiz = get_object_or_404(Quiz, id=quiz_id, creator=request.user)
    if request.method == 'POST':
        question_id = request.POST.get('question_id')
        text = request.POST.get('text', '').strip()
        q_type = request.POST.get('question_type', 'MCQ')
        try:
            time_limit = int(request.POST.get('time_limit_seconds', 30))
        except (ValueError, TypeError):
            time_limit = 30
        try:
            points = int(request.POST.get('points', 1000))
        except (ValueError, TypeError):
            points = 1000
        try:
            negative_points = int(request.POST.get('negative_points', 0))
        except (ValueError, TypeError):
            negative_points = 0
        hints_raw = request.POST.get('hints', '').strip()

        if text:
            media_file = request.FILES.get('media_file')
            
            if question_id:
                question = get_object_or_404(Question, id=question_id, quiz=quiz)
                question.text = text
                question.time_limit_seconds = time_limit
                question.points = points
                question.negative_points = negative_points
                question.hints = hints_raw or None
                # Let's also sync the q_type variable to be the existing question_type to prevent type switching via DOM manipulation
                q_type = question.question_type 
                if media_file:
                    question.media_file = media_file
                    question.media_type = 'image'
                question.save()
                question.options.all().delete()
                msg = 'Question updated!'
            else:
                question = Question.objects.create(
                    quiz=quiz,
                    text=text,
                    question_type=q_type,
                    time_limit_seconds=time_limit,
                    points=points,
                    negative_points=negative_points,
                    hints=hints_raw or None,
                    media_file=media_file if media_file else None,
                    media_type='image' if media_file else 'none',
                    requires_manual_grading=q_type in ['WORD', 'TEXT', 'TABLE', 'MEDIA'],
                )
                msg = 'Question added!'

            if q_type == 'TF':
                correct = request.POST.get('tf_answer', 'true')
                Option.objects.create(question=question, text='True',  is_correct=(correct == 'true'))
                Option.objects.create(question=question, text='False', is_correct=(correct == 'false'))
            elif q_type in ['MCQ', 'MULTI']:
                for idx, opt_text in enumerate(request.POST.getlist('option_text[]')):
                    if opt_text.strip():
                        is_correct = request.POST.get(f'is_correct_{idx}') == 'on'
                        Option.objects.create(question=question, text=opt_text.strip(), is_correct=is_correct)
            elif q_type == 'WORD':
                correct_answer = request.POST.get('correct_answer', '').strip()
                if correct_answer:
                    Option.objects.create(question=question, text=correct_answer, is_correct=True)
            messages.success(request, msg)
        else:
            messages.error(request, 'Question text cannot be empty.')
            question = None

    url = reverse('live_quiz:build_single', kwargs={'quiz_id': quiz.id})
    if request.method == 'POST' and text and question:
        url += f'#question-{question.id}'

    return redirect(url)

@login_required
def download_quiz_template(request):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="quiz_template.csv"'
    writer = csv.writer(response)
    writer.writerow(['Question Text', 'Question Type (MCQ/MULTI/TF/WORD/TEXT/TABLE/HINT)', 'Time Limit (s)', 'Points', 'Negative Points', 'Hints (use | for multiple)', 'Option 1', 'Option 2', 'Option 3', 'Option 4', 'Correct Options (1-4, comma separated)', 'Round Number', 'Round Name'])
    
    # Examples for each type
    writer.writerow(['What is 2+2?', 'MCQ', '30', '100', '0', 'Math is fun|Think simple', '1', '2', '3', '4', '4', '1', 'Math Round'])
    writer.writerow(['Select all prime numbers.', 'MULTI', '45', '200', '50', '2 is prime|9 is not', '2', '4', '7', '9', '1,3', '1', 'Math Round'])
    writer.writerow(['The Earth is flat.', 'TF', '20', '50', '50', '', 'True', 'False', '', '', '2', '2', 'Science Round'])
    writer.writerow(['What is the capital of France?', 'WORD', '30', '150', '0', 'City of Light', '', '', '', '', '', '2', 'Geography Round'])
    writer.writerow(['Explain photosynthesis.', 'TEXT', '120', '500', '0', 'Mention the sun', '', '', '', '', '', '3', 'Hard Science'])
    writer.writerow(['Please enter the periodic table data.', 'TABLE', '60', '300', '0', '', '', '', '', '', '', '3', 'Hard Science'])
    writer.writerow(['Who is the current President of the US?', 'HINT', '60', '1000', '0', 'It changes every 4-8 years|Check the news', '', '', '', '', '', '4', 'Bonus Round'])
    
    return response

@login_required
def import_quiz(request):
    if request.method == 'POST':
        title = request.POST.get('title')
        csv_file = request.FILES.get('file')
        
        if not title or not csv_file:
            messages.error(request, "Title and CSV file are required.")
            return redirect('live_quiz:import_quiz')
            
        if not csv_file.name.endswith('.csv'):
            messages.error(request, "Please upload a valid CSV file.")
            return redirect('live_quiz:import_quiz')
            
        try:
            decoded_file = csv_file.read().decode('utf-8').splitlines()
            reader = csv.reader(decoded_file)
            next(reader) # Skip header
            
            quiz = Quiz.objects.create(
                title=title,
                creator=request.user
            )
            
            for row in reader:
                if len(row) < 11:
                    continue
                q_text = row[0].strip()
                if not q_text:
                    continue
                
                q_type = row[1].strip().upper()
                if q_type not in ['MCQ', 'MULTI', 'TF', 'WORD', 'TEXT', 'TABLE', 'HINT']:
                    q_type = 'MCQ'
                
                try:
                    time_limit = int(row[2].strip() or 30)
                except ValueError:
                    time_limit = 30
                    
                try:
                    points = int(row[3].strip() or 1000)
                except ValueError:
                    points = 1000
                    
                try:
                    neg_points = int(row[4].strip() or 0)
                except ValueError:
                    neg_points = 0
                    
                hints = row[5].strip().replace('|', '\n')
                
                round_number = 1
                round_name = ''
                if len(row) > 11:
                    try:
                        round_number = int(row[11].strip() or 1)
                    except ValueError:
                        round_number = 1
                if len(row) > 12:
                    round_name = row[12].strip()
                
                question = Question.objects.create(
                    quiz=quiz,
                    text=q_text,
                    question_type=q_type,
                    time_limit_seconds=time_limit,
                    points=points,
                    negative_points=neg_points,
                    hints=hints,
                    round_number=round_number,
                    round_name=round_name
                )
                
                if q_type in ['MCQ', 'MULTI', 'TF']:
                    correct_opts = [o.strip() for o in row[10].split(',') if o.strip().isdigit()]
                    for i in range(1, 5):
                        opt_text = row[5+i].strip()
                        if opt_text:
                            Option.objects.create(
                                question=question,
                                text=opt_text,
                                is_correct=str(i) in correct_opts
                            )
                            
                            
            messages.success(request, 'Quiz imported successfully.')
            return redirect('live_quiz:quiz_detail', quiz_id=quiz.id)
            
        except Exception as e:
            messages.error(request, f"Error importing CSV: {str(e)}")
            return redirect('live_quiz:import_quiz')
            
    return render(request, 'live_quiz/import_quiz.html')

@login_required
def quiz_builder(request, quiz_id):
    """Unified router for the Builder Workspace."""
    quiz = get_object_or_404(Quiz, id=quiz_id, creator=request.user)
    if quiz.has_rounds:
        return redirect('live_quiz:build_rounds', quiz_id=quiz.id)
    else:
        return redirect('live_quiz:build_single', quiz_id=quiz.id)

@login_required
def question_delete(request, quiz_id, question_id):
    quiz = get_object_or_404(Quiz, id=quiz_id, creator=request.user)
    question = get_object_or_404(Question, id=question_id, quiz=quiz)
    if request.method == 'POST':
        question.delete()
        messages.success(request, 'Question deleted.')
    return redirect('live_quiz:quiz_detail', quiz_id=quiz.id)

@login_required
def quiz_delete(request, quiz_id):
    quiz = get_object_or_404(Quiz, id=quiz_id, creator=request.user)
    
    if request.method == 'POST':
        delete_reports = request.POST.get('delete_reports') == 'on'
        
        if delete_reports:
            # Delete all related sessions manually (since on_delete is now SET_NULL)
            quiz.sessions.all().delete()
            
        quiz.delete()
        messages.success(request, 'Quiz deleted successfully.')
        return redirect('live_quiz:dashboard')
        
    return render(request, 'live_quiz/quiz_delete.html', {'quiz': quiz})

# =======================
# Session Management
# =======================

@login_required
def start_session(request, quiz_id):
    quiz = get_object_or_404(Quiz, id=quiz_id, creator=request.user)
    if request.method == 'POST':
        form = QuizSessionForm(request.POST)
        if form.is_valid():
            session = form.save(commit=False)
            session.quiz = quiz
            session.quiz_title = quiz.title
            session.host = request.user
            session.status = 'waiting'
            session.current_question_index = 0
            session.save()
            return redirect('live_quiz:quiz_control', session_id=session.id)
    else:
        form = QuizSessionForm()
    
    return render(request, 'live_quiz/start_session.html', {'quiz': quiz, 'form': form})

import os
from django.conf import settings

@login_required
def projector_view(request, session_id):
    session = get_object_or_404(QuizSession, id=session_id, host=request.user)
    
    bgm_files = []
    bgm_dir = os.path.join(settings.BASE_DIR, 'live_quiz', 'static')
    if os.path.exists(bgm_dir):
        for f in os.listdir(bgm_dir):
            if f.lower().endswith(('.mp3', '.wav', '.ogg')):
                bgm_files.append(f)
                
    active_participants = session.participants.filter(is_removed=False)
    
    final_leaderboard = []
    if session.status == 'finished':
        from django.db.models import Count
        participants = session.participants.filter(is_removed=False).annotate(
            completed_count=Count('answers')
        ).order_by('-total_score')
        total_q = session.quiz.questions.count() if session.quiz else 0
        final_leaderboard = [{
            'id': p.id,
            'name': p.display_name,
            'score': p.total_score,
            'completed': p.completed_count,
            'total': total_q
        } for p in participants]
    
    return render(request, 'live_quiz/projector_view.html', {
        'session': session,
        'bgm_files': bgm_files,
        'active_participants': active_participants,
        'final_leaderboard': final_leaderboard
    })

@login_required
def quiz_control(request, session_id):
    session = get_object_or_404(QuizSession, id=session_id, host=request.user)
    
    bgm_files = []
    bgm_dir = os.path.join(settings.BASE_DIR, 'live_quiz', 'static')
    if os.path.exists(bgm_dir):
        for f in os.listdir(bgm_dir):
            if f.lower().endswith(('.mp3', '.wav', '.ogg')):
                bgm_files.append(f)
                
    active_participants = session.participants.filter(is_removed=False)
    
    answers = ParticipantAnswer.objects.filter(
        participant__session=session,
        points_awarded__isnull=True,
        question__question_type__in=['TEXT', 'WORD']
    ).select_related('participant', 'question').order_by('id')
    
    return render(request, 'live_quiz/quiz_control.html', {
        'session': session,
        'bgm_files': bgm_files,
        'active_participants': active_participants,
        'answers': answers
    })

@login_required
def session_delete(request, session_id):
    session = get_object_or_404(QuizSession, id=session_id, host=request.user)
    title = session.quiz_title or (session.quiz.title if session.quiz else f"PIN {session.join_pin}")
    pin = session.join_pin
    session.delete()
    messages.success(request, f"Session '{title}' (PIN: {pin}) was permanently deleted.")
    return redirect('live_quiz:session_list')

# =======================
# Reporting Flow
# =======================

@login_required
def session_report(request, session_id):
    from django.db.models import Count
    session = get_object_or_404(QuizSession, id=session_id, host=request.user)
    participants = session.participants.annotate(completed_count=Count('answers')).order_by('-total_score')
    total_questions = session.quiz.questions.count() if session.quiz else 0
    
    return render(request, 'live_quiz/session_report.html', {
        'session': session,
        'participants': participants,
        'total_questions': total_questions
    })

@login_required
def export_session_report(request, session_id):
    session = get_object_or_404(QuizSession, id=session_id, host=request.user)
    
    response = HttpResponse(content_type='text/csv')
    title = session.quiz_title or "Deleted Quiz"
    response['Content-Disposition'] = f'attachment; filename="report_{session.join_pin}.csv"'
    
    writer = csv.writer(response)
    writer.writerow(['Session PIN', session.join_pin])
    writer.writerow(['Quiz Title', title])
    writer.writerow(['Date', session.created_at.strftime('%Y-%m-%d %H:%M')])
    writer.writerow([])
    
    # Headers
    writer.writerow(['Participant Name', 'Total Score', 'Hints Used'])
    
    participants = session.participants.order_by('-total_score')
    for p in participants:
        total_hints = sum(ans.hints_used for ans in p.answers.all())
        writer.writerow([p.display_name, p.total_score, total_hints])
        
    return response

@login_required
def participant_report(request, session_id, participant_id):
    session = get_object_or_404(QuizSession, id=session_id, host=request.user)
    participant = get_object_or_404(Participant, id=participant_id, session=session)
    answers = participant.answers.select_related('question').prefetch_related('selected_options')
    
    return render(request, 'live_quiz/participant_report.html', {
        'session': session,
        'participant': participant,
        'answers': answers
    })

def recalculate_participant_score(participant_id):
    participant = Participant.objects.get(id=participant_id)
    # Sum all points_awarded
    total = sum(ans.points_awarded for ans in participant.answers.all())
    participant.total_score = total
    participant.save()
    return total

@login_required
def live_grading_desk(request, session_id):
    session = get_object_or_404(QuizSession, id=session_id, host=request.user)
    
    if request.method == 'POST':
        answer_id = request.POST.get('answer_id')
        try:
            points = int(request.POST.get('points', 0))
            answer = ParticipantAnswer.objects.get(id=answer_id, participant__session=session)
            # Only grade if it was ungraded (points_awarded == 0) to avoid double scoring
            if answer.points_awarded == 0:
                # Deduct points for hints used (10% of max points per hint)
                penalty = answer.hints_used * (answer.question.points * 0.10)
                final_points = max(0, int(points - penalty))
                
                answer.points_awarded = final_points
                answer.save()
                
                # Recalculate participant total score
                new_score = recalculate_participant_score(answer.participant.id)
                
                # Sync Leaderboard via WebSockets
                from channels.layers import get_channel_layer
                from asgiref.sync import async_to_sync
                channel_layer = get_channel_layer()
                async_to_sync(channel_layer.group_send)(
                    f'quiz_session_{session.id}',
                    {
                        'type': 'update_leaderboard'
                    }
                )
                
                if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                    from django.http import JsonResponse
                    return JsonResponse({'status': 'success', 'new_score': new_score})
        except (ValueError, ParticipantAnswer.DoesNotExist):
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                from django.http import JsonResponse
                return JsonResponse({'status': 'error'}, status=400)

    # Fetch ungraded written answers
    answers = ParticipantAnswer.objects.filter(
        participant__session=session,
        question__question_type__in=['WORD', 'TEXT', 'TABLE', 'HINT'],
        points_awarded=0
    ).select_related('participant', 'question')
    
    return render(request, 'live_quiz/live_grading.html', {
        'session': session,
        'answers': answers
    })

# =======================
# Participant Flow
# =======================

def join_quiz(request):
    if request.method == 'POST':
        form = JoinQuizForm(request.POST)
        if form.is_valid():
            pin = form.cleaned_data['pin']
            display_name = form.cleaned_data['display_name']
            
            try:
                session = QuizSession.objects.get(join_pin=pin)
                if session.status == 'finished':
                    messages.error(request, 'This quiz session has already completed.')
                elif session.is_locked:
                    messages.error(request, '🔒 The room is locked. The game has already started.')
                else:
                    if request.user.is_authenticated:
                        display_name = request.user.get_full_name() or request.user.username
                        user = request.user
                    else:
                        if not display_name:
                            messages.error(request, 'Please provide a name.')
                            return render(request, 'live_quiz/join_quiz.html', {'form': form})
                        user = None

                    # Check if session is full before adding a new participant
                    max_p = session.max_participants
                    if max_p is not None:
                        active_count = session.participants.filter(is_removed=False).count()
                        
                        # We only want to block NEW participants. If the user is authenticated and already in the session, they can rejoin.
                        if user and session.participants.filter(user=user, is_removed=False).exists():
                            pass # allow them back in
                        elif active_count >= max_p:
                            messages.error(request, 'This quiz session is full.')
                            return render(request, 'live_quiz/join_quiz.html', {'form': form})

                    # If authenticated, try to get existing participant or create
                    if user:
                        participant, _ = Participant.objects.get_or_create(
                            session=session,
                            user=user,
                            defaults={'display_name': display_name}
                        )
                        # If they were previously removed, don't let them back in? Or just let them be, the prompt doesn't specify preventing re-join of removed, but it makes sense to block them if is_removed is True.
                        if participant.is_removed:
                            messages.error(request, 'You have been removed from this session.')
                            return render(request, 'live_quiz/join_quiz.html', {'form': form})
                    else:
                        participant = Participant.objects.create(
                            session=session,
                            user=None,
                            display_name=display_name
                        )
                    
                    request.session['participant_id'] = participant.id
                    return redirect('live_quiz:participant_live', session_id=session.id)
            except QuizSession.DoesNotExist:
                messages.error(request, 'Invalid PIN.')
    else:
        form = JoinQuizForm()
        
    return render(request, 'live_quiz/join_quiz.html', {'form': form})

def participant_live(request, session_id):
    session = get_object_or_404(QuizSession, id=session_id)
    participant_id = request.session.get('participant_id')
    if not participant_id:
        return redirect('live_quiz:join_quiz')
        
    participant = get_object_or_404(Participant, id=participant_id, session=session)
    
    return render(request, 'live_quiz/participant_live.html', {
        'session': session,
        'participant': participant
    })
