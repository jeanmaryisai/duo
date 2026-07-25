from django import forms

from .models import MascotSkin, MascotStyle, User


class ProfileForm(forms.ModelForm):
    """Name + mascot. There is no account to edit beyond this."""

    class Meta:
        model = User
        fields = ["display_name", "mascot_skin", "mascot_style", "ink"]
        labels = {
            "display_name": "Ton petit nom",
            "mascot_skin": "Ta mascotte",
            "mascot_style": "Son style",
            "ink": "Ta couleur",
        }
        widgets = {
            "display_name": forms.TextInput(attrs={"placeholder": "Ton petit nom", "maxlength": 40}),
            "mascot_skin": forms.RadioSelect(choices=MascotSkin.choices),
            "mascot_style": forms.RadioSelect(choices=MascotStyle.choices),
            "ink": forms.RadioSelect(choices=[("ink-one", "Framboise"), ("ink-two", "Vert")]),
        }
