from django.urls import path

from . import views

urlpatterns = [
    path('items/', views.ItemListView.as_view(), name='outreach_items'),
    path('items/<int:pk>/', views.ItemDetailView.as_view(), name='outreach_item'),
    path('items/<int:pk>/sent/', views.ItemActionView.as_view(action='sent'), name='outreach_sent'),
    path('items/<int:pk>/stop/', views.ItemActionView.as_view(action='stop'), name='outreach_stop'),
    path('items/<int:pk>/undo/', views.ItemActionView.as_view(action='undo'), name='outreach_undo'),
    path('summary/', views.SummaryView.as_view(), name='outreach_summary'),
    path('sync/items/', views.SyncItemsView.as_view(), name='outreach_sync_items'),
    path('sync/results/', views.SyncResultsView.as_view(), name='outreach_sync_results'),
    path('sync/ack/', views.SyncAckView.as_view(), name='outreach_sync_ack'),
]
