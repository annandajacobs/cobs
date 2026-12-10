from django.shortcuts import get_object_or_404
from rest_framework import generics

from . import selectors, services
from .models import Goal, GoalContribution
from .serializers import GoalContributionSerializer, GoalSerializer


class GoalQuerysetMixin:
    serializer_class = GoalSerializer
    filterset_fields = ["status"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # geração do schema
            return Goal.objects.none()
        return selectors.goals_for(self.request.user)


class GoalListCreateView(GoalQuerysetMixin, generics.ListCreateAPIView):
    pagination_class = None

    def perform_create(self, serializer):
        goal = serializer.save(user=self.request.user)
        serializer.instance = self.get_queryset().get(pk=goal.pk)


class GoalDetailView(GoalQuerysetMixin, generics.RetrieveUpdateDestroyAPIView):
    def perform_update(self, serializer):
        goal = serializer.save()
        serializer.instance = self.get_queryset().get(pk=goal.pk)

    def perform_destroy(self, instance):
        services.delete_goal(goal=instance)


class GoalChildMixin:
    serializer_class = GoalContributionSerializer

    def goal(self):
        return get_object_or_404(
            Goal, pk=self.kwargs["goal_pk"], user=self.request.user
        )

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return GoalContribution.objects.none()
        return selectors.contributions_for(self.goal())


class ContributionListCreateView(GoalChildMixin, generics.ListCreateAPIView):
    """Histórico de aportes e resgates da meta."""

    def perform_create(self, serializer):
        serializer.save(goal=self.goal())


class ContributionDetailView(GoalChildMixin, generics.RetrieveDestroyAPIView):
    def perform_destroy(self, instance):
        services.delete_contribution(contribution=instance)
