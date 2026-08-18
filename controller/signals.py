# signals.py
from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.dispatch import receiver
from django.db.models.signals import post_save
from django.contrib.auth.models import User
from .models import OnlineProfile
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync
from django.core.serializers import serialize
import json



@receiver(post_save, sender=User)
def create_online_profile(sender, instance, created, **kwargs):
    """Ensure every user has an OnlineProfile."""
    if created:
        OnlineProfile.objects.create(user=instance)


@receiver(user_logged_in)
def user_logged_in_handler(sender, request, user, **kwargs):
    """Mark user as online when they log in."""
    profile, created = OnlineProfile.objects.get_or_create(user=user)
    profile.is_online = True
    profile.save()
    channel_layer = get_channel_layer()
    if channel_layer:
        async_to_sync(channel_layer.group_send)("online_users", {"type": "send_online_users"})

@receiver(user_logged_out)
def user_logged_out_handler(sender, request, user, **kwargs):
    """Mark user as offline when they log out."""
    try:
        profile = OnlineProfile.objects.get(user=user)
        profile.is_online = False
        profile.save()
        channel_layer = get_channel_layer()
        if channel_layer:
            async_to_sync(channel_layer.group_send)("online_users", {"type": "send_online_users"})
    except OnlineProfile.DoesNotExist:
        pass


from django.db.models.signals import post_migrate, m2m_changed
from django.contrib.auth.models import Group
from .models import OnlineProfile, ProgramJudge, Fest

@receiver(post_save, sender=User)
def create_program_judge_on_user_save(sender, instance, created, **kwargs):
    """Ensure User in Teacher group has a ProgramJudge profile entry."""
    if instance.groups.filter(name='Teacher').exists():
        active_fest = Fest.objects.filter(is_active_fest=True).first()
        if not ProgramJudge.objects.filter(judge=instance).exists():
            ProgramJudge.objects.create(judge=instance, fest=active_fest, program=None)

@receiver(m2m_changed, sender=User.groups.through)
def create_program_judge_on_group_change(sender, instance, action, pk_set, **kwargs):
    """Ensure ProgramJudge entry exists when Teacher group is assigned to a User."""
    if action in ['post_add', 'post_remove', 'post_clear']:
        if instance.groups.filter(name='Teacher').exists():
            active_fest = Fest.objects.filter(is_active_fest=True).first()
            if not ProgramJudge.objects.filter(judge=instance).exists():
                ProgramJudge.objects.create(judge=instance, fest=active_fest, program=None)

@receiver(post_migrate)
def create_default_groups(sender, **kwargs):
    if sender.name == 'controller':
        groups = ['Manager', 'Controller', 'Leader', 'Teacher', 'Student']
        for name in groups:
            Group.objects.get_or_create(name=name)