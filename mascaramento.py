"""Helpers para ocultar dados pessoais em mensagens do bot."""
import re


def mascarar_nome(nome: str | None) -> str:
    """Mostra o primeiro nome e apenas as iniciais dos demais nomes."""
    if nome is None:
        return "Não informado"
    texto = str(nome).strip()
    if texto.lower() in {"", "none", "não informado", "nao informado", "aguardando consulta"}:
        return "Não informado"

    partes = texto.split()
    if len(partes) == 1:
        primeiro = partes[0]
        return f"{primeiro[0].upper()}***"

    primeiro = partes[0]
    iniciais = " ".join(f"{parte[0].upper()}." for parte in partes[1:] if parte)
    return f"{primeiro} {iniciais}" if iniciais else primeiro


def mascarar_cartao_sus(numero: str | int | None) -> str:
    """Preserva poucos dígitos do Cartão SUS e mascara o restante."""
    if numero is None:
        return "Não informado"
    digitos = re.sub(r"\D", "", str(numero))
    if not digitos:
        return "Não informado"
    if len(digitos) <= 3:
        return "*" * len(digitos)
    if len(digitos) <= 6:
        return "*" * (len(digitos) - 2) + digitos[-2:]
    return digitos[:3] + "*" * (len(digitos) - 6) + digitos[-3:]
