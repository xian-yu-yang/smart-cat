from django.urls import path
from . import views

urlpatterns = [
    path('boss/beat', views.boss_spider_items_by_beat_view, name='boss_spider_items_by_beat'),
    path('boss/<str:task_id>/', views.boss_spider_items_by_task_id_view, name='boss_spider_items_by_task_id'),
    path('api/boss/createSpider', views.create_boss_spider_task_api, name='create_boss_spider_task_api'),
    # 新增 API 接口
    path('api/boss/tasks', views.boss_spider_task_list_api, name='boss_spider_task_list_api'),
    path('api/boss/results', views.boss_spider_results_api, name='boss_spider_results_api'),
    path('api/boss/statistics', views.boss_spider_statistics_api, name='boss_spider_statistics_api'),
    # 管理员 API
    path('api/admin/results', views.admin_results_api, name='admin_results'),
]