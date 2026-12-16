from django.db import IntegrityError, transaction
from rest_framework import serializers

from apps.organizations.models import Membership
from apps.tickets.models import Category
from apps.tickets.serializers import AssigneeField, CategoryField, CategorySummarySerializer, MemberSummarySerializer

from .models import CategoryAssignmentRule, OrganizationAutomationSettings

RULE_EXISTS = "This category already has an active assignment rule."


class AutomationSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrganizationAutomationSettings
        fields = (
            "is_enabled",
            "category_auto_assignment_enabled",
            "sla_enabled",
            "first_response_sla_minutes",
            "resolution_sla_minutes",
            "sla_escalation_enabled",
            "customer_reminders_enabled",
            "customer_waiting_reminder_minutes",
            "auto_close_enabled",
            "auto_close_resolved_after_days",
            "updated_at",
        )
        read_only_fields = ("updated_at",)

    def validate(self, attrs):
        first_response = attrs.get("first_response_sla_minutes", self.instance.first_response_sla_minutes)
        resolution = attrs.get("resolution_sla_minutes", self.instance.resolution_sla_minutes)
        if resolution < first_response:
            raise serializers.ValidationError(
                {"resolution_sla_minutes": ["Can't be shorter than the first-response target."]}
            )
        return attrs


class AssignmentRuleSerializer(serializers.ModelSerializer):
    category = CategorySummarySerializer(read_only=True)
    assignee = MemberSummarySerializer(read_only=True)

    class Meta:
        model = CategoryAssignmentRule
        fields = ("id", "category", "assignee", "is_active", "created_at", "updated_at")
        read_only_fields = fields


class AssignmentRuleWriteSerializer(serializers.ModelSerializer):
    """Category and assignee must be an active category and an active employee of the URL's organisation."""

    category = CategoryField(queryset=Category.objects.all(), help_text="ID of an active category.")
    assignee = AssigneeField(
        queryset=Membership.objects.all(), help_text="Membership ID of an active Company Admin or Support Agent."
    )

    class Meta:
        model = CategoryAssignmentRule
        fields = ("category", "assignee", "is_active")

    def validate(self, attrs):
        category = attrs.get("category", getattr(self.instance, "category", None))
        is_active = attrs.get("is_active", getattr(self.instance, "is_active", True))
        if is_active:
            others = CategoryAssignmentRule.objects.filter(category=category, is_active=True)
            if self.instance is not None:
                others = others.exclude(pk=self.instance.pk)
            if others.exists():
                raise serializers.ValidationError({"category": [RULE_EXISTS]})
        return attrs

    def save(self, **kwargs):
        # A simultaneous request can pass the check above too; the database's
        # one-active-rule-per-category constraint then rejects the second.
        try:
            with transaction.atomic():
                return super().save(**kwargs)
        except IntegrityError:
            raise serializers.ValidationError({"category": [RULE_EXISTS]}) from None
