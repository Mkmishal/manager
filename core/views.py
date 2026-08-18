from django.shortcuts import render
from django.contrib.auth.decorators import login_required

@login_required
def app_launcher(request):
    return render(request, 'app_launcher.html')
