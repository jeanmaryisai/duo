from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from .forms import ProfileForm


def landing(request):
    if request.user.is_authenticated:
        return redirect("games:room")
    return render(request, "landing.html")


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("games:room")
    return render(request, "account/profile.html", {"form": form})
