from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.models import User
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.models import Group
from django.contrib.auth import authenticate,login as lgin,logout as lgout
from controller.models import *
from django.template.loader import render_to_string
from django.http import JsonResponse, HttpResponse
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync

def trigger_auction_update():
    channel_layer = get_channel_layer()
    if channel_layer:
        async_to_sync(channel_layer.group_send)(
            "auction_room",
            {"type": "auction_update"}
        )
from django.views.decorators.csrf import csrf_exempt
from import_export.formats.base_formats import XLSX
from django.contrib.auth import update_session_auth_hash
from django.contrib import messages
from .forms import AssignStudentForm, ProgramForm, StudentForm, GradeRuleForm, PointSchemaForm, UserCreationForm, UserEditForm
from django.db.models import Count, Q, Prefetch
from openpyxl import Workbook
from .resources import UserResource, StudentResource, ProgramResource
from django.urls import reverse
from tablib import Dataset
import tablib
import json
import csv
import io
from datetime import datetime
from django.utils import timezone


def is_student(user):
    return user.groups.filter(name='Student').exists() 

def is_teacher(user):
    return user.groups.filter(name='Teacher').exists()

def is_admin(user):
    return user.groups.filter(name__in=['Admin', 'Manager']).exists() or user.is_superuser

def is_controller(user):
    return user.groups.filter(name='Controller').exists()

def is_admin_or_controller(user):
    return is_admin(user) or is_controller(user)

def is_leader(user):
    return user.groups.filter(name='Leader').exists()

def get_active_fest_for_user(request):
    if hasattr(request, 'user') and request.user.is_authenticated:
        is_admin_user = request.user.is_superuser or request.user.groups.filter(name='Admin').exists()
        selected_fest_id = request.session.get('selected_fest_id')
        
        if is_admin_user:
            if selected_fest_id:
                try:
                    return Fest.objects.get(id=selected_fest_id)
                except Fest.DoesNotExist:
                    pass
            return Fest.objects.first()
        else:
            # 1. Manager
            if request.user.groups.filter(name='Manager').exists():
                if selected_fest_id:
                    try:
                        return request.user.managed_fests.get(id=selected_fest_id)
                    except Fest.DoesNotExist:
                        pass
                return request.user.managed_fests.first()
            # 2. Controller and Teacher
            if request.user.groups.filter(name__in=['Controller', 'Teacher']).exists():
                if selected_fest_id:
                    profile = request.user.controller_profiles.filter(fest_id=selected_fest_id).first()
                    if profile and profile.fest:
                        return profile.fest
                active_profile = request.user.controller_profiles.first()
                if active_profile and active_profile.fest:
                    return active_profile.fest
            # 3. Leader
            if request.user.groups.filter(name='Leader').exists():
                if selected_fest_id:
                    profile = request.user.leader_profiles.filter(fest_id=selected_fest_id).first()
                    if profile and profile.fest:
                        return profile.fest
                active_profile = request.user.leader_profiles.first()
                if active_profile and active_profile.fest:
                    return active_profile.fest
            # 4. Student (Participant)
            if hasattr(request.user, 'student_profile') and request.user.student_profile.fest:
                return request.user.student_profile.fest
                
    return Fest.objects.filter(is_active_fest=True).first()

def get_fest_filter(request, setting):
    if not setting:
        return Q()
    return Q(fest=setting)

def get_role_access_filter(user, active_fest, prefix=""):
    if not hasattr(user, 'is_authenticated') or not user.is_authenticated:
        return Q()
    if user.is_superuser or user.groups.filter(name__in=['Admin', 'Manager']).exists():
        return Q()

    filter_q = Q()
    
    if user.groups.filter(name='Controller').exists():
        profile = None
        if active_fest:
            profile = user.controller_profiles.filter(fest=active_fest).first()
        else:
            profile = user.controller_profiles.filter(fest__is_active_fest=True).first() or user.controller_profiles.first()
        
        if profile:
            sections = [s.strip() for s in profile.section.split(',') if s.strip()] if profile.section else []
            
            if sections:
                field_name = f"{prefix}__in" if prefix else "section__in"
                return Q(**{field_name: sections})
            else:
                return Q(pk__in=[]) 
        return Q(pk__in=[])

    elif user.groups.filter(name='Leader').exists():
        profile = None
        if active_fest:
            profile = user.leader_profiles.filter(fest=active_fest).first()
        else:
            profile = user.leader_profiles.filter(fest__is_active_fest=True).first() or user.leader_profiles.first()
        
        if profile:
            sections = [s.strip() for s in profile.section.split(',') if s.strip()] if profile.section else []
            
            if sections:
                field_name = f"{prefix}__in" if prefix else "section__in"
                return Q(**{field_name: sections})
            else:
                return Q(pk__in=[])
        else:
            return Q(pk__in=[])

    return filter_q

def get_ordered_leaders(setting):
    leaders = list(User.objects.filter(groups__name='Leader', leader_profiles__fest=setting).distinct())
    order_list = [int(x) for x in setting.leader_order.split(',')] if getattr(setting, 'leader_order', None) else []
    if order_list:
        leader_map = {l.id: l for l in leaders}
        ordered = []
        for lid in order_list:
            if lid in leader_map:
                ordered.append(leader_map[lid])
        # Add remaining leaders (failsafe)
        for l in leaders:
            if l not in ordered:
                ordered.append(l)
        return ordered
    return sorted(leaders, key=lambda l: l.id)


#user setups.
def login(request):
    error_message =None
    if request.POST:
        username = request.POST.get('username')
        password = request.POST.get('password')
        user= authenticate(username=username,password=password)
        if user is not None:
            lgin(request,user)
            return redirect('app_launcher')
        else:
            error_message = 'invalid credentials'
    return render(request,'login.html',{'error_message':error_message})


def fest_settings_redirect(request):
    """
    Backward-compatibility router that redirects ?tab=... to the dedicated settings routes.
    """
    tab = request.GET.get('tab', 'admin')
    if tab == 'master':
        return redirect('settings_master')
    elif tab == 'auction':
        return redirect('settings_auction')
    elif tab == 'registration':
        return redirect('settings_registration')
    elif tab == 'rules':
        return redirect('settings_rules')
    return redirect('settings_admin')


def fest_settings(request):
    """Alias for backward compatibility"""
    return fest_settings_redirect(request)


def settings_admin(request):
    groups = request.user.groups.values_list('name', flat=True)
    setting = get_active_fest_for_user(request)
    
    # Handle Fest-related POST requests
    if request.method == 'POST':
        if request.POST.get('create_fest') == '1':
            name = request.POST.get('name')
            manager_id = request.POST.get('manager_id')
            if name:
                is_first = not Fest.objects.exists()
                new_fest = Fest.objects.create(
                    name=name,
                    is_active_fest=is_first
                )
                if manager_id:
                    try:
                        manager = User.objects.get(id=manager_id, groups__name='Manager')
                        new_fest.managers.add(manager)
                    except User.DoesNotExist:
                        pass
                messages.success(request, f"Fest '{name}' created successfully.")
            else:
                messages.error(request, "Name is required.")
            return redirect('settings_admin')

        if request.POST.get('view_fest') == '1':
            fest_id = request.POST.get('fest_id')
            if fest_id:
                try:
                    fest = Fest.objects.get(id=fest_id)
                    request.session['selected_fest_id'] = fest.id
                    messages.success(request, f"Viewing fest '{fest.name}'.")
                except Fest.DoesNotExist:
                    messages.error(request, "Fest not found.")
            return redirect('settings_admin')

        if request.POST.get('make_active_fest') == '1':
            fest_id = request.POST.get('fest_id')
            if fest_id:
                try:
                    Fest.objects.update(is_active_fest=False)
                    fest = Fest.objects.get(id=fest_id)
                    fest.is_active_fest = True
                    fest.save()
                    messages.success(request, f"Default public fest set to '{fest.name}'.")
                except Fest.DoesNotExist:
                    messages.error(request, "Fest not found.")
            return redirect('settings_admin')

        if request.POST.get('assign_manager') == '1':
            fest_id = request.POST.get('fest_id')
            manager_id = request.POST.get('manager_id')
            if fest_id and manager_id:
                try:
                    fest = Fest.objects.get(id=fest_id)
                    manager = User.objects.get(id=manager_id, groups__name='Manager')
                    fest.managers.add(manager)
                    messages.success(request, f"Assigned {manager.username} as manager for {fest.name}.")
                except (Fest.DoesNotExist, User.DoesNotExist):
                    messages.error(request, "Fest or Manager not found.")
            else:
                messages.error(request, "Select a fest and a manager.")
            return redirect('settings_admin')

        if request.POST.get('unassign_manager') == '1':
            fest_id = request.POST.get('fest_id')
            manager_id = request.POST.get('manager_id')
            if fest_id and manager_id:
                try:
                    fest = Fest.objects.get(id=fest_id)
                    manager = User.objects.get(id=manager_id)
                    fest.managers.remove(manager)
                    messages.success(request, f"Unassigned {manager.username} from {fest.name}.")
                except (Fest.DoesNotExist, User.DoesNotExist):
                    messages.error(request, "Fest or Manager not found.")
            return redirect('settings_admin')

        if request.POST.get('update_timeline') == '1':
            if setting:
                setting.end_date = request.POST.get('end_date') or None
                setting.daily_start_time = request.POST.get('daily_start_time') or None
                setting.daily_end_time = request.POST.get('daily_end_time') or None
                setting.save()
                messages.success(request, "Fest timeline updated successfully.")
            return redirect('settings_admin')

        if request.POST.get('add_venue') == '1':
            if setting:
                name = request.POST.get('venue_name')
                if name:
                    Venue.objects.create(name=name, fest=setting)
                    messages.success(request, f"Venue '{name}' added.")
            return redirect('settings_admin')

        if request.POST.get('delete_venue') == '1':
            venue_id = request.POST.get('venue_id')
            if venue_id:
                Venue.objects.filter(id=venue_id).delete()
                messages.success(request, "Venue deleted.")
            return redirect('settings_admin')

    fests = Fest.objects.all()
    managers_list = User.objects.filter(groups__name='Manager')
    venues = Venue.objects.filter(fest=setting) if setting else []
    from .models import FestTimeline
    timelines = FestTimeline.objects.filter(fest=setting).prefetch_related('breaks').order_by('date') if setting else []

    context = {
        'active_settings_tab': 'admin',
        'groups': groups,
        'fests': fests,
        'total_fests_count': fests.count(),
        'managers_list': managers_list,
        'viewing_fest_id': setting.id if setting else None,
        'venues': venues,
        'fest_setting': setting,
        'timelines': timelines,
    }
    return render(request, 'settings_templates/admin.html', context)


def settings_master(request):
    groups = request.user.groups.values_list('name', flat=True)
    setting = get_active_fest_for_user(request)
    
    if setting:
        fest_filter = get_fest_filter(request, setting)
        setting_qs = SystemSetting.objects.filter(fest_filter)
        settings_sections = setting_qs.filter(setting_type='OTHER', key='section').order_by('id')
        categories = Category.objects.filter(fest=setting).order_by('id')
        settings_types = setting_qs.filter(setting_type='TYPE').order_by('id')
        settings_skills = setting_qs.filter(setting_type='SKILL').order_by('id')
        settings_keys = setting_qs.filter(setting_type='OTHER').exclude(key='section').order_by('id')
        settings_houses = setting_qs.filter(setting_type='HOUSE').order_by('id')
        settings_modes = setting_qs.filter(setting_type='MODE').order_by('id')
    else:
        settings_sections = []
        categories = []
        settings_types = []
        settings_skills = []
        settings_keys = []
        settings_houses = []
        settings_modes = []

    context = {
        'active_settings_tab': 'master',
        'groups': groups,
        'fest_setting': setting,
        'settings_sections': settings_sections,
        'categories': categories,
        'settings_types': settings_types,
        'settings_skills': settings_skills,
        'settings_keys': settings_keys,
        'settings_houses': settings_houses,
        'settings_modes': settings_modes,
    }
    return render(request, 'settings_templates/master_lists.html', context)


def settings_auction(request):
    groups = request.user.groups.values_list('name', flat=True)
    setting = get_active_fest_for_user(request)

    if setting:
        fest_filter = get_fest_filter(request, setting)
        student_qs = Student.objects.filter(fest_filter)
        available_grades = student_qs.values_list('grade', flat=True).distinct()

        if request.method == 'POST':
            if request.POST.get('toggle_bidding') == '1':
                mode = request.POST.get('bidding_mode')
                if mode == 'on':
                    setting.bidding_mode = True
                elif mode == 'off':
                    setting.bidding_mode = False
                setting.save()
                trigger_auction_update()
                return redirect('settings_auction')

            if request.POST.get('toggle_auction') == '1':
                mode = request.POST.get('auction_active')
                if mode == 'on':
                    setting.auction_active = True
                elif mode == 'off':
                    setting.auction_active = False
                setting.save()
                trigger_auction_update()
                return redirect('settings_auction')
                
            if request.POST.get('toggle_round_mode') == '1':
                mode = request.POST.get('selection_round_active')
                if mode == 'on':
                    setting.selection_round_active = True
                elif mode == 'off':
                    setting.selection_round_active = False
                setting.save()
                trigger_auction_update()
                return redirect('settings_auction')

            if request.POST.get('manage_rounds') == '1':
                action = request.POST.get('action')
                if action == 'reset':
                    setting.current_round = 1
                    setting.current_turn_step = 0
                    setting.save()
                elif action == 'advance':
                    leaders = get_ordered_leaders(setting)
                    if leaders:
                        N = len(leaders)
                        setting.current_turn_step += 1
                        if setting.current_turn_step >= N:
                            setting.current_turn_step = 0
                            setting.current_round += 1
                        setting.save()
                trigger_auction_update()
                return redirect('settings_auction')

            if request.POST.get('set_leader_order') == '1':
                leader_positions = []
                for key, val in request.POST.items():
                    if key.startswith('leader_pos_'):
                        try:
                            leader_id = int(key.replace('leader_pos_', ''))
                            pos = int(val)
                            leader_positions.append((leader_id, pos))
                        except ValueError:
                            pass
                leader_positions.sort(key=lambda x: x[1])
                setting.leader_order = ",".join(str(x[0]) for x in leader_positions)
                setting.save()
                trigger_auction_update()
                return redirect('settings_auction')
                
            if request.POST.get('update_bidding_config') == '1':
                try:
                    min_bid = int(request.POST.get('min_bid', 1000))
                    setting.min_bid_amount = min_bid
                    
                    bid_confirmation_duration = int(request.POST.get('bid_confirmation_duration', 10))
                    setting.bid_confirmation_duration = bid_confirmation_duration

                    avg_biddable_count = int(request.POST.get('avg_biddable_count', 3))
                    setting.avg_biddable_count = avg_biddable_count
                    
                    setting.save()
                except ValueError:
                    pass
                trigger_auction_update()
                return redirect('settings_auction')

            grade = request.POST.get('grade')
            if grade:
                setting.selected_grade = grade
                setting.save()
                trigger_auction_update()
            return redirect('settings_auction')

        current_turn_leader_name = "None"
        if setting.selection_round_active:
            leaders = get_ordered_leaders(setting)
            if leaders:
                N = len(leaders)
                leader_idx = ((setting.current_round - 1) + setting.current_turn_step) % N
                current_leader = leaders[leader_idx]
                current_turn_leader_name = current_leader.first_name if current_leader.first_name else current_leader.username
                leader_profile = LeaderProfile.objects.filter(user=current_leader, fest=setting).first() if setting else LeaderProfile.objects.filter(user=current_leader).first()
                if leader_profile and leader_profile.house:
                    current_turn_leader_name = leader_profile.house

        order_list = [int(x) for x in setting.leader_order.split(',')] if setting.leader_order else []
        leaders_list = []
        active_leader_profiles = LeaderProfile.objects.filter(fest=setting).select_related('user')
        
        for profile in active_leader_profiles:
            leader = profile.user
            try:
                pos = order_list.index(leader.id) + 1
            except ValueError:
                pos = len(order_list) + 1
                
            leaders_list.append({
                'id': leader.id,
                'username': leader.username,
                'first_name': leader.first_name,
                'student': profile,
                'pos': pos
            })
            
        leaders_list.sort(key=lambda x: x['pos'])

    else:
        available_grades = []
        current_turn_leader_name = "None"
        leaders_list = []

    context = {
        'active_settings_tab': 'auction',
        'groups': groups,
        'fest_setting': setting,
        'available_grades': available_grades,
        'selected_grade': setting.selected_grade if setting else None,
        'bidding_mode': setting.bidding_mode if setting else False,
        'auction_active': setting.auction_active if setting else False,
        'min_bid_amount': setting.min_bid_amount if setting else 1000,
        'bid_confirmation_duration': setting.bid_confirmation_duration if setting else 10,
        'avg_biddable_count': setting.avg_biddable_count if setting else 3,
        'selection_round_active': setting.selection_round_active if setting else False,
        'current_round': setting.current_round if setting else 1,
        'current_turn_leader_name': current_turn_leader_name,
        'leaders_list': leaders_list,
    }
    return render(request, 'settings_templates/auction_control.html', context)


def settings_registration(request):
    groups = request.user.groups.values_list('name', flat=True)
    setting = get_active_fest_for_user(request)

    if setting and request.method == 'POST':
        if request.POST.get('toggle_candidate_registration') == '1':
            mode = request.POST.get('candidate_registration_active')
            if mode == 'on':
                setting.candidate_registration_active = True
            elif mode == 'off':
                setting.candidate_registration_active = False
            setting.save()
            trigger_auction_update()
            return redirect('settings_registration')

    context = {
        'active_settings_tab': 'registration',
        'groups': groups,
        'fest_setting': setting,
        'candidate_registration_active': setting.candidate_registration_active if setting else False,
    }
    return render(request, 'settings_templates/candidate_registration.html', context)


def settings_rules(request):
    groups = request.user.groups.values_list('name', flat=True)
    setting = get_active_fest_for_user(request)

    if setting:
        fest_filter = get_fest_filter(request, setting)
        rules = ParticipationRule.objects.filter(fest_filter).prefetch_related('programs').order_by('-id')
        all_programs = Program.objects.filter(fest_filter).select_related('category').prefetch_related('section_counts').order_by('code', 'name')
    else:
        rules = []
        all_programs = []

    context = {
        'active_settings_tab': 'rules',
        'groups': groups,
        'fest_setting': setting,
        'rules': rules,
        'all_programs': all_programs,
    }
    return render(request, 'settings_templates/participation_rules.html', context)


@login_required
def content_settings_view(request):
    is_manager = request.user.groups.filter(name='Manager').exists() and not request.user.is_superuser
    is_controller = request.user.groups.filter(name='Controller').exists() and not request.user.is_superuser
    is_admin_user = request.user.is_superuser or request.user.is_staff or is_manager or is_controller

    if not is_admin_user:
        messages.error(request, "Access denied.")
        return redirect("dashboard")

    setting, _ = ContentRegistrationSetting.objects.get_or_create(pk=1)
    fest_setting = get_active_fest_for_user(request)
    fest_filter = get_fest_filter(request, fest_setting)
    groups = request.user.groups.values_list('name', flat=True)

    if request.method == 'POST':
        is_open = request.POST.get('is_registration_open') in ['true', '1', 'on', True]
        deadline_str = request.POST.get('registration_deadline')
        threshold = int(request.POST.get('similarity_threshold', 75))
        scope = request.POST.get('similarity_scope', 'PROGRAM')
        min_words = int(request.POST.get('min_words', 0))
        max_words = int(request.POST.get('max_words', 5000))

        setting.is_registration_open = is_open
        if deadline_str:
            try:
                from django.utils.dateparse import parse_datetime
                parsed = parse_datetime(deadline_str)
                if parsed:
                    if timezone.is_naive(parsed):
                        parsed = timezone.make_aware(parsed)
                    setting.registration_deadline = parsed
                else:
                    setting.registration_deadline = None
            except Exception:
                setting.registration_deadline = None
        else:
            setting.registration_deadline = None

        setting.similarity_threshold = max(1, min(100, threshold))
        if scope in ['PROGRAM', 'CATEGORY', 'SECTION']:
            setting.similarity_scope = scope
        setting.min_words = max(0, min_words)
        setting.max_words = max(1, max_words)
        setting.save()

        # Handle bulk program selection requiring content registration
        if 'update_programs' in request.POST or 'required_programs' in request.POST:
            selected_pids = [int(p) for p in request.POST.getlist('required_programs') if p.isdigit()]
            Program.objects.filter(fest_filter).filter(id__in=selected_pids).update(requires_content_registration=True)
            Program.objects.filter(fest_filter).exclude(id__in=selected_pids).update(requires_content_registration=False)

        messages.success(request, "Content registration settings updated successfully.")
        return redirect('content_settings')

    # Format deadline for datetime-local input
    deadline_formatted = ""
    if setting.registration_deadline:
        local_deadline = timezone.localtime(setting.registration_deadline) if timezone.is_aware(setting.registration_deadline) else setting.registration_deadline
        deadline_formatted = local_deadline.strftime('%Y-%m-%dT%H:%M')

    all_programs = Program.objects.filter(fest_filter).select_related('category').order_by('code', 'name')

    context = {
        'active_settings_tab': 'content_settings',
        'groups': groups,
        'fest_setting': fest_setting,
        'setting': setting,
        'deadline_formatted': deadline_formatted,
        'all_programs': all_programs,
    }
    return render(request, 'settings_templates/content_settings.html', context)


def api_submit_program_content(request, registration_id):
    if request.method != 'POST':
        return JsonResponse({"status": "error", "message": "POST method required."}, status=405)

    try:
        registration = ProgramParticipant.objects.select_related('program', 'participant', 'program__category').get(id=registration_id)
    except ProgramParticipant.DoesNotExist:
        return JsonResponse({"status": "error", "message": "Registration record not found."}, status=404)

    # Permission check: superuser, manager, controller, leader of house, or student participant (via user account or portal session)
    user = request.user
    student_session_id = request.session.get('student_portal_id')
    authorized = False

    if user.is_authenticated:
        is_admin_user = user.is_superuser or user.groups.filter(name__in=['Admin', 'Manager', 'Controller']).exists()
        is_leader_user = is_leader(user)

        if is_admin_user:
            authorized = True
        elif is_leader_user:
            leader_profile = LeaderProfile.objects.filter(user=user, fest=registration.program.fest).first()
            leader_house = leader_profile.house if leader_profile and leader_profile.house else user.username
            if registration.participant.house == leader_house or registration.participant.assigned_by == user:
                authorized = True
        else:
            if hasattr(user, 'student_profile') and user.student_profile == registration.participant:
                authorized = True
            elif user.username == registration.participant.adno or user.username.lower() == registration.participant.name.lower():
                authorized = True
    elif student_session_id:
        if registration.participant_id == student_session_id:
            authorized = True

    if not authorized:
        return JsonResponse({"status": "error", "message": "You are not authorized to submit content for this participant."}, status=403)

    title = ''
    text = ''
    if request.content_type == 'application/json':
        try:
            data = json.loads(request.body)
            title = data.get('content_title', '') or data.get('topic_title', '')
            text = data.get('content_text', '') or data.get('topic_description', '')
        except Exception:
            return JsonResponse({"status": "error", "message": "Invalid JSON format."}, status=400)
    else:
        title = request.POST.get('content_title', '') or request.POST.get('topic_title', '')
        text = request.POST.get('content_text', '') or request.POST.get('topic_description', '')

    from controller.services import validate_and_save_content
    result = validate_and_save_content(registration, title, text)

    status_code = 200 if result.get('status') == 'success' else 400
    return JsonResponse(result, status=status_code)


def student_content_submission_view(request, registration_id):
    registration = get_object_or_404(
        ProgramParticipant.objects.select_related('program', 'participant', 'program__category', 'program__fest'),
        id=registration_id
    )

    # Permission check: superuser, manager, controller, leader of house, or student (via user account or portal session)
    user = request.user
    student_session_id = request.session.get('student_portal_id')
    authorized = False

    if user.is_authenticated:
        is_admin_user = user.is_superuser or user.groups.filter(name__in=['Admin', 'Manager', 'Controller']).exists()
        is_leader_user = is_leader(user)

        if is_admin_user:
            authorized = True
        elif is_leader_user:
            leader_profile = LeaderProfile.objects.filter(user=user, fest=registration.program.fest).first()
            leader_house = leader_profile.house if leader_profile and leader_profile.house else user.username
            if registration.participant.house == leader_house or registration.participant.assigned_by == user:
                authorized = True
        else:
            if hasattr(user, 'student_profile') and user.student_profile == registration.participant:
                authorized = True
            elif user.username == registration.participant.adno or user.username.lower() == registration.participant.name.lower():
                authorized = True
    elif student_session_id:
        if registration.participant_id == student_session_id:
            authorized = True

    if not authorized:
        messages.error(request, "Please log in to submit or view content for this program.")
        return redirect('student_portal_login')

    settings, _ = ContentRegistrationSetting.objects.get_or_create(pk=1)

    is_closed = (not settings.is_registration_open)
    if not is_closed and settings.registration_deadline:
        if timezone.now() > settings.registration_deadline:
            is_closed = True

    deadline_display = ""
    if settings.registration_deadline:
        local_deadline = timezone.localtime(settings.registration_deadline) if timezone.is_aware(settings.registration_deadline) else settings.registration_deadline
        deadline_display = local_deadline.strftime('%b %d, %Y at %I:%M %p')

    current_word_count = len((registration.topic_description or registration.content_text or '').split()) if (registration.topic_description or registration.content_text) else 0

    is_student_portal = bool(student_session_id and not user.is_authenticated)

    context = {
        'registration': registration,
        'student': registration.participant,
        'program': registration.program,
        'settings': settings,
        'is_closed': is_closed,
        'deadline_display': deadline_display,
        'current_word_count': current_word_count,
        'is_student_portal': is_student_portal,
    }
    if is_student_portal:
        return render(request, 'student_portal/submit_content.html', context)
    return render(request, 'student_registration.html', context)


def student_portal_login(request):
    """
    Direct student portal login using Admission Number (adno) and Chest Number (chest_number).
    Does not require a Django user account.
    """
    if request.session.get('student_portal_id'):
        return redirect('student_portal_dashboard')

    error_message = None
    fest = get_active_fest_for_user(request)

    if request.method == 'POST':
        adno = request.POST.get('adno', '').strip()
        chest_number = request.POST.get('chest_number', '').strip()

        if not adno or not chest_number:
            error_message = "Please enter both Admission Number and Chest Number."
        else:
            student = None
            if fest:
                student = Student.objects.filter(fest=fest, adno__iexact=adno, chest_number__iexact=chest_number).first()
            if not student:
                student = Student.objects.filter(adno__iexact=adno, chest_number__iexact=chest_number).first()

            if student:
                request.session['student_portal_id'] = student.id
                request.session['student_portal_name'] = student.name
                request.session['student_portal_adno'] = student.adno
                messages.success(request, f"Welcome, {student.name}!")
                return redirect('student_portal_dashboard')
            else:
                error_message = "No student found with the provided Admission Number and Chest Number."

    context = {
        'error_message': error_message,
        'fest': fest,
    }
    return render(request, 'student_portal/login.html', context)


def student_portal_logout(request):
    request.session.pop('student_portal_id', None)
    request.session.pop('student_portal_name', None)
    request.session.pop('student_portal_adno', None)
    messages.info(request, "You have been logged out of the Student Portal.")
    return redirect('student_portal_login')


def student_portal_dashboard(request):
    """
    Personal dashboard for a student logged in via Admission Number and Chest Number.
    Displays only their registered programs with submission statuses and direct submission actions.
    """
    student_id = request.session.get('student_portal_id')
    if not student_id:
        return redirect('student_portal_login')

    try:
        student = Student.objects.select_related('category', 'fest').get(id=student_id)
    except Student.DoesNotExist:
        request.session.pop('student_portal_id', None)
        return redirect('student_portal_login')

    # Ensure any legacy enrolled_programs also have a ProgramParticipant record
    for p in student.enrolled_programs.all():
        ProgramParticipant.objects.get_or_create(
            participant=student,
            program=p,
            defaults={'group_index': 1}
        )

    # Fetch all registered programs for this candidate
    registrations = ProgramParticipant.objects.filter(
        participant=student
    ).select_related(
        'program', 'program__category'
    ).order_by('program__code', 'program__name')

    settings, _ = ContentRegistrationSetting.objects.get_or_create(pk=1)
    is_closed = (not settings.is_registration_open)
    if not is_closed and settings.registration_deadline:
        if timezone.now() > settings.registration_deadline:
            is_closed = True

    deadline_display = ""
    if settings.registration_deadline:
        local_deadline = timezone.localtime(settings.registration_deadline) if timezone.is_aware(settings.registration_deadline) else settings.registration_deadline
        deadline_display = local_deadline.strftime('%b %d, %Y at %I:%M %p')

    # Build enriched items
    items = []
    total_count = len(registrations)
    submitted_count = 0
    content_required_count = 0

    for reg in registrations:
        has_content = bool((reg.topic_title or reg.content_title) and (reg.topic_description or reg.content_text))
        if has_content:
            submitted_count += 1
        requires_content = getattr(reg.program, 'requires_content_registration', False)
        if requires_content:
            content_required_count += 1
        word_count = len((reg.topic_description or reg.content_text or '').split()) if has_content else 0

        items.append({
            'registration': reg,
            'program': reg.program,
            'requires_content': requires_content,
            'has_content': has_content,
            'title': reg.topic_title or reg.content_title or '',
            'description': reg.topic_description or reg.content_text or '',
            'word_count': word_count,
            'submitted_at': reg.content_submitted_at,
        })

    target_for_stats = content_required_count if content_required_count > 0 else total_count
    pending_count = max(0, target_for_stats - submitted_count)
    completion_pct = int(round((submitted_count / target_for_stats * 100))) if target_for_stats > 0 else 0

    context = {
        'student': student,
        'items': items,
        'total_count': total_count,
        'content_required_count': content_required_count,
        'submitted_count': submitted_count,
        'pending_count': pending_count,
        'completion_pct': completion_pct,
        'settings': settings,
        'is_closed': is_closed,
        'deadline_display': deadline_display,
        'active_tab': 'dashboard',
    }
    return render(request, 'student_portal/dashboard.html', context)


def student_portal_results(request):
    """
    Dedicated results scorecard page for the logged-in candidate.
    Displays published marks, grade, position, points awarded, and rank for their programs.
    """
    student_id = request.session.get('student_portal_id')
    if not student_id:
        return redirect('student_portal_login')

    try:
        student = Student.objects.select_related('category', 'fest').get(id=student_id)
    except Student.DoesNotExist:
        request.session.pop('student_portal_id', None)
        return redirect('student_portal_login')

    registrations = ProgramParticipant.objects.filter(
        participant=student
    ).select_related(
        'program', 'program__category'
    ).order_by('program__code', 'program__name')

    published_items = []
    pending_items = []
    total_points = 0
    total_awards = 0

    for reg in registrations:
        is_published = (getattr(reg.program, 'result_status', '') == 'Published')
        item_data = {
            'registration': reg,
            'program': reg.program,
            'is_published': is_published,
            'marks': reg.obtained_marks,
            'grade': reg.grade,
            'position': reg.position,
            'points': reg.points_awarded,
        }
        if is_published:
            published_items.append(item_data)
            total_points += (reg.points_awarded or 0)
            if reg.position in [1, 2, 3]:
                total_awards += 1
        else:
            pending_items.append(item_data)

    context = {
        'student': student,
        'published_items': published_items,
        'pending_items': pending_items,
        'total_registered': len(registrations),
        'total_published': len(published_items),
        'total_points': total_points,
        'total_awards': total_awards,
        'active_tab': 'results',
    }
    return render(request, 'student_portal/results.html', context)



@login_required
def content_registration_portal(request):
    setting = get_active_fest_for_user(request)
    fest_filter = get_fest_filter(request, setting)
    ctrl_filter = get_role_access_filter(request.user, setting, prefix="participant__section")

    user = request.user
    is_admin_user = user.is_superuser or user.is_staff or user.groups.filter(name__in=['Admin', 'Manager', 'Controller']).exists()
    is_leader_user = is_leader(user)
    is_student_user = is_student(user)

    content_settings, _ = ContentRegistrationSetting.objects.get_or_create(pk=1)
    is_content_registration_open = content_settings.is_registration_open
    if is_content_registration_open and content_settings.registration_deadline:
        if timezone.now() > content_settings.registration_deadline:
            is_content_registration_open = False

    is_closed = not is_content_registration_open

    deadline_display = ""
    if content_settings.registration_deadline:
        local_deadline = timezone.localtime(content_settings.registration_deadline) if timezone.is_aware(content_settings.registration_deadline) else content_settings.registration_deadline
        deadline_display = local_deadline.strftime('%b %d, %Y at %I:%M %p')

    # Base QuerySet of ProgramParticipant (Filtered by programs that require content registration)
    registrations_qs = ProgramParticipant.objects.filter(program__requires_content_registration=True)
    if setting:
        registrations_qs = registrations_qs.filter(program__fest=setting)

    # Pre-fetch leader house map
    leader_profiles = LeaderProfile.objects.filter(fest=setting) if setting else LeaderProfile.objects.all()
    house_name_map = {lp.user.username: lp.house for lp in leader_profiles.select_related('user') if lp.house}

    # Fetch houses list for admin filtering
    all_houses = sorted(list(Student.objects.filter(fest_filter).exclude(house__isnull=True).exclude(house="").values_list("house", flat=True).distinct()))
    display_houses = [house_name_map.get(h, h) for h in all_houses if h]

    selected_house = request.GET.get('house', '').strip()
    selected_category = request.GET.get('category', '').strip()
    selected_status = request.GET.get('status', '').strip()
    search_q = request.GET.get('q', '').strip().lower()

    if is_admin_user:
        if ctrl_filter:
            registrations_qs = registrations_qs.filter(ctrl_filter)
        if selected_house:
            matched_raw = [k for k, v in house_name_map.items() if v == selected_house] + [selected_house]
            registrations_qs = registrations_qs.filter(Q(participant__house__in=matched_raw) | Q(participant__assigned_by__username=selected_house))
    elif is_leader_user:
        leader_profile = LeaderProfile.objects.filter(user=user, fest=setting).first() if setting else LeaderProfile.objects.filter(user=user).first()
        leader_house = leader_profile.house if leader_profile and leader_profile.house else user.username
        matched_raw = [k for k, v in house_name_map.items() if v == leader_house] + [leader_house, user.username]
        registrations_qs = registrations_qs.filter(Q(participant__house__in=matched_raw) | Q(participant__assigned_by=user))
    elif is_student_user:
        if hasattr(user, 'student_profile') and user.student_profile:
            registrations_qs = registrations_qs.filter(participant=user.student_profile)
        else:
            registrations_qs = registrations_qs.filter(Q(participant__adno=user.username) | Q(participant__name__iexact=user.username))

    registrations_qs = registrations_qs.select_related(
        'program', 'participant', 'program__category', 'participant__category'
    ).order_by('program__code', 'participant__name')

    all_regs = list(registrations_qs)
    categories = sorted(list(set(r.program.category.name for r in all_regs if r.program.category)))

    # Build program grouped data
    from collections import OrderedDict
    program_dict = OrderedDict()

    total_count = len(all_regs)
    submitted_count = sum(1 for r in all_regs if bool(r.content_title and r.content_text))
    pending_count = total_count - submitted_count
    completion_pct = int(round((submitted_count / total_count * 100))) if total_count > 0 else 0

    for r in all_regs:
        has_content = bool(r.content_title and r.content_text)
        raw_house = r.participant.house or ''
        disp_house = house_name_map.get(raw_house, raw_house)
        word_count = len((r.content_text or '').split()) if r.content_text else 0

        # Filter by Category if selected
        if selected_category and (not r.program.category or r.program.category.name != selected_category):
            continue

        # Filter by status if selected
        if selected_status == 'submitted' and not has_content:
            continue
        if selected_status == 'pending' and has_content:
            continue

        if search_q:
            text_corpus = f"{r.participant.name} {r.participant.adno or ''} {r.participant.chest_number or ''} {disp_house} {r.program.name} {r.program.code or ''} {r.content_title or ''}".lower()
            if search_q not in text_corpus:
                continue

        p_id = r.program_id
        if p_id not in program_dict:
            program_dict[p_id] = {
                'program': r.program,
                'category_name': r.program.category.name if r.program.category else 'General',
                'total': 0,
                'submitted': 0,
                'pending': 0,
                'registrations': [],
            }

        program_dict[p_id]['total'] += 1
        if has_content:
            program_dict[p_id]['submitted'] += 1
        else:
            program_dict[p_id]['pending'] += 1

        program_dict[p_id]['registrations'].append({
            'id': r.id,
            'participant': r.participant,
            'group_index': r.group_index,
            'content_title': r.content_title or '',
            'content_text': r.content_text or '',
            'has_content': has_content,
            'word_count': word_count,
            'display_house': disp_house,
        })

    program_groups = list(program_dict.values())

    context = {
        'program_groups': program_groups,
        'total_count': total_count,
        'submitted_count': submitted_count,
        'pending_count': pending_count,
        'completion_pct': completion_pct,
        'content_settings': content_settings,
        'is_content_registration_open': is_content_registration_open,
        'is_closed': is_closed,
        'deadline_display': deadline_display,
        'all_houses': sorted(list(set(display_houses))),
        'categories': categories,
        'selected_house': selected_house,
        'selected_category': selected_category,
        'selected_status': selected_status,
        'search_q': search_q,
        'is_admin_user': is_admin_user,
        'is_leader_user': is_leader_user,
        'fest_setting': setting,
    }
    return render(request, 'contentregistration.html', context)


@user_passes_test(is_admin)
def add_setting(request):
    if request.method == 'POST':
        setting_type = request.POST.get('setting_type_field')
        active_fest = get_active_fest_for_user(request)
        
        if setting_type == 'key_value':
            key = request.POST.get('key')
            value = request.POST.get('value')
            SystemSetting.objects.create(setting_type='OTHER', key=key, value=value, fest=active_fest)
        elif setting_type == 'section':
            section = request.POST.get('section')
            SystemSetting.objects.create(setting_type='OTHER', key='section', value=section, fest=active_fest)
        elif setting_type == 'category':
            category_name = request.POST.get('category')
            category_color = request.POST.get('category_color', '#4f46e5')
            Category.objects.create(name=category_name, color=category_color, fest=active_fest)
        elif setting_type == 'type':
            type_val = request.POST.get('type')
            SystemSetting.objects.create(setting_type='TYPE', key='type', value=type_val, fest=active_fest)
        elif setting_type == 'skill':
            skill = request.POST.get('skill')
            SystemSetting.objects.create(setting_type='SKILL', key='skill', value=skill, fest=active_fest)
        elif setting_type == 'judging_conditions':
            judging_conditions = request.POST.get('judging_conditions')
            SystemSetting.objects.create(setting_type='OTHER', key='judging_conditions', value=judging_conditions, fest=active_fest)
        elif setting_type == 'fest_name':
            fest_name = request.POST.get('fest_name')
            SystemSetting.objects.create(setting_type='FEST_NAME', key='fest_name', value=fest_name, fest=active_fest)
        elif setting_type == 'house':
            house = request.POST.get('house')
            SystemSetting.objects.create(setting_type='HOUSE', key='house', value=house, fest=active_fest)
        elif setting_type == 'mode':
            mode_val = request.POST.get('mode')
            SystemSetting.objects.create(setting_type='MODE', key='mode', value=mode_val, fest=active_fest)
            
        messages.success(request, "Admin setting added successfully.")
    return redirect('settings_master')


@user_passes_test(is_admin)
def edit_setting(request, setting_id):
    setting = get_object_or_404(SystemSetting, id=setting_id)
    if request.method == 'POST':
        setting_type = request.POST.get('setting_type_field')
        
        if setting_type == 'key_value':
            setting.setting_type = 'OTHER'
            setting.key = request.POST.get('key')
            setting.value = request.POST.get('value')
        elif setting_type == 'section':
            setting.setting_type = 'OTHER'
            setting.key = 'section'
            setting.value = request.POST.get('section')
        elif setting_type == 'type':
            setting.setting_type = 'TYPE'
            setting.key = 'type'
            setting.value = request.POST.get('type')
        elif setting_type == 'skill':
            setting.setting_type = 'SKILL'
            setting.key = 'skill'
            setting.value = request.POST.get('skill')
        elif setting_type == 'judging_conditions':
            setting.setting_type = 'OTHER'
            setting.key = 'judging_conditions'
            setting.value = request.POST.get('judging_conditions')
        elif setting_type == 'fest_name':
            setting.setting_type = 'FEST_NAME'
            setting.key = 'fest_name'
            setting.value = request.POST.get('fest_name')
        elif setting_type == 'house':
            setting.setting_type = 'HOUSE'
            setting.key = 'house'
            setting.value = request.POST.get('house')
        elif setting_type == 'mode':
            setting.setting_type = 'MODE'
            setting.key = 'mode'
            setting.value = request.POST.get('mode')
            
        setting.save()
        messages.success(request, "Admin setting updated successfully.")
    return redirect('settings_master')


@user_passes_test(is_admin)
def delete_setting(request, setting_id):
    if request.method == 'POST':
        setting = get_object_or_404(SystemSetting, id=setting_id)
        setting.delete()
        messages.success(request, 'Admin setting deleted successfully.')
    return redirect('settings_master')

@user_passes_test(is_admin)
def save_participation_rule(request):
    """
    AJAX endpoint to create or update a ParticipationRule with its bucket of programs.
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Invalid request method.'}, status=405)
    
    import json
    data = {}
    if request.content_type == 'application/json':
        try:
            data = json.loads(request.body.decode('utf-8'))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return JsonResponse({'status': 'error', 'message': 'Invalid JSON payload.'}, status=400)
    else:
        data = request.POST

    rule_id = data.get('rule_id') or data.get('id')
    name = (data.get('name') or '').strip()
    scope = data.get('scope') or 'Student'
    try:
        min_allowed = int(data.get('min_allowed', 0))
    except (ValueError, TypeError):
        min_allowed = 0
    try:
        max_allowed = int(data.get('max_allowed', 1))
    except (ValueError, TypeError):
        max_allowed = 1

    if not name:
        return JsonResponse({'status': 'error', 'message': 'Rule name is required.'}, status=400)
    
    if max_allowed < 1:
        return JsonResponse({'status': 'error', 'message': 'Max allowed count must be at least 1.'}, status=400)

    # Program IDs parsing
    raw_program_ids = data.get('program_ids') or data.get('programs') or []
    if isinstance(raw_program_ids, str):
        try:
            raw_program_ids = json.loads(raw_program_ids)
        except json.JSONDecodeError:
            raw_program_ids = [int(p.strip()) for p in raw_program_ids.split(',') if p.strip().isdigit()]
    
    program_ids = []
    for pid in raw_program_ids:
        try:
            program_ids.append(int(pid))
        except (ValueError, TypeError):
            continue

    active_fest = get_active_fest_for_user(request)
    if not active_fest:
        return JsonResponse({'status': 'error', 'message': 'No active fest found.'}, status=400)

    if rule_id:
        rule = get_object_or_404(ParticipationRule, id=rule_id, fest=active_fest)
        rule.name = name
        rule.scope = scope
        rule.min_allowed = min_allowed
        rule.max_allowed = max_allowed
        rule.save()
        msg = f"Rule '{rule.name}' updated successfully."
    else:
        rule = ParticipationRule.objects.create(
            name=name,
            scope=scope,
            min_allowed=min_allowed,
            max_allowed=max_allowed,
            fest=active_fest
        )
        msg = f"Rule '{rule.name}' created successfully."

    rule.programs.set(program_ids)

    return JsonResponse({
        'status': 'success',
        'message': msg,
        'rule': {
            'id': rule.id,
            'name': rule.name,
            'scope': rule.scope,
            'min_allowed': rule.min_allowed,
            'max_allowed': rule.max_allowed,
            'program_ids': list(rule.programs.values_list('id', flat=True)),
            'program_count': rule.programs.count(),
        }
    })

@user_passes_test(is_admin)
def add_rule(request):
    if request.method == 'POST':
        name = request.POST.get('name', '').strip() or 'Rule'
        scope = request.POST.get('scope') or request.POST.get('limit_scope', 'Student')
        min_allowed = int(request.POST.get('min_allowed') or 0)
        max_allowed = int(request.POST.get('max_allowed') or request.POST.get('max_count') or 1)
        program_ids = request.POST.getlist('programs') or request.POST.getlist('programs[]')
        
        active_fest = get_active_fest_for_user(request)

        rule = ParticipationRule.objects.create(
            name=name,
            scope=scope,
            min_allowed=min_allowed,
            max_allowed=max_allowed,
            fest=active_fest
        )
        if program_ids:
            rule.programs.set(program_ids)
        messages.success(request, "Participation rule added successfully.")
    return redirect('/fest-settings/?tab=rules')


@user_passes_test(is_admin)
def edit_rule(request, rule_id):
    rule = get_object_or_404(ParticipationRule, id=rule_id)
    if request.method == 'POST':
        rule.name = request.POST.get('name', rule.name).strip()
        rule.scope = request.POST.get('scope') or request.POST.get('limit_scope', rule.scope)
        rule.min_allowed = int(request.POST.get('min_allowed') or 0)
        rule.max_allowed = int(request.POST.get('max_allowed') or request.POST.get('max_count') or 1)
        rule.save()
        program_ids = request.POST.getlist('programs') or request.POST.getlist('programs[]')
        if program_ids:
            rule.programs.set(program_ids)
        messages.success(request, "Participation rule updated successfully.")
    return redirect('/fest-settings/?tab=rules')


@user_passes_test(is_admin)
def delete_rule(request, rule_id):
    if request.method in ['POST', 'DELETE']:
        rule = get_object_or_404(ParticipationRule, id=rule_id)
        rule_name = rule.name
        rule.delete()
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.content_type == 'application/json':
            return JsonResponse({'status': 'success', 'message': f"Rule '{rule_name}' deleted successfully."})
        messages.success(request, 'Participation rule deleted successfully.')
    return redirect('/fest-settings/?tab=rules')

@login_required
def utilities(request):
    groups = [g.name for g in request.user.groups.all()]
    if not (request.user.is_superuser or request.user.is_staff or 'Admin' in groups or 'Teacher' in groups or 'Leader' in groups or 'Manager' in groups or 'Controller' in groups):
        messages.error(request, "You do not have permission to access the Utilities page.")
        return redirect('dashboard')

    setting = get_active_fest_for_user(request)

    leader_house = None
    if 'Leader' in groups and not any(r in groups for r in ['Admin', 'Teacher', 'Manager', 'Controller']):
        leader_student = LeaderProfile.objects.filter(user=request.user, fest=setting).first() if setting else LeaderProfile.objects.filter(user=request.user).first()
        if leader_student and leader_student.house:
            leader_house = leader_student.house
        else:
            leader_house = request.user.username

    context = {
        'groups': groups,
        'leader_house': leader_house,
    }
    return render(request, 'utilities.html', context)


@login_required
def api_get_utilities_data(request):
    """
    Asynchronous JSON API for Utilities & Reports.
    Pre-aggregates program participants and student program registrations.
    """
    groups = [g.name for g in request.user.groups.all()]
    if not (request.user.is_superuser or request.user.is_staff or 'Admin' in groups or 'Teacher' in groups or 'Leader' in groups or 'Manager' in groups or 'Controller' in groups):
        return JsonResponse({'status': 'error', 'message': 'Unauthorized'}, status=403)

    setting = get_active_fest_for_user(request)

    leader_house = None
    if 'Leader' in groups and not any(r in groups for r in ['Admin', 'Teacher', 'Manager', 'Controller']):
        leader_student = LeaderProfile.objects.filter(user=request.user, fest=setting).first() if setting else LeaderProfile.objects.filter(user=request.user).first()
        if leader_student and leader_student.house:
            leader_house = leader_student.house
        else:
            leader_house = request.user.username

    fest_filter = get_fest_filter(request, setting)
    ctrl_filter = get_role_access_filter(request.user, setting)

    # Pre-fetch leader house names in 1 query for instant O(1) house name resolution
    leader_profiles = LeaderProfile.objects.filter(fest=setting) if setting else LeaderProfile.objects.all()
    house_name_map = {lp.user.username: lp.house for lp in leader_profiles.select_related('user') if lp.house}

    if leader_house:
        house_participants = ProgramParticipant.objects.filter(
            participant__house=leader_house
        ).select_related('participant')

        student_qs = Student.objects.filter(fest_filter).filter(ctrl_filter)
        students = student_qs.filter(house=leader_house).prefetch_related('student_programs__program').select_related('category').order_by('name')

        program_qs = Program.objects.filter(fest_filter).filter(ctrl_filter)
        programs = program_qs.filter(
            program_participants__participant__house=leader_house
        ).distinct().prefetch_related(
            Prefetch('program_participants', queryset=house_participants)
        ).select_related('category').order_by('name')
    else:
        program_qs = Program.objects.filter(fest_filter).filter(ctrl_filter)
        student_qs = Student.objects.filter(fest_filter).filter(ctrl_filter)
        programs = program_qs.prefetch_related('program_participants__participant').select_related('category').order_by('name')
        students = student_qs.prefetch_related('student_programs__program').select_related('category').order_by('name')

    programs_data = []
    for p in programs:
        pps = p.program_participants.all()
        participants_list = [{
            'name': pp.participant.name if pp.participant else 'Unknown',
            'role': pp.role or '',
        } for pp in pps]

        programs_data.append({
            'id': p.id,
            'name': p.name or '',
            'code': p.code or '',
            'category': p.category.name if p.category else '',
            'mode': p.mode or '',
            'type': p.type or '',
            'language': p.language or '',
            'section': p.section or '',
            'count': len(participants_list),
            'participants': participants_list,
        })

    students_data = []
    for s in students:
        sps = s.student_programs.all()
        programs_list = [{
            'name': sp.program.name if sp.program else 'Unknown Program',
            'role': sp.role or '',
        } for sp in sps]

        display_house = house_name_map.get(s.house, s.house or '')

        students_data.append({
            'id': s.id,
            'name': s.name or 'Unknown Student',
            'adno': s.adno or '',
            'house': display_house,
            'category': s.category.name if s.category else '',
            'section': s.section or '',
            'grade': s.grade or '',
            'count': len(programs_list),
            'programs': programs_list,
        })

    return JsonResponse({
        'status': 'success',
        'leader_house': leader_house,
        'total_programs': len(programs_data),
        'total_students': len(students_data),
        'programs': programs_data,
        'students': students_data,
    })


@login_required 
def logout(request):
    lgout(request)
    return redirect('login')


@login_required
def edit_password(request):
    if request.method == 'POST':
        current = request.POST.get('current_password')
        new = request.POST.get('new_password')
        confirm = request.POST.get('confirm_password')

        if not request.user.check_password(current):
            return JsonResponse({'status': 'error', 'message': 'Current password is incorrect.'})
        if new != confirm:
            return JsonResponse({'status': 'error', 'message': 'New passwords do not match.'})

        request.user.set_password(new)
        request.user.save()
        update_session_auth_hash(request, request.user)
        return JsonResponse({'status': 'success', 'message': 'Password updated successfully.'})

    return JsonResponse({'status': 'error', 'message': 'Invalid request.'})



@login_required(login_url='login')
@user_passes_test(is_controller, login_url='login')
def website(request):
    # 1. Fetch the active fest that this specific controller is assigned to
    active_profile = request.user.controller_profiles.filter(fest__is_active_fest=True).first() or request.user.controller_profiles.first()
    active_fest = active_profile.fest if active_profile else None
    
    grouped_students = {}

    if active_fest:
        # 2. Fetch LeaderProfiles ONLY for this active fest
        # Using select_related('user') speeds up the database query
        leader_profiles = LeaderProfile.objects.filter(fest=active_fest).select_related('user')

        for profile in leader_profiles:
            # Fallback to first_name if available, otherwise username
            house_name = profile.house if profile.house else (profile.user.first_name if profile.user.first_name else profile.user.username)
            
            # 3. Fetch Students for this house AND this active fest
            q_filter = Q(assigned_by=profile.user) | Q(house=profile.user.username)
            if profile.house:
                q_filter |= Q(house=profile.house)
                
            grouped_students[house_name] = Student.objects.filter(
                q_filter, 
                fest=active_fest
            ).order_by('-assigned_at', 'id')

    return render(request, 'webpage.html', {
        'grouped_students': grouped_students,
        'active_fest': active_fest  # Pass to template so the navbar knows the fest name
    })



#content area
def land(request):
    return render(request, 'landpage.html')


@login_required  
def program(request):
    setting = get_active_fest_for_user(request)
    fest_filter = get_fest_filter(request, setting)
    form = ProgramForm(fest=setting)
    sections = SystemSetting.objects.filter(fest_filter, setting_type='OTHER', key='section').values_list('value', flat=True).distinct()
    variables = {
        'form': form,
        'sections_list': sorted(list(sections))
    }
    return render(request, 'program.html', variables)


@login_required
def api_get_programs(request):
    """
    Asynchronous JSON API for Program List.
    Eliminates server-side HTML rendering bottlenecks for large program catalogs.
    """
    setting = get_active_fest_for_user(request)
    fest_filter = get_fest_filter(request, setting)
    programs = Program.objects.filter(fest_filter).filter(get_role_access_filter(request.user, setting))\
        .select_related('category')\
        .prefetch_related('section_counts')\
        .order_by('code', 'id')
        
    is_admin_or_staff = bool(request.user.is_superuser or request.user.is_staff or request.user.groups.filter(name__in=['Admin', 'Manager']).exists())
    
    programs_data = []
    for p in programs:
        sc_list = [{'section': sc.section, 'count': sc.count} for sc in p.section_counts.all()]
        sc_str = ", ".join([f"{sc['section']}: {sc['count']}" for sc in sc_list]) if sc_list else "-"
        sc_sections = ", ".join([sc['section'] for sc in sc_list])
        all_sections = f"{p.section or ''}{', ' + sc_sections if sc_sections else ''}"
        
        programs_data.append({
            'id': p.id,
            'code': p.code or '',
            'name': p.name or '',
            'mode': p.mode or '',
            'category': {
                'id': p.category.id if p.category else None,
                'name': p.category.name if p.category else '',
                'color': p.category.color if p.category and hasattr(p.category, 'color') and p.category.color else '#6366f1'
            } if p.category else None,
            'section': p.section or '',
            'sections_display': sc_str,
            'sections_list': sc_sections,
            'all_sections': all_sections,
            'type': p.type or '',
            'skill': p.skill or '',
            'genre': p.genre or '',
            'language': p.language or '',
            'concept_note': p.concept_note or '',
            'is_starred': bool(p.is_starred),
            'is_quiz': bool(p.is_quiz),
            'requires_content_registration': bool(p.requires_content_registration),
            'event_duration': p.event_duration or '',
            'program_duration': p.program_duration or '',
            'count': p.count or '1',
            'group_count': p.group_count,
            'date': p.date.strftime('%Y-%m-%d') if p.date else '',
        })
        
    return JsonResponse({
        'status': 'success',
        'programs': programs_data,
        'can_edit': is_admin_or_staff,
    })


@user_passes_test(is_admin)
def add_program(request):
    if request.method == 'POST':
        try:
            active_fest = get_active_fest_for_user(request)
        except Fest.DoesNotExist:
            active_fest = None
        form = ProgramForm(request.POST, fest=active_fest)
        if form.is_valid():
            program_obj = form.save(commit=False)
            try:
                active_fest = get_active_fest_for_user(request)
                program_obj.fest = active_fest
            except Fest.DoesNotExist:
                pass
            program_obj.save()
            form.save_m2m()
            # Save section counts
            sections = SystemSetting.objects.filter(get_fest_filter(request, active_fest), setting_type='OTHER', key='section').values_list('value', flat=True).distinct()
            for sec in sections:
                count_val = request.POST.get(f'section_count_{sec}')
                if count_val is not None and count_val != '':
                    try:
                        val = int(count_val)
                        ProgramSectionCount.objects.update_or_create(
                            program=program_obj,
                            section=sec,
                            defaults={'count': val}
                        )
                    except ValueError:
                        pass
            return JsonResponse({'success': True, 'message': 'Program added successfully.'})
        else:
            errors = form.errors.as_text()
            return JsonResponse({'success': False, 'message': f'Validation Error: {errors}'})
    return JsonResponse({'success': False, 'message': 'Invalid request method.'})


@user_passes_test(is_admin)
def edit_program(request, program_id):
    program_obj = get_object_or_404(Program, id=program_id)
    if request.method == 'POST':
        try:
            active_fest = get_active_fest_for_user(request)
        except Fest.DoesNotExist:
            active_fest = None
        form = ProgramForm(request.POST, instance=program_obj, fest=active_fest)
        if form.is_valid():
            form.save()
            # Save section counts
            sections = SystemSetting.objects.filter(get_fest_filter(request, active_fest), setting_type='OTHER', key='section').values_list('value', flat=True).distinct()
            for sec in sections:
                count_val = request.POST.get(f'section_count_{sec}')
                if count_val is not None and count_val != '':
                    try:
                        val = int(count_val)
                        ProgramSectionCount.objects.update_or_create(
                            program=program_obj,
                            section=sec,
                            defaults={'count': val}
                        )
                    except ValueError:
                        pass
                else:
                    ProgramSectionCount.objects.filter(program=program_obj, section=sec).delete()
            messages.success(request, f'Program "{program_obj.name}" updated successfully.')
        else:
            messages.error(request, f'Error updating program: {form.errors.as_text()}')
    return redirect('program')


@user_passes_test(is_admin)
def delete_program(request, program_id):
    if request.method == 'POST':
        program_obj = get_object_or_404(Program, id=program_id)
        name = program_obj.name
        program_obj.delete()
        messages.success(request, f'Program "{name}" deleted successfully.')
    return redirect('program')

@user_passes_test(is_admin)
def delete_multiple_programs(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            program_ids = data.get('ids', [])
            programs = Program.objects.filter(id__in=program_ids)
            count = programs.count()
            programs.delete()
            messages.success(request, f'Selected {count} programs deleted successfully.')
            return JsonResponse({'success': True, 'message': f'{count} programs deleted.'})
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)})
    return JsonResponse({'success': False, 'message': 'Invalid request method.'})

@login_required
def timetable(request):
    setting = get_active_fest_for_user(request)
    programs = Program.objects.filter(get_fest_filter(request, setting))
    variables = {
        'programs':programs
    }
    return render(request, 'timetable.html',variables)

@staff_member_required
@login_required(login_url='login')
def users(request):
    is_superuser = request.user.is_superuser
    is_manager = request.user.groups.filter(name='Manager').exists()

    # 1. Superadmins see absolutely everything
    if is_superuser:
        users = User.objects.all().prefetch_related('groups', 'leader_profiles__fest', 'managed_fests', 'controller_profiles__fest').order_by('first_name', 'username')
        fests = Fest.objects.all()
        
    # 2. Managers see only their tenant data
    elif is_manager:
        managed_fest_ids = request.user.managed_fests.values_list('id', flat=True)
        users = User.objects.filter(
            Q(id=request.user.id) |
            Q(managed_fests__id__in=managed_fest_ids) |
            Q(leader_profiles__fest__id__in=managed_fest_ids) |
            Q(controller_profiles__fest__id__in=managed_fest_ids)
        ).distinct().prefetch_related('groups', 'leader_profiles__fest', 'managed_fests', 'controller_profiles__fest').order_by('first_name', 'username')
        
        fests = request.user.managed_fests.all()
        
    # 3. Anyone else (Students, Leaders, etc.) gets kicked out
    else:
        messages.error(request, "You do not have permission to view the user management dashboard.")
        return redirect('dashboard') # Or wherever your standard users should go

    groups = Group.objects.all()
    
    # Passing sections and categories for Controller assignments
    setting = get_active_fest_for_user(request)
    fest_filter = get_fest_filter(request, setting)
    sections_list = SystemSetting.objects.filter(fest_filter, setting_type='OTHER', key='section').values_list('value', flat=True).distinct()
    categories_list = Category.objects.filter(fest=setting).order_by('name')

    context = {
        'users': users,
        'user_groups': groups,
        'fests': fests,
        'sections_list': sorted(list(sections_list)),
        'categories_list': categories_list,
    }
    return render(request, 'users.html', context)

# Handle AJAX submission
@csrf_exempt
def create_user(request):
    if request.method == 'POST':
        try:
            active_fest = get_active_fest_for_user(request)
        except Fest.DoesNotExist:
            active_fest = None
        form = UserCreationForm(request.POST, fest=active_fest)
        if form.is_valid():
            form.save()
            return JsonResponse({'success': True, 'message': 'User created successfully'})
        else:
            return JsonResponse({'success': False, 'message': f'Validation failed: {form.errors}'})
    return JsonResponse({'success': False, 'message': 'Invalid request'})
    
@user_passes_test(is_admin)
def import_users(request):
    if request.method == 'POST' and request.FILES.get('excel_file'):
        file = request.FILES['excel_file']
        if not file.name.endswith('.xlsx'):
            return JsonResponse({'success': False, 'message': 'Only .xlsx files supported'})

        try:
            from django.db import transaction
            active_fest = get_active_fest_for_user(request)
            dataset = XLSX().create_dataset(file.read())
            resource = UserResource(fest=active_fest)

            with transaction.atomic():
                result = resource.import_data(dataset, dry_run=False, raise_errors=True, format=XLSX())

            return JsonResponse({'success': True, 'message': f'{len(dataset)} users imported successfully.'})
        except Exception as e:
            return JsonResponse({'success': False, 'message': f'Import failed: {str(e)}'})

    return JsonResponse({'success': False, 'message': 'Invalid request'})


@user_passes_test(is_admin)
def dummy_export_excel(request):
    headers = [
        'username', 'password', 'email',
        'first_name', 'last_name',
        'is_staff', 'is_superuser', 'is_active', 'groups',
        'house', 'section', 'amount', 'fest'
    ]

    dataset = tablib.Dataset(headers=headers)
    
    # Add helpful sample row template
    dataset.append([
        'leader_sample', 'leader123', 'leader@example.com',
        'John', '9876543210',
        False, False, True, 'Leader',
        'Emerald', 'Senior', 5000, ''
    ])
    dataset.append([
        'teacher_sample', 'teacher123', 'teacher@example.com',
        'Sarah', '9876543211',
        False, False, True, 'Teacher',
        '', '', '', ''
    ])

    response = HttpResponse(
        dataset.export('xlsx'),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename="users_template.xlsx"'
    return response


@user_passes_test(is_admin)
def delete_user(request, user_id):
    if request.method == 'POST':  # allow GET if using a direct link
        try:
            user = User.objects.get(id=user_id)
            user.delete()
            # return JsonResponse({'success': True, 'message': f'User {user_id} deleted successfully.'})
            # Or redirect if using in HTML
            return redirect('users')
        except User.DoesNotExist:
            return JsonResponse({'success': False, 'message': 'User not found.'})
    return JsonResponse({'success': False, 'message': 'Invalid request'})

@user_passes_test(is_admin)
def edit_user(request, user_id):
    user = get_object_or_404(User, id=user_id)
    
    if request.method == 'POST':
        try:
            active_fest = get_active_fest_for_user(request)
        except Fest.DoesNotExist:
            active_fest = None
        form = UserEditForm(request.POST, instance=user, fest=active_fest)
        if form.is_valid():
            try:
                form.save()
                messages.success(request, f'User "{user.username}" updated successfully.')
            except Exception as e:
                messages.error(request, f"Error: {str(e)}")
        else:
            messages.error(request, f"Validation Error: {form.errors}")
            
        return redirect('users')
        
@user_passes_test(is_admin)
def session(request):
    online_users = OnlineProfile.objects.select_related('user').order_by('-is_online', 'user__username')
    if request.GET.get('ajax') == '1':
        return render(request, 'partials/online_users.html', {'online_users': online_users})
    return render(request, 'session.html', {'online_users': online_users})

@user_passes_test(is_leader)
def auction(request):
    try:
        setting = get_active_fest_for_user(request)
        selected_grade = setting.selected_grade
        bidding_mode = setting.bidding_mode
        auction_active = setting.auction_active
        min_bid_amount = setting.min_bid_amount
        bid_confirmation_duration = setting.bid_confirmation_duration if setting else 10
    except:
        selected_grade = 'All'
        bidding_mode = False
        auction_active = False
        min_bid_amount = 1000
        bid_confirmation_duration = 10
        
    try:
        leader_student = LeaderProfile.objects.filter(user=request.user, fest=setting).first() if 'setting' in locals() and setting else LeaderProfile.objects.filter(user=request.user).first()
        leader_amount = leader_student.amount if (leader_student and leader_student.amount is not None) else 0
    except:
        leader_amount = 0
        
    if not auction_active:
        students = Student.objects.none()
    elif selected_grade == 'All':
        students = Student.objects.filter(Q(house__isnull=True) | Q(house=''))
    else:
        students = Student.objects.filter(Q(house__isnull=True) | Q(house=''), grade=selected_grade)
        
    students = students.filter(get_role_access_filter(request.user, setting))

    return render(request, 'auction.html', {
        'student': students,
        'bidding_mode': bidding_mode,
        'auction_active': auction_active,
        'min_bid_amount': min_bid_amount,
        'leader_amount': leader_amount,
        'bid_confirmation_duration': bid_confirmation_duration,
    })


@login_required
def participants(request):
    setting = get_active_fest_for_user(request)
    form = StudentForm(fest=setting)
    context = {
        'form': form
    }
    return render(request, 'participants.html', context)


@login_required
def api_get_participants(request):
    """
    Asynchronous JSON API for Participants/Students List.
    Eliminates server-side HTML rendering bottlenecks for large student bodies.
    """
    setting = get_active_fest_for_user(request)
    fest_filter = get_fest_filter(request, setting)
    ctrl_filter = get_role_access_filter(request.user, setting)
    students = Student.objects.filter(fest_filter).filter(ctrl_filter)\
        .select_related('category')\
        .order_by('name', 'id')

    # Pre-fetch leader house names in 1 query for instant O(1) house name resolution
    leader_profiles = LeaderProfile.objects.filter(fest=setting) if setting else LeaderProfile.objects.all()
    house_name_map = {lp.user.username: lp.house for lp in leader_profiles.select_related('user') if lp.house}

    is_admin_or_staff = bool(request.user.is_superuser or request.user.is_staff or request.user.groups.filter(name__in=['Admin', 'Manager']).exists())

    participants_data = []
    for s in students:
        display_house = house_name_map.get(s.house, s.house or '')
        participants_data.append({
            'id': s.id,
            'user_id': s.assigned_by_id or '',
            'adno': s.adno or '',
            'name': s.name or '',
            'father': s.father or '',
            'section': s.section or '',
            'locality': s.locality or '',
            'state': s.state or '',
            'village': s.village or '',
            'grade': s.grade or '',
            'chest_number': s.chest_number or '',
            'house': display_house,
            'house_raw': s.house or '',
            'category': s.category.name if s.category else '',
            'category_id': s.category.id if s.category else '',
            'point': s.point if s.point is not None else 0,
            'amount': s.amount if s.amount is not None else '',
        })

    return JsonResponse({
        'status': 'success',
        'participants': participants_data,
        'can_edit': is_admin_or_staff,
        'total_count': len(participants_data),
    })


@user_passes_test(is_admin)
def add_student(request):
    if request.method == 'POST':
        try:
            active_fest = get_active_fest_for_user(request)
        except Fest.DoesNotExist:
            active_fest = None
        form = StudentForm(request.POST, fest=active_fest)
        if form.is_valid():
            student_obj = form.save(commit=False)
            try:
                active_fest = get_active_fest_for_user(request)
                student_obj.fest = active_fest
            except Fest.DoesNotExist:
                pass
            student_obj.save()
            form.save_m2m()
            return JsonResponse({'success': True, 'message': 'Student added successfully.'})
        else:
            errors = form.errors.as_text()
            return JsonResponse({'success': False, 'message': f'Validation Error: {errors}'})
    return JsonResponse({'success': False, 'message': 'Invalid request method.'})


@user_passes_test(is_admin)
def edit_student(request, student_id):
    student = get_object_or_404(Student, id=student_id)
    if request.method == 'POST':
        try:
            active_fest = get_active_fest_for_user(request)
        except Fest.DoesNotExist:
            active_fest = None
        form = StudentForm(request.POST, instance=student, fest=active_fest)
        if form.is_valid():
            student = form.save(commit=False)
            
            # Handle amount field editing/deleting
            amount_val = request.POST.get('amount')
            if amount_val is not None:
                if amount_val.strip() == '':
                    student.amount = None
                else:
                    try:
                        student.amount = int(amount_val)
                    except ValueError:
                        pass
            
            student.save()
            messages.success(request, f'Student "{student.name}" updated successfully.')
        else:
            messages.error(request, f'Error updating student: {form.errors.as_text()}')
    return redirect('participants')


@user_passes_test(is_admin)
def import_students(request):
    if request.method == 'POST' and request.FILES.get('excel_file'):
        file = request.FILES['excel_file']
        if not file.name.endswith('.xlsx'):
            return JsonResponse({'success': False, 'message': 'Only .xlsx files supported'})

        dataset = XLSX().create_dataset(file.read())
        try:
            active_fest = get_active_fest_for_user(request)
        except Exception:
            active_fest = None
        
        resource = StudentResource(fest=active_fest)

        result = resource.import_data(dataset, dry_run=True, format=XLSX())
        if result.has_errors():
            errors_list = []
            for row_result in result.rows:
                for err in row_result.errors:
                    errors_list.append(str(err.error))
            error_msg = "; ".join(errors_list) if errors_list else "Validation error in excel data."
            return JsonResponse({'success': False, 'message': f'Import failed: {error_msg}'})

        resource.import_data(dataset, dry_run=False, format=XLSX())
        return JsonResponse({'success': True, 'message': f'{len(dataset)} students imported successfully.'})

    return JsonResponse({'success': False, 'message': 'Invalid request'})


@user_passes_test(is_admin)
def export_students_template(request):
    headers = [
        'adno', 'chest_number', 'name', 'father', 'section',
        'locality', 'state', 'village', 'grade',
        'house', 'category', 'point', 'amount'
    ]

    dataset = tablib.Dataset(headers=headers)

    response = HttpResponse(
        dataset.export('xlsx'),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename="student_import_template.xlsx"'
    return response


@user_passes_test(is_admin)
def import_programs(request):
    if request.method == 'POST' and request.FILES.get('excel_file'):
        file = request.FILES['excel_file']
        if not file.name.endswith('.xlsx'):
            return JsonResponse({'success': False, 'message': 'Only .xlsx files supported'})

        try:
            dataset = XLSX().create_dataset(file.read())
            try:
                active_fest = get_active_fest_for_user(request)
            except Exception:
                active_fest = None

            resource = ProgramResource(fest=active_fest)

            result = resource.import_data(dataset, dry_run=True, format=XLSX())
            if result.has_errors():
                errors_list = []
                for row_result in result.rows:
                    for err in row_result.errors:
                        errors_list.append(str(err.error))
                error_msg = "; ".join(errors_list) if errors_list else "Validation error in excel data."
                return JsonResponse({'success': False, 'message': f'Import failed: {error_msg}'})

            resource.import_data(dataset, dry_run=False, format=XLSX())
            return JsonResponse({'success': True, 'message': f'{len(dataset)} programs imported successfully.'})
        except Exception as e:
            return JsonResponse({'success': False, 'message': f'Error importing file: {str(e)}'})

    return JsonResponse({'success': False, 'message': 'Invalid request'})


@user_passes_test(is_admin)
def export_programs_template(request):
    headers = [
        'code', 'name', 'mode', 'category',
        'section', 'type', 'skill', 'genre', 'language', 'concept_note', 'program_duration',
        'event_duration', 'count',
        'group_count', 'is_quiz', 'date',
        'start_time', 'end_time',
        'min_participants', 'max_participants', 'max_entries_per_house', 'total_rounds'
    ]

    dataset = tablib.Dataset(headers=headers)

    response = HttpResponse(
        dataset.export('xlsx'),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename="program_import_template.xlsx"'
    return response


@login_required
def export_programs_csv(request):
    """
    Exports all programs in CSV format.
    """
    groups = request.user.groups.values_list('name', flat=True)
    if not (request.user.is_superuser or request.user.is_staff or 'Admin' in groups or 'Manager' in groups):
        messages.error(request, "Unauthorized")
        return redirect('dashboard')
        
    setting = get_active_fest_for_user(request)
    programs = Program.objects.all().select_related('category', 'fest')
    if setting:
        programs = programs.filter(fest=setting)
    programs = programs.order_by('code', 'id')
    
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="programs.csv"'
    
    writer = csv.writer(response)
    headers = [
        'Code', 'Name', 'Mode', 'Category', 'Section', 'Type',
        'Skill', 'Genre', 'Language', 'Concept Note', 'Date', 'Start Time', 'End Time',
        'Count', 'Group Count'
    ]
    writer.writerow(headers)
    
    for p in programs:
        date_str = p.date.strftime('%Y-%m-%d') if p.date else ''
        start_time_str = p.start_time.strftime('%H:%M') if p.start_time else ''
        end_time_str = p.end_time.strftime('%H:%M') if p.end_time else ''
        cat_name = p.category.name if p.category else ''
        
        row = [
            p.code or '',
            p.name or '',
            p.mode or '',
            cat_name,
            p.section or '',
            p.type or '',
            p.skill or '',
            p.genre or '',
            p.language or '',
            p.concept_note or '',
            date_str,
            start_time_str,
            end_time_str,
            p.count or '1',
            p.group_count if p.group_count is not None else 1
        ]
        writer.writerow(row)
        
    return response


@login_required
def import_programs_csv(request):
    """
    Bulk updates or creates Programs from an uploaded CSV file.
    """
    groups = request.user.groups.values_list('name', flat=True)
    if not (request.user.is_superuser or request.user.is_staff or 'Admin' in groups or 'Manager' in groups):
        messages.error(request, "Unauthorized")
        return redirect('dashboard')
        
    if request.method == 'POST' and request.FILES.get('csv_file'):
        csv_file = request.FILES['csv_file']
        if not csv_file.name.endswith('.csv'):
            messages.error(request, "Please upload a valid .csv file.")
            return redirect('program')
            
        try:
            decoded_file = csv_file.read().decode('utf-8-sig').splitlines()
            reader = csv.reader(decoded_file)
            headers = [h.strip() for h in next(reader, [])]
            
            if not headers:
                messages.error(request, "Empty CSV file.")
                return redirect('program')
                
            norm_headers = {h.lower().replace('_', ' ').replace('-', ' ').strip(): idx for idx, h in enumerate(headers)}
            
            code_idx = norm_headers.get('code')
            if code_idx is None:
                messages.error(request, "Invalid CSV format. Missing required 'Code' column.")
                return redirect('program')
                
            name_idx = norm_headers.get('name')
            mode_idx = norm_headers.get('mode')
            cat_idx = norm_headers.get('category')
            sec_idx = norm_headers.get('section')
            type_idx = norm_headers.get('type')
            skill_idx = norm_headers.get('skill')
            genre_idx = norm_headers.get('genre')
            lang_idx = norm_headers.get('language')
            concept_note_idx = norm_headers.get('concept note') if 'concept note' in norm_headers else norm_headers.get('concept_note')
            date_idx = norm_headers.get('date')
            start_time_idx = norm_headers.get('start time')
            end_time_idx = norm_headers.get('end time')
            count_idx = norm_headers.get('count')
            group_count_idx = norm_headers.get('group count')
            
            setting = get_active_fest_for_user(request)
            created_count = 0
            updated_count = 0
            
            for row in reader:
                if not row or len(row) <= code_idx:
                    continue
                code_val = row[code_idx].strip()
                if not code_val:
                    continue
                    
                # Handle Category ForeignKey
                category_obj = None
                if cat_idx is not None and len(row) > cat_idx:
                    cat_name = row[cat_idx].strip()
                    if cat_name:
                        category_obj, _ = Category.objects.get_or_create(
                            name=cat_name,
                            defaults={'fest': setting} if setting else {}
                        )
                        
                # Parse Date
                date_obj = None
                if date_idx is not None and len(row) > date_idx:
                    date_val = row[date_idx].strip()
                    if date_val:
                        for fmt in ('%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y', '%Y/%m/%d'):
                            try:
                                date_obj = datetime.strptime(date_val, fmt).date()
                                break
                            except (ValueError, TypeError):
                                pass
                                
                # Parse Start Time
                start_time_obj = None
                if start_time_idx is not None and len(row) > start_time_idx:
                    st_val = row[start_time_idx].strip()
                    if st_val:
                        for fmt in ('%H:%M', '%H:%M:%S', '%I:%M %p', '%I:%M%p'):
                            try:
                                start_time_obj = datetime.strptime(st_val, fmt).time()
                                break
                            except (ValueError, TypeError):
                                pass
                                
                # Parse End Time
                end_time_obj = None
                if end_time_idx is not None and len(row) > end_time_idx:
                    et_val = row[end_time_idx].strip()
                    if et_val:
                        for fmt in ('%H:%M', '%H:%M:%S', '%I:%M %p', '%I:%M%p'):
                            try:
                                end_time_obj = datetime.strptime(et_val, fmt).time()
                                break
                            except (ValueError, TypeError):
                                pass
                                
                # Group count & Count
                group_count = 1
                if group_count_idx is not None and len(row) > group_count_idx:
                    gc_val = row[group_count_idx].strip()
                    if gc_val.isdigit():
                        group_count = max(1, int(gc_val))
                        
                count_val = '1'
                if count_idx is not None and len(row) > count_idx:
                    c_val = row[count_idx].strip()
                    if c_val:
                        count_val = c_val

                defaults = {
                    'name': row[name_idx].strip() if name_idx is not None and len(row) > name_idx else '',
                    'mode': row[mode_idx].strip() if mode_idx is not None and len(row) > mode_idx else None,
                    'category': category_obj,
                    'section': row[sec_idx].strip() if sec_idx is not None and len(row) > sec_idx else None,
                    'type': row[type_idx].strip() if type_idx is not None and len(row) > type_idx else None,
                    'skill': row[skill_idx].strip() if skill_idx is not None and len(row) > skill_idx else None,
                    'genre': row[genre_idx].strip() if genre_idx is not None and len(row) > genre_idx else None,
                    'language': row[lang_idx].strip() if lang_idx is not None and len(row) > lang_idx else None,
                    'concept_note': row[concept_note_idx].strip() if concept_note_idx is not None and len(row) > concept_note_idx else None,
                    'date': date_obj,
                    'start_time': start_time_obj,
                    'end_time': end_time_obj,
                    'count': count_val,
                    'group_count': group_count,
                }
                if setting:
                    defaults['fest'] = setting
                    
                lookup = {'code': code_val}
                if setting:
                    lookup['fest'] = setting
                    
                prog, created = Program.objects.update_or_create(
                    defaults=defaults,
                    **lookup
                )
                if created:
                    created_count += 1
                else:
                    updated_count += 1
                    
            messages.success(request, f"Successfully processed {created_count + updated_count} programs ({created_count} created, {updated_count} updated).")
        except Exception as e:
            messages.error(request, f"Error processing CSV: {str(e)}")
            
        return redirect('program')
        
    messages.error(request, "No CSV file provided.")
    return redirect('program')


from datetime import timedelta

def check_active_bid_status(setting=None):
    if setting is None:
        setting = Fest.objects.filter(is_active_fest=True).first()
    if not setting:
        return None
    
    # Process any expired live auction states
    now = timezone.now()
    expired_states = LiveAuctionState.objects.filter(is_active=True, expires_at__isnull=False, expires_at__lte=now)
    for state in expired_states:
        student = state.student
        winner = state.current_highest_bidder
        if winner:
            try:
                # Get the winner's house name
                house_name = winner.username
                student_profile = LeaderProfile.objects.filter(user=winner, fest=setting).first() if setting else LeaderProfile.objects.filter(user=winner).first()
                if student_profile and student_profile.house:
                    house_name = student_profile.house
                
                student.house = house_name
                student.assigned_by = winner
                student.assigned_at = timezone.now()
                student.amount = state.current_highest_amount
                student.save()
                
                # Deduct winning leader's budget
                leader_student = LeaderProfile.objects.filter(user=winner, fest=setting).first() if setting else LeaderProfile.objects.filter(user=winner).first()
                if leader_student and leader_student.amount is not None:
                    leader_student.amount -= state.current_highest_amount
                    leader_student.save()
            except Exception as e:
                print("Error finalizing active bid:", e)
        
        # Mark inactive
        state.is_active = False
        state.save()
        
    if expired_states.exists():
        trigger_auction_update()
        
    return setting

@user_passes_test(is_leader)
def assign_student(request):
    if request.method == "POST":
        student_id = request.POST.get("student_id")
        try:
            s = Student.objects.get(id=student_id)
            
            try:
                setting = get_active_fest_for_user(request)
                setting = check_active_bid_status(setting)
                bidding_mode = setting.bidding_mode if setting else False
                auction_active = setting.auction_active if setting else False
            except Exception as e:
                print("Error fetching setting:", e)
                setting = None
                bidding_mode = False
                auction_active = False

            if not auction_active:
                return JsonResponse({'success': False, 'error': 'Auction is currently paused/inactive.'})

            if bidding_mode:
                bid = request.POST.get('bid')
                if bid is None:
                    return JsonResponse({'success': False, 'error': 'Bid amount required.'})
                
                try:
                    bid_val = int(bid)
                except ValueError:
                    return JsonResponse({'success': False, 'error': 'Invalid bid amount.'})

                leader_student = LeaderProfile.objects.filter(user=request.user, fest=setting).first()
                leader_budget = leader_student.amount if (leader_student and leader_student.amount is not None) else 0

                if bid_val > leader_budget:
                    return JsonResponse({'success': False, 'error': f'Insufficient budget! You only have {leader_budget} rs left.'})

                # Bidding reserve budget restriction
                house_name = request.user.username
                if leader_student and leader_student.house:
                    house_name = leader_student.house

                assigned_count = Student.objects.filter(house=house_name).count()
                avg_biddable_count = setting.avg_biddable_count if (setting and setting.avg_biddable_count is not None) else 3
                min_bid_amount = setting.min_bid_amount if (setting and setting.min_bid_amount is not None) else 1000

                required_reserve = max(0, avg_biddable_count - 1 - assigned_count) * min_bid_amount
                if leader_budget - bid_val < required_reserve:
                    return JsonResponse({
                        'success': False,
                        'error': f'Bid rejected! You must keep a reserve of at least {required_reserve} rs for subsequent drafts (Remaining: {leader_budget - bid_val} rs, Required reserve: {required_reserve} rs).'
                    })

                # Find if there is any active live auction state
                active_state = LiveAuctionState.objects.filter(is_active=True).first()
                if active_state:
                    # An active auction is running
                    if active_state.student != s:
                        return JsonResponse({'success': False, 'error': f'Bidding is currently in progress for {active_state.student.name}.'})
                    
                    # Same student - must be higher bid
                    if bid_val <= active_state.current_highest_amount:
                        return JsonResponse({'success': False, 'error': f'Bid must be higher than the current bid of {active_state.current_highest_amount} rs.'})
                    
                    # Update active bid
                    active_state.current_highest_amount = bid_val
                    active_state.current_highest_bidder = request.user
                    active_state.expires_at = timezone.now() + timedelta(seconds=setting.bid_confirmation_duration)
                    active_state.save()
                else:
                    # Start a new active auction
                    if s.house:
                        return JsonResponse({'success': False, 'error': 'Student is already assigned to a house.'})
                    
                    if bid_val < setting.min_bid_amount:
                        return JsonResponse({'success': False, 'error': f'Bid must be at least the minimum bid of {setting.min_bid_amount} rs.'})

                    active_state, _ = LiveAuctionState.objects.get_or_create(student=s)
                    active_state.current_highest_amount = bid_val
                    active_state.current_highest_bidder = request.user
                    active_state.expires_at = timezone.now() + timedelta(seconds=setting.bid_confirmation_duration)
                    active_state.is_active = True
                    active_state.save()

                # Always create a BidLog entry upon every successful bid
                BidLog.objects.create(
                    student=s,
                    leader=request.user,
                    amount=bid_val
                )

                trigger_auction_update()
                return JsonResponse({'success': True})
            
            else:
                # Bidding mode off
                if setting and setting.selection_round_active:
                    leaders = get_ordered_leaders(setting)
                    if not leaders:
                        return JsonResponse({'success': False, 'error': 'No leaders found.'})
                    N = len(leaders)
                    leader_idx = ((setting.current_round - 1) + setting.current_turn_step) % N
                    current_leader = leaders[leader_idx]
                    if request.user != current_leader:
                        return JsonResponse({'success': False, 'error': "It is not your turn to select."})

                if not s.house:
                    house_name = request.user.username
                    student_profile = LeaderProfile.objects.filter(user=request.user, fest=setting).first() if setting else LeaderProfile.objects.filter(user=request.user).first()
                    if student_profile and student_profile.house:
                        house_name = student_profile.house
                    s.house = house_name
                    s.assigned_by = request.user
                    s.assigned_at = timezone.now()
                    s.save()

                    # Advance turn
                    if setting and setting.selection_round_active:
                        leaders = get_ordered_leaders(setting)
                        N = len(leaders)
                        setting.current_turn_step += 1
                        if setting.current_turn_step >= N:
                            setting.current_turn_step = 0
                            setting.current_round += 1
                        setting.save()

                    trigger_auction_update()
                    return JsonResponse({'success': True})
                else:
                    return JsonResponse({'success': False, 'error': 'Already assigned.'})

        except Student.DoesNotExist:
            return JsonResponse({'success': False, 'error': 'Student not found.'})
    return JsonResponse({'success': False, 'error': 'Invalid request'})

def get_unassigned_students(request):
    try:
        setting = get_active_fest_for_user(request)
        setting = check_active_bid_status(setting)
        selected_grade = setting.selected_grade
        bidding_mode = setting.bidding_mode
        auction_active = setting.auction_active
        min_bid_amount = setting.min_bid_amount
        bid_confirmation_duration = setting.bid_confirmation_duration if setting else 10
        selection_round_active = setting.selection_round_active
        current_round = setting.current_round
        current_turn_step = setting.current_turn_step
    except:
        setting = None
        selected_grade = 'U1'
        bidding_mode = False
        auction_active = False
        min_bid_amount = 1000
        bid_confirmation_duration = 10
        selection_round_active = False
        current_round = 1
        current_turn_step = 0

    if not auction_active:
        students = Student.objects.none()
    elif selected_grade == 'All':
        students = Student.objects.filter(Q(house__isnull=True) | Q(house=''))
    else:
        students = Student.objects.filter(Q(house__isnull=True) | Q(house=''), grade=selected_grade)
        
    students = students.filter(get_role_access_filter(request.user, setting))

    response = render(request, 'partials/student_list.html', {'student': students, 'auction_active': auction_active})
    response['X-Bidding-Mode'] = 'true' if bidding_mode else 'false'
    response['X-Auction-Active'] = 'true' if auction_active else 'false'
    response['X-Min-Bid-Amount'] = str(min_bid_amount)
    response['X-Bid-Confirmation-Duration'] = str(bid_confirmation_duration)

    current_leader_id = ""
    current_leader_name = ""
    is_my_turn = "false"
    
    if selection_round_active and not bidding_mode:
        leaders = get_ordered_leaders(setting)
        if leaders:
            N = len(leaders)
            leader_idx = ((current_round - 1) + current_turn_step) % N
            current_leader = leaders[leader_idx]
            current_leader_id = str(current_leader.id)
            current_leader_name = current_leader.username
            leader_profile = LeaderProfile.objects.filter(user=current_leader, fest=setting).first() if setting else LeaderProfile.objects.filter(user=current_leader).first()
            if leader_profile and leader_profile.house:
                current_leader_name = leader_profile.house
            elif current_leader.first_name:
                current_leader_name = current_leader.first_name
            is_my_turn = "true" if request.user == current_leader else "false"

    response['X-Selection-Round-Active'] = 'true' if selection_round_active else 'false'
    response['X-Current-Round'] = str(current_round)
    response['X-Current-Turn-Leader-Id'] = current_leader_id
    response['X-Current-Turn-Leader-Name'] = current_leader_name
    response['X-Is-My-Turn'] = is_my_turn

    try:
        setting = get_active_fest_for_user(request)
        leader_student = LeaderProfile.objects.filter(user=request.user, fest=setting).first() if setting else LeaderProfile.objects.filter(user=request.user).first()
        leader_amount = leader_student.amount if (leader_student and leader_student.amount is not None) else 0
    except:
        leader_amount = 0
    response['X-Leader-Amount'] = str(leader_amount)

    active_state = LiveAuctionState.objects.filter(is_active=True).first()
    if auction_active and bidding_mode and active_state:
        response['X-Active-Bid-Student-Id'] = str(active_state.student.id)
        response['X-Active-Bid-Student-Name'] = active_state.student.name
        response['X-Active-Bid-Amount'] = str(active_state.current_highest_amount)
        response['X-Active-Bid-Leader-Id'] = str(active_state.current_highest_bidder.id if active_state.current_highest_bidder else '')
        
        if active_state.expires_at:
            delta = active_state.expires_at - timezone.now()
            time_left = max(0, delta.total_seconds())
            response['X-Active-Bid-Time-Left'] = f"{time_left:.1f}"
        else:
            response['X-Active-Bid-Time-Left'] = "0"
            
        winner_user = active_state.current_highest_bidder
        winner_house = "Unknown"
        if winner_user:
            winner_house = winner_user.first_name if winner_user.first_name else winner_user.username
            setting = get_active_fest_for_user(request)
            winner_profile = LeaderProfile.objects.filter(user=winner_user, fest=setting).first() if setting else LeaderProfile.objects.filter(user=winner_user).first()
            if winner_profile and winner_profile.house:
                winner_house = winner_profile.house
        response['X-Active-Bid-Winner-House'] = winner_house

    return response

def grouped_students_partial(request):
    try:
        setting = get_active_fest_for_user(request)
        setting = check_active_bid_status(setting)
        bidding_mode = setting.bidding_mode
        auction_active = setting.auction_active
        bid_confirmation_duration = setting.bid_confirmation_duration if setting else 10
    except:
        setting = None
        bidding_mode = False
        auction_active = False
        bid_confirmation_duration = 10

    if setting:
        leaders = User.objects.filter(groups__name='Leader', leader_profiles__fest=setting).distinct()
    else:
        leaders = User.objects.none()
    grouped = {}

    for leader in leaders:
        house_name = leader.first_name if leader.first_name else leader.username
        student_profile = LeaderProfile.objects.filter(user=leader, fest=setting).first() if setting else LeaderProfile.objects.filter(user=leader).first()
        
        q_filter = Q(assigned_by=leader) | Q(house=leader.username)
        if student_profile and student_profile.house:
            house_name = student_profile.house
            q_filter |= Q(house=student_profile.house)
            
        grouped[house_name] = Student.objects.filter(q_filter).order_by('-assigned_at', 'id')
    
    context = {
        'grouped_students': grouped,
    }

    response = render(request, 'partials/houses.html', context)
    response['X-Bidding-Mode'] = 'true' if bidding_mode else 'false'
    response['X-Auction-Active'] = 'true' if auction_active else 'false'
    response['X-Bid-Confirmation-Duration'] = str(bid_confirmation_duration)

    active_state = LiveAuctionState.objects.filter(is_active=True).first()
    if auction_active and bidding_mode and active_state:
        response['X-Active-Bid-Student-Id'] = str(active_state.student.id)
        response['X-Active-Bid-Student-Name'] = active_state.student.name
        response['X-Active-Bid-Amount'] = str(active_state.current_highest_amount)
        response['X-Active-Bid-Leader-Id'] = str(active_state.current_highest_bidder.id if active_state.current_highest_bidder else '')
        
        if active_state.expires_at:
            delta = active_state.expires_at - timezone.now()
            time_left = max(0, delta.total_seconds())
            response['X-Active-Bid-Time-Left'] = f"{time_left:.1f}"
        else:
            response['X-Active-Bid-Time-Left'] = "0"
            
        winner_user = active_state.current_highest_bidder
        winner_house = "Unknown"
        if winner_user:
            winner_house = winner_user.first_name if winner_user.first_name else winner_user.username
            winner_profile = LeaderProfile.objects.filter(user=winner_user, fest=setting).first() if setting else LeaderProfile.objects.filter(user=winner_user).first()
            if winner_profile and winner_profile.house:
                winner_house = winner_profile.house
        response['X-Active-Bid-Winner-House'] = winner_house

    return response

@user_passes_test(is_leader)
def skip_turn(request):
    if request.method == "POST":
        try:
            setting = get_active_fest_for_user(request)
        except Fest.DoesNotExist:
            setting = None
        if not setting or not setting.selection_round_active or setting.bidding_mode:
            return JsonResponse({'success': False, 'error': 'Round-robin selection mode is not active.'})
        
        leaders = get_ordered_leaders(setting)
        if not leaders:
            return JsonResponse({'success': False, 'error': 'No leaders found.'})
        
        N = len(leaders)
        leader_idx = ((setting.current_round - 1) + setting.current_turn_step) % N
        current_leader = leaders[leader_idx]
        
        if request.user != current_leader:
            return JsonResponse({'success': False, 'error': 'It is not your turn.'})
        
        # Advance turn
        setting.current_turn_step += 1
        if setting.current_turn_step >= N:
            setting.current_turn_step = 0
            setting.current_round += 1
        setting.save()
        
        return JsonResponse({'success': True})
    return JsonResponse({'success': False, 'error': 'Invalid request method'})

@user_passes_test(is_admin)
def clear_house_assignments(request):
    if request.method == "POST":
        # Restore budgets to leaders
        assigned_students = Student.objects.filter(house__isnull=False).exclude(house='')
        setting = get_active_fest_for_user(request)
        for student in assigned_students:
            if student.amount and student.assigned_by:
                leader_student = LeaderProfile.objects.filter(user=student.assigned_by, fest=setting).first() if setting else LeaderProfile.objects.filter(user=student.assigned_by).first()
                if leader_student and leader_student.amount is not None:
                    leader_student.amount += student.amount
                    leader_student.save()
        
        # Clear assignments and bid amounts
        Student.objects.update(house=None, amount=None, assigned_by=None, assigned_at=None)
        
        # Clear bidding states and logs
        LiveAuctionState.objects.all().delete()
        BidLog.objects.all().delete()
        
        return JsonResponse({'success': True})
    return JsonResponse({'success': False, 'error': 'Invalid request method'})

@user_passes_test(is_admin)
def delete_participant(request, user_id):
    if request.method == 'POST':  # allow GET if using a direct link
        try:
            bach = Student.objects.get(id=user_id)
            bach.delete()
            # return JsonResponse({'success': True, 'message': f'User {user_id} deleted successfully.'})
            # Or redirect if using in HTML
            return redirect('participants')
        except Student.DoesNotExist:
            return JsonResponse({'success': False, 'message': 'User not found.'})
    return JsonResponse({'success': False, 'message': 'Invalid request'})


@user_passes_test(is_admin)
def delete_multiple_participants(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            student_ids = data.get('ids', [])
            students = Student.objects.filter(id__in=student_ids)
            count = students.count()
            students.delete()
            messages.success(request, f'Selected {count} participants deleted successfully.')
            return JsonResponse({'success': True, 'message': f'{count} participants deleted.'})
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)})
    return JsonResponse({'success': False, 'message': 'Invalid request method.'})



def export_students_excel(request):
    # Create workbook and sheet
    wb = Workbook()
    ws = wb.active
    ws.title = "Students"

    # Header row
    ws.append(['Adno', 'Name', 'Father', 'Locality', 'State', 'Village', 'Grade', 'House', 'Point', 'Bidded Amount'])

    # Data rows
    for student in Student.objects.all():
        ws.append([
            student.adno,
            student.name,
            student.father,
            student.locality,
            student.state,
            student.village,
            student.grade,
            student.house,
            student.point,
            student.amount
        ])

    # Prepare response
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = 'attachment; filename=students.xlsx'

    wb.save(response)
    return response

# You can also move these to settings.py
MAX_SINGLE_PROGRAMS = 7
MAX_GROUP_PROGRAMS = 5


def assign_students(request):
    is_manager = request.user.groups.filter(name='Manager').exists() and not request.user.is_superuser
    is_controller = request.user.groups.filter(name='Controller').exists() and not request.user.is_superuser
    is_admin = request.user.is_superuser or request.user.is_staff or is_manager or is_controller
    is_leader_user = is_leader(request.user)

    if not (is_admin or is_leader_user):
        messages.error(request, "Access denied.")
        return redirect("dashboard")

    setting = get_active_fest_for_user(request)

    fest_filter = get_fest_filter(request, setting)
    ctrl_filter = get_role_access_filter(request.user, setting)

    # Fetch distinct houses to allow admin selection
    student_qs = Student.objects.filter(fest_filter).filter(ctrl_filter)
    all_houses = sorted(list(student_qs.exclude(house__isnull=True).exclude(house="").values_list("house", flat=True).distinct()))

    # Determine current house and fetch students
    house_name = None
    if is_admin:
        house_name = request.GET.get("house")
        if not house_name and all_houses:
            house_name = all_houses[0]
        house_students = student_qs.filter(house=house_name) if house_name else Student.objects.none()
    else:
        # It's a leader. Get their house.
        student_profile = LeaderProfile.objects.filter(user=request.user, fest=setting).first() if setting else LeaderProfile.objects.filter(user=request.user).first()
        house_name = request.user.first_name if request.user.first_name else request.user.username
        
        q_filter = Q(assigned_by=request.user) | Q(house=request.user.username)
        if student_profile and student_profile.house:
            house_name = student_profile.house
            q_filter |= Q(house=student_profile.house)
            
        house_students = student_qs.filter(q_filter)

    # Get categories present in this house's students
    categories = sorted(list(house_students.exclude(category__isnull=True).values_list("category__name", flat=True).distinct()))

    program_qs = Program.objects.filter(fest_filter).filter(ctrl_filter)
    dropdown_categories = list(categories)
    if program_qs.filter(category__name__iexact="all").exists():
        dropdown_categories.append("All")

    selected_category = request.GET.get("category")
    if not selected_category and dropdown_categories:
        selected_category = dropdown_categories[0]

    all_rules_list = list(ParticipationRule.objects.filter(fest_filter).prefetch_related('programs'))
    for student in house_students:
        student.rules = all_rules_list

    def get_program_blocks(programs):
        def normalize_mode(m):
            if not m: return ""
            m = m.upper()
            if m == "NON STAGE" or m == "NON-STAGE" or m == "OFF-STAGE": return "NON_STAGE"
            return m

        def normalize_type(t):
            if not t: return ""
            t = t.upper()
            if t == "INDIVIDUAL" or t == "SINGLE": return "SINGLE"
            return t

        def sort_key(p):
            m_val = 0 if (normalize_mode(p.mode) == "STAGE") else 1
            t_val = 0 if (normalize_type(p.type) == "SINGLE") else 1
            n_val = (p.name or "").lower()
            return (m_val, t_val, n_val)
        
        sorted_programs = sorted(programs, key=sort_key)
        for p in sorted_programs:
            p.team_limit = p.max_entries_per_house if p.max_entries_per_house is not None else (int(p.count) if p.count and p.count.isdigit() else None)
        
        order = [
            ("STAGE", "SINGLE"),
            ("STAGE", "GROUP"),
            ("NON_STAGE", "SINGLE"),
            ("NON_STAGE", "GROUP"),
        ]
        
        styles = {
            ("STAGE", "SINGLE"): {
                "label": "🎭 STAGE - SINGLE",
                "color": "#c084fc",
                "bg": "rgba(192, 132, 252, 0.08)",
            },
            ("STAGE", "GROUP"): {
                "label": "👥 STAGE - GROUP",
                "color": "#818cf8",
                "bg": "rgba(129, 140, 248, 0.08)",
            },
            ("NON_STAGE", "SINGLE"): {
                "label": "📝 NON-STAGE - SINGLE",
                "color": "#fb923c",
                "bg": "rgba(251, 146, 60, 0.08)",
            },
            ("NON_STAGE", "GROUP"): {
                "label": "🤝 NON-STAGE - GROUP",
                "color": "#2dd4bf",
                "bg": "rgba(45, 212, 191, 0.08)",
            },
        }
        
        blocks = []
        for key in order:
            mode_name, type_name = key
            block_programs = [
                p for p in sorted_programs 
                if normalize_mode(p.mode) == mode_name and normalize_type(p.type) == type_name
            ]
            if block_programs:
                style = styles[key]
                blocks.append({
                    "label": style["label"],
                    "color": style["color"],
                    "bg": style["bg"],
                    "colspan": len(block_programs),
                    "programs": block_programs,
                })
        
        other_programs = [
            p for p in sorted_programs
            if not any(
                normalize_mode(p.mode) == m and normalize_type(p.type) == t
                for m, t in order
            )
        ]
        if other_programs:
            blocks.append({
                "label": "⚙️ OTHER PROGRAMS",
                "color": "#94a3b8",
                "bg": "rgba(148, 163, 184, 0.08)",
                "colspan": len(other_programs),
                "programs": other_programs,
            })
            
        return sorted_programs, blocks

    rule_qs = list(ParticipationRule.objects.filter(fest_filter).prefetch_related('programs'))

    grids = []
    # Build grid only for the selected category
    if selected_category:
        if selected_category.upper() == "ALL":
            all_programs_raw = list(program_qs.filter(category__name__iexact="all"))
            if all_programs_raw and house_students.exists():
                sorted_p, blocks = get_program_blocks(all_programs_raw)
                all_students = list(house_students.order_by("name"))
                for s in all_students:
                    s.rules = rule_qs
                grids.append({
                    "category": "All",
                    "students": all_students,
                    "programs": sorted_p,
                    "blocks": blocks,
                })
        else:
            cat_students = list(house_students.filter(category__name=selected_category).order_by("name"))
            cat_programs_raw = list(program_qs.filter(category__name=selected_category))
            if cat_students and cat_programs_raw:
                sorted_p, blocks = get_program_blocks(cat_programs_raw)
                for s in cat_students:
                    s.rules = rule_qs
                grids.append({
                    "category": selected_category,
                    "students": cat_students,
                    "programs": sorted_p,
                    "blocks": blocks,
                })

    try:
        setting = get_active_fest_for_user(request)
    except Fest.DoesNotExist:
        setting = None
    candidate_registration_active = setting.candidate_registration_active

    # Build a dictionary of student assignments: student_id -> dict of {program_id: group_index}
    assignments = {}
    for student in house_students:
        pps = ProgramParticipant.objects.filter(participant=student)
        assignments[student.id] = {pp.program_id: pp.group_index for pp in pps}

    if request.method == "POST":
        is_super_admin = request.user.is_superuser or request.user.is_staff or is_manager
        if not is_super_admin and not candidate_registration_active:
            messages.error(request, "Access denied: Candidate registration is currently closed.")
            return redirect("assign_students")

        # Parse request.POST keys
        to_create = []
        for key, value in request.POST.items():
            if key.startswith("assign_"):
                # Key format: assign_<student_id>_<program_id>
                try:
                    parts = key.split("_")
                    student_id = int(parts[1])
                    program_id = int(parts[2])
                    group_index = int(value) if str(value).isdigit() else 1
                    if group_index > 0:
                        to_create.append(ProgramParticipant(participant_id=student_id, program_id=program_id, group_index=group_index))
                except (ValueError, IndexError):
                    continue

        from django.db import transaction
        from django.core.exceptions import ValidationError
        
        try:
            with transaction.atomic():
                # Clear existing ProgramParticipant records only for students/programs of the selected category
                if selected_category.upper() == "ALL":
                    all_program_ids = list(Program.objects.filter(category__name__iexact="all").values_list("id", flat=True))
                    student_ids = list(house_students.values_list("id", flat=True))
                    ProgramParticipant.objects.filter(participant_id__in=student_ids, program_id__in=all_program_ids).delete()
                else:
                    cat_students = house_students.filter(category__name=selected_category)
                    student_ids = list(cat_students.values_list("id", flat=True))
                    ProgramParticipant.objects.filter(participant_id__in=student_ids).delete()
                
                # Save each one-by-one to run validate_assignment
                from controller.services import validate_assignment
                for pp in to_create:
                    s_inst = Student.objects.get(id=pp.participant_id)
                    p_inst = Program.objects.get(id=pp.program_id)
                    validate_assignment(s_inst, p_inst, house_name)
                    pp.save()
        except ValidationError as e:
            for message in e.messages:
                messages.error(request, message)
            if is_admin:
                return redirect(f"/assign-students/?house={house_name}&category={selected_category}")
            else:
                return redirect(f"/assign-students/?category={selected_category}")

        messages.success(request, f"Assignments for house '{house_name}' (category '{selected_category}') updated successfully.")
        if is_admin:
            return redirect(f"/assign-students/?house={house_name}&category={selected_category}")
        else:
            return redirect(f"/assign-students/?category={selected_category}")

    is_super_admin = request.user.is_superuser or request.user.is_staff or is_manager
    return render(request, "assign_students.html", {
        "grids": grids,
        "is_admin": is_admin,
        "is_super_admin": is_super_admin,
        "all_houses": all_houses,
        "selected_house": house_name,
        "assignments": assignments,
        "candidate_registration_active": candidate_registration_active,
        "dropdown_categories": dropdown_categories,
        "selected_category": selected_category,
    })


@login_required
def assign_student_program_ajax(request):
    """
    AJAX endpoint to assign or unassign a student to/from a program in real-time.
    Runs ParticipationRule validation bounds (validate_assignment) before saving.
    """
    if request.method != "POST":
        return JsonResponse({"status": "error", "message": "Method not allowed"}, status=405)

    is_manager = request.user.groups.filter(name='Manager').exists() and not request.user.is_superuser
    is_controller = request.user.groups.filter(name='Controller').exists() and not request.user.is_superuser
    is_admin = request.user.is_superuser or request.user.is_staff or is_manager or is_controller
    is_leader_user = is_leader(request.user)

    if not (is_admin or is_leader_user):
        return JsonResponse({"status": "error", "message": "Access denied."}, status=403)

    setting = get_active_fest_for_user(request)
    candidate_registration_active = setting.candidate_registration_active if setting else False
    is_super_admin = request.user.is_superuser or request.user.is_staff or is_manager
    if not is_super_admin and not candidate_registration_active:
        return JsonResponse({"status": "error", "message": "Access denied: Candidate registration is currently closed."}, status=403)

    student_id = request.POST.get("student_id")
    program_id = request.POST.get("program_id")
    action = request.POST.get("action", "assign")
    group_index_raw = request.POST.get("group_index", "1")
    try:
        group_index = int(group_index_raw) if str(group_index_raw).isdigit() else 1
    except (ValueError, TypeError):
        group_index = 1

    if not student_id or not program_id:
        return JsonResponse({"status": "error", "message": "Missing student_id or program_id."}, status=400)

    from .services import validate_assignment
    student = get_object_or_404(Student, id=student_id)
    program = get_object_or_404(Program, id=program_id)

    # Determine House for house-scope rules
    house = request.POST.get("house")
    if not house:
        house = student.house or getattr(student, 'display_house_name', '')
    if not house and not is_admin:
        leader_profile = LeaderProfile.objects.filter(user=request.user, fest=setting).first() if setting else LeaderProfile.objects.filter(user=request.user).first()
        if leader_profile and leader_profile.house:
            house = leader_profile.house
        else:
            house = request.user.first_name or request.user.username

    if action == "unassign" or group_index <= 0:
        ProgramParticipant.objects.filter(participant=student, program=program).delete()
        return JsonResponse({
            "status": "success",
            "action": "unassigned",
            "student_id": student.id,
            "program_id": program.id,
            "message": f"{student.name} unassigned from {program.name}"
        })

    # Registration creation / validation
    try:
        validate_assignment(student, program, house)
        pp, created = ProgramParticipant.objects.get_or_create(
            participant=student,
            program=program,
            defaults={'group_index': group_index}
        )
        if not created:
            pp.group_index = group_index
            pp.save()

        return JsonResponse({
            "status": "success",
            "action": "assigned",
            "student_id": student.id,
            "program_id": program.id,
            "group_index": group_index,
            "message": f"{student.name} successfully assigned to {program.name}!"
        })
    except ValidationError as e:
        msg = e.messages[0] if hasattr(e, 'messages') and e.messages else str(e)
        return JsonResponse({"status": "error", "message": msg}, status=400)
    except Exception as e:
        return JsonResponse({"status": "error", "message": str(e)}, status=400)

# --- Judging Module ---
def get_program_schedule_info(program):
    import datetime
    schedule = program.schedules.filter(is_hidden=False).exclude(date__isnull=True).exclude(start_time__isnull=True).first()
    date_val = None
    start_val = None
    end_val = None
    
    if schedule:
        date_val = schedule.date
        start_val = schedule.start_time
        end_val = schedule.end_time
    elif program.date and program.start_time:
        date_val = program.date
        start_val = program.start_time
        end_val = program.end_time
        
    unix_time = None
    time_display = "Not Scheduled"
    
    if date_val and start_val:
        dt = datetime.datetime.combine(date_val, start_val)
        unix_time = int(dt.timestamp())
        start_str = start_val.strftime("%I:%M %p").lstrip('0')
        if end_val:
            end_str = end_val.strftime("%I:%M %p").lstrip('0')
            time_display = f"{date_val.strftime('%b %d')}, {start_str} - {end_str}"
        else:
            time_display = f"{date_val.strftime('%b %d')}, {start_str}"
    elif date_val:
        time_display = f"{date_val.strftime('%b %d')}"
        
    return {
        'date': date_val,
        'start_time': start_val,
        'end_time': end_val,
        'unix_time': unix_time,
        'time_display': time_display
    }

@login_required
def judging(request):
    groups = request.user.groups.values_list('name', flat=True)
    setting = get_active_fest_for_user(request)
    
    context = {
        'groups': groups,
        'fest': setting,
    }

    if 'Admin' in groups or 'Manager' in groups:
        # Fetch all programs for active fest
        programs = list(Program.objects.filter(get_fest_filter(request, setting)).select_related('category').prefetch_related('schedules', 'program_judges__judge').order_by('code', 'name'))
        teachers = User.objects.filter(groups__name='Teacher').order_by('first_name', 'username')
        
        programs_assigned_count = 0
        categories_set = set()
        
        for p in programs:
            # Filter assigned judges for active fest
            assigned_judges_qs = [pj.judge for pj in p.program_judges.all() if pj.fest_id == (setting.id if setting else None)]
            p.assigned_judges_list = assigned_judges_qs
            if assigned_judges_qs:
                programs_assigned_count += 1
                
            sched_info = get_program_schedule_info(p)
            p.unix_time = sched_info['unix_time']
            p.time_display = sched_info['time_display']
            if p.category:
                categories_set.add(p.category)
                
        total_programs = len(programs)
        programs_pending = total_programs - programs_assigned_count
        total_judges = teachers.count()
        
        context['programs'] = programs
        context['teachers'] = teachers
        context['categories'] = sorted(list(categories_set), key=lambda c: c.name)
        context['total_programs'] = total_programs
        context['programs_assigned'] = programs_assigned_count
        context['programs_pending'] = programs_pending
        context['total_judges'] = total_judges
        return render(request, 'judging.html', context)
        
    elif 'Teacher' in groups:
        # Fetch programs assigned to this teacher
        assigned_programs = Program.objects.filter(program_judges__judge=request.user, program_judges__fest=setting).select_related('category')
        context['assigned_programs'] = assigned_programs
        return render(request, 'judging.html', context)
        
    else:
        messages.error(request, "You do not have permission to view this page.")
        return redirect('dashboard')

@login_required
def get_available_judges(request, program_id):
    import datetime
    groups = request.user.groups.values_list('name', flat=True)
    if not ('Admin' in groups or 'Manager' in groups):
        return JsonResponse({'status': 'error', 'message': 'Unauthorized'}, status=403)
        
    setting = get_active_fest_for_user(request)
    program = get_object_or_404(Program, id=program_id)
    
    target_sched = get_program_schedule_info(program)
    target_date = target_sched['date']
    target_start = target_sched['start_time']
    target_end = target_sched['end_time']
    
    if target_date and target_start and not target_end:
        try:
            dur = int(program.event_duration or program.program_duration or 60)
        except (ValueError, TypeError):
            dur = 60
        target_dt = datetime.datetime.combine(target_date, target_start) + datetime.timedelta(minutes=dur)
        target_end = target_dt.time()
        
    current_judge_ids = set(ProgramJudge.objects.filter(program=program, fest=setting).values_list('judge_id', flat=True))
    teachers = User.objects.filter(groups__name='Teacher').order_by('first_name', 'username')
    judges_data = []
    
    for t in teachers:
        name_str = f"{t.first_name} {t.last_name}".strip() if t.first_name else t.username
        is_assigned = t.id in current_judge_ids
        is_conflict = False
        conflict_reason = ""
        
        if not is_assigned and target_date and target_start and target_end:
            # Check other programs assigned to this teacher
            other_pjs = ProgramJudge.objects.filter(judge=t, fest=setting).exclude(program=program).select_related('program').prefetch_related('program__schedules')
            for opj in other_pjs:
                other_p = opj.program
                other_sched = get_program_schedule_info(other_p)
                o_date = other_sched['date']
                o_start = other_sched['start_time']
                o_end = other_sched['end_time']
                
                if o_date and o_start and not o_end:
                    try:
                        dur = int(other_p.event_duration or other_p.program_duration or 60)
                    except (ValueError, TypeError):
                        dur = 60
                    o_dt = datetime.datetime.combine(o_date, o_start) + datetime.timedelta(minutes=dur)
                    o_end = o_dt.time()
                    
                if o_date == target_date and o_start and o_end:
                    if target_start < o_end and o_start < target_end:
                        is_conflict = True
                        s_str = o_start.strftime("%I:%M %p").lstrip('0')
                        e_str = o_end.strftime("%I:%M %p").lstrip('0')
                        conflict_reason = f"Busy: {other_p.name} ({s_str} - {e_str})"
                        break
                        
        profile = getattr(t, 'judge_profile', None)
        if not profile:
            profile, _ = JudgeProfile.objects.get_or_create(user=t, defaults={'max_programs': 5})
        t_max = profile.max_programs if profile else 5
        assigned_count = ProgramJudge.objects.filter(judge=t, fest=setting, program__isnull=False).count()
        
        if not is_assigned and assigned_count >= t_max and not is_conflict:
            is_conflict = True
            conflict_reason = f"Max capacity ({assigned_count}/{t_max})"

        judges_data.append({
            'id': t.id,
            'name': name_str,
            'username': t.username,
            'max_programs': t_max,
            'assigned_count': assigned_count,
            'is_assigned': is_assigned,
            'is_conflict': is_conflict,
            'conflict_reason': conflict_reason
        })
        
    return JsonResponse({'status': 'success', 'judges': judges_data})

@login_required
def toggle_judge_assignment(request, program_id, teacher_id, action):
    groups = request.user.groups.values_list('name', flat=True)
    if not ('Admin' in groups or 'Manager' in groups):
        return JsonResponse({'status': 'error', 'message': 'Unauthorized'}, status=403)
        
    setting = get_active_fest_for_user(request)
    program = get_object_or_404(Program, id=program_id)
    teacher = get_object_or_404(User, id=teacher_id)
    
    action = action.lower().strip()
    if action == 'add':
        ProgramJudge.objects.get_or_create(
            program=program,
            judge=teacher,
            fest=setting
        )
    elif action == 'remove':
        ProgramJudge.objects.filter(program=program, judge=teacher, fest=setting).delete()
    else:
        return JsonResponse({'status': 'error', 'message': f'Invalid action: {action}'}, status=400)
        
    teacher_name = f"{teacher.first_name} {teacher.last_name}".strip() if teacher.first_name else teacher.username
    return JsonResponse({
        'status': 'success',
        'program_id': program_id,
        'teacher_id': teacher_id,
        'action': action,
        'teacher_name': teacher_name
    })

@login_required
def auto_assign_judges_view(request):
    """
    Triggers the intelligent Auto-Assign algorithm to assign judges to programs.
    """
    groups = request.user.groups.values_list('name', flat=True)
    if not (request.user.is_superuser or request.user.is_staff or 'Admin' in groups or 'Manager' in groups):
        return JsonResponse({'status': 'error', 'message': 'Unauthorized'}, status=403)
        
    if request.method == 'POST':
        setting = get_active_fest_for_user(request)
        target_judges_raw = request.POST.get('target_judges', '3')
        try:
            target_judges = max(1, int(target_judges_raw))
        except (ValueError, TypeError):
            target_judges = 3

        from .services import run_auto_assigner
        summary = run_auto_assigner(fest=setting, target_judges=target_judges)
        return JsonResponse({'status': 'success', 'summary': summary})
        
    return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

@login_required
def judge_directory(request):
    groups = request.user.groups.values_list('name', flat=True)
    if not (request.user.is_superuser or request.user.is_staff or 'Admin' in groups or 'Manager' in groups):
        messages.error(request, "Unauthorized")
        return redirect('dashboard')
        
    setting = get_active_fest_for_user(request)
    options = list(PriorityOption.objects.filter(Q(fest=setting) | Q(fest__isnull=True)).order_by('option_type', 'name'))
    
    context = {
        'groups': groups,
        'fest': setting,
        'priority_options': options,
        'total_judges': User.objects.filter(groups__name='Teacher').count(),
    }
    return render(request, 'judge_directory.html', context)


@login_required
def api_get_judges_matrix(request):
    """
    Asynchronous JSON API for the Judge Priority Matrix.
    """
    groups = request.user.groups.values_list('name', flat=True)
    if not (request.user.is_superuser or request.user.is_staff or 'Admin' in groups or 'Manager' in groups):
        return JsonResponse({'status': 'error', 'message': 'Unauthorized'}, status=403)
        
    setting = get_active_fest_for_user(request)
    options = list(PriorityOption.objects.filter(Q(fest=setting) | Q(fest__isnull=True)).order_by('option_type', 'name'))
    judges = User.objects.filter(groups__name='Teacher').select_related('judge_profile').order_by('first_name', 'username')
    
    priorities = JudgePriority.objects.filter(judge__in=judges, option__in=options)
    priority_map = {(p.judge_id, p.option_id): p.priority for p in priorities}
    
    options_data = [{
        'id': opt.id,
        'name': opt.name,
        'option_type': opt.option_type,
    } for opt in options]
    
    matrix_data = []
    for judge in judges:
        if not hasattr(judge, 'judge_profile') or judge.judge_profile is None:
            profile, _ = JudgeProfile.objects.get_or_create(user=judge, defaults={'max_programs': 5})
            judge.judge_profile = profile
            
        full_name = judge.get_full_name().strip() or judge.username
        initial = (judge.first_name[:1] or judge.username[:1] or 'J').upper()
        
        cells = []
        for opt in options:
            cells.append({
                'option_id': opt.id,
                'value': priority_map.get((judge.id, opt.id), 0)
            })
            
        matrix_data.append({
            'judge_id': judge.id,
            'username': judge.username,
            'name': full_name,
            'initial': initial,
            'max_programs': judge.judge_profile.max_programs or 5,
            'cells': cells,
        })
        
    return JsonResponse({
        'status': 'success',
        'options': options_data,
        'matrix_rows': matrix_data,
        'total_judges': len(matrix_data),
    })

@login_required
def export_judge_matrix_csv(request):
    """
    Exports the Judge Priority Matrix to a CSV file.
    """
    groups = request.user.groups.values_list('name', flat=True)
    if not (request.user.is_superuser or request.user.is_staff or 'Admin' in groups or 'Manager' in groups):
        messages.error(request, "Unauthorized")
        return redirect('dashboard')
        
    setting = get_active_fest_for_user(request)
    options = list(PriorityOption.objects.filter(Q(fest=setting) | Q(fest__isnull=True)).order_by('option_type', 'name'))
    judges = User.objects.filter(groups__name='Teacher').select_related('judge_profile').order_by('first_name', 'username')
    
    priorities = JudgePriority.objects.filter(judge__in=judges, option__in=options)
    priority_map = {(p.judge_id, p.option_id): p.priority for p in priorities}
    
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="judge_priority_matrix.csv"'
    
    writer = csv.writer(response)
    header = ['Username', 'Judge Name', 'Max Programs'] + [opt.name for opt in options]
    writer.writerow(header)
    
    for judge in judges:
        max_p = judge.judge_profile.max_programs if hasattr(judge, 'judge_profile') and judge.judge_profile else 5
        row = [
            judge.username,
            judge.get_full_name() or judge.username,
            max_p
        ]
        for opt in options:
            val = priority_map.get((judge.id, opt.id), 0)
            row.append(val)
        writer.writerow(row)
        
    return response

@login_required
def import_judge_matrix_csv(request):
    """
    Imports and bulk-updates the Judge Priority Matrix from a CSV file.
    """
    groups = request.user.groups.values_list('name', flat=True)
    if not (request.user.is_superuser or request.user.is_staff or 'Admin' in groups or 'Manager' in groups):
        messages.error(request, "Unauthorized")
        return redirect('dashboard')
        
    if request.method == 'POST' and request.FILES.get('csv_file'):
        csv_file = request.FILES['csv_file']
        if not csv_file.name.endswith('.csv'):
            messages.error(request, "Please upload a valid .csv file.")
            return redirect('judge_directory')
            
        try:
            decoded_file = csv_file.read().decode('utf-8-sig').splitlines()
            reader = csv.reader(decoded_file)
            headers = [h.strip() for h in next(reader, [])]
            
            if len(headers) < 3 or 'Username' not in headers:
                messages.error(request, "Invalid CSV format. Missing required 'Username' column.")
                return redirect('judge_directory')
                
            setting = get_active_fest_for_user(request)
            username_idx = headers.index('Username')
            max_prog_idx = headers.index('Max Programs') if 'Max Programs' in headers else -1
            
            # Map remaining column headers to PriorityOptions
            opt_column_indices = {}
            for idx, col_name in enumerate(headers):
                if col_name in ['Username', 'Judge Name', 'Max Programs'] or not col_name:
                    continue
                opt, _ = PriorityOption.objects.get_or_create(
                    fest=setting,
                    name=col_name,
                    defaults={'option_type': 'General'}
                )
                opt_column_indices[idx] = opt
                
            updated_count = 0
            for row in reader:
                if not row or len(row) <= username_idx:
                    continue
                uname = row[username_idx].strip()
                if not uname:
                    continue
                    
                judge = User.objects.filter(username=uname).first()
                if not judge:
                    continue
                    
                # Update Max Programs
                if max_prog_idx != -1 and len(row) > max_prog_idx:
                    max_val = row[max_prog_idx].strip()
                    if max_val.isdigit():
                        JudgeProfile.objects.update_or_create(
                            user=judge,
                            defaults={'max_programs': max(1, int(max_val))}
                        )
                        
                # Update Priorities
                for col_idx, option in opt_column_indices.items():
                    if col_idx < len(row):
                        val_str = row[col_idx].strip()
                        priority_val = int(val_str) if val_str.isdigit() else 0
                        JudgePriority.objects.update_or_create(
                            judge=judge,
                            option=option,
                            defaults={'priority': priority_val}
                        )
                updated_count += 1
                
            messages.success(request, f"Successfully imported Priority Matrix for {updated_count} judges.")
        except Exception as e:
            messages.error(request, f"Error processing CSV: {str(e)}")
            
        return redirect('judge_directory')
    messages.error(request, "No CSV file provided.")
    return redirect('judge_directory')

@login_required
def update_judge_max_programs(request):
    groups = request.user.groups.values_list('name', flat=True)
    if not (request.user.is_superuser or request.user.is_staff or 'Admin' in groups or 'Manager' in groups):
        return JsonResponse({'status': 'error', 'message': 'Unauthorized'}, status=403)
        
    if request.method == 'POST':
        judge_id = request.POST.get('judge_id')
        max_programs_val = request.POST.get('max_programs', '5')
        try:
            max_programs = max(1, int(max_programs_val))
        except (ValueError, TypeError):
            max_programs = 5

        judge = get_object_or_404(User, id=judge_id)
        profile, _ = JudgeProfile.objects.update_or_create(
            user=judge,
            defaults={'max_programs': max_programs}
        )
        return JsonResponse({
            'status': 'success',
            'judge_id': judge.id,
            'max_programs': profile.max_programs
        })
    return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

@login_required
def update_judge_priority(request):
    groups = request.user.groups.values_list('name', flat=True)
    if not (request.user.is_superuser or request.user.is_staff or 'Admin' in groups or 'Manager' in groups):
        return JsonResponse({'status': 'error', 'message': 'Unauthorized'}, status=403)
        
    if request.method == 'POST':
        judge_id = request.POST.get('judge_id')
        option_id = request.POST.get('option_id')
        priority_val = request.POST.get('priority', '0')
        try:
            priority = max(0, int(priority_val))
        except (ValueError, TypeError):
            priority = 0

        judge = get_object_or_404(User, id=judge_id)
        option = get_object_or_404(PriorityOption, id=option_id)
        
        jp, _ = JudgePriority.objects.update_or_create(
            judge=judge,
            option=option,
            defaults={'priority': priority}
        )
        return JsonResponse({
            'status': 'success',
            'judge_id': judge.id,
            'option_id': option.id,
            'priority': jp.priority
        })
    return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

@login_required
def add_priority_option(request):
    groups = request.user.groups.values_list('name', flat=True)
    if not (request.user.is_superuser or request.user.is_staff or 'Admin' in groups or 'Manager' in groups):
        return JsonResponse({'status': 'error', 'message': 'Unauthorized'}, status=403)
        
    if request.method == 'POST':
        setting = get_active_fest_for_user(request)
        name = request.POST.get('name', '').strip()
        option_type = request.POST.get('option_type', 'Language').strip()

        if not name:
            messages.error(request, "Option name cannot be empty.")
            return redirect('judge_directory')

        option, created = PriorityOption.objects.get_or_create(
            fest=setting,
            name=name,
            option_type=option_type
        )
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({'status': 'success', 'option_id': option.id, 'name': option.name, 'type': option.option_type})
        
        messages.success(request, f"Added option '{name}' ({option_type}).")
        return redirect('judge_directory')
    return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

@login_required
def delete_priority_option(request, option_id):
    groups = request.user.groups.values_list('name', flat=True)
    if not (request.user.is_superuser or request.user.is_staff or 'Admin' in groups or 'Manager' in groups):
        return JsonResponse({'status': 'error', 'message': 'Unauthorized'}, status=403)
        
    if request.method == 'POST':
        setting = get_active_fest_for_user(request)
        option = get_object_or_404(PriorityOption, id=option_id)
        name = option.name
        option.delete()
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({'status': 'success', 'message': f"Deleted {name}"})
        messages.success(request, f"Deleted option '{name}'.")
        return redirect('judge_directory')
    return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

@login_required
def assign_judges(request, program_id):
    groups = request.user.groups.values_list('name', flat=True)
    if not ('Admin' in groups or 'Manager' in groups):
        return JsonResponse({'status': 'error', 'message': 'Unauthorized'}, status=403)
        
    if request.method == 'POST':
        setting = get_active_fest_for_user(request)
        program = get_object_or_404(Program, id=program_id)
        teacher_ids = request.POST.getlist('teachers[]')
        
        # Clear existing judges for this program in this fest
        ProgramJudge.objects.filter(program=program, fest=setting).delete()
        
        # Add new judges
        for tid in teacher_ids:
            teacher = get_object_or_404(User, id=tid)
            ProgramJudge.objects.create(program=program, judge=teacher, fest=setting)
            
        messages.success(request, f"Judges updated for {program.name}.")
        return redirect('judging')
    
    return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

@login_required
def judge_program(request, program_id):
    groups = request.user.groups.values_list('name', flat=True)
    if 'Teacher' not in groups:
        messages.error(request, "Unauthorized")
        return redirect('dashboard')
        
    setting = get_active_fest_for_user(request)
    program = get_object_or_404(Program, id=program_id)
    
    # Check if teacher is assigned to this program
    if not ProgramJudge.objects.filter(program=program, judge=request.user, fest=setting).exists():
        messages.error(request, "You are not assigned to judge this program.")
        return redirect('judging')
        
    participants = ProgramParticipant.objects.filter(program=program).select_related('participant')
    marks_records = Score.objects.filter(registration__program=program, judge=request.user, fest=setting)
    
    marks_map = {}
    for mark in marks_records:
        marks_map[mark.registration.participant_id] = {
            'score': mark.marks,
            'remarks': mark.remarks
        }
        
    context = {
        'groups': groups,
        'fest': setting,
        'program': program,
        'participants': participants,
        'marks_map': marks_map
    }
    return render(request, 'judge_program.html', context)

@login_required
def submit_marks(request, program_id):
    groups = request.user.groups.values_list('name', flat=True)
    if 'Teacher' not in groups:
        return JsonResponse({'status': 'error', 'message': 'Unauthorized'}, status=403)
        
    if request.method == 'POST':
        setting = get_active_fest_for_user(request)
        program = get_object_or_404(Program, id=program_id)
        
        if not ProgramJudge.objects.filter(program=program, judge=request.user, fest=setting).exists():
            return JsonResponse({'status': 'error', 'message': 'Unauthorized'}, status=403)
            
        participants = ProgramParticipant.objects.filter(program=program)
        
        for pp in participants:
            score_val = request.POST.get(f'score_{pp.participant.id}')
            remarks_val = request.POST.get(f'remarks_{pp.participant.id}', '')
            
            if score_val:
                try:
                    score = float(score_val)
                    Score.objects.update_or_create(
                        registration=pp,
                        judge=request.user,
                        defaults={
                            'fest': setting,
                            'marks': score,
                            'remarks': remarks_val
                        }
                    )
                except ValueError:
                    pass # ignore invalid scores
                    
        messages.success(request, f"Marks for {program.name} submitted successfully.")
        return redirect('judge_program', program_id=program.id)
        
    return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)


@login_required
def judge_programs_view(request):
    """
    Mobile-first Live Scoring Portal for Judges.
    Renders assigned programs with concept notes, participants (registrations),
    and pre-filled scores given by the logged-in judge with strict fest isolation.
    """
    setting = get_active_fest_for_user(request)
    groups = request.user.groups.values_list('name', flat=True)

    if not (request.user.is_superuser or request.user.is_staff or 'Teacher' in groups or 'Admin' in groups or 'Manager' in groups):
        messages.error(request, "Unauthorized: Access is restricted to judges.")
        return redirect('dashboard')

    # Fetch programs strictly assigned for active fest
    if request.user.is_superuser or 'Admin' in groups:
        programs_qs = Program.objects.filter(get_fest_filter(request, setting))
    else:
        programs_qs = Program.objects.filter(
            program_judges__judge=request.user
        )
        if setting:
            programs_qs = programs_qs.filter(fest=setting, program_judges__fest=setting)

    programs = list(
        programs_qs.distinct()
        .select_related('category')
        .prefetch_related(
            Prefetch(
                'program_participants',
                queryset=ProgramParticipant.objects.select_related('participant', 'program').order_by('group_index', 'participant__name'),
                to_attr='prefetched_registrations'
            )
        )
        .order_by('date', 'start_time', 'code', 'name')
    )

    # Fetch all scores given by request.user for the active fest
    all_reg_ids = [reg.id for p in programs for reg in getattr(p, 'prefetched_registrations', [])]
    scores_map = {}
    if all_reg_ids:
        scores = Score.objects.filter(registration_id__in=all_reg_ids, judge=request.user)
        if setting:
            scores = scores.filter(Q(fest=setting) | Q(fest__isnull=True))
        for s in scores:
            scores_map[s.registration_id] = {
                'marks': s.marks,
                'remarks': s.remarks or ''
            }

    # Attach existing_score & existing_remarks to each registration
    for p in programs:
        scored_count = 0
        regs = getattr(p, 'prefetched_registrations', [])
        for reg in regs:
            score_entry = scores_map.get(reg.id)
            if score_entry:
                reg.existing_score = score_entry['marks']
                reg.existing_remarks = score_entry['remarks']
                scored_count += 1
            else:
                reg.existing_score = None
                reg.existing_remarks = ''
        p.scored_participants_count = scored_count
        p.total_participants_count = len(regs)

    context = {
        'fest': setting,
        'groups': groups,
        'programs': programs,
        'total_programs': len(programs),
    }
    return render(request, 'judge_programs.html', context)


@login_required
def save_judge_score(request):
    """
    AJAX Live Auto-Save Endpoint for Judge Scoring.
    Validates fest scoping, program assignment, marks limit, and stores remarks & fest.
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    import json
    from decimal import Decimal, InvalidOperation

    registration_id = request.POST.get('registration_id')
    marks_raw = request.POST.get('marks')
    remarks_val = request.POST.get('remarks', '').strip()

    if not registration_id and request.body:
        try:
            body = json.loads(request.body)
            registration_id = body.get('registration_id')
            marks_raw = body.get('marks')
            if 'remarks' in body:
                remarks_val = str(body.get('remarks', '')).strip()
        except (json.JSONDecodeError, ValueError):
            pass

    if not registration_id or marks_raw is None or str(marks_raw).strip() == '':
        return JsonResponse({'status': 'error', 'message': 'Missing registration_id or marks.'}, status=400)

    try:
        marks = Decimal(str(marks_raw).strip())
        if marks < 0:
            return JsonResponse({'status': 'error', 'message': 'Marks cannot be negative.'}, status=400)
    except (InvalidOperation, ValueError, TypeError):
        return JsonResponse({'status': 'error', 'message': 'Invalid marks value.'}, status=400)

    try:
        registration = ProgramParticipant.objects.select_related('program').get(id=registration_id)
    except ProgramParticipant.DoesNotExist:
        return JsonResponse({'status': 'error', 'message': 'Registration not found.'}, status=404)

    program = registration.program
    if not program:
        return JsonResponse({'status': 'error', 'message': 'Registration has no associated program.'}, status=400)

    setting = get_active_fest_for_user(request)

    # Security check: Validate user is assigned judge or admin/staff
    is_assigned = ProgramJudge.objects.filter(program=program, judge=request.user).exists()
    if not (is_assigned or request.user.is_superuser or request.user.is_staff):
        return JsonResponse({'status': 'error', 'message': 'Unauthorized: You are not assigned to judge this program.'}, status=403)

    # Validate maximum marks limit
    max_allowed = Decimal(str(program.max_marks or 100))
    if marks > max_allowed:
        return JsonResponse({
            'status': 'error',
            'message': f'Score ({marks}) exceeds maximum marks ({max_allowed}) for {program.name}.'
        }, status=400)

    # Save to Score with fest and remarks
    fest_to_save = program.fest or setting
    score_obj, created = Score.objects.update_or_create(
        registration=registration,
        judge=request.user,
        defaults={
            'fest': fest_to_save,
            'marks': marks,
            'remarks': remarks_val
        }
    )

    return JsonResponse({
        'status': 'success',
        'registration_id': registration.id,
        'marks': str(score_obj.marks),
        'remarks': score_obj.remarks or ''
    })


@login_required
@user_passes_test(is_admin_or_controller)
def results_dashboard_view(request):
    """
    Global Results Dashboard: Lists all programs in the active fest,
    annotates result status (Published, Draft, Pending), score counts,
    provides House Scoreboard with predictive draft point calculations,
    and enables bulk publishing of draft results.
    """
    groups = request.user.groups.values_list('name', flat=True)
    if not (request.user.is_superuser or request.user.is_staff or 'Admin' in groups or 'Manager' in groups or 'Controller' in groups or 'Teacher' in groups or 'Leader' in groups):
        messages.error(request, "Unauthorized: Access restricted.")
        return redirect('dashboard')

    import json
    from collections import defaultdict
    from django.utils.text import slugify

    setting = get_active_fest_for_user(request)
    fest_filter = get_fest_filter(request, setting)

    # 1. Calculate Current House Published Scores
    published_results = Result.objects.filter(
        program__fest=setting,
        is_published=True
    ).select_related('registration__participant')

    house_published_points = defaultdict(float)
    for r in published_results:
        if r.registration and r.registration.participant and r.registration.participant.house:
            h_name = r.registration.participant.house.strip()
            if h_name:
                house_published_points[h_name] += float(r.house_points or 0)

    # Gather all unique houses for fest
    fest_student_houses = set(Student.objects.filter(fest=setting).exclude(house__isnull=True).exclude(house='').values_list('house', flat=True))
    fest_leader_houses = set(LeaderProfile.objects.filter(fest=setting).exclude(house__isnull=True).exclude(house='').values_list('house', flat=True))
    all_house_names = sorted(list(fest_student_houses | fest_leader_houses | set(house_published_points.keys())))

    houses = []
    house_id_map = {}
    for idx, h_name in enumerate(all_house_names):
        safe_id = slugify(h_name) or f"house_{idx}"
        house_id_map[h_name] = safe_id
        current_pts = house_published_points.get(h_name, 0.0)
        formatted_pts = int(current_pts) if current_pts.is_integer() else round(current_pts, 2)
        houses.append({
            'id': safe_id,
            'key': h_name,
            'name': h_name,
            'current_points': formatted_pts,
        })

    # Sort scoreboard by current points descending
    houses.sort(key=lambda h: h['current_points'], reverse=True)

    # 2. Fetch Programs and compute Draft Projections
    programs = list(Program.objects.filter(fest_filter).select_related('category').prefetch_related(
        'program_participants__scores',
        'program_participants__participant',
        'results__registration__participant'
    ).order_by('code', 'name'))

    for p in programs:
        results_list = list(p.results.all())
        published_results_for_p = [r for r in results_list if r.is_published]
        draft_results_for_p = [r for r in results_list if not r.is_published]

        if published_results_for_p:
            p.result_status = "Published"
            p.status_color = "#10b981"
            p.status_bg = "rgba(16, 185, 129, 0.15)"
        elif results_list:
            p.result_status = "Draft"
            p.status_color = "#f59e0b"
            p.status_bg = "rgba(245, 158, 11, 0.15)"
        else:
            p.result_status = "Pending"
            p.status_color = "#94a3b8"
            p.status_bg = "rgba(148, 163, 184, 0.15)"

        # Calculate house projections for draft results
        projections = {}
        for r in draft_results_for_p:
            pts = float(r.house_points or 0)
            if pts > 0 and r.registration and r.registration.participant:
                student = r.registration.participant
                h_name = (student.house or '').strip()
                if h_name:
                    h_id = str(house_id_map.get(h_name, slugify(h_name) or h_name))
                    projections[h_id] = projections.get(h_id, 0) + pts

        final_proj = {}
        for hid, pts in projections.items():
            final_proj[hid] = int(pts) if pts.is_integer() else round(pts, 2)

        p.house_projections = final_proj
        p.house_projections_json = json.dumps(final_proj)

        participants = list(p.program_participants.all())
        p.total_participants = len(participants)
        p.scored_participants = sum(1 for reg in participants if reg.scores.exists())
        p.has_scores = (p.scored_participants > 0)

    total_count = len(programs)
    published_count = sum(1 for p in programs if p.result_status == "Published")
    draft_count = sum(1 for p in programs if p.result_status == "Draft")
    pending_count = sum(1 for p in programs if p.result_status == "Pending")
    categories = Category.objects.filter(fest=setting) if setting else Category.objects.all()

    context = {
        'fest': setting,
        'groups': groups,
        'programs': programs,
        'houses': houses,
        'categories': categories,
        'total_count': total_count,
        'published_count': published_count,
        'draft_count': draft_count,
        'pending_count': pending_count,
    }
    return render(request, 'results_dashboard.html', context)


@csrf_exempt
@login_required
def api_bulk_publish_results(request):
    """
    AJAX endpoint to bulk publish Draft results for selected programs.
    Updates Result records with is_published=True and ensures points are saved.
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    groups = request.user.groups.values_list('name', flat=True)
    if not (request.user.is_superuser or request.user.is_staff or 'Admin' in groups or 'Manager' in groups or 'Controller' in groups):
        return JsonResponse({'status': 'error', 'message': 'Unauthorized: Administrator access required.'}, status=403)

    import json
    program_ids = []

    if request.body:
        try:
            body = json.loads(request.body)
            if isinstance(body, dict):
                program_ids = body.get('program_ids', [])
            elif isinstance(body, list):
                program_ids = body
        except (json.JSONDecodeError, ValueError):
            pass

    if not program_ids:
        raw_ids = request.POST.getlist('program_ids[]') or request.POST.get('program_ids')
        if isinstance(raw_ids, str):
            program_ids = [int(x.strip()) for x in raw_ids.split(',') if x.strip().isdigit()]
        elif isinstance(raw_ids, list):
            program_ids = [int(x) for x in raw_ids if str(x).isdigit()]

    if not program_ids:
        return JsonResponse({'status': 'error', 'message': 'No program IDs provided for bulk publishing.'}, status=400)

    setting = get_active_fest_for_user(request)
    programs = list(Program.objects.filter(id__in=program_ids, fest=setting) if setting else Program.objects.filter(id__in=program_ids))
    if not programs:
        return JsonResponse({'status': 'error', 'message': 'No matching programs found.'}, status=404)

    from .models import Result
    from .services import calculate_and_save_points

    draft_results = list(Result.objects.filter(program__in=programs, is_published=False).select_related('registration', 'program'))

    for r in draft_results:
        calculate_and_save_points(r)
        r.is_published = True
        r.save()

    return JsonResponse({
        'status': 'success',
        'published_count': len(draft_results),
        'published_programs': len(programs),
        'published_results': len(draft_results),
        'message': f'Successfully published results for {len(programs)} program(s) ({len(draft_results)} participant results).'
    })


api_bulk_publish = api_bulk_publish_results



@login_required
def api_global_auto_result(request):
    """
    AJAX endpoint to auto-generate Draft results for all pending programs with judge scores.
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    groups = request.user.groups.values_list('name', flat=True)
    if not (request.user.is_superuser or request.user.is_staff or 'Admin' in groups or 'Manager' in groups):
        return JsonResponse({'status': 'error', 'message': 'Unauthorized: Admin access required.'}, status=403)

    setting = get_active_fest_for_user(request)
    from .services import auto_generate_pending_results_for_fest
    res_data = auto_generate_pending_results_for_fest(fest=setting)
    return JsonResponse(res_data)


@login_required
def program_result_editor_view(request, program_id):
    """
    Detailed Program Result Editor: View individual judge marks, edit ranks/grades,
    and save draft or publish results.
    """
    groups = request.user.groups.values_list('name', flat=True)
    if not (request.user.is_superuser or request.user.is_staff or 'Admin' in groups or 'Manager' in groups or 'Controller' in groups):
        messages.error(request, "Unauthorized: Access restricted to administrators.")
        return redirect('dashboard')

    setting = get_active_fest_for_user(request)
    program = get_object_or_404(Program.objects.select_related('category', 'fest'), id=program_id)

    registrations = list(ProgramParticipant.objects.filter(
        program=program
    ).select_related('participant', 'result').prefetch_related('scores__judge').order_by('group_index', 'participant__name'))

    for reg in registrations:
        scores_list = [s for s in reg.scores.all() if (not setting or s.fest_id == setting.id or s.fest_id is None)]
        reg.judge_scores_detail = [
            {
                'judge_name': (s.judge.first_name or s.judge.username),
                'username': s.judge.username,
                'marks': str(s.marks),
                'remarks': s.remarks or ''
            }
            for s in scores_list
        ]
        if scores_list:
            reg.total_judge_score = sum(s.marks for s in scores_list)
            reg.avg_judge_score = round(reg.total_judge_score / len(scores_list), 2)
            reg.judge_count = len(scores_list)
        else:
            reg.total_judge_score = None
            reg.avg_judge_score = None
            reg.judge_count = 0

    grade_rules = GradeRule.objects.filter(fest=program.fest or setting).order_by('-min_percentage')
    point_schemas = PointSchema.objects.filter(fest=program.fest or setting)

    # Check overall status
    results_list = [r.result for r in registrations if hasattr(r, 'result') and r.result]
    if any(r.is_published for r in results_list):
        overall_status = "Published"
    elif results_list:
        overall_status = "Draft"
    else:
        overall_status = "Pending"

    context = {
        'fest': setting,
        'groups': groups,
        'program': program,
        'registrations': registrations,
        'grade_rules': grade_rules,
        'overall_status': overall_status,
    }

    if request.GET.get('modal') == '1' or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return render(request, 'program_result_editor_partial.html', context)
    return render(request, 'program_result_editor.html', context)

# Alias for backward compatibility
manage_results_view = program_result_editor_view


@login_required
def api_save_program_result(request, program_id):
    """
    AJAX endpoint to save Draft results or Publish results officially.
    Accepts JSON with publish boolean and list of positions/grades.
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    groups = request.user.groups.values_list('name', flat=True)
    if not (request.user.is_superuser or request.user.is_staff or 'Admin' in groups or 'Manager' in groups):
        return JsonResponse({'status': 'error', 'message': 'Unauthorized'}, status=403)

    program = get_object_or_404(Program.objects.select_related('fest'), id=program_id)

    import json
    results_data = []
    publish_flag = False

    publish_flag = True

    if request.body:
        try:
            body = json.loads(request.body)
            if isinstance(body, dict):
                results_data = body.get('results', [])
                if 'publish' in body:
                    publish_flag = bool(body.get('publish'))
            elif isinstance(body, list):
                results_data = body
        except (json.JSONDecodeError, ValueError):
            pass

    if not results_data:
        raw_json = request.POST.get('results_json')
        if 'publish' in request.POST:
            publish_flag = request.POST.get('publish') in ['true', 'True', '1', True]
        if raw_json:
            try:
                results_data = json.loads(raw_json)
            except (json.JSONDecodeError, ValueError):
                pass

    if not isinstance(results_data, list):
        return JsonResponse({'status': 'error', 'message': 'Invalid results payload. Expected a list.'}, status=400)

    from .services import calculate_and_save_points
    saved_count = 0

    for item in results_data:
        reg_id = item.get('registration_id')
        if not reg_id:
            continue

        try:
            registration = ProgramParticipant.objects.get(id=reg_id, program=program)
        except ProgramParticipant.DoesNotExist:
            continue

        pos_raw = item.get('position')
        grade_raw = item.get('grade')

        position = None
        if pos_raw is not None and str(pos_raw).strip() != '':
            try:
                position = int(pos_raw)
            except (ValueError, TypeError):
                position = None

        grade = str(grade_raw).strip().upper() if grade_raw else None

        result_obj, created = Result.objects.update_or_create(
            program=program,
            registration=registration,
            defaults={
                'position': position,
                'grade': grade,
                'is_published': publish_flag
            }
        )

        calculate_and_save_points(result_obj)
        saved_count += 1

    action_text = "published" if publish_flag else "saved as draft"
    return JsonResponse({
        'status': 'success',
        'message': f'Results {action_text} successfully for {saved_count} participant(s).',
        'is_published': publish_flag,
        'saved_count': saved_count
    })

# Alias for backward compatibility
api_publish_results = api_save_program_result


def public_results_view(request):
    """
    Public/Student view: Displays ONLY published results (is_published=True).
    Unpublished draft results are strictly filtered out.
    """
    setting = get_active_fest_for_user(request)

    if setting:
        published_results = Result.objects.filter(
            program__fest=setting,
            is_published=True
        )
    else:
        published_results = Result.objects.filter(is_published=True)

    published_results = published_results.select_related('program', 'registration__participant', 'program__category').order_by('program__code', 'position')

    context = {
        'fest': setting,
        'results': published_results,
    }
    return render(request, 'public_results.html', context)


@login_required
@user_passes_test(is_admin)
def score_rules(request):
    fest = get_active_fest_for_user(request)
    grade_rules = GradeRule.objects.filter(fest=fest)
    point_schemas = PointSchema.objects.filter(fest=fest)
    return render(request, 'settings_templates/score_rules.html', {
        'active_settings_tab': 'score_rules',
        'fest_setting': fest,
        'grade_rules': grade_rules,
        'point_schemas': point_schemas,
        'fest': fest
    })

@login_required
@user_passes_test(is_admin)
def add_grade_rule(request):
    fest = get_active_fest_for_user(request)
    if request.method == 'POST':
        form = GradeRuleForm(request.POST)
        if form.is_valid():
            rule = form.save(commit=False)
            rule.fest = fest
            rule.save()
            messages.success(request, 'Grade Rule added successfully!')
            return redirect('score_rules')
    else:
        form = GradeRuleForm()
    return render(request, 'settings_templates/score_rules.html', {
        'active_settings_tab': 'score_rules',
        'fest_setting': fest,
        'form': form,
        'title': 'Add Grade Rule',
        'is_form': True
    })

@login_required
@user_passes_test(is_admin)
def edit_grade_rule(request, rule_id):
    fest = get_active_fest_for_user(request)
    rule = get_object_or_404(GradeRule, id=rule_id, fest=fest)
    if request.method == 'POST':
        form = GradeRuleForm(request.POST, instance=rule)
        if form.is_valid():
            form.save()
            messages.success(request, 'Grade Rule updated successfully!')
            return redirect('score_rules')
    else:
        form = GradeRuleForm(instance=rule)
    return render(request, 'settings_templates/score_rules.html', {
        'active_settings_tab': 'score_rules',
        'fest_setting': fest,
        'form': form,
        'title': 'Edit Grade Rule',
        'is_form': True
    })

@login_required
@user_passes_test(is_admin)
def delete_grade_rule(request, rule_id):
    if request.method == 'POST':
        fest = get_active_fest_for_user(request)
        rule = get_object_or_404(GradeRule, id=rule_id, fest=fest)
        rule.delete()
        messages.success(request, 'Grade Rule deleted successfully!')
    return redirect('score_rules')

@login_required
@user_passes_test(is_admin)
def add_point_schema(request):
    fest = get_active_fest_for_user(request)
    if request.method == 'POST':
        form = PointSchemaForm(request.POST)
        if form.is_valid():
            schema = form.save(commit=False)
            schema.fest = fest
            schema.save()
            messages.success(request, 'Point Schema added successfully!')
            return redirect('score_rules')
    else:
        form = PointSchemaForm()
    return render(request, 'settings_templates/score_rules.html', {
        'active_settings_tab': 'score_rules',
        'fest_setting': fest,
        'form': form,
        'title': 'Add Point Schema',
        'is_form': True
    })

@login_required
@user_passes_test(is_admin)
def edit_point_schema(request, schema_id):
    fest = get_active_fest_for_user(request)
    schema = get_object_or_404(PointSchema, id=schema_id, fest=fest)
    if request.method == 'POST':
        form = PointSchemaForm(request.POST, instance=schema)
        if form.is_valid():
            form.save()
            messages.success(request, 'Point Schema updated successfully!')
            return redirect('score_rules')
    else:
        form = PointSchemaForm(instance=schema)
    return render(request, 'settings_templates/score_rules.html', {
        'active_settings_tab': 'score_rules',
        'fest_setting': fest,
        'form': form,
        'title': 'Edit Point Schema',
        'is_form': True
    })

@login_required
@user_passes_test(is_admin)
def delete_point_schema(request, schema_id):
    if request.method == 'POST':
        fest = get_active_fest_for_user(request)
        schema = get_object_or_404(PointSchema, id=schema_id, fest=fest)
        schema.delete()
        messages.success(request, 'Point Schema deleted successfully!')
    return redirect('score_rules')

@login_required
def dashboard(request):
    groups = request.user.groups.values_list('name', flat=True)
    fest = get_active_fest_for_user(request)
    
    context = {
        'groups': groups,
        'fest': fest,
        'title': 'Dashboard',
    }
    
    if fest:
        fest_filter = get_fest_filter(request, fest)
        context['total_students'] = Student.objects.filter(fest_filter).count()
        context['total_programs'] = Program.objects.filter(fest_filter).count()
        context['total_participants'] = ProgramParticipant.objects.filter(program__fest=fest).count()
        
        # Calculate options to participate per category
        category_stats = []
        categories = Category.objects.filter(fest=fest)
        programs = Program.objects.filter(fest_filter)
        
        for cat in categories:
            cat_programs = programs.filter(category=cat)
            stage = 0
            non_stage = 0
            individual = 0
            group = 0
            
            for p in cat_programs:
                try:
                    base_count = int(p.count) if p.count and p.count.strip().isdigit() else 0
                except ValueError:
                    base_count = 0
                    
                is_group = p.type and p.type.strip().upper() == 'GROUP'
                
                if is_group:
                    g_count = p.group_count if p.group_count else 0
                    slots = base_count * g_count
                    group += slots
                else:
                    slots = base_count
                    individual += slots
                    
                if p.mode and p.mode.strip().upper() == 'STAGE':
                    stage += slots
                elif p.mode and p.mode.strip().upper() == 'NON_STAGE':
                    non_stage += slots
                    
            if stage > 0 or non_stage > 0 or individual > 0 or group > 0:
                category_stats.append({
                    'name': cat.name,
                    'stage': stage,
                    'non_stage': non_stage,
                    'individual': individual,
                    'group': group,
                    'total': individual + group
                })
        
        context['category_stats'] = category_stats
    
    return render(request, 'dashboard_home.html', context)

@login_required
def schedule_programs(request):
    groups = request.user.groups.values_list('name', flat=True)
    if 'Admin' not in groups and 'Manager' not in groups:
        return redirect('dashboard')
        
    setting = get_active_fest_for_user(request)
    if not setting:
        messages.error(request, "No active fest found.")
        return redirect('dashboard')
        
    all_venues = list(Venue.objects.filter(fest=setting))
    venues_param = request.GET.get('venues')
    if venues_param:
        selected_venue_ids = [int(v.strip()) for v in venues_param.split(',') if v.strip().isdigit()]
        venues = [v for v in all_venues if v.id in selected_venue_ids]
    else:
        selected_venue_ids = [v.id for v in all_venues]
        venues = all_venues
    
    # Fast approach to create missing ProgramSchedules based on total_rounds
    programs = Program.objects.filter(get_fest_filter(request, setting))
    for p in programs:
        existing_rounds = ProgramSchedule.objects.filter(program=p).values_list('round', flat=True)
        rounds_needed = p.total_rounds if p.total_rounds else 1
        for r in range(1, rounds_needed + 1):
            if r not in existing_rounds:
                ProgramSchedule.objects.create(program=p, round=r)
                
    # Fetch schedules
    schedules = ProgramSchedule.objects.filter(program__in=programs, is_hidden=False).select_related('program__category', 'venue')
    
    from .models import FestTimeline
    all_timelines = list(FestTimeline.objects.filter(fest=setting).prefetch_related('breaks').order_by('date'))
    all_fest_dates = [tl.date.strftime('%Y-%m-%d') for tl in all_timelines]

    dates_param = request.GET.get('dates')
    if dates_param:
        selected_dates = [d.strip() for d in dates_param.split(',') if d.strip()]
        timelines_qs = [tl for tl in all_timelines if tl.date.strftime('%Y-%m-%d') in selected_dates]
    else:
        selected_dates = all_fest_dates
        timelines_qs = all_timelines
    
    import json
    timelines_data = []
    fest_dates = []
    for tl in timelines_qs:
        date_str = tl.date.strftime('%Y-%m-%d')
        fest_dates.append(date_str)
        breaks = []
        for brk in tl.breaks.all():
            breaks.append({
                'name': brk.name,
                'start_time': brk.start_time.strftime('%H:%M'),
                'end_time': brk.end_time.strftime('%H:%M')
            })
        timelines_data.append({
            'date': date_str,
            'start_time': tl.start_time.strftime('%H:%M'),
            'end_time': tl.end_time.strftime('%H:%M'),
            'breaks': breaks
        })
    timelines_json = json.dumps(timelines_data)

    modes = programs.values_list('mode', flat=True).distinct()
    modes = sorted([m for m in modes if m])

    context = {
        'setting': setting,
        'all_venues': all_venues,
        'selected_venue_ids': selected_venue_ids,
        'venues': venues,
        'all_fest_dates': all_fest_dates,
        'selected_dates': selected_dates,
        'fest_dates': fest_dates,
        'schedules': schedules,
        'timelines_json': timelines_json,
        'modes': modes,
        'groups': groups
    }
    return render(request, 'schedule.html', context)


def schedule_print_view(request):
    """
    Schedule Export Center - Classic Print Engine:
    Dynamically groups scheduled programs by Venue, Category, or Date.
    Accepts GET parameter ?group_by= ('venue', 'category', 'date', default: 'venue').
    """
    setting = get_active_fest_for_user(request)
    if not setting:
        messages.error(request, "No active fest found.")
        return redirect('dashboard')

    group_by = request.GET.get('group_by', 'venue').lower()
    if group_by not in ['venue', 'category', 'date']:
        group_by = 'venue'

    # Fetch programs tied to fest that are scheduled (date, start_time, venue assigned and not hidden)
    schedules_qs = ProgramSchedule.objects.filter(
        program__fest=setting,
        is_hidden=False,
        date__isnull=False,
        start_time__isnull=False,
        venue__isnull=False
    ).select_related('program__category', 'venue')

    # Apply strict sorting based on grouping to enable groupby
    if group_by == 'venue':
        schedules_qs = schedules_qs.order_by('venue__name', 'date', 'start_time', 'program__name')
    elif group_by == 'category':
        schedules_qs = schedules_qs.order_by('program__category__name', 'date', 'start_time', 'program__name')
    elif group_by == 'date':
        schedules_qs = schedules_qs.order_by('date', 'start_time', 'venue__name', 'program__name')

    from itertools import groupby
    from datetime import datetime

    def get_key(item):
        if group_by == 'venue':
            return item.venue.name if item.venue else "Unassigned Venue"
        elif group_by == 'category':
            return item.program.category.name if (item.program and item.program.category) else "Uncategorized"
        elif group_by == 'date':
            return item.date.strftime('%A, %d %B %Y') if item.date else "Unscheduled Date"
        return "All Programs"

    grouped_schedules = []
    for key, group in groupby(schedules_qs, key=get_key):
        grouped_schedules.append({
            'group_name': key,
            'items': list(group)
        })

    context = {
        'setting': setting,
        'group_by': group_by,
        'grouped_schedules': grouped_schedules,
        'total_count': schedules_qs.count(),
        'generated_at': datetime.now()
    }
    return render(request, 'schedule_print.html', context)


def public_agenda_view(request):
    """
    Schedule Export Center - Modern Mobile-First Agenda:
    Publicly accessible agenda with sticky date headers, color-coded badges, 
    interactive category/mode filters, and instant search.
    """
    setting = get_active_fest_for_user(request)
    if not setting:
        messages.error(request, "No active fest found.")
        return redirect('dashboard')

    # Fetch all scheduled programs
    schedules_qs = ProgramSchedule.objects.filter(
        program__fest=setting,
        is_hidden=False,
        date__isnull=False,
        start_time__isnull=False
    ).select_related('program__category', 'venue').order_by('date', 'start_time', 'venue__name')

    from itertools import groupby

    def get_date_key(item):
        return item.date if item.date else None

    date_groups = []
    for d, group in groupby(schedules_qs, key=get_date_key):
        if d:
            items = list(group)
            date_groups.append({
                'date': d,
                'date_str': d.strftime('%Y-%m-%d'),
                'formatted_date': d.strftime('%A, %b %d, %Y'),
                'short_date': d.strftime('%a, %d %b'),
                'items': items,
                'count': len(items)
            })

    # Get distinct categories, venues, and modes for filtering chips
    categories = Category.objects.filter(fest=setting)
    venues = Venue.objects.filter(fest=setting)
    modes = Program.objects.filter(fest=setting).values_list('mode', flat=True).distinct()
    modes = sorted([m for m in modes if m])

    context = {
        'setting': setting,
        'date_groups': date_groups,
        'total_count': schedules_qs.count(),
        'categories': categories,
        'venues': venues,
        'modes': modes
    }
    return render(request, 'public_agenda.html', context)


def print_judging_sheets_view(request, program_id=None):
    """
    Manual Judging Sheets Print Engine:
    Renders clean, distraction-free, A4-formatted physical score sheets for judges.
    Supports printing a single program or bulk-printing all programs with CSS page-breaks.
    """
    setting = get_active_fest_for_user(request)
    
    if program_id is not None:
        programs_qs = Program.objects.filter(id=program_id)
        if setting:
            programs_qs = programs_qs.filter(Q(fest=setting) | Q(fest__isnull=True))
        if not programs_qs.exists():
            messages.error(request, "Program not found.")
            return redirect('judging')
    else:
        if setting:
            programs_qs = Program.objects.filter(fest=setting)
        else:
            programs_qs = Program.objects.all()
    
    # Order programs logically by date, start_time, code, and name
    programs = list(programs_qs.select_related('category', 'fest').prefetch_related(
        'program_participants__participant',
        'schedules__venue'
    ).order_by('date', 'start_time', 'code', 'name'))

    for p in programs:
        # Attach registrations sorted by group_index, chest_number, participant__name
        regs = list(p.program_participants.all())
        regs.sort(key=lambda r: (
            r.group_index or 0,
            r.display_chest_number or '',
            (r.participant.name if r.participant else '')
        ))
        p.registrations = regs

        # Attach scheduled venue and timing
        active_sched = next((s for s in p.schedules.all() if not s.is_hidden), None)
        if active_sched:
            p.venue_name = active_sched.venue.name if active_sched.venue else "Unassigned Venue"
            p.scheduled_date = active_sched.date or p.date
            if active_sched.start_time and active_sched.end_time:
                p.scheduled_time = f"{active_sched.start_time.strftime('%I:%M %p')} - {active_sched.end_time.strftime('%I:%M %p')}"
            elif active_sched.start_time:
                p.scheduled_time = active_sched.start_time.strftime('%I:%M %p')
            else:
                p.scheduled_time = "TBD"
        else:
            p.venue_name = "TBD"
            p.scheduled_date = p.date
            if p.start_time and p.end_time:
                p.scheduled_time = f"{p.start_time.strftime('%I:%M %p')} - {p.end_time.strftime('%I:%M %p')}"
            elif p.start_time:
                p.scheduled_time = p.start_time.strftime('%I:%M %p')
            else:
                p.scheduled_time = "TBD"

    from datetime import datetime
    context = {
        'fest': setting,
        'programs': programs,
        'total_programs': len(programs),
        'is_single': (program_id is not None),
        'generated_at': datetime.now(),
    }
    return render(request, 'print_judging_sheets.html', context)


@login_required
def api_get_schedule_grid(request):
    """
    AJAX endpoint to retrieve filtered schedule grid data (venues, timelines, schedules).
    Accepts query params 'venues' (comma-separated IDs) and 'dates' (comma-separated date strings).
    """
    groups = request.user.groups.values_list('name', flat=True)
    if 'Admin' not in groups and 'Manager' not in groups and not request.user.is_superuser:
        return JsonResponse({"status": "error", "message": "Unauthorized"}, status=403)

    setting = get_active_fest_for_user(request)
    if not setting:
        return JsonResponse({"status": "error", "message": "No active fest found."}, status=400)

    # 1. Filter Venues
    venues_qs = Venue.objects.filter(fest=setting)
    venues_param = request.GET.get('venues')
    if venues_param:
        v_ids = [int(v.strip()) for v in venues_param.split(',') if v.strip().isdigit()]
        if v_ids:
            venues_qs = venues_qs.filter(id__in=v_ids)
    venues_list = [{'id': v.id, 'name': v.name} for v in venues_qs]

    # 2. Filter Timelines & Dates
    timelines_qs = FestTimeline.objects.filter(fest=setting).prefetch_related('breaks').order_by('date')
    dates_param = request.GET.get('dates')
    if dates_param:
        d_list = [d.strip() for d in dates_param.split(',') if d.strip()]
        if d_list:
            timelines_qs = timelines_qs.filter(date__in=d_list)

    timelines_data = []
    fest_dates = []
    for tl in timelines_qs:
        date_str = tl.date.strftime('%Y-%m-%d')
        fest_dates.append(date_str)
        breaks = []
        for brk in tl.breaks.all():
            breaks.append({
                'name': brk.name,
                'start_time': brk.start_time.strftime('%H:%M'),
                'end_time': brk.end_time.strftime('%H:%M')
            })
        timelines_data.append({
            'date': date_str,
            'start_time': tl.start_time.strftime('%H:%M'),
            'end_time': tl.end_time.strftime('%H:%M'),
            'breaks': breaks
        })

    # 3. Programs & Schedules
    programs = Program.objects.filter(get_fest_filter(request, setting))
    schedules = ProgramSchedule.objects.filter(program__in=programs, is_hidden=False).select_related('program__category', 'venue')

    schedules_data = []
    for s in schedules:
        schedules_data.append({
            'id': str(s.id),
            'programName': s.program.name,
            'round': str(s.round),
            'isMultiRound': bool(s.program.total_rounds and s.program.total_rounds > 1),
            'duration': int(s.program.event_duration or 60),
            'color': s.program.category.color if s.program.category and s.program.category.color else '#10B981',
            'categoryId': str(s.program.category.id) if s.program.category else '',
            'mode': s.program.mode or '',
            'venueId': str(s.venue_id) if s.venue_id else '',
            'date': s.date.strftime('%Y-%m-%d') if s.date else '',
            'startTime': s.start_time.strftime('%H:%M') if s.start_time else '',
            'endTime': s.end_time.strftime('%H:%M') if s.end_time else ''
        })

    return JsonResponse({
        'status': 'success',
        'venues': venues_list,
        'timelines': timelines_data,
        'fest_dates': fest_dates,
        'schedules': schedules_data
    })


@csrf_exempt
@login_required
def api_auto_schedule(request):
    """
    AJAX endpoint to auto-schedule programs using backend greedy heuristics,
    strictly restricted to user-selected venues and dates.
    """
    groups = request.user.groups.values_list('name', flat=True)
    if 'Admin' not in groups and 'Manager' not in groups and not request.user.is_superuser:
        return JsonResponse({"status": "error", "message": "Unauthorized"}, status=403)

    if request.method != 'POST':
        return JsonResponse({"status": "error", "message": "Method not allowed"}, status=405)

    setting = get_active_fest_for_user(request)
    if not setting:
        return JsonResponse({"status": "error", "message": "No active fest found."}, status=400)

    import json
    allowed_venue_ids = None
    allowed_dates = None
    mode = None

    if request.body:
        try:
            body = json.loads(request.body)
            if isinstance(body, dict):
                allowed_venue_ids = body.get('allowed_venue_ids') or body.get('venues')
                allowed_dates = body.get('allowed_dates') or body.get('dates')
                mode = body.get('mode')
        except (json.JSONDecodeError, ValueError):
            pass

    if allowed_venue_ids is None:
        venues_raw = request.POST.get('venues') or request.POST.get('allowed_venue_ids')
        if venues_raw:
            allowed_venue_ids = [int(v.strip()) for v in str(venues_raw).split(',') if v.strip().isdigit()]

    if allowed_dates is None:
        dates_raw = request.POST.get('dates') or request.POST.get('allowed_dates')
        if dates_raw:
            allowed_dates = [d.strip() for d in str(dates_raw).split(',') if d.strip()]

    if mode is None:
        mode = request.POST.get('mode')

    from .services import auto_schedule_programs
    result = auto_schedule_programs(
        fest=setting,
        allowed_venue_ids=allowed_venue_ids,
        allowed_dates=allowed_dates,
        mode=mode
    )
    return JsonResponse(result)


@csrf_exempt
@login_required
def bulk_update_schedule_api(request):
    groups = request.user.groups.values_list('name', flat=True)
    if 'Admin' not in groups and 'Manager' not in groups:
        return JsonResponse({"status": "error", "message": "Unauthorized"}, status=403)
        
    if request.method == 'POST':
        try:
            import json
            data = json.loads(request.body)
            schedules_data = data.get('schedules', [])
            
            from .models import ProgramSchedule
            from django.db import transaction
            
            with transaction.atomic():
                for s_data in schedules_data:
                    schedule_id = s_data.get('id')
                    if not schedule_id: continue
                    
                    venue_id = s_data.get('venueId')
                    date_str = s_data.get('date')
                    start_time = s_data.get('startTime')
                    end_time = s_data.get('endTime')
                    
                    try:
                        schedule = ProgramSchedule.objects.get(id=schedule_id)
                        
                        if venue_id:
                            schedule.venue_id = venue_id
                        else:
                            schedule.venue = None
                            
                        schedule.date = date_str or None
                        schedule.start_time = start_time or None
                        schedule.end_time = end_time or None
                        
                        schedule.save()
                    except ProgramSchedule.DoesNotExist:
                        continue
            
            return JsonResponse({"status": "success"})
        except Exception as e:
            return JsonResponse({"status": "error", "message": str(e)}, status=400)
    return JsonResponse({"status": "error"}, status=400)

@csrf_exempt
@login_required
def reset_schedule_api(request):
    groups = request.user.groups.values_list('name', flat=True)
    if 'Admin' not in groups and 'Manager' not in groups:
        return JsonResponse({"status": "error", "message": "Unauthorized"}, status=403)
        
    if request.method == 'POST':
        try:
            from .models import ProgramSchedule, Program
            setting = get_active_fest_for_user(request)
            if setting:
                programs = Program.objects.filter(get_fest_filter(request, setting))
                ProgramSchedule.objects.filter(program__in=programs, is_hidden=False).update(
                    venue=None, date=None, start_time=None, end_time=None
                )
            return JsonResponse({"status": "success"})
        except Exception as e:
            return JsonResponse({"status": "error", "message": str(e)}, status=400)
    return JsonResponse({"status": "error"}, status=400)

@csrf_exempt
@login_required
def hide_schedule_api(request):
    groups = request.user.groups.values_list('name', flat=True)
    if 'Admin' not in groups and 'Manager' not in groups:
        return JsonResponse({"status": "error", "message": "Unauthorized"}, status=403)
        
    if request.method == 'POST':
        try:
            import json
            data = json.loads(request.body)
            schedule_id = data.get('schedule_id')
            
            from django.shortcuts import get_object_or_404
            from .models import ProgramSchedule
            schedule = get_object_or_404(ProgramSchedule, id=schedule_id)
            schedule.is_hidden = True
            schedule.save()
            return JsonResponse({"status": "success"})
        except Exception as e:
            return JsonResponse({"status": "error", "message": str(e)}, status=400)
    return JsonResponse({"status": "error"}, status=400)

@login_required
def update_schedule_api(request):
    groups = request.user.groups.values_list('name', flat=True)
    if 'Admin' not in groups and 'Manager' not in groups:
        return JsonResponse({"status": "error", "message": "Unauthorized"}, status=403)
        
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            schedule_id = data.get('schedule_id')
            venue_id = data.get('venue_id')
            date_str = data.get('date')
            start_time = data.get('start_time')
            end_time = data.get('end_time')
            
            schedule = get_object_or_404(ProgramSchedule, id=schedule_id)
            if venue_id:
                schedule.venue_id = venue_id
            else:
                schedule.venue = None
                
            schedule.date = date_str or None
            schedule.start_time = start_time or None
            schedule.end_time = end_time or None
            schedule.save()
            
            return JsonResponse({"status": "success"})
        except Exception as e:
            return JsonResponse({"status": "error", "message": str(e)}, status=400)
    return JsonResponse({"status": "error", "message": "Invalid method"}, status=405)



@user_passes_test(is_admin)
def edit_category(request, category_id):
    category = get_object_or_404(Category, id=category_id)
    if request.method == 'POST':
        category.name = request.POST.get('category')
        category.color = request.POST.get('category_color', '#4f46e5')
        category.save()
        messages.success(request, "Category updated successfully.")
    return redirect('settings_master')

@user_passes_test(is_admin)
def delete_category(request, category_id):
    if request.method == 'POST':
        category = get_object_or_404(Category, id=category_id)
        category.delete()
        messages.success(request, 'Category deleted successfully.')
    return redirect('settings_master')

@login_required
def add_timeline(request):
    if request.method == 'POST':
        setting = get_active_fest_for_user(request)
        if not setting:
            return redirect('settings_admin')
        date = request.POST.get('date')
        start_time = request.POST.get('start_time')
        end_time = request.POST.get('end_time')
        if date and start_time and end_time:
            from .models import FestTimeline
            FestTimeline.objects.create(fest=setting, date=date, start_time=start_time, end_time=end_time)
            messages.success(request, 'Timeline added successfully.')
        else:
            messages.error(request, 'All fields are required.')
    return redirect('settings_admin')

@login_required
@user_passes_test(is_admin)
def delete_timeline(request, timeline_id):
    from .models import FestTimeline
    if request.method == 'POST':
        try:
            timeline = FestTimeline.objects.get(id=timeline_id)
            timeline.delete()
            messages.success(request, 'Timeline deleted.')
        except FestTimeline.DoesNotExist:
            messages.error(request, 'Timeline not found.')
    return redirect('settings_admin')

@login_required
def add_break(request):
    if request.method == 'POST':
        timeline_id = request.POST.get('timeline_id')
        name = request.POST.get('name')
        start_time = request.POST.get('start_time')
        end_time = request.POST.get('end_time')
        if timeline_id and name and start_time and end_time:
            from .models import FestTimeline, FestBreak
            try:
                timeline = FestTimeline.objects.get(id=timeline_id)
                apply_all = request.POST.get('apply_all_days')
                
                if apply_all == '1':
                    all_timelines = FestTimeline.objects.filter(fest=timeline.fest)
                    for tl in all_timelines:
                        FestBreak.objects.create(timeline=tl, name=name, start_time=start_time, end_time=end_time)
                    messages.success(request, f'Break added to all {all_timelines.count()} days.')
                else:
                    FestBreak.objects.create(timeline=timeline, name=name, start_time=start_time, end_time=end_time)
                    messages.success(request, 'Break added successfully.')
            except FestTimeline.DoesNotExist:
                messages.error(request, 'Timeline not found.')
        else:
            messages.error(request, 'All fields are required.')
    return redirect('settings_admin')

@login_required
@user_passes_test(is_admin)
def delete_break(request, break_id):
    from .models import FestBreak
    if request.method == 'POST':
        try:
            brk = FestBreak.objects.get(id=break_id)
            brk.delete()
            messages.success(request, 'Break deleted.')
        except FestBreak.DoesNotExist:
            messages.error(request, 'Break not found.')
    return redirect('settings_admin')

def switch_fest(request):
    if request.method == 'POST':
        fest_id = request.POST.get('fest_id')
        if fest_id:
            request.session['selected_fest_id'] = fest_id
            messages.success(request, f'Switched fest successfully.')
    return redirect(request.META.get('HTTP_REFERER', 'dashboard'))


# =============================================================
# UNIVERSAL IMPORT WIZARD BACKEND ENDPOINTS
# =============================================================

SAMPLE_HEADERS = {
    'participants': [
        'adno', 'chest_number', 'name', 'father', 'section',
        'locality', 'state', 'village', 'grade',
        'house', 'category', 'point', 'amount', 'profile_image_url'
    ],
    'students': [
        'adno', 'chest_number', 'name', 'father', 'section',
        'locality', 'state', 'village', 'grade',
        'house', 'category', 'point', 'amount', 'profile_image_url'
    ],
    'programs': [
        'code', 'name', 'mode', 'category',
        'section', 'type', 'skill', 'genre', 'language', 'concept_note', 'program_duration',
        'event_duration', 'count', 'group_count', 'is_quiz', 'date',
        'start_time', 'end_time', 'min_participants', 'max_participants', 'max_entries_per_house', 'total_rounds'
    ],
    'judges': [
        'username', 'name', 'email', 'priority', 'program_codes'
    ],
    'users': [
        'username', 'password', 'first_name', 'last_name', 'email',
        'groups', 'house', 'section', 'amount'
    ]
}

SAMPLE_DATA = {
    'participants': [
        ['1001', 'C101', 'Muhammed Ali', 'Ibrahim', 'Senior', 'Kannur', 'Kerala', 'Valapattanam', '10', 'Red House', 'General', '0', '1000', 'https://images.unsplash.com/photo-1534528741775-53994a69daeb'],
        ['1002', 'C102', 'Fathima Zahra', 'Abdul Rahiman', 'Senior', 'Kozhikode', 'Kerala', 'Vadakara', '10', 'Blue House', 'General', '0', '1200', 'https://images.unsplash.com/photo-1517841905240-472988babdf9'],
        ['1003', 'C103', 'Rayan Ahmed', 'Basheer', 'Junior', 'Malappuram', 'Kerala', 'Manjeri', '8', 'Green House', 'General', '0', '800', '']
    ],
    'programs': [
        ['P101', 'Quran Recitation', 'Stage', 'General', 'Senior', 'Individual', 'Recitation', 'Classical', 'Arabic', 'Evaluated on Tajweed and Voice melody', '5', '10', '1', '1', 'False', '2026-10-24', '09:00', '10:30', '1', '1', '2', '1'],
        ['P102', 'Group Song', 'Stage', 'General', 'Senior', 'Group', 'Singing', 'Melody', 'Malayalam', 'Maximum 6 singers per house team', '10', '15', '6', '1', 'False', '2026-10-24', '11:00', '12:30', '4', '6', '1', '1'],
        ['P103', 'Elocution English', 'Stage', 'General', 'Junior', 'Individual', 'Oratory', 'Speech', 'English', 'Time limit 5 minutes', '5', '8', '1', '1', 'False', '2026-10-24', '14:00', '15:30', '1', '1', '1', '1']
    ],
    'judges': [
        ['judge_ashraf', 'Ashraf K', 'ashraf@fest.org', 'High', 'P101,P102'],
        ['judge_naseer', 'Naseer Ahmed', 'naseer@fest.org', 'Medium', 'P102,P103']
    ],
    'users': [
        ['leader_red', 'pass123', 'Zaid', 'HouseLeader', 'zaid@fest.org', 'Leader', 'Red House', 'Senior', '50000'],
        ['ctrl_senior', 'pass123', 'Shafee', 'Controller', 'shafee@fest.org', 'Controller', '', 'Senior', '']
    ]
}

SAMPLE_DATA['students'] = SAMPLE_DATA['participants']


@login_required
def api_download_sample(request, import_type):
    """
    Returns a dynamically generated CSV response containing standard headers and sample data
    for the requested import_type.
    """
    norm_type = (import_type or '').strip().lower()
    headers = SAMPLE_HEADERS.get(norm_type, ['id', 'name'])
    rows = SAMPLE_DATA.get(norm_type, [])

    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="sample_{norm_type}_import.csv"'

    writer = csv.writer(response)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(row)

    return response


@login_required
def api_import_preview(request):
    """
    AJAX endpoint to parse uploaded CSV / XLSX file in-memory and return headers
    plus the first 5 rows for modal preview.
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required.'}, status=405)

    file = request.FILES.get('file')
    import_type = request.POST.get('import_type', '').strip().lower()

    if not file:
        return JsonResponse({'status': 'error', 'message': 'No file was uploaded.'}, status=400)

    filename = file.name
    headers = []
    rows = []

    try:
        if filename.endswith('.csv'):
            content = file.read().decode('utf-8-sig', errors='replace')
            csv_reader = csv.reader(io.StringIO(content))
            all_lines = [r for r in csv_reader if any(field.strip() for field in r)]
            if not all_lines:
                return JsonResponse({'status': 'error', 'message': 'The uploaded CSV file is empty.'}, status=400)
            headers = [str(h).strip() for h in all_lines[0]]
            rows = all_lines[1:]
        elif filename.endswith(('.xlsx', '.xls')):
            dataset = tablib.Dataset().load(file.read(), format='xlsx' if filename.endswith('.xlsx') else 'xls')
            headers = [str(h).strip() for h in dataset.headers] if dataset.headers else []
            rows = [list(r) for r in dataset]
        else:
            return JsonResponse({'status': 'error', 'message': 'Unsupported file format. Please upload a .csv or .xlsx file.'}, status=400)

        preview_rows = rows[:5]
        # Clean row cells to string for JSON serialization
        cleaned_preview = [[str(cell) if cell is not None else '' for cell in r] for r in preview_rows]

        return JsonResponse({
            'status': 'success',
            'import_type': import_type,
            'filename': filename,
            'headers': headers,
            'preview_rows': cleaned_preview,
            'total_rows': len(rows),
            'columns_count': len(headers),
        })
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': f'Failed to parse file: {str(e)}'}, status=400)


@login_required
def api_import_execute(request):
    """
    AJAX endpoint to parse the confirmed file and execute database import using appropriate ModelResource.
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'POST method required.'}, status=405)

    file = request.FILES.get('file')
    import_type = request.POST.get('import_type', '').strip().lower()

    if not file:
        return JsonResponse({'status': 'error', 'message': 'No file was provided for execution.'}, status=400)

    try:
        active_fest = get_active_fest_for_user(request)
    except Exception:
        active_fest = None

    filename = file.name
    try:
        file_bytes = file.read()
        dataset = tablib.Dataset()
        if filename.endswith('.csv'):
            dataset.load(file_bytes.decode('utf-8-sig', errors='replace'), format='csv')
        else:
            dataset.load(file_bytes, format='xlsx' if filename.endswith('.xlsx') else 'xls')

        if len(dataset) == 0:
            return JsonResponse({'status': 'error', 'message': 'Dataset is empty.'}, status=400)

        # Route by import_type
        if import_type in ['participants', 'students', 'student']:
            resource = StudentResource(fest=active_fest)
            result = resource.import_data(dataset, dry_run=False)
        elif import_type in ['programs', 'program']:
            resource = ProgramResource(fest=active_fest)
            result = resource.import_data(dataset, dry_run=False)
        elif import_type in ['users', 'user']:
            resource = UserResource(fest=active_fest)
            result = resource.import_data(dataset, dry_run=False)
        elif import_type in ['judges', 'judge', 'judge_matrix']:
            # Custom judge matrix import
            imported_count = 0
            for row in dataset.dict:
                username = str(row.get('username') or '').strip()
                name = str(row.get('name') or '').strip()
                email = str(row.get('email') or '').strip()
                priority = str(row.get('priority') or 'High').strip()
                program_codes = [c.strip() for c in str(row.get('program_codes') or '').split(',') if c.strip()]

                if not username:
                    continue

                user, _ = User.objects.get_or_create(username=username, defaults={'first_name': name, 'email': email})
                teacher_group, _ = Group.objects.get_or_create(name='Teacher')
                user.groups.add(teacher_group)

                if program_codes:
                    for pcode in program_codes:
                        prog = Program.objects.filter(code=pcode, fest=active_fest).first() if active_fest else Program.objects.filter(code=pcode).first()
                        if prog:
                            ProgramJudge.objects.get_or_create(
                                program=prog,
                                judge=user,
                                fest=active_fest or prog.fest
                            )
                else:
                    ProgramJudge.objects.get_or_create(
                        program=None,
                        judge=user,
                        fest=active_fest
                    )
                imported_count += 1

            return JsonResponse({
                'status': 'success',
                'message': f'Successfully imported {imported_count} judge records.',
                'total_imported': imported_count,
                'created': imported_count,
                'updated': 0
            })
        else:
            return JsonResponse({'status': 'error', 'message': f'Unknown import type: {import_type}'}, status=400)

        # Handle import-export resource result
        if result.has_errors():
            error_msgs = []
            for row_result in result.rows:
                for err in row_result.errors:
                    error_msgs.append(str(err.error))
            err_summary = "; ".join(error_msgs[:5]) if error_msgs else "Validation errors occurred."
            return JsonResponse({'status': 'error', 'message': f'Import partially failed: {err_summary}'}, status=400)

        created_count = result.totals.get('new', 0)
        updated_count = result.totals.get('update', 0)
        total_processed = len(dataset)

        return JsonResponse({
            'status': 'success',
            'message': f'Successfully imported {total_processed} records ({created_count} new, {updated_count} updated).',
            'total_imported': total_processed,
            'created': created_count,
            'updated': updated_count
        })

    except Exception as e:
        return JsonResponse({'status': 'error', 'message': f'Execution failed: {str(e)}'}, status=400)

