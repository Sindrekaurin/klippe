import time

from django import forms
from django.core import signing

from .models import Lead


class BotShieldMixin(forms.Form):
    nettside2 = forms.CharField(required=False)  # honningfelle
    ts = forms.CharField(required=False, widget=forms.HiddenInput)

    MIN_SEK = 3
    MAX_SEK = 60 * 60 * 12

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial["ts"] = signing.dumps(time.time(), salt="kontakt")

    def er_bot(self):
        if self.cleaned_data.get("nettside2"):
            return True
        try:
            start = signing.loads(
                self.cleaned_data.get("ts", ""),
                salt="kontakt",
                max_age=self.MAX_SEK,
            )
        except signing.BadSignature:
            return True
        return time.time() - start < self.MIN_SEK


class ContactForm(BotShieldMixin, forms.ModelForm):
    class Meta:
        model = Lead
        fields = ['name', 'salon_name', 'email', 'phone', 'size', 'message']
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'Ditt navn'}),
            'salon_name': forms.TextInput(attrs={'placeholder': 'Salongens navn'}),
            'email': forms.EmailInput(attrs={'placeholder': 'deg@salong.no'}),
            'phone': forms.TextInput(attrs={'placeholder': 'Telefonnummer (valgfritt)'}),
            'message': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Fortell oss litt om salongen din...'}),
        }