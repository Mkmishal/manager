from django.contrib.auth.models import Group
from .models import Fest

def user_groups(request):
    if request.user.is_authenticated:
        return {
            'groups': list(request.user.groups.values_list('name', flat=True))
        }
    return {'groups': []}

def global_fest_data(request):
    from .views import get_active_fest_for_user
    active_fest = get_active_fest_for_user(request)
    
    user_fests = []
    if request.user.is_authenticated:
        is_admin_user = request.user.is_superuser or request.user.groups.filter(name='Admin').exists()
        if is_admin_user:
            user_fests = list(Fest.objects.all())
        else:
            fests = set()
            if request.user.groups.filter(name='Manager').exists():
                for f in request.user.managed_fests.all(): fests.add(f)
            if request.user.groups.filter(name__in=['Controller', 'Teacher']).exists():
                for p in request.user.controller_profiles.select_related('fest').all():
                    if p.fest: fests.add(p.fest)
            if request.user.groups.filter(name='Leader').exists():
                for p in request.user.leader_profiles.select_related('fest').all():
                    if p.fest: fests.add(p.fest)
            user_fests = list(fests)
            user_fests.sort(key=lambda x: x.name)
            
    return {
        'ACTIVE_FEST': active_fest,
        'USER_FESTS': user_fests,
    }


MASTER_MENU = [
    {'name': 'Dashboard', 'url': 'dashboard', 'icon': '🏠', 'allowed_groups': {'Admin', 'Manager', 'Controller'}},
    {'name': 'Auction', 'url': 'auction', 'icon': '🔨', 'allowed_groups': {'Leader'}},
    {'name': 'Users', 'url': 'users', 'icon': '👤', 'allowed_groups': {'Admin', 'Manager'}},
    {'name': 'Sessions', 'url': 'session', 'icon': '👥', 'allowed_groups': {'Admin'}},
    {'name': 'Participants', 'url': 'participants', 'icon': '🏃', 'allowed_groups': {'Admin', 'Manager', 'Controller'}},
    {'name': 'Programs', 'url': 'program', 'icon': '📋', 'allowed_groups': {'Admin', 'Manager', 'Teacher', 'Controller'}},
    {'name': 'Assign', 'url': 'assign_students', 'icon': '🔗', 'allowed_groups': {'Admin', 'Manager', 'Controller', 'Leader'}},
    {'name': 'Content Reg', 'url': 'content_registration_portal', 'icon': '🎙️', 'allowed_groups': {'Admin', 'Manager', 'Controller', 'Leader', 'Student'}},
    {'name': 'Schedule', 'url': 'schedule_programs', 'icon': '📅', 'allowed_groups': {'Admin', 'Manager'}},
    {'name': 'Judge Directory', 'url': 'judge_directory', 'icon': '👨‍⚖️', 'allowed_groups': {'Admin', 'Manager'}},
    {'name': 'Judging', 'url': 'judging', 'icon': '⚖️', 'allowed_groups': {'Admin', 'Manager', 'Teacher'}},
    {'name': 'Results Hub', 'url': 'results_dashboard', 'icon': '🏆', 'allowed_groups': {'Admin', 'Manager', 'Controller'}},
    {'name': 'Utilities', 'url': 'utilities', 'icon': '🛠️', 'allowed_groups': {'Admin', 'Manager', 'Teacher', 'Controller', 'Leader'}},
]


def dynamic_sidebar(request):
    """
    Context processor that evaluates the user's groups and returns a deduplicated,
    ordered list of authorized navigation items.
    """
    if not request.user.is_authenticated:
        return {
            'sidebar_links': [],
            'show_settings_footer': False,
        }

    user_groups = set(request.user.groups.values_list('name', flat=True))
    is_superuser = bool(request.user.is_superuser)

    authorized_links = []
    for item in MASTER_MENU:
        if is_superuser or (user_groups & item['allowed_groups']):
            authorized_links.append(item)

    show_settings_footer = is_superuser or bool(user_groups & {'Admin', 'Manager'})

    return {
        'sidebar_links': authorized_links,
        'show_settings_footer': show_settings_footer,
    }
