"""Router HTTP do módulo providers. Cada slice pendura a própria rota nele com @router."""

from ninja import Router

router = Router(tags=["providers"])
