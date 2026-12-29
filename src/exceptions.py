"""Custom exceptions used across the analytics pipeline."""


class DataValidationError(ValueError):
    """Raised when input data or user-supplied filters fail validation."""


class EmptyDataError(DataValidationError):
    """Raised when a filter or cleaning step leaves no rows to analyse."""
