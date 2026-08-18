from django.urls import re_path
from .consumers import OnlineUsersConsumer, AuctionConsumer

websocket_urlpatterns = [
    re_path(r'ws/online-users/$', OnlineUsersConsumer.as_asgi()),
    re_path(r'ws/auction/$', AuctionConsumer.as_asgi()),
]
