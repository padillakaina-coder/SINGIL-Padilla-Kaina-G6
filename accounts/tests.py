from datetime import timedelta
from decimal import Decimal
import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from debts.models import DebtStatus, Person, Transaction

User = get_user_model()


class StandardFeaturesTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email='member@example.com',
            password='StrongPassword123!',
            first_name='Kaina',
            last_name='Padilla',
            contact_number='09170001111',
            role='USER',
        )
        self.other_user = User.objects.create_user(
            email='other@example.com',
            password='StrongPassword123!',
            first_name='Other',
            last_name='User',
            role='USER',
        )
        self.admin = User.objects.create_superuser(
            email='sysadmin@example.com',
            password='AdminPassword123!',
            first_name='Admin',
            last_name='Account',
        )

    def test_register_valid_and_duplicate_email_rejected(self):
        resp = self.client.post(reverse('register'), {
            'first_name': 'New',
            'last_name': 'Member',
            'email': 'NewMember@Example.com',
            'contact_number': '09175556666',
            'password1': 'UniquePass123!',
            'password2': 'UniquePass123!',
        })
        self.assertRedirects(resp, reverse('login'))
        self.assertTrue(User.objects.filter(email='newmember@example.com').exists())

        # Duplicate email rejected (case-insensitive)
        dup = self.client.post(reverse('register'), {
            'first_name': 'Another',
            'last_name': 'Person',
            'email': 'NEWMEMBER@example.com',
            'contact_number': '',
            'password1': 'UniquePass123!',
            'password2': 'UniquePass123!',
        })
        self.assertEqual(dup.status_code, 200)
        self.assertContains(dup, 'An account with this email already exists.')

    def test_login_valid_and_invalid_credentials(self):
        bad = self.client.post(reverse('login'), {
            'username': 'member@example.com',
            'password': 'WrongPassword!',
        })
        self.assertEqual(bad.status_code, 200)
        self.assertContains(bad, 'Invalid email or password.')

        good = self.client.post(reverse('login'), {
            'username': 'member@example.com',
            'password': 'StrongPassword123!',
        })
        self.assertRedirects(good, reverse('dashboard'), fetch_redirect_response=False)

    def test_logout_uses_post_only(self):
        self.client.force_login(self.user)
        get_resp = self.client.get(reverse('logout'))
        self.assertEqual(get_resp.status_code, 405)

        post_resp = self.client.post(reverse('logout'))
        self.assertRedirects(post_resp, reverse('login'))

    def test_role_based_dashboard_isolation(self):
        # Regular user redirected to user dashboard and blocked from admin dashboard
        self.client.force_login(self.user)
        self.assertRedirects(self.client.get(reverse('dashboard')), reverse('user_dashboard'))
        self.assertRedirects(
            self.client.get(reverse('admin_dashboard')),
            reverse('dashboard'),
            fetch_redirect_response=False,
        )

        # Admin redirected to admin dashboard and blocked from user dashboard
        self.client.force_login(self.admin)
        self.assertRedirects(self.client.get(reverse('dashboard')), reverse('admin_dashboard'))
        self.assertRedirects(
            self.client.get(reverse('user_dashboard')),
            reverse('dashboard'),
            fetch_redirect_response=False,
        )

    def test_profile_view_and_edit_validation(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse('profile')).status_code, 200)

        # Blank first_name rejected
        blank_resp = self.client.post(reverse('profile_edit'), {
            'first_name': '   ',
            'last_name': 'Padilla',
            'email': 'member@example.com',
            'contact_number': '09170001111',
        })
        self.assertEqual(blank_resp.status_code, 200)

        # Duplicate email rejected
        dup_resp = self.client.post(reverse('profile_edit'), {
            'first_name': 'Kaina',
            'last_name': 'Padilla',
            'email': 'other@example.com',
            'contact_number': '09170001111',
        })
        self.assertEqual(dup_resp.status_code, 200)
        self.assertContains(dup_resp, 'already used by another account')

        # Valid update saves and redirects
        ok_resp = self.client.post(reverse('profile_edit'), {
            'first_name': 'Kaina B.',
            'last_name': 'Padilla',
            'email': 'member@example.com',
            'contact_number': '09179998888',
        })
        self.assertRedirects(ok_resp, reverse('profile'))
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Kaina B.')
        self.assertEqual(self.user.contact_number, '09179998888')

    def test_user_dashboard_displays_own_totals_only(self):
        today = timezone.localdate()
        pending = DebtStatus.objects.get(status_name='Pending')
        p1 = Person.objects.create(user=self.user, person_name='Friend One')
        p2 = Person.objects.create(user=self.other_user, person_name='Other Friend')

        Transaction.objects.create(
            person=p1, status=pending, direction=Transaction.LENT,
            principal_amount=Decimal('750.00'), remaining_balance=Decimal('750.00'),
            transaction_date=today, due_date=today + timedelta(days=5),
        )
        Transaction.objects.create(
            person=p2, status=pending, direction=Transaction.LENT,
            principal_amount=Decimal('9999.00'), remaining_balance=Decimal('9999.00'),
            transaction_date=today, due_date=today + timedelta(days=5),
        )

        self.client.force_login(self.user)
        resp = self.client.get(reverse('user_dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['total_receivable'], Decimal('750.00'))
        self.assertEqual(resp.context['total_owed'], 0)

    def test_password_reset_flow(self):
        get_resp = self.client.get(reverse('password_reset'))
        self.assertEqual(get_resp.status_code, 200)

        post_resp = self.client.post(reverse('password_reset'), {'email': self.user.email})
        self.assertRedirects(post_resp, reverse('password_reset_done'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.user.email])

        match = re.search(r'(/password-reset/confirm/[^\s]+)', mail.outbox[0].body)
        self.assertIsNotNone(match)
        confirm_url = match.group(1)

        # Follow token-to-session redirect, then submit new password
        confirm_page = self.client.get(confirm_url, follow=True)
        self.assertEqual(confirm_page.status_code, 200)
        set_url = confirm_page.redirect_chain[-1][0]

        done_resp = self.client.post(set_url, {
            'new_password1': 'ResetStrongPass456!',
            'new_password2': 'ResetStrongPass456!',
        })
        self.assertRedirects(done_resp, reverse('password_reset_complete'))

        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('ResetStrongPass456!'))
        self.assertFalse(self.user.check_password('StrongPassword123!'))

    def test_password_change_flow(self):
        anon = self.client.get(reverse('password_change'))
        self.assertEqual(anon.status_code, 302)

        self.client.force_login(self.user)
        resp = self.client.post(reverse('password_change'), {
            'old_password': 'StrongPassword123!',
            'new_password1': 'UpdatedStrongPass789!',
            'new_password2': 'UpdatedStrongPass789!',
        })
        self.assertRedirects(resp, reverse('profile'))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('UpdatedStrongPass789!'))
