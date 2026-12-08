"""Onde cada papel de prestador é gravado (ADR 0014). Sem Django, sem banco.

A tela "Prestadores e custos" mostra todos os papéis juntos; quem decide onde gravar é esta regra:

- seguradora: campo da apólice (`products`);
- securitizadora, gestora de recursos e estruturadora: vínculo da apólice, um prestador por
  papel (vagas fixas);
- administradora: vínculo da apólice (papel antigo, mostrado só quando existe);
- custodiante e corretora: campos da conta. A conta não recebe vínculo.
"""

from maud.shared.errors import DomainError

SECURITIZER = "SECURITIZER"
ASSET_MANAGER = "ASSET_MANAGER"
STRUCTURER = "STRUCTURER"
ADMINISTRATOR = "ADMINISTRATOR"

POLICY_SLOTS = (SECURITIZER, ASSET_MANAGER, STRUCTURER)
POLICY_LINK_ROLES = frozenset({*POLICY_SLOTS, ADMINISTRATOR})


def check_link_place(role: str) -> None:
    """Recusa vínculo de papel que não vai para a apólice."""
    if role not in POLICY_LINK_ROLES:
        raise DomainError(
            "Este papel é informado no cadastro da apólice ou da conta, não por vínculo.",
            code="provider_role_wrong_place",
        )
