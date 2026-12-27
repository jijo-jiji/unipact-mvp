"""The website's own wording, which admins can change under Website text. The website keeps a copy of these
originals (components/home/content.js) to show while they load; catalog/test_website_text.py checks they match."""

FAQ_CLIENT = [
    {'q': 'How long until I have a team?',
     'a': 'A UniPact admin proposes students within 48 hours of your brief going up. Each of them accepts the offer first, then you review the team and confirm it.'},
    {'q': 'What does it cost?',
     'a': 'Posting is free. Choose a package with a set price, or tell us your budget and we’ll send you a quotation. It is one clear price, with UniPact’s service included. You pay when you confirm your team, and UniPact holds it in escrow until you approve each milestone.'},
    {'q': 'What if I’m not happy with a milestone?',
     'a': 'Ask for changes: every milestone includes {rounds} of revisions. You have 5 working days to review each submission, after which it counts as approved. If a milestone still misses the brief after revisions, its payment is refunded.'},
    {'q': 'Can I message the students directly?',
     'a': 'Yes. Each project has one conversation shared by you, your team and UniPact. It opens when work starts and stays open for {chat} after the project is completed. Changes to scope, price or payment go through UniPact.'},
    {'q': 'Who owns the finished work?',
     'a': 'You do. All rights to a milestone’s work pass to you once it is paid, as set out in the Client Service Agreement.'},
    {'q': 'Can I post more than one project?',
     'a': 'Yes. Posting is free, and each project gets its own team, page, payments and conversation.'},
]

FAQ_STUDENT = [
    {'q': 'Who can join?',
     'a': 'Students at Malaysian universities, in software development, digital marketing or both. A UniPact admin checks your student status before you can be matched to a project.'},
    {'q': 'Does it cost anything to join?',
     'a': 'No. A student account is free, nothing is taken out of the pay you are shown, and you see it before you accept.'},
    {'q': 'How do I get projects?',
     'a': 'There is no bidding. UniPact admins match students to client projects by skills and track record. The offer appears on your workspace with the brief and the pay.'},
    {'q': 'What if an offer doesn’t suit me?',
     'a': 'Decline it from your workspace, and tell UniPact why if you like. Every offer shows the brief, the pay and the deadline before you decide.'},
    {'q': 'When and how am I paid?',
     'a': 'By bank transfer, within 7 working days of the client approving each milestone. Add your bank details in My account so payouts are not held up.'},
    {'q': 'Can I work with my friends?',
     'a': 'Yes. Once you are on a project you can invite other students to join it, each with a role and an agreed share of the payout.'},
]

_PROMISES = ('Times such as “48 hours” or “5 working days” are promises. The review and payment days are also in your signed agreements, '
             'so change those only together with your lawyer.')
_FAQ_HINT = ('{rounds} and {chat} are filled in from Project rules, such as “two rounds” and “30 days”. ' + _PROMISES)

WEBSITE = {
    'home_announcement': {
        'group': 'Top of the home page', 'label': 'News line at the very top', 'type': 'text', 'max_length': 140, 'optional': True,
        'default': 'New: every project now has its own conversation with your team.',
        'hint': 'Start with one word and a colon to make it bold, like “New: …”. Leave it empty to show no line. '
                'The “See how it works” link shows only with the original line.',
    },
    'home_headline': {
        'group': 'Top of the home page', 'label': 'Headline', 'type': 'lines', 'max_length': 80, 'max_lines': 2,
        'default': 'Your brief, matched.\nYour work, delivered.', 'hint': 'One or two short lines.',
    },
    'home_intro': {
        'group': 'Top of the home page', 'label': 'Text under the headline', 'type': 'lines', 'max_length': 400,
        'default': 'Post a software or marketing project, get a team of verified university students within 48 hours, and follow every '
                   'milestone in one place. Your fee waits in escrow until you approve the work.',
        'hint': 'Two or three sentences. ' + _PROMISES,
    },
    'home_payments': {
        'group': 'Further down the home page', 'label': 'Text about price and payment', 'type': 'lines', 'max_length': 300,
        'default': 'One clear price, agreed before work starts. Posting is free, and UniPact’s service is included.',
        'hint': 'Shown under “Money waits until the work is approved”.',
    },
    'home_closing_client': {
        'group': 'Further down the home page', 'label': 'Invitation to clients', 'type': 'lines', 'max_length': 300,
        'default': 'Post it for free. A verified student team is proposed within 48 hours, and you pay only as you approve the work.',
        'hint': 'Shown at the bottom, under “Have a project in mind?”.',
    },
    'home_closing_student': {
        'group': 'Further down the home page', 'label': 'Invitation to students', 'type': 'lines', 'max_length': 300,
        'default': 'Join for free, get matched to paid client projects in your field, and build a verified portfolio as you go.',
        'hint': 'Shown at the bottom, under “Are you a university student?”.',
    },
    'faq_client': {'group': 'Common questions from clients', 'label': 'Questions and answers', 'type': 'faq', 'default': FAQ_CLIENT, 'hint': _FAQ_HINT},
    'faq_student': {'group': 'Common questions from students', 'label': 'Questions and answers', 'type': 'faq', 'default': FAQ_STUDENT, 'hint': _FAQ_HINT},
}
for _spec in WEBSITE.values():
    _spec.update(area='website', public=True)
