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
    # 岗位详情 API
    path('api/boss/detail/<int:result_id>/', views.get_job_detail_api, name='get_job_detail_api'),
    # 管理员 API
    path('api/admin/results', views.admin_results_api, name='admin_results'),
    path('api/admin/pending-details', views.batch_fetch_pending_details, name='batch_fetch_pending_details'),
    path('api/admin/update-detail', views.update_job_detail_api, name='update_job_detail_api'),
]