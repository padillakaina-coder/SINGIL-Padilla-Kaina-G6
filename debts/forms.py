from decimal import Decimal

from django import forms
from django.db.models import Sum
from django.utils import timezone

from .models import Person, Repayment, Transaction


class PersonForm(forms.ModelForm):
    class Meta:
        model = Person
        fields = ('person_name', 'relationship', 'contact_info')
        widgets = {
            'person_name': forms.TextInput(attrs={'placeholder': 'e.g., Maria Santos'}),
            'contact_info': forms.TextInput(attrs={'placeholder': 'Phone, Messenger, or email (optional)'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_person_name(self):  # BR-06
        name = self.cleaned_data['person_name'].strip()
        if not name:
            raise forms.ValidationError('Person name cannot be blank.')
        qs = Person.objects.filter(user=self.user, person_name__iexact=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('You already have a person with this name.')
        return name

    def clean_contact_info(self):
        return self.cleaned_data.get('contact_info', '').strip()


class TransactionForm(forms.ModelForm):
    class Meta:
        model = Transaction
        fields = (
            'person',
            'direction',
            'principal_amount',
            'transaction_date',
            'due_date',
            'purpose',
            'notes',
        )
        widgets = {
            'principal_amount': forms.NumberInput(attrs={
                'step': '0.01',
                'min': '0.01',
                'placeholder': '0.00',
            }),
            'transaction_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'due_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'purpose': forms.TextInput(attrs={'placeholder': 'e.g., Lunch, groceries, tuition share'}),
            'notes': forms.Textarea(attrs={
                'rows': 3,
                'placeholder': 'Optional reminders or payment terms...',
            }),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        # BR-03/BR-06: a user can only pick their own people
        self.fields['person'].queryset = Person.objects.filter(user=user)
        self.fields['person'].empty_label = 'Select a person'

    def clean(self):
        data = super().clean()
        tdate = data.get('transaction_date')
        due = data.get('due_date')
        amount = data.get('principal_amount')
        direction = data.get('direction')

        if tdate and tdate > timezone.localdate():  # BR-10
            self.add_error('transaction_date', 'The transaction date cannot be later than today.')
        if tdate and due and due < tdate:  # BR-09
            self.add_error('due_date', 'The due date must be on or after the transaction date.')

        if self.instance.pk:  # editing an existing transaction
            paid = (
                self.instance.repayments.aggregate(total=Sum('amount_paid'))['total']
                or Decimal('0.00')
            )
            if amount is not None and amount < paid:  # BR-17
                self.add_error(
                    'principal_amount',
                    f'The amount cannot be lower than the ₱{paid} already repaid.',
                )
            if paid > 0 and direction and direction != self.instance.direction:  # BR-07
                self.add_error(
                    'direction',
                    'The direction cannot be changed after a repayment has been recorded.',
                )
            earliest_payment = (
                self.instance.repayments.order_by('payment_date')
                .values_list('payment_date', flat=True)
                .first()
            )
            if tdate and earliest_payment and tdate > earliest_payment:  # BR-13 consistency
                self.add_error(
                    'transaction_date',
                    f'The transaction date cannot be later than an existing repayment date ({earliest_payment:%b %d, %Y}).',
                )
        return data

    def clean_purpose(self):
        return self.cleaned_data.get('purpose', '').strip()

    def clean_notes(self):
        return self.cleaned_data.get('notes', '').strip()


class RepaymentForm(forms.ModelForm):
    class Meta:
        model = Repayment
        fields = ('amount_paid', 'payment_date', 'notes')
        widgets = {
            'amount_paid': forms.NumberInput(attrs={
                'step': '0.01',
                'min': '0.01',
                'placeholder': '0.00',
            }),
            'payment_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'notes': forms.Textarea(attrs={
                'rows': 3,
                'placeholder': 'e.g., GCash transfer, cash in person (optional)',
            }),
        }

    def __init__(self, *args, transaction=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.transaction = transaction
        if transaction is not None:
            self.fields['amount_paid'].widget.attrs['max'] = str(transaction.remaining_balance)

    def clean(self):
        data = super().clean()
        amount = data.get('amount_paid')
        pdate = data.get('payment_date')
        tx = self.transaction

        if tx.remaining_balance <= 0:  # BR-16
            raise forms.ValidationError('This transaction is already fully paid.')
        if amount is not None and amount > tx.remaining_balance:  # BR-12
            self.add_error(
                'amount_paid',
                f'The payment cannot be more than the remaining balance of ₱{tx.remaining_balance}.',
            )
        if pdate:
            if pdate < tx.transaction_date:  # BR-13
                self.add_error(
                    'payment_date',
                    'The payment date cannot be earlier than the transaction date.',
                )
            if pdate > timezone.localdate():
                self.add_error('payment_date', 'The payment date cannot be later than today.')
        return data

    def clean_notes(self):
        return self.cleaned_data.get('notes', '').strip()
