from decimal import Decimal
from difflib import SequenceMatcher
from django.utils import timezone
from django.db.models import F
from .models import Program, ProgramParticipant, GradeRule, PointSchema, ContentRegistrationSetting

def calculate_program_results(program_id):
    """
    Executes the dynamic scoring, grading, and positioning pipeline for a given program.
    """
    try:
        program = Program.objects.get(id=program_id)
    except Program.DoesNotExist:
        return {"status": "error", "message": "Program not found."}

    fest = program.fest
    if not fest:
        return {"status": "error", "message": "Program is not linked to any Fest."}

    participants = list(ProgramParticipant.objects.filter(program=program))
    
    if not participants:
        return {"status": "success", "message": "No participants found."}
        
    # Pre-fetch GradeRules sorted by min_percentage descending
    grade_rules = list(GradeRule.objects.filter(fest=fest).order_by('-min_percentage'))
    
    # 1. Percentage & Grading
    eligible_participants = []
    
    for participant in participants:
        if participant.obtained_marks is None or participant.max_marks is None or participant.max_marks == 0:
            participant.percentage = None
            participant.grade = None
            participant.position = None
            participant.points_awarded = 0
            participant.save()
            continue
            
        percentage = (participant.obtained_marks / participant.max_marks) * Decimal('100.0')
        participant.percentage = round(percentage, 2)
        
        # Grading
        assigned_grade = None
        if participant.percentage >= Decimal('50.0'):
            for rule in grade_rules:
                if participant.percentage >= rule.min_percentage:
                    assigned_grade = rule.grade_name
                    break
        
        participant.grade = assigned_grade
        
        # Eligibility for Position (Crucial Rule: >= 50%)
        if participant.percentage >= Decimal('50.0'):
            eligible_participants.append(participant)
        else:
            participant.position = None
            participant.points_awarded = 0
            
        participant.save()

    # 2. Positioning
    # Sort eligible participants by obtained_marks descending
    eligible_participants.sort(key=lambda x: x.obtained_marks, reverse=True)
    
    current_position = 1
    current_place_count = 0
    last_marks = None
    
    for participant in eligible_participants:
        if last_marks is None:
            # First one
            assigned_position = current_position
            current_place_count = 1
        elif participant.obtained_marks == last_marks:
            # Tie, same position
            assigned_position = current_position
            current_place_count += 1
        else:
            # New marks
            current_position += current_place_count
            if current_position > 3:
                assigned_position = None
            else:
                assigned_position = current_position
            current_place_count = 1
            
        last_marks = participant.obtained_marks
        
        if assigned_position and assigned_position <= 3:
            participant.position = assigned_position
        else:
            participant.position = None

    # 3. Points Allocation
    program_type = program.type or ""
    is_starred = program.is_starred
    participant_count = len(participants)
    
    # Find matching PointSchema for the fest, type, level, and count
    point_schemas = PointSchema.objects.filter(
        fest=fest,
        program_type=program_type,
        is_starred_level=is_starred,
        participant_count_threshold__lte=participant_count
    ).order_by('-participant_count_threshold')
    
    matching_schema = point_schemas.first()
    
    for participant in eligible_participants:
        points = 0
        if matching_schema and participant.position:
            if participant.position == 1:
                points = matching_schema.first_place_points
            elif participant.position == 2:
                points = matching_schema.second_place_points
            elif participant.position == 3:
                points = matching_schema.third_place_points
                
        participant.points_awarded = points
        participant.save()

    return {"status": "success", "message": "Calculations completed."}


def calculate_and_save_points(result_instance):
    """
    Calculates and saves house_points and student_points for a Result instance
    based on PointSchema (position), GradeRule (grade), and Program.point_strategy.
    """
    program = result_instance.program
    fest = program.fest
    
    # 1. Base Position Points from PointSchema
    position_points = Decimal('0')
    if result_instance.position and result_instance.position in [1, 2, 3]:
        program_type = program.type or ""
        is_starred = bool(program.is_starred)
        participant_count = program.program_participants.count()

        schemas = PointSchema.objects.filter(
            fest=fest,
            program_type=program_type,
            is_starred_level=is_starred,
            participant_count_threshold__lte=participant_count
        ).order_by('-participant_count_threshold')

        matching_schema = schemas.first()
        if not matching_schema:
            # Fallback matching without participant threshold
            matching_schema = PointSchema.objects.filter(
                fest=fest,
                program_type=program_type,
                is_starred_level=is_starred
            ).first()

        if matching_schema:
            if result_instance.position == 1:
                position_points = Decimal(str(matching_schema.first_place_points))
            elif result_instance.position == 2:
                position_points = Decimal(str(matching_schema.second_place_points))
            elif result_instance.position == 3:
                position_points = Decimal(str(matching_schema.third_place_points))

    # 2. Base Grade Points from GradeRule
    grade_points = Decimal('0')
    if result_instance.grade:
        g_clean = result_instance.grade.strip().upper()
        # Default standard grade point scale: A=5, B=3, C=1
        grade_defaults = {'A': Decimal('5'), 'B': Decimal('3'), 'C': Decimal('1')}
        grade_rule = GradeRule.objects.filter(fest=fest, grade_name__iexact=g_clean).first() if fest else None
        
        if grade_rule and hasattr(grade_rule, 'points') and grade_rule.points > 0:
            grade_points = Decimal(str(grade_rule.points))
        else:
            grade_points = grade_defaults.get(g_clean, Decimal('0'))

    total_base_points = position_points + grade_points

    # 3. Apply Point Strategy (NORMAL, HOUSE_ONLY, SPLIT)
    strategy = (program.point_strategy or 'NORMAL').upper()

    if strategy == 'HOUSE_ONLY':
        house_points = total_base_points
        student_points = Decimal('0')
    elif strategy == 'SPLIT':
        # Count students in this registration or team group
        reg = result_instance.registration
        if reg and reg.group_index and reg.group_index > 0:
            student_count = ProgramParticipant.objects.filter(
                program=program,
                group_index=reg.group_index
            ).count()
        else:
            student_count = program.group_count or program.min_participants or 1

        student_count = max(1, student_count)
        house_points = total_base_points
        student_points = round(total_base_points / Decimal(str(student_count)), 2)
    else:  # NORMAL
        house_points = total_base_points
        student_points = total_base_points

    result_instance.house_points = house_points
    result_instance.student_points = student_points
    result_instance.save()

    return {
        "position_points": position_points,
        "grade_points": grade_points,
        "total_base_points": total_base_points,
        "house_points": house_points,
        "student_points": student_points,
    }


def auto_generate_pending_results_for_fest(fest=None):
    """
    Finds all Programs in the given fest that have judge scores but no published results,
    calculates total_judge_score for each registration, sorts descending,
    and creates Draft Result records (is_published=False) with assigned positions (1, 2, 3) and grades.
    """
    from .models import Program, ProgramParticipant, Result, GradeRule

    programs_qs = Program.objects.filter(fest=fest) if fest else Program.objects.all()
    programs = list(programs_qs.prefetch_related('program_participants__scores', 'results'))
    grade_rules = list(GradeRule.objects.filter(fest=fest).order_by('-min_percentage')) if fest else []

    programs_drafted = 0
    results_created = 0

    for program in programs:
        # Skip if already has published results
        has_published = any(r.is_published for r in program.results.all())
        if has_published:
            continue

        # Check if program has judge scores
        participants = list(program.program_participants.all())
        has_any_score = any(p.scores.exists() for p in participants)
        if not has_any_score:
            continue

        # Calculate scores for participants
        scored_participants = []
        max_marks = Decimal(str(program.max_marks or 100))

        for p in participants:
            p_scores = list(p.scores.all())
            if p_scores:
                total_score = sum(s.marks for s in p_scores)
                scored_participants.append((p, total_score))

        if not scored_participants:
            continue

        # Sort descending by total score
        scored_participants.sort(key=lambda x: x[1], reverse=True)

        current_rank = 1
        last_score = None
        same_score_count = 0

        for p, total_score in scored_participants:
            # Rank assignment with tie handling
            if last_score is None:
                assigned_rank = 1
                same_score_count = 1
            elif total_score == last_score:
                assigned_rank = current_rank
                same_score_count += 1
            else:
                current_rank += same_score_count
                assigned_rank = current_rank
                same_score_count = 1
            last_score = total_score

            pos = assigned_rank if assigned_rank <= 3 else None

            # Grade assignment based on percentage
            grade = None
            if max_marks > 0:
                pct = (total_score / max_marks) * Decimal('100.0')
                if grade_rules:
                    for gr in grade_rules:
                        if pct >= gr.min_percentage:
                            grade = gr.grade_name
                            break
                else:
                    if pct >= Decimal('80.0'): grade = 'A'
                    elif pct >= Decimal('60.0'): grade = 'B'
                    elif pct >= Decimal('40.0'): grade = 'C'

            # Create or update Draft Result
            result_obj, created = Result.objects.update_or_create(
                program=program,
                registration=p,
                defaults={
                    'position': pos,
                    'grade': grade,
                    'is_published': False
                }
            )
            calculate_and_save_points(result_obj)
            results_created += 1

        programs_drafted += 1

    return {
        'status': 'success',
        'programs_drafted': programs_drafted,
        'results_created': results_created,
        'message': f'Auto-drafted results for {programs_drafted} program(s) ({results_created} participant results).'
    }


from django.core.exceptions import ValidationError

def validate_assignment(student, program, house=None):
    """
    Validates ParticipationRule bounds (specifically max_allowed) for both
    Student-scope and House-scope rules before creating or saving a registration.
    """
    if not student or not program:
        return

    fest = getattr(program, 'fest', None) or getattr(student, 'fest', None)

    # 1. Fetch Applicable Rules
    rules = program.applied_rules.all()
    if fest:
        rules = rules.filter(fest=fest)

    # Resolve house name
    if not house:
        house = getattr(student, 'house', None) or getattr(student, 'display_house_name', None)

    for rule in rules:
        bucket_programs = rule.programs.all()

        # 2. Check Student Rules
        if rule.scope == 'Student':
            count = ProgramParticipant.objects.filter(
                participant=student,
                program__in=bucket_programs
            ).exclude(program=program).count()

            if count >= rule.max_allowed:
                raise ValidationError(f"{student.name} violates rule: {rule.name}")

        # 3. Check House Rules
        elif rule.scope == 'House':
            if house:
                count = ProgramParticipant.objects.filter(
                    participant__house__iexact=house,
                    program__in=bucket_programs
                ).exclude(program=program, participant=student).count()

                if count >= rule.max_allowed:
                    raise ValidationError(f"Your House violates rule: {rule.name}")


from collections import defaultdict
from django.contrib.auth.models import User
from .models import ProgramJudge, JudgeProfile, PriorityOption, JudgePriority, Fest

def is_time_overlapping(p1, p2):
    """
    Returns True if p1 and p2 have the same date and overlapping start/end times.
    """
    if not p1.date or not p2.date or p1.date != p2.date:
        return False
    if not p1.start_time or not p1.end_time or not p2.start_time or not p2.end_time:
        return False
    return p1.start_time < p2.end_time and p2.start_time < p1.end_time


def run_auto_assigner(fest=None, target_judges=3):
    """
    Intelligently assigns Judges to Programs based on:
    1. Target judges per program (1, 2, or 3)
    2. Judge capacity limit (JudgeProfile.max_programs)
    3. Time conflict avoidance (date, start_time, end_time overlap)
    4. Language & Genre Priority matching (lower priority score is preferred)
    5. Workload balancing (judges with fewer assignments are chosen on tie)
    """
    try:
        target_judges = max(1, int(target_judges))
    except (ValueError, TypeError):
        target_judges = 3

    # 1. Fetch all programs
    programs_qs = Program.objects.all().select_related('category', 'fest')
    if fest:
        programs_qs = programs_qs.filter(fest=fest)
    programs = list(programs_qs.order_by('date', 'start_time', 'code', 'id'))

    if not programs:
        return {
            "status": "success",
            "programs_assigned": 0,
            "total_assignments_made": 0,
            "target_judges": target_judges,
            "message": "No programs found to assign."
        }

    # 2. Fetch all judges (Teachers)
    judges = list(User.objects.filter(groups__name='Teacher').select_related('judge_profile').prefetch_related('priorities__option'))
    if not judges:
        return {
            "status": "error",
            "programs_assigned": 0,
            "total_assignments_made": 0,
            "target_judges": target_judges,
            "message": "No teacher/judge accounts found in the system."
        }

    # Ensure all judges have JudgeProfile
    max_programs_map = {}
    for j in judges:
        if not hasattr(j, 'judge_profile') or j.judge_profile is None:
            profile, _ = JudgeProfile.objects.get_or_create(user=j, defaults={'max_programs': 5})
            j.judge_profile = profile
        max_programs_map[j.id] = j.judge_profile.max_programs or 5

    # 3. Build priority map for each judge: judge_id -> {option_name_lower: priority_score}
    judge_priority_map = defaultdict(dict)
    for j in judges:
        for jp in j.priorities.all():
            if jp.option and jp.option.name and jp.priority > 0:
                judge_priority_map[j.id][jp.option.name.strip().lower()] = jp.priority

    # 4. Fetch current assignments
    pjs_qs = ProgramJudge.objects.filter(program__isnull=False).select_related('program', 'judge')
    if fest:
        pjs_qs = pjs_qs.filter(fest=fest)
    
    program_judges_map = defaultdict(set)
    judge_assigned_programs = defaultdict(list)
    for pj in pjs_qs:
        program_judges_map[pj.program_id].add(pj.judge_id)
        judge_assigned_programs[pj.judge_id].append(pj.program)

    programs_assigned_count = 0
    total_assignments_made = 0

    # 5. Loop through each program
    for program in programs:
        current_assigned = program_judges_map[program.id]
        needed = target_judges - len(current_assigned)
        if needed <= 0:
            continue

        prog_lang = (program.language or '').strip().lower()
        prog_genre = (program.genre or '').strip().lower()

        eligible_judges = []

        for judge in judges:
            # Check if judge is already assigned to this program
            if judge.id in current_assigned:
                continue

            current_workload = len(judge_assigned_programs[judge.id])
            max_capacity = max_programs_map[judge.id]

            # Check capacity limit
            if current_workload >= max_capacity:
                continue

            # Check time conflicts with already assigned programs
            has_conflict = False
            for assigned_p in judge_assigned_programs[judge.id]:
                if is_time_overlapping(program, assigned_p):
                    has_conflict = True
                    break
            if has_conflict:
                continue

            # Calculate Priority Score (lower is better, 99 for unranked/missing)
            lang_score = judge_priority_map[judge.id].get(prog_lang, 99) if prog_lang else 0
            genre_score = judge_priority_map[judge.id].get(prog_genre, 99) if prog_genre else 0
            total_score = lang_score + genre_score

            eligible_judges.append((total_score, current_workload, judge))

        if not eligible_judges:
            continue

        # Sort: first by score ascending, then by workload ascending, then by judge ID
        eligible_judges.sort(key=lambda x: (x[0], x[1], x[2].id))
        selected = eligible_judges[:needed]

        for score, workload, judge in selected:
            ProgramJudge.objects.get_or_create(
                program=program,
                judge=judge,
                fest=fest
            )
            program_judges_map[program.id].add(judge.id)
            judge_assigned_programs[judge.id].append(program)
            total_assignments_made += 1

        if selected:
            programs_assigned_count += 1

    return {
        "status": "success",
        "programs_assigned": programs_assigned_count,
        "total_assignments_made": total_assignments_made,
        "target_judges": target_judges,
    }


def auto_schedule_programs(fest, allowed_venue_ids=None, allowed_dates=None, mode=None):
    """
    Auto-schedules unscheduled ProgramSchedule instances for a given fest,
    strictly restricted to allowed_venue_ids and allowed_dates.
    """
    from .models import Program, ProgramSchedule, Venue, FestTimeline
    from django.db import models
    from datetime import time

    if not fest:
        return {'status': 'error', 'message': 'No active fest provided.'}

    # Fetch programs in fest
    programs_qs = Program.objects.filter(fest=fest)
    if mode:
        programs_qs = programs_qs.filter(mode__iexact=mode)

    # Ensure all rounds have ProgramSchedule records
    for p in programs_qs:
        existing_rounds = set(ProgramSchedule.objects.filter(program=p).values_list('round', flat=True))
        rounds_needed = p.total_rounds if p.total_rounds else 1
        for r in range(1, rounds_needed + 1):
            if r not in existing_rounds:
                ProgramSchedule.objects.create(program=p, round=r)

    # Fetch unscheduled ProgramSchedules
    unscheduled_base = list(ProgramSchedule.objects.filter(
        program__in=programs_qs,
        is_hidden=False
    ).filter(
        models.Q(venue__isnull=True) | models.Q(date__isnull=True) | models.Q(start_time__isnull=True)
    ).select_related('program__category'))

    unscheduled = list({s.id: s for s in unscheduled_base}.values())

    if not unscheduled:
        return {'status': 'success', 'scheduled_count': 0, 'message': 'No unscheduled programs to place.'}

    # Filter venues
    venues_qs = Venue.objects.filter(fest=fest)
    if allowed_venue_ids:
        venues_qs = venues_qs.filter(id__in=allowed_venue_ids)
    venues = list(venues_qs)

    if not venues:
        return {'status': 'error', 'message': 'No matching venues available for scheduling.'}

    # Filter timelines
    timelines_qs = FestTimeline.objects.filter(fest=fest).prefetch_related('breaks').order_by('date')
    if allowed_dates:
        # Support either string dates or date objects
        timelines_qs = [tl for tl in timelines_qs if str(tl.date) in [str(d) for d in allowed_dates]]
    else:
        timelines_qs = list(timelines_qs)

    if not timelines_qs:
        return {'status': 'error', 'message': 'No matching timelines/dates configured.'}

    # Existing scheduled programs in fest
    existing_schedules = list(ProgramSchedule.objects.filter(
        program__fest=fest,
        is_hidden=False,
        venue__isnull=False,
        date__isnull=False,
        start_time__isnull=False,
        end_time__isnull=False
    ).exclude(id__in=[s.id for s in unscheduled]).select_related('program__category'))

    # Sort unscheduled descending by event duration (greedy heuristic)
    unscheduled.sort(key=lambda s: int(s.program.event_duration or 60), reverse=True)

    scheduled_count = 0

    for prog_sched in unscheduled:
        try:
            duration = int(prog_sched.program.event_duration or 60)
        except (ValueError, TypeError):
            duration = 60
        cat_id = prog_sched.program.category_id
        best_slot = None

        # Search across allowed timelines
        for tl in timelines_qs:
            d_date = tl.date
            t_start_mins = tl.start_time.hour * 60 + tl.start_time.minute
            t_end_mins = tl.end_time.hour * 60 + tl.end_time.minute

            # Build occupied intervals for this date
            occupied = []
            # Breaks block all venues
            for brk in tl.breaks.all():
                b_start = brk.start_time.hour * 60 + brk.start_time.minute
                b_end = brk.end_time.hour * 60 + brk.end_time.minute
                occupied.append({
                    'start': b_start,
                    'end': b_end,
                    'venue_id': None,
                    'category_id': None
                })

            # Existing schedules on this date
            for es in existing_schedules:
                if str(es.date) == str(d_date) and es.venue_id and es.start_time and es.end_time:
                    s_mins = es.start_time.hour * 60 + es.start_time.minute
                    e_mins = es.end_time.hour * 60 + es.end_time.minute
                    occupied.append({
                        'start': s_mins,
                        'end': e_mins,
                        'venue_id': es.venue_id,
                        'category_id': es.program.category_id if es.program else None
                    })

            def is_valid_slot(test_start, test_end, v_id, c_id):
                if test_start < t_start_mins or test_end > t_end_mins:
                    return False
                for occ in occupied:
                    if test_start < occ['end'] and test_end > occ['start']:
                        if occ['venue_id'] is None:  # break blocks all
                            return False
                        if occ['venue_id'] == v_id:  # venue overlap
                            return False
                        if c_id and occ['category_id'] == c_id:  # category clash
                            return False
                return True

            # Sweep in 5 min increments
            for curr_time in range(t_start_mins, t_end_mins - duration + 1, 5):
                for v in venues:
                    if is_valid_slot(curr_time, curr_time + duration, v.id, cat_id):
                        best_slot = {
                            'date': d_date,
                            'venue': v,
                            'start_mins': curr_time,
                            'end_mins': curr_time + duration
                        }
                        break
                if best_slot:
                    break
            if best_slot:
                break

        if best_slot:
            start_h = best_slot['start_mins'] // 60
            start_m = best_slot['start_mins'] % 60
            end_h = best_slot['end_mins'] // 60
            end_m = best_slot['end_mins'] % 60

            prog_sched.date = best_slot['date']
            prog_sched.venue = best_slot['venue']
            prog_sched.start_time = time(start_h, start_m)
            prog_sched.end_time = time(end_h, end_m)
            prog_sched.save()

            existing_schedules.append(prog_sched)
            scheduled_count += 1

    return {
        'status': 'success',
        'scheduled_count': scheduled_count,
        'message': f'Successfully auto-scheduled {scheduled_count} program(s).'
    }


def check_content_similarity(registration_instance, text, settings=None):
    """
    Compares the given text against topic_description / content_text of all other
    ProgramParticipant records within the configured similarity scope (same program, category, or section).
    Returns a dict with duplication status, match percentage, and conflicting title if any.
    """
    if settings is None:
        settings, _ = ContentRegistrationSetting.objects.get_or_create(pk=1)

    program = registration_instance.program
    if not program:
        return {"is_duplicate": False, "ratio": 0.0, "message": "No linked program."}

    from django.db.models import Q
    qs = ProgramParticipant.objects.exclude(id=registration_instance.id).filter(
        Q(topic_description__isnull=False, topic_description__gt="") |
        Q(content_text__isnull=False, content_text__gt="")
    )

    if settings.similarity_scope == 'PROGRAM':
        qs = qs.filter(program=program)
    elif settings.similarity_scope == 'CATEGORY':
        if program.category:
            qs = qs.filter(program__category=program.category)
        else:
            qs = qs.filter(program=program)
    elif settings.similarity_scope == 'SECTION':
        if program.section:
            qs = qs.filter(program__section=program.section)
        else:
            qs = qs.filter(program=program)

    normalized_input = (text or '').lower().strip()
    threshold_ratio = settings.similarity_threshold / 100.0

    for existing in qs.select_related('program', 'participant'):
        existing_text = (existing.topic_description or existing.content_text or '').lower().strip()
        if not existing_text:
            continue

        ratio = SequenceMatcher(None, normalized_input, existing_text).ratio()
        if ratio >= threshold_ratio:
            matched_title = existing.topic_title or existing.content_title or "Untitled Piece"
            similarity_pct = int(round(ratio * 100))
            return {
                "is_duplicate": True,
                "ratio": ratio,
                "similarity_pct": similarity_pct,
                "matched_title": matched_title,
                "message": f"Rejected: Too similar ({similarity_pct}%) to an existing piece: '{matched_title}'."
            }

    return {"is_duplicate": False, "ratio": 0.0, "similarity_pct": 0, "message": "Content is unique."}


def validate_and_save_content(registration_instance, title, text):
    """
    Validates submitted content against ContentRegistrationSetting rules:
    1. Checks if registration is open and deadline has not passed.
    2. Validates word count within min_words and max_words.
    3. Runs SequenceMatcher anti-duplication check against existing submissions
       within the configured scope (PROGRAM, CATEGORY, or SECTION).
    4. If valid, updates and saves topic_title, topic_description, content_title, content_text,
       and content_submitted_at on registration_instance.
    """
    settings, _ = ContentRegistrationSetting.objects.get_or_create(pk=1)

    # 1. Check Status & Deadline
    if not settings.is_registration_open:
        return {"status": "error", "message": "Content registration is closed."}

    if settings.registration_deadline and timezone.now() > settings.registration_deadline:
        return {"status": "error", "message": "Content registration deadline has passed."}

    if not title or not title.strip():
        return {"status": "error", "message": "Content title is required."}

    if not text or not text.strip():
        return {"status": "error", "message": "Content body is required."}

    clean_title = title.strip()
    clean_text = text.strip()

    # 2. Check Word Limits
    word_count = len(clean_text.split())
    if word_count < settings.min_words or word_count > settings.max_words:
        return {
            "status": "error",
            "message": f"Word count ({word_count}) is out of allowed range ({settings.min_words} - {settings.max_words} words)."
        }

    # 3. Check Similarity Scope via check_content_similarity
    similarity_result = check_content_similarity(registration_instance, clean_text, settings=settings)
    if similarity_result.get("is_duplicate"):
        return {
            "status": "error",
            "message": similarity_result["message"]
        }

    # 4. All checks passed -> Save
    now = timezone.now()
    registration_instance.topic_title = clean_title
    registration_instance.topic_description = clean_text
    registration_instance.content_title = clean_title
    registration_instance.content_text = clean_text
    registration_instance.content_submitted_at = now
    registration_instance.save(update_fields=[
        'topic_title', 'topic_description', 'content_title', 'content_text', 'content_submitted_at'
    ])

    return {
        "status": "success",
        "message": "Content registered and saved successfully."
    }

