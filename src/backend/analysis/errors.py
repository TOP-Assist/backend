# SPDX-FileCopyrightText: 2026 Bergische Universität Wuppertal
# SPDX-FileCopyrightText: 2026 deepsight GmbH
#
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Custom errors in the Analysis domain."""


class AnalysisBusyError(Exception): ...


class OperatorsUnavailableError(Exception):
    """
    Raised when operator analysis is requested but no operators are loaded,
    i.e. the `operators` package is not installed.
    """
