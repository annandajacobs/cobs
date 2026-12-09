from .models import Category


def categories_for(user):
    return Category.objects.filter(user=user)
