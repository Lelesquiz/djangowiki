from django.urls import path

from . import views

app_name = "wiki"

urlpatterns = [
    path("", views.page_tree, name="page_tree"),
    path("new/", views.page_create, name="page_create"),
    path("<slug:slug>/", views.page_detail, name="page_detail"),
    path("<slug:slug>/new/", views.page_create, name="page_create_child"),
    path("<slug:slug>/edit/", views.page_edit, name="page_edit"),
    path("<slug:slug>/delete/", views.page_delete, name="page_delete"),
    path("<slug:slug>/move/", views.page_move, name="page_move"),
    path("<slug:slug>/history/", views.page_history, name="page_history"),
    path("<slug:slug>/history/<int:rev_id>/", views.page_revision_detail, name="page_revision_detail"),
    path("<slug:slug>/history/<int:rev_id>/restore/", views.page_restore, name="page_restore"),
]
