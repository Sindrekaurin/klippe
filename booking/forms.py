import re

from django import forms


class CustomerForm(forms.Form):
    name = forms.CharField(label="Fullt navn", max_length=120)
    email = forms.EmailField(label="E-post")
    phone = forms.CharField(label="Mobilnummer", max_length=20, help_text="Vi sender bekreftelse og påminnelse på SMS.")
    note = forms.CharField(
        label="Melding til frisøren (valgfritt)",
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )
    accept = forms.BooleanField(
        label="Jeg godtar vilkårene for bestilling og avbestilling",
        error_messages={"required": "Du må godta vilkårene for å gå videre."},
    )

    def clean_phone(self):
        digits = re.sub(r"\D", "", self.cleaned_data["phone"])
        if digits.startswith("0047"):
            digits = digits[4:]
        elif digits.startswith("47") and len(digits) == 10:
            digits = digits[2:]
        if not re.fullmatch(r"[49]\d{7}", digits):
            raise forms.ValidationError("Oppgi et norsk mobilnummer med 8 siffer.")
        return "+47" + digits


class PaymentForm(forms.Form):
    method = forms.ChoiceField(widget=forms.RadioSelect, choices=[])

    def __init__(self, *args, methods, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["method"].choices = methods
        self.fields["method"].initial = methods[0][0]
