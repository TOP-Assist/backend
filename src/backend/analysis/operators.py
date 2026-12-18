# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

"""
Loading of the operator definitions, which ship in the separate (but by
default installed) `top-assist-operators` package. See
packages/top-assist-operators.
"""

import logging
from importlib.metadata import version

from pydantic import TypeAdapter

from backend.analysis.schemas import OperatorDescription

logger = logging.getLogger(__name__)

_OPERATORS_PACKAGE = "operators"


def load_operator_descriptions() -> list[OperatorDescription]:
    """
    Load the operators from the `top-assist-operators` package.

    Returns an empty list if the package is not installed, which disables
    operator analysis. A package that is installed but broken, or whose data
    does not match `OperatorDescription`, fails loudly instead.
    """
    try:
        from operators import load_operators
    except ModuleNotFoundError as exc:
        # Only a missing package disables operators; a failing import inside
        # an installed package (though there should be none) should still crash
        # startup.
        if exc.name != _OPERATORS_PACKAGE:
            raise
        logger.warning(
            "Package %r is not installed; operator analysis is disabled.",
            _OPERATORS_PACKAGE,
        )
        return []

    # The package guarantees unique operator names, which serve as ids.
    operators = TypeAdapter(list[OperatorDescription]).validate_python(
        [{**record, "id": record["operator"]} for record in load_operators()]
    )

    if operators:
        logger.info(
            "Loaded %d operators from %s %s.",
            len(operators),
            _OPERATORS_PACKAGE,
            version(_OPERATORS_PACKAGE),
        )
    else:
        logger.warning(
            "Package %r contains no operators; operator analysis is disabled.",
            _OPERATORS_PACKAGE,
        )

    return operators
