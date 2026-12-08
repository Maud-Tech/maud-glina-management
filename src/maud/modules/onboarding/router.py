"""Router HTTP do módulo onboarding. Cada slice pendura a própria rota nele com @router."""

from ninja import Router

router = Router(tags=["onboarding"])
