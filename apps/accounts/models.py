"""User identity.

Email is the login handle (allauth is configured for email auth), so the
username field is dropped entirely. Everything cosmetic that belongs to a
person rather than to a couple lives here: display name, mascot skin, ink.
"""
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils.translation import gettext_lazy as _


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create(self, email, password, **extra):
        if not email:
            raise ValueError("An email address is required.")
        user = self.model(email=self.normalize_email(email), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self._create(email, password, **extra)


class MascotSkin(models.TextChoices):
    CAT = "cat", _("Chat")
    FOX = "fox", _("Renard")
    BUN = "bun", _("Lapin")
    FROG = "frog", _("Grenouille")


class User(AbstractUser):
    username = None
    email = models.EmailField(_("email address"), unique=True)
    display_name = models.CharField(max_length=40, blank=True)
    mascot_skin = models.CharField(max_length=16, choices=MascotSkin.choices, default=MascotSkin.CAT)
    # Stored as a CSS custom-property name, not a raw hex, so the palette stays
    # owned by the stylesheet and a redesign never touches the database.
    ink = models.CharField(max_length=16, default="ink-one")

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    objects = UserManager()

    class Meta:
        ordering = ("email",)

    def __str__(self) -> str:
        return self.display_name or self.email

    @property
    def short_name(self) -> str:
        return self.display_name or self.email.split("@")[0]
