from django.utils import timezone
from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin

class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra):
        if not email:
            raise ValueError("Email required")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("is_active", True)
        extra.setdefault('role', User.Role.SUPER_ADMIN)

        if extra.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True")

        if extra.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True")

        return self.create_user(email, password, **extra)


class User(AbstractBaseUser,PermissionsMixin):
    class Role(models.TextChoices):
        SUPER_ADMIN = "SUPER_ADMIN","Super Admin"
        COMPANY_ADMIN = "COMPANY_ADMIN","Company Admin"
        MANAGER = "MANAGER","Manager"
        AGENT = "AGENT","Agent"
        CUSTOMER = "CUSTOMER","Customer"

    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=150,blank=False)
    last_name = models.CharField(max_length=150,blank=False)
    phone = models.CharField(max_length=10,unique=True)
    company = models.ForeignKey("organization.Company",on_delete=models.PROTECT, null=True,blank=True, related_name="users")
    department = models.ForeignKey("organization.Department",on_delete=models.PROTECT,null=True,blank=True,related_name="users")
    role = models.CharField(max_length=20, choices=Role.choices,default=Role.CUSTOMER)
    
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        ordering = ['email']

    def __str__(self):
        return self.email

    def get_full_name(self):
        return f'{self.first_name} {self.last_name}'.strip() or self.email

    def get_short_name(self):
        return self.first_name or self.email

    def get_role(self):
        return self.role