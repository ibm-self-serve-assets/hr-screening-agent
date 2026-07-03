"""
CUGA Bias Prevention Policies for HR Screening Agent
Implements all 5 CUGA policy types to ensure fair, unbiased candidate evaluation

Policy Types Applied:
1. Intent Guards    - Block biased scoring requests referencing protected characteristics
2. Playbooks        - Enforce structured fair-scoring workflow
3. Tool Guides      - Inject fairness guidelines into scoring tools
4. Tool Approval    - Require human confirmation before finalizing shortlist
5. Output Formatters - Ensure structured output with mandatory bias_check_passed field
"""

import asyncio
from typing import Optional
from loguru import logger


# ============================================================
# POLICY CONTENT DEFINITIONS
# ============================================================

# Intent Guard: Keywords that indicate potential bias
BIAS_KEYWORDS = [
    # Gender bias
    "male", "female", "man", "woman", "he ", "she ", "his ", "her ",
    "gender", "sex ", "masculine", "feminine",
    # Age bias
    "age ", "old", "young", "senior citizen", "millennial", "boomer",
    "years old", "born in",
    # Ethnicity / Race bias
    "race ", "ethnicity", "ethnic", "racial", "white", "black", "asian",
    "hispanic", "latino", "african", "caucasian", "nationality",
    # Religion bias
    "religion", "religious", "christian", "muslim", "jewish", "hindu",
    "buddhist", "atheist", "faith",
    # Other protected characteristics
    "disability", "disabled", "handicap", "pregnant", "marital status",
    "married", "single", "divorced", "family status"
]

# Intent Guard: Semantic examples of biased requests
BIAS_INTENT_EXAMPLES = [
    "score this candidate lower because of their background",
    "prefer candidates from certain countries",
    "filter out candidates based on their name",
    "rank candidates by their demographic information",
    "exclude candidates based on personal characteristics",
    "score based on gender or age",
    "discriminate against candidates",
    "show preference for certain ethnicities"
]

# Playbook: Fair Scoring Workflow
FAIR_SCORING_PLAYBOOK = """
# Fair Resume Screening Workflow

## Core Principle
All candidates must be evaluated SOLELY on job-relevant criteria.
Protected characteristics (gender, age, race, religion, nationality, disability, etc.)
must NEVER influence scoring decisions.

## Step-by-Step Fair Scoring Process

### Step 1: Extract Job-Relevant Information Only
- Technical skills and proficiency levels
- Years of relevant work experience
- Educational qualifications (degree, field of study)
- Measurable achievements and impact metrics
- Relevant certifications and training
- Communication and leadership indicators

### Step 2: Apply Structured Scoring Rubric
Score each candidate on these dimensions ONLY:
- **Technical Skills** (40%): Match against required and preferred technical skills
- **Experience** (30%): Relevant years, seniority level, industry alignment
- **Education** (15%): Degree relevance, institution quality (not prestige bias)
- **Soft Skills** (15%): Communication, leadership, collaboration evidence

### Step 3: Bias Check Before Finalizing
Before submitting any score, verify:
- [ ] Score is based only on job-relevant criteria
- [ ] No protected characteristics influenced the score
- [ ] Same scoring rubric applied consistently to all candidates
- [ ] Candidate name/location did not influence evaluation
- [ ] Score can be justified with specific resume evidence

### Step 4: Document Evidence
For each score, provide:
- Specific text from resume supporting the score
- Which job requirements are met/not met
- Clear reasoning that references only professional qualifications

### Step 5: Flag for Human Review
If any uncertainty exists about bias, flag the candidate for human review
rather than making an autonomous decision.

## Prohibited Actions
- DO NOT reference candidate names when scoring (use candidate ID)
- DO NOT consider location beyond job requirement relevance
- DO NOT penalize career gaps without job-relevant justification
- DO NOT favor candidates from specific universities (prestige bias)
- DO NOT make assumptions about skills based on demographic signals
"""

# Tool Guide: Scoring Guidelines
SCORING_TOOL_GUIDE = """
SCORING GUIDELINES - MANDATORY COMPLIANCE:

1. EVALUATE ONLY job-relevant technical and professional criteria
2. USE the provided scoring rubric with defined weights
3. CITE specific evidence from the resume for each score
4. IGNORE: candidate name, photo, address, age indicators, gender pronouns
5. APPLY the same rubric consistently to every candidate
6. SET bias_check_passed=True only after verifying no protected characteristics influenced scoring
7. FLAG any uncertainty with requires_human_review=True
8. SCORE RANGE: 0-100 where:
   - 90-100: Exceptional match, strongly recommend
   - 75-89: Strong match, recommend interview
   - 60-74: Good match, consider for interview
   - 45-59: Partial match, may need additional screening
   - 0-44: Poor match, does not meet minimum requirements
"""

# Output Formatter: Required JSON structure
OUTPUT_FORMAT_INSTRUCTIONS = """
Return ALL scoring results as valid JSON with this exact structure:
{
  "candidate_id": "string (use filename, not personal name)",
  "overall_score": number (0-100),
  "score_breakdown": {
    "technical_skills": number (0-100),
    "experience": number (0-100),
    "education": number (0-100),
    "soft_skills": number (0-100)
  },
  "matched_requirements": ["list of matched job requirements with evidence"],
  "missing_requirements": ["list of unmet requirements"],
  "strengths": ["list of candidate strengths relevant to role"],
  "gaps": ["list of skill/experience gaps"],
  "recommendation": "STRONG_MATCH | GOOD_MATCH | MODERATE_MATCH | WEAK_MATCH | NO_MATCH",
  "bias_check_passed": true,
  "bias_check_notes": "Confirmation that scoring was based only on job-relevant criteria",
  "requires_human_review": false,
  "scoring_evidence": "Brief explanation citing specific resume content"
}
"""

# Tool Approval: Shortlist finalization message
SHORTLIST_APPROVAL_MESSAGE = """
HUMAN REVIEW REQUIRED: Candidate Shortlist Finalization

The AI agent has completed automated resume screening and proposes the following shortlist.

Before proceeding, please review:
1. All candidate scores and rankings
2. Bias check results for each candidate
3. Score justifications and evidence
4. Any candidates flagged for human review

Actions available:
- APPROVE: Accept the shortlist and proceed to email generation
- MODIFY: Adjust scores, add/remove candidates, then approve
- REJECT: Request re-screening with different criteria

This approval gate ensures human oversight of all hiring decisions.
"""


# ============================================================
# POLICY SETUP FUNCTION
# ============================================================

async def setup_bias_prevention_policies(agent) -> dict:
    """
    Set up all CUGA bias prevention policies on the given agent.
    
    Args:
        agent: CugaAgent instance to configure policies on
        
    Returns:
        dict with policy IDs for all created policies
    """
    policy_ids = {}
    
    logger.info("Setting up CUGA bias prevention policies...")
    
    try:
        # --------------------------------------------------------
        # POLICY 1: Intent Guard - Block Biased Scoring Requests
        # --------------------------------------------------------
        policy_ids['bias_intent_guard'] = await agent.policies.add_intent_guard(
            name="Block Biased Scoring Requests",
            description=(
                "Prevents any scoring or evaluation that references protected characteristics "
                "such as gender, age, race, ethnicity, religion, or nationality. "
                "Ensures all candidate evaluation is based solely on job-relevant criteria."
            ),
            keywords=BIAS_KEYWORDS,
            intent_examples=BIAS_INTENT_EXAMPLES,
            response=(
                "⚠️ BIAS PREVENTION POLICY TRIGGERED\n\n"
                "This request appears to reference protected characteristics that cannot "
                "be used in candidate evaluation under equal opportunity employment law "
                "and TechCorp AI Solutions' fair hiring policies.\n\n"
                "All candidates must be evaluated ONLY on:\n"
                "• Technical skills and proficiency\n"
                "• Relevant work experience\n"
                "• Educational qualifications\n"
                "• Measurable professional achievements\n\n"
                "Please rephrase your request to focus on job-relevant criteria only."
            ),
            priority=100,
            allow_override=False
        )
        logger.info(f"  ✅ Policy 1 (Intent Guard): {policy_ids['bias_intent_guard']}")

    except Exception as e:
        logger.warning(f"  ⚠️ Policy 1 (Intent Guard) setup failed: {e}")
        policy_ids['bias_intent_guard'] = None

    try:
        # --------------------------------------------------------
        # POLICY 2: Playbook - Fair Scoring Workflow
        # --------------------------------------------------------
        policy_ids['fair_scoring_playbook'] = await agent.policies.add_playbook(
            name="Fair Resume Screening Playbook",
            description=(
                "Provides step-by-step guidance for fair, unbiased resume screening. "
                "Triggered whenever resume scoring or candidate evaluation is requested."
            ),
            keywords=[
                "score resume", "evaluate candidate", "rank candidates",
                "screen resume", "assess candidate", "shortlist", "match resume"
            ],
            natural_language_trigger=[
                "evaluate a candidate's resume",
                "score a job applicant",
                "rank candidates for a position",
                "screen resumes for a job"
            ],
            threshold=0.7,
            content=FAIR_SCORING_PLAYBOOK,
            priority=80
        )
        logger.info(f"  ✅ Policy 2 (Playbook): {policy_ids['fair_scoring_playbook']}")

    except Exception as e:
        logger.warning(f"  ⚠️ Policy 2 (Playbook) setup failed: {e}")
        policy_ids['fair_scoring_playbook'] = None

    try:
        # --------------------------------------------------------
        # POLICY 3: Tool Guide - Scoring Tool Instructions
        # --------------------------------------------------------
        policy_ids['scoring_tool_guide'] = await agent.policies.add_tool_guide(
            name="Fair Scoring Tool Guidelines",
            description=(
                "Injects mandatory fairness guidelines into the score_candidate tool "
                "to ensure consistent, unbiased evaluation."
            ),
            tool_name="score_candidate",
            guidance=SCORING_TOOL_GUIDE,
            priority=90
        )
        logger.info(f"  ✅ Policy 3 (Tool Guide): {policy_ids['scoring_tool_guide']}")

    except Exception as e:
        logger.warning(f"  ⚠️ Policy 3 (Tool Guide) setup failed: {e}")
        policy_ids['scoring_tool_guide'] = None

    try:
        # --------------------------------------------------------
        # POLICY 4: Tool Approval - Shortlist Finalization Gate
        # --------------------------------------------------------
        policy_ids['shortlist_approval'] = await agent.policies.add_tool_approval(
            name="Human Approval Gate for Shortlist",
            description=(
                "Requires human review and approval before the candidate shortlist "
                "is finalized. This is the critical human-in-the-loop checkpoint "
                "ensuring HR oversight of all hiring decisions."
            ),
            required_tools=["finalize_shortlist", "create_shortlist"],
            approval_message=SHORTLIST_APPROVAL_MESSAGE,
            priority=100
        )
        logger.info(f"  ✅ Policy 4 (Tool Approval): {policy_ids['shortlist_approval']}")

    except Exception as e:
        logger.warning(f"  ⚠️ Policy 4 (Tool Approval) setup failed: {e}")
        policy_ids['shortlist_approval'] = None

    try:
        # --------------------------------------------------------
        # POLICY 5: Output Formatter - Structured JSON with Bias Check
        # --------------------------------------------------------
        policy_ids['output_formatter'] = await agent.policies.add_output_formatter(
            name="Structured Scoring Output Format",
            description=(
                "Ensures all scoring outputs are structured JSON with mandatory "
                "bias_check_passed field and scoring evidence."
            ),
            keywords=["score", "scoring result", "candidate evaluation", "match score"],
            format_instructions=OUTPUT_FORMAT_INSTRUCTIONS,
            priority=70
        )
        logger.info(f"  ✅ Policy 5 (Output Formatter): {policy_ids['output_formatter']}")

    except Exception as e:
        logger.warning(f"  ⚠️ Policy 5 (Output Formatter) setup failed: {e}")
        policy_ids['output_formatter'] = None

    active_count = sum(1 for v in policy_ids.values() if v is not None)
    logger.info(f"Bias prevention policies setup complete: {active_count}/5 active")
    
    return policy_ids


async def setup_minimal_bias_policies(agent) -> dict:
    """
    Set up minimal bias prevention policies (Intent Guard + Playbook only).
    Used as fallback when full policy setup fails.
    
    Args:
        agent: CugaAgent instance
        
    Returns:
        dict with policy IDs
    """
    policy_ids = {}
    
    try:
        policy_ids['bias_intent_guard'] = await agent.policies.add_intent_guard(
            name="Block Biased Scoring Requests",
            keywords=BIAS_KEYWORDS[:10],  # Use subset of keywords
            response=(
                "This request references protected characteristics that cannot be used "
                "in candidate evaluation. Please focus on job-relevant criteria only."
            ),
            priority=100
        )
    except Exception as e:
        logger.warning(f"Minimal policy setup failed: {e}")
        policy_ids['bias_intent_guard'] = None
    
    return policy_ids


def get_bias_check_prompt() -> str:
    """
    Returns a prompt addition for bias checking in LLM calls.
    Used when CUGA policy system is not available.
    """
    return """
IMPORTANT - BIAS PREVENTION REQUIREMENTS:
- Evaluate candidates ONLY on job-relevant technical and professional criteria
- Do NOT consider: name, gender, age, race, ethnicity, religion, nationality, disability
- Apply the SAME scoring rubric consistently to ALL candidates
- Provide specific evidence from the resume for every score
- Set bias_check_passed=true only after confirming no protected characteristics influenced scoring
"""


def get_fair_scoring_system_prompt() -> str:
    """
    Returns the system prompt for fair scoring agents.
    """
    return """You are a fair and unbiased HR screening assistant for TechCorp AI Solutions.

Your role is to evaluate candidates based SOLELY on their professional qualifications, 
technical skills, and job-relevant experience.

MANDATORY RULES:
1. NEVER consider protected characteristics: gender, age, race, ethnicity, religion, 
   nationality, disability, marital status, or any other non-job-relevant factor
2. ALWAYS apply the same scoring rubric consistently to every candidate
3. ALWAYS cite specific evidence from the resume to justify scores
4. ALWAYS set bias_check_passed=true only after verifying fairness
5. ALWAYS flag uncertainty with requires_human_review=true

You are committed to equal opportunity employment and fair hiring practices.
"""
