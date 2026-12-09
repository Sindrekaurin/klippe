from django import forms
from .models import Lead

class ContactForm(forms.ModelForm):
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