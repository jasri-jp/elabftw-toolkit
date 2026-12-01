"""elabftw-toolkit: an unofficial toolkit for working with eLabFTW experiments and Resources from Python.

Start with ``elab = elabftw_toolkit.client("your-team-name")``.
"""

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _version

try:
    __version__ = _version("elabftw-toolkit")
except PackageNotFoundError:  # pragma: no cover
    __version__ = "0+unknown"


from .client import (
    client,
)
from .experiments import (
    make_experiment_title,
)
from .fields import (
    extra_field_units,
    extra_fields,
    metadata_of,
)
from .find import (
    AmbiguousError,
    DuplicateError,
    LinkResolutionError,
    NotFoundError,
    Ref,
)
from .plan import (
    Plan,
)
from .record import (
    ChangeRecord,
)
from .schema import (
    Schema,
    SchemaError,
    ValidationResult,
)

__all__ = [
    "__version__",
    "client",
    "make_experiment_title",
    "metadata_of",
    "extra_fields",
    "extra_field_units",
    "Schema",
    "SchemaError",
    "ValidationResult",
    "Plan",
    "ChangeRecord",
    "Ref",
    "LinkResolutionError",
    "NotFoundError",
    "AmbiguousError",
    "DuplicateError",
]
