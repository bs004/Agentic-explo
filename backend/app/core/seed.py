"""Seed pre-built workflow templates and example agents."""
from __future__ import annotations

import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.agent import Agent
from app.models.workflow import Workflow


async def seed_templates(db: AsyncSession):
    """Idempotently create template workflows if they don't exist."""
    result = await db.execute(select(Workflow).where(Workflow.is_template == True))  # noqa: E712
    if result.scalars().first():
        return  # Already seeded

    # ------------------------------------------------------------------ #
    # Template 1: Research & Report                                        #
    # ------------------------------------------------------------------ #
    researcher_id = str(uuid.uuid4())
    writer_id = str(uuid.uuid4())

    researcher = Agent(
        id=researcher_id,
        name="Researcher",
        role="researcher",
        system_prompt=(
            "You are an expert researcher. Given a topic or question, use the web_search tool "
            "to find relevant, accurate, and up-to-date information. "
            "Summarize your findings clearly with key facts and sources."
        ),
        provider="openai",
        model="gpt-4o-mini",
        tools=["web_search", "get_current_datetime"],
        memory_enabled=False,
    )

    writer = Agent(
        id=writer_id,
        name="Report Writer",
        role="writer",
        system_prompt=(
            "You are a professional technical writer. Given research findings, "
            "produce a well-structured, concise report with an executive summary, "
            "key findings, and a conclusion. Use markdown formatting."
        ),
        provider="openai",
        model="gpt-4o-mini",
        tools=[],
        memory_enabled=False,
    )

    research_workflow = Workflow(
        id=str(uuid.uuid4()),
        name="Research & Report",
        description="A researcher gathers web data, then a writer produces a polished report.",
        is_template=True,
        template_name="research_report",
        nodes=[
            {"id": "node_researcher", "agent_id": researcher_id,
             "position": {"x": 100, "y": 200}, "data": {"label": "Researcher"}},
            {"id": "node_writer", "agent_id": writer_id,
             "position": {"x": 450, "y": 200}, "data": {"label": "Report Writer"}},
        ],
        edges=[
            {"id": "e1", "source": "node_researcher", "target": "node_writer",
             "condition": "always", "label": ""},
        ],
    )

    # ------------------------------------------------------------------ #
    # Template 2: Customer Support Pipeline                                #
    # ------------------------------------------------------------------ #
    triage_id = str(uuid.uuid4())
    specialist_id = str(uuid.uuid4())
    qa_id = str(uuid.uuid4())

    triage_agent = Agent(
        id=triage_id,
        name="Support Triage",
        role="triage",
        system_prompt=(
            "You are a customer support triage agent. Classify the incoming support request "
            "into one of three categories: BILLING, TECHNICAL, or GENERAL. "
            "Respond with only the category name, then a brief one-sentence rationale."
        ),
        provider="openai",
        model="gpt-4o-mini",
        tools=[],
        memory_enabled=True,
    )

    specialist_agent = Agent(
        id=specialist_id,
        name="Support Specialist",
        role="specialist",
        system_prompt=(
            "You are an expert customer support specialist. "
            "Based on the triage result and the original customer message, "
            "provide a helpful, empathetic, and accurate response. "
            "If billing-related, focus on account and payment policies. "
            "If technical, provide step-by-step troubleshooting. "
            "If general, answer the question concisely."
        ),
        provider="openai",
        model="gpt-4o-mini",
        tools=["get_current_datetime"],
        memory_enabled=True,
    )

    qa_agent = Agent(
        id=qa_id,
        name="Quality Checker",
        role="qa",
        system_prompt=(
            "You are a quality assurance reviewer for customer support responses. "
            "Review the specialist's response for tone, accuracy, and completeness. "
            "If the response is good, reply with the final response. "
            "If it needs improvement, rewrite it to be clearer and more helpful."
        ),
        provider="openai",
        model="gpt-4o-mini",
        tools=[],
        memory_enabled=False,
    )

    support_workflow = Workflow(
        id=str(uuid.uuid4()),
        name="Customer Support Pipeline",
        description="Triage → Specialist → QA review — a 3-agent support workflow.",
        is_template=True,
        template_name="customer_support",
        nodes=[
            {"id": "node_triage", "agent_id": triage_id,
             "position": {"x": 50, "y": 200}, "data": {"label": "Support Triage"}},
            {"id": "node_specialist", "agent_id": specialist_id,
             "position": {"x": 350, "y": 200}, "data": {"label": "Support Specialist"}},
            {"id": "node_qa", "agent_id": qa_id,
             "position": {"x": 650, "y": 200}, "data": {"label": "Quality Checker"}},
        ],
        edges=[
            {"id": "e1", "source": "node_triage", "target": "node_specialist",
             "condition": "always", "label": ""},
            {"id": "e2", "source": "node_specialist", "target": "node_qa",
             "condition": "always", "label": ""},
        ],
    )

    for obj in [researcher, writer, triage_agent, specialist_agent, qa_agent,
                research_workflow, support_workflow]:
        db.add(obj)

    await db.commit()
