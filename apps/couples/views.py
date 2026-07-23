from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from . import services


@login_required
def pairing(request):
    couple = services.get_active_couple(request.user)
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "create":
                services.create_couple(request.user, request.POST.get("name", "").strip())
            elif action == "join":
                services.join_couple(request.user, request.POST.get("code", ""))
            elif action == "leave":
                services.leave_couple(request.user)
                return redirect("couples:pairing")
        except services.PairingError as exc:
            messages.error(request, str(exc))
            return redirect("couples:pairing")
        return redirect("games:room")
    return render(request, "couples/pairing.html", {"couple": couple})
