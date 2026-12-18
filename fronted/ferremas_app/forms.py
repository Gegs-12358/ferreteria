from django import forms

from .models import MensajeContacto


class ContactoForm(forms.ModelForm):
    class Meta:
        model = MensajeContacto
        fields = ['nombre', 'email', 'asunto', 'mensaje']
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control', 'maxlength': 100}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'asunto': forms.TextInput(attrs={'class': 'form-control', 'maxlength': 120}),
            'mensaje': forms.Textarea(attrs={'class': 'form-control', 'rows': 5, 'maxlength': 2000}),
        }
        labels = {'email': 'Correo electrónico'}
