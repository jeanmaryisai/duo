"""allauth adapters.

Two jobs, both about seeding `display_name` on signup: the account adapter
falls back to the local part of the email for email/password signup, and the
social adapter seeds it from the name (or email) Google's profile data hands
us. Pairing is unrelated to login and fully manual — a six-character invite
code typed into `templates/couples/pairing.html` (see
`apps.couples.services.join_couple`) — there is no invite-link/session flow
tying it to Google sign-in.
"""
from allauth.account.adapter import DefaultAccountAdapter
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter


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
