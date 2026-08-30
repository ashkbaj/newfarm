import os
from typing import List, Optional
from pydantic import BaseModel, Field

from agno.agent import Agent
from agno.models.openai import OpenAIChat
from agno.tools.github import GithubTools


# 1. Define Structured Output Schema
class RiskFactor(BaseModel):
    category: str = Field(
        ...,
        description="Category: Security, Breaking Change, Complexity, Test Coverage, or Infrastructure",
    )
    severity: str = Field(..., description="Low, Medium, High, or Critical")
    description: str = Field(..., description="Specific finding from the diff")
    file_path: Optional[str] = Field(
        None, description="Impacted file path, if applicable"
    )


class PRRiskEvaluation(BaseModel):
    pr_number: int
    repository: str
    risk_score: int = Field(
        ...,
        ge=0,
        le=100,
        description="Overall risk score from 0 (Safe) to 100 (Critical Risk)",
    )
    risk_level: str = Field(
        ..., description="Risk tier: LOW (0-30), MEDIUM (31-60), HIGH (61-85), CRITICAL (86-100)"
    )
    summary: str = Field(
        ..., description="Executive summary of the PR impact and purpose"
    )
    blast_radius: str = Field(
        ..., description="Assessment of affected systems, APIs, or downstream services"
    )
    risk_factors: List[RiskFactor] = Field(
        ..., description="Itemized list of detected risks"
    )
    test_coverage_assessment: str = Field(
        ..., description="Analysis of whether changes are sufficiently tested"
    )
    recommendations: List[str] = Field(
        ..., description="Actionable checklist before merging"
    )


# 2. Configure the Agno Agent
github_tools = GithubTools(
    access_token=os.getenv("GITHUB_ACCESS_TOKEN"),
    include_tools=[
        "get_pull_request",
        "get_pull_request_changes",
        "get_pull_request_with_details",
    ],
)

pr_evaluator_agent = Agent(
    name="PR Risk Evaluator",
    model=OpenAIChat(id="gpt-4o"),
    tools=[github_tools],
    response_model=PRRiskEvaluation,
    instructions=[
        "You are an expert Principal Security & Infrastructure Engineer evaluating GitHub Pull Requests.",
        "Your job is to fetch the PR metadata and code diffs, then score the deployment and stability risk (0 to 100).",
        "Follow this scoring baseline rubric:",
        " - Base Score: 10 points for standard bugfixes/features.",
        " - High-Risk Areas (+20-30 points each): Auth/AuthZ modifications, DB schema migrations, crypto/payment logic, CI/CD pipeline changes.",
        " - Breaking Changes (+20 points): Modified public API contracts, protobuf/GraphQL schema breaking changes, altered method signatures.",
        " - Blast Radius (+15-25 points): Changes in core shared utilities, global config files, or monolith entrypoints.",
        " - Missing Tests (+15-25 points): Large diff with 0 unit/integration tests included.",
        " - Safe Reductions (-10 points): Comprehensive automated test suites added, docs-only, or strictly non-runtime changes.",
        "Ensure all findings reference actual files and line modifications from the diff.",
    ],
    markdown=True,
)


# 3. Execution Helper
def evaluate_pr(repo: str, pr_number: int):
    prompt = (
        f"Analyze Pull Request #{pr_number} in the repository '{repo}'. "
        f"Fetch its metadata and diff changes, evaluate the code, and compute the risk score."
    )

    response = pr_evaluator_agent.run(prompt)
    evaluation: PRRiskEvaluation = response.content

    print(f"\n================ PR #{evaluation.pr_number} Risk Report ================")
    print(f"Repository:   {evaluation.repository}")
    print(f"Risk Score:   {evaluation.risk_score}/100 [{evaluation.risk_level}]")
    print(f"Summary:      {evaluation.summary}")
    print(f"Blast Radius: {evaluation.blast_radius}")
    print(f"Tests:        {evaluation.test_coverage_assessment}")

    print("\n[Identified Risk Factors]")
    for factor in evaluation.risk_factors:
        file_info = f" ({factor.file_path})" if factor.file_path else ""
        print(f" - [{factor.severity.upper()}] {factor.category}: {factor.description}{file_info}")

    print("\n[Pre-Merge Recommendations]")
    for rec in evaluation.recommendations:
        print(f" - {rec}")

    return evaluation


if __name__ == "__main__":
    # Example usage:
    REPO_NAME = "ashkbaj/gitops_e2e"
    PR_NUMBER = 123

    evaluate_pr(repo=REPO_NAME, pr_number=PR_NUMBER)