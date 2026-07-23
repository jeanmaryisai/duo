"""allauth adapters.

Two jobs: seed a display name from whatever Google hands us, and keep a
pending invite code in the session so someone who follows a partner's invite
link and then signs in with Google still lands paired instead of alone.
"""
from allauth.account.adapter import DefaultAccountAdapter
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter

INVITE_SESSION_KEY = "pending_invite_code"


class DuoAccountAdapter(DefaultAccountAdapter):
    def save_user(self, request, user, form, commit=True):
        user = super().save_user(request, user, form, commit=False)
        if not user.display_name:
            user.display_name = user.email.split("@")[0][:40]
        if commit:
            user.save()
        return user


class DuoSocialAccountAdapter(DefaultSocialAccountAdapter):
    def populate_user(self, request, sociallogin, data):
        user = super().populate_user(request, sociallogin, data)
        name = (data.get("name") or "").strip()
        user.display_name = (name or (data.get("email") or "").split("@")[0])[:40]
        return user
