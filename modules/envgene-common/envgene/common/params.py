"""Parsing of pipeline parameter values."""

from envgene.common.logging import logger


def split_multi_value_param(param: str)-> list[str]:

    if not param:
        return []

    param = param.strip()
    if not param:
        return []

    has_comma = ',' in param
    has_semicolon = ';' in param
    has_space = ' ' in param
    has_newline = '\n' in param
    has_literal_newline = '\\n' in param

    delimiter_count = sum([has_comma, has_semicolon, has_space, has_newline, has_literal_newline])

    if delimiter_count > 1:
        raise ValueError(
            "Invalid input: use only ONE delimiter type (comma, semicolon, space, or newline)"
        )

    if has_comma:
        logger.info(f"env names {param} has comma as delimiter. splitting it")
        parts = param.split(',')
    elif has_semicolon:
        logger.info(f"env names {param} has semicolon as delimiter. splitting it")
        parts = param.split(';')
    elif has_space:
        logger.info(f"env names {param} has space as delimiter. splitting it")
        parts = param.split()
    elif has_newline:
        logger.info(f"env names {param} has newline as delimiter. splitting it")
        parts = param.splitlines()
    elif has_literal_newline:
        logger.debug(f"env names {param} has literal newline as delimiter. splitting it")
        parts = param.split('\\n')
    else:
        return [param]

    return [p.strip() for p in parts if p.strip()]

