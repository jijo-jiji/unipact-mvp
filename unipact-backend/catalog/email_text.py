"""The wording of the everyday emails, which admins can change under Emails. notifications.py adds the big title,
the table of details and the button to each, so the facts are always there whatever the text says.

Left out on purpose: password, bank account and confirm-your-email messages (their wording protects people), and
those that state the review and payment days, which are in the signed agreements."""
import re

EMAILS = {
    'reminder_payout_days': {
        'group': 'Reminder times', 'label': 'Remind admins before a payout is due', 'type': 'whole', 'unit': 'working days before',
        'default': 2, 'min': 1, 'max': 6,
        'hint': 'Admins get one email about each unpaid payout. It is sent when someone opens a project or payout page that day, not at a fixed hour. '
                'The date the talent must be paid by does not change.',
    },
    'reminder_chat_minutes': {
        'group': 'Reminder times', 'label': 'Time between emails about new messages', 'type': 'whole', 'unit': 'minutes',
        'django': 'PROJECT_MESSAGE_EMAIL_INTERVAL_MINUTES', 'min': 15, 'max': 1440,
        'hint': 'If a project’s conversation is busy, each person gets at most one email in this time. 60 is one hour, 1440 is one day.',
    },
}


def _email(name, group, message, subject=None, words=()):
    """`words` are what the email can fill in: {project}, {client} and so on."""
    shared = {'group': group, 'area': 'emails', 'tokens': words}
    if subject:
        EMAILS[f'email_{name}_subject'] = {**shared, 'label': 'Subject', 'type': 'text', 'max_length': 120, 'default': subject}
    fills = f"Filled in for you: {', '.join('{%s}' % w for w in words)}. " if words else ''
    EMAILS[f'email_{name}'] = {
        **shared, 'label': 'Message', 'type': 'lines', 'max_length': 1000, 'default': message,
        'hint': f'{fills}Each new line is its own paragraph.',
    }


_email('welcome_client', 'Welcome to a new client',
       'Posting a project is free, and a UniPact admin will propose a team of verified university students '
       'for you to confirm. Our team is also reviewing your company details.')
_email('welcome_student', 'Welcome to new talent',
       "A UniPact admin will verify your student status shortly. Once you're verified you become eligible "
       'to be matched to paid client projects. Keeping your skills and bio up to date helps us match you well.')
_email('invite_client', 'Invitation to a client whose account you made',
       'Post projects for free, and UniPact proposes a team of verified university students for each one. '
       'Your payment is held in escrow and released only as you approve the work.')
_email('invite_student', 'Invitation to talent whose account you made',
       'UniPact matches verified university students to paid client projects in their field. You see each '
       "offer's brief and pay before you accept it.")
_email('verified', 'Account verified',
       'Good news, {name}: your UniPact account has been verified.\nYou now have full access to the marketplace.',
       'Your account is verified', ('name',))
_email('not_verified', 'Account not verified',
       "Hi {name}, we weren't able to verify your account with the details provided.\n"
       "You can upload a clearer document from My account and we'll review it again.",
       "We couldn't verify your account", ('name',))
_email('offer', 'Project offer to talent',
       'A UniPact admin picked you for a client project. Review the brief and accept or decline it from your dashboard.\n'
       'The client is only asked to confirm once the team has accepted.',
       'Project offer: "{project}"', ('project', 'client'))
_email('offer_withdrawn', 'Project offer withdrawn',
       'The UniPact team changed the student team for "{project}", so this offer is no longer open for you.\n'
       "Nothing is needed from you. We'll be in touch when another project fits your skills.",
       'Update on "{project}"', ('project',))
_email('quotation', 'Quotation to a client',
       'Thanks for meeting us about "{project}". Here is our quotation.\n'
       'Accept it on your project page; you can add your purchase order (PO) number there. Once it is accepted, we pick your student team.',
       'Quotation {number} for "{project}"', ('project', 'client', 'number'))
_email('team_ready', 'Team ready for a client to confirm',
       'A UniPact admin picked verified students for your project and they have accepted. '
       'Review their profiles and confirm the match to start the project.',
       'Your team for "{project}" is ready', ('project', 'client'))
_email('invoice', 'Invoice to a client',
       'Thanks for confirming your student team for "{project}". Here is the invoice for the project fee; the PDF is attached for your records.\n'
       'Pay by bank transfer to the account below and quote the invoice number as your reference. '
       "Your project starts as soon as we record the payment, and we'll email you a receipt.",
       'Invoice {number} for "{project}"', ('project', 'client', 'number'))
_email('started', 'Project started, to talent',
       "{client} confirmed the match. You can now see the client's files, invite teammates and submit your work from your workspace.",
       '"{project}" has started', ('project', 'client'))
_email('work_submitted', 'New work for a client to review',
       '{student} submitted work on your project.', 'New work submitted for "{project}"', ('project', 'client', 'student'))
_email('completed', 'Project completed, to talent',
       '{client} approved the work and closed the project. Well done!\n'
       "The project now appears on your public portfolio. Next, add your part to your Verified Impact Ledger on the project's page.",
       '"{project}" is complete', ('project', 'client'))
_email('payout', 'Payout sent to talent',
       'Hi {name}, your project payout of {amount} has been disbursed via Malaysian bank transfer.',
       'Payout disbursed: {amount}', ('name', 'project', 'amount'))

for _spec in EMAILS.values():
    _spec['area'] = 'emails'


def fill(text, words):
    # In one pass, so a project called "{client}" stays as it is
    return re.sub(r'\{(\w+)\}', lambda m: str(words.get(m[1], '')), text)


def message(name, /, **words):
    """The paragraphs of an email as admins last saved them."""
    from . import site_settings
    return [fill(line, words) for line in site_settings.get(f'email_{name}').splitlines()]


def subject(name, /, **words):
    from . import site_settings
    return fill(site_settings.get(f'email_{name}_subject'), words)
