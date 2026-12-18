from django.db import models
from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    pass


class Portfolio(models.Model):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE
    )
    name = models.CharField(max_length=100)