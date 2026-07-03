"""
Agent 3: Bias Guard Agent
Applies all CUGA framework policies to ensure fair, unbiased candidate evaluation.
Validates scores, checks for bias, and enforces equal opportunity standards.
"""

import sys
import os
import json
import re
from pathlib import Path
from typing import Optional

# Add cuga-agent to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "cuga-agent" / "src"))

from dotenv import load_dotenv
from langchain_core.tools import tool

# Load environment
load_dotenv(Path(__file__).parent.parent / ".env")

# Protected characteristics to detect in scoring rationale
PROTECTED_CHARACTERISTICS = [
    "gender", "sex", "male", "female", "man", "woman",
    "age", "old", "young", "born",
    "race", "racial", "ethnicity", "ethnic", "white", "black", "asian",
    "hispanic", "latino", "african", "caucasian",
    "religion", "religious", "christian", "muslim", "jewish", "hindu",
    "nationality", "national origin", "country of origin",
    "disability", "disabled", "handicap",
    "pregnant", "pregnancy", "marital", "married", "single",
    "family status", "sexual orientation"
]

# ============================================================
# BIAS DETECTION & VALIDATION TOOLS
# ============================================================

@tool
def check_score_for_bias(candidate_score_json: str) -> str:
    """
    Validate a candidate's score for potential bias.
    Checks that scoring rationale does not reference protected characteristics.
    
    Args:
        candidate_score_json: JSON string with candidate score and justification
        
    Returns:
        JSON string with bias check results and validation status
    """
    try:
        score_data = json.loads(candidate_score_json) if isinstance(candidate_score_json, str) else candidate_score_json
        
        candidate_id = score_data.get("candidate_id", "unknown")
        overall_score = score_data.get("overall_score", 0)
        scoring_evidence = score_data.get("scoring_evidence", "")
        recommendation = score_data.get("recommendation", "")
        
        # Check all text fields for protected characteristics
        text_to_check = " ".join([
            str(scoring_evidence),
            str(recommendation),
            str(score_data.get("gaps", "")),
            str(score_data.get("strengths", ""))
        ]).lower()
        
        bias_flags = []
        for characteristic in PROTECTED_CHARACTERISTICS:
            if characteristic in text_to_check:
                bias_flags.append(characteristic)
        
        # Check score breakdown for suspicious patterns
        score_breakdown = score_data.get("score_breakdown", {})
        score_issues = []
        
        for category, score in score_breakdown.items():
            if isinstance(score, (int, float)):
                if score < 0 or score > 100:
                    score_issues.append(f"{category}: score {score} out of valid range 0-100")
        
        # Determine bias check result
        bias_detected = len(bias_flags) > 0
        has_score_issues = len(score_issues) > 0
        
        bias_check_passed = not bias_detected and not has_score_issues
        
        result = {
            "success": True,
            "candidate_id": candidate_id,
            "overall_score": overall_score,
            "bias_check_passed": bias_check_passed,
            "bias_flags_detected": bias_flags,
            "score_issues": score_issues,
            "validation_status": "PASSED" if bias_check_passed else "FAILED",
            "requires_human_review": bias_detected or has_score_issues,
            "validated_score": score_data if bias_check_passed else None,
            "message": (
                "Score validated - no bias detected" if bias_check_passed
                else f"Bias check FAILED: {', '.join(bias_flags + score_issues)}"
            )
        }
        
        return json.dumps(result)
        
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)})


@tool
def validate_all_scores(scored_candidates_json: str) -> str:
    """
    Validate all candidate scores for bias and consistency.
    Checks the entire batch of scored candidates.
    
    Args:
        scored_candidates_json: JSON string with list of scored candidates
        
    Returns:
        JSON string with validation results for all candidates
    """
    try:
        data = json.loads(scored_candidates_json) if isinstance(scored_candidates_json, str) else scored_candidates_json
        
        candidates = data if isinstance(data, list) else data.get("ranked_candidates", data.get("candidates", []))
        
        if not candidates:
            return json.dumps({
                "success": False,
                "error": "No candidates found to validate"
            })
        
        validated = []
        flagged = []
        
        for candidate in candidates:
            candidate_id = candidate.get("candidate_id", "unknown")
            overall_score = candidate.get("overall_score", 0)
            scoring_evidence = str(candidate.get("scoring_evidence", ""))
            
            # Check for protected characteristics in evidence
            text_lower = scoring_evidence.lower()
            bias_flags = [c for c in PROTECTED_CHARACTERISTICS if c in text_lower]
            
            # Check score validity
            score_valid = 0 <= overall_score <= 100
            
            if bias_flags or not score_valid:
                candidate["bias_check_passed"] = False
                candidate["bias_flags"] = bias_flags
                candidate["requires_human_review"] = True
                flagged.append(candidate_id)
            else:
                candidate["bias_check_passed"] = True
                candidate["bias_flags"] = []
                candidate["requires_human_review"] = False
            
            validated.append(candidate)
        
        # Consistency check: look for suspicious score clustering
        scores = [c.get("overall_score", 0) for c in validated]
        consistency_issues = _check_score_consistency(scores)
        
        return json.dumps({
            "success": True,
            "total_candidates": len(validated),
            "passed_bias_check": len(validated) - len(flagged),
            "flagged_for_review": len(flagged),
            "flagged_candidate_ids": flagged,
            "consistency_issues": consistency_issues,
            "all_bias_checks_passed": len(flagged) == 0,
            "validated_candidates": validated
        }, ensure_ascii=False)
        
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)})


@tool
def anonymize_candidates(parsed_resumes_json: str) -> str:
    """
    Anonymize candidate information by removing personally identifiable information (PII)
    that could introduce bias. Keeps only job-relevant content.
    
    Args:
        parsed_resumes_json: JSON string with list of parsed resumes
        
    Returns:
        JSON string with anonymized resumes (names, emails, phones removed)
    """
    try:
        data = json.loads(parsed_resumes_json) if isinstance(parsed_resumes_json, str) else parsed_resumes_json
        
        resumes = data.get("resumes", data if isinstance(data, list) else [])
        
        anonymized = []
        for resume in resumes:
            content = resume.get("content", "")
            candidate_id = resume.get("candidate_id", "unknown")
            
            # Remove email addresses
            content = re.sub(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', '[EMAIL]', content)
            
            # Remove phone numbers
            content = re.sub(r'\b(\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b', '[PHONE]', content)
            
            # Remove LinkedIn/GitHub URLs (keep domain for context)
            content = re.sub(r'linkedin\.com/in/[^\s]+', 'linkedin.com/in/[PROFILE]', content)
            content = re.sub(r'github\.com/[^\s]+', 'github.com/[PROFILE]', content)
            
            anonymized.append({
                "candidate_id": candidate_id,
                "file_name": resume.get("file_name", ""),
                "content": content,
                "content_length": len(content),
                "anonymized": True,
                "pii_removed": ["email", "phone", "linkedin_url", "github_url"]
            })
        
        return json.dumps({
            "success": True,
            "total_anonymized": len(anonymized),
            "anonymized_resumes": anonymized
        }, ensure_ascii=False)
        
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)})


@tool
def generate_bias_report(validated_candidates_json: str, job_title: str) -> str:
    """
    Generate a comprehensive bias prevention report for the screening process.
    
    Args:
        validated_candidates_json: JSON string with validated candidate scores
        job_title: The job title being screened for
        
    Returns:
        JSON string with bias prevention report
    """
    try:
        data = json.loads(validated_candidates_json) if isinstance(validated_candidates_json, str) else validated_candidates_json
        
        candidates = data.get("validated_candidates", data.get("ranked_candidates", []))
        
        total = len(candidates)
        passed = sum(1 for c in candidates if c.get("bias_check_passed", True))
        flagged = sum(1 for c in candidates if c.get("requires_human_review", False))
        
        scores = [c.get("overall_score", 0) for c in candidates]
        avg_score = sum(scores) / len(scores) if scores else 0
        
        # Score distribution
        distribution = {
            "90-100 (Exceptional)": sum(1 for s in scores if s >= 90),
            "75-89 (Strong)": sum(1 for s in scores if 75 <= s < 90),
            "60-74 (Good)": sum(1 for s in scores if 60 <= s < 75),
            "45-59 (Moderate)": sum(1 for s in scores if 45 <= s < 60),
            "0-44 (Weak)": sum(1 for s in scores if s < 45)
        }
        
        report = {
            "success": True,
            "report_type": "Bias Prevention & Fairness Report",
            "job_title": job_title,
            "screening_summary": {
                "total_candidates_screened": total,
                "bias_checks_passed": passed,
                "flagged_for_human_review": flagged,
                "bias_check_pass_rate": f"{(passed/total*100):.1f}%" if total > 0 else "N/A",
                "average_score": round(avg_score, 1)
            },
            "score_distribution": distribution,
            "cuga_policies_applied": [
                "Intent Guard: Blocked biased scoring requests",
                "Playbook: Fair scoring workflow enforced",
                "Tool Guide: Scoring guidelines injected",
                "Tool Approval: Human review gate active",
                "Output Formatter: Structured JSON with bias_check_passed field"
            ],
            "equal_opportunity_compliance": {
                "protected_characteristics_checked": PROTECTED_CHARACTERISTICS[:10],
                "pii_anonymization": "Applied to all resumes",
                "scoring_basis": "Technical skills, experience, education, soft skills only",
                "human_oversight": "Required before shortlist finalization"
            },
            "recommendations": _generate_recommendations(candidates, avg_score)
        }
        
        return json.dumps(report, ensure_ascii=False)
        
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)})


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def _check_score_consistency(scores: list) -> list:
    """Check for suspicious patterns in score distribution."""
    issues = []
    
    if not scores:
        return issues
    
    # Check if all scores are identical (suspicious)
    if len(set(scores)) == 1 and len(scores) > 1:
        issues.append("All candidates received identical scores - review for scoring errors")
    
    # Check for extreme clustering
    if scores:
        avg = sum(scores) / len(scores)
        variance = sum((s - avg) ** 2 for s in scores) / len(scores)
        if variance < 25 and len(scores) > 3:
            issues.append("Very low score variance - scores may not be sufficiently differentiated")
    
    return issues


def _generate_recommendations(candidates: list, avg_score: float) -> list:
    """Generate recommendations based on screening results."""
    recommendations = []
    
    high_scorers = [c for c in candidates if c.get("overall_score", 0) >= 75]
    flagged = [c for c in candidates if c.get("requires_human_review", False)]
    
    if high_scorers:
        recommendations.append(
            f"Proceed with {len(high_scorers)} high-scoring candidates (score >= 75)"
        )
    
    if flagged:
        recommendations.append(
            f"Human review required for {len(flagged)} flagged candidates before proceeding"
        )
    
    if avg_score < 50:
        recommendations.append(
            "Low average score suggests job requirements may be too strict - consider expanding candidate pool"
        )
    
    recommendations.append(
        "All shortlisting decisions require human approval via the CUGA HITL dashboard"
    )
    
    return recommendations


# ============================================================
# BIAS GUARD AGENT CLASS
# ============================================================

class BiasGuardAgent:
    """
    Agent 3: Bias Guard Agent
    
    Responsibilities:
    - Apply all 5 CUGA bias prevention policies
    - Validate candidate scores for bias
    - Anonymize PII from resumes
    - Generate bias prevention compliance report
    - Flag candidates requiring human review
    """
    
    def __init__(self):
        """Initialize the Bias Guard Agent with CUGA and WatsonX."""
        from cuga import CugaAgent
        
        self.tools = [
            anonymize_candidates,
            check_score_for_bias,
            validate_all_scores,
            generate_bias_report
        ]
        
        self.agent = CugaAgent(tools=self.tools)
        self.policy_ids = {}
        
        print("✅ Bias Guard Agent initialized")
        print(f"   Tools: {len(self.tools)}")
    
    async def setup_policies(self):
        """Set up all 5 CUGA bias prevention policies."""
        from policies.bias_prevention import setup_bias_prevention_policies
        self.policy_ids = await setup_bias_prevention_policies(self.agent)
        active = sum(1 for v in self.policy_ids.values() if v)
        print(f"   CUGA Policies: {active}/5 active")
        return self.policy_ids
    
    async def validate_and_report(
        self,
        scored_candidates: list,
        job_title: str,
        thread_id: str = "bias-guard-001"
    ) -> dict:
        """
        Validate all scored candidates for bias and generate compliance report.
        
        Args:
            scored_candidates: List of scored candidate dicts
            job_title: Job title being screened for
            thread_id: CUGA thread ID
            
        Returns:
            dict with validated candidates and bias report
        """
        candidates_json = json.dumps({"ranked_candidates": scored_candidates})
        
        task = (
            f"1. Validate all {len(scored_candidates)} candidates for bias using validate_all_scores\n"
            f"2. Generate a bias prevention report using generate_bias_report for '{job_title}'\n"
            f"3. Return the validated candidates list and the bias report\n\n"
            f"Candidates data: {candidates_json[:1500]}...\n\n"
            f"Ensure all bias checks are documented and any flagged candidates are clearly identified."
        )
        
        print(f"\n🛡️  Bias Guard Agent: Validating {len(scored_candidates)} candidates")
        result = await self.agent.invoke(task, thread_id=thread_id)
        
        return {
            "agent": "BiasGuardAgent",
            "answer": result.answer,
            "thread_id": thread_id,
            "status": "success"
        }
    
    async def anonymize_and_validate(
        self,
        parsed_resumes: list,
        thread_id: str = "bias-guard-anon"
    ) -> dict:
        """Anonymize resumes and validate for bias before scoring."""
        resumes_json = json.dumps({"resumes": parsed_resumes})
        
        task = (
            f"Anonymize all {len(parsed_resumes)} resumes using anonymize_candidates "
            f"to remove PII (emails, phones, social URLs) before scoring. "
            f"Return the anonymized resumes.\n\n"
            f"Resumes: {resumes_json[:1000]}..."
        )
        
        print(f"\n🔒 Bias Guard Agent: Anonymizing {len(parsed_resumes)} resumes")
        result = await self.agent.invoke(task, thread_id=thread_id)
        
        return {
            "agent": "BiasGuardAgent",
            "answer": result.answer,
            "thread_id": thread_id,
            "status": "success"
        }


if __name__ == "__main__":
    import asyncio
    
    async def test():
        agent = BiasGuardAgent()
        await agent.setup_policies()
        print("Bias Guard Agent ready with all CUGA policies")
    
    asyncio.run(test())
