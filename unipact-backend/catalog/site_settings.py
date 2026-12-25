"""What admins may change from the hub without a developer. Each setting has a default here; a row in
SiteSetting exists only once someone has changed it.

To add one: add an entry to SETTINGS (the admin page builds its form from this list) and read it with get().
Secrets, keys and anything a wrong value could lock people out with stay in the server's environment.
"""
from decimal import Decimal, InvalidOperation

from rest_framework.exceptions import ValidationError

UNIVERSITIES = [
    'Universiti Malaya (UM)', 'Universiti Sains Malaysia (USM)', 'Universiti Kebangsaan Malaysia (UKM)',
    'Universiti Putra Malaysia (UPM)', 'Universiti Teknologi Malaysia (UTM)', "Taylor's University", 'Sunway University',
    'Monash University Malaysia', 'Asia Pacific University (APU)', 'Multimedia University (MMU)',
    'Universiti Teknologi MARA (UiTM)', 'Universiti Kuala Lumpur (UniKL)', 'UCSI University', 'Other Institution',
]

# type: percent, whole (number) or list (one per line). `public` ones are sent to the sign-up and project forms.
SETTINGS = {
    'markup_percent': {
        'group': 'Pricing', 'label': 'UniPact’s percentage on top of the talent rate', 'type': 'percent', 'default': '40',
        'min': 0, 'max': 500,
        'hint': 'Talent rate RM100 at 40% means the client pays RM140. A change applies to new quotations and new projects only. '
                'Packages with a fixed client price (such as Bronze) keep that price, so there the talent’s pay changes instead unless it is filled in too.',
    },
    'quotation_valid_days': {
        'group': 'Quotations', 'label': 'How many days a quotation is valid', 'type': 'whole', 'default': 30, 'min': 1, 'max': 365,
        'hint': 'Filled in on each new quotation. You can still change the date on any one of them.',
    },
    'quotation_excluded': {
        'group': 'Quotations', 'label': 'Usual “Not included” lines', 'type': 'list',
        'default': ['Social media management and posting', 'Paid ad campaigns'], 'optional': True,
        'hint': 'Filled in on a new quotation when the package doesn’t say what is not included.',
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
}


def stored():
    from .models import SiteSetting
    return dict(SiteSetting.objects.filter(key__in=SETTINGS).values_list('key', 'value'))


def get(key):
    from .models import SiteSetting
    row = SiteSetting.objects.filter(key=key).first()
    return row.value if row else SETTINGS[key]['default']


def markup_percent():
    return Decimal(str(get('markup_percent')))


def clean(key, value):
    spec = SETTINGS[key]

    def fail(message):
        raise ValidationError({key: [message]})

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
