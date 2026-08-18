from django.test import TestCase
from django.urls import reverse
from django.contrib.auth.models import User
from live_quiz.models import Quiz

class QuizWizardRoutingTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="quiz_creator", password="password123")
        self.quiz = Quiz.objects.create(title="General Knowledge", description="Test Desc", creator=self.user)

    def test_quiz_format_select_renders(self):
        self.client.login(username="quiz_creator", password="password123")
        res = self.client.get(reverse("live_quiz:quiz_format_select", args=[self.quiz.id]))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Change title or description")

    def test_quiz_edit_renders_and_updates(self):
        self.client.login(username="quiz_creator", password="password123")
        res = self.client.get(reverse("live_quiz:quiz_edit", args=[self.quiz.id]))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Edit Quiz")
        
        # Post update
        post_res = self.client.post(reverse("live_quiz:quiz_edit", args=[self.quiz.id]), {
            "title": "General Knowledge Updated",
            "description": "Updated Desc"
        })
        self.assertEqual(post_res.status_code, 302)
        self.quiz.refresh_from_db()
        self.assertEqual(self.quiz.title, "General Knowledge Updated")
