"""
Agents module for the Math Video Generation Pipeline.

Contains ADK agents for:
- Question analysis (vision)
- Solution planning
- Manim code generation
- Code review
"""

from agents.analyzer import analyzer_agent, ANALYZER_INSTRUCTION
from agents.planner import planner_agent, PLANNER_INSTRUCTION, AnimationPlan, StepPlan
from agents.coder import coder_agent, CODER_INSTRUCTION
from agents.reviewer import reviewer_agent, REVIEWER_INSTRUCTION

__all__ = [
    # Agents
    "analyzer_agent",
    "planner_agent",
    "coder_agent",
    "reviewer_agent",
    # Instructions (for reference)
    "ANALYZER_INSTRUCTION",
    "PLANNER_INSTRUCTION",
    "CODER_INSTRUCTION",
    "REVIEWER_INSTRUCTION",
    # Data models
    "AnimationPlan",
    "StepPlan",
]
