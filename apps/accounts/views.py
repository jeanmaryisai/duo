from django.shortcuts import redirect, render

from .forms import ProfileForm


def landing(request):
    """Straight into the lobby — there is no sign-in step to stop at."""
    return redirect("couples:pairing")


def profile(request):
    """Name and mascot. This is the whole of "your account"."""
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("games:room")
    return render(request, "account/profile.html", {"form": form})
