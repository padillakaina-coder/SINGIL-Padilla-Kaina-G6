from django.core.management.base import BaseCommand

from debts.models import Transaction, refresh_statuses


class Command(BaseCommand):
    help = 'Recalculates and updates statuses (Pending, Due Soon, Overdue, Partially Paid, Paid) for all transactions.'

    def handle(self, *args, **options):
        qs = Transaction.objects.all()
        total = qs.count()
        updated = refresh_statuses(qs)
        self.stdout.write(
            self.style.SUCCESS(f'Refreshed statuses: {updated} of {total} transaction(s) updated.')
        )
