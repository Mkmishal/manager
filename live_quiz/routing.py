from django.urls import re_path
from . import consumers

websocket_urlpatterns = [
    re_path(r'ws/quiz/session/(?P<session_id>\d+)/$', consumers.QuizConsumer.as_asgi()),
]
