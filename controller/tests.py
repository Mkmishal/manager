from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth.models import User, Group
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from decimal import Decimal
from controller.models import Fest, SystemSetting, Program, Student, ProgramParticipant, ParticipationRule, LiveAuctionState, BidLog, LeaderProfile, Category, JudgeProfile, PriorityOption, JudgePriority, ProgramJudge, Score, Result, GradeRule, PointSchema, Venue
from controller.views import assign_student_program_ajax
from controller.services import run_auto_assigner, calculate_and_save_points

class AdminSettingCRUDTests(TestCase):
    def setUp(self):
        # Create active fest
        self.fest = Fest.objects.create(name="Test Fest", is_active_fest=True)
        # Create admin user
        self.admin_user = User.objects.create_user(username='mishu_test', password='password123')
        self.admin_group, _ = Group.objects.get_or_create(name='Admin')
        self.admin_user.groups.add(self.admin_group)
        
        # Log in
        self.client = Client()
        self.client.login(username='mishu_test', password='password123')

    def test_dashboard_context(self):
        # Access dashboard
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertIn('settings_sections', response.context)
        self.assertIn('settings_categories', response.context)

    def test_update_bidding_config_with_duration(self):
        post_data = {
            'update_bidding_config': '1',
            'min_bid': '1500',
            'bid_confirmation_duration': '25'
        }
        response = self.client.post(reverse('dashboard'), data=post_data)
        self.assertRedirects(response, reverse('dashboard'))
        
        setting = Fest.objects.get(is_active_fest=True)
        self.assertEqual(setting.min_bid_amount, 1500)
        self.assertEqual(setting.bid_confirmation_duration, 25)

    def test_add_setting(self):
        post_data = {
            'setting_type_field': 'section',
            'section': 'test_sec_value'
        }
        response = self.client.post(reverse('add_setting'), data=post_data)
        self.assertRedirects(response, reverse('dashboard'))
        
        # Verify DB entry
        setting = SystemSetting.objects.get(setting_type='OTHER', key='section', value='test_sec_value')
        self.assertEqual(setting.value, 'test_sec_value')

    def test_edit_setting(self):
        # Create setting first
        setting = SystemSetting.objects.create(setting_type='OTHER', key='section', value='old_sec')
        post_data = {
            'setting_type_field': 'section',
            'section': 'new_sec'
        }
        response = self.client.post(reverse('edit_setting', args=[setting.id]), data=post_data)
        self.assertRedirects(response, reverse('dashboard'))
        
        # Verify updated entry
        setting.refresh_from_db()
        self.assertEqual(setting.value, 'new_sec')

    def test_delete_setting(self):
        Fest.objects.get(is_active_fest=True)
        setting = SystemSetting.objects.create(setting_type='OTHER', key='section', value='to_delete')
        
        response = self.client.post(reverse('delete_setting', args=[setting.id]))
        self.assertRedirects(response, reverse('dashboard'))
        
        # Verify setting is deleted
        with self.assertRaises(SystemSetting.DoesNotExist):
            SystemSetting.objects.get(id=setting.id)

    def test_add_fest_name_and_house_setting(self):
        # 1. Test Fest Name
        post_data_fest = {
            'setting_type_field': 'fest_name',
            'fest_name': 'My Fest 2026'
        }
        response = self.client.post(reverse('add_setting'), data=post_data_fest)
        self.assertRedirects(response, reverse('dashboard'))
        setting_fest = SystemSetting.objects.get(setting_type='FEST_NAME')
        self.assertEqual(setting_fest.value, 'My Fest 2026')

        # 2. Test House
        post_data_house = {
            'setting_type_field': 'house',
            'house': 'Gryffindor'
        }
        response = self.client.post(reverse('add_setting'), data=post_data_house)
        self.assertRedirects(response, reverse('dashboard'))
        setting_house = SystemSetting.objects.get(setting_type='HOUSE')
        self.assertEqual(setting_house.value, 'Gryffindor')

    def test_edit_fest_name_and_house_setting(self):
        # 1. Test Fest Name
        setting_fest = SystemSetting.objects.create(setting_type='FEST_NAME', key='fest_name', value='Old Fest')
        post_data_fest = {
            'setting_type_field': 'fest_name',
            'fest_name': 'New Fest'
        }
        response = self.client.post(reverse('edit_setting', args=[setting_fest.id]), data=post_data_fest)
        self.assertRedirects(response, reverse('dashboard'))
        setting_fest.refresh_from_db()
        self.assertEqual(setting_fest.value, 'New Fest')

        # 2. Test House
        setting_house = SystemSetting.objects.create(setting_type='HOUSE', key='house', value='Slytherin')
        post_data_house = {
            'setting_type_field': 'house',
            'house': 'Hufflepuff'
        }
        response = self.client.post(reverse('edit_setting', args=[setting_house.id]), data=post_data_house)
        self.assertRedirects(response, reverse('dashboard'))
        setting_house.refresh_from_db()
        self.assertEqual(setting_house.value, 'Hufflepuff')


class UserManagementTests(TestCase):
    def setUp(self):
        self.fest = Fest.objects.create(name="Test Fest", start_date="2026-07-22", is_active_fest=True)
        self.admin_user = User.objects.create_user(username='mishu_admin', password='password123', is_staff=True)
        self.admin_group, _ = Group.objects.get_or_create(name='Admin')
        self.admin_user.groups.add(self.admin_group)
        
        self.client = Client()
        self.client.login(username='mishu_admin', password='password123')

    def test_create_user(self):
        post_data = {
            'username': 'new_user',
            'first_name': 'New',
            'email': 'new@example.com',
            'house': 'None',
            'number': '1234567890',
            'group': 'Leader',
            'amount': '5000'
        }
        response = self.client.post(reverse('create_user'), data=post_data)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])
        
        # Verify user and leader profile creation
        user = User.objects.get(username='new_user')
        self.assertEqual(user.first_name, 'New')
        self.assertEqual(user.last_name, '1234567890')
        self.assertIsNone(user.leader_profiles.first().house)
        self.assertEqual(user.leader_profiles.first().amount, 5000)

    def test_edit_user(self):
        # Create user and leader profile first
        user = User.objects.create_user(username='to_edit', first_name='OldName')
        from controller.models import LeaderProfile
        student = LeaderProfile.objects.create(user=user, fest=self.fest, house='OldHouse', amount=1000)
        
        post_data = {
            'username': 'edited_user',
            'email': 'edited@example.com',
            'first_name': 'NewName',
            'last_name': '0987654321',
            'house': 'none',
            'amount': '6000',
            'is_active': 'on',
            'groups': 'Leader'
        }
        response = self.client.post(reverse('edit_user', args=[user.id]), data=post_data)
        self.assertRedirects(response, reverse('users'))
        
        user.refresh_from_db()
        student.refresh_from_db()
        self.assertEqual(user.username, 'edited_user')
        self.assertEqual(user.first_name, 'NewName')
        self.assertIsNone(student.house)
        self.assertEqual(student.amount, 6000)


class ProgramCRUDTests(TestCase):
    def setUp(self):
        self.fest = Fest.objects.create(name="Test Fest", start_date="2026-07-22", is_active_fest=True)
        self.admin_user = User.objects.create_user(username='mishu_admin', password='password123', is_staff=True)
        self.admin_group, _ = Group.objects.get_or_create(name='Admin')
        self.admin_user.groups.add(self.admin_group)
        
        SystemSetting.objects.create(setting_type='MODE', key='mode', value='Offline', fest=self.fest)
        SystemSetting.objects.create(setting_type='MODE', key='mode', value='Online', fest=self.fest)
        
        self.client = Client()
        self.client.login(username='mishu_admin', password='password123')

    def test_add_program(self):
        post_data = {
            'code': 'P99',
            'name': 'New Program',
            'mode': 'Offline',
            'category': '',
            'section': '',
            'type': '',
            'skill': '',
            'is_quiz': False,
            'event_duration': '60',
            'count': '1',
            'mlm_count': 1,
            'urd_count': 1,
            'group_count': 1,
            'program_duration': '60',
            'date': '2026-07-16'
        }
        response = self.client.post(reverse('add_program'), data=post_data)
        self.assertEqual(response.status_code, 200)
        if not response.json().get('success'):
            print("ADD PROGRAM ERROR MESSAGE:", response.json())
        self.assertTrue(response.json()['success'])
        
        # Verify db
        prog = Program.objects.get(code='P99')
        self.assertEqual(prog.name, 'New Program')
        self.assertEqual(prog.event_duration, '60')

    def test_edit_program(self):
        prog = Program.objects.create(code='P1', name='Old Program')
        post_data = {
            'code': 'P1_new',
            'name': 'Updated Program',
            'mode': 'Online',
            'category': '',
            'section': '',
            'type': '',
            'skill': '',
            'is_quiz': True,
            'event_duration': '90',
            'count': '2',
            'mlm_count': 2,
            'urd_count': 2,
            'group_count': 2,
            'program_duration': '90',
            'date': '2026-07-16'
        }
        response = self.client.post(reverse('edit_program', args=[prog.id]), data=post_data)
        self.assertRedirects(response, reverse('program'))
        
        prog.refresh_from_db()
        self.assertEqual(prog.code, 'P1_new')
        self.assertEqual(prog.name, 'Updated Program')
        self.assertTrue(prog.is_quiz)

    def test_delete_program(self):
        prog = Program.objects.create(code='P3', name='To Delete')
        response = self.client.post(reverse('delete_program', args=[prog.id]))
        self.assertRedirects(response, reverse('program'))
        
        with self.assertRaises(Program.DoesNotExist):
            Program.objects.get(id=prog.id)

    def test_delete_multiple_programs(self):
        prog1 = Program.objects.create(code='P101', name='Prog 1')
        prog2 = Program.objects.create(code='P102', name='Prog 2')
        prog3 = Program.objects.create(code='P103', name='Prog 3')
        
        response = self.client.post(
            reverse('delete_multiple_programs'),
            data={'ids': [prog1.id, prog2.id]},
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])
        
        self.assertFalse(Program.objects.filter(id=prog1.id).exists())
        self.assertFalse(Program.objects.filter(id=prog2.id).exists())
        self.assertTrue(Program.objects.filter(id=prog3.id).exists())
        
        self.client.logout()
        response = self.client.post(
            reverse('delete_multiple_programs'),
            data={'ids': [prog3.id]},
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Program.objects.filter(id=prog3.id).exists())

    def test_export_programs_template(self):
        response = self.client.get(reverse('export_programs_template'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

    def test_import_programs(self):
        import io
        import tablib
        headers = [
            'code', 'name', 'mode', 'category',
            'section', 'type', 'skill', 'program_duration',
            'event_duration', 'count', 'mlm_count', 'urd_count',
            'group_count', 'is_quiz', 'date'
        ]
        data = [
            ('P200', 'Imported Program', 'Offline', 'Cat A', 'Sec A', 'Type A', 'Skill A', '60', '60', '1', 1, 1, 1, False, '2026-07-20')
        ]
        dataset = tablib.Dataset(*data, headers=headers)
        excel_file = io.BytesIO(dataset.export('xlsx'))
        excel_file.name = 'programs.xlsx'

        response = self.client.post(reverse('import_programs'), {'excel_file': excel_file})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])

        prog = Program.objects.get(code='P200')
        self.assertEqual(prog.name, 'Imported Program')
        self.assertEqual(prog.date.strftime('%Y-%m-%d'), '2026-07-20')


class StudentCRUDTests(TestCase):
    def setUp(self):
        self.fest = Fest.objects.create(name="Test Fest", is_active_fest=True)
        self.admin_user = User.objects.create_user(username='mishu_admin', password='password123', is_staff=True)
        self.admin_group, _ = Group.objects.get_or_create(name='Admin')
        self.controller_group, _ = Group.objects.get_or_create(name='Controller')
        self.admin_user.groups.add(self.admin_group, self.controller_group)
        
        self.client = Client()
        self.client.login(username='mishu_admin', password='password123')

    def test_add_student(self):
        post_data = {
            'adno': 'S001',
            'name': 'John Doe',
            'father': 'Richard Doe',
            'section': '',
            'locality': 'Locality A',
            'state': 'State B',
            'village': 'Village C',
            'grade': 'U1',
            'chest_number': 'CH01',
            'house': 'Red House',
            'category': '',
            'point': 10
        }
        response = self.client.post(reverse('add_student'), data=post_data)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])
        
        # Verify db
        student = Student.objects.get(adno='S001')
        self.assertEqual(student.name, 'John Doe')
        self.assertEqual(student.point, 10)
        self.assertEqual(student.chest_number, 'CH01')

    def test_edit_student(self):
        student = Student.objects.create(adno='S002', name='Original Name')
        post_data = {
            'adno': 'S2NEW',
            'name': 'Updated Name',
            'father': 'Father Name',
            'section': '',
            'locality': 'Locality X',
            'state': 'State Y',
            'village': 'Village Z',
            'grade': 'U2',
            'chest_number': 'CH02',
            'house': 'Blue House',
            'category': '',
            'point': 20
        }
        response = self.client.post(reverse('edit_student', args=[student.id]), data=post_data)
        from django.contrib.messages import get_messages
        msgs = [msg.message for msg in get_messages(response.wsgi_request)]
        if msgs:
            print("EDIT STUDENT MESSAGES:", msgs)
        self.assertRedirects(response, reverse('participants'))
        
        student.refresh_from_db()
        self.assertEqual(student.adno, 'S2NEW')
        self.assertEqual(student.name, 'Updated Name')
        self.assertEqual(student.point, 20)

    def test_delete_student(self):
        student = Student.objects.create(adno='S003', name='To Delete')
        response = self.client.post(reverse('delete_participant', args=[student.id]))
        self.assertRedirects(response, reverse('participants'))
        
        with self.assertRaises(Student.DoesNotExist):
            Student.objects.get(id=student.id)

    def test_delete_multiple_students(self):
        s1 = Student.objects.create(adno='S101', name='Stud 1')
        s2 = Student.objects.create(adno='S102', name='Stud 2')
        s3 = Student.objects.create(adno='S103', name='Stud 3')
        
        response = self.client.post(
            reverse('delete_multiple_participants'),
            data={'ids': [s1.id, s2.id]},
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])
        
        self.assertFalse(Student.objects.filter(id=s1.id).exists())
        self.assertFalse(Student.objects.filter(id=s2.id).exists())
        self.assertTrue(Student.objects.filter(id=s3.id).exists())
        
        self.client.logout()
        response = self.client.post(
            reverse('delete_multiple_participants'),
            data={'ids': [s3.id]},
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Student.objects.filter(id=s3.id).exists())

    def test_export_template(self):
        response = self.client.get(reverse('export_students_template'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

    def test_export_students_excel(self):
        Student.objects.create(adno='S009', name='Export Test', grade='G1', house='House Test')
        response = self.client.get(reverse('export_students_excel'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        self.assertIn('attachment; filename=students.xlsx', response['Content-Disposition'])


class AuctionTests(TestCase):
    def setUp(self):
        # Create active fest
        self.setting = Fest.objects.create(name="Test Fest", start_date="2026-07-22", is_active_fest=True, auction_active=True)
        
        # Create leader user
        self.leader_user = User.objects.create_user(username='leader_user', password='password123')
        self.leader_group, _ = Group.objects.get_or_create(name='Leader')
        self.leader_user.groups.add(self.leader_group)
        
        # Create some students with different grades
        Student.objects.create(adno='S01', name='Alice', grade='U1')
        Student.objects.create(adno='S02', name='Bob', grade='U2')
        Student.objects.create(adno='S03', name='Charlie', grade='U1', house='LeaderHouse') # already assigned
        
        self.client = Client()
        
    def test_get_unassigned_students_specific_grade(self):
        # Set selected grade to U1
        self.setting.selected_grade = 'U1'
        self.setting.save()
        
        self.client.login(username='leader_user', password='password123')
        response = self.client.get(reverse('unassigned_students_partial'))
        self.assertEqual(response.status_code, 200)
        
        # Should contain Alice (U1 unassigned) but not Bob (U2) nor Charlie (assigned)
        self.assertContains(response, 'Alice')
        self.assertNotContains(response, 'Bob')
        self.assertNotContains(response, 'Charlie')
        
    def test_get_unassigned_students_all_grades(self):
        # Set selected grade to All
        self.setting.selected_grade = 'All'
        self.setting.save()
        
        self.client.login(username='leader_user', password='password123')
        response = self.client.get(reverse('unassigned_students_partial'))
        self.assertEqual(response.status_code, 200)
        
        # Should contain both Alice (U1) and Bob (U2) but not Charlie (assigned)
        self.assertContains(response, 'Alice')
        self.assertContains(response, 'Bob')
        self.assertNotContains(response, 'Charlie')

    def test_assign_student_uses_username_when_no_house_configured(self):
        self.client.login(username='leader_user', password='password123')
        alice = Student.objects.get(adno='S01')
        
        response = self.client.post(reverse('assign_student'), data={'student_id': alice.id})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])
        
        alice.refresh_from_db()
        self.assertEqual(alice.house, 'leader_user')

    def test_assign_student_uses_custom_house_when_configured(self):
        # Create student profile for leader_user and assign house
        LeaderProfile.objects.create(user=self.leader_user, fest=self.setting, house='Gryffindor')
        
        self.client.login(username='leader_user', password='password123')
        alice = Student.objects.get(adno='S01')
        
        response = self.client.post(reverse('assign_student'), data={'student_id': alice.id})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])
        
        alice.refresh_from_db()
        self.assertEqual(alice.house, 'Gryffindor')

    def test_grouped_students_partial_groups_by_custom_house(self):
        # Create student profile for leader_user and assign house
        LeaderProfile.objects.create(user=self.leader_user, fest=self.setting, house='Gryffindor')
        
        # Assign Alice to Gryffindor
        alice = Student.objects.get(adno='S01')
        alice.house = 'Gryffindor'
        alice.save()
        
        self.client.login(username='leader_user', password='password123')
        response = self.client.get(reverse('grouped_students_partial'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Gryffindor')
        self.assertContains(response, 'Alice')

    def test_assign_student_with_bidding_mode_on(self):
        from django.utils import timezone
        from datetime import timedelta
        # Enable bidding_mode
        self.setting.bidding_mode = True
        self.setting.min_bid_amount = 100
        self.setting.save()

        # Create student profile for leader_user and give them budget
        leader_student = LeaderProfile.objects.create(user=self.leader_user, fest=self.setting, house='Gryffindor', amount=1000)

        self.client.login(username='leader_user', password='password123')
        alice = Student.objects.get(adno='S01')

        response = self.client.post(reverse('assign_student'), data={'student_id': alice.id, 'bid': '150'})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])

        # Verify active auction state is set
        state = LiveAuctionState.objects.filter(is_active=True).first()
        self.assertIsNotNone(state)
        self.assertEqual(state.student, alice)
        self.assertEqual(state.current_highest_amount, 150)
        self.assertEqual(state.current_highest_bidder, self.leader_user)

        # Verify bid log was created
        log = BidLog.objects.filter(student=alice).first()
        self.assertIsNotNone(log)
        self.assertEqual(log.amount, 150)
        self.assertEqual(log.leader, self.leader_user)

        # Verify student not assigned yet
        alice.refresh_from_db()
        self.assertIsNone(alice.house)

        # Verify budget not deducted yet
        leader_student.refresh_from_db()
        self.assertEqual(leader_student.amount, 1000)

        # Fast forward time to expire active bid
        state.expires_at = timezone.now() - timedelta(seconds=1)
        state.save()

        # Poll the page to trigger check_active_bid_status
        self.client.get(reverse('unassigned_students_partial'))

        # Verify student is now assigned and budget is deducted
        alice.refresh_from_db()
        self.assertEqual(alice.house, 'Gryffindor')
        self.assertEqual(alice.amount, 150)

        leader_student.refresh_from_db()
        self.assertEqual(leader_student.amount, 850)

        state.refresh_from_db()
        self.assertFalse(state.is_active)

    def test_assign_student_with_bidding_mode_off(self):
        # Disable bidding_mode
        self.setting.bidding_mode = False
        self.setting.save()

        self.client.login(username='leader_user', password='password123')
        alice = Student.objects.get(adno='S01')
        alice.amount = 10
        alice.save()

        response = self.client.post(reverse('assign_student'), data={'student_id': alice.id, 'bid': '150'})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])

        alice.refresh_from_db()
        self.assertEqual(alice.amount, 10) # should remain unchanged

    def test_assign_student_insufficient_budget(self):
        self.setting.bidding_mode = True
        self.setting.save()

        # Leader has small budget
        LeaderProfile.objects.create(user=self.leader_user, fest=self.setting, house='Gryffindor', amount=100)

        self.client.login(username='leader_user', password='password123')
        alice = Student.objects.get(adno='S01')

        response = self.client.post(reverse('assign_student'), data={'student_id': alice.id, 'bid': '150'})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['success'])
        self.assertEqual(response.json()['error'], 'Insufficient budget! You only have 100 rs left.')

    def test_get_unassigned_students_headers(self):
        # Set bidding mode and min bid amount
        self.setting.bidding_mode = True
        self.setting.min_bid_amount = 50000
        self.setting.save()

        # Create leader student profile and budget
        LeaderProfile.objects.create(user=self.leader_user, fest=self.setting, house='Gryffindor', amount=15000)

        self.client.login(username='leader_user', password='password123')
        response = self.client.get(reverse('unassigned_students_partial'))
        self.assertEqual(response.status_code, 200)
        
        # Verify custom headers are set and correct
        self.assertEqual(response.headers.get('X-Bidding-Mode'), 'true')
        self.assertEqual(response.headers.get('X-Min-Bid-Amount'), '50000')
        self.assertEqual(response.headers.get('X-Leader-Amount'), '15000')

    def test_get_unassigned_students_headers_with_bid_duration(self):
        self.setting.bidding_mode = True
        self.setting.min_bid_amount = 2000
        self.setting.bid_confirmation_duration = 35
        self.setting.save()

        LeaderProfile.objects.create(user=self.leader_user, fest=self.setting, house='Gryffindor', amount=10000)

        self.client.login(username='leader_user', password='password123')
        response = self.client.get(reverse('unassigned_students_partial'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get('X-Bid-Confirmation-Duration'), '35')

    def test_assign_student_with_configurable_bid_duration(self):
        from django.utils import timezone
        from datetime import timedelta
        
        self.setting.bidding_mode = True
        self.setting.min_bid_amount = 200
        self.setting.bid_confirmation_duration = 45
        self.setting.save()

        leader_student = LeaderProfile.objects.create(user=self.leader_user, fest=self.setting, house='Gryffindor', amount=1000)

        self.client.login(username='leader_user', password='password123')
        alice = Student.objects.get(adno='S01')

        response = self.client.post(reverse('assign_student'), data={'student_id': alice.id, 'bid': '250'})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])

        state = LiveAuctionState.objects.filter(is_active=True).first()
        self.assertIsNotNone(state)
        self.assertEqual(state.current_highest_amount, 250)
        
        # Verify expires_at is roughly now + 45 seconds
        expires = state.expires_at
        expected_expires = timezone.now() + timedelta(seconds=45)
        self.assertAlmostEqual((expires - expected_expires).total_seconds(), 0, delta=2)

    def test_bidding_reserve_budget_restriction(self):
        # Setup settings
        self.setting.bidding_mode = True
        self.setting.min_bid_amount = 1000
        self.setting.avg_biddable_count = 3
        self.setting.save()

        # Create leader student with Gryffindor house and 5000 budget
        leader_student = LeaderProfile.objects.create(user=self.leader_user, fest=self.setting, house='Gryffindor', amount=5000)

        self.client.login(username='leader_user', password='password123')
        alice = Student.objects.get(adno='S01')
        bob = Student.objects.get(adno='S02')

        # 1. First bid (assigned_count = 0)
        # Bidding 3500: remaining is 1500, but required reserve is 2 * 1000 = 2000. Should fail.
        response = self.client.post(reverse('assign_student'), data={'student_id': alice.id, 'bid': '3500'})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['success'])
        self.assertIn('reserve of at least 2000', response.json()['error'])

        # Bidding 3000: remaining is 2000 >= 2000. Should succeed.
        response = self.client.post(reverse('assign_student'), data={'student_id': alice.id, 'bid': '3000'})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])

        # Finalize/assign Alice to Gryffindor to increase assigned_count to 1
        alice.house = 'Gryffindor'
        alice.amount = 3000
        alice.save()
        
        # Deduct leader's budget by 3000. Leader now has 2000.
        leader_student.amount = 2000
        leader_student.save()

        # Clear active auction state
        LiveAuctionState.objects.all().delete()

        # 2. Second bid (assigned_count = 1)
        # Bidding 1500: remaining is 500, but required reserve is 1 * 1000 = 1000. Should fail.
        response = self.client.post(reverse('assign_student'), data={'student_id': bob.id, 'bid': '1500'})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['success'])
        self.assertIn('reserve of at least 1000', response.json()['error'])

        # Bidding 1000: remaining is 1000 >= 1000. Should succeed.
        response = self.client.post(reverse('assign_student'), data={'student_id': bob.id, 'bid': '1000'})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])

    def test_selection_round_turn_enforcement_and_advancement(self):
        # Create second leader user
        leader_user_2 = User.objects.create_user(username='leader_user_2', password='password123')
        leader_user_2.groups.add(self.leader_group)

        # Enable selection round mode, disable bidding
        self.setting.bidding_mode = False
        self.setting.selection_round_active = True
        self.setting.current_round = 1
        self.setting.current_turn_step = 0
        self.setting.save()

        # Get list of leaders ordered by ID: self.leader_user and leader_user_2
        leaders = list(User.objects.filter(groups__name='Leader').order_by('id'))
        first_leader = leaders[0]
        second_leader = leaders[1]

        alice = Student.objects.get(adno='S01')
        bob = Student.objects.get(adno='S02')

        # Log in as the second leader when it is the first leader's turn
        self.client.login(username=second_leader.username, password='password123')
        response = self.client.post(reverse('assign_student'), data={'student_id': alice.id})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['success'])
        self.assertEqual(response.json()['error'], "It is not your turn to select.")

        # Log in as the first leader and select Alice
        self.client.login(username=first_leader.username, password='password123')
        response = self.client.post(reverse('assign_student'), data={'student_id': alice.id})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])

        # Verify Alice is assigned to first leader's house
        alice.refresh_from_db()
        self.assertEqual(alice.house, first_leader.username)

        # Verify turn has advanced to the second leader
        self.setting.refresh_from_db()
        self.assertEqual(self.setting.current_turn_step, 1)
        self.assertEqual(self.setting.current_round, 1)

        # Verify first leader cannot select Bob now (since it is second leader's turn)
        response = self.client.post(reverse('assign_student'), data={'student_id': bob.id})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['success'])

        # Log in as second leader and select Bob
        self.client.login(username=second_leader.username, password='password123')
        response = self.client.post(reverse('assign_student'), data={'student_id': bob.id})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])

        # Verify Bob is assigned
        bob.refresh_from_db()
        self.assertEqual(bob.house, second_leader.username)

        # Verify round has advanced and turn step reset
        self.setting.refresh_from_db()
        self.assertEqual(self.setting.current_turn_step, 0)
        self.assertEqual(self.setting.current_round, 2)

    def test_skip_turn_selection_round(self):
        # Create second leader user
        leader_user_2 = User.objects.create_user(username='leader_user_2', password='password123')
        leader_user_2.groups.add(self.leader_group)

        # Enable selection round mode, disable bidding
        self.setting.bidding_mode = False
        self.setting.selection_round_active = True
        self.setting.current_round = 1
        self.setting.current_turn_step = 0
        self.setting.save()

        leaders = list(User.objects.filter(groups__name='Leader').order_by('id'))
        first_leader = leaders[0]
        second_leader = leaders[1]

        # Try to skip turn with second leader (not their turn)
        self.client.login(username=second_leader.username, password='password123')
        response = self.client.post(reverse('skip_turn'))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['success'])

        # Skip turn with first leader (their turn)
        self.client.login(username=first_leader.username, password='password123')
        response = self.client.post(reverse('skip_turn'))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])

        # Verify turn advanced to second leader
        self.setting.refresh_from_db()
        self.assertEqual(self.setting.current_turn_step, 1)
        self.assertEqual(self.setting.current_round, 1)

    def test_manual_leader_order(self):
        # Create second leader user
        leader_user_2 = User.objects.create_user(username='leader_user_2', password='password123')
        leader_user_2.groups.add(self.leader_group)

        # Enable selection round mode, disable bidding
        self.setting.bidding_mode = False
        self.setting.selection_round_active = True
        self.setting.current_round = 1
        self.setting.current_turn_step = 0
        
        # Save a manual order: second leader first, first leader second
        leaders = list(User.objects.filter(groups__name='Leader').order_by('id'))
        first_leader = leaders[0]
        second_leader = leaders[1]
        self.setting.leader_order = f"{second_leader.id},{first_leader.id}"
        self.setting.save()

        alice = Student.objects.get(adno='S01')

        # Log in as the first leader (historically database order 0, but custom position 2)
        self.client.login(username=first_leader.username, password='password123')
        response = self.client.post(reverse('assign_student'), data={'student_id': alice.id})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['success'])
        self.assertEqual(response.json()['error'], "It is not your turn to select.")

        # Log in as the second leader (custom position 1) and select Alice
        self.client.login(username=second_leader.username, password='password123')
        response = self.client.post(reverse('assign_student'), data={'student_id': alice.id})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])

        # Verify Alice is assigned to second leader's house
        alice.refresh_from_db()
        self.assertEqual(alice.house, second_leader.username)

    def test_assign_students_grid_view_and_post(self):
        # Create a staff user
        admin_user = User.objects.create_user(username='admin_test', password='password123', is_staff=True)
        self.client.login(username='admin_test', password='password123')

        # Check page access
        response = self.client.get(reverse('assign_students'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Candidate Registration")

        # Create a Student and a Program in the same category
        student = Student.objects.create(
            name="Grid Student",
            adno="GS1",
            category="THANIYA-URD",
            house="leader_user"
        )
        program = Program.objects.create(
            code="P100",
            name="Grid Program",
            category="THANIYA-URD"
        )

        # Get grid page for this house
        response = self.client.get(reverse('assign_students') + "?house=leader_user")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Category: THANIYA-URD")
        self.assertContains(response, "Grid Student")
        self.assertContains(response, "Grid Program")

        # Submit checkbox assignment
        post_data = {
            f"assign_{student.id}_{program.id}": "on"
        }
        response = self.client.post(reverse('assign_students') + "?house=leader_user", data=post_data)
        self.assertEqual(response.status_code, 302)

        # Verify entry created
        self.assertTrue(ProgramParticipant.objects.filter(participant=student, program=program).exists())

        # Submit empty to delete entry
        response = self.client.post(reverse('assign_students') + "?house=leader_user", data={})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(ProgramParticipant.objects.filter(participant=student, program=program).exists())

    def test_assign_students_registration_inactive_prevents_leader_edits(self):
        # Create leader user
        leader_user_2 = User.objects.create_user(username='leader_user_2', password='password123')
        leader_user_2.groups.add(self.leader_group)

        # Set candidate registration active to False
        self.setting.candidate_registration_active = False
        self.setting.save()

        # Create a Student and Program in the same category
        student = Student.objects.create(
            name="Grid Student",
            adno="GS1",
            category="THANIYA-URD",
            house="leader_user_2"
        )
        program = Program.objects.create(
            code="P100",
            name="Grid Program",
            category="THANIYA-URD"
        )

        # Log in as leader
        self.client.login(username='leader_user_2', password='password123')

        # Check grid page can be viewed (GET works)
        response = self.client.get(reverse('assign_students'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Candidate registration is currently closed.")

        # Attempt to save assignments (POST is blocked)
        post_data = {
            f"assign_{student.id}_{program.id}": "on"
        }
        response = self.client.post(reverse('assign_students'), data=post_data)
        self.assertEqual(response.status_code, 302)
        
        # Verify NO ProgramParticipant entry is created
        self.assertFalse(ProgramParticipant.objects.filter(participant=student, program=program).exists())

    def test_assign_students_all_category_program(self):
        # Create a staff user
        admin_user = User.objects.create_user(username='admin_test_all', password='password123', is_staff=True)
        self.client.login(username='admin_test_all', password='password123')

        # Create two students with different categories
        student_junior = Student.objects.create(
            name="Junior Student",
            adno="JS1",
            category="JUNIOR",
            house="leader_user"
        )
        student_senior = Student.objects.create(
            name="Senior Student",
            adno="SS1",
            category="SENIOR",
            house="leader_user"
        )

        # Create a program with category "All"
        program_all = Program.objects.create(
            code="PALL",
            name="All Category Program",
            category="All",
            max_participants=5
        )

        # Get grid page for this house
        response = self.client.get(reverse('assign_students') + "?house=leader_user&category=All")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Category: All")
        self.assertContains(response, "Junior Student")
        self.assertContains(response, "Senior Student")
        self.assertContains(response, "All Category Program")

        # Submit checkbox assignments for both students to the "All" category program
        post_data = {
            f"assign_{student_junior.id}_{program_all.id}": "on",
            f"assign_{student_senior.id}_{program_all.id}": "on"
        }
        response = self.client.post(reverse('assign_students') + "?house=leader_user&category=All", data=post_data)
        self.assertEqual(response.status_code, 302)

        # Verify entries created in db
        self.assertTrue(ProgramParticipant.objects.filter(participant=student_junior, program=program_all).exists())
        self.assertTrue(ProgramParticipant.objects.filter(participant=student_senior, program=program_all).exists())

class ProgramLimitTests(TestCase):
    def setUp(self):
        self.fest = Fest.objects.create(name="Test Fest", start_date="2026-07-22", is_active_fest=True)
        self.cat = Category.objects.create(name="ULA")
        self.student = Student.objects.create(
            name="Limit Test Student",
            adno="LT1",
            category=self.cat,
            fest=self.fest
        )
        self.program_stage = Program.objects.create(
            code="PEXP1",
            name="Stage Program",
            type="individual",
            mode="stage",
            category=self.cat,
            skill="Arts",
            fest=self.fest,
        )
        self.program_off_stage = Program.objects.create(
            code="PEXP2",
            name="Off Stage Program",
            type="individual",
            mode="off-stage",
            category=self.cat,
            skill="Tech",
            fest=self.fest,
        )

        self.client = Client()

    def test_dynamic_validation_is_enforced(self):
        # Create a limit: Max 1 stage program
        limit = ProgramLimit.objects.create(
            fest=self.fest,
            limit_scope="Student",
            program_mode="stage",
            max_count=1
        )

        # First stage program validation should pass
        is_valid, msg = can_student_join_program(self.student, self.program_stage)
        self.assertTrue(is_valid)

        # Enroll student in it
        self.student.enrolled_programs.add(self.program_stage)

        # Create another stage program to check limit
        program_stage_2 = Program.objects.create(
            code="PEXP3",
            name="Another Stage Program",
            type="individual",
            mode="stage",
            category=self.cat,
            fest=self.fest,
        )

        # Second stage program validation should fail
        is_valid, msg = can_student_join_program(self.student, program_stage_2)
        self.assertFalse(is_valid)
        self.assertIn("maximum limit", msg.lower())

        # Off-stage program validation should pass
        is_valid, msg = can_student_join_program(self.student, self.program_off_stage)
        self.assertTrue(is_valid)

    def test_multi_conditional_limit(self):
        # Create a limit: Max 1 Stage + Individual program
        limit = ProgramLimit.objects.create(
            fest=self.fest,
            limit_scope="Student",
            program_mode="stage",
            program_type="individual",
            max_count=1
        )

        # Enroll in one stage individual program
        self.student.enrolled_programs.add(self.program_stage)

        # Create another stage individual program
        program_stage_ind_2 = Program.objects.create(
            code="PEXP4",
            name="Stage Individual 2",
            type="individual",
            mode="stage",
            category=self.cat,
            fest=self.fest,
        )
        is_valid, msg = can_student_join_program(self.student, program_stage_ind_2)
        self.assertFalse(is_valid)

        # Stage GROUP program should still pass (type doesn't match)
        program_stage_group = Program.objects.create(
            code="PEXP5",
            name="Stage Group",
            type="group",
            mode="stage",
            category=self.cat,
            fest=self.fest,
        )
        is_valid, msg = can_student_join_program(self.student, program_stage_group)
        self.assertTrue(is_valid)

    def test_audit_program_limits(self):
        from django.contrib.admin.sites import AdminSite
        from controller.admin import students
        
        # Create a limit: Max 1 stage-mode program
        limit = ProgramLimit.objects.create(
            fest=self.fest,
            limit_scope="Student",
            program_mode="stage",
            max_count=1
        )

        # Instantiate admin class and test action
        site = AdminSite()
        student_admin = students(Student, site)
        
        from django.test import RequestFactory
        factory = RequestFactory()
        request = factory.get('/')
        
        class DummyMessageStorage:
            def add(self, level, message, extra_tags=''):
                pass
        setattr(request, '_messages', DummyMessageStorage())
        
        queryset = Student.objects.filter(pk=self.student.pk)
        
        from unittest.mock import MagicMock
        student_admin.message_user = MagicMock()
        
        # Scenario 1: Student has 0 stage programs (met limit)
        student_admin.audit_program_limits(request, queryset)
        student_admin.message_user.assert_called_once()
        args, kwargs = student_admin.message_user.call_args
        self.assertIn("met their program limits", args[1])

        # Scenario 2: Student has 2 stage programs assigned (exceeded limit of 1)
        self.student.enrolled_programs.add(self.program_stage)
        program_stage_2 = Program.objects.create(
            code="PST9",
            name="Stage Program 2",
            type="individual",
            mode="stage",
            category=self.cat,
            fest=self.fest,
        )
        self.student.enrolled_programs.add(program_stage_2)
        
        student_admin.message_user.reset_mock()
        student_admin.audit_program_limits(request, queryset)
        args, kwargs = student_admin.message_user.call_args
        self.assertIn("exceeded their limits", args[1])
        self.assertIn("limit is 1", args[1])

    def test_rule_crud_views(self):
        admin_user = User.objects.create_user(username='limit_admin_crud', password='password123', is_staff=True)
        from django.contrib.auth.models import Group
        admin_group, _ = Group.objects.get_or_create(name='Admin')
        admin_user.groups.add(admin_group)
        self.client.login(username='limit_admin_crud', password='password123')

        # 1. Test save_participation_rule POST view
        response = self.client.post(reverse('save_participation_rule'), data={
            'name': 'Stage Rule 1',
            'scope': 'Student',
            'min_allowed': '0',
            'max_allowed': '2',
            'programs[]': [self.program_stage.id]
        })
        self.assertEqual(response.status_code, 200)
        
        # Verify rule is created in database
        rule = ParticipationRule.objects.filter(name='Stage Rule 1').first()
        self.assertIsNotNone(rule)
        self.assertEqual(rule.max_allowed, 2)

        # 2. Test edit via save_participation_rule with rule_id
        response = self.client.post(reverse('save_participation_rule'), data={
            'rule_id': str(rule.id),
            'name': 'Stage Rule Updated',
            'scope': 'Student',
            'min_allowed': '0',
            'max_allowed': '3',
            'programs[]': [self.program_stage.id]
        })
        self.assertEqual(response.status_code, 200)
        
        rule.refresh_from_db()
        self.assertEqual(rule.name, 'Stage Rule Updated')
        self.assertEqual(rule.max_allowed, 3)

        # 3. Test delete_participation_rule view
        response = self.client.post(reverse('delete_participation_rule', args=[rule.id]))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(ParticipationRule.objects.filter(id=rule.id).exists())


class FestActiveTests(TestCase):
    def test_only_one_active_fest(self):
        fest1 = Fest.objects.create(name="Fest 1", is_active_fest=True)
        fest2 = Fest.objects.create(name="Fest 2", is_active_fest=True)
        
        fest1.refresh_from_db()
        fest2.refresh_from_db()
        
        self.assertFalse(fest1.is_active_fest)
        self.assertTrue(fest2.is_active_fest)

        fest1.is_active_fest = True
        fest1.save()

        fest1.refresh_from_db()
        fest2.refresh_from_db()

        self.assertTrue(fest1.is_active_fest)
        self.assertFalse(fest2.is_active_fest)


class ParticipationRuleValidationTests(TestCase):
    def setUp(self):
        self.fest = Fest.objects.create(name="Test Fest Rule Val", is_active_fest=True, candidate_registration_active=True)
        self.cat = Category.objects.create(name="Category A", fest=self.fest)
        self.admin = User.objects.create_superuser(username="val_admin", password="password123")
        
        self.student1 = Student.objects.create(name="Alice Val", adno="AV01", house="Emerald", category=self.cat, fest=self.fest)
        self.student2 = Student.objects.create(name="Bob Val", adno="BV02", house="Emerald", category=self.cat, fest=self.fest)
        
        self.prog1 = Program.objects.create(name="Program 1", code="P01", type="SINGLE", mode="STAGE", category=self.cat, fest=self.fest)
        self.prog2 = Program.objects.create(name="Program 2", code="P02", type="SINGLE", mode="STAGE", category=self.cat, fest=self.fest)
        self.prog3 = Program.objects.create(name="Program 3", code="P03", type="SINGLE", mode="STAGE", category=self.cat, fest=self.fest)

    def test_student_scope_rule_validation(self):
        from controller.services import validate_assignment
        from django.core.exceptions import ValidationError

        rule = ParticipationRule.objects.create(
            name="Max 1 Single Stage",
            fest=self.fest,
            scope="Student",
            max_allowed=1
        )
        rule.programs.set([self.prog1, self.prog2])

        # 1st assignment should pass
        validate_assignment(self.student1, self.prog1, "Emerald")
        ProgramParticipant.objects.create(participant=self.student1, program=self.prog1, group_index=1)

        # 2nd assignment in same bucket should fail
        with self.assertRaises(ValidationError) as ctx:
            validate_assignment(self.student1, self.prog2, "Emerald")
        self.assertIn("Alice Val violates rule: Max 1 Single Stage", str(ctx.exception))

    def test_house_scope_rule_validation(self):
        from controller.services import validate_assignment
        from django.core.exceptions import ValidationError

        rule = ParticipationRule.objects.create(
            name="Max 1 Entry Per House",
            fest=self.fest,
            scope="House",
            max_allowed=1
        )
        rule.programs.set([self.prog3])

        # 1st student from Emerald joins
        validate_assignment(self.student1, self.prog3, "Emerald")
        ProgramParticipant.objects.create(participant=self.student1, program=self.prog3, group_index=1)

        # 2nd student from same house should fail
        with self.assertRaises(ValidationError) as ctx:
            validate_assignment(self.student2, self.prog3, "Emerald")
        self.assertIn("Your House violates rule: Max 1 Entry Per House", str(ctx.exception))

    def test_ajax_endpoint_assign_unassign_workflow(self):
        self.client.login(username="val_admin", password="password123")

        rule = ParticipationRule.objects.create(
            name="Strict 1 Stage Limit",
            fest=self.fest,
            scope="Student",
            max_allowed=1
        )
        rule.programs.set([self.prog1, self.prog2])

        # Assign student1 to prog1
        res = self.client.post(reverse("assign_student_program_ajax"), {
            "student_id": self.student1.id,
            "program_id": self.prog1.id,
            "action": "assign",
            "house": "Emerald"
        })
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "success")
        self.assertTrue(ProgramParticipant.objects.filter(participant=self.student1, program=self.prog1).exists())

        # Attempt to assign student1 to prog2 -> 400 error
        res = self.client.post(reverse("assign_student_program_ajax"), {
            "student_id": self.student1.id,
            "program_id": self.prog2.id,
            "action": "assign",
            "house": "Emerald"
        })
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["status"], "error")
        self.assertIn("Alice Val violates rule", res.json()["message"])

        # Unassign student1 from prog1
        res = self.client.post(reverse("assign_student_program_ajax"), {
            "student_id": self.student1.id,
            "program_id": self.prog1.id,
            "action": "unassign",
            "house": "Emerald"
        })
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "success")
        self.assertFalse(ProgramParticipant.objects.filter(participant=self.student1, program=self.prog1).exists())

        # Now assignment to prog2 succeeds
        res = self.client.post(reverse("assign_student_program_ajax"), {
            "student_id": self.student1.id,
            "program_id": self.prog2.id,
            "action": "assign",
            "house": "Emerald"
        })
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "success")
        self.assertTrue(ProgramParticipant.objects.filter(participant=self.student1, program=self.prog2).exists())


class JudgePriorityMatrixTests(TestCase):
    def setUp(self):
        self.fest = Fest.objects.create(name="Matrix Fest", is_active_fest=True)
        self.admin = User.objects.create_superuser(username="matrix_admin", password="password123")
        
        self.teacher_group, _ = Group.objects.get_or_create(name="Teacher")
        self.teacher = User.objects.create_user(username="teacher_t1", password="password123", first_name="T1")
        self.teacher.groups.add(self.teacher_group)
        
        self.option1 = PriorityOption.objects.create(name="Malayalam", option_type="Language", fest=self.fest)
        self.option2 = PriorityOption.objects.create(name="Dance", option_type="Genre", fest=self.fest)

    def test_matrix_views_and_auto_saves(self):
        self.client.login(username="matrix_admin", password="password123")

        # 1. Test GET judge_directory
        res = self.client.get(reverse("judge_directory"))
        self.assertEqual(res.status_code, 200)
        self.assertIn("Judge Priority Matrix", res.content.decode())
        self.assertIn("Malayalam", res.content.decode())
        self.assertIn("Dance", res.content.decode())

        # 2. Test update_judge_max_programs
        res = self.client.post(reverse("update_judge_max_programs"), {
            "judge_id": self.teacher.id,
            "max_programs": "12"
        })
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "success")
        profile = JudgeProfile.objects.get(user=self.teacher)
        self.assertEqual(profile.max_programs, 12)

        # 3. Test update_judge_priority
        res = self.client.post(reverse("update_judge_priority"), {
            "judge_id": self.teacher.id,
            "option_id": self.option1.id,
            "priority": "8"
        })
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "success")
        jp = JudgePriority.objects.get(judge=self.teacher, option=self.option1)
        self.assertEqual(jp.priority, 8)

        # 4. Test add priority option
        res = self.client.post(reverse("add_priority_option"), {
            "name": "Elocution",
            "option_type": "Genre"
        })
        self.assertEqual(res.status_code, 302)
        self.assertTrue(PriorityOption.objects.filter(name="Elocution").exists())
        new_opt = PriorityOption.objects.get(name="Elocution")

        # 5. Test delete priority option
        res = self.client.post(reverse("delete_priority_option", args=[new_opt.id]))
        self.assertEqual(res.status_code, 302)
        self.assertFalse(PriorityOption.objects.filter(id=new_opt.id).exists())

    def test_csv_export(self):
        self.client.login(username="matrix_admin", password="password123")
        res = self.client.get(reverse("export_judge_matrix_csv"))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res["Content-Type"], "text/csv; charset=utf-8")
        content = res.content.decode("utf-8")
        self.assertIn("Username,Judge Name,Max Programs,Dance,Malayalam", content)
        self.assertIn("teacher_t1", content)

    def test_csv_import(self):
        self.client.login(username="matrix_admin", password="password123")
        csv_content = (
            "Username,Judge Name,Max Programs,Malayalam,Dance,Music\n"
            "teacher_t1,T1,15,9,7,6\n"
        ).encode("utf-8")
        
        uploaded = SimpleUploadedFile("matrix.csv", csv_content, content_type="text/csv")
        res = self.client.post(reverse("import_judge_matrix_csv"), {"csv_file": uploaded})
        self.assertEqual(res.status_code, 302)
        
        # Verify Max Programs updated
        profile = JudgeProfile.objects.get(user=self.teacher)
        self.assertEqual(profile.max_programs, 15)
        
        # Verify Priority scores updated
        jp_mal = JudgePriority.objects.get(judge=self.teacher, option=self.option1)
        self.assertEqual(jp_mal.priority, 9)
        
        jp_dance = JudgePriority.objects.get(judge=self.teacher, option=self.option2)
        self.assertEqual(jp_dance.priority, 7)
        
        # Verify new column Music was auto-created and assigned
        opt_music = PriorityOption.objects.get(name="Music")
        jp_music = JudgePriority.objects.get(judge=self.teacher, option=opt_music)
        self.assertEqual(jp_music.priority, 6)


class ProgramCSVImportExportTests(TestCase):
    def setUp(self):
        self.fest = Fest.objects.create(name="Prog Fest", is_active_fest=True)
        self.admin = User.objects.create_superuser(username="prog_admin", password="password123")
        self.category = Category.objects.create(name="Off-Stage", fest=self.fest)
        self.program = Program.objects.create(
            code="P101",
            name="Elocution English",
            mode="Single",
            category=self.category,
            section="General",
            type="INDIVIDUAL",
            skill="Speaking",
            genre="Literary",
            language="English",
            concept_note="Speak on contemporary topics for 5 minutes.",
            fest=self.fest,
            count="1",
            group_count=1
        )

    def test_export_programs_csv(self):
        self.client.login(username="prog_admin", password="password123")
        res = self.client.get(reverse("export_programs_csv"))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res["Content-Type"], "text/csv; charset=utf-8")
        content = res.content.decode("utf-8")
        self.assertIn("Code,Name,Mode,Category,Section,Type,Skill,Genre,Language,Concept Note,Date,Start Time,End Time,Count,Group Count", content)
        self.assertIn("P101,Elocution English,Single,Off-Stage,General,INDIVIDUAL,Speaking,Literary,English,Speak on contemporary topics for 5 minutes.", content)

    def test_import_programs_csv(self):
        self.client.login(username="prog_admin", password="password123")
        csv_content = (
            "Code,Name,Mode,Category,Section,Type,Skill,Genre,Language,Concept Note,Date,Start Time,End Time,Count,Group Count\n"
            "P101,Elocution English Updated,Single,Off-Stage,Senior,INDIVIDUAL,Speaking,Literary,English,Updated theme description,2026-08-20,09:30,11:00,2,1\n"
            "P102,Malayalam Recitation,Single,Stage,Junior,INDIVIDUAL,Arts,Poetry,Malayalam,Poem recitation rules,2026-08-21,14:00,16:00,1,1\n"
        ).encode("utf-8")
        
        uploaded = SimpleUploadedFile("programs.csv", csv_content, content_type="text/csv")
        res = self.client.post(reverse("import_programs_csv"), {"csv_file": uploaded})
        self.assertEqual(res.status_code, 302)
        
        # Verify P101 was updated
        p101 = Program.objects.get(code="P101", fest=self.fest)
        self.assertEqual(p101.name, "Elocution English Updated")
        self.assertEqual(p101.section, "Senior")
        self.assertEqual(p101.language, "English")
        self.assertEqual(p101.concept_note, "Updated theme description")
        self.assertEqual(str(p101.date), "2026-08-20")
        self.assertEqual(p101.start_time.strftime("%H:%M"), "09:30")
        self.assertEqual(p101.end_time.strftime("%H:%M"), "11:00")
        
        # Verify P102 was newly created
        p102 = Program.objects.get(code="P102", fest=self.fest)
        self.assertEqual(p102.name, "Malayalam Recitation")
        self.assertEqual(p102.language, "Malayalam")
        self.assertEqual(p102.genre, "Poetry")
        self.assertEqual(p102.concept_note, "Poem recitation rules")
        self.assertEqual(p102.category.name, "Stage")


from datetime import date, time

class JudgeAutoAssignerTests(TestCase):
    def setUp(self):
        self.fest = Fest.objects.create(name="AutoAssign Fest", is_active_fest=True)
        self.admin = User.objects.create_superuser(username="auto_admin", password="password123")
        self.teacher_group, _ = Group.objects.get_or_create(name="Teacher")

        # Create 3 judges
        self.judge1 = User.objects.create_user(username="judge_expert", password="password123", first_name="Judge Expert")
        self.judge1.groups.add(self.teacher_group)
        JudgeProfile.objects.create(user=self.judge1, max_programs=3)

        self.judge2 = User.objects.create_user(username="judge_mid", password="password123", first_name="Judge Mid")
        self.judge2.groups.add(self.teacher_group)
        JudgeProfile.objects.create(user=self.judge2, max_programs=3)

        self.judge3 = User.objects.create_user(username="judge_busy", password="password123", first_name="Judge Busy")
        self.judge3.groups.add(self.teacher_group)
        JudgeProfile.objects.create(user=self.judge3, max_programs=1)

        # Options
        self.opt_eng = PriorityOption.objects.create(name="English", option_type="Language", fest=self.fest)
        self.opt_lit = PriorityOption.objects.create(name="Literary", option_type="Genre", fest=self.fest)

        # Judge 1 has high priority (low score 1) for English and Literary
        JudgePriority.objects.create(judge=self.judge1, option=self.opt_eng, priority=1)
        JudgePriority.objects.create(judge=self.judge1, option=self.opt_lit, priority=1)

        # Judge 2 has medium priority (score 5)
        JudgePriority.objects.create(judge=self.judge2, option=self.opt_eng, priority=5)
        JudgePriority.objects.create(judge=self.judge2, option=self.opt_lit, priority=5)

        # Programs
        self.prog1 = Program.objects.create(
            code="PA1",
            name="English Essay",
            language="English",
            genre="Literary",
            date=date(2026, 9, 1),
            start_time=time(10, 0),
            end_time=time(12, 0),
            fest=self.fest
        )

        # Program with conflicting time
        self.prog_conflict = Program.objects.create(
            code="PA2",
            name="Debate",
            language="English",
            genre="Literary",
            date=date(2026, 9, 1),
            start_time=time(11, 0),
            end_time=time(13, 0),
            fest=self.fest
        )

    def test_auto_assigner_service(self):
        # Run auto assigner with target 1 judge for each program
        res = run_auto_assigner(fest=self.fest, target_judges=1)
        self.assertEqual(res["status"], "success")
        
        # Judge 1 (lowest score 1+1=2) should be assigned to prog1
        p1_judges = list(ProgramJudge.objects.filter(program=self.prog1).values_list('judge_id', flat=True))
        self.assertIn(self.judge1.id, p1_judges)

        # Now for prog_conflict, Judge 1 is busy (10-12 vs 11-13). Judge 2 should be assigned instead!
        p2_judges = list(ProgramJudge.objects.filter(program=self.prog_conflict).values_list('judge_id', flat=True))
        self.assertIn(self.judge2.id, p2_judges)
        self.assertNotIn(self.judge1.id, p2_judges)

    def test_auto_assign_view(self):
        self.client.login(username="auto_admin", password="password123")
        res = self.client.post(reverse("auto_assign_judges_view"), {"target_judges": 2})
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "success")
        self.assertIn("programs_assigned", data["summary"])


class UniversalAsyncEngineAPITests(TestCase):
    def setUp(self):
        self.fest = Fest.objects.create(name="Async Fest", is_active_fest=True)
        self.admin = User.objects.create_superuser(username="async_admin", password="password123")
        self.teacher_group, _ = Group.objects.get_or_create(name="Teacher")

        self.teacher = User.objects.create_user(username="teacher_user", password="password123", first_name="John", last_name="Doe")
        self.teacher.groups.add(self.teacher_group)
        self.profile = JudgeProfile.objects.create(user=self.teacher, max_programs=8)

        self.category = Category.objects.create(name="Stage", fest=self.fest, color="#ec4899")
        self.option = PriorityOption.objects.create(name="Dance", option_type="Genre", fest=self.fest)
        JudgePriority.objects.create(judge=self.teacher, option=self.option, priority=9)

        self.program = Program.objects.create(
            code="PRG1",
            name="Classical Dance",
            mode="Single",
            category=self.category,
            section="General",
            type="INDIVIDUAL",
            skill="Arts",
            genre="Dance",
            language="English",
            concept_note="Perform classical dance piece.",
            fest=self.fest
        )

    def test_api_get_programs(self):
        self.client.login(username="async_admin", password="password123")
        res = self.client.get(reverse("api_get_programs"))
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "success")
        self.assertTrue(len(data["programs"]) >= 1)
        prg = data["programs"][0]
        self.assertEqual(prg["code"], "PRG1")
        self.assertEqual(prg["name"], "Classical Dance")
        self.assertEqual(prg["concept_note"], "Perform classical dance piece.")
        self.assertEqual(prg["category"]["name"], "Stage")
        self.assertTrue(data["can_edit"])

    def test_api_get_judges_matrix(self):
        self.client.login(username="async_admin", password="password123")
        res = self.client.get(reverse("api_get_judges_matrix"))
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["total_judges"], 1)
        self.assertEqual(data["options"][0]["name"], "Dance")
        self.assertEqual(data["matrix_rows"][0]["name"], "John Doe")
        self.assertEqual(data["matrix_rows"][0]["max_programs"], 8)
        self.assertEqual(data["matrix_rows"][0]["cells"][0]["value"], 9)

    def test_api_get_participants(self):
        # Create student
        Student.objects.create(
            adno="101",
            name="Alice Walker",
            father="Bob Walker",
            section="A",
            grade="10",
            house="Ruby",
            category=self.category,
            point=15,
            amount=50,
            fest=self.fest
        )
        self.client.login(username="async_admin", password="password123")
        res = self.client.get(reverse("api_get_participants"))
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "success")
        self.assertTrue(data["total_count"] >= 1)
        st = data["participants"][0]
        self.assertEqual(st["name"], "Alice Walker")
        self.assertEqual(st["adno"], "101")
        self.assertEqual(st["category"], "Stage")
        self.assertTrue(data["can_edit"])

    def test_api_get_utilities_data(self):
        # Create student and assign to program
        st = Student.objects.create(
            adno="102",
            name="Charlie Brown",
            house="Ruby",
            category=self.category,
            fest=self.fest
        )
        ProgramParticipant.objects.create(
            program=self.program,
            participant=st,
            role="Captain"
        )
        self.client.login(username="async_admin", password="password123")
        res = self.client.get(reverse("api_get_utilities_data"))
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "success")
        self.assertTrue(data["total_programs"] >= 1)
        self.assertTrue(data["total_students"] >= 1)
        prg = next(p for p in data["programs"] if p["id"] == self.program.id)
        self.assertEqual(prg["name"], "Classical Dance")
        self.assertEqual(prg["participants"][0]["name"], "Charlie Brown")
        self.assertEqual(prg["participants"][0]["role"], "Captain")


class JudgeLiveScoringPortalTests(TestCase):
    def setUp(self):
        self.teacher_group, _ = Group.objects.get_or_create(name='Teacher')
        self.admin_group, _ = Group.objects.get_or_create(name='Admin')

        self.fest = Fest.objects.create(name="Scoring Fest", is_active_fest=True)

        self.judge = User.objects.create_user(username="judge_sarah", password="password123")
        self.judge.groups.add(self.teacher_group)

        self.unassigned_judge = User.objects.create_user(username="judge_unassigned", password="password123")
        self.unassigned_judge.groups.add(self.teacher_group)

        self.program = Program.objects.create(
            name="Elocution",
            code="ELOC01",
            max_marks=50,
            concept_note="Topic: Climate change and future technology.",
            fest=self.fest
        )

        # Assign judge_sarah to program
        ProgramJudge.objects.create(program=self.program, judge=self.judge, fest=self.fest)

        self.student = Student.objects.create(
            adno="S101",
            name="Daniel Craig",
            house="Emerald",
            fest=self.fest
        )

        self.registration = ProgramParticipant.objects.create(
            program=self.program,
            participant=self.student,
            role="Participant"
        )

    def test_score_model_and_program_max_marks(self):
        self.assertEqual(self.program.max_marks, 50)
        score = Score.objects.create(
            registration=self.registration,
            judge=self.judge,
            fest=self.fest,
            marks=Decimal("45.50"),
            remarks="Excellent articulation"
        )
        self.assertEqual(str(score.marks), "45.50")
        self.assertEqual(score.registration, self.registration)
        self.assertEqual(score.judge, self.judge)
        self.assertEqual(score.fest, self.fest)
        self.assertEqual(score.remarks, "Excellent articulation")

    def test_save_judge_score_success(self):
        self.client.login(username="judge_sarah", password="password123")
        res = self.client.post(reverse("save_judge_score"), {
            "registration_id": self.registration.id,
            "marks": "42.50",
            "remarks": "Great confidence"
        })
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["marks"], "42.50")
        self.assertEqual(data["remarks"], "Great confidence")

        # Verify in DB
        score = Score.objects.get(registration=self.registration, judge=self.judge)
        self.assertEqual(score.marks, Decimal("42.50"))
        self.assertEqual(score.fest, self.fest)
        self.assertEqual(score.remarks, "Great confidence")

        # Update existing score & remarks
        res2 = self.client.post(reverse("save_judge_score"), {
            "registration_id": self.registration.id,
            "marks": "48.00",
            "remarks": "Outstanding performance"
        })
        self.assertEqual(res2.status_code, 200)
        score.refresh_from_db()
        self.assertEqual(score.marks, Decimal("48.00"))
        self.assertEqual(score.remarks, "Outstanding performance")

    def test_save_judge_score_exceeds_max_marks(self):
        self.client.login(username="judge_sarah", password="password123")
        res = self.client.post(reverse("save_judge_score"), {
            "registration_id": self.registration.id,
            "marks": "55.00"  # max is 50
        })
        self.assertEqual(res.status_code, 400)
        data = res.json()
        self.assertEqual(data["status"], "error")
        self.assertIn("exceeds maximum marks", data["message"].lower())

    def test_save_judge_score_unassigned_judge_forbidden(self):
        self.client.login(username="judge_unassigned", password="password123")
        res = self.client.post(reverse("save_judge_score"), {
            "registration_id": self.registration.id,
            "marks": "30.00"
        })
        self.assertEqual(res.status_code, 403)
        data = res.json()
        self.assertEqual(data["status"], "error")
        self.assertIn("not assigned", data["message"].lower())

    def test_save_judge_score_negative_invalid(self):
        self.client.login(username="judge_sarah", password="password123")
        res = self.client.post(reverse("save_judge_score"), {
            "registration_id": self.registration.id,
            "marks": "-5.00"
        })
        self.assertEqual(res.status_code, 400)

    def test_judge_programs_view_rendering_and_fest_isolation(self):
        # Create a second fest and program assigned to the same judge
        other_fest = Fest.objects.create(name="Past Fest 2025", is_active_fest=False)
        other_prog = Program.objects.create(
            name="Ancient History Quiz",
            code="QUIZ99",
            max_marks=100,
            fest=other_fest
        )
        ProgramJudge.objects.create(program=other_prog, judge=self.judge, fest=other_fest)

        # Add existing score in active fest
        Score.objects.create(
            registration=self.registration,
            judge=self.judge,
            fest=self.fest,
            marks=Decimal("46.00"),
            remarks="Very clear voice"
        )

        self.client.login(username="judge_sarah", password="password123")
        res = self.client.get(reverse("judge_programs_view"))
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, "judge_programs.html")
        # Active fest program should appear
        self.assertContains(res, "Elocution")
        self.assertContains(res, "ELOC01")
        self.assertContains(res, "Climate change and future technology")
        self.assertContains(res, "Daniel Craig")
        self.assertContains(res, 'data-reg-id="%d"' % self.registration.id)
        self.assertContains(res, 'value="46.00"')
        self.assertContains(res, 'value="Very clear voice"')

        # Other fest program MUST NOT appear
        self.assertNotContains(res, "Ancient History Quiz")
        self.assertNotContains(res, "QUIZ99")


class ResultAndPointEngineTests(TestCase):
    def setUp(self):
        self.fest = Fest.objects.create(name="Fest 2026", is_active_fest=True)
        self.admin = User.objects.create_superuser(username="admin_user", password="password123", email="admin@test.com")
        self.client = Client()

        # Grade Rules: A (>=80%), B (>=60%)
        self.grade_a = GradeRule.objects.create(fest=self.fest, grade_name="A", min_percentage=Decimal("80.00"))
        self.grade_b = GradeRule.objects.create(fest=self.fest, grade_name="B", min_percentage=Decimal("60.00"))

        # Point Schema: Individual (1st=10, 2nd=6, 3rd=3)
        self.schema_indiv = PointSchema.objects.create(
            fest=self.fest,
            program_type="Individual",
            is_starred_level=False,
            participant_count_threshold=1,
            first_place_points=10,
            second_place_points=6,
            third_place_points=3
        )

        # Programs
        self.prog_normal = Program.objects.create(
            name="Solo Song",
            code="SONG01",
            type="Individual",
            point_strategy="NORMAL",
            max_marks=100,
            fest=self.fest
        )

        self.prog_house_only = Program.objects.create(
            name="March Past",
            code="MARCH01",
            type="Individual",
            point_strategy="HOUSE_ONLY",
            max_marks=100,
            fest=self.fest
        )

        self.prog_split = Program.objects.create(
            name="Group Dance",
            code="GDANCE01",
            type="Individual",
            point_strategy="SPLIT",
            group_count=4,
            max_marks=100,
            fest=self.fest
        )

        # Participants
        self.student1 = Student.objects.create(name="Alice", adno=1001, house="Red House", fest=self.fest)
        self.student2 = Student.objects.create(name="Bob", adno=1002, house="Blue House", fest=self.fest)

        self.reg_normal = ProgramParticipant.objects.create(program=self.prog_normal, participant=self.student1)
        self.reg_house_only = ProgramParticipant.objects.create(program=self.prog_house_only, participant=self.student1)
        self.reg_split = ProgramParticipant.objects.create(program=self.prog_split, participant=self.student1, group_index=1)

    def test_result_model_and_point_strategy(self):
        self.assertEqual(self.prog_normal.point_strategy, "NORMAL")
        self.assertEqual(self.prog_house_only.point_strategy, "HOUSE_ONLY")
        self.assertEqual(self.prog_split.point_strategy, "SPLIT")

        result = Result.objects.create(
            program=self.prog_normal,
            registration=self.reg_normal,
            position=1,
            grade="A",
            house_points=Decimal("15.00"),
            student_points=Decimal("15.00"),
            is_published=True
        )
        self.assertEqual(result.position, 1)
        self.assertEqual(result.grade, "A")
        self.assertTrue(result.is_published)

    def test_calculate_and_save_points_normal_strategy(self):
        # 1st Place (10 pts) + Grade A (5 pts) = 15 total base points
        # NORMAL -> House=15, Student=15
        result = Result.objects.create(
            program=self.prog_normal,
            registration=self.reg_normal,
            position=1,
            grade="A"
        )
        res_info = calculate_and_save_points(result)
        result.refresh_from_db()

        self.assertEqual(result.house_points, Decimal("15.00"))
        self.assertEqual(result.student_points, Decimal("15.00"))
        self.assertEqual(res_info["total_base_points"], Decimal("15"))

    def test_calculate_and_save_points_house_only_strategy(self):
        # 2nd Place (6 pts) + Grade B (3 pts) = 9 total base points
        # HOUSE_ONLY -> House=9, Student=0
        result = Result.objects.create(
            program=self.prog_house_only,
            registration=self.reg_house_only,
            position=2,
            grade="B"
        )
        calculate_and_save_points(result)
        result.refresh_from_db()

        self.assertEqual(result.house_points, Decimal("9.00"))
        self.assertEqual(result.student_points, Decimal("0.00"))

    def test_calculate_and_save_points_split_strategy(self):
        # Create 4 participants in the same group
        p2 = Student.objects.create(name="Member 2", adno=2002, fest=self.fest)
        p3 = Student.objects.create(name="Member 3", adno=2003, fest=self.fest)
        p4 = Student.objects.create(name="Member 4", adno=2004, fest=self.fest)
        ProgramParticipant.objects.create(program=self.prog_split, participant=p2, group_index=1)
        ProgramParticipant.objects.create(program=self.prog_split, participant=p3, group_index=1)
        ProgramParticipant.objects.create(program=self.prog_split, participant=p4, group_index=1)

        # 1st Place (10 pts) + Grade A (5 pts) = 15 total base points
        # SPLIT with 4 group members -> House=15, Student=15/4 = 3.75
        result = Result.objects.create(
            program=self.prog_split,
            registration=self.reg_split,
            position=1,
            grade="A"
        )
        calculate_and_save_points(result)
        result.refresh_from_db()

        self.assertEqual(result.house_points, Decimal("15.00"))
        self.assertEqual(result.student_points, Decimal("3.75"))

    def test_manage_results_view_rendering_and_scores(self):
        # Add judge score
        judge = User.objects.create_user(username="judge_dan", password="password123")
        Score.objects.create(registration=self.reg_normal, judge=judge, fest=self.fest, marks=Decimal("88.50"))

        self.client.login(username="admin_user", password="password123")
        res = self.client.get(reverse("manage_results_view", args=[self.prog_normal.id]))
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, "program_result_editor.html")
        self.assertContains(res, "Solo Song")
        self.assertContains(res, "SONG01")
        self.assertContains(res, "Alice")
        self.assertContains(res, "88.50")
        self.assertContains(res, "Auto-Rank")

    def test_api_publish_results_endpoint(self):
        self.client.login(username="admin_user", password="password123")
        payload = {
            "results": [
                {"registration_id": self.reg_normal.id, "position": 1, "grade": "A"}
            ]
        }
        import json
        res = self.client.post(
            reverse("api_publish_results", args=[self.prog_normal.id]),
            data=json.dumps(payload),
            content_type="application/json"
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["saved_count"], 1)

        # Check Result created and points calculated
        result = Result.objects.get(program=self.prog_normal, registration=self.reg_normal)
        self.assertEqual(result.position, 1)
        self.assertEqual(result.grade, "A")
        self.assertTrue(result.is_published)
        self.assertEqual(result.house_points, Decimal("15.00"))
        self.assertEqual(result.student_points, Decimal("15.00"))

    def test_results_dashboard_view_and_status_annotations(self):
        # Program 1 has Published result
        Result.objects.create(program=self.prog_normal, registration=self.reg_normal, position=1, grade="A", is_published=True)
        # Program 2 has Draft result
        Result.objects.create(program=self.prog_house_only, registration=self.reg_house_only, position=2, grade="B", is_published=False)
        # Program 3 has no result (Pending)

        self.client.login(username="admin_user", password="password123")
        res = self.client.get(reverse("results_dashboard"))
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, "results_dashboard.html")
        self.assertContains(res, "Results Hub")
        self.assertContains(res, "Solo Song")
        self.assertContains(res, "March Past")
        self.assertContains(res, "Group Dance")
        self.assertContains(res, "Auto-Generate Pending Results")
        self.assertEqual(res.context["published_count"], 1)
        self.assertEqual(res.context["draft_count"], 1)
        self.assertEqual(res.context["pending_count"], 1)

    def test_api_global_auto_result(self):
        # Add judge scores to prog_split (which has no results yet)
        judge = User.objects.create_user(username="judge_auto", password="password123")
        Score.objects.create(registration=self.reg_split, judge=judge, fest=self.fest, marks=Decimal("92.00"))

        self.client.login(username="admin_user", password="password123")
        res = self.client.post(reverse("api_global_auto_result"))
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "success")
        self.assertGreaterEqual(data["programs_drafted"], 1)

        # Verify Draft Result was generated
        draft_result = Result.objects.get(program=self.prog_split, registration=self.reg_split)
        self.assertFalse(draft_result.is_published)
        self.assertEqual(draft_result.position, 1)
        self.assertEqual(draft_result.grade, "A")

    def test_program_result_editor_view_with_individual_scores(self):
        judge1 = User.objects.create_user(username="judge_one", first_name="Judge Alice", password="password123")
        judge2 = User.objects.create_user(username="judge_two", first_name="Judge Bob", password="password123")
        Score.objects.create(registration=self.reg_normal, judge=judge1, fest=self.fest, marks=Decimal("45.00"), remarks="Good tone")
        Score.objects.create(registration=self.reg_normal, judge=judge2, fest=self.fest, marks=Decimal("40.00"), remarks="Good rhythm")

        self.client.login(username="admin_user", password="password123")
        res = self.client.get(reverse("program_result_editor", args=[self.prog_normal.id]))
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, "program_result_editor.html")
        self.assertContains(res, "Judge Alice")
        self.assertContains(res, "45.00")
        self.assertContains(res, "Judge Bob")
        self.assertContains(res, "40.00")
        self.assertContains(res, "85.00")  # Total score
        self.assertContains(res, "Save Draft")
        self.assertContains(res, "Publish Results")

    def test_api_save_program_result_draft_and_publish(self):
        self.client.login(username="admin_user", password="password123")
        import json

        # 1. Save as Draft
        payload_draft = {
            "publish": False,
            "results": [{"registration_id": self.reg_normal.id, "position": 1, "grade": "A"}]
        }
        res1 = self.client.post(
            reverse("api_save_program_result", args=[self.prog_normal.id]),
            data=json.dumps(payload_draft),
            content_type="application/json"
        )
        self.assertEqual(res1.status_code, 200)
        result1 = Result.objects.get(program=self.prog_normal, registration=self.reg_normal)
        self.assertFalse(result1.is_published)

        # 2. Save as Published
        payload_pub = {
            "publish": True,
            "results": [{"registration_id": self.reg_normal.id, "position": 1, "grade": "A"}]
        }
        res2 = self.client.post(
            reverse("api_save_program_result", args=[self.prog_normal.id]),
            data=json.dumps(payload_pub),
            content_type="application/json"
        )
        self.assertEqual(res2.status_code, 200)
        result1.refresh_from_db()
        self.assertTrue(result1.is_published)
        self.assertEqual(result1.house_points, Decimal("15.00"))

    def test_public_results_view_only_shows_published(self):
        # Published result
        Result.objects.create(program=self.prog_normal, registration=self.reg_normal, position=1, grade="A", is_published=True)
        # Unpublished draft result
        Result.objects.create(program=self.prog_house_only, registration=self.reg_house_only, position=2, grade="B", is_published=False)

        res = self.client.get(reverse("public_results"))
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, "public_results.html")
        # Published program should appear
        self.assertContains(res, "Solo Song")
        self.assertContains(res, "1st Place")
        # Unpublished draft program MUST NOT appear
        self.assertNotContains(res, "March Past")


class DynamicSidebarContextProcessorTests(TestCase):
    def setUp(self):
        from django.test import RequestFactory
        self.factory = RequestFactory()
        self.admin_group, _ = Group.objects.get_or_create(name='Admin')
        self.manager_group, _ = Group.objects.get_or_create(name='Manager')
        self.teacher_group, _ = Group.objects.get_or_create(name='Teacher')
        self.controller_group, _ = Group.objects.get_or_create(name='Controller')
        self.leader_group, _ = Group.objects.get_or_create(name='Leader')

        self.user_admin = User.objects.create_user(username='admin_test', password='password123')
        self.user_admin.groups.add(self.admin_group)

        self.user_manager = User.objects.create_user(username='manager_test', password='password123')
        self.user_manager.groups.add(self.manager_group)

        self.user_teacher = User.objects.create_user(username='teacher_test', password='password123')
        self.user_teacher.groups.add(self.teacher_group)

        self.user_leader = User.objects.create_user(username='leader_test', password='password123')
        self.user_leader.groups.add(self.leader_group)

        self.user_multi = User.objects.create_user(username='multi_test', password='password123')
        self.user_multi.groups.add(self.teacher_group, self.leader_group)

        self.fest = Fest.objects.create(name="Sidebar Fest", is_active_fest=True)

    def test_unauthenticated_user_sidebar(self):
        from django.contrib.auth.models import AnonymousUser
        from controller.context_processors import dynamic_sidebar

        request = self.factory.get('/dashboard/')
        request.user = AnonymousUser()
        context = dynamic_sidebar(request)
        self.assertEqual(context['sidebar_links'], [])
        self.assertFalse(context['show_settings_footer'])

    def test_admin_sidebar_receives_all_authorized_and_footer(self):
        from controller.context_processors import dynamic_sidebar

        request = self.factory.get('/dashboard/')
        request.user = self.user_admin
        context = dynamic_sidebar(request)
        urls = [item['url'] for item in context['sidebar_links']]
        self.assertIn('dashboard', urls)
        self.assertIn('users', urls)
        self.assertIn('session', urls)
        self.assertIn('program', urls)
        self.assertIn('results_dashboard', urls)
        self.assertTrue(context['show_settings_footer'])

    def test_leader_sidebar_receives_auction_and_no_footer(self):
        from controller.context_processors import dynamic_sidebar

        request = self.factory.get('/auction/')
        request.user = self.user_leader
        context = dynamic_sidebar(request)
        urls = [item['url'] for item in context['sidebar_links']]
        self.assertIn('auction', urls)
        self.assertIn('assign_students', urls)
        self.assertNotIn('results_dashboard', urls)
        self.assertNotIn('users', urls)
        self.assertNotIn('session', urls)
        self.assertFalse(context['show_settings_footer'])

    def test_multi_role_user_deduplicated_union(self):
        from controller.context_processors import dynamic_sidebar

        request = self.factory.get('/program/')
        request.user = self.user_multi
        context = dynamic_sidebar(request)
        urls = [item['url'] for item in context['sidebar_links']]
        # Should have Teacher links: program, judging, utilities
        self.assertIn('program', urls)
        self.assertIn('judging', urls)
        # Should have Leader links: auction, assign_students
        self.assertIn('auction', urls)
        self.assertIn('assign_students', urls)
        # Shared link should appear exactly once
        self.assertEqual(urls.count('utilities'), 1)
        self.assertFalse(context['show_settings_footer'])

    def test_sidebar_template_rendering(self):
        self.client.login(username='admin_test', password='password123')
        res = self.client.get(reverse('results_dashboard'))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Results Hub')
        self.assertContains(res, 'Dashboard')
        self.assertContains(res, 'Settings')


class ResourceScopingSchedulerTests(TestCase):
    def setUp(self):
        from datetime import date, time
        from controller.models import Venue, FestTimeline, ProgramSchedule, Program, Category
        self.admin_group, _ = Group.objects.get_or_create(name='Admin')
        self.admin_user = User.objects.create_user(username='sched_admin', password='password123')
        self.admin_user.groups.add(self.admin_group)

        self.fest = Fest.objects.create(name="Schedule Fest", is_active_fest=True)

        self.venue1 = Venue.objects.create(name="Auditorium", fest=self.fest)
        self.venue2 = Venue.objects.create(name="Open Stage", fest=self.fest)

        self.date1 = date(2026, 10, 12)
        self.date2 = date(2026, 10, 13)

        self.tl1 = FestTimeline.objects.create(fest=self.fest, date=self.date1, start_time=time(9, 0), end_time=time(17, 0))
        self.tl2 = FestTimeline.objects.create(fest=self.fest, date=self.date2, start_time=time(9, 0), end_time=time(17, 0))

        self.cat = Category.objects.create(name="General", fest=self.fest)
        self.prog1 = Program.objects.create(name="Drama", code="DR01", category=self.cat, fest=self.fest, event_duration=60)
        self.prog2 = Program.objects.create(name="Dance", code="DN01", category=self.cat, fest=self.fest, event_duration=45)

        # Create schedule entries
        self.sched1 = ProgramSchedule.objects.create(program=self.prog1, round=1)
        self.sched2 = ProgramSchedule.objects.create(program=self.prog2, round=1)

    def test_schedule_programs_view_renders_scope_card(self):
        self.client.login(username='sched_admin', password='password123')
        res = self.client.get(reverse('schedule_programs'))
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, 'schedule.html')
        self.assertContains(res, 'Schedule Scope')
        self.assertContains(res, 'Auditorium')
        self.assertContains(res, 'Open Stage')
        self.assertContains(res, '2026-10-12')
        self.assertContains(res, '2026-10-13')
        self.assertContains(res, 'Update Grid')

    def test_api_get_schedule_grid_filtering(self):
        self.client.login(username='sched_admin', password='password123')
        url = f"{reverse('api_get_schedule_grid')}?venues={self.venue1.id}&dates=2026-10-12"
        res = self.client.get(url)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data['status'], 'success')
        
        # Only venue1 should be present
        venue_ids = [v['id'] for v in data['venues']]
        self.assertEqual(venue_ids, [self.venue1.id])

        # Only date1 should be present
        self.assertEqual(data['fest_dates'], ['2026-10-12'])

    def test_auto_schedule_programs_service_strictly_scopes_venues_and_dates(self):
        from controller.services import auto_schedule_programs
        from controller.models import ProgramSchedule
        result = auto_schedule_programs(
            fest=self.fest,
            allowed_venue_ids=[self.venue1.id],
            allowed_dates=['2026-10-12']
        )
        self.assertEqual(result['status'], 'success')
        self.assertGreaterEqual(result['scheduled_count'], 1)

        # Check that scheduled programs are ONLY placed in venue1 on 2026-10-12
        for sched in ProgramSchedule.objects.filter(program__in=[self.prog1, self.prog2]):
            if sched.venue:
                self.assertEqual(sched.venue_id, self.venue1.id)
                self.assertEqual(str(sched.date), '2026-10-12')
                self.assertIsNotNone(sched.start_time)
                self.assertIsNotNone(sched.end_time)

    def test_api_auto_schedule_endpoint(self):
        self.client.login(username='sched_admin', password='password123')
        import json
        payload = {
            'allowed_venue_ids': [self.venue1.id],
            'allowed_dates': ['2026-10-12']
        }
        res = self.client.post(
            reverse('api_auto_schedule'),
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data['status'], 'success')
        self.assertGreaterEqual(data['scheduled_count'], 1)


class ScheduleExportCenterTests(TestCase):
    def setUp(self):
        from datetime import date, time
        from controller.models import Venue, FestTimeline, ProgramSchedule, Program, Category

        self.admin_group, _ = Group.objects.get_or_create(name='Admin')
        self.admin_user = User.objects.create_user(username='export_admin', password='password123')
        self.admin_user.groups.add(self.admin_group)

        self.fest = Fest.objects.create(name="Expo Fest", is_active_fest=True)

        self.v_main = Venue.objects.create(name="Main Stage", fest=self.fest)
        self.v_aud = Venue.objects.create(name="Auditorium", fest=self.fest)

        self.cat_arts = Category.objects.create(name="Fine Arts", fest=self.fest, color="#6366f1")
        self.cat_music = Category.objects.create(name="Music", fest=self.fest, color="#10b981")

        self.prog1 = Program.objects.create(
            name="Oil Painting",
            code="ART01",
            category=self.cat_arts,
            fest=self.fest,
            event_duration=90,
            mode="Stage"
        )
        self.prog2 = Program.objects.create(
            name="Classical Vocal",
            code="MUS01",
            category=self.cat_music,
            fest=self.fest,
            event_duration=45,
            mode="Stage"
        )

        self.date1 = date(2026, 11, 15)
        self.date2 = date(2026, 11, 16)

        # Scheduled program 1: Main Stage, Date 1, 09:30 - 11:00
        self.sched1 = ProgramSchedule.objects.create(
            program=self.prog1,
            venue=self.v_main,
            date=self.date1,
            start_time=time(9, 30),
            end_time=time(11, 0),
            round=1,
            is_hidden=False
        )

        # Scheduled program 2: Auditorium, Date 2, 14:00 - 14:45
        self.sched2 = ProgramSchedule.objects.create(
            program=self.prog2,
            venue=self.v_aud,
            date=self.date2,
            start_time=time(14, 0),
            end_time=time(14, 45),
            round=1,
            is_hidden=False
        )

    def test_schedule_print_view_default_group_by_venue(self):
        res = self.client.get(reverse('schedule_print'))
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, 'schedule_print.html')
        self.assertContains(res, 'Expo Fest')
        self.assertContains(res, 'Main Stage')
        self.assertContains(res, 'Auditorium')
        self.assertContains(res, 'Oil Painting')
        self.assertContains(res, 'Classical Vocal')
        self.assertContains(res, 'Print Document')
        self.assertEqual(res.context['group_by'], 'venue')

    def test_schedule_print_view_group_by_category(self):
        res = self.client.get(f"{reverse('schedule_print')}?group_by=category")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.context['group_by'], 'category')
        self.assertContains(res, 'Fine Arts')
        self.assertContains(res, 'Music')

    def test_schedule_print_view_group_by_date(self):
        res = self.client.get(f"{reverse('schedule_print')}?group_by=date")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.context['group_by'], 'date')
        self.assertContains(res, 'Sunday, 15 November 2026')
        self.assertContains(res, 'Monday, 16 November 2026')

    def test_public_agenda_view(self):
        res = self.client.get(reverse('public_agenda'))
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, 'public_agenda.html')
        self.assertContains(res, 'Expo Fest')
        self.assertContains(res, 'Oil Painting')
        self.assertContains(res, 'Classical Vocal')
        self.assertContains(res, 'Main Stage')
        self.assertContains(res, 'Auditorium')
        self.assertContains(res, 'Fine Arts')
        self.assertContains(res, 'Music')
        self.assertContains(res, 'live-search-input')
        self.assertContains(res, 'filter-chip')


class PredictiveBulkPublishingTests(TestCase):
    def setUp(self):
        from decimal import Decimal
        from controller.models import PointSchema, GradeRule, Result

        self.admin_group, _ = Group.objects.get_or_create(name='Admin')
        self.admin_user = User.objects.create_user(username='results_admin', password='password123')
        self.admin_user.groups.add(self.admin_group)

        self.fest = Fest.objects.create(name="Predictive Fest", is_active_fest=True)
        self.cat = Category.objects.create(name="Performing Arts", fest=self.fest)

        # Setup Point schema: 1st=15, 2nd=10, 3rd=5
        self.schema = PointSchema.objects.create(
            fest=self.fest,
            program_type="Individual",
            first_place_points=15,
            second_place_points=10,
            third_place_points=5
        )
        self.grade_a = GradeRule.objects.create(fest=self.fest, grade_name="A", min_percentage=70.0)

        # Create Students across 2 houses: Ruby and Emerald
        self.s1_ruby = Student.objects.create(name="Alice Ruby", house="Ruby", fest=self.fest)
        self.s2_ruby = Student.objects.create(name="Bob Ruby", house="Ruby", fest=self.fest)
        self.s3_emerald = Student.objects.create(name="Charlie Emerald", house="Emerald", fest=self.fest)

        # Program 1: Published Results
        self.prog_published = Program.objects.create(
            name="Classical Dance",
            code="DAN01",
            category=self.cat,
            fest=self.fest,
            point_strategy="NORMAL"
        )
        self.reg1 = ProgramParticipant.objects.create(program=self.prog_published, participant=self.s1_ruby)
        self.res1 = Result.objects.create(
            program=self.prog_published,
            registration=self.reg1,
            position=1,
            grade="A",
            house_points=Decimal("20.00"),
            student_points=Decimal("20.00"),
            is_published=True
        )

        # Program 2: Draft Results (Unpublished)
        self.prog_draft1 = Program.objects.create(
            name="Western Solo",
            code="MUS02",
            category=self.cat,
            fest=self.fest,
            point_strategy="NORMAL"
        )
        self.reg2 = ProgramParticipant.objects.create(program=self.prog_draft1, participant=self.s3_emerald)
        self.reg3 = ProgramParticipant.objects.create(program=self.prog_draft1, participant=self.s2_ruby)
        
        # Draft result: Charlie (Emerald) 1st Place (15+5=20 pts), Bob (Ruby) 2nd Place (10+5=15 pts)
        self.res2 = Result.objects.create(
            program=self.prog_draft1,
            registration=self.reg2,
            position=1,
            grade="A",
            house_points=Decimal("20.00"),
            student_points=Decimal("20.00"),
            is_published=False
        )
        self.res3 = Result.objects.create(
            program=self.prog_draft1,
            registration=self.reg3,
            position=2,
            grade="A",
            house_points=Decimal("15.00"),
            student_points=Decimal("15.00"),
            is_published=False
        )

    def test_results_dashboard_scoreboard_and_projections(self):
        self.client.login(username='results_admin', password='password123')
        res = self.client.get(reverse('results_dashboard'))
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, 'results_dashboard.html')

        # Scoreboard rendered
        self.assertContains(res, 'House Overview Scoreboard')
        self.assertContains(res, 'Ruby')
        self.assertContains(res, 'Emerald')
        self.assertContains(res, 'id="current-score-ruby"')
        self.assertContains(res, 'id="projected-score-ruby"')
        self.assertContains(res, 'data-house-id="ruby"')
        self.assertContains(res, 'id="current-score-emerald"')
        self.assertContains(res, 'id="projected-score-emerald"')
        self.assertContains(res, 'data-house-id="emerald"')

        # Context houses verification: Ruby has 20 published points, Emerald has 0 published points
        houses = {h['key']: h['current_points'] for h in res.context['houses']}
        self.assertEqual(houses['Ruby'], 20)
        self.assertEqual(houses['Emerald'], 0)

        # Verify draft program projections attached
        programs = {p.code: p for p in res.context['programs']}
        draft_prog = programs['MUS02']
        self.assertEqual(draft_prog.result_status, 'Draft')
        self.assertEqual(draft_prog.house_projections.get('emerald'), 20)
        self.assertEqual(draft_prog.house_projections.get('ruby'), 15)

        # Verify bulk-publish checkbox rendered with data-projections
        self.assertContains(res, 'bulk-publish-check')
        self.assertContains(res, 'bulk-publish-cb')
        self.assertContains(res, 'data-projections=')

    def test_api_bulk_publish_results_success(self):
        self.client.login(username='results_admin', password='password123')
        import json
        payload = {
            'program_ids': [self.prog_draft1.id]
        }
        res = self.client.post(
            reverse('api_bulk_publish_results'),
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data['status'], 'success')
        self.assertEqual(data['published_programs'], 1)
        self.assertEqual(data['published_results'], 2)

        # Verify database update
        self.res2.refresh_from_db()
        self.res3.refresh_from_db()
        self.assertTrue(self.res2.is_published)
        self.assertTrue(self.res3.is_published)

    def test_api_bulk_publish_results_unauthorized_fails(self):
        user_unauth = User.objects.create_user(username='normal_user', password='password123')
        self.client.login(username='normal_user', password='password123')
        import json
        payload = {'program_ids': [self.prog_draft1.id]}
        res = self.client.post(
            reverse('api_bulk_publish'),
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(res.status_code, 403)

    def test_api_bulk_publish_endpoint_alias(self):
        self.client.login(username='results_admin', password='password123')
        import json
        payload = {'program_ids': [self.prog_draft1.id]}
        res = self.client.post(
            reverse('api_bulk_publish'),
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data['status'], 'success')
        self.assertEqual(data['published_count'], 2)

    def test_program_result_editor_view_full_and_modal(self):
        self.client.login(username='results_admin', password='password123')
        # Full page request
        res_full = self.client.get(reverse('program_result_editor', args=[self.prog_published.id]))
        self.assertEqual(res_full.status_code, 200)
        self.assertTemplateUsed(res_full, 'program_result_editor.html')
        self.assertTemplateUsed(res_full, 'program_result_editor_partial.html')

        # Modal partial request via ?modal=1
        res_modal = self.client.get(reverse('program_result_editor', args=[self.prog_published.id]) + '?modal=1')
        self.assertEqual(res_modal.status_code, 200)
        self.assertTemplateUsed(res_modal, 'program_result_editor_partial.html')
        self.assertTemplateNotUsed(res_modal, 'program_result_editor.html')

    def test_results_dashboard_renders_modal_dialog(self):
        self.client.login(username='results_admin', password='password123')
        res = self.client.get(reverse('results_dashboard'))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'id="result-editor-modal"')
        self.assertContains(res, 'openProgramResultModal')


class ManualJudgingSheetsPrintTests(TestCase):
    def setUp(self):
        self.fest = Fest.objects.create(name="Print Sheet Fest", is_active_fest=True)
        self.cat = Category.objects.create(name="Literary Arts", fest=self.fest)
        self.venue = Venue.objects.create(name="Auditorium Hall A", fest=self.fest)

        self.admin_user = User.objects.create_user(username='print_admin', password='password123', is_staff=True)
        self.admin_group, _ = Group.objects.get_or_create(name='Admin')
        self.admin_user.groups.add(self.admin_group)

        self.student1 = Student.objects.create(
            name="John Keats",
            house="Blue House",
            adno="JK101",
            chest_number="CH-01",
            fest=self.fest
        )
        self.student2 = Student.objects.create(
            name="Percy Shelley",
            house="Red House",
            adno="PS102",
            chest_number="CH-02",
            fest=self.fest
        )

        self.prog1 = Program.objects.create(
            name="English Elocution",
            code="ENG01",
            category=self.cat,
            fest=self.fest,
            max_marks=100,
            concept_note="Speakers have 5 minutes to present on modern ethics."
        )
        self.reg1 = ProgramParticipant.objects.create(program=self.prog1, participant=self.student1)
        self.reg2 = ProgramParticipant.objects.create(program=self.prog1, participant=self.student2)

        self.prog2 = Program.objects.create(
            name="Poetry Recitation",
            code="POE02",
            category=self.cat,
            fest=self.fest,
            max_marks=50,
            concept_note="Original composition required."
        )

        self.client = Client()
        self.client.login(username='print_admin', password='password123')

    def test_print_single_program_judging_sheet(self):
        res = self.client.get(reverse('print_sheets', args=[self.prog1.id]))
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, 'print_judging_sheets.html')
        self.assertContains(res, 'English Elocution')
        self.assertContains(res, '(ENG01)')
        self.assertContains(res, 'Max Marks:')
        self.assertContains(res, '100')
        self.assertContains(res, 'Speakers have 5 minutes to present on modern ethics.')
        self.assertContains(res, 'John Keats')
        self.assertContains(res, '#CH-01')
        self.assertContains(res, 'Percy Shelley')
        self.assertContains(res, '#CH-02')
        self.assertContains(res, 'Judge Signature:')
        self.assertContains(res, 'page-break')

    def test_print_bulk_judging_sheets_scoped_to_fest(self):
        res = self.client.get(reverse('print_all_sheets'))
        self.assertEqual(res.status_code, 200)
        self.assertTemplateUsed(res, 'print_judging_sheets.html')
        self.assertContains(res, 'English Elocution')
        self.assertContains(res, 'Poetry Recitation')
        self.assertEqual(len(res.context['programs']), 2)

    def test_print_sheets_aliases(self):
        res_short = self.client.get(reverse('print_sheets_short'))
        self.assertEqual(res_short.status_code, 200)

        res_single = self.client.get(reverse('print_sheets_single', args=[self.prog2.id]))
        self.assertEqual(res_single.status_code, 200)
        self.assertContains(res_single, 'Poetry Recitation')
        self.assertContains(res_single, 'Original composition required.')

    def test_print_nonexistent_program_redirects(self):
        res = self.client.get(reverse('print_sheets', args=[999999]))
        self.assertEqual(res.status_code, 302)


















