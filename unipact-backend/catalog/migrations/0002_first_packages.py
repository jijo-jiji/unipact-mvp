"""UniPact's packages when this page was added: the website's monthly videos (unipact.my/sme), the event rates
from the December 2026 quotations, and the talent rate card for motion graphics, editing and design. They are
ordinary rows from here on, edited in the admin hub."""
from django.db import migrations

VIDEO = ['Videography', 'Video Editing']
MONTHLY_QUESTIONS = ['What should the videos promote?', 'Where do we film? (address)', 'Your social media accounts', 'When would you like to start?']
EVENT_QUESTIONS = ['Event date', 'Start and end time', 'Venue address', 'What kind of event is it?', 'Event tentative (paste it here, or say when you can send it)']
EVENT = {'client_needs': ['Event tentative'], 'delivery': 'Ready within 2 working days after the event ends.',
         'excluded': ['Social media management and posting', 'Paid ad campaigns'], 'questions': EVENT_QUESTIONS}
MOTION = {'client_needs': ['A complete brief', 'Your logo, images and other assets'], 'skills': ['Motion Graphics'], 'revisions': 1,
          'questions': ['What is it for?', 'What should it say or show?']}
BULK = {**MOTION, 'group': 'Monthly motion graphics', 'unit': 'MONTH',
        'excluded': ['Unused videos do not carry forward to the next month', 'Requests outside the package']}
EDIT = {'group': 'Video editing', 'skills': ['Video Editing'], 'revisions': 2, 'client_needs': ['Your footage', 'Your logo and any text to show'],
        'questions': ['What is the video for?', 'Link to your footage, if it is ready']}
DESIGN = {'group': 'Graphic design', 'skills': ['Graphic Design'], 'client_needs': ['Your logo and brand colours', 'The text to include'],
          'questions': ['What is it for?', 'What size or platform?']}
GRAPHIC = {**MOTION, 'group': 'Motion graphics'}
ADDON = {'group': 'Add-ons', 'is_addon': True}

PACKAGES = [
    {'name': 'Bronze', 'group': 'Monthly videos', 'unit': 'MONTH', 'client_price': '1000', 'skills': VIDEO, 'revisions': 2, 'questions': MONTHLY_QUESTIONS,
     'summary': 'Steady, clean short videos that keep your page active. For cafés, bakeries and retail.',
     'included': ['8 videos a month', '1 filming session', '2 videos a week', 'Script and captions', 'Clean, standard cuts with text and music',
                  'A basic posting schedule', 'Filmed on iPhone', '2 rounds of revisions per video']},
    {'name': 'Silver', 'group': 'Monthly videos', 'unit': 'MONTH', 'client_price': '1900', 'skills': VIDEO, 'questions': MONTHLY_QUESTIONS,
     'summary': 'More videos, filmed with professional gear and tested before they go out. For clinics and service businesses.',
     'included': ['12 videos a month', '2 filming sessions', '3 videos a week', 'Script and captions',
                  'Good pacing, graphics and a version for each platform', 'A/B testing with Instagram trial reels',
                  'Professional camera, microphone and lighting']},
    {'name': 'Gold', 'group': 'Monthly videos', 'unit': 'MONTH', 'client_price': '2500', 'skills': [*VIDEO, 'Motion Graphics'], 'questions': MONTHLY_QUESTIONS,
     'summary': 'Heavy editing across multiple kinds of content, with storytelling scripts. For Shopee and TikTok Shop sellers.',
     'included': ['16 videos a month', '2 filming sessions', '4 videos a week', 'Detailed storytelling scripts and captions',
                  'Premium production and graphics', 'Advanced editing: captions, motion graphics, B-roll and sound design',
                  'A/B testing with Instagram trial reels', 'Professional camera, microphone and lighting']},

    {'name': 'Photoshoot', 'group': 'Events', 'unit': 'HOUR', 'client_price': '65', 'skills': ['Photography'], **EVENT,
     'summary': 'A photographer at your birthday, wedding, dinner or company event.',
     'included': ['On-site high-quality photoshoot throughout the event, including attendees and speakers', 'Professional cameras']},
    {'name': 'Videoshoot', 'group': 'Events', 'unit': 'HOUR', 'client_price': '80', 'skills': ['Videography'], **EVENT,
     'summary': 'Filming on the day. Add an edit from “Video editing” to get a finished video.',
     'included': ['On-site videoshoot with clean audio and stable footage of the main highlights, interviews and crowd reactions',
                  'Professional cameras and audio setups']},

    {'name': 'Motion graphics Starter', 'talent_rate': '700', **BULK,
     'included': ['4 motion graphics a month', '10–15 seconds each', 'Basic typography animation', 'Simple transitions and effects', 'Basic sound effects', '1 revision per video']},
    {'name': 'Motion graphics Business', 'talent_rate': '1300', **BULK,
     'included': ['8 motion graphics a month', '10–15 seconds each', 'Custom typography animation', 'Animated visual elements',
                  'Transitions and sound effects', 'Priority scheduling', '1 revision per video']},
    {'name': 'Motion graphics Corporate', 'talent_rate': '1900', **BULK,
     'included': ['12 motion graphics a month', '10–15 seconds each', 'Custom typography animation', 'Basic sound design', 'Transitions and sound effects',
                  'Priority scheduling', 'Consistent monthly visual style', '1 revision per video']},

    {'name': 'Short video edit: Basic', 'talent_rate': '60', 'talent_rate_max': '70', **EDIT,
     'included': ['1–2 minutes', 'Light sound effects', 'Static captions', 'Background music', 'Basic transitions']},
    {'name': 'Short video edit: Standard', 'talent_rate': '80', 'talent_rate_max': '90', **EDIT,
     'included': ['1–2 minutes', 'Professional cuts', 'Static captions', 'Background music', 'Advanced sound effects', 'Advanced transitions', 'Colour correction']},
    {'name': 'Short video edit: Premium', 'talent_rate': '120', 'talent_rate_max': '130', **EDIT,
     'included': ['1–2 minutes', 'Professional cuts', 'Motion graphics', 'Animated captions', 'Background music', 'Advanced sound effects',
                  'Advanced transitions', 'Colour correction']},
    {'name': 'Long video edit', 'talent_rate': '300', 'summary': 'The price is a starting point; long videos are quoted from the footage.', **EDIT,
     'included': ['Under 20 minutes', 'Professional cuts', 'Background music', 'Basic sound effects', 'Basic transitions', 'Colour correction']},

    {'name': 'Logo animation', 'talent_rate': '100', 'talent_rate_max': '150', **GRAPHIC,
     'included': ['Animated logo reveal', 'Basic transitions and effects', '5–10 seconds', 'MP4 delivery', '1 revision']},
    {'name': 'Motion poster', 'talent_rate': '150', 'talent_rate_max': '250', **GRAPHIC,
     'included': ['Animation of a static poster or design', 'Text and image movement', 'Basic effects and transitions', '5–15 seconds', 'MP4 delivery', '1 revision']},
    {'name': 'Motion backdrop', 'talent_rate': '150', 'talent_rate_max': '300', **GRAPHIC,
     'included': ['Custom animated visuals', 'Animated typography and elements', 'Transitions and effects', 'Basic sound effects', '10–15 seconds', 'MP4 delivery', '1 revision']},
    {'name': 'Motion graphic', 'talent_rate': '200', 'talent_rate_max': '500', **GRAPHIC,
     'included': ['Custom animated visuals', 'Animated typography and elements', 'Transitions and effects', 'Basic sound effects', '10–40 seconds', 'MP4 delivery', '1 revision']},

    {'name': 'Social media post', 'talent_rate': '60', **DESIGN},
    {'name': 'Poster or infographic', 'talent_rate': '80', **DESIGN},
    {'name': 'Banner', 'talent_rate': '80', **DESIGN},
    {'name': 'Logo or emblem', 'talent_rate': '100', **DESIGN},

    {'name': 'Extra revision', 'talent_rate': '20', 'talent_rate_max': '50', **ADDON},
    {'name': 'Additional format', 'talent_rate': '20', 'talent_rate_max': '50', 'summary': 'The same work in another size or format.', **ADDON},
    {'name': 'Rush delivery', 'unit': 'PERCENT', 'talent_rate': '20', 'talent_rate_max': '40', **ADDON},
    {'name': 'Editable files', 'unit': 'PERCENT', 'talent_rate': '30', 'talent_rate_max': '50', 'summary': 'The project files, not only the finished work.', **ADDON},
]


def add(apps, schema_editor):
    Package = apps.get_model('catalog', 'Package')
    if Package.objects.exists():
        return
    for place, package in enumerate(PACKAGES, start=1):
        fields = {k: '\n'.join(v) if isinstance(v, list) and k != 'skills' else v for k, v in package.items()}
        Package.objects.create(category='DIGITAL_MARKETING', sort_order=place * 10, **fields)


class Migration(migrations.Migration):
    dependencies = [('catalog', '0001_initial')]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
