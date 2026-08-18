import os
import django
from django.core.asgi import get_asgi_application
from channels.auth import AuthMiddlewareStack
from channels.routing import ProtocolTypeRouter, URLRouter

# 1. Tell Python where your settings are
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')

# 2. Turn on Django FIRST
django.setup()
django_asgi_app = get_asgi_application()

# 3. NOW it is safe to import your app routes, because Django is awake!
import controller.routing
import live_quiz.routing

# 4. Build the application router
application = ProtocolTypeRouter({
    "http": django_asgi_app,
    "websocket": AuthMiddlewareStack(
        URLRouter(
            controller.routing.websocket_urlpatterns + live_quiz.routing.websocket_urlpatterns
        )
    ),
})