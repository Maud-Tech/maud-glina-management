"""Router HTTP do módulo accounts. Cada slice pendura a própria rota nele com @router."""

from ninja import Router

router = Router(tags=["accounts"])
