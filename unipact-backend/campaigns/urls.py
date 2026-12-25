from django.urls import path
from .views import (
    CampaignListCreateView, CampaignDetailView, RepeatCampaignView, ApplicationCreateView,
    AwardApplicationView, DeliverableCreateView, MarkCampaignCompletedView, MyApplicationsView,
    AdminMatchmakingAssignView, FinalizeMatchView, StudentAssignedJobsView,
    StudentSubmitDeliverableView, ClientAssetView, RespondMatchOfferView,
    ProjectTeamInviteView, ProjectTeamListView, MyTeamInvitationsView, RespondTeamInvitationView,
    MilestonePlanView, StudentSubmitMilestoneView, ReviewMilestoneView,
    ImpactReportView, MyImpactLedgerView, ImpactLedgerDetailView, AdminImpactLedgerListView, AdminImpactLedgerPublishView,
)
from .messaging import (
    ProjectMessagesView, ProjectMessagesReadView, ProjectMessageAttachmentView, AdminConversationListView,
)

urlpatterns = [
    path('', CampaignListCreateView.as_view(), name='campaign_list_create'),
    path('<int:pk>/', CampaignDetailView.as_view(), name='campaign_detail'),
    path('<int:campaign_id>/repeat/', RepeatCampaignView.as_view(), name='campaign_repeat'),
    path('<int:campaign_id>/apply/', ApplicationCreateView.as_view(), name='application_create'),
    path('applications/me/', MyApplicationsView.as_view(), name='my_applications'),
    path('application/<int:application_id>/award/', AwardApplicationView.as_view(), name='award_application'),
    path('application/<int:application_id>/deliverable/', DeliverableCreateView.as_view(), name='deliverable_create'),
    path('<int:campaign_id>/complete/', MarkCampaignCompletedView.as_view(), name='campaign_complete'),

    # V3.0 Endpoints
    path('<int:campaign_id>/match/', AdminMatchmakingAssignView.as_view(), name='admin_matchmaking_assign'),
    path('<int:campaign_id>/offer/respond/', RespondMatchOfferView.as_view(), name='respond_match_offer'),
    path('<int:campaign_id>/finalize/', FinalizeMatchView.as_view(), name='finalize_match'),
    path('student/assigned/', StudentAssignedJobsView.as_view(), name='student_assigned_jobs'),
    path('<int:campaign_id>/student-deliverable/', StudentSubmitDeliverableView.as_view(), name='student_submit_deliverable'),
    path('<int:campaign_id>/assets/', ClientAssetView.as_view(), name='client_assets'),

    # Managed-escrow milestone plan
    path('<int:campaign_id>/milestones/plan/', MilestonePlanView.as_view(), name='milestone_plan'),
    path('<int:campaign_id>/milestones/<int:milestone_id>/submit/', StudentSubmitMilestoneView.as_view(), name='milestone_submit'),
    path('<int:campaign_id>/milestones/<int:milestone_id>/review/', ReviewMilestoneView.as_view(), name='milestone_review'),

    # Project conversation (client, student team and UniPact)
    path('<int:campaign_id>/messages/', ProjectMessagesView.as_view(), name='project_messages'),
    path('<int:campaign_id>/messages/read/', ProjectMessagesReadView.as_view(), name='project_messages_read'),
    path('<int:campaign_id>/messages/<int:message_id>/attachment/', ProjectMessageAttachmentView.as_view(), name='project_message_attachment'),
    path('conversations/', AdminConversationListView.as_view(), name='project_conversations'),

    # Verified Impact Ledger
    path('<int:campaign_id>/impact-report/', ImpactReportView.as_view(), name='impact_report'),
    path('<int:campaign_id>/my-ledger/', MyImpactLedgerView.as_view(), name='my_impact_ledger'),
    path('ledger/<str:slug>/', ImpactLedgerDetailView.as_view(), name='impact_ledger_detail'),
    path('ledgers/admin/', AdminImpactLedgerListView.as_view(), name='admin_impact_ledgers'),
    path('ledgers/<str:slug>/<str:action>/', AdminImpactLedgerPublishView.as_view(), name='admin_impact_ledger_action'),

    # V3.0 Team Collaboration Endpoints
    path('<int:campaign_id>/team/invite/', ProjectTeamInviteView.as_view(), name='project_team_invite'),
    path('<int:campaign_id>/team/', ProjectTeamListView.as_view(), name='project_team_list'),
    path('team/invitations/me/', MyTeamInvitationsView.as_view(), name='my_team_invitations'),
    path('team/invitations/<int:invitation_id>/respond/', RespondTeamInvitationView.as_view(), name='respond_team_invitation'),
]

