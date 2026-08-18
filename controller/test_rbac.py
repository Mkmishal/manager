from django.test import TestCase, RequestFactory
from django.contrib.admin.sites import AdminSite
from django.contrib.auth.models import User
from controller.models import Fest, Program, Student, ParticipationRule, SystemSetting, LiveAuctionState
from controller.admin import FestAdmin, studentdata, students, SystemSettingAdmin, LiveAuctionStateAdmin

class AdminRBACTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.site = AdminSite()

        # Create Fests
        self.fest1 = Fest.objects.create(name="Fest One", is_active_fest=True)
        self.fest2 = Fest.objects.create(name="Fest Two", is_active_fest=False)

        # Create Users
        self.superuser = User.objects.create_superuser(username='super', password='password123')
        self.manager1 = User.objects.create_user(username='manager1', password='password123', is_staff=True)
        self.manager2 = User.objects.create_user(username='manager2', password='password123', is_staff=True)

        # Assign managers to fests and Manager Group
        self.fest1.managers.add(self.manager1)
        self.fest2.managers.add(self.manager2)

        from django.contrib.auth.models import Group
        self.manager_group, _ = Group.objects.get_or_create(name='Manager')
        self.manager1.groups.add(self.manager_group)
        self.manager2.groups.add(self.manager_group)

        # Create linked objects
        self.prog1 = Program.objects.create(code="P1", name="Prog 1", fest=self.fest1)
        self.prog2 = Program.objects.create(code="P2", name="Prog 2", fest=self.fest2)

        self.student1 = Student.objects.create(name="Student 1", adno="S1", fest=self.fest1)
        self.student2 = Student.objects.create(name="Student 2", adno="S2", fest=self.fest2)

    def test_fest_admin_permissions_lockdown(self):
        fest_admin = FestAdmin(Fest, self.site)
        
        # Superuser should have permissions
        req_super = self.factory.get('/admin/')
        req_super.user = self.superuser
        self.assertTrue(fest_admin.has_module_permission(req_super))
        self.assertTrue(fest_admin.has_view_permission(req_super))
        self.assertTrue(fest_admin.has_add_permission(req_super))
        self.assertTrue(fest_admin.has_change_permission(req_super))
        self.assertTrue(fest_admin.has_delete_permission(req_super))

        # Manager should NOT have permissions
        req_mgr = self.factory.get('/admin/')
        req_mgr.user = self.manager1
        self.assertFalse(fest_admin.has_module_permission(req_mgr))
        self.assertFalse(fest_admin.has_view_permission(req_mgr))
        self.assertFalse(fest_admin.has_add_permission(req_mgr))
        self.assertFalse(fest_admin.has_change_permission(req_mgr))
        self.assertFalse(fest_admin.has_delete_permission(req_mgr))

    def test_tenant_admin_get_queryset(self):
        prog_admin = studentdata(Program, self.site)

        # Superuser gets everything
        req_super = self.factory.get('/admin/controller/program/')
        req_super.user = self.superuser
        self.assertEqual(prog_admin.get_queryset(req_super).count(), 2)

        # Manager1 only gets prog1
        req_mgr1 = self.factory.get('/admin/controller/program/')
        req_mgr1.user = self.manager1
        qs1 = prog_admin.get_queryset(req_mgr1)
        self.assertEqual(qs1.count(), 1)
        self.assertEqual(qs1.first(), self.prog1)

        # Manager2 only gets prog2
        req_mgr2 = self.factory.get('/admin/controller/program/')
        req_mgr2.user = self.manager2
        qs2 = prog_admin.get_queryset(req_mgr2)
        self.assertEqual(qs2.count(), 1)
        self.assertEqual(qs2.first(), self.prog2)

    def test_tenant_admin_save_model_auto_fest(self):
        prog_admin = studentdata(Program, self.site)
        new_prog = Program(code="P3", name="Prog 3")  # no fest assigned

        req_mgr1 = self.factory.post('/admin/controller/program/add/')
        req_mgr1.user = self.manager1

        prog_admin.save_model(req_mgr1, new_prog, None, False)
        self.assertEqual(new_prog.fest, self.fest1)

    def test_tenant_child_admin_get_queryset(self):
        auction_state1 = LiveAuctionState.objects.create(student=self.student1, is_active=True)
        auction_state2 = LiveAuctionState.objects.create(student=self.student2, is_active=True)

        auction_admin = LiveAuctionStateAdmin(LiveAuctionState, self.site)

        # Superuser gets everything
        req_super = self.factory.get('/admin/controller/liveauctionstate/')
        req_super.user = self.superuser
        self.assertEqual(auction_admin.get_queryset(req_super).count(), 2)

        # Manager1 only gets state1
        req_mgr1 = self.factory.get('/admin/controller/liveauctionstate/')
        req_mgr1.user = self.manager1
        qs1 = auction_admin.get_queryset(req_mgr1)
        self.assertEqual(qs1.count(), 1)
        self.assertEqual(qs1.first(), auction_state1)

    def test_tenant_admin_formfield_for_foreignkey(self):
        auction_admin = LiveAuctionStateAdmin(LiveAuctionState, self.site)
        db_field = LiveAuctionState._meta.get_field('student')

        req_mgr1 = self.factory.get('/admin/controller/liveauctionstate/add/')
        req_mgr1.user = self.manager1

        formfield = auction_admin.formfield_for_foreignkey(db_field, req_mgr1)
        qs = formfield.queryset
        self.assertEqual(qs.count(), 1)
        self.assertEqual(qs.first(), self.student1)

    def test_fest_user_admin_get_queryset(self):
        from controller.admin import FestUserAdmin
        user_admin = FestUserAdmin(User, self.site)
        
        # Superuser gets everything (super, manager1, manager2)
        req_super = self.factory.get('/admin/auth/user/')
        req_super.user = self.superuser
        self.assertEqual(user_admin.get_queryset(req_super).count(), 3)
        
        # Manager1 only gets manager1 (since they manage fest1 and manager1 is associated with it, and no student users are registered yet)
        req_mgr1 = self.factory.get('/admin/auth/user/')
        req_mgr1.user = self.manager1
        qs1 = user_admin.get_queryset(req_mgr1)
        self.assertEqual(qs1.count(), 1)
        self.assertEqual(qs1.first(), self.manager1)

    def test_global_fest_data_context_processor(self):
        from controller.context_processors import global_fest_data
        request = self.factory.get('/')
        context = global_fest_data(request)
        self.assertIn('ACTIVE_FEST', context)
        self.assertEqual(context['ACTIVE_FEST'], self.fest1)

    def test_manager_active_fest_fallback(self):
        from controller.views import get_active_fest_for_user
        req = self.factory.get('/')
        req.user = self.manager2  # manager2 is assigned to self.fest2 which has is_active_fest=False
        resolved_fest = get_active_fest_for_user(req)
        # Should fall back to self.fest2 (since self.fest1 is the globally active one)
        self.assertEqual(resolved_fest, self.fest2)

    def test_controller_active_fest_fallback(self):
        from controller.views import get_active_fest_for_user
        from django.contrib.auth.models import Group
        controller_user = User.objects.create_user(username='controller1', password='password123')
        controller_group, _ = Group.objects.get_or_create(name='Controller')
        controller_user.groups.add(controller_group)
        self.fest2.controllers.add(controller_user)

        req = self.factory.get('/')
        req.user = controller_user
        resolved_fest = get_active_fest_for_user(req)
        # Should return self.fest2
        self.assertEqual(resolved_fest, self.fest2)

    def test_leader_active_fest_fallback(self):
        from controller.views import get_active_fest_for_user
        from controller.models import LeaderProfile
        from django.contrib.auth.models import Group
        leader_user = User.objects.create_user(username='leader1', password='password123')
        leader_group, _ = Group.objects.get_or_create(name='Leader')
        leader_user.groups.add(leader_group)
        LeaderProfile.objects.create(user=leader_user, fest=self.fest2, house='Red')

        req = self.factory.get('/')
        req.user = leader_user
        resolved_fest = get_active_fest_for_user(req)
        # Should return self.fest2
        self.assertEqual(resolved_fest, self.fest2)

    def test_get_fest_filter_restrictions(self):
        from controller.views import get_fest_filter
        from django.db.models import Q
        # For manager2 (restricted)
        req_mgr2 = self.factory.get('/')
        req_mgr2.user = self.manager2
        q_filter = get_fest_filter(req_mgr2, self.fest2)
        # Should be Q(fest=self.fest2)
        self.assertEqual(q_filter, Q(fest=self.fest2))

        # For superuser (unrestricted)
        req_super = self.factory.get('/')
        req_super.user = self.superuser
        q_filter_super = get_fest_filter(req_super, self.fest2)
        # Should be Q(fest=self.fest2) | Q(fest__isnull=True)
        self.assertEqual(q_filter_super, Q(fest=self.fest2) | Q(fest__isnull=True))
