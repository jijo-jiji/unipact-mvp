"""Talent rate + UniPact's percentage = client price, and packages chosen for a project."""
from decimal import Decimal, InvalidOperation

from rest_framework.exceptions import ValidationError

from . import site_settings
from .models import Package

CENT = Decimal('0.01')
ZERO = Decimal('0')


def client_price(talent_rate, markup):
    return (talent_rate * (100 + markup) / 100).quantize(CENT)


def talent_rate(price, markup):
    return (price * 100 / (100 + markup)).quantize(CENT)


def prices(package, markup=None):
    """{'client': (low, high), 'talent': (low, high)} for one unit, or None when it is priced on request."""
    if package.unit == Package.Unit.PERCENT:
        # A percentage of the order adds the same share to both sides
        low = package.talent_rate
        return None if low is None else {side: (low, package.talent_rate_max or low) for side in ('client', 'talent')}
    if package.markup_percent is not None:
        markup = package.markup_percent
    elif markup is None:
        markup = site_settings.markup_percent()
    if package.client_price is not None:
        rate = package.talent_rate if package.talent_rate is not None else talent_rate(package.client_price, markup)
        return {'client': (package.client_price,) * 2, 'talent': (rate, rate)}
    if package.talent_rate is None:
        return None
    talent = (package.talent_rate, package.talent_rate_max or package.talent_rate)
    return {'client': tuple(client_price(rate, markup) for rate in talent), 'talent': talent}


def _quantity(value, package):
    try:
        quantity = Decimal(str(value if value not in (None, '') else 1))
    except InvalidOperation:
        quantity = ZERO
    if package.unit in (Package.Unit.PERCENT,):
        return Decimal('1')
    step = Decimal('0.5') if package.unit == Package.Unit.HOUR else Decimal('1')
    if not quantity.is_finite() or not 0 < quantity <= 500 or quantity % step:
        raise ValidationError({'packages': [f'Check the quantity for {package.name}.']})
    return quantity


def choose(items, *, for_client):
    """The chosen packages as stored on a project, priced here (never by what the browser sent). A range is
    held at its higher end, so the quotation an admin then checks can only come down."""
    if not isinstance(items, list) or not items or len(items) > 30:
        raise ValidationError({'packages': ['Choose at least one package.']})
    quantities = {}
    for item in items:
        try:
            quantities[int(item['id'])] = item.get('quantity')
        except (TypeError, KeyError, ValueError, AttributeError):
            raise ValidationError({'packages': ['Choose a package from the list.']})
    available = Package.objects.filter(pk__in=quantities, is_active=True)
    if for_client:
        available = available.filter(show_to_clients=True)
    packages = list(available)
    if len(packages) != len(quantities):
        raise ValidationError({'packages': ['One of these packages is no longer offered. Refresh the page and choose again.']})
    main = [p for p in packages if not p.is_addon]
    if not main:
        raise ValidationError({'packages': ['Choose a package first, then its add-ons.']})
    if len({p.category for p in packages}) > 1:
        raise ValidationError({'packages': ['Software and marketing packages need a project each.']})

    markup = site_settings.markup_percent()
    lines = []
    # Percentage add-ons come last: they are worked out from everything before them
    for package in sorted(packages, key=lambda p: (p.unit == Package.Unit.PERCENT, p.is_addon, p.sort_order, p.pk)):
        price, quantity = prices(package, markup), _quantity(quantities[package.pk], package)
        line = {
            'package_id': package.pk, 'name': package.name, 'unit': package.unit, 'is_addon': package.is_addon,
            'quantity': format(quantity.normalize(), 'f'), 'included': package.included, 'excluded': package.excluded,
            'client_needs': package.client_needs, 'delivery': package.delivery, 'revisions': package.revisions,
        }
        if price is None:
            line.update(client_price='0', client_price_min='0', talent_rate='0', on_request=True)
        elif package.unit == Package.Unit.PERCENT:
            share = [p / 100 for p in price['client']]
            client, talent = total(lines, 'client_price'), total(lines, 'talent_rate')
            line.update(percent=str(price['client'][1]), client_price=str((client * share[1]).quantize(CENT)),
                        client_price_min=str((total(lines, 'client_price_min') * share[0]).quantize(CENT)),
                        talent_rate=str((talent * share[1]).quantize(CENT)))
        else:
            line.update(client_price=str(price['client'][1]), client_price_min=str(price['client'][0]),
                        talent_rate=str(price['talent'][1]))
        lines.append(line)
    return lines, main


def total(lines, side):
    return sum(((Decimal(line['quantity']) * Decimal(line[side])).quantize(CENT) for line in lines), ZERO)


def union(lines, field):
    """Every different line of `field` across the chosen packages, in order."""
    seen = {}
    for line in lines:
        for text in (line.get(field) or '').splitlines():
            if text.strip():
                seen.setdefault(text.strip().lower(), text.strip())
    return '\n'.join(seen.values())


def project_fields(data, *, for_client):
    """What choosing packages fills in on a new project: {'package_lines', 'budget', 'type', ...}."""
    lines, main = choose(data.get('packages'), for_client=for_client)
    answers = data.get('answers') if isinstance(data.get('answers'), list) else []
    answers = [{'question': str(a.get('question', ''))[:200], 'answer': str(a.get('answer', '')).strip()[:1000]}
               for a in answers[:40] if isinstance(a, dict) and str(a.get('answer', '')).strip()]
    price = total(lines, 'client_price')
    if any(line.get('on_request') for line in lines):
        # Priced on request: the client's own budget stands until UniPact quotes
        try:
            price = max(price, Decimal(str(data.get('budget') or 0)))
        except InvalidOperation:
            pass
        if price <= 0:
            raise ValidationError({'budget': ['Tell us your budget: this one is priced on request.']})
    skills = {}
    for package in main:
        for skill in package.skills:
            skills.setdefault(str(skill).lower(), skill)
    names = [line['name'] if line['quantity'] == '1' else f"{line['name']} × {line['quantity']}" for line in lines]
    return {
        'package_lines': lines, 'package_answers': answers, 'budget': price, 'type': main[0].category,
        'title': str(data.get('title') or '').strip() or main[0].name,
        'description': str(data.get('description') or '').strip() or '\n'.join(
            [', '.join(names) + '.', *(f"{a['question']}: {a['answer']}" for a in answers)]),
        'requirements': [n for n in names][:30], 'required_skills': list(skills.values()),
    }


def draft_quotation(campaign, user=None):
    """The first quotation for a project made from packages, for an admin to check and send."""
    from payments.models import Quotation
    from payments.quotations import default_valid_until

    lines = campaign.package_lines
    subtotal = total(lines, 'client_price')
    if not lines or subtotal <= 0:
        return None
    units = {Package.Unit.HOUR: ' (per hour)', Package.Unit.MONTH: ' (per month)'}
    deliveries = list(dict.fromkeys(line['delivery'] for line in lines if line['delivery']))
    return Quotation.objects.create(
        campaign=campaign, created_by=user,
        line_items=[{'description': line['name'] + units.get(line['unit'], ''), 'details': line['included'],
                     'quantity': line['quantity'], 'unit_price': line['client_price']} for line in lines],
        talent_rates=[line['talent_rate'] for line in lines], talent_pay=total(lines, 'talent_rate'),
        total=subtotal, valid_until=default_valid_until(),
        excluded=union(lines, 'excluded') or '\n'.join(site_settings.get('quotation_excluded')),
        client_needs=union(lines, 'client_needs'), delivery='\n'.join(deliveries),
    )
