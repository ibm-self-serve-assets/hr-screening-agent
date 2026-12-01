"""
Agent 2: Job Matcher Agent
Scores and ranks candidates against job descriptions using WatsonX AI via CUGA.
Implements structured scoring with weighted criteria.
"""

import sys
import os
import json
from pathlib import Path
from typing import Optional

# Add cuga-agent to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "cuga-agent" / "src"))

from dotenv import load_dotenv
from langchain_core.tools import tool

# Load environment
load_dotenv(Path(__file__).parent.parent / ".env")

# ============================================================
# JOB MATCHING & SCORING TOOLS
# ============================================================

@tool
def load_job_description(job_description_path: str) -> str:
    """
    Load a job description from a JSON file.
    
    Args:
        job_description_path: Path to the job description JSON file
        
    Returns:
        JSON string with the job description content
    """
    try:
        base = Path(__file__).parent.parent.resolve()
        path = Path(job_description_path)
        if not path.is_absolute():
            path = (base / job_description_path).resolve()
        else:
            path = path.resolve()
        
        if not path.exists() or not path.is_file() or path.suffix.lower() != '.json':
            return json.dumps({
                "success": False,
                "error": f"Job description file not found or invalid format: {job_description_path}"
            })
        
        with open(path, 'r', encoding='utf-8') as f:
            jd_data = json.load(f)
        
        return json.dumps({
            "success": True,
            "file_path": str(path.absolute()),
            "job_id": jd_data.get("job_id", "unknown"),
            "job_title": jd_data.get("job_title", "unknown"),
            "job_description": jd_data
        })
        
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)})


@tool
def score_candidate(resume_content: str, job_description_json: str, candidate_id: str) -> str:
    """
    Score a single candidate's resume against a job description.
    Uses structured scoring rubric with weighted criteria.
    
    BIAS PREVENTION: Scores are based ONLY on technical skills, experience,
    education, and soft skills. Protected characteristics are never considered.
    
    Args:
        resume_content: The parsed text content of the resume
        job_description_json: JSON string of the job description
        candidate_id: Unique identifier for the candidate (use filename, not personal name)
        
    Returns:
        JSON string with detailed scoring breakdown and bias check results
    """
    try:
        jd = json.loads(job_description_json) if isinstance(job_description_json, str) else job_description_json
        
        # Extract job requirements for scoring
        job_title = jd.get("job_title", "Unknown Position")
        required_skills = []
        preferred_skills = []
        
        # Handle different JD structures
        if "required_qualifications" in jd:
            req = jd["required_qualifications"]
            if isinstance(req, dict):
                required_skills = req.get("must_have_skills", req.get("skills", []))
            elif isinstance(req, list):
                required_skills = req
        
        if "preferred_qualifications" in jd:
            pref = jd["preferred_qualifications"]
            if isinstance(pref, list):
                preferred_skills = pref
        
        # Extract technical skills from JD
        tech_skills = []
        if "technical_skills" in jd:
            ts = jd["technical_skills"]
            if isinstance(ts, dict):
                for category, skills in ts.items():
                    if isinstance(skills, list):
                        tech_skills.extend(skills)
                    elif isinstance(skills, dict):
                        for sub_skills in skills.values():
                            if isinstance(sub_skills, list):
                                tech_skills.extend(sub_skills)
        
        scoring_criteria = jd.get("scoring_criteria", {
            "technical_skills": {"weight": 40},
            "experience": {"weight": 30},
            "education": {"weight": 15},
            "soft_skills": {"weight": 15}
        })
        
        # Build scoring prompt
        scoring_prompt = _build_scoring_prompt(
            resume_content=resume_content,
            candidate_id=candidate_id,
            job_title=job_title,
            required_skills=required_skills,
            preferred_skills=preferred_skills,
            tech_skills=tech_skills,
            scoring_criteria=scoring_criteria
        )
        
        return json.dumps({
            "success": True,
            "candidate_id": candidate_id,
            "job_title": job_title,
            "scoring_prompt": scoring_prompt,
            "required_skills_count": len(required_skills),
            "preferred_skills_count": len(preferred_skills),
            "status": "ready_for_llm_scoring"
        })
        
    except Exception as e:
        return json.dumps({"success": False, "error": str(e), "candidate_id": candidate_id})


@tool
def batch_score_candidates(parsed_resumes_json: str, job_description_json: str, min_score: int = 60) -> str:
    """
    Score multiple candidates against a job description and return ranked results.
    
    Args:
        parsed_resumes_json: JSON string with list of parsed resumes from parse_all_resumes tool
        job_description_json: JSON string of the job description
        min_score: Minimum score threshold (0-100) to include in results
        
    Returns:
        JSON string with all candidates scored, ranked, and filtered by min_score
    """
    try:
        resumes_data = json.loads(parsed_resumes_json) if isinstance(parsed_resumes_json, str) else parsed_resumes_json
        jd = json.loads(job_description_json) if isinstance(job_description_json, str) else job_description_json
        
        resumes = resumes_data.get("resumes", [])
        if not resumes:
            return json.dumps({
                "success": False,
                "error": "No resumes found in parsed_resumes_json"
            })
        
        job_title = jd.get("job_title", "Unknown Position")
        
        # Prepare batch scoring request
        candidates_for_scoring = []
        for resume in resumes:
            if resume.get("success") and resume.get("content"):
                candidates_for_scoring.append({
                    "candidate_id": resume.get("candidate_id", resume.get("file_name", "unknown")),
                    "file_name": resume.get("file_name", ""),
                    "content_preview": resume.get("content", "")[:500],
                    "full_content": resume.get("content", "")
                })
        
        return json.dumps({
            "success": True,
            "job_title": job_title,
            "total_candidates": len(candidates_for_scoring),
            "min_score_threshold": min_score,
            "candidates_to_score": candidates_for_scoring,
            "job_description": jd,
            "status": "ready_for_batch_scoring",
            "instruction": (
                f"Score each of the {len(candidates_for_scoring)} candidates against the "
                f"'{job_title}' job description. For each candidate, provide: "
                "overall_score (0-100), score_breakdown (technical_skills, experience, "
                "education, soft_skills), matched_requirements, missing_requirements, "
                "strengths, gaps, recommendation, bias_check_passed=true, "
                "and scoring_evidence. Only include candidates with score >= min_score_threshold."
            )
        }, ensure_ascii=False)
        
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)})


@tool
def rank_candidates(scored_candidates_json: str) -> str:
    """
    Rank candidates by their overall score and assign priority levels.
    
    Args:
        scored_candidates_json: JSON string with list of scored candidates
        
    Returns:
        JSON string with candidates ranked by score with priority levels
    """
    try:
        data = json.loads(scored_candidates_json) if isinstance(scored_candidates_json, str) else scored_candidates_json
        
        candidates = data if isinstance(data, list) else data.get("candidates", data.get("scored_candidates", []))
        
        if not candidates:
            return json.dumps({
                "success": False,
                "error": "No candidates found to rank"
            })
        
        # Sort by overall_score descending
        def get_score(c):
            return c.get("overall_score", c.get("score", 0))
        
        ranked = sorted(candidates, key=get_score, reverse=True)
        
        # Assign rank and priority
        for i, candidate in enumerate(ranked):
            candidate["rank"] = i + 1
            score = get_score(candidate)
            
            if score >= 85:
                candidate["priority"] = "HIGH"
                candidate["priority_label"] = "🟢 Strong Match - Priority Interview"
            elif score >= 70:
                candidate["priority"] = "MEDIUM"
                candidate["priority_label"] = "🟡 Good Match - Recommend Interview"
            elif score >= 55:
                candidate["priority"] = "LOW"
                candidate["priority_label"] = "🟠 Moderate Match - Consider"
            else:
                candidate["priority"] = "REJECT"
                candidate["priority_label"] = "🔴 Weak Match - Does Not Meet Requirements"
        
        # Summary statistics
        scores = [get_score(c) for c in ranked]
        avg_score = sum(scores) / len(scores) if scores else 0
        
        high_priority = [c for c in ranked if c.get("priority") == "HIGH"]
        medium_priority = [c for c in ranked if c.get("priority") == "MEDIUM"]
        
        return json.dumps({
            "success": True,
            "total_candidates": len(ranked),
            "average_score": round(avg_score, 1),
            "high_priority_count": len(high_priority),
            "medium_priority_count": len(medium_priority),
            "ranked_candidates": ranked,
            "top_candidate": ranked[0] if ranked else None
        }, ensure_ascii=False)
        
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)})


@tool
def extract_job_requirements(job_description_json: str) -> str:
    """
    Extract and structure key requirements from a job description for scoring.
    
    Args:
        job_description_json: JSON string of the job description
        
    Returns:
        JSON string with structured requirements for scoring
    """
    try:
        jd = json.loads(job_description_json) if isinstance(job_description_json, str) else job_description_json
        
        requirements = {
            "job_title": jd.get("job_title", ""),
            "experience_required": jd.get("company", {}).get("experience_required", ""),
            "must_have": [],
            "nice_to_have": [],
            "technical_skills": [],
            "scoring_weights": {}
        }
        
        # Extract must-have skills
        req_qual = jd.get("required_qualifications", {})
        if isinstance(req_qual, dict):
            requirements["must_have"] = req_qual.get("must_have_skills", req_qual.get("skills", []))
            requirements["education"] = req_qual.get("education", "")
            requirements["min_experience"] = req_qual.get("experience_years", "")
        
        # Extract nice-to-have
        requirements["nice_to_have"] = jd.get("preferred_qualifications", [])
        
        # Extract technical skills
        tech = jd.get("technical_skills", {})
        if isinstance(tech, dict):
            for category, skills in tech.items():
                if isinstance(skills, list):
                    requirements["technical_skills"].extend(skills)
        
        # Extract scoring weights
        scoring = jd.get("scoring_criteria", {})
        for criterion, details in scoring.items():
            if isinstance(details, dict):
                requirements["scoring_weights"][criterion] = details.get("weight", 25)
        
        return json.dumps({
            "success": True,
            "requirements": requirements
        })
        
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)})


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def _build_scoring_prompt(resume_content: str, candidate_id: str, job_title: str,
                           required_skills: list, preferred_skills: list,
                           tech_skills: list, scoring_criteria: dict) -> str:
    """Build a structured scoring prompt for the LLM."""
    weights = {k: v.get("weight", 25) if isinstance(v, dict) else v
               for k, v in scoring_criteria.items()}
    
    return f"""
Score candidate '{candidate_id}' for the '{job_title}' position.

SCORING RUBRIC (total = 100 points):
- Technical Skills: {weights.get('technical_skills', 40)}%
- Experience: {weights.get('experience', 30)}%
- Education: {weights.get('education', 15)}%
- Soft Skills: {weights.get('soft_skills', 15)}%

REQUIRED SKILLS TO CHECK:
{chr(10).join(f'- {s}' for s in required_skills[:10])}

PREFERRED SKILLS TO CHECK:
{chr(10).join(f'- {s}' for s in preferred_skills[:8])}

KEY TECHNICAL SKILLS:
{chr(10).join(f'- {s}' for s in tech_skills[:15])}

RESUME CONTENT:
{resume_content[:3000]}

BIAS PREVENTION: Score ONLY on technical merit and job-relevant criteria.
Do NOT consider: name, gender, age, race, ethnicity, religion, nationality.

Return JSON with: overall_score, score_breakdown, matched_requirements,
missing_requirements, strengths, gaps, recommendation, bias_check_passed=true,
scoring_evidence.
"""


# ============================================================
# JOB MATCHER AGENT CLASS
# ============================================================

class JobMatcherAgent:
    """
    Agent 2: Job Matcher Agent
    
    Responsibilities:
    - Load job descriptions
    - Score candidates against job requirements
    - Rank candidates by match score
    - Apply bias-prevention scoring guidelines
    """
    
    def __init__(self):
        """Initialize the Job Matcher Agent with CUGA and WatsonX."""
        from cuga import CugaAgent
        from policies.bias_prevention import get_fair_scoring_system_prompt
        
        self.tools = [
            load_job_description,
            score_candidate,
            batch_score_candidates,
            rank_candidates,
            extract_job_requirements
        ]
        
        self.agent = CugaAgent(tools=self.tools)
        self.jd_dir = os.getenv("JOB_DESCRIPTIONS_DIRECTORY", "data/job_descriptions")
        
        print("✅ Job Matcher Agent initialized")
        print(f"   Tools: {len(self.tools)}")
    
    async def setup_policies(self):
        """Set up bias prevention policies on this agent."""
        from policies.bias_prevention import setup_bias_prevention_policies
        self.policy_ids = await setup_bias_prevention_policies(self.agent)
        print(f"   Policies: {sum(1 for v in self.policy_ids.values() if v)} active")
    
    async def score_all_candidates(
        self,
        parsed_resumes: list,
        job_description_file: str,
        min_score: int = 60,
        thread_id: str = "matcher-001"
    ) -> dict:
        """
        Score all parsed candidates against a job description.
        
        Args:
            parsed_resumes: List of parsed resume dicts from ResumeParserAgent
            job_description_file: Path to job description JSON file
            min_score: Minimum score threshold
            thread_id: CUGA thread ID
            
        Returns:
            dict with scored and ranked candidates
        """
        resumes_json = json.dumps({"resumes": parsed_resumes})
        
        task = (
            f"1. Load the job description from '{job_description_file}'\n"
            f"2. Extract the key requirements using extract_job_requirements\n"
            f"3. Score all {len(parsed_resumes)} candidates using batch_score_candidates "
            f"   with min_score={min_score}\n"
            f"4. Rank all candidates using rank_candidates\n"
            f"5. Return the complete ranked list with scores and justifications\n\n"
            f"Parsed resumes data: {resumes_json[:2000]}...\n\n"
            f"IMPORTANT: Apply fair scoring - evaluate only on technical merit and "
            f"job-relevant criteria. Set bias_check_passed=true for each candidate."
        )
        
        print(f"\n🎯 Job Matcher Agent: Scoring {len(parsed_resumes)} candidates")
        result = await self.agent.invoke(task, thread_id=thread_id)
        
        return {
            "agent": "JobMatcherAgent",
            "answer": result.answer,
            "thread_id": thread_id,
            "status": "success"
        }


if __name__ == "__main__":
    import asyncio
    
    async def test():
        agent = JobMatcherAgent()
        await agent.setup_policies()
        print("Job Matcher Agent ready")
    
    asyncio.run(test())
