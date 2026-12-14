"""The wording of UniPact's agreement and letter templates (Drive: "2. Agreement & Letter Templates").

Each clause is (heading, [paragraphs]). In a paragraph, {name} is filled with what the admin typed (always
escaped), <b> is bold, and one starting with "- " is a bullet. On its own, "{name*}" becomes one bullet per line and
"{name#}" one numbered paragraph per line.

These are templates, not legal advice: have a Malaysian lawyer review an agreement before it is signed.
"""

UNIPACT_PARTY = ('<b>{owner_names} trading as {issuer}</b>, Reg. No. {issuer_reg}, of {issuer_address} (<b>UniPact</b>)')

NDA_INTRO = [
    'This agreement is made on {agreement_date} between:',
    UNIPACT_PARTY + '; and',
    '<b>{party_name}</b>{party_registration_c}{party_address_c} (the <b>Other Party</b>).',
    'UniPact and the Other Party (each a <b>party</b>) want to share confidential information to {purpose} (the <b>Purpose</b>). '
    'This is a mutual agreement: it protects information shared in both directions.',
]
NDA = [
    ('Confidential information', [
        '<b>Confidential information</b> means any information one party shares with the other for the Purpose, in any form, that is '
        'marked confidential or that a reasonable person would treat as confidential. It includes business plans, pricing, client and '
        'talent lists, source code, designs, system access and personal data.']),
    ('What each party must do', [
        "Use the other party's confidential information only for the Purpose.",
        'Keep it secret and protect it with at least the care it uses for its own confidential information.',
        'Share it only with its own staff, talent or advisers who need it for the Purpose and who are bound by confidentiality duties '
        'at least as strict as these.',
        'Tell the other party promptly if it learns of any unauthorised use or disclosure.']),
    ('Exceptions', [
        'These duties do not apply to information that:',
        '- is or becomes public through no fault of the receiving party;',
        '- the receiving party already lawfully had before it was shared;',
        '- the receiving party receives lawfully from a third party without a duty of confidence; or',
        '- the receiving party develops independently without using the confidential information.',
        'A party may disclose confidential information if the law, a court or a regulator requires it, after giving the other party '
        'notice where allowed.']),
    ('Personal data', [
        'Each party handles any personal data it receives only for the Purpose and in line with the Personal Data Protection Act 2010.']),
    ('Returning information', [
        'When the Purpose ends, or when the other party asks, the receiving party returns or deletes the confidential information and '
        'confirms this in writing, except copies it must keep by law.']),
    ('No other rights', [
        'Sharing information does not give the receiving party any licence or ownership of it, and does not commit either party to any '
        'further deal.']),
    ('Duration', [
        'This agreement starts on the date above and covers information shared for {sharing_period}. The duty of confidentiality lasts '
        'for {confidentiality_years} years after the last disclosure; for source code and trade secrets, it lasts as long as the '
        'information stays confidential.']),
    ('Remedies, disputes and law', [
        'A breach may cause harm that money cannot fully repair, so the injured party may also seek an injunction.',
        'The parties will try to settle any dispute in good faith within 14 days before going to court.',
        'This agreement is governed by the laws of Malaysia.']),
]

PARTNERSHIP_INTRO = [
    'This agreement is made on {agreement_date} between:',
    UNIPACT_PARTY + '; and',
    '<b>{party_name}</b>{party_registration_c}{party_address_c} (the <b>Partner</b>).',
]
PARTNERSHIP = [
    ('Purpose', [
        'UniPact and the Partner will work together to {purpose}.',
        'The type of partnership is: {partnership_type_text}']),
    ('What each party does', [
        '<b>UniPact will:</b> {unipact_does}.',
        '<b>The Partner will:</b> {partner_does}.',
        'Each party bears its own costs unless the parties agree otherwise in writing.']),
    ('Revenue sharing', [
        'For each client the Partner refers, UniPact pays the Partner <b>{share_percent}%</b> of the fees UniPact actually receives from '
        "that client for the first <b>{share_months}</b> months after the client's first paid Job Order. {share_notes}",
        "UniPact pays the Partner's share within <b>14 days</b> after the end of each month in which UniPact received the client's "
        'payment, with a statement showing how it was calculated.',
        'No share is payable on amounts refunded to the client or not collected.',
        'A referral counts only if the Partner introduces the client in writing first and the client was not already in talks with UniPact.']),
    ('Clients and non-circumvention', [
        "Clients of each party remain that party's clients. Neither party will go around the other to deal directly with a client or "
        "talent the other introduced, for <b>12 months</b> after the introduction, without the other's written agreement."]),
    ('Branding and publicity', [
        "Each party may use the other's name and logo only to promote this partnership, and only in material the other has approved in writing."]),
    ('Intellectual property', [
        'Each party keeps ownership of its own platform, materials, brand and know-how. Rights in client deliverables are governed by '
        'the contract with that client.']),
    ('Confidentiality and personal data', [
        "Each party keeps the other's business, pricing, client and talent information confidential during this agreement and for 2 "
        'years after it ends.',
        'Each party handles personal data only for this partnership and in line with the Personal Data Protection Act 2010.']),
    ('Term and ending', [
        'This agreement starts on the date above and runs for <b>{term_months} months</b>, then renews for further 12-month periods '
        "unless either party gives 30 days' written notice.",
        'Either party may end it immediately if the other seriously breaches it and does not fix the breach within 14 days of written notice.',
        'Shares already earned before the agreement ends are still paid.']),
    ('Liability', [
        "Neither party is liable for the other's indirect losses, such as lost profit. Each party's total liability under this agreement "
        'is limited to the total shares paid or payable under it in the previous 12 months, except where the law does not allow this limit.']),
    ('Relationship', [
        'Despite its title, this agreement does not create a partnership under the Partnership Act 1961, a joint venture or an agency. '
        "Neither party may bind the other or make commitments in the other's name."]),
    ('Disputes and law', [
        'The parties will try to settle any dispute in good faith within 14 days, then through mediation. If that fails, the dispute '
        'goes to the Malaysian courts.',
        'This agreement is governed by the laws of Malaysia. Changes must be in writing and signed by both parties.']),
]
PARTNERSHIP_TYPES = [
    ('REFERRAL', 'Referral', 'the Partner introduces clients and UniPact delivers.'),
    ('CO_DELIVERY', 'Co-delivery', 'both parties deliver parts of a project.'),
    ('RESELLER', 'Reseller', 'the Partner sells UniPact services under its own contract with the client.'),
]

LOI_INTRO = [
    'This Letter of Intent records the shared intention of the parties below to work together. It is not legally binding and does not '
    'commit either party to any payment.',
]
LOI_AFTER_PARTIES = [
    ('Purpose', ['{purpose}']),
    ('Scope of the collaboration', ['{scope*}']),
    ('What Party A intends to provide', ['{party_provides*}']),
    ('What UniPact intends to provide', ['{unipact_provides*}']),
    ('Participants and their data', [
        "Participation is voluntary. UniPact collects only the personal data the collaboration needs, with each person's consent, and "
        "handles it in line with the Personal Data Protection Act 2010. Each party keeps the other's confidential information private."]),
    ('Duration and next steps', [
        'This Letter of Intent takes effect when both parties sign it and remains in place for {term_months} months, or until a formal '
        'agreement replaces it. Either party may end it by written notice. The parties will work towards a formal Memorandum of '
        "Understanding (MoU) through {party_name}'s approval process."]),
    ('Nature of this letter', [
        'This letter expresses intent only. It does not create legally binding obligations, and it does not make either party an agent, '
        'partner or representative of the other.']),
]

MOU_INTRO = [
    'This Memorandum of Understanding is made on {agreement_date} between:',
    '<b>{party_name}</b>{party_registration_c}{party_address_c} (<b>Party A</b>); and',
    UNIPACT_PARTY + '.',
]
MOU_BACKGROUND_LOI = ('<b>Background.</b> The parties signed a Letter of Intent ref. {loi_reference} on {loi_date} and now wish to set out '
                      'the terms of their collaboration in more detail.')
MOU_BACKGROUND = '<b>Background.</b> The parties wish to set out the terms of their collaboration.'
MOU = [
    ('Objectives', ['{objectives#}']),
    ('Areas of collaboration', [
        'The parties will collaborate on:', '{areas*}',
        'Each specific activity involving money, a pilot or shared resources will be set out in a separate <b>Activity Agreement</b> '
        'signed by both parties.']),
    ("Party A's responsibilities", ['{party_does#}']),
    ("UniPact's responsibilities", [
        '{unipact_does#}',
        'Provide a report every {report_period} on participants, hours worked, projects delivered and income earned.']),
    ('Financial arrangements', [
        'Each party bears its own costs under this MoU unless an Activity Agreement says otherwise.', '{financial_notes}']),
    ('Participants and personal data', [
        'Participation is voluntary. Personal data is collected with consent, used only for this collaboration and handled in line with '
        'the Personal Data Protection Act 2010.']),
    ('Intellectual property', [
        'Each party keeps ownership of IP it owned before this MoU or creates on its own. Ownership of anything created jointly will be '
        'agreed in writing before the work starts.']),
    ('Confidentiality', [
        "Each party keeps the other's confidential information private during this MoU and for 2 years after it ends."]),
    ('Use of names and logos', [
        "Neither party uses the other's name, logo or crest in publicity without prior written approval."]),
    ('Coordinators', [
        "Party A's coordinator: {party_coordinator}.", "UniPact's coordinator: {unipact_coordinator}.",
        'The coordinators meet at least {meeting_period} to review progress.']),
    ('Term and ending', [
        'This MoU starts when both parties sign it and lasts <b>{term_years} years</b>. It may be renewed by written agreement.',
        "Either party may end it with <b>{notice_months} months'</b> written notice. Activities already under way will be completed "
        'unless the parties agree otherwise.']),
    ('Nature of this MoU', [
        "This MoU records the parties' intentions and is not legally binding, except clauses 6 (personal data), 7 (IP), "
        '8 (confidentiality), 9 (names and logos) and 13 (law), which bind both parties.',
        'It does not make either party an agent, partner or representative of the other, and does not stop either party working with others.']),
    ('Law', [
        'This MoU is governed by the laws of Malaysia. Any disagreement will be settled through discussion between the parties.']),
]

LETTER_BODY = """I am writing to you on behalf of UniPact | Campus to Career to [purpose of letter].

At UniPact, we are committed to transforming student potential into professional proof through future-ready programs, industry collaboration, and career-impacting experiences. We believe that strong partnerships with forward-thinking organisations like yours create meaningful opportunities and lasting impact for students and the communities we serve.

We would be honoured to explore opportunities for collaboration and discuss how we can work together to achieve shared goals and drive value for both our organisations.

Thank you for your time and consideration. We look forward to the possibility of connecting further."""
