"""Activity proposals: MIIT's SAF 2026 approval chain, approval numbers, check-in codes and the SAF form PDF.

The chain follows the signature boxes on "Template Proposal SAF 2026" (docs/club-system/PLAN.md §3.4):

    Acknowledged by     SRC Exco for the club's sector          (if the campus uses the SRC steps)
    Supported by        the club advisor
    Reviewed by         the section executive (SD or CL)
    SRC endorsement     SRC President                           (SRC steps on, and the activity has a budget)
    Verified by         the Head of Section
    Recommendation      Head of Management & Finance            (Finance step on, and the activity has a budget)
    Deputy Dean         approves, or recommends when the budget is above the Dean threshold (RM 5,000)
    Dean                approves                                (budget above the threshold only)
"""
import secrets
from decimal import Decimal

from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from campaigns.workdays import MALAYSIA

from .models import ActivityPolicy, CampusClub, OrgUnit
from .models import CampusRole as R

SECTOR_DIGIT = {OrgUnit.Sector.SD: '1', OrgUnit.Sector.CL: '2'}
SRC_PORTFOLIO = {OrgUnit.Sector.SD: 'Academic & Spiritual', OrgUnit.Sector.CL: 'Sports, Recreational & Cultural'}


def has_budget(activity):
    return activity.total_budget > 0 or activity.total_funding > 0


def needs_dean(activity, policy=None):
    policy = policy or ActivityPolicy.for_campus(activity.club.campus)
    return activity.total_budget > policy.dean_threshold


def chain_for(activity):
    """The signature steps this activity needs, in order."""
    club = activity.club
    section, campus = club.parent, club.campus
    office = section.parent if section.parent and section.parent.kind == OrgUnit.Kind.OFFICE else campus
    policy = ActivityPolicy.for_campus(campus)
    budget = has_budget(activity)
    dean = needs_dean(activity, policy)
    portfolio = SRC_PORTFOLIO.get(club.sector)

    steps = []
    if policy.src_steps:
        steps.append({'label': f'Acknowledged by the SRC Exco{f" ({portfolio})" if portfolio else ""}',
                      'roles': [R.SRC_EXCO], 'scope': campus})
    steps.append({'label': 'Supported by the club advisor', 'roles': [R.ADVISOR, R.CO_ADVISOR], 'scope': club})
    steps.append({'label': 'Reviewed by the section executive', 'roles': [R.SECTION_EXECUTIVE], 'scope': section})
    if policy.src_steps and budget:
        steps.append({'label': 'Budget endorsed by the SRC President', 'roles': [R.SRC_PRESIDENT], 'scope': campus})
    steps.append({'label': 'Verified by the Head of Section', 'roles': [R.HEAD_OF_SECTION], 'scope': section})
    if policy.finance_step and budget:
        steps.append({'label': 'Recommended by the Head of Management & Finance', 'roles': [R.HEAD_FINANCE],
                      'scope': campus})
    if dean:
        steps.append({'label': 'Recommended by the Deputy Dean', 'roles': [R.DEPUTY_DEAN], 'scope': office})
        steps.append({'label': 'Approved by the Dean / Head of Campus', 'roles': [R.DEAN], 'scope': campus})
    else:
        steps.append({'label': 'Approved by the Deputy Dean', 'roles': [R.DEPUTY_DEAN], 'scope': office})
    return steps


@transaction.atomic
def club_number(club):
    """The club's two-digit number within its sector at its campus, given on its first approved activity."""
    info = CampusClub.objects.select_for_update().get_or_create(unit=club)[0]
    if info.number:
        return info.number
    siblings = CampusClub.objects.filter(unit__sector=club.sector, unit__parent__parent=club.parent.parent)
    info.number = (siblings.aggregate(top=Max('number'))['top'] or 0) + 1
    info.save(update_fields=['number'])
    return info.number


def issue_approval_number(activity):
    """[1 = SD / 2 = CL][club no.][activity no. this year][year], e.g. 1020525, as on MIIT's ethics declaration."""
    year = timezone.localtime(timezone=MALAYSIA, value=activity.starts_at).year
    yy = f'{year % 100:02d}'
    prefix = f'{SECTOR_DIGIT.get(activity.club.sector, "9")}{club_number(activity.club):02d}'
    taken = activity.__class__.objects.filter(club=activity.club, approval_number__startswith=prefix,
                                              approval_number__endswith=yy).exclude(pk=activity.pk).count()
    activity.approval_number = f'{prefix}{taken + 1:02d}{yy}'
    return activity.approval_number


def new_checkin_code():
    return secrets.token_urlsafe(9)


def money(value):
    return f'RM {Decimal(value or 0):,.2f}'


def render_saf_pdf(activity):
    """The filled proposal paper in MIIT's SAF 2026 layout, with the online sign-off in the signature boxes."""
    from .saf_paper import render_pdf
    return render_pdf(activity)
