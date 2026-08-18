from channels.generic.websocket import AsyncWebsocketConsumer
import json

class OnlineUsersConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        await self.channel_layer.group_add("online_users", self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard("online_users", self.channel_name)

    async def send_online_users(self, event):
        html = """
        <div id="online-users-trigger" hx-swap-oob="true">
            <script>
                if (typeof refreshOnlineUsers === 'function') {
                    refreshOnlineUsers();
                }
            </script>
        </div>
        """
        await self.send(text_data=html)

class AuctionConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        await self.channel_layer.group_add("auction_room", self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard("auction_room", self.channel_name)

    async def auction_update(self, event):
        html = """
        <div id="auction-update-trigger" hx-swap-oob="true">
            <script>
                if (typeof refreshStudentList === 'function') {
                    refreshStudentList();
                }
            </script>
        </div>
        """
        await self.send(text_data=html)
