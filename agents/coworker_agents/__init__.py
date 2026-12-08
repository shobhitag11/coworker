"""Agent capabilities (README section 5.3). Each capability is a logical role
implemented behind the common ``BaseAgent`` contract."""

from .base import (
    AgentResult,
    AgentTool,
    BaseAgent,
    CallRecord,
    PromptTemplate,
    Recorder,
    ToolLoopResult,
    load_template,
    to_json,
)
from .business_analyst.agent import BusinessAnalystAgent
from .change_analyst.agent import ChangeAnalystAgent
from .delivery_lead.agent import DeliveryLeadAgent
from .discovery.agent import DiscoveryAgent
from .documentation.agent import DocumentationAgent
from .engineering.agent import EngineeringAgent
from .planner.agent import PlannerAgent
from .qa.agent import QaAgent
from .reviewer.agent import ReviewerAgent
from .solution_architect.agent import SolutionArchitectAgent
from .verifier.agent import VerifierAgent

__all__ = [
    "AgentResult",
    "AgentTool",
    "BaseAgent",
    "BusinessAnalystAgent",
    "CallRecord",
    "ChangeAnalystAgent",
    "DeliveryLeadAgent",
    "DiscoveryAgent",
    "DocumentationAgent",
    "EngineeringAgent",
    "PlannerAgent",
    "PromptTemplate",
    "QaAgent",
    "ReviewerAgent",
    "Recorder",
    "SolutionArchitectAgent",
    "VerifierAgent",
    "ToolLoopResult",
    "load_template",
    "to_json",
]
