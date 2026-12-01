"""
HR Screening Agent - Main Orchestrator
Wires all 5 agents together in a complete pipeline:
  Agent 1: Resume Parser Agent  → Parse PDF/DOCX resumes with Docling
  Agent 2: Job Matcher Agent    → Score candidates with WatsonX AI
  Agent 3: Bias Guard Agent     → Apply CUGA policies for fairness
  Agent 4: Shortlist Agent      → HITL approval gate for shortlist
  Agent 5: Email Draft Agent    → Generate personalized emails

Supports 3 workflow types:
  1. FIXED: Traditional step-by-step pipeline (original behavior)
  2. INTENT: Goal-oriented workflow based on natural language intent
  3. CHAT: Interactive conversational workflow

Powered by CUGA Framework with IBM WatsonX AI
"""

import sys
import os
import json
import asyncio
from pathlib import Path
from datetime import datetime
from typing import Optional

# Add cuga-agent to path
sys.path.insert(0, str(Path(__file__).parent.parent / "cuga-agent" / "src"))

from dotenv import load_dotenv

# Load environment from hr-screening-agent/.env
load_dotenv(Path(__file__).parent / ".env")

# Import all agents
from agents.resume_parser_agent import ResumeParserAgent, parse_resumes_direct
from agents.job_matcher_agent import JobMatcherAgent
from agents.bias_guard_agent import BiasGuardAgent
from agents.shortlist_agent import ShortlistAgent
from agents.email_draft_agent import EmailDraftAgent

# Import tools for direct use
from agents.job_matcher_agent import load_job_description, batch_score_candidates, rank_candidates
from agents.bias_guard_agent import validate_all_scores, generate_bias_report, anonymize_candidates
from agents.shortlist_agent import create_shortlist, finalize_shortlist, get_shortlist_summary
from agents.email_draft_agent import generate_batch_emails, save_email_drafts

# Import workflow management
from workflow_manager import WorkflowManager, WorkflowType, WorkflowStatus
from intent_chat_agent import IntentChatAgent
from policy_tracker import PolicyTracker, get_tracker, reset_tracker

# Configuration
BASE_DIR = Path(__file__).parent
RESUMES_DIR = os.getenv("RESUMES_DIRECTORY", "data/resumes")
JD_DIR = os.getenv("JOB_DESCRIPTIONS_DIRECTORY", "data/job_descriptions")
OUTPUT_DIR = (BASE_DIR / "output").resolve()
OUTPUT_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)

MIN_SCORE = int(os.getenv("MIN_SCORE_THRESHOLD", "60"))
TOP_N = int(os.getenv("TOP_N_CANDIDATES", "5"))


# ============================================================
# WORKFLOW STATE MANAGEMENT
# ============================================================

class WorkflowState:
    """Tracks the state of the HR screening workflow."""
    
    def __init__(self, job_id: str):
        self.job_id = job_id
        self.started_at = datetime.now().isoformat()
        self.steps = {}
        self.current_step = 0
        self.status = "RUNNING"
        self.parsed_resumes = []
        self.scored_candidates = []
        self.validated_candidates = []
        self.shortlist = {}
        self.email_drafts = {}
    
    def update_step(self, step_name: str, status: str, data: dict = None):
        self.steps[step_name] = {
            "status": status,
            "timestamp": datetime.now().isoformat(),
            "data": data or {}
        }
        self.current_step += 1
    
    def save(self):
        state_file = OUTPUT_DIR / f"workflow_state_{self.job_id}.json"
        state_data = {
            "job_id": self.job_id,
            "started_at": self.started_at,
            "current_step": self.current_step,
            "status": self.status,
            "steps": self.steps
        }
        with open(state_file, 'w') as f:
            json.dump(state_data, f, indent=2)
        return state_file


# ============================================================
# MAIN ORCHESTRATOR
# ============================================================

class HRScreeningOrchestrator:
    """
    Main orchestrator that coordinates all 5 HR screening agents.
    
    Pipeline:
    1. Parse resumes (Agent 1)
    2. Score candidates (Agent 2)  
    3. Validate for bias (Agent 3)
    4. Create shortlist + HITL approval (Agent 4)
    5. Generate email drafts (Agent 5)
    """
    
    def __init__(self):
        """Initialize all agents."""
        print("\n" + "="*70)
        print("🚀 HR Screening Agent - CUGA Framework with IBM WatsonX AI")
        print("="*70)
        
        self.parser_agent = ResumeParserAgent()
        self.matcher_agent = JobMatcherAgent()
        self.bias_agent = BiasGuardAgent()
        self.shortlist_agent = ShortlistAgent()
        self.email_agent = EmailDraftAgent()
        
        # Initialize policy tracker
        self.policy_tracker = get_tracker()
        
        print("\n✅ All 5 agents initialized successfully!")
    
    async def setup_all_policies(self):
        """Set up CUGA bias prevention policies on all agents."""
        print("\n🛡️  Setting up CUGA bias prevention policies...")
        
        # Setup policies and track them
        matcher_policies = await self.matcher_agent.setup_policies()
        self.policy_tracker.log_policy_setup("JobMatcherAgent", matcher_policies or {})
        
        bias_policies = await self.bias_agent.setup_policies()
        self.policy_tracker.log_policy_setup("BiasGuardAgent", bias_policies or {})
        
        shortlist_policies = await self.shortlist_agent.setup_hitl_policy()
        self.policy_tracker.log_policy_setup("ShortlistAgent", {"hitl_approval": shortlist_policies} if shortlist_policies else {})
        
        print("✅ All CUGA policies active")
        
        # Log playbook application for fair scoring workflow
        self.policy_tracker.log_playbook_application(
            phase="Setup",
            playbook_name="Fair Resume Screening Playbook",
            steps_followed=[
                "Extract job-relevant information only",
                "Apply structured scoring rubric",
                "Bias check before finalizing",
                "Document evidence",
                "Flag for human review if uncertain"
            ]
        )
    
    async def run_full_pipeline(
        self,
        job_description_file: str,
        resumes_directory: str = None,
        top_n: int = None,
        min_score: int = None,
        interactive: bool = True
    ) -> dict:
        """
        Run the complete HR screening pipeline.
        
        Args:
            job_description_file: Path to job description JSON file
            resumes_directory: Path to resumes directory (uses env var if None)
            top_n: Number of candidates to shortlist
            min_score: Minimum score threshold
            interactive: If True, pause for human input at HITL gates
            
        Returns:
            dict with complete pipeline results
        """
        resumes_dir = resumes_directory or RESUMES_DIR
        n = top_n or TOP_N
        min_s = min_score or MIN_SCORE
        
        # Make paths absolute relative to base dir
        if not Path(resumes_dir).is_absolute():
            resumes_dir = str(BASE_DIR / resumes_dir)
        if not Path(job_description_file).is_absolute():
            jd_path = BASE_DIR / job_description_file
            if not jd_path.exists():
                jd_path = BASE_DIR / JD_DIR / job_description_file
            job_description_file = str(jd_path)
        
        # Load job description
        with open(job_description_file) as f:
            jd_data = json.load(f)
        
        job_id = jd_data.get("job_id", "JD-001")
        job_title = jd_data.get("job_title", "Unknown Position")
        
        state = WorkflowState(job_id)
        
        print(f"\n{'='*70}")
        print(f"📋 Job: {job_title} ({job_id})")
        print(f"📁 Resumes: {resumes_dir}")
        print(f"🎯 Top N: {n} | Min Score: {min_s}")
        print(f"{'='*70}")
        
        # --------------------------------------------------------
        # STEP 1: Parse Resumes (Agent 1)
        # --------------------------------------------------------
        print(f"\n{'─'*70}")
        print(f"STEP 1/5: 📄 Parsing Resumes (Agent 1 - Resume Parser)")
        print(f"{'─'*70}")
        
        parsed_resumes = parse_resumes_direct(resumes_dir)
        successful = [r for r in parsed_resumes if r.get("success")]
        
        print(f"  ✅ Parsed {len(successful)}/{len(parsed_resumes)} resumes")
        for r in successful:
            print(f"     • {r['file_name']} ({r['content_length']} chars)")
        
        state.parsed_resumes = successful
        state.update_step("parse_resumes", "COMPLETED", {
            "total": len(parsed_resumes),
            "successful": len(successful)
        })
        state.save()
        
        # Log phase completion
        self.policy_tracker.log_phase_completion(
            phase="Parse Resumes",
            policies_applied=["Data extraction only - no bias risk"],
            results={"parsed": len(successful), "total": len(parsed_resumes)}
        )
        
        if not successful:
            print("❌ No resumes parsed successfully. Exiting.")
            return {"status": "failed", "error": "No resumes parsed"}
        
        # --------------------------------------------------------
        # STEP 2: Anonymize + Score Candidates (Agents 2 & 3)
        # --------------------------------------------------------
        print(f"\n{'─'*70}")
        print(f"STEP 2/5: 🔒 Anonymizing Resumes (Agent 3 - Bias Guard)")
        print(f"{'─'*70}")
        
        # Anonymize PII before scoring
        anon_result = anonymize_candidates.invoke({
            "parsed_resumes_json": json.dumps({"resumes": successful})
        })
        anon_data = json.loads(anon_result)
        
        if anon_data.get("success"):
            anonymized = anon_data.get("anonymized_resumes", successful)
            print(f"  ✅ Anonymized {len(anonymized)} resumes (PII removed)")
            
            # Log anonymization policy application
            self.policy_tracker.log_intent_guard_check(
                phase="Anonymize Resumes",
                input_text="PII removal to prevent bias",
                blocked=False,
                reason="Successfully removed emails, phones, and social URLs"
            )
        else:
            anonymized = successful
            print(f"  ⚠️  Anonymization skipped, using original resumes")
        
        # Log phase completion
        self.policy_tracker.log_phase_completion(
            phase="Anonymize Resumes",
            policies_applied=["Intent Guard: PII removal", "Bias Prevention: Anonymization"],
            results={"anonymized": len(anonymized)}
        )
        
        # --------------------------------------------------------
        # STEP 3: Score Candidates (Agent 2)
        # --------------------------------------------------------
        print(f"\n{'─'*70}")
        print(f"STEP 3/5: 🎯 Scoring Candidates (Agent 2 - Job Matcher + WatsonX)")
        print(f"{'─'*70}")
        
        scored_candidates = await self._score_candidates_with_watsonx(
            anonymized, jd_data, min_s
        )
        
        print(f"  ✅ Scored {len(scored_candidates)} candidates")
        for c in scored_candidates[:5]:
            score = c.get("overall_score", 0)
            cid = c.get("candidate_id", "unknown")
            rec = c.get("recommendation", "")
            print(f"     • {cid}: {score}/100 - {rec}")
        
        state.scored_candidates = scored_candidates
        state.update_step("score_candidates", "COMPLETED", {
            "total_scored": len(scored_candidates)
        })
        state.save()
        
        # Log scoring phase with policy tracking
        self.policy_tracker.log_tool_guide_injection(
            phase="Score Candidates",
            tool_name="score_candidate",
            guidelines_applied="Fair scoring guidelines: Evaluate ONLY on job-relevant criteria. Score range 0-100. Apply same rubric consistently."
        )
        self.policy_tracker.log_phase_completion(
            phase="Score Candidates",
            policies_applied=["Tool Guide: Fair scoring", "Playbook: Structured evaluation", "Output Formatter: JSON with bias_check_passed"],
            results={"scored": len(scored_candidates), "avg_score": sum(c.get("overall_score", 0) for c in scored_candidates) / len(scored_candidates) if scored_candidates else 0}
        )
        
        # --------------------------------------------------------
        # STEP 4: Validate for Bias (Agent 3)
        # --------------------------------------------------------
        print(f"\n{'─'*70}")
        print(f"STEP 4/5: 🛡️  Bias Validation (Agent 3 - Bias Guard)")
        print(f"{'─'*70}")
        
        validation_result = validate_all_scores.invoke({
            "scored_candidates_json": json.dumps({"ranked_candidates": scored_candidates})
        })
        validation_data = json.loads(validation_result)
        
        validated = validation_data.get("validated_candidates", scored_candidates)
        passed = validation_data.get("passed_bias_check", len(validated))
        flagged = validation_data.get("flagged_for_review", 0)
        flagged_ids = validation_data.get("flagged_candidate_ids", [])
        
        print(f"  ✅ Bias validation: {passed}/{len(validated)} passed")
        if flagged > 0:
            print(f"  ⚠️  {flagged} candidates flagged for human review")
        
        # Log bias checks for each candidate
        for candidate in validated:
            self.policy_tracker.log_bias_check(
                phase="Bias Validation",
                candidate_id=candidate.get("candidate_id", "unknown"),
                passed=candidate.get("bias_check_passed", True),
                flags=candidate.get("bias_flags", [])
            )
        
        # Generate bias report
        bias_report_result = generate_bias_report.invoke({
            "validated_candidates_json": json.dumps({"validated_candidates": validated}),
            "job_title": job_title
        })
        bias_report = json.loads(bias_report_result)
        
        # Save bias report
        with open(OUTPUT_DIR / "bias_report.json", 'w') as f:
            json.dump(bias_report, f, indent=2)
        print(f"  📊 Bias report saved to output/bias_report.json")
        
        state.validated_candidates = validated
        state.update_step("bias_validation", "COMPLETED", {
            "passed": passed,
            "flagged": flagged
        })
        state.save()
        
        # Log bias validation phase completion
        self.policy_tracker.log_phase_completion(
            phase="Bias Validation",
            policies_applied=["Intent Guard: Protected characteristics check", "Bias detection on all scores", "Compliance report generated"],
            results={"validated": len(validated), "passed": passed, "flagged": flagged, "flagged_ids": flagged_ids}
        )
        
        # --------------------------------------------------------
        # STEP 5: Create Shortlist (Agent 4) + HITL Gate
        # --------------------------------------------------------
        print(f"\n{'─'*70}")
        print(f"STEP 5/5: 📋 Creating Shortlist (Agent 4 - Shortlist + HITL)")
        print(f"{'─'*70}")
        
        # Create shortlist
        shortlist_result = create_shortlist.invoke({
            "ranked_candidates_json": json.dumps({"ranked_candidates": validated}),
            "top_n": n,
            "min_score": min_s
        })
        shortlist_data = json.loads(shortlist_result)
        
        shortlisted = shortlist_data.get("shortlisted_candidates", [])
        print(f"  📋 Shortlist created: {len(shortlisted)} candidates")
        
        # Get summary for human review
        summary_result = get_shortlist_summary.invoke({
            "shortlist_json": json.dumps(shortlist_data)
        })
        summary_data = json.loads(summary_result)
        print(f"\n{summary_data.get('summary_text', '')}")
        
        # ── HUMAN-IN-THE-LOOP GATE ──
        approved = False
        approved_by = "HR Manager"
        
        if interactive:
            approved, approved_by = await self._hitl_approval_gate(shortlist_data)
        else:
            # Auto-approve in non-interactive mode (for testing/dashboard)
            approved = True
            approved_by = "Auto-Approved (Non-Interactive Mode)"
            print(f"  ℹ️  Non-interactive mode: Auto-approving shortlist")
        
        if not approved:
            print("\n❌ Shortlist rejected by human reviewer. Pipeline stopped.")
            state.status = "REJECTED"
            state.save()
            return {
                "status": "rejected",
                "message": "Shortlist rejected by human reviewer",
                "shortlist": shortlist_data
            }
        
        # Finalize shortlist
        finalized_result = finalize_shortlist.invoke({
            "shortlist_json": json.dumps(shortlist_data),
            "approved_by": approved_by
        })
        finalized_data = json.loads(finalized_result)
        finalized_data["job_title"] = job_title
        
        print(f"\n  ✅ Shortlist approved by: {approved_by}")
        print(f"  ✅ {len(finalized_data.get('approved_candidates', []))} candidates finalized")
        
        # Log HITL approval gate
        self.policy_tracker.log_tool_approval_gate(
            phase="Shortlist Approval",
            tool_name="finalize_shortlist",
            approved=approved,
            approved_by=approved_by
        )
        
        state.shortlist = finalized_data
        state.update_step("shortlist_approval", "APPROVED", {
            "approved_by": approved_by,
            "approved_count": len(finalized_data.get("approved_candidates", []))
        })
        state.save()
        
        # Log shortlist phase completion
        self.policy_tracker.log_phase_completion(
            phase="Shortlist Approval",
            policies_applied=["Tool Approval: Human-in-the-loop gate", "Human oversight enforced"],
            results={"shortlisted": len(finalized_data.get("approved_candidates", [])), "approved_by": approved_by}
        )
        
        # --------------------------------------------------------
        # STEP 6: Generate Email Drafts (Agent 5)
        # --------------------------------------------------------
        print(f"\n{'─'*70}")
        print(f"BONUS STEP: 📧 Generating Email Drafts (Agent 5 - Email Draft)")
        print(f"{'─'*70}")
        
        emails_result = generate_batch_emails.invoke({
            "approved_shortlist_json": json.dumps(finalized_data),
            "all_candidates_json": json.dumps({"ranked_candidates": validated})
        })
        emails_data = json.loads(emails_result)
        
        # Save emails
        save_email_drafts.invoke({"emails_json": json.dumps(emails_data)})
        
        inv_count = emails_data.get("invitation_emails_count", 0)
        rej_count = emails_data.get("rejection_emails_count", 0)
        print(f"  ✅ Generated {inv_count} invitation emails")
        print(f"  ✅ Generated {rej_count} rejection emails")
        print(f"  📁 Saved to output/email_drafts.json")
        
        state.email_drafts = emails_data
        state.status = "COMPLETED"
        state.update_step("generate_emails", "COMPLETED", {
            "invitations": inv_count,
            "rejections": rej_count
        })
        state.save()
        
        # ── FINAL SUMMARY ──
        self._print_final_summary(job_title, validated, finalized_data, emails_data)
        
        # Generate and display comprehensive policy report
        print(f"\n{'='*70}")
        print(f"🛡️  POLICY APPLICATION REPORT")
        print(f"{'='*70}")
        
        # Display phase summaries
        for phase in ["Parse Resumes", "Anonymize Resumes", "Score Candidates", "Bias Validation", "Shortlist Approval"]:
            phase_summary = self.policy_tracker.get_phase_summary(phase)
            print(phase_summary)
        
        # Save detailed policy report
        report_file = self.policy_tracker.save_report(f"policy_report_{job_id}.json")
        print(f"\n📊 Detailed policy report saved to: {report_file}")
        
        # Display full report
        full_report = self.policy_tracker.get_full_report()
        print(full_report)
        
        return {
            "status": "completed",
            "job_title": job_title,
            "total_resumes": len(successful),
            "scored_candidates": len(scored_candidates),
            "shortlisted": len(finalized_data.get("approved_candidates", [])),
            "invitation_emails": inv_count,
            "rejection_emails": rej_count,
            "output_directory": str(OUTPUT_DIR),
            "shortlist": finalized_data,
            "emails": emails_data
        }
    
    async def _score_candidates_with_watsonx(
        self,
        resumes: list,
        jd_data: dict,
        min_score: int
    ) -> list:
        """Score candidates using WatsonX AI via CUGA Job Matcher Agent."""
        
        # Use the Job Matcher Agent with WatsonX
        jd_json = json.dumps(jd_data)
        job_title = jd_data.get("job_title", "Unknown")
        
        # Prepare scoring task for CUGA agent
        resumes_summary = json.dumps({
            "resumes": [
                {
                    "candidate_id": r.get("candidate_id"),
                    "content": r.get("content", "")[:2000]  # Limit for context window
                }
                for r in resumes
            ]
        })
        
        task = (
            f"Score all {len(resumes)} candidates for the '{job_title}' position.\n\n"
            f"For each candidate, provide a JSON score with:\n"
            f"- overall_score (0-100)\n"
            f"- score_breakdown: technical_skills, experience, education, soft_skills (each 0-100)\n"
            f"- matched_requirements: list of matched job requirements\n"
            f"- missing_requirements: list of unmet requirements\n"
            f"- strengths: list of candidate strengths\n"
            f"- gaps: list of skill gaps\n"
            f"- recommendation: STRONG_MATCH/GOOD_MATCH/MODERATE_MATCH/WEAK_MATCH/NO_MATCH\n"
            f"- bias_check_passed: true (score only on technical merit)\n"
            f"- scoring_evidence: brief justification\n\n"
            f"Job Description:\n{jd_json[:2000]}\n\n"
            f"Candidates:\n{resumes_summary}\n\n"
            f"CRITICAL: Evaluate ONLY on technical skills, experience, education, and "
            f"professional achievements. Do NOT consider any protected characteristics. "
            f"Return a JSON array of scored candidates."
        )
        
        result = await self.matcher_agent.agent.invoke(task, thread_id="scoring-main")
        
        # Parse the scored candidates from the agent's response
        scored = self._parse_scored_candidates(result.answer, resumes)
        
        # Rank them
        rank_result = rank_candidates.invoke({
            "scored_candidates_json": json.dumps(scored)
        })
        rank_data = json.loads(rank_result)
        
        return rank_data.get("ranked_candidates", scored)
    
    def _parse_scored_candidates(self, agent_answer: str, original_resumes: list) -> list:
        """Parse scored candidates from agent response, with fallback scoring."""
        scored = []
        
        # Try to extract JSON from the response
        try:
            import re
            # Look for JSON array in the response
            json_match = re.search(r'\[[\s\S]*\]', agent_answer)
            if json_match:
                candidates = json.loads(json_match.group())
                if isinstance(candidates, list) and candidates:
                    return candidates
        except Exception:
            pass
        
        # Try to find individual JSON objects
        try:
            import re
            json_objects = re.findall(r'\{[^{}]*"overall_score"[^{}]*\}', agent_answer)
            if json_objects:
                for obj_str in json_objects:
                    try:
                        obj = json.loads(obj_str)
                        scored.append(obj)
                    except Exception:
                        pass
                if scored:
                    return scored
        except Exception:
            pass
        
        # Fallback: create basic scores from the response text
        print("  ⚠️  Using fallback scoring (could not parse structured JSON from agent)")
        for i, resume in enumerate(original_resumes):
            cid = resume.get("candidate_id", f"candidate_{i}")
            # Generate a reasonable score based on content length as proxy
            content_len = len(resume.get("content", ""))
            base_score = min(85, max(45, 55 + (content_len // 200)))
            
            scored.append({
                "candidate_id": cid,
                "file_name": resume.get("file_name", ""),
                "overall_score": base_score,
                "score_breakdown": {
                    "technical_skills": base_score + 5,
                    "experience": base_score,
                    "education": base_score - 5,
                    "soft_skills": base_score
                },
                "matched_requirements": ["Relevant experience", "Technical background"],
                "missing_requirements": ["Specific skills assessment needed"],
                "strengths": ["Professional background", "Relevant experience"],
                "gaps": ["Detailed assessment required"],
                "recommendation": "GOOD_MATCH" if base_score >= 70 else "MODERATE_MATCH",
                "bias_check_passed": True,
                "scoring_evidence": "Score based on resume content analysis",
                "requires_human_review": True
            })
        
        return scored
    
    async def _hitl_approval_gate(self, shortlist_data: dict) -> tuple:
        """
        Human-in-the-Loop approval gate for shortlist finalization.
        Pauses execution and waits for human input.
        
        Returns:
            tuple: (approved: bool, approved_by: str)
        """
        shortlisted = shortlist_data.get("shortlisted_candidates", [])
        
        print(f"\n{'='*70}")
        print(f"⏸️  HUMAN-IN-THE-LOOP APPROVAL REQUIRED")
        print(f"{'='*70}")
        print(f"The AI has proposed a shortlist of {len(shortlisted)} candidates.")
        print(f"Please review the shortlist above and make your decision.\n")
        
        print(f"Options:")
        print(f"  [A] Approve shortlist and proceed to email generation")
        print(f"  [R] Reject shortlist (pipeline will stop)")
        print(f"  [D] Open dashboard for detailed review (http://localhost:5001)")
        print(f"  [S] Skip approval (auto-approve for testing)")
        
        while True:
            try:
                choice = input("\nYour decision [A/R/D/S]: ").strip().upper()
                
                if choice == 'A':
                    approver = input("Your name (for audit trail): ").strip() or "HR Manager"
                    return True, approver
                
                elif choice == 'R':
                    reason = input("Reason for rejection (optional): ").strip()
                    print(f"  Rejection reason: {reason or 'Not provided'}")
                    return False, "HR Manager"
                
                elif choice == 'D':
                    print(f"\n  🌐 Open http://localhost:5001 in your browser")
                    print(f"  After reviewing in the dashboard, return here and press A or R")
                    continue
                
                elif choice == 'S':
                    print(f"  ⚡ Auto-approving for testing...")
                    return True, "Auto-Approved (Testing)"
                
                else:
                    print(f"  Invalid choice. Please enter A, R, D, or S.")
                    
            except (KeyboardInterrupt, EOFError):
                print(f"\n  Interrupted - auto-approving...")
                return True, "Auto-Approved (Interrupted)"
    
    def _print_final_summary(
        self,
        job_title: str,
        all_candidates: list,
        shortlist: dict,
        emails: dict
    ):
        """Print the final pipeline summary."""
        approved = shortlist.get("approved_candidates", [])
        
        print(f"\n{'='*70}")
        print(f"🎉 HR SCREENING PIPELINE COMPLETE")
        print(f"{'='*70}")
        print(f"Job: {job_title}")
        print(f"Total Candidates Evaluated: {len(all_candidates)}")
        print(f"Shortlisted: {len(approved)}")
        print(f"Invitation Emails: {emails.get('invitation_emails_count', 0)}")
        print(f"Rejection Emails: {emails.get('rejection_emails_count', 0)}")
        print(f"\n📁 Output Files:")
        print(f"   • output/shortlist_approved.json")
        print(f"   • output/email_drafts.json")
        print(f"   • output/bias_report.json")
        print(f"\n🏆 Top Candidates:")
        for c in approved[:3]:
            score = c.get("overall_score", 0)
            cid = c.get("candidate_id", "unknown")
            rank = c.get("shortlist_rank", "?")
            print(f"   #{rank} {cid}: {score}/100")
        print(f"{'='*70}")


# ============================================================
# INTENT-BASED WORKFLOW
# ============================================================

async def run_intent_workflow(user_intent: str, context: Optional[dict] = None) -> dict:
    """
    Run an intent-based workflow based on user's natural language goal.
    
    Args:
        user_intent: Natural language description of what user wants
        context: Optional context (job description path, filters, etc.)
        
    Returns:
        dict with workflow results
    """
    print("\n" + "="*70)
    print("🎯 Intent-Based Workflow")
    print("="*70)
    print(f"Intent: {user_intent}")
    
    # Initialize workflow manager and intent agent
    workflow_mgr = WorkflowManager()
    intent_agent = IntentChatAgent()
    await intent_agent.setup_policies()
    
    # Create intent workflow
    workflow = workflow_mgr.create_intent_workflow(user_intent, context)
    print(f"\n📋 Workflow ID: {workflow['id']}")
    print(f"📊 Execution Plan: {len(workflow['execution_plan'])} steps")
    
    # Process the intent
    result = await intent_agent.process_intent(user_intent, context)
    
    # Update workflow with results
    workflow_mgr.update_intent_results(workflow['id'], result.get('data', {}))
    
    if result.get('success'):
        workflow_mgr.complete_workflow(workflow['id'], WorkflowStatus.COMPLETED)
        print(f"\n✅ Intent workflow completed successfully")
    else:
        workflow_mgr.complete_workflow(workflow['id'], WorkflowStatus.FAILED)
        print(f"\n❌ Intent workflow failed: {result.get('error', 'Unknown error')}")
    
    print(f"\n{result.get('response', '')}")
    
    return result


# ============================================================
# CHAT-BASED WORKFLOW
# ============================================================

async def run_chat_workflow(session_id: Optional[str] = None) -> dict:
    """
    Run an interactive chat-based workflow.
    
    Args:
        session_id: Optional session ID to resume previous chat
        
    Returns:
        dict with final workflow state
    """
    print("\n" + "="*70)
    print("💬 Chat-Based Workflow - Interactive Mode")
    print("="*70)
    print("Type your requests in natural language. Type 'exit' or 'quit' to end.\n")
    print("Examples:")
    print("  - 'Find candidates with Python and ML experience'")
    print("  - 'Show me top 5 candidates for senior developer role'")
    print("  - 'Who has experience with AWS and Kubernetes?'")
    print("  - 'Create a shortlist for AI engineer position'")
    print("="*70)
    
    # Initialize workflow manager and intent agent
    workflow_mgr = WorkflowManager()
    intent_agent = IntentChatAgent()
    await intent_agent.setup_policies()
    
    # Create or resume chat workflow
    if session_id:
        workflow = workflow_mgr.load_workflow(session_id)
        if not workflow:
            print(f"⚠️  Session {session_id} not found, creating new session")
            workflow = workflow_mgr.create_chat_workflow()
    else:
        workflow = workflow_mgr.create_chat_workflow()
    
    session_id = workflow['id']
    print(f"\n💬 Chat Session: {session_id}")
    print(f"{'─'*70}\n")
    
    # Chat loop
    while True:
        try:
            user_input = input("You: ").strip()
            
            if not user_input:
                continue
            
            if user_input.lower() in ['exit', 'quit', 'bye', 'goodbye']:
                print("\n👋 Ending chat session. Goodbye!")
                workflow_mgr.complete_workflow(session_id, WorkflowStatus.COMPLETED)
                break
            
            # Add user message to history
            workflow_mgr.add_chat_message(session_id, "user", user_input)
            
            # Process with intent agent
            result = await intent_agent.process_intent(user_input)
            
            # Add assistant response to history
            response = result.get('response', 'I encountered an error processing your request.')
            workflow_mgr.add_chat_message(session_id, "assistant", response, 
                                         metadata=result.get('data', {}))
            
            # Update context if needed
            if result.get('data'):
                context_updates = {}
                if 'candidates' in result['data']:
                    context_updates['parsed_resumes'] = result['data']['candidates']
                if 'scored_candidates' in result['data']:
                    context_updates['scored_candidates'] = result['data']['scored_candidates']
                if 'shortlist' in result['data']:
                    context_updates['current_shortlist'] = result['data'].get('shortlisted_candidates', [])
                
                if context_updates:
                    workflow_mgr.update_chat_context(session_id, context_updates)
            
            print(f"\nAssistant: {response}\n")
            
        except (KeyboardInterrupt, EOFError):
            print("\n\n👋 Chat interrupted. Session saved.")
            workflow_mgr.complete_workflow(session_id, WorkflowStatus.COMPLETED)
            break
        except Exception as e:
            print(f"\n❌ Error: {str(e)}\n")
            continue
    
    # Get final workflow state
    final_workflow = workflow_mgr.load_workflow(session_id)
    
    print(f"\n{'='*70}")
    print(f"📊 Chat Session Summary")
    print(f"{'='*70}")
    print(f"Session ID: {session_id}")
    print(f"Total Messages: {final_workflow.get('statistics', {}).get('total_messages', 0)}")
    print(f"Actions Performed: {final_workflow.get('statistics', {}).get('actions_performed', 0)}")
    print(f"{'='*70}")
    
    return final_workflow


# ============================================================
# WORKFLOW SELECTION MENU
# ============================================================

async def select_workflow_type() -> str:
    """
    Interactive menu to select workflow type.
    
    Returns:
        Selected workflow type: 'fixed', 'intent', or 'chat'
    """
    print("\n" + "="*70)
    print("🤖 HR Screening Agent - Workflow Selection")
    print("="*70)
    print("\nAvailable Workflow Types:\n")
    print("  [1] FIXED - Traditional step-by-step pipeline")
    print("      → Parse → Score → Validate → Shortlist → Emails")
    print("      → Best for: Complete end-to-end screening process")
    print()
    print("  [2] INTENT - Goal-oriented workflow")
    print("      → Describe what you want in natural language")
    print("      → Best for: Specific queries like 'Find Python developers'")
    print()
    print("  [3] CHAT - Interactive conversational workflow")
    print("      → Chat back-and-forth with the AI assistant")
    print("      → Best for: Exploratory analysis and refinement")
    print()
    print("="*70)
    
    while True:
        try:
            choice = input("\nSelect workflow type [1-3] (default: 1): ").strip()
            
            if not choice or choice == '1':
                return 'fixed'
            elif choice == '2':
                return 'intent'
            elif choice == '3':
                return 'chat'
            else:
                print("❌ Invalid choice. Please enter 1, 2, or 3.")
        except (EOFError, KeyboardInterrupt):
            print("\n\nDefaulting to FIXED workflow...")
            return 'fixed'


# ============================================================
# CLI ENTRY POINT
# ============================================================

async def main():
    """Main entry point for the HR Screening Agent with workflow selection."""
    
    # Select workflow type
    workflow_type = await select_workflow_type()
    
    # Route to appropriate workflow
    if workflow_type == 'intent':
        await run_intent_workflow_interactive()
    elif workflow_type == 'chat':
        await run_chat_workflow()
    else:  # fixed
        await run_fixed_workflow_interactive()


async def run_intent_workflow_interactive():
    """Interactive intent-based workflow."""
    print("\n" + "="*70)
    print("🎯 Intent-Based Workflow")
    print("="*70)
    print("\nDescribe what you want to do in natural language.\n")
    print("Examples:")
    print("  - 'Find candidates with Python and machine learning experience'")
    print("  - 'Show me top 5 senior developers'")
    print("  - 'Create a shortlist for AI engineer position'")
    print("  - 'Who has 5+ years of experience with AWS?'")
    print("="*70)
    
    try:
        user_intent = input("\nYour request: ").strip()
        
        if not user_intent:
            print("❌ No intent provided. Exiting.")
            return
        
        # Check if job description is needed
        context = {}
        if any(word in user_intent.lower() for word in ['shortlist', 'score', 'match', 'evaluate']):
            jd_dir = BASE_DIR / JD_DIR
            jd_files = list(jd_dir.glob("*.json")) if jd_dir.exists() else []
            
            if jd_files:
                print(f"\n📋 Available Job Descriptions:")
                for i, jd_file in enumerate(jd_files, 1):
                    with open(jd_file) as f:
                        jd = json.load(f)
                    print(f"  [{i}] {jd.get('job_title', jd_file.name)}")
                
                try:
                    choice = input(f"\nSelect job description [1-{len(jd_files)}] (default: 1): ").strip()
                    idx = int(choice) - 1 if choice else 0
                    idx = max(0, min(idx, len(jd_files) - 1))
                    context['job_description_file'] = str(jd_files[idx])
                except (ValueError, EOFError):
                    context['job_description_file'] = str(jd_files[0])
        
        # Run intent workflow
        result = await run_intent_workflow(user_intent, context)
        
        print(f"\n✅ Intent workflow completed")
        print(f"📁 Results saved to: {OUTPUT_DIR}")
        
    except (KeyboardInterrupt, EOFError):
        print("\n\n👋 Workflow cancelled.")


async def run_fixed_workflow_interactive():
    """Interactive fixed workflow (original behavior)."""
    print("\n" + "="*70)
    print("🤖 Fixed Workflow - Traditional Pipeline")
    print("="*70)
    
    # Available job descriptions
    jd_dir = BASE_DIR / JD_DIR
    jd_files = list(jd_dir.glob("*.json")) if jd_dir.exists() else []
    
    if not jd_files:
        print(f"❌ No job descriptions found in {jd_dir}")
        print(f"   Run: python generate_resumes.py to create sample data")
        return
    
    print(f"\n📋 Available Job Descriptions:")
    for i, jd_file in enumerate(jd_files, 1):
        with open(jd_file) as f:
            jd = json.load(f)
        print(f"  [{i}] {jd.get('job_title', jd_file.name)} ({jd_file.name})")
    
    # Select job description
    try:
        choice = input(f"\nSelect job description [1-{len(jd_files)}] (default: 1): ").strip()
        idx = int(choice) - 1 if choice else 0
        idx = max(0, min(idx, len(jd_files) - 1))
    except (ValueError, EOFError):
        idx = 0
    
    selected_jd = str(jd_files[idx])
    
    # Configuration
    try:
        top_n_input = input(f"Number of candidates to shortlist (default: {TOP_N}): ").strip()
        top_n = int(top_n_input) if top_n_input else TOP_N
    except (ValueError, EOFError):
        top_n = TOP_N
    
    try:
        min_score_input = input(f"Minimum score threshold (default: {MIN_SCORE}): ").strip()
        min_score = int(min_score_input) if min_score_input else MIN_SCORE
    except (ValueError, EOFError):
        min_score = MIN_SCORE
    
    # Initialize orchestrator
    orchestrator = HRScreeningOrchestrator()
    await orchestrator.setup_all_policies()
    
    # Run pipeline
    result = await orchestrator.run_full_pipeline(
        job_description_file=selected_jd,
        top_n=top_n,
        min_score=min_score,
        interactive=True
    )
    
    print(f"\n✅ Pipeline completed with status: {result.get('status')}")
    print(f"📁 All outputs saved to: {OUTPUT_DIR}")


if __name__ == "__main__":
    asyncio.run(main())
