"""Griffe extension for the API reference: render the Sphinx roles of the docstrings.

mkdocstrings renders a docstring as Markdown, in which ``:class:`Codec``` would show its role as text. Each role
becomes a link to the object's entry when the site has one (a public name with a docstring), and plain code
otherwise. A ``::`` that introduces an indented example becomes a colon.

Enabled in mkdocs.yml (``extensions`` of the mkdocstrings Python handler).
"""

import re
from typing import Any, Union

import griffe

import bytestruct

ROLE = re.compile(r":(?:class|meth|func|attr|exc|mod|data|obj):`([^`]+)`")
LITERAL_BLOCK = re.compile(r"::(?=\n\n {4})")
Documented = Union[griffe.Object, griffe.Alias]


def _identifier(obj: griffe.Object, name: str) -> Union[str, None]:
    """The identifier of the entry that ``name`` (as written in ``obj``'s docstring) has on the site, if any."""
    if any(part.startswith("_") for part in name.split(".")):
        return None
    owner = obj if obj.is_class else obj.parent
    scopes: list[tuple[Documented, str]] = [(obj.package, "")]
    if owner is not None and owner.is_class:
        scopes.insert(0, (owner, f"{owner.name}."))
    for scope, prefix in scopes:
        qualified = prefix + name
        try:
            documented = bool(scope[name].docstring)
        except (KeyError, griffe.AliasResolutionError):  # not there, or an imported module (uuid.UUID)
            continue
        if documented and qualified.split(".")[0] in bytestruct.__all__:
            return f"bytestruct.{qualified}"
    return None


def _render(obj: griffe.Object) -> None:
    if obj.docstring:

        def link(match: "re.Match[str]") -> str:
            identifier = _identifier(obj, match[1])
            return f"[`{match[1]}`][{identifier}]" if identifier else f"`{match[1]}`"

        obj.docstring.value = LITERAL_BLOCK.sub(":", ROLE.sub(link, obj.docstring.value))
    for member in obj.members.values():
        if not member.is_alias:
            _render(member)  # pyright: ignore[reportArgumentType]


class SphinxRoles(griffe.Extension):
    def on_package(self, *, pkg: griffe.Module, **kwargs: Any) -> None:
        _render(pkg)
