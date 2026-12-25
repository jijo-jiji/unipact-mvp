from django.urls import path

from .views import OptionsView, PackageDetailView, PackageListView, PackageOrderView, SettingsView

urlpatterns = [
    path('options/', OptionsView.as_view(), name='catalog_options'),
    path('settings/', SettingsView.as_view(), name='catalog_settings'),
    path('packages/', PackageListView.as_view(), name='catalog_packages'),
    path('packages/order/', PackageOrderView.as_view(), name='catalog_package_order'),
    path('packages/<int:pk>/', PackageDetailView.as_view(), name='catalog_package'),
]
