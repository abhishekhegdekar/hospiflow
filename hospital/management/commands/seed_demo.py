from django.core.management.base import BaseCommand

from hospital.demo import DOCTORS, demo_password, seed


class Command(BaseCommand):
    help = "Create demo staff accounts and realistic sample hospital data (all fictional)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing hospital data first.")
        parser.add_argument("--patients", type=int, default=220)

    def handle(self, *args, reset, patients, **options):
        seed(reset=reset, patients=patients)
        self.stdout.write(self.style.SUCCESS("Demo data ready."))
        self.stdout.write(f"Logins (password: {demo_password()}):")
        self.stdout.write("  admin      -> Admin dashboard")
        self.stdout.write("  reception  -> Front desk")
        self.stdout.write(f"  {DOCTORS[0][0]:<10} -> Doctor queue")
        self.stdout.write("  lab        -> Lab worklist")
        self.stdout.write("  pharmacy   -> Pharmacy stock")
