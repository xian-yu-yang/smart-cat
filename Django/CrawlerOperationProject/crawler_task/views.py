import json
from datetime import datetime, timedelta

from django.http import JsonResponse
from django.shortcuts import render, redirect
from django.views.decorators.csrf import csrf_exempt

from .models import BossSpiderResultsBeat, BossSpiderResults, BossSpiderTask, BossSpiderJobDetail
from .tasks import send_boss_spider_task
from accounts.decorators import login_required_api, admin_required_api


def items_root_redirect(request):
    """
    视图函数：重定向 /spider/ 到 /spider/boss/beat/
    """
    return redirect('boss_spider_items_by_beat') # 使用目标 URL 的 name

def boss_spider_items_by_beat_view(request):
    """
    视图函数：处理 /items/beat/ 请求，展示 BossSpiderResultsBeat 数据，
    并支持按 name 模糊搜索和按 city, experience, scale 筛选。
    """
    # 开始查询所有数据
    items = BossSpiderResultsBeat.objects.all()

    # 获取查询参数
    query = request.GET.get('q', '') # 模糊搜索
    city_filter = request.GET.get('city', '')
    experience_filter = request.GET.get('experience', '')
    scale_filter = request.GET.get('scale', '')

    # 获取所有唯一的 city, experience, scale 值用于筛选器下拉菜单 (可选，提升用户体验)
    cities = BossSpiderResultsBeat.objects.values_list('city', flat=True).distinct().order_by('city')
    experiences = BossSpiderResultsBeat.objects.values_list('experience', flat=True).distinct().order_by('experience')
    scales = BossSpiderResultsBeat.objects.values_list('scale', flat=True).distinct().order_by('scale')


    # 应用模糊搜索 (name 字段)
    if query:
        items = items.filter(name__icontains=query) # icontains 不区分大小写

    # 应用 city 筛选
    if city_filter:
        items = items.filter(city__icontains=city_filter)

    # 应用 experience 筛选
    if experience_filter:
        items = items.filter(experience__icontains=experience_filter)

    # 应用 scale 筛选
    if scale_filter:
        items = items.filter(scale__icontains=scale_filter)

    context = {
        'items': items,
        'query': query,
        'city_filter': city_filter,
        'experience_filter': experience_filter,
        'scale_filter': scale_filter,
        'cities': cities,
        'experiences': experiences,
        'scales': scales,
    }
    return render(request, 'boss_spider_items.html', context)

def boss_spider_items_by_task_id_view(request, task_id):
    """
    根据 task_id 从 BossSpiderResults 获取数据并显示
    """
    # 从 BossSpiderResults 模型中筛选出 task_id 匹配的记录
    items = BossSpiderResults.objects.filter(task_id=task_id)

    # 检查是否有匹配的记录
    if not items.exists():
        # 如果没有找到对应的记录，可以选择渲染一个空模板或抛出 404 错误
        # 这里选择渲染一个带有提示的页面
        context = {
            'items': [],
            'task_id': task_id,
            'error_message': f"没有找到 task_id 为 '{task_id}' 的职位数据。"
        }
        return render(request, 'boss_spider_items.html', context)

    # 获取查询参数
    query = request.GET.get('q', '')
    city_filter = request.GET.get('city', '')
    experience_filter = request.GET.get('experience', '')
    scale_filter = request.GET.get('scale', '')

    # 获取去重的筛选选项 (基于当前 task_id 的数据)
    cities = items.values_list('city', flat=True).distinct().order_by('city')
    experiences = items.values_list('experience', flat=True).distinct().order_by('experience')
    scales = items.values_list('scale', flat=True).distinct().order_by('scale')


    # 应用模糊搜索 (name 字段)
    if query:
        items = items.filter(name__icontains=query)

    # 应用 city 筛选
    if city_filter:
        items = items.filter(city=city_filter)

    # 应用 experience 筛选
    if experience_filter:
        items = items.filter(experience=experience_filter)

    # 应用 scale 筛选
    if scale_filter:
        items = items.filter(scale=scale_filter)

    context = {
        'items': items,
        'task_id': task_id, # 将 task_id 传递给模板，方便显示或使用
        'query': query,
        'city_filter': city_filter,
        'experience_filter': experience_filter,
        'scale_filter': scale_filter,
        'cities': cities,
        'experiences': experiences,
        'scales': scales,
    }
    return render(request, 'boss_spider_items.html', context)


@csrf_exempt
@login_required_api
def create_boss_spider_task_api(request):
    """
    API 接口：创建爬虫任务（需登录）
    支持 GET 和 POST 两种方式
    GET: /spider/api/boss/createSpider?query=Java&city=北京&count=10
    POST: JSON body with {city, count, query}
    返回：JSON 格式的任务信息
    """
    try:
        # 处理 GET 请求
        if request.method == 'GET':
            city = request.GET.get('city')
            count = request.GET.get('count', '10')
            query = request.GET.get('query', 'python')

        # 处理 POST 请求
        else:
            data = json.loads(request.body)
            city = data.get('city')
            count = data.get('count', '10')
            query = data.get('query', 'python')

        # 验证 count 是否为整数
        try:
            count = int(count)
        except (ValueError, TypeError):
            return JsonResponse({
                'success': False,
                'message': 'count must be an integer',
                'data': None
            }, status=400)

        # 创建数据库记录（初始状态为 PENDING），关联当前用户
        task_entry = BossSpiderTask.objects.create(
            domain='zhipin.com',
            city=city,
            count=count,
            query=query,
            status='PENDING',
            user=request.user
        )

        # 异步发送 Celery 任务到 Django Worker 队列
        # 由 Django Celery Worker 接收后，再转发到 Scrapy Worker 执行爬虫
        celery_result = send_boss_spider_task.apply_async(args=[city, count, query, task_entry.id])
        task_entry.task_id = celery_result.id
        task_entry.save(update_fields=['task_id'])

        print(f"[Django] createSpider API 已发送异步任务: db_id={task_entry.id}, celery_task_id={celery_result.id}, query={query}, city={city}, count={count}")

        return JsonResponse({
            'success': True,
            'message': '任务创建成功',
            'data': {
                'task_id': celery_result.id,
                'db_id': task_entry.id,
                'status': 'PENDING',
                'city': city,
                'count': count,
                'query': query
            }
        })

    except json.JSONDecodeError:
        return JsonResponse({
            'success': False,
            'message': 'Invalid JSON format',
            'data': None
        }, status=400)
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': str(e),
            'data': None
        }, status=500)


@csrf_exempt
@login_required_api
def boss_spider_task_list_api(request):
    """
    API 接口：获取采集任务列表（需登录）
    GET /spider/api/boss/tasks
    普通用户返回自己的任务，管理员返回所有任务
    """
    try:
        if request.method != 'GET':
            return JsonResponse({
                'success': False,
                'message': '仅支持 GET 请求',
                'data': None
            }, status=405)

        # 普通用户只能查看自己的任务，管理员可查看所有
        if request.user.is_admin:
            tasks = BossSpiderTask.objects.all().order_by('-create_time')
        else:
            tasks = BossSpiderTask.objects.filter(user=request.user).order_by('-create_time')

        # 构造返回数据
        task_list = []
        for task in tasks:
            task_list.append({
                'id': task.id,
                'query': task.query,
                'city': task.city,
                'count': task.count,
                'status': task.status,
                'create_time': task.create_time.strftime('%Y-%m-%d %H:%M:%S') if task.create_time else None,
                'update_time': task.update_time.strftime('%Y-%m-%d %H:%M:%S') if task.update_time else None,
                'result': task.result,
                'task_id': task.task_id,
            })

        return JsonResponse({
            'success': True,
            'message': '获取任务列表成功',
            'data': task_list
        })

    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'获取任务列表失败: {str(e)}',
            'data': None
        }, status=500)


@csrf_exempt
@login_required_api
def boss_spider_results_api(request):
    """
    API 接口：获取采集结果（支持分页和筛选，需登录）
    GET /spider/api/boss/results?task_id=xxx&page=1&page_size=20&keyword=&city=
    普通用户只能查询自己任务的结果，管理员可查看所有
    """
    try:
        if request.method != 'GET':
            return JsonResponse({
                'success': False,
                'message': '仅支持 GET 请求',
                'data': None
            }, status=405)

        # 获取查询参数
        task_id = request.GET.get('task_id', '').strip()
        keyword = request.GET.get('keyword', '').strip()
        city = request.GET.get('city', '').strip()

        # 分页参数
        try:
            page = int(request.GET.get('page', 1))
            page_size = int(request.GET.get('page_size', 20))
        except ValueError:
            return JsonResponse({
                'success': False,
                'message': 'page 和 page_size 必须是整数',
                'data': None
            }, status=400)

        if page < 1:
            page = 1
        if page_size < 1:
            page_size = 20
        if page_size > 10000:
            page_size = 10000  # 限制最大分页大小

        # 构建查询条件
        queryset = BossSpiderResults.objects.all()

        # 普通用户只能查看自己任务关联的结果
        if not request.user.is_admin:
            # 先获取当前用户的所有 task_id
            user_task_ids = list(
                BossSpiderTask.objects.filter(user=request.user).values_list('task_id', flat=True)
            )
            queryset = queryset.filter(task_id__in=user_task_ids)

        if task_id:
            queryset = queryset.filter(task_id=task_id)
        if keyword:
            queryset = queryset.filter(name__icontains=keyword)
        if city:
            queryset = queryset.filter(city__icontains=city)

        # 获取总数
        total = queryset.count()

        # 分页
        start = (page - 1) * page_size
        end = start + page_size
        results = queryset.order_by('-created_at')[start:end]

        # 构造返回数据
        result_list = []
        for item in results:
            result_list.append({
                'id': item.id,
                'name': item.name,
                'link': item.link,
                'boss_name': item.boss_name,
                'boss_title': item.boss_title,
                'salary': item.salary,
                'skills': item.skills,
                'experience': item.experience,
                'degree': item.degree,
                'city': item.city,
                'area': item.area,
                'address': item.address,
                'company': item.company,
                'scale': item.scale,
                'welfare': item.welfare,
                'keyword': item.keyword,
                'task_id': item.task_id,
                'created_at': item.created_at.strftime('%Y-%m-%d %H:%M:%S') if item.created_at else None,
                'updated_at': item.updated_at.strftime('%Y-%m-%d %H:%M:%S') if item.updated_at else None,
            })

        return JsonResponse({
            'success': True,
            'message': '获取采集结果成功',
            'data': {
                'list': result_list,
                'pagination': {
                    'page': page,
                    'page_size': page_size,
                    'total': total,
                    'total_pages': (total + page_size - 1) // page_size,
                }
            }
        })

    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'获取采集结果失败: {str(e)}',
            'data': None
        }, status=500)


@csrf_exempt
@login_required_api
def boss_spider_statistics_api(request):
    """
    API 接口：获取统计数据（需登录）
    GET /spider/api/boss/statistics
    普通用户只统计自己的数据，管理员统计全部
    返回：总岗位数、总任务数、成功任务数、今日采集数
    """
    try:
        if request.method != 'GET':
            return JsonResponse({
                'success': False,
                'message': '仅支持 GET 请求',
                'data': None
            }, status=405)

        if request.user.is_admin:
            # 管理员统计全部数据
            total_jobs = BossSpiderResults.objects.count()
            total_tasks = BossSpiderTask.objects.count()
            success_tasks = BossSpiderTask.objects.filter(status='SUCCESS').count()
            today = datetime.now().date()
            today_start = datetime.combine(today, datetime.min.time())
            today_end = datetime.combine(today, datetime.max.time())
            today_jobs = BossSpiderResults.objects.filter(created_at__range=(today_start, today_end)).count()
        else:
            # 普通用户只统计自己的数据
            user_task_ids = list(
                BossSpiderTask.objects.filter(user=request.user).values_list('task_id', flat=True)
            )
            total_jobs = BossSpiderResults.objects.filter(task_id__in=user_task_ids).count()
            total_tasks = BossSpiderTask.objects.filter(user=request.user).count()
            success_tasks = BossSpiderTask.objects.filter(user=request.user, status='SUCCESS').count()
            today = datetime.now().date()
            today_start = datetime.combine(today, datetime.min.time())
            today_end = datetime.combine(today, datetime.max.time())
            today_jobs = BossSpiderResults.objects.filter(
                task_id__in=user_task_ids,
                created_at__range=(today_start, today_end)
            ).count()

        return JsonResponse({
            'success': True,
            'message': '获取统计数据成功',
            'data': {
                'total_jobs': total_jobs,
                'total_tasks': total_tasks,
                'success_tasks': success_tasks,
                'today_jobs': today_jobs,
            }
        })

    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'获取统计数据失败: {str(e)}',
            'data': None
        }, status=500)


@csrf_exempt
@admin_required_api
def admin_results_api(request):
    """
    API 接口：管理员获取所有采集结果（支持筛选和分页）
    GET /api/admin/results?name=xxx&company=xxx&scale=xxx&page=1&page_size=10
    需要管理员权限
    """
    try:
        if request.method != 'GET':
            return JsonResponse({
                'success': False,
                'message': '仅支持 GET 请求',
                'data': None
            }, status=405)

        # 获取查询参数
        name = request.GET.get('name', '').strip()
        company = request.GET.get('company', '').strip()
        scale = request.GET.get('scale', '').strip()

        # 分页参数
        try:
            page = int(request.GET.get('page', 1))
            page_size = int(request.GET.get('page_size', 10))
        except ValueError:
            return JsonResponse({
                'success': False,
                'message': 'page 和 page_size 必须是整数',
                'data': None
            }, status=400)

        if page < 1:
            page = 1
        if page_size < 1:
            page_size = 10
        if page_size > 100:
            page_size = 100

        # 构建查询条件
        queryset = BossSpiderResults.objects.all()

        if name:
            queryset = queryset.filter(name__icontains=name)
        if company:
            queryset = queryset.filter(company__icontains=company)
        if scale:
            queryset = queryset.filter(scale__icontains=scale)

        # 获取总数
        total = queryset.count()

        # 分页
        start = (page - 1) * page_size
        end = start + page_size
        results = queryset.order_by('-created_at')[start:end]

        # 构造返回数据
        result_list = []
        for item in results:
            result_list.append({
                'id': item.id,
                'name': item.name,
                'link': item.link,
                'boss_name': item.boss_name,
                'boss_title': item.boss_title,
                'salary': item.salary,
                'skills': item.skills,
                'experience': item.experience,
                'degree': item.degree,
                'city': item.city,
                'area': item.area,
                'address': item.address,
                'company': item.company,
                'scale': item.scale,
                'welfare': item.welfare,
                'keyword': item.keyword,
                'task_id': item.task_id,
                'created_at': item.created_at.strftime('%Y-%m-%d %H:%M:%S') if item.created_at else None,
                'updated_at': item.updated_at.strftime('%Y-%m-%d %H:%M:%S') if item.updated_at else None,
            })

        return JsonResponse({
            'success': True,
            'message': '获取管理员数据成功',
            'data': {
                'list': result_list,
                'pagination': {
                    'page': page,
                    'page_size': page_size,
                    'total': total,
                    'total_pages': (total + page_size - 1) // page_size,
                }
            }
        })

    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'获取管理员数据失败: {str(e)}',
            'data': None
        }, status=500)


@csrf_exempt
@login_required_api
def get_job_detail_api(request, result_id):
    """
    API 接口：获取岗位详情（包括电话等）
    GET /spider/api/boss/detail/<result_id>/
    如果详情还未采集，会触发采集任务
    """
    try:
        if request.method != 'GET':
            return JsonResponse({
                'success': False,
                'message': '仅支持 GET 请求',
                'data': None
            }, status=405)

        # 获取或创建详情记录
        try:
            result = BossSpiderResults.objects.get(id=result_id)
        except BossSpiderResults.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': '岗位记录不存在',
                'data': None
            }, status=404)

        # 获取或创建详情
        detail, created = BossSpiderJobDetail.objects.get_or_create(result=result)

        # 如果还未采集或采集失败，返回当前状态
        if detail.fetch_status in ['pending', 'failed']:
            # 返回待采集状态，让前端知道需要等待
            return JsonResponse({
                'success': True,
                'message': '详情采集中，请稍后刷新',
                'data': {
                    'fetch_status': detail.fetch_status,
                    'company_phone': detail.company_phone,
                    'boss_phone': detail.boss_phone,
                    'company_contact': detail.company_contact,
                    'description': detail.description,
                    'fetch_error': detail.fetch_error,
                }
            })

        return JsonResponse({
            'success': True,
            'message': '获取详情成功',
            'data': {
                'fetch_status': detail.fetch_status,
                'company_phone': detail.company_phone,
                'boss_phone': detail.boss_phone,
                'company_contact': detail.company_contact,
                'description': detail.description,
                'fetch_error': detail.fetch_error,
            }
        })

    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'获取详情失败: {str(e)}',
            'data': None
        }, status=500)


@csrf_exempt
@admin_required_api
def batch_fetch_pending_details(request):
    """
    API 接口：批量获取待采集的详情参数（管理员使用）
    GET /spider/api/admin/pending-details?limit=100
    返回待采集的 security_id 和 lid，用于外部爬虫服务采集
    """
    try:
        if request.method != 'GET':
            return JsonResponse({
                'success': False,
                'message': '仅支持 GET 请求',
                'data': None
            }, status=405)

        limit = int(request.GET.get('limit', 100))

        # 获取所有还没有详情的岗位
        pending_results = BossSpiderResults.objects.filter(
            security_id__isnull=False,
            lid__isnull=False
        ).exclude(
            security_id='',
            lid=''
        ).exclude(
            job_detail__fetch_status='success'
        ).select_related('job_detail')[:limit]

        pending_list = []
        for result in pending_results:
            detail, _ = BossSpiderJobDetail.objects.get_or_create(result=result)
            pending_list.append({
                'result_id': result.id,
                'security_id': result.security_id,
                'lid': result.lid,
                'name': result.name,
                'company': result.company,
                'fetch_status': detail.fetch_status,
            })

        return JsonResponse({
            'success': True,
            'message': f'获取到 {len(pending_list)} 条待采集记录',
            'data': pending_list
        })

    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'获取待采集记录失败: {str(e)}',
            'data': None
        }, status=500)


@csrf_exempt
@admin_required_api
def update_job_detail_api(request):
    """
    API 接口：更新岗位详情（外部爬虫服务调用）
    POST /spider/api/admin/update-detail
    接收采集到的电话等信息，更新到数据库
    """
    try:
        if request.method != 'POST':
            return JsonResponse({
                'success': False,
                'message': '仅支持 POST 请求',
                'data': None
            }, status=405)

        data = json.loads(request.body)
        result_id = data.get('result_id')
        company_phone = data.get('company_phone')
        boss_phone = data.get('boss_phone')
        company_contact = data.get('company_contact')
        description = data.get('description')
        success = data.get('success', True)
        error = data.get('error', '')

        if not result_id:
            return JsonResponse({
                'success': False,
                'message': 'result_id 不能为空',
                'data': None
            }, status=400)

        try:
            result = BossSpiderResults.objects.get(id=result_id)
        except BossSpiderResults.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': '岗位记录不存在',
                'data': None
            }, status=404)

        detail, _ = BossSpiderJobDetail.objects.get_or_create(result=result)
        detail.fetch_status = 'success' if success else 'failed'
        detail.fetch_error = error if not success else ''

        if company_phone:
            detail.company_phone = company_phone
        if boss_phone:
            detail.boss_phone = boss_phone
        if company_contact:
            detail.company_contact = company_contact
        if description:
            detail.description = description

        detail.save()

        return JsonResponse({
            'success': True,
            'message': '更新详情成功',
            'data': {'result_id': result_id}
        })

    except json.JSONDecodeError:
        return JsonResponse({
            'success': False,
            'message': 'Invalid JSON format',
            'data': None
        }, status=400)
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'更新详情失败: {str(e)}',
            'data': None
        }, status=500)
