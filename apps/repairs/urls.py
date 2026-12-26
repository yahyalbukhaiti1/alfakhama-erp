from django.urls import path

from . import views


app_name = 'repairs'


urlpatterns = [

    path(
        '',
        views.repair_list,
        name='list'
    ),

    path(
        'add/',
        views.repair_create,
        name='create'
    ),

    path(
        '<int:pk>/',
        views.repair_detail,
        name='detail'
    ),

    path(
        '<int:pk>/edit/',
        views.repair_update,
        name='update'
    ),

    path(
        '<int:pk>/delete/',
        views.repair_delete,
        name='delete'
    ),

    path(
        '<int:pk>/parts/add/',
        views.repair_add_part,
        name='add_part'
    ),

    path(
        '<int:pk>/parts/<int:part_pk>/return/',
        views.repair_return_part,
        name='return_part'
    ),

]