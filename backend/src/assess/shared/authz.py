"""Authorisation (ADR-04, section 10.2).

The Cerbos policy files in ``policies/`` are the executable form of the permission
matrix in section 3.1. In production the API asks a Cerbos PDP (``CERBOS_URL``). For
local development and tests, :class:`LocalPolicyEngine` evaluates the *same* YAML files
with a small, safe evaluator for the CEL subset the policies use, so the policies are
exercised by every test. Absence of a matching ALLOW rule means deny; any matching DENY
rule wins.
"""
from __future__ import annotations

import ast
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import httpx
import structlog
import yaml

from assess.settings import get_settings
from assess.shared import errors
from assess.shared.auth import Principal

log = structlog.get_logger("assess.authz")

POLICY_DIR = Path(__file__).resolve().parents[3] / "policies"


@dataclass(frozen=True)
class Decision:
    allowed: bool
    rule: str


class PolicyDecisionPoint(Protocol):
    async def check(
        self, principal: Principal, kind: str, action: str, resource_id: str, attrs: dict[str, Any],
        aux: dict[str, Any] | None = None,
    ) -> Decision: ...


# --- Safe CEL-subset evaluator ------------------------------------------------------------
_ALLOWED_NODES = (
    ast.Expression, ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not, ast.Compare, ast.Eq, ast.NotEq,
    ast.Gt, ast.GtE, ast.Lt, ast.LtE, ast.In, ast.NotIn, ast.Name, ast.Load, ast.Subscript, ast.Constant,
    ast.List, ast.Tuple,
)
_SUBS = [
    (re.compile(r"request\.resource\.attr\.(\w+)"), r'R["\1"]'),
    (re.compile(r"request\.resource\.id\b"), "RID"),
    (re.compile(r"request\.principal\.attr\.(\w+)"), r'PA["\1"]'),
    (re.compile(r"request\.principal\.id\b"), "PID"),
    (re.compile(r"request\.principal\.roles\b"), "PROLES"),
    (re.compile(r"request\.aux_data\.jwt\.(\w+)"), r'J["\1"]'),
    (re.compile(r"&&"), " and "),
    (re.compile(r"\|\|"), " or "),
    (re.compile(r"!(?!=)"), " not "),
    (re.compile(r"\btrue\b"), "True"),
    (re.compile(r"\bfalse\b"), "False"),
    (re.compile(r"\bnull\b"), "None"),
]


class _Missing(dict[str, Any]):
    def __missing__(self, key: str) -> None:
        return None


def compile_expr(expr: str) -> Any:
    py = expr
    for pattern, repl in _SUBS:
        py = pattern.sub(repl, py)
    tree = ast.parse(py.strip(), mode="eval")
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED_NODES):
            raise ValueError(f"Unsupported construct {type(node).__name__} in policy expression: {expr}")
        if isinstance(node, ast.Name) and node.id not in {"R", "RID", "PA", "PID", "PROLES", "J"}:
            raise ValueError(f"Unknown name {node.id} in policy expression: {expr}")
    return compile(tree, "<policy>", "eval")


def _eval(code: Any, env: dict[str, Any]) -> bool:
    try:
        return bool(eval(code, {"__builtins__": {}}, env))  # noqa: S307 - AST whitelisted above
    except (TypeError, KeyError):
        return False


@dataclass
class _Rule:
    name: str
    actions: set[str]
    effect: str
    roles: set[str]
    condition: Any  # compiled tree: ("expr", code) | ("all"|"any"|"none", [..])


def _compile_condition(cond: dict[str, Any] | None) -> Any:
    if not cond:
        return None
    match = cond["match"]

    def walk(m: dict[str, Any]) -> Any:
        if "expr" in m:
            return ("expr", compile_expr(m["expr"]))
        for op in ("all", "any", "none"):
            if op in m:
                return (op, [walk(x) for x in m[op]["of"]])
        raise ValueError(f"Unsupported condition {m}")

    return walk(match)


def _check_condition(c: Any, env: dict[str, Any]) -> bool:
    if c is None:
        return True
    op, body = c
    if op == "expr":
        return _eval(body, env)
    results = (_check_condition(x, env) for x in body)
    if op == "all":
        return all(results)
    if op == "any":
        return any(results)
    return not any(results)


class LocalPolicyEngine:
    def __init__(self, policy_dir: Path = POLICY_DIR) -> None:
        self.policies: dict[str, list[_Rule]] = {}
        for path in sorted(policy_dir.glob("*.yaml")):
            doc = yaml.safe_load(path.read_text(encoding="utf-8"))
            rp = doc.get("resourcePolicy")
            if not rp:
                continue
            rules = []
            for i, r in enumerate(rp.get("rules", [])):
                rules.append(_Rule(
                    name=r.get("name", f"{path.stem}#{i}"),
                    actions=set(r["actions"]),
                    effect=r["effect"],
                    roles=set(r.get("roles", [])),
                    condition=_compile_condition(r.get("condition")),
                ))
            self.policies[rp["resource"]] = rules

    async def check(
        self, principal: Principal, kind: str, action: str, resource_id: str, attrs: dict[str, Any],
        aux: dict[str, Any] | None = None,
    ) -> Decision:
        rules = self.policies.get(kind)
        if rules is None:
            return Decision(False, "no-policy")
        env = {
            "R": _Missing(_jsonable(attrs)), "RID": resource_id, "PA": _Missing(principal.cerbos_attrs()),
            "PID": str(principal.id), "PROLES": sorted(principal.roles), "J": _Missing(aux or {}),
        }
        allow_rule: str | None = None
        for rule in rules:
            if not (action in rule.actions or "*" in rule.actions):
                continue
            if not (principal.roles & rule.roles or "*" in rule.roles):
                continue
            if not _check_condition(rule.condition, env):
                continue
            if rule.effect == "EFFECT_DENY":
                return Decision(False, rule.name)
            allow_rule = allow_rule or rule.name
        return Decision(allow_rule is not None, allow_rule or "default-deny")


def _jsonable(v: Any) -> Any:
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, dict):
        return {k: _jsonable(x) for k, x in v.items()}
    if isinstance(v, list | tuple | set):
        return [_jsonable(x) for x in v]
    return v


class CerbosPDP:
    """Adapter for a Cerbos policy decision point (HTTP API)."""

    def __init__(self, base_url: str) -> None:
        self.client = httpx.AsyncClient(base_url=base_url, timeout=httpx.Timeout(3.0))

    async def check(
        self, principal: Principal, kind: str, action: str, resource_id: str, attrs: dict[str, Any],
        aux: dict[str, Any] | None = None,
    ) -> Decision:
        body = {
            "requestId": principal.request_id or "",
            "principal": {"id": str(principal.id), "roles": sorted(principal.roles), "attr": principal.cerbos_attrs()},
            "resources": [{"actions": [action],
                           "resource": {"kind": kind, "id": resource_id, "attr": _jsonable(attrs)}}],
            "auxData": {"jwt": aux or {}} if aux else None,
        }
        try:
            r = await self.client.post("/api/check/resources", json=body)
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise errors.upstream_unavailable("Authorisation service unavailable") from e
        result = r.json()["results"][0]
        effect = result["actions"][action]
        rule = result.get("meta", {}).get("actions", {}).get(action, {}).get("matchedPolicy", "")
        return Decision(effect == "EFFECT_ALLOW", rule)


_pdp: PolicyDecisionPoint | None = None


def get_pdp() -> PolicyDecisionPoint:
    global _pdp
    if _pdp is None:
        url = get_settings().cerbos_url
        _pdp = CerbosPDP(url) if url else LocalPolicyEngine()
    return _pdp


async def authorize(
    principal: Principal, kind: str, action: str, resource_id: Any = "*", attrs: dict[str, Any] | None = None,
    aux: dict[str, Any] | None = None, *, hide_existence: bool = False,
) -> None:
    """Raise FORBIDDEN (or NOT_FOUND when ``hide_existence``) unless policy allows."""
    if principal.kind == "system":
        return
    decision = await get_pdp().check(principal, kind, action, str(resource_id), attrs or {}, aux)
    log.info("authz.decision", kind=kind, action=action, resource_id=str(resource_id),
             allowed=decision.allowed, rule=decision.rule, principal=str(principal.id),
             request_id=principal.request_id)
    if not decision.allowed:
        if hide_existence:
            raise errors.not_found("We could not find that record.")
        raise errors.forbidden("You do not have access to this action.",
                               resource_kind=kind, resource_id=str(resource_id), action=action)


async def allowed(principal: Principal, kind: str, action: str, resource_id: Any = "*",
                  attrs: dict[str, Any] | None = None, aux: dict[str, Any] | None = None) -> bool:
    if principal.kind == "system":
        return True
    return (await get_pdp().check(principal, kind, action, str(resource_id), attrs or {}, aux)).allowed
