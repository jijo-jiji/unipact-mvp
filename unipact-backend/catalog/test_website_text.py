"""Website text admins can change, and the bank and sign-up lists."""
from pathlib import Path

from django.conf import settings
from django.test import TestCase
from rest_framework.test import APIClient

from catalog import site_settings
from catalog.website_text import FAQ_CLIENT, WEBSITE
from users.models import StudentProfile, SystemLog, User


class WebsiteTextTests(TestCase):
    def setUp(self):
        self.admin = self.person('ADMIN', 'a@x.test')

    def person(self, role, email):
        return User.objects.create_user(username=email, email=email, password='x', role=role, email_verified=True)

    def api(self, user=None):
        client = APIClient()
        if user:
            client.force_authenticate(user)
        return client

    def save(self, **data):
        return self.api(self.admin).patch('/api/catalog/settings/', data, format='json')

    def refused(self, why, **data):
        response = self.save(**data)
        self.assertEqual(response.status_code, 400, data)
        self.assertIn(why, str(response.data[next(iter(data))]))

    def test_new_words_reach_the_website(self):
        faq = [{'q': ' Who  can join? ', 'a': 'Anyone.'}, {'q': '', 'a': ''}]
        self.assertEqual(self.save(home_headline='Hello\nMalaysia', home_announcement='', faq_student=faq).status_code, 200)
        data = self.api().get('/api/catalog/options/').data
        self.assertEqual((data['home_headline'], data['home_announcement']), ('Hello\nMalaysia', ''))
        self.assertEqual(data['faq_student'], [{'q': 'Who can join?', 'a': 'Anyone.'}])
        self.assertEqual(data['faq_client'], FAQ_CLIENT)
        self.assertTrue(SystemLog.objects.filter(message__contains='“Headline”: new wording').exists())

    def test_only_admins_can_change_it(self):
        response = self.api(self.person('COMPANY', 'c@x.test')).patch('/api/catalog/settings/', {'home_headline': 'Mine'}, format='json')
        self.assertEqual(response.status_code, 403)

    def test_wording_that_does_not_work_is_refused(self):
        self.refused('at most 2 lines', home_headline='a\nb\nc')
        self.refused('empty', home_headline=' ')
        self.refused('too long', home_intro='x' * 401)
        self.refused('one line', home_announcement='a\nb')
        self.refused('curly brackets', home_intro='You get {revisions}.')
        self.refused('both', faq_client=[{'q': 'Why?', 'a': ''}])
        self.refused('twice', faq_client=[{'q': 'Why?', 'a': 'x'}, {'q': 'why?', 'a': 'y'}])
        self.refused('at least one', faq_client=[])
        self.refused('list', faq_client='Why?')
        self.refused('curly brackets', faq_client=[{'q': 'Why?', 'a': '{name}'}])

    def test_the_originals_pass_their_own_checks(self):
        for key, spec in WEBSITE.items():
            self.assertEqual(site_settings.clean(key, spec['default']), spec['default'], key)

    def test_the_website_has_the_same_originals(self):
        page = Path(settings.BASE_DIR).parent / 'unipact-frontend/src/components/home/content.js'
        if not page.exists():
            self.skipTest('The website is not beside the API here.')
        text = page.read_text(encoding='utf-8').replace('\\n', '\n')
        for key, spec in WEBSITE.items():
            for words in ([spec['default']] if isinstance(spec['default'], str) else [w for item in spec['default'] for w in item.values()]):
                self.assertIn(f"'{words}'", text, key)

    # --- lists --------------------------------------------------------------

    def test_banks(self):
        self.save(banks='Maybank\nGXBank')
        self.assertEqual(self.api().get('/api/catalog/options/').data['banks'], ['Maybank', 'GXBank'])

    def test_study_years_and_weekly_hours(self):
        user = self.person('STUDENT', 's@x.test')
        StudentProfile.objects.create(user=user, full_name='Ali', university='UM', year_of_study=5, weekly_availability='16+')

        def change(**data):
            return self.api(user).patch('/api/users/me/settings/', data, format='json')
        self.assertEqual(change(year_of_study=6).status_code, 400)
        self.assertEqual(change(weekly_availability='20+').status_code, 400)
        self.save(max_study_year=6, weekly_hours='1-10\n20+')
        self.assertEqual(change(year_of_study=6, weekly_availability='20+').status_code, 200)
        # Taken off the list again: the account keeps its own, and can still save everything else
        self.save(max_study_year=4, weekly_hours='1-10')
        self.assertEqual(change(year_of_study=6, weekly_availability='20+', bio='Hi').status_code, 200)
        self.assertEqual(change(weekly_availability='16+').status_code, 400)
