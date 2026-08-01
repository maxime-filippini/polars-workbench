from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import ClassVar


@dataclass(frozen=True)
class WorkflowDiagnostic:
    code: str
    message: str
    line: int
    column: int


class WorkflowAstError(Exception):
    code: ClassVar[str] = "PWB000"

    def __init__(self, node: ast.AST, detail: str | None = None) -> None:
        self.node = node
        self.detail = detail
        self.message = self.describe(node, detail)
        super().__init__(self.message)

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        raise NotImplementedError

    def diagnostic(self) -> WorkflowDiagnostic:
        return WorkflowDiagnostic(
            code=self.code,
            message=self.message,
            line=getattr(self.node, "lineno", 1),
            column=getattr(self.node, "col_offset", 0),
        )


type WorkflowAstErrorType = type[WorkflowAstError]


# PWB1xx: unsupported workflow structure


class InvalidAssignmentTargetError(WorkflowAstError):
    code = "PWB101"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        return "Workflow assignments require one name target"


class ContextReassignmentError(WorkflowAstError):
    code = "PWB102"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        return "The workflow context cannot be reassigned"


class OperationShadowingError(WorkflowAstError):
    code = "PWB103"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        name = node.id if isinstance(node, ast.Name) else "<unknown>"
        return f"Workflow value {name!r} would shadow an operation"


class InvalidAssignmentValueError(WorkflowAstError):
    code = "PWB104"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        return (
            "Assignments must contain an operation call or alias an earlier "
            "workflow value"
        )


class UnsupportedStatementError(WorkflowAstError):
    code = "PWB105"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        return f"{type(node).__name__} is not supported in workflow definitions"


# PWB2xx: unsupported operation calls and argument syntax


class IndirectOperationCallError(WorkflowAstError):
    code = "PWB201"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        return (
            "Operation calls must use a directly imported name; method and "
            "module attribute calls are not supported"
        )


class UnregisteredOperationError(WorkflowAstError):
    code = "PWB202"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        name = node.id if isinstance(node, ast.Name) else "<unknown>"
        return f"{name!r} is not a registered source, transform, or sink"


class StarredArgumentError(WorkflowAstError):
    code = "PWB203"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        return "Starred workflow arguments are not supported"


class ExpandedKeywordArgumentsError(WorkflowAstError):
    code = "PWB204"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        return "Expanded keyword arguments are not supported"


class NonJsonConstantError(WorkflowAstError):
    code = "PWB205"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        return "Only JSON-compatible constants are supported"


class ExpandedDictionaryError(WorkflowAstError):
    code = "PWB206"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        return "Expanded dictionaries are not supported"


class InvalidWorkflowArgumentError(WorkflowAstError):
    code = "PWB207"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        return (
            "Workflow arguments may only use earlier workflow values, context "
            "fields, and JSON-compatible literals or containers"
        )


# PWB3xx: unresolved workflow and context references


class UnknownWorkflowValueError(WorkflowAstError):
    code = "PWB301"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        name = node.id if isinstance(node, ast.Name) else "<unknown>"
        return f"Unknown workflow value {name!r}"


class IndirectContextAccessError(WorkflowAstError):
    code = "PWB302"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        return "Only direct context field access is supported"


class UnknownContextFieldError(WorkflowAstError):
    code = "PWB303"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        name = node.attr if isinstance(node, ast.Attribute) else "<unknown>"
        return f"Unknown context field {name!r}"


# PWB4xx: operation placement and graph-input failures


class SinkAssignmentError(WorkflowAstError):
    code = "PWB401"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        return "Sink calls cannot be assigned"


class NonSinkExpressionError(WorkflowAstError):
    code = "PWB402"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        return "Only sink calls may be used without assigning their result"


class SourceConsumesWorkflowValueError(WorkflowAstError):
    code = "PWB403"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        return "Source calls cannot consume workflow values"


class OperationMissingWorkflowValueError(WorkflowAstError):
    code = "PWB404"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        operation_kind = detail or "Operation"
        return f"{operation_kind} calls must consume a workflow value"


# PWB5xx: operation signature failures


class InvalidOperationArgumentsError(WorkflowAstError):
    code = "PWB501"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        return f"Invalid arguments for operation {detail or '<unknown>'}"


# PWB6xx: unsupported context conditions


class InvalidWorkflowConditionError(WorkflowAstError):
    code = "PWB601"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        return "Workflow conditions may only compare context fields with literals"


# PWB7xx: invalid workflow function definitions


class AsyncWorkflowError(WorkflowAstError):
    code = "PWB701"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        return "A workflow must be a synchronous function"


class InvalidWorkflowSignatureError(WorkflowAstError):
    code = "PWB702"

    @classmethod
    def describe(cls, node: ast.AST, detail: str | None) -> str:
        return "A workflow must take exactly one positional context parameter"


WORKFLOW_AST_FAILURES: tuple[WorkflowAstErrorType, ...] = (
    InvalidAssignmentTargetError,
    ContextReassignmentError,
    OperationShadowingError,
    InvalidAssignmentValueError,
    UnsupportedStatementError,
    IndirectOperationCallError,
    UnregisteredOperationError,
    StarredArgumentError,
    ExpandedKeywordArgumentsError,
    NonJsonConstantError,
    ExpandedDictionaryError,
    InvalidWorkflowArgumentError,
    UnknownWorkflowValueError,
    IndirectContextAccessError,
    UnknownContextFieldError,
    SinkAssignmentError,
    NonSinkExpressionError,
    SourceConsumesWorkflowValueError,
    OperationMissingWorkflowValueError,
    InvalidOperationArgumentsError,
    InvalidWorkflowConditionError,
    AsyncWorkflowError,
    InvalidWorkflowSignatureError,
)
