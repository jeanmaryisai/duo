from django import forms

from .models import MascotSkin, User


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["display_name", "mascot_skin", "ink"]
        labels = {
            "display_name": "Ton petit nom",
            "mascot_skin": "Ta mascotte",
            "ink": "Ta couleur",
        }
        widgets = {
            "display_name": forms.TextInput(attrs={"placeholder": "Ton petit nom"}),
            "mascot_skin": forms.RadioSelect(choices=MascotSkin.choices),
            "ink": forms.RadioSelect(choices=[("ink-one", "Rose"), ("ink-two", "Aqua")]),
        }
