from import_export import resources, fields
from django.contrib.auth.models import User, Group
from django.contrib.auth.hashers import make_password
from .models import Fest, LeaderProfile, ControllerProfile, ProgramJudge

class UserResource(resources.ModelResource):
    password = fields.Field(attribute='password', column_name='password')
    groups = fields.Field(column_name='groups')
    house = fields.Field(column_name='house')
    section = fields.Field(column_name='section')
    amount = fields.Field(column_name='amount')
    fest = fields.Field(column_name='fest')

    def __init__(self, fest=None, **kwargs):
        super().__init__(**kwargs)
        self.fest = fest

    class Meta:
        model = User
        import_id_fields = ('username',)
        skip_unchanged = True
        fields = (
            'username', 'password', 'email',
            'first_name', 'last_name',
            'is_staff', 'is_superuser', 'is_active',
            'groups', 'house', 'section', 'amount', 'fest'
        )

    def before_import_row(self, row, **kwargs):
        # 1. Clean username
        u_val = row.get('username')
        if u_val is not None:
            if isinstance(u_val, float) and u_val.is_integer():
                u_val = int(u_val)
            row['username'] = str(u_val).strip()

        # 2. Handle password (defaults to username if omitted or empty)
        raw_pwd = row.get('password')
        if raw_pwd is not None:
            if isinstance(raw_pwd, float) and raw_pwd.is_integer():
                raw_pwd = int(raw_pwd)
            raw_pwd = str(raw_pwd).strip()

        if not raw_pwd:
            raw_pwd = str(row.get('username') or '').strip()

        if raw_pwd and not str(raw_pwd).startswith(('pbkdf2_', 'argon2', 'bcrypt', 'crypt$')):
            row['password'] = make_password(str(raw_pwd))

        # 3. Clean boolean flags
        for bool_key, default_val in [('is_active', True), ('is_staff', False), ('is_superuser', False)]:
            val = row.get(bool_key)
            if val in [None, '']:
                row[bool_key] = default_val
            elif str(val).strip().lower() in ['true', '1', 'yes', 't', 'y']:
                row[bool_key] = True
            elif str(val).strip().lower() in ['false', '0', 'no', 'f', 'n']:
                row[bool_key] = False

        # 4. Clean text fields
        for str_key in ['email', 'first_name', 'last_name']:
            if row.get(str_key) is None:
                row[str_key] = ''
            elif isinstance(row.get(str_key), float) and row.get(str_key).is_integer():
                row[str_key] = str(int(row.get(str_key)))

    def after_import_row(self, row, row_result, **kwargs):
        """
        Assign user to groups and setup Leader/Controller/Teacher profiles after import.
        """
        dry_run = kwargs.get('dry_run', False)
        if dry_run:
            return

        try:
            username = str(row.get('username') or '').strip()
            if not username:
                return

            user = User.objects.filter(username=username).first()
            if not user:
                return

            # Group Assignment
            group_str = row.get('groups')
            group_names = []
            if group_str:
                group_names = [g.strip() for g in str(group_str).split(',') if g.strip()]
                for group_name in group_names:
                    group, _ = Group.objects.get_or_create(name=group_name)
                    user.groups.add(group)

            # Determine Fest
            fest_val = row.get('fest')
            fest = None
            if fest_val:
                fest = Fest.objects.filter(name=str(fest_val).strip()).first()
            if not fest and hasattr(self, 'fest') and self.fest:
                fest = self.fest
            if not fest:
                fest = Fest.objects.filter(is_active_fest=True).first()

            # Profile creation/updates based on group
            house = str(row.get('house') or '').strip() or None
            section = str(row.get('section') or '').strip() or None
            amount_val = row.get('amount')
            amount = None
            if amount_val not in [None, '']:
                try:
                    amount = int(float(amount_val))
                except (ValueError, TypeError):
                    amount = None

            if 'Leader' in group_names and fest:
                profile, _ = LeaderProfile.objects.get_or_create(user=user, fest=fest)
                if house:
                    profile.house = house
                if section:
                    profile.section = section
                if amount is not None:
                    profile.amount = amount
                profile.save()

            if 'Manager' in group_names and fest:
                fest.managers.add(user)

            if ('Controller' in group_names or 'Teacher' in group_names) and fest:
                ControllerProfile.objects.update_or_create(
                    user=user, fest=fest,
                    defaults={'section': section}
                )

            if 'Teacher' in group_names:
                if not ProgramJudge.objects.filter(judge=user).exists():
                    ProgramJudge.objects.create(judge=user, fest=fest, program=None)

        except Exception as e:
            print(f"Group assignment error for user {row.get('username')}: {e}")


from .models import Student, Program, Category

class StudentResource(resources.ModelResource):
    def __init__(self, fest=None, **kwargs):
        super().__init__(**kwargs)
        self.fest = fest

    class Meta:
        model = Student
        import_id_fields = ('adno',)  # adno is student admission number, unique identifier
        skip_unchanged = True
        fields = (
            'adno', 'chest_number', 'name', 'father', 'section',
            'locality', 'state', 'village', 'grade',
            'house', 'category', 'point', 'amount', 'profile_image_url'
        )

    def before_import_row(self, row, **kwargs):
        category_name = row.get('category')
        if category_name and str(category_name).strip():
            if self.fest:
                cat, _ = Category.objects.get_or_create(name=str(category_name).strip(), fest=self.fest)
                row['category'] = cat.id
        else:
            row['category'] = None

    def before_save_instance(self, instance, *args, **kwargs):
        if self.fest:
            instance.fest = self.fest
        else:
            try:
                from .models import Fest
                active_fest = Fest.objects.get(is_active_fest=True)
                instance.fest = active_fest
            except Exception:
                pass

class ProgramResource(resources.ModelResource):
    def __init__(self, fest=None, **kwargs):
        super().__init__(**kwargs)
        self.fest = fest

    class Meta:
        model = Program
        import_id_fields = ('code',)
        skip_unchanged = True
        fields = (
            'code', 'name', 'mode', 'category',
            'section', 'type', 'skill', 'genre', 'language', 'concept_note', 'program_duration',
            'event_duration', 'count',
            'group_count', 'is_quiz', 'date',
            'start_time', 'end_time',
            'min_participants', 'max_participants', 'max_entries_per_house', 'total_rounds'
        )

    def before_import_row(self, row, **kwargs):
        category_name = row.get('category')
        if category_name and str(category_name).strip():
            if self.fest:
                cat, _ = Category.objects.get_or_create(name=str(category_name).strip(), fest=self.fest)
                row['category'] = cat.id
        else:
            row['category'] = None

    def before_save_instance(self, instance, *args, **kwargs):
        if self.fest:
            instance.fest = self.fest
        else:
            try:
                from .models import Fest
                active_fest = Fest.objects.get(is_active_fest=True)
                instance.fest = active_fest
            except Exception:
                pass
