"""Skill graph operations.

The graph is a small DAG (tens of nodes), fully derived from the catalog
tables, so it is loaded once and cached in process. Every prerequisite
decision in the product - ordering, blockers, "what does this unlock" - is
answered here, deterministically.
"""

from __future__ import annotations

import logging
import re
import threading
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Callable, Iterable, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Skill, SkillPrerequisite, SkillRelation

logger = logging.getLogger(__name__)


@dataclass
class SkillNode:
    id: str
    name: str
    category: str
    description: str
    difficulty: int
    estimated_hours: float
    topics: list[str] = field(default_factory=list)
    aliases: list[str] = field(default_factory=list)


class SkillGraph:
    """An immutable view of the skill DAG with the queries the planner needs."""

    def __init__(
        self,
        nodes: dict[str, SkillNode],
        prerequisites: dict[str, list[str]],
        related: dict[str, list[str]],
    ) -> None:
        self.nodes = nodes
        self.prerequisites = prerequisites
        self.related = related
        self.dependents: dict[str, list[str]] = defaultdict(list)
        for skill_id, prereqs in prerequisites.items():
            for prereq in prereqs:
                self.dependents[prereq].append(skill_id)
        self._depth_cache: dict[str, int] = {}
        self._validate_acyclic()

    # -- construction ------------------------------------------------------

    @classmethod
    def from_db(cls, db: Session) -> "SkillGraph":
        nodes = {
            s.id: SkillNode(
                id=s.id,
                name=s.name,
                category=s.category,
                description=s.description,
                difficulty=s.difficulty,
                estimated_hours=s.estimated_hours,
                topics=list(s.assessment_topics or []),
                aliases=list(s.aliases or []),
            )
            for s in db.scalars(select(Skill)).all()
        }
        prerequisites: dict[str, list[str]] = {sid: [] for sid in nodes}
        for edge in db.scalars(select(SkillPrerequisite)).all():
            if edge.skill_id in prerequisites and edge.prerequisite_id in nodes:
                prerequisites[edge.skill_id].append(edge.prerequisite_id)
        related: dict[str, list[str]] = defaultdict(list)
        for edge in db.scalars(select(SkillRelation)).all():
            if edge.skill_id in nodes and edge.related_id in nodes:
                related[edge.skill_id].append(edge.related_id)
        return cls(nodes, prerequisites, dict(related))

    def _validate_acyclic(self) -> None:
        """A cycle in the prerequisite graph would make planning impossible."""
        order = self.topological_order(set(self.nodes))
        if len(order) != len(self.nodes):
            missing = set(self.nodes) - set(order)
            raise ValueError(f"Cycle detected in skill prerequisites involving: {sorted(missing)}")

    # -- queries -----------------------------------------------------------

    def __contains__(self, skill_id: str) -> bool:
        return skill_id in self.nodes

    def get(self, skill_id: str) -> SkillNode | None:
        return self.nodes.get(skill_id)

    def name(self, skill_id: str) -> str:
        node = self.nodes.get(skill_id)
        return node.name if node else skill_id

    def prereqs_of(self, skill_id: str) -> list[str]:
        return list(self.prerequisites.get(skill_id, []))

    def prerequisite_closure(self, skill_ids: Iterable[str], include_self: bool = True) -> set[str]:
        """Every skill transitively required by the given skills."""
        result: set[str] = set()
        stack = list(skill_ids)
        seen: set[str] = set()
        while stack:
            current = stack.pop()
            if current in seen or current not in self.nodes:
                continue
            seen.add(current)
            if include_self or current not in skill_ids:
                result.add(current)
            stack.extend(self.prerequisites.get(current, []))
        return result

    def unlocks(self, skill_id: str, within: set[str] | None = None) -> set[str]:
        """Skills that become reachable once `skill_id` is learned.

        Restricted to `within` (normally the goal's required skills) so the
        count reflects goal-relevant leverage rather than raw graph fan-out.
        """
        result: set[str] = set()
        stack = list(self.dependents.get(skill_id, []))
        while stack:
            current = stack.pop()
            if current in result:
                continue
            if within is not None and current not in within:
                # Still traverse through it - a non-goal skill can gate a goal skill.
                stack.extend(self.dependents.get(current, []))
                continue
            result.add(current)
            stack.extend(self.dependents.get(current, []))
        return result

    def depth(self, skill_id: str) -> int:
        """Longest prerequisite chain ending at this skill (0 for a root)."""
        if skill_id in self._depth_cache:
            return self._depth_cache[skill_id]
        prereqs = self.prerequisites.get(skill_id, [])
        value = 0 if not prereqs else 1 + max(self.depth(p) for p in prereqs)
        self._depth_cache[skill_id] = value
        return value

    def missing_prerequisites(
        self, skill_id: str, proficiency: dict[str, float], threshold: float = 45.0
    ) -> list[str]:
        """Direct prerequisites the learner has not yet reached `threshold` on."""
        return [
            p
            for p in self.prerequisites.get(skill_id, [])
            if proficiency.get(p, 0.0) < threshold
        ]

    def readiness(self, skill_id: str, proficiency: dict[str, float]) -> float:
        """0-1 score for how prepared the learner is to start this skill now."""
        prereqs = self.prerequisites.get(skill_id, [])
        if not prereqs:
            return 1.0
        # Each prerequisite contributes its proficiency relative to a 60 target.
        scores = [min(1.0, proficiency.get(p, 0.0) / 60.0) for p in prereqs]
        return sum(scores) / len(scores)

    def topological_order(
        self,
        subset: set[str],
        priority: Callable[[str], float] | None = None,
    ) -> list[str]:
        """Kahn's algorithm over `subset`, with a stable priority tie-break.

        Edges to skills outside `subset` are ignored, so the result is a valid
        ordering of exactly the skills the learner still needs.
        """
        subset = {s for s in subset if s in self.nodes}
        indegree = {s: 0 for s in subset}
        adjacency: dict[str, list[str]] = defaultdict(list)
        for skill_id in subset:
            for prereq in self.prerequisites.get(skill_id, []):
                if prereq in subset:
                    indegree[skill_id] += 1
                    adjacency[prereq].append(skill_id)

        def sort_key(sid: str) -> tuple:
            # Higher priority first, then shallower, then easier, then stable by id.
            p = priority(sid) if priority else 0.0
            return (-p, self.depth(sid), self.nodes[sid].difficulty, sid)

        ready = sorted([s for s in subset if indegree[s] == 0], key=sort_key)
        order: list[str] = []
        queue = deque(ready)
        while queue:
            # Re-sort the frontier each step so priority is respected as it grows.
            frontier = sorted(queue, key=sort_key)
            current = frontier[0]
            queue.remove(current)
            order.append(current)
            for nxt in adjacency.get(current, []):
                indegree[nxt] -= 1
                if indegree[nxt] == 0:
                    queue.append(nxt)
        return order

    def match_terms(self, terms: Sequence[str]) -> dict[str, str]:
        """Map free-text terms onto skill ids using names and aliases.

        Returns {skill_id: matched_phrase}, where the phrase is the catalog
        name or alias that matched - callers use it to locate the mention in
        the original text. Deterministic keyword matching; the LLM is only used
        to normalise phrasing before this runs.
        """
        matches: dict[str, str] = {}
        for raw in terms:
            term = raw.strip().lower()
            if not term:
                continue
            for node in self.nodes.values():
                if node.id in matches:
                    continue
                for candidate in [node.name.lower(), *(a.lower() for a in node.aliases)]:
                    # Whole-word matching (with an optional plural) so "RAG" is
                    # found in "LLMs, RAG or deployment" but not inside
                    # "fragile", and a comma list yields every skill in it.
                    if len(candidate) < 3:
                        continue
                    if re.search(rf"\b{re.escape(candidate)}s?\b", term):
                        matches[node.id] = candidate
                        break
        return matches


# ---------------------------------------------------------------------------
# Process-level cache. The catalog only changes at seed time.
# ---------------------------------------------------------------------------

_graph: SkillGraph | None = None
_lock = threading.Lock()


def get_skill_graph(db: Session) -> SkillGraph:
    global _graph
    if _graph is None:
        with _lock:
            if _graph is None:
                _graph = SkillGraph.from_db(db)
                logger.info("Skill graph loaded: %d skills", len(_graph.nodes))
    return _graph


def reset_skill_graph() -> None:
    """Invalidate the cache (used by the seeder and by tests)."""
    global _graph
    with _lock:
        _graph = None
