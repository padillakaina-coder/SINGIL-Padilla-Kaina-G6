from decimal import Decimal
import smtplib

from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count, Q, Sum
from django.shortcuts import redirect, render
from django.urls import reverse_lazy

from debts.models import Person, Transaction, refresh_statuses
from .decorators import role_required
from .forms import ProfileForm, RegisterForm
from .models import User


def register(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    form = RegisterForm(request.POST or None)
    if request.method == 'POST':
        if form.is_valid():
            form.save()
            messages.success(request, 'Account created! You can now log in.')
            return redirect('login')
        messages.error(request, 'Please fix the errors below.')
    return render(request, 'accounts/register.html', {'form': form})


class SingilLoginView(auth_views.LoginView):
    template_name = 'accounts/login.html'
    redirect_authenticated_user = True

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        form.fields['username'].widget.attrs.setdefault('placeholder', 'you@example.com')
        form.fields['password'].widget.attrs.setdefault('placeholder', 'Enter your password')
        return form

    def form_valid(self, form):
        messages.success(self.request, 'Welcome back!')
        return super().form_valid(form)

    def form_invalid(self, form):
        messages.error(self.request, 'Invalid email or password.')
        return super().form_invalid(form)


class SingilLogoutView(auth_views.LogoutView):
    def post(self, request, *args, **kwargs):
        messages.success(request, 'You have been logged out.')
        return super().post(request, *args, **kwargs)


@login_required
def dashboard(request):
    """Routes each authenticated user to the dashboard for their role."""
    if request.user.role == User.ROLE_ADMIN:
        return redirect('admin_dashboard')
    return redirect('user_dashboard')


@role_required(User.ROLE_USER)
def user_dashboard(request):
    mine = Transaction.objects.filter(person__user=request.user)
    refresh_statuses(mine)

    summary = mine.aggregate(
        total_owed=Sum('remaining_balance', filter=Q(direction=Transaction.BORROWED)),
        total_receivable=Sum('remaining_balance', filter=Q(direction=Transaction.LENT)),
        pending_count=Count('id', filter=Q(status__status_name='Pending')),
        overdue_count=Count('id', filter=Q(status__status_name='Overdue')),
        due_soon_count=Count('id', filter=Q(status__status_name='Due Soon')),
    )
    total_owed = summary['total_owed'] or Decimal('0.00')
    total_receivable = summary['total_receivable'] or Decimal('0.00')

    context = {
        'total_owed': total_owed,
        'total_receivable': total_receivable,
        'net_balance': total_receivable - total_owed,
        'pending_count': summary['pending_count'],
        'overdue_count': summary['overdue_count'],
        'due_soon_count': summary['due_soon_count'],
        'people_count': Person.objects.filter(user=request.user).count(),
        'recent': mine.select_related('person', 'status')[:5],
    }
    return render(request, 'accounts/user_dashboard.html', context)


@role_required(User.ROLE_ADMIN)
def admin_dashboard(request):
    # Admin sees aggregate platform counts only; user transaction details remain private (SDD 1.3).
    registered_users = User.objects.filter(role=User.ROLE_USER)
    context = {
        'total_users': registered_users.count(),
        'total_transactions': Transaction.objects.count(),
        'users': registered_users.order_by('-date_joined')[:10],
    }
    return render(request, 'accounts/admin_dashboard.html', context)


@login_required
def profile(request):
    return render(request, 'accounts/profile.html')


@login_required
def profile_edit(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == 'POST':
        if form.is_valid():
            form.save()
            messages.success(request, 'Profile updated.')
            return redirect('profile')
        messages.error(request, 'Please fix the errors below.')
    return render(request, 'accounts/profile_edit.html', {'form': form})


class SingilPasswordChangeView(LoginRequiredMixin, auth_views.PasswordChangeView):
    template_name = 'accounts/password_change.html'
    success_url = reverse_lazy('profile')

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        form.fields['old_password'].widget.attrs.setdefault('placeholder', 'Enter your current password')
        form.fields['new_password1'].widget.attrs.setdefault('placeholder', 'Enter a new password')
        form.fields['new_password2'].widget.attrs.setdefault('placeholder', 'Confirm your new password')
        return form

    def form_valid(self, form):
        messages.success(self.request, 'Your password has been updated.')
        return super().form_valid(form)


class SingilPasswordResetView(auth_views.PasswordResetView):
    template_name = 'accounts/password_reset_form.html'
    email_template_name = 'accounts/password_reset_email.txt'
    subject_template_name = 'accounts/password_reset_subject.txt'
    success_url = reverse_lazy('password_reset_done')

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        form.fields['email'].widget.attrs.setdefault('placeholder', 'you@example.com')
        return form

    def form_valid(self, form):
        try:
            return super().form_valid(form)
        except (smtplib.SMTPException, OSError):
            messages.error(
                self.request,
                'Unable to send the password reset email right now. Please try again later or contact the administrator.',
            )
            return self.form_invalid(form)


class SingilPasswordResetDoneView(auth_views.PasswordResetDoneView):
    template_name = 'accounts/password_reset_done.html'


class SingilPasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = 'accounts/password_reset_confirm.html'
    success_url = reverse_lazy('password_reset_complete')

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        if 'new_password1' in form.fields:
            form.fields['new_password1'].widget.attrs.setdefault('placeholder', 'Enter a new password')
            form.fields['new_password2'].widget.attrs.setdefault('placeholder', 'Confirm your new password')
        return form


class SingilPasswordResetCompleteView(auth_views.PasswordResetCompleteView):
    template_name = 'accounts/password_reset_complete.html'
