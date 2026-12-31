from django.db import models

from accounts.models import User
from organization.models import *


class TicketCategory(models.Model):
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    company_id = models.ForeignKey(Company,on_delete=models.PROTECT,related_name="tickets_category")


    class Meta:
        ordering = ['company_id', 'name']
        constraints = [models.UniqueConstraint(fields=['company_id', 'name'], name='unique_ticketcateogory_per_company')]


    def __str__(self):
        return f"{self.name} - {self.company_id}"



class Ticket(models.Model):
    class Priority(models.TextChoices):
        LOW = "LOW","Low"
        MEDIUM = "MEDIUM","Medium"
        HIGH = "HIGH","High"
        URGENT = "URGENT","Urgent"

    class Status(models.TextChoices):
        OPEN = "OPEN","Open"
        ASSIGNED = "ASSIGNED","Assigned"
        IN_PROGRESS = "IN_PROGRESS","In Progress"
        PENDING = "PENDING","Pending"
        RESOLVED = "RESOLVED","Resolved"
        CLOSED = "CLOSED","Closed"

    ticket_number = models.CharField(max_length=50)
    company_id = models.ForeignKey(Company,on_delete=models.PROTECT,related_name="company_tickets")
    customer_id = models.ForeignKey(User,on_delete=models.PROTECT,related_name="customer_tickets")
    department_id = models.ForeignKey(Department,on_delete=models.PROTECT,related_name="department_tickets",blank=True,null=True)
    category_id = models.ForeignKey(TicketCategory,on_delete=models.PROTECT,related_name="category_tickets")
    assigned_team_id =  models.ForeignKey(Team,on_delete=models.PROTECT,related_name="team_tickets",blank=True,null=True)
    assigned_agent_id =  models.ForeignKey(User,on_delete=models.PROTECT,related_name="assigned_tickets",blank=True,null=True)
    subject = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    priority = models.CharField(max_length=20, choices=Priority.choices,default=Priority.URGENT)
    status = models.CharField(max_length=20, choices=Status.choices,default=Status.OPEN)
    is_escalated = models.BooleanField(default=False, db_index=True)
    escalation_level = models.PositiveSmallIntegerField(default=0)
    escalation_reason = models.CharField(max_length=255, blank=True)
    escalated_at = models.DateTimeField(null=True, blank=True)
    escalated_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="escalated_tickets",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


    class Meta:
        ordering = ['company_id','department_id','assigned_team_id','assigned_agent_id','category_id','customer_id','ticket_number']
        constraints = [models.UniqueConstraint(fields=['company_id', 'ticket_number'], name='unique_ticket_number_per_company')]


    def __str__(self):
        return f"{self.ticket_number} - {self.company_id} - {self.department_id}"




class TicketAttachment(models.Model):
    ticket = models.ForeignKey(Ticket,on_delete=models.PROTECT,related_name="tkt_attachment")
    uploaded_by = models.ForeignKey(User,on_delete=models.PROTECT,related_name="tkt_user")
    file = models.FileField(upload_to="tickets/")
    filename = models.CharField(max_length=150)
    file_size = models.PositiveBigIntegerField(null=True,blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.ticket} - {self.uploaded_by}"


class TicketComment(models.Model):
    class Visibility(models.TextChoices):
        PUBLIC = "PUBLIC","Public"
        INTERNAL = "INTERNAL","Internal"

    ticket = models.ForeignKey(Ticket,on_delete=models.PROTECT,related_name="tkt_comment")
    user = models.ForeignKey(User,on_delete=models.PROTECT,related_name="user_comment")
    comment = models.TextField()
    visibility = models.CharField(max_length=20,choices=Visibility.choices,default=Visibility.PUBLIC)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.ticket} - {self.user}"


class Notification(models.Model):
    class Kind(models.TextChoices):
        CREATED = "CREATED", "Created"
        ASSIGNED = "ASSIGNED", "Assigned"
        COMMENTED = "COMMENTED", "Commented"
        STATUS_CHANGED = "STATUS_CHANGED", "Status Changed"
        ESCALATED = "ESCALATED", "Escalated"

    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, null=True, blank=True, related_name="notifications")
    title = models.CharField(max_length=150)
    message = models.CharField(max_length=255)
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.CREATED)
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.recipient} - {self.title}"
