"""Erros do núcleo. As mensagens são escritas para o agente (em inglês) e devem
dizer o que deu errado e como corrigir a chamada."""


class NetdiagError(Exception):
    """Base de todos os erros esperados do netdiag."""


class InvalidInputError(NetdiagError, ValueError):
    """Parâmetro com formato ou valor inválido (nenhum acesso à rede foi feito)."""


class BlockedDestinationError(NetdiagError):
    """Destino recusado pela política de segurança (endereço não público)."""


class BlockedPortError(NetdiagError):
    """Porta TCP fora da allowlist configurada em NETDIAG_TCP_PORTS."""


class ResolutionError(NetdiagError):
    """Falha ao resolver um nome no DNS."""


class ProbeError(NetdiagError):
    """Falha ao executar a sonda (ping/HTTP): timeout, binário ausente, conexão etc."""
