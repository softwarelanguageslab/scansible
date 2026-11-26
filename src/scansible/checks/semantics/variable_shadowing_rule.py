from __future__ import annotations

from typing import TYPE_CHECKING, final, override

from scansible.pdg.builder.semantics import EnvironmentType
from scansible.pdg.representation import Graph, Variable

from ..base import Finding
from .base import TraversalRule
from .utils import (
    DefinitionId,
    get_all_used_definitions,
    get_condition_used_definitions,
    get_def_expression,
    get_definition_id,
    get_register_used_definitions,
)

if TYPE_CHECKING:
    from collections.abc import Iterable


def _find_shadowing_pairs(
    var_nodes: Iterable[Variable],
) -> Iterable[tuple[Variable, Variable]]:
    """Return (shadowing, shadowed) pairs of definitions, each represented by its first value."""
    definitions: dict[DefinitionId, Variable] = {}
    for node in var_nodes:
        def_id = get_definition_id(node)
        current = definitions.get(def_id)
        if current is None or node.value_version < current.value_version:
            definitions[def_id] = node

    for (name, _), next_ in definitions.items():
        # Find the definition that was visible before this one, if any.
        # Not necessarily the one it's shadowed by, that depends on their precendence.
        if next_.prior_version is None:
            continue
        prior = definitions.get((name, next_.prior_version))
        if prior is None:
            # FIXME: Lazily-evaluated definitions only get a node when dereferenced, so
            # a definition that's shadowed before it's ever used is missed here, even
            # though that's the clearest case of unconditional shadowing.
            continue

        if prior.scope_level > next_.scope_level:
            yield prior, next_
        else:
            yield next_, prior


@final
class VariableShadowingRule(TraversalRule):
    """Find variable definitions that unconditionally shadow an earlier definition of the same variable.

    Of a pair of definitions of the same variable, whichever one actually takes precedence at runtime
    (the higher, or equal, scope level) is the one that shadows the other. This is flagged when it looks
    unintentional: the shadowing definition's initialiser and conditions never reference the shadowed one,
    and both are defined under unrelated conditions.
    """

    code = "SEM004"

    @override
    def detect(self, graph: Graph) -> list[Finding]:
        results: list[Finding] = []
        for shadowing, shadowed in _find_shadowing_pairs(graph.get_nodes(Variable)):
            results.extend(self._check(graph, shadowing, shadowed))
        return results

    def _check(
        self, graph: Graph, shadowing: Variable, shadowed: Variable
    ) -> Iterable[Finding]:
        if shadowed.scope_level == EnvironmentType.UNDEFINED.value:
            # Cannot shadow an undefined variable.
            return

        shadowed_id = get_definition_id(shadowed)
        shadowing_expr = get_def_expression(graph, shadowing)

        # If the shadowed definition is used in the shadowing one's initialiser, the
        # shadowing isn't unconditional.
        initialiser_uses: set[DefinitionId] = set()
        if shadowing_expr is not None:
            initialiser_uses = get_all_used_definitions(graph, shadowing_expr)
        elif shadowing.scope_level == EnvironmentType.SET_FACTS_REGISTERED.value:
            # For variables defined through register, we instead check all
            # variables used in the task evaluation
            initialiser_uses = get_register_used_definitions(graph, shadowing)
        if shadowed_id in initialiser_uses:
            return

        all_cond_uses_shadowed = get_condition_used_definitions(graph, shadowed)
        all_cond_uses_shadowing = get_condition_used_definitions(graph, shadowing)

        # Perhaps the shadowed definition shows up in the shadowing one's condition?
        if shadowed_id in all_cond_uses_shadowing:
            return

        # Last resort: If the shadowed definition is conditional, check whether they
        # use the same variables
        if all_cond_uses_shadowed & all_cond_uses_shadowing:
            return

        summary = f"Variable `{shadowing.name}@{shadowing.version}` unconditionally shadows a previous definition"
        explanation = (
            f"Neither its initialiser nor its conditions reference "
            f"`{shadowed.name}@{shadowed.version}`, and both are defined under unrelated conditions."
        )

        yield Finding(
            code=self.code,
            summary=summary,
            explanation=explanation,
            location=shadowing.location,
            hint_location=shadowed.location,
            hint_text="shadowed definition here",
        )
