"""What admins may change from the hub without a developer. Each setting has a default here; a row in
SiteSetting exists only once someone has changed it.

To add one: add an entry to SETTINGS (the admin page builds its form from this list) and read it with get().
Secrets, keys and anything a wrong value could lock people out with stay in the server's environment.
"""
import re
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from rest_framework.exceptions import ValidationError

from .email_text import EMAILS
from .website_text import WEBSITE

UNIVERSITIES = [
    'Universiti Malaya (UM)', 'Universiti Sains Malaysia (USM)', 'Universiti Kebangsaan Malaysia (UKM)',
    'Universiti Putra Malaysia (UPM)', 'Universiti Teknologi Malaysia (UTM)', "Taylor's University", 'Sunway University',
    'Monash University Malaysia', 'Asia Pacific University (APU)', 'Multimedia University (MMU)',
    'Universiti Teknologi MARA (UiTM)', 'Universiti Kuala Lumpur (UniKL)', 'UCSI University', 'Other Institution',
]

QUOTATION_TERMS = [
    'This quotation is valid until the date above. Prices are in Malaysian Ringgit (RM).',
    'Work on each milestone starts once its payment is received (FPX, DuitNow QR, card or bank transfer).',
    'Each deliverable includes {revisions} of minor revisions unless stated otherwise above. Changes in scope are quoted separately through a Change Request.',
    'The client accepts or requests a revision within 5 working days of delivery; no reply in that time counts as acceptance.',
    'Rights in the deliverables pass to the client once each milestone is paid in full. Software includes 30 days of free bug '
    'fixes after acceptance.',
    'This quotation is governed by the UniPact Client Service Agreement.',
]

MILESTONES_HINT = 'Filled in when you write a quotation paid by milestone, and you can still change them there. Write each one like “Design: 40%”.'

# `django` names the server setting that is the default. type: percent, whole (number), text, lines (a text box),
# email, phone, account (bank account number), list (one per line), milestones (a list of
# "Title: 40%") or faq (a list of {q, a}). `area` names the admin page that shows it, when it isn't Company settings. `public` ones are sent to the sign-up and project forms.
SETTINGS = {
    'markup_percent': {
        'group': 'Pricing', 'label': 'UniPact’s percentage on top of the talent rate', 'type': 'percent', 'default': '40',
        'min': 0, 'max': 500,
        'hint': 'Talent rate RM100 at 40% means the client pays RM140. A change applies to new quotations and new projects only. '
                'Packages with a fixed client price (such as Bronze) keep that price, so there the talent’s pay changes instead unless it is filled in too.',
    },
    'company_address': {
        'group': 'Company details', 'label': 'Address', 'type': 'lines', 'django': 'INVOICE_ISSUER_ADDRESS',
        'hint': 'Printed on new documents. The signed agreements and the Terms page have their own wording and do not change.',
    },
    'contact_email': {
        'group': 'Company details', 'label': 'Email', 'type': 'email', 'django': 'UNIPACT_CONTACT_EMAIL',
        'hint': 'Printed at the top of new documents.',
    },
    'contact_phone': {
        'group': 'Company details', 'label': 'Phone', 'type': 'phone', 'django': 'UNIPACT_CONTACT_PHONE', 'optional': True,
        'hint': 'Printed at the top of new documents. Leave it empty to print none.',
    },
    'bank_name': {'group': 'Bank account', 'label': 'Bank', 'type': 'text', 'django': 'UNIPACT_BANK_NAME', 'bank': True},
    'bank_account_name': {'group': 'Bank account', 'label': 'Account name', 'type': 'text', 'django': 'UNIPACT_BANK_ACCOUNT_NAME', 'bank': True},
    'bank_account_number': {
        'group': 'Bank account', 'label': 'Account number', 'type': 'account', 'django': 'UNIPACT_BANK_ACCOUNT_NUMBER', 'bank': True,
        'hint': 'Clients pay into this account. Invoices already sent keep the account they were sent with.',
    },
    'quotation_valid_days': {
        'group': 'Quotations and invoices', 'label': 'How many days a quotation is valid', 'type': 'whole', 'default': 30, 'min': 1, 'max': 365,
        'hint': 'Filled in on each new quotation. You can still change the date on any one of them.',
    },
    'quotation_excluded': {
        'group': 'Quotations and invoices', 'label': 'Usual “Not included” lines', 'type': 'list',
        'default': ['Social media management and posting', 'Paid ad campaigns'], 'optional': True,
        'hint': 'Filled in on a new quotation when the package doesn’t say what is not included.',
    },
    'quotation_terms': {
        'group': 'Quotations and invoices', 'label': 'Quotation terms', 'type': 'list', 'max_length': 400, 'default': QUOTATION_TERMS,
        'hint': 'Printed on quotations sent from now on. {revisions} becomes the number set under Project rules, such as “2 rounds”. The 5 working '
                'days are also in the Client Service Agreement, so change them only together with your lawyer.',
    },
    'invoice_due_days': {
        'group': 'Quotations and invoices', 'label': 'How many days a client has to pay an invoice', 'type': 'whole',
        'django': 'INVOICE_DUE_DAYS', 'min': 0, 'max': 90, 'hint': 'Applies to new invoices. 0 means payable straight away.',
    },
    'free_revisions': {
        'group': 'Project rules', 'label': 'Free rounds of revisions', 'type': 'whole', 'unit': 'rounds', 'public': True,
        'default': 2, 'min': 2, 'max': 10,
        'hint': 'For quotations sent and milestone plans made from now on. A package with its own number keeps it. Your client agreement '
                'promises 2, so it can’t be lower. The talent agreement asks for up to 2, so check with your lawyer before raising it.',
    },
    'chat_days': {
        'group': 'Project rules', 'label': 'How long a project’s chat stays open after it is completed', 'type': 'whole', 'unit': 'days',
        'public': True, 'django': 'PROJECT_CHAT_DAYS_AFTER_COMPLETION', 'min': 1, 'max': 365,
        'hint': 'Changes every project straight away, also completed ones. After this the chat can still be read, but not written in.',
    },
    'min_budget': {
        'group': 'Project rules', 'label': 'Smallest budget for a custom project', 'type': 'whole', 'unit': 'RM', 'public': True,
        'default': 100, 'min': 1, 'max': 100000,
        'hint': 'For clients who choose “Something else”. Packages, volunteer projects and projects an admin posts have no minimum.',
    },
    'milestones_marketing': {
        'group': 'Project rules', 'label': 'Usual milestones, digital marketing', 'type': 'milestones',
        'default': ['First draft: 40%', 'Final delivery: 60%'], 'hint': MILESTONES_HINT,
    },
    'milestones_software': {
        'group': 'Project rules', 'label': 'Usual milestones, software', 'type': 'milestones',
        'default': ['Design: 40%', 'Build and launch: 60%'], 'hint': MILESTONES_HINT,
    },
    'skills': {
        'group': 'Lists', 'label': 'Talent skills', 'type': 'list', 'public': True,
        'default': ['Photography', 'Videography', 'Video Editing', 'Motion Graphics', 'Graphic Design', 'Content Creation',
                    'Copywriting', 'Social Media Management', 'React', 'Django', 'Python', 'Node.js', 'Flutter', 'PHP', 'UI/UX', 'Figma'],
        'hint': 'Suggested when someone types skills. Use the same words on packages, so matching finds the right talent.',
    },
    'platforms': {
        'group': 'Lists', 'label': 'Social media platforms', 'type': 'list', 'public': True,
        'default': ['TikTok', 'Instagram Reels', 'YouTube Shorts', 'LinkedIn', 'Xiaohongshu'],
        'hint': 'Choices on the digital marketing project form.',
    },
    'software_types': {
        'group': 'Lists', 'label': 'Software project types', 'type': 'list', 'public': True, 'max_length': 50,
        'default': ['Landing Page / Website', 'ERP', 'HRMS', 'CRM', 'Other Automation Tool'],
        'hint': 'Choices on the software project form.',
    },
    'universities': {
        'group': 'Lists', 'label': 'Universities', 'type': 'list', 'public': True, 'default': UNIVERSITIES,
        'hint': 'Choices when students and clubs sign up. Accounts that already exist keep the name they have.',
    },
    'banks': {
        'group': 'Lists', 'label': 'Banks', 'type': 'list', 'public': True,
        'default': ['Maybank (Malayan Banking Berhad)', 'CIMB Bank', 'Public Bank', 'RHB Bank',
                    'Hong Leong Bank', 'AmBank', 'Bank Islam Malaysia', 'Alliance Bank',
                    'Affin Bank', 'Bank Muamalat', 'Standard Chartered Bank', 'HSBC Bank Malaysia',
                    'OCBC Bank Malaysia', 'UOB Malaysia (United Overseas Bank)', 'Other Bank'],
        'hint': 'Suggested when talent fill in where to be paid. They can still type another bank.',
    },
    'weekly_hours': {
        'group': 'Lists', 'label': 'Hours a week talent can choose', 'type': 'list', 'public': True, 'max_length': 10,
        'default': ['1-5', '6-10', '11-15', '16+'],
        'hint': 'Only the numbers, such as “6-10”: the form adds “hours a week”. Talent who chose one you remove keep it.',
    },
    'max_study_year': {
        'group': 'Lists', 'label': 'Highest year of study', 'type': 'whole', 'unit': 'years', 'public': True, 'default': 5, 'min': 3, 'max': 8,
        'hint': 'The sign-up form offers Year 1 up to this. Raise it to 6 if you accept, for example, medical students.',
    },
    **WEBSITE,
    **EMAILS,
}


TOKENS = ('{rounds}', '{Rounds}', '{chat}')


def stored():
    from .models import SiteSetting
    return dict(SiteSetting.objects.filter(key__in=SETTINGS).values_list('key', 'value'))


def default(key):
    spec = SETTINGS[key]
    value = getattr(settings, spec['django']) if 'django' in spec else spec['default']
    return value or settings.SUPPORT_EMAIL if key == 'contact_email' else value


def get(key):
    from .models import SiteSetting
    row = SiteSetting.objects.filter(key=key).first()
    return row.value if row else default(key)


def markup_percent():
    return Decimal(str(get('markup_percent')))


def clean_milestones(value, fail):
    lines = [' '.join(str(line).split()) for line in (value.splitlines() if isinstance(value, str) else value if isinstance(value, list) else [])]
    cleaned, total = [], Decimal('0')
    for line in filter(None, lines):
        match = re.fullmatch(r'(.*?\S)\s*[:\-–]?\s+(\d{1,3}(?:\.\d{1,2})?)\s*%?', line)
        if not match or not Decimal(match[2]):
            fail(f'Write “{line[:40]}” with its share, like “Design: 40%”.')
        title, share = match[1].rstrip(' :-–'), Decimal(match[2])
        if not title or len(title) > 200:
            fail('Every milestone needs a short name.')
        cleaned.append(f"{title}: {share.normalize():f}%")
        total += share
    if len(cleaned) < 2:
        fail('Write at least two milestones, one per line.')
    if total != 100:
        fail(f'These add up to {total.normalize():f}%. They must add up to 100%.')
    return cleaned


def check_tokens(text, fail, tokens=TOKENS):
    for token in tokens:
        text = text.replace(token, '')
    if '{' in text or '}' in text:
        named = ' and '.join(token for token in tokens if token != '{Rounds}')
        fail(f'Only {named} can be written in curly brackets.' if named else 'Take out the curly brackets { }.')


def clean_faq(value, fail):
    if not isinstance(value, list):
        fail('Send a list of questions and answers.')
    cleaned = []
    for item in value:
        question, answer = (' '.join(str((item if isinstance(item, dict) else {}).get(part) or '').split()) for part in ('q', 'a'))
        if not question and not answer:
            continue
        if not question or not answer:
            fail(f'“{(question or answer)[:40]}” needs both a question and an answer.')
        if len(question) > 150 or len(answer) > 800:
            fail(f'“{question[:40]}” is too long. Use at most 150 letters for a question and 800 for an answer.')
        if question.lower() in {done['q'].lower() for done in cleaned}:
            fail(f'“{question[:40]}” is there twice.')
        check_tokens(question + answer, fail)
        cleaned.append({'q': question, 'a': answer})
    if not cleaned:
        fail('Keep at least one question.')
    if len(cleaned) > 20:
        fail('Use at most 20 questions.')
    return cleaned


def clean(key, value):
    spec = SETTINGS[key]

    def fail(message):
        raise ValidationError({key: [message]})

    if spec['type'] == 'faq':
        return clean_faq(value, fail)
    if spec['type'] == 'milestones':
        return clean_milestones(value, fail)
    if spec['type'] == 'list':
        if isinstance(value, str):
            value = value.splitlines()
        if not isinstance(value, list):
            fail('Write one per line.')
        lines, seen = [], set()
        for line in (' '.join(str(v).split()) for v in value):
            if line and line.lower() not in seen:
                if len(line) > spec.get('max_length', 200):
                    fail(f'“{line[:40]}…” is too long. Use at most {spec.get("max_length", 200)} letters.')
                seen.add(line.lower())
                lines.append(line)
        if not lines and not spec.get('optional'):
            fail('Keep at least one.')
        if len(lines) > 300:
            fail('That is more than 300 lines.')
        return lines
    if spec['type'] in ('text', 'lines', 'email', 'phone', 'account'):
        if not isinstance(value, str):
            fail('Write some text.')
        text = '\n'.join(line for line in (' '.join(raw.split()) for raw in value.splitlines()) if line)
        if not text:
            return '' if spec.get('optional') else fail('This can’t be empty.')
        if len(text) > spec.get('max_length', 255):
            fail(f"This is too long. Use at most {spec.get('max_length', 255)} letters.")
        if '\n' in text and spec['type'] != 'lines':
            fail('Write this on one line.')
        if text.count('\n') >= spec.get('max_lines', 100):
            fail(f"Use at most {spec['max_lines']} lines.")
        if spec.get('area') == 'website':
            check_tokens(text, fail)
        if 'tokens' in spec:
            check_tokens(text, fail, ['{%s}' % word for word in spec['tokens']])
        if spec['type'] == 'email':
            try:
                validate_email(text)
            except DjangoValidationError:
                fail('Enter a full email address.')
        if spec['type'] == 'phone' and not (set(text) <= set('+0123456789 -()') and 8 <= sum(c.isdigit() for c in text) <= 15):
            fail('Enter a phone number, e.g. +60 12-345 6789.')
        if spec['type'] == 'account':
            text = text.replace(' ', '').replace('-', '')
            if not (text.isascii() and text.isdigit() and 6 <= len(text) <= 20):
                fail('Enter the account number, digits only.')
        return text
    try:
        number = Decimal(str(value).strip())
    except InvalidOperation:
        fail('Enter a number.')
    step = Decimal('1') if spec['type'] == 'whole' else Decimal('0.01')
    if not number.is_finite() or not spec['min'] <= number <= spec['max']:
        fail(f"Enter a number from {spec['min']} to {spec['max']}.")
    if number != number.quantize(step):
        fail('Enter a whole number.' if spec['type'] == 'whole' else 'Use at most 2 decimal places.')
    return int(number) if spec['type'] == 'whole' else format(number.normalize(), 'f')
