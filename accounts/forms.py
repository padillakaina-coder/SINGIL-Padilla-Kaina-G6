from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import User


class UserFieldsMixin:
    """Shared field setup and normalization for user account forms."""

    FIELD_PLACEHOLDERS = {
        'first_name': 'e.g., Juan',
        'last_name': 'e.g., Dela Cruz',
        'email': 'you@example.com',
        'contact_number': '0917 123 4567 (optional)',
    }

    def configure_user_fields(self):
        self.fields['first_name'].required = True
        self.fields['last_name'].required = True
        for name, placeholder in self.FIELD_PLACEHOLDERS.items():
            if name in self.fields:
                self.fields[name].widget.attrs.setdefault('placeholder', placeholder)

    def clean_first_name(self):
        name = self.cleaned_data['first_name'].strip()
        if not name:
            raise forms.ValidationError('First name is required.')
        return name

    def clean_last_name(self):
        name = self.cleaned_data['last_name'].strip()
        if not name:
            raise forms.ValidationError('Last name is required.')
        return name

    def clean_contact_number(self):
        return self.cleaned_data.get('contact_number', '').strip()


class RegisterForm(UserFieldsMixin, UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('first_name', 'last_name', 'email', 'contact_number')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.configure_user_fields()
        self.fields['password1'].widget.attrs.setdefault('placeholder', 'Create a strong password')
        self.fields['password2'].widget.attrs.setdefault('placeholder', 'Confirm your password')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email


class ProfileForm(UserFieldsMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email', 'contact_number')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.configure_user_fields()

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('This email is already used by another account.')
        return email
