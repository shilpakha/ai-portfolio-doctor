from django.http import JsonResponse


def health_check(request):
    return JsonResponse({
        "service": "portfolio-service",
        "status": "healthy",
        "message": "Django Portfolio Service is running"
    })