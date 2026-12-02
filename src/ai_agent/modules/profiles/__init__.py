"""The candidate's profile: name, target role, industry, experience."""

from ai_agent.modules.profiles.models import Profile
from ai_agent.modules.profiles.router import ProfileServiceDep, router

__all__ = ["Profile", "ProfileServiceDep", "router"]
