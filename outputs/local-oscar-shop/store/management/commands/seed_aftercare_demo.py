import json
import secrets
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from store.aftercare_demo import seed_order
from oscar.core.loading import get_model

class Command(BaseCommand):
    help = 'Create a fictional demo buyer and dispatched order; never use a live database.'
    def handle(self, *args, **options):
        if settings.STOREFRONT_CHECKOUT_MODE != 'demo':
            raise CommandError('Demo mode required.')
        path = settings.DATA_DIR / 'aftercare-demo-login.json'
        if path.exists():
            self.stdout.write('Demo already seeded; see the existing private local login file.')
            return
        password = secrets.token_urlsafe(18)
        user = get_user_model().objects.create_user('care-demo', 'care-demo@example.test', password)
        order = seed_order(user, 'DEMO-CARE-001')
        kind, _ = get_model('catalogue', 'ProductClass').objects.get_or_create(name='Aftercare demo goods')
        product = get_model('catalogue', 'Product').objects.create(title='Everyday Ceramic Mug',
            product_class=kind, is_public=True,
            description='Demonstration ceramic mug for the aftercare workflow. Capacity, dimensions and materials specification have not been supplied; ask staff rather than inventing them.')
        order.lines.update(product=product)
        path.write_text(json.dumps({'username': user.username, 'password': password,
            'url': '/assistant/orders/' + order.number + '/'}, indent=2), encoding='utf-8')
        call_command('index_aftercare', policies=settings.BASE_DIR / 'aftercare-policies.demo.json')
        self.stdout.write('Demo created. Credentials remain in aftercare-demo-login.json; not printed.')
