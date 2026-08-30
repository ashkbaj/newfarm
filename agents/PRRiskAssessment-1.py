import os
from typing import List, Optional
from github import Github, GithubException
from pydantic import BaseModel, Field

from agno.agent import Agent
from agno.models.openai import OpenAIChat


# --- 1. Structured Output Schema ---
class RiskCategoryScore(BaseModel):
    category: str = Field(
        description="Category name (e.g., Security, Breaking Changes, Complexity, Test Coverage)"
    )
    score: int = Field(
        description="Risk score for this category from 0 (Safe) to 10 (Extreme Risk)"
    )
    rationale: str = Field(description="Explanation of findings for this category")


class PRRiskAssessment(BaseModel):
    overall_risk_score: int = Field(
        description="Aggregated risk score from 1 (Lowest) to 100 (Highest)"
    )
    risk_level: str = Field(
        description="LOW (1-30), MEDIUM (31-60), HIGH (61-80), CRITICAL (81-100)"
    )
    summary: str = Field(
        description="Concise synthesis of what changed and its blast radius"
    )
    category_breakdown: List[RiskCategoryScore]
    breaking_changes: List[str] = Field(
        description="Potential backwards-incompatible contract/schema changes"
    )
    security_flags: List[str] = Field(
        description="Exposed secrets, dangerous eval/exec, SQL injection, auth flaws"
    )
    recommended_actions: List[str] = Field(
        description="Immediate actions required before merging"
    )


# --- 2. GitHub Diff Fetcher Tool ---
def get_pr_changes(repo_name: str, pr_number: int) -> str:
    """Fetches metadata, file summary, and patch diffs for a specific pull request.

    Args:
        repo_name: The target repository formatted as 'owner/repo'.
        pr_number: Pull request integer ID.
    """
    token = os.getenv("GITHUB_TOKEN")
    gh = Github(token) if token else Github()

    try:
        repo = gh.get_repo(repo_name)
        pr = repo.get_pull(pr_number)

        summary_lines = [
            f"Repository: {repo_name}",
            f"PR #{pr_number}: {pr.title}",
            f"Author: {pr.user.login}",
            f"Stats: +{pr.additions} / -{pr.deletions} across {pr.changed_files} files",
            f"Description:\n{pr.body or 'No description provided.'}\n",
            "--- Changed Files & Patches ---",
        ]

        total_diff_chars = 0
        max_diff_chars = 45000  # Guardrail against token context blowouts on large diffs

        for file in pr.get_files():
            summary_lines.append(
                f"\nFile: {file.filename} (Status: {file.status}, +{file.additions}/-{file.deletions})"
            )
            if file.patch:
                if total_diff_chars + len(file.patch) > max_diff_chars:
                    remaining = max_diff_chars - total_diff_chars
                    summary_lines.append(file.patch[:remaining])
                    summary_lines.append(
                        "\n... [DIFF TRUNCATED: Payload exceeded context limit] ..."
                    )
                    break
                else:
                    summary_lines.append(file.patch)
                    total_diff_chars += len(file.patch)
            else:
                summary_lines.append("[Binary file or patch omitted]")

        return "\n".join(summary_lines)

    except GithubException as e:
        return f"GitHub API error: {e.data.get('message', str(e))}"
    except Exception as e:
        return f"Failed to fetch PR #{pr_number} from {repo_name}: {str(e)}"


# --- 3. PR Review & Scoring Agent ---
pr_risk_agent = Agent(
    name="PR Risk Evaluator",
    model=OpenAIChat(id="gpt-4o"),
    tools=[get_pr_changes],
    description=(
        "You are a Principal Staff Engineer and AppSec Architect specialized in CI/CD safety "
        "and automated PR risk assessment."
    ),
    instructions=[
        "Always use the `get_pr_changes` tool to inspect the pull request diff and metadata.",
        "Scrutinize the PR across four core pillars:",
        "  1. Security: Hardcoded credentials, vulnerable dependencies, unvalidated inputs, auth bypasses.",
        "  2. Blast Radius & Breaking Changes: Database migrations, public API signatures, config alterations.",
        "  3. Code Complexity: Cyclomatic density, massive additions without modularization, fragile refactors.",
        "  4. Test Coverage: Are critical business logic changes paired with accompanying unit/integration tests?",
        "Strictly return your analysis formatted according to the PRRiskAssessment schema.",
    ],
    response_model=PRRiskAssessment,
    structured_outputs=True,
    markdown=False,
)


# --- 4. Execution ---
if __name__ == "__main__":
    target_repo = "encode/httpx"
    target_pr = 2772

    print(f"Evaluating Risk for {target_repo} PR #{target_pr}...\n")
    response = pr_risk_agent.run(
        f"Fetch and evaluate the code changes and risk score for PR #{target_pr} on repository '{target_repo}'."
    )

    assessment: PRRiskAssessment = response.content

    print(f"Risk Score: {assessment.overall_risk_score}/100 [{assessment.risk_level}]")
    print(f"Summary: {assessment.summary}\n")

    print("Category Breakdown:")
    for cat in assessment.category_breakdown:
        print(f"  - {cat.category} ({cat.score}/10): {cat.rationale}")

    if assessment.security_flags:
        print("\nSecurity Concerns:")
        for flag in assessment.security_flags:
            print(f"  - {flag}")

    if assessment.breaking_changes:
        print("\nBreaking Changes:")
        for bc in assessment.breaking_changes:
            print(f"  - {bc}")

    print("\nRecommended Pre-Merge Actions:")
    for action in assessment.recommended_actions:
        print(f"  - {action}")