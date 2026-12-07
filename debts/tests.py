from datetime import timedelta
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import DebtStatus, Person, Repayment, Transaction

User = get_user_model()


class CoreFeatureHardeningTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.user_a = User.objects.create_user(
            email='usera@example.com',
            password='StrongPassword123!',
            first_name='Alice',
            last_name='Cruz',
            role='USER',
        )
        self.user_b = User.objects.create_user(
            email='userb@example.com',
            password='StrongPassword123!',
            first_name='Bob',
            last_name='Reyes',
            role='USER',
        )
        self.admin_user = User.objects.create_superuser(
            email='admin@example.com',
            password='AdminPassword123!',
            first_name='System',
            last_name='Admin',
        )

        self.person_a = Person.objects.create(
            user=self.user_a,
            person_name='Juan Dela Cruz',
            relationship='Friend',
            contact_info='09171234567',
        )
        self.person_b = Person.objects.create(
            user=self.user_b,
            person_name='Maria Santos',
            relationship='Classmate',
        )
        self.pending_status = DebtStatus.objects.get(status_name='Pending')
        self.tx_a = Transaction.objects.create(
            person=self.person_a,
            status=self.pending_status,
            direction=Transaction.LENT,
            principal_amount=Decimal('1000.00'),
            remaining_balance=Decimal('1000.00'),
            transaction_date=self.today - timedelta(days=2),
            due_date=self.today + timedelta(days=10),
            purpose='Lunch money',
        )

    # 1. Login required
    def test_core_views_require_login(self):
        protected_urls = [
            reverse('person_list'),
            reverse('person_edit', args=[self.person_a.pk]),
            reverse('person_delete', args=[self.person_a.pk]),
            reverse('transaction_list'),
            reverse('transaction_create'),
            reverse('transaction_detail', args=[self.tx_a.pk]),
            reverse('transaction_edit', args=[self.tx_a.pk]),
            reverse('transaction_delete', args=[self.tx_a.pk]),
            reverse('repayment_create', args=[self.tx_a.pk]),
        ]
        login_url = reverse('login')
        for url in protected_urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 302, f'Expected redirect for {url}')
            self.assertTrue(resp.url.startswith(login_url), f'Expected login redirect for {url}')

    # 2. Role-based access control
    def test_admin_blocked_from_core_feature_views(self):
        self.client.force_login(self.admin_user)
        blocked_urls = [
            reverse('person_list'),
            reverse('transaction_list'),
            reverse('transaction_create'),
            reverse('transaction_detail', args=[self.tx_a.pk]),
            reverse('repayment_create', args=[self.tx_a.pk]),
        ]
        for url in blocked_urls:
            resp = self.client.get(url, follow=True)
            self.assertRedirects(resp, reverse('admin_dashboard'))

    # 3. Blocked access to another user's records (IDOR protection)
    def test_user_blocked_from_other_users_records(self):
        self.client.force_login(self.user_b)

        # Cannot view, edit, delete, or repay User A's transaction
        for url_name in ('transaction_detail', 'transaction_edit', 'transaction_delete', 'repayment_create'):
            url = reverse(url_name, args=[self.tx_a.pk])
            self.assertEqual(self.client.get(url).status_code, 404, f'GET {url_name} should 404')
            self.assertEqual(self.client.post(url, {}).status_code, 404, f'POST {url_name} should 404')

        # Cannot edit or delete User A's person
        for url_name in ('person_edit', 'person_delete'):
            url = reverse(url_name, args=[self.person_a.pk])
            self.assertEqual(self.client.get(url).status_code, 404)
            self.assertEqual(self.client.post(url, {'person_name': 'Hacked'}).status_code, 404)

        # Cannot create a transaction referencing User A's person
        resp = self.client.post(reverse('transaction_create'), {
            'person': self.person_a.pk,
            'direction': Transaction.LENT,
            'principal_amount': '500.00',
            'transaction_date': self.today.isoformat(),
            'due_date': (self.today + timedelta(days=5)).isoformat(),
            'purpose': 'Unauthorized link',
        })
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Transaction.objects.filter(person__user=self.user_b).count(), 0)

        # User A's records remain untouched
        self.tx_a.refresh_from_db()
        self.person_a.refresh_from_db()
        self.assertEqual(self.person_a.person_name, 'Juan Dela Cruz')
        self.assertEqual(self.tx_a.remaining_balance, Decimal('1000.00'))

    # 4. Person creation: valid + duplicate rejected
    def test_create_person_valid_and_duplicate_rejected(self):
        self.client.force_login(self.user_a)
        resp = self.client.post(reverse('person_list'), {
            'person_name': 'Pedro Penduko',
            'relationship': 'Coworker',
            'contact_info': '09991112222',
        })
        self.assertRedirects(resp, reverse('person_list'))
        self.assertTrue(Person.objects.filter(user=self.user_a, person_name='Pedro Penduko').exists())

        # Duplicate name (case-insensitive) is rejected (BR-06)
        dup_resp = self.client.post(reverse('person_list'), {
            'person_name': 'pedro penduko',
            'relationship': 'Friend',
            'contact_info': '',
        })
        self.assertEqual(dup_resp.status_code, 200)
        self.assertContains(dup_resp, 'You already have a person with this name.')
        self.assertEqual(Person.objects.filter(user=self.user_a, person_name__iexact='Pedro Penduko').count(), 1)

    # 5. ISS-01 fix: Person edit valid and duplicate check
    def test_edit_person_valid_and_duplicate_rejected(self):
        self.client.force_login(self.user_a)
        other_person = Person.objects.create(user=self.user_a, person_name='Ana Lopez')

        # Updating contact/relationship while keeping same name succeeds
        resp = self.client.post(reverse('person_edit', args=[self.person_a.pk]), {
            'person_name': 'Juan Dela Cruz',
            'relationship': 'Family',
            'contact_info': '09189990000',
        })
        self.assertRedirects(resp, reverse('person_list'))
        self.person_a.refresh_from_db()
        self.assertEqual(self.person_a.relationship, 'Family')
        self.assertEqual(self.person_a.contact_info, '09189990000')

        # Renaming to another existing person's name is rejected
        bad_resp = self.client.post(reverse('person_edit', args=[self.person_a.pk]), {
            'person_name': other_person.person_name.lower(),
            'relationship': 'Family',
            'contact_info': '09189990000',
        })
        self.assertEqual(bad_resp.status_code, 200)
        self.assertContains(bad_resp, 'You already have a person with this name.')

    # 6. Person delete confirmation + BR-11 protection
    def test_delete_person_confirmation_and_protected_with_transactions(self):
        self.client.force_login(self.user_a)
        deletable = Person.objects.create(user=self.user_a, person_name='Temp Contact')

        # GET displays confirmation without deleting
        get_resp = self.client.get(reverse('person_delete', args=[deletable.pk]))
        self.assertEqual(get_resp.status_code, 200)
        self.assertTrue(Person.objects.filter(pk=deletable.pk).exists())

        # POST deletes person without transactions
        post_resp = self.client.post(reverse('person_delete', args=[deletable.pk]))
        self.assertRedirects(post_resp, reverse('person_list'))
        self.assertFalse(Person.objects.filter(pk=deletable.pk).exists())

        # Person with transactions cannot be deleted (BR-11)
        protected_resp = self.client.post(reverse('person_delete', args=[self.person_a.pk]))
        self.assertRedirects(protected_resp, reverse('person_list'))
        self.assertTrue(Person.objects.filter(pk=self.person_a.pk).exists())

    # 7. Transaction creation: valid input
    def test_create_transaction_valid_input(self):
        self.client.force_login(self.user_a)
        resp = self.client.post(reverse('transaction_create'), {
            'person': self.person_a.pk,
            'direction': Transaction.BORROWED,
            'principal_amount': '2500.50',
            'transaction_date': self.today.isoformat(),
            'due_date': (self.today + timedelta(days=14)).isoformat(),
            'purpose': 'Textbooks',
            'notes': 'Pay next payday',
        })
        tx = Transaction.objects.exclude(pk=self.tx_a.pk).get()
        self.assertRedirects(resp, reverse('transaction_detail', args=[tx.pk]))
        self.assertEqual(tx.remaining_balance, Decimal('2500.50'))
        self.assertEqual(tx.status.status_name, 'Pending')

    # 8. Transaction creation: invalid inputs rejected server-side
    def test_create_transaction_invalid_input_rejected(self):
        self.client.force_login(self.user_a)
        initial_count = Transaction.objects.count()

        invalid_payloads = [
            # Negative amount (BR-08)
            {
                'person': self.person_a.pk,
                'direction': Transaction.LENT,
                'principal_amount': '-100.00',
                'transaction_date': self.today.isoformat(),
                'due_date': (self.today + timedelta(days=5)).isoformat(),
            },
            # Amount exceeding max 999,999.99 (BR-08)
            {
                'person': self.person_a.pk,
                'direction': Transaction.LENT,
                'principal_amount': '1000000.00',
                'transaction_date': self.today.isoformat(),
                'due_date': (self.today + timedelta(days=5)).isoformat(),
            },
            # Future transaction date (BR-10)
            {
                'person': self.person_a.pk,
                'direction': Transaction.LENT,
                'principal_amount': '500.00',
                'transaction_date': (self.today + timedelta(days=1)).isoformat(),
                'due_date': (self.today + timedelta(days=5)).isoformat(),
            },
            # Due date earlier than transaction date (BR-09)
            {
                'person': self.person_a.pk,
                'direction': Transaction.LENT,
                'principal_amount': '500.00',
                'transaction_date': self.today.isoformat(),
                'due_date': (self.today - timedelta(days=1)).isoformat(),
            },
        ]
        for payload in invalid_payloads:
            resp = self.client.post(reverse('transaction_create'), payload)
            self.assertEqual(resp.status_code, 200)
        self.assertEqual(Transaction.objects.count(), initial_count)

    # 9. Transaction edit: valid recalculation
    def test_edit_transaction_recalculates_balance_and_status(self):
        self.client.force_login(self.user_a)
        Repayment.objects.create(
            transaction=self.tx_a,
            amount_paid=Decimal('400.00'),
            payment_date=self.today - timedelta(days=1),
            payment_type=Repayment.PARTIAL,
        )
        self.tx_a.remaining_balance = Decimal('600.00')
        self.tx_a.save()

        # Lower principal to 400.00 -> remaining balance becomes 0 and status becomes Paid
        resp = self.client.post(reverse('transaction_edit', args=[self.tx_a.pk]), {
            'person': self.person_a.pk,
            'direction': Transaction.LENT,
            'principal_amount': '400.00',
            'transaction_date': self.tx_a.transaction_date.isoformat(),
            'due_date': self.tx_a.due_date.isoformat(),
            'purpose': 'Adjusted lunch',
            'notes': '',
        })
        self.assertRedirects(resp, reverse('transaction_detail', args=[self.tx_a.pk]))
        self.tx_a.refresh_from_db()
        self.assertEqual(self.tx_a.remaining_balance, Decimal('0.00'))
        self.assertEqual(self.tx_a.status.status_name, 'Paid')

    # 10. Transaction edit: invalid rules enforced (BR-07, BR-17, BR-13 consistency)
    def test_edit_transaction_invalid_rules_enforced(self):
        self.client.force_login(self.user_a)
        repay_date = self.today - timedelta(days=1)
        Repayment.objects.create(
            transaction=self.tx_a,
            amount_paid=Decimal('400.00'),
            payment_date=repay_date,
            payment_type=Repayment.PARTIAL,
        )
        self.tx_a.remaining_balance = Decimal('600.00')
        self.tx_a.save()

        # Amount below total repaid (BR-17)
        resp1 = self.client.post(reverse('transaction_edit', args=[self.tx_a.pk]), {
            'person': self.person_a.pk,
            'direction': Transaction.LENT,
            'principal_amount': '300.00',
            'transaction_date': self.tx_a.transaction_date.isoformat(),
            'due_date': self.tx_a.due_date.isoformat(),
        })
        self.assertEqual(resp1.status_code, 200)
        self.assertContains(resp1, 'cannot be lower than')

        # Direction change after repayment (BR-07)
        resp2 = self.client.post(reverse('transaction_edit', args=[self.tx_a.pk]), {
            'person': self.person_a.pk,
            'direction': Transaction.BORROWED,
            'principal_amount': '1000.00',
            'transaction_date': self.tx_a.transaction_date.isoformat(),
            'due_date': self.tx_a.due_date.isoformat(),
        })
        self.assertEqual(resp2.status_code, 200)
        self.assertContains(resp2, 'direction cannot be changed')

        # Transaction date moved after existing repayment date
        resp3 = self.client.post(reverse('transaction_edit', args=[self.tx_a.pk]), {
            'person': self.person_a.pk,
            'direction': Transaction.LENT,
            'principal_amount': '1000.00',
            'transaction_date': self.today.isoformat(),
            'due_date': self.tx_a.due_date.isoformat(),
        })
        self.assertEqual(resp3.status_code, 200)
        self.assertContains(resp3, 'existing repayment date')

    # 11. Transaction deletion confirmation & cascade (BR-29)
    def test_delete_transaction_requires_post_and_cascades_repayments(self):
        self.client.force_login(self.user_a)
        Repayment.objects.create(
            transaction=self.tx_a,
            amount_paid=Decimal('200.00'),
            payment_date=self.today,
            payment_type=Repayment.PARTIAL,
        )

        # GET renders confirmation without deleting
        get_resp = self.client.get(reverse('transaction_delete', args=[self.tx_a.pk]))
        self.assertEqual(get_resp.status_code, 200)
        self.assertTrue(Transaction.objects.filter(pk=self.tx_a.pk).exists())

        # POST deletes transaction and cascades repayments
        post_resp = self.client.post(reverse('transaction_delete', args=[self.tx_a.pk]))
        self.assertRedirects(post_resp, reverse('transaction_list'))
        self.assertFalse(Transaction.objects.filter(pk=self.tx_a.pk).exists())
        self.assertEqual(Repayment.objects.count(), 0)

    # 12. Valid partial & full repayments
    def test_record_partial_and_full_repayment(self):
        self.client.force_login(self.user_a)

        # Partial repayment
        resp1 = self.client.post(reverse('repayment_create', args=[self.tx_a.pk]), {
            'amount_paid': '350.00',
            'payment_date': self.today.isoformat(),
            'notes': 'First installment',
        })
        self.assertRedirects(resp1, reverse('transaction_detail', args=[self.tx_a.pk]))
        self.tx_a.refresh_from_db()
        self.assertEqual(self.tx_a.remaining_balance, Decimal('650.00'))
        self.assertEqual(self.tx_a.status.status_name, 'Partially Paid')
        self.assertEqual(self.tx_a.repayments.first().payment_type, Repayment.PARTIAL)

        # Full repayment clearing the remaining balance
        resp2 = self.client.post(reverse('repayment_create', args=[self.tx_a.pk]), {
            'amount_paid': '650.00',
            'payment_date': self.today.isoformat(),
            'notes': 'Final payment',
        })
        self.assertRedirects(resp2, reverse('transaction_detail', args=[self.tx_a.pk]))
        self.tx_a.refresh_from_db()
        self.assertEqual(self.tx_a.remaining_balance, Decimal('0.00'))
        self.assertEqual(self.tx_a.status.status_name, 'Paid')
        self.assertEqual(
            self.tx_a.repayments.filter(payment_type=Repayment.FULL).count(),
            1,
        )

    # 13. Invalid repayments rejected (BR-12, BR-13, BR-16)
    def test_record_repayment_invalid_input_blocked(self):
        self.client.force_login(self.user_a)

        # Overpayment > remaining balance (BR-12)
        resp1 = self.client.post(reverse('repayment_create', args=[self.tx_a.pk]), {
            'amount_paid': '1500.00',
            'payment_date': self.today.isoformat(),
        })
        self.assertEqual(resp1.status_code, 200)
        self.assertContains(resp1, 'cannot be more than the remaining balance')

        # Payment date earlier than transaction date (BR-13)
        resp2 = self.client.post(reverse('repayment_create', args=[self.tx_a.pk]), {
            'amount_paid': '100.00',
            'payment_date': (self.tx_a.transaction_date - timedelta(days=1)).isoformat(),
        })
        self.assertEqual(resp2.status_code, 200)
        self.assertContains(resp2, 'earlier than the transaction date')

        # Payment date in the future (BR-13)
        resp3 = self.client.post(reverse('repayment_create', args=[self.tx_a.pk]), {
            'amount_paid': '100.00',
            'payment_date': (self.today + timedelta(days=1)).isoformat(),
        })
        self.assertEqual(resp3.status_code, 200)
        self.assertContains(resp3, 'cannot be later than today')
        self.assertEqual(Repayment.objects.count(), 0)

        # Paid transaction blocks further repayments (BR-16)
        self.tx_a.remaining_balance = Decimal('0.00')
        self.tx_a.update_status()
        self.tx_a.save()
        resp4 = self.client.get(reverse('repayment_create', args=[self.tx_a.pk]))
        self.assertRedirects(resp4, reverse('transaction_detail', args=[self.tx_a.pk]))

    # 14. Custom 404 on invalid ID / URL when DEBUG=False
    @override_settings(DEBUG=False)
    def test_invalid_url_and_id_render_custom_404(self):
        self.client.force_login(self.user_a)

        resp_id = self.client.get(reverse('transaction_detail', args=[999999]))
        self.assertEqual(resp_id.status_code, 404)
        self.assertContains(resp_id, '404 — Page Not Found', status_code=404)

        resp_url = self.client.get('/does-not-exist-page/')
        self.assertEqual(resp_url.status_code, 404)
        self.assertContains(resp_url, '404 — Page Not Found', status_code=404)

    # 15. ISS-02 fix: refresh_statuses management command
    def test_refresh_statuses_management_command(self):
        overdue_tx = Transaction.objects.create(
            person=self.person_a,
            status=self.pending_status,  # stale status
            direction=Transaction.LENT,
            principal_amount=Decimal('500.00'),
            remaining_balance=Decimal('500.00'),
            transaction_date=self.today - timedelta(days=10),
            due_date=self.today - timedelta(days=2),
        )
        due_soon_tx = Transaction.objects.create(
            person=self.person_a,
            status=self.pending_status,  # stale status
            direction=Transaction.BORROWED,
            principal_amount=Decimal('300.00'),
            remaining_balance=Decimal('300.00'),
            transaction_date=self.today - timedelta(days=1),
            due_date=self.today + timedelta(days=2),
        )

        out = StringIO()
        call_command('refresh_statuses', stdout=out)

        overdue_tx.refresh_from_db()
        due_soon_tx.refresh_from_db()
        self.assertEqual(overdue_tx.status.status_name, 'Overdue')
        self.assertEqual(due_soon_tx.status.status_name, 'Due Soon')
        self.assertIn('2 of 3 transaction(s) updated', out.getvalue())

    # 16. Database CheckConstraints enforced at DB level
    def test_database_check_constraints_enforced(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Transaction.objects.create(
                    person=self.person_a,
                    status=self.pending_status,
                    direction=Transaction.LENT,
                    principal_amount=Decimal('500.00'),
                    remaining_balance=Decimal('-10.00'),
                    transaction_date=self.today,
                    due_date=self.today + timedelta(days=3),
                )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Transaction.objects.create(
                    person=self.person_a,
                    status=self.pending_status,
                    direction=Transaction.LENT,
                    principal_amount=Decimal('500.00'),
                    remaining_balance=Decimal('500.00'),
                    transaction_date=self.today,
                    due_date=self.today - timedelta(days=1),
                )
